"""Evaluation harness for the EOD Narrative Generator.

Commands:
  python eval/eval_narrative.py run --model qwen2.5:1.5b
  python eval/eval_narrative.py report results/*.jsonl
  python eval/eval_narrative.py revalidate results/*.jsonl

Pre-registered thresholds:
  - Held-out pass rate >= 90%
  - 95% Wilson lower bound >= 70%
  - Dev pass rate - Held-out pass rate <= 15% (overfitting gap)
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Tuple

# Add backend to sys.path if needed
ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.clients.ollama import OllamaClient
from app.config import Settings
from app.schemas.day_facts import DayFacts
from app.services.day_facts import compute_day_facts
from app.services.narrative_service import NarrativeService
from eval.eod_synth import generate_log, profile_for
from eval.log_to_events import log_to_raw_events
from eval.narrative_guard import validate_narrative

MIN_HELDOUT_RATE = 0.90
MIN_HELDOUT_LOWER = 0.70
MAX_GAP = 0.15


def wilson(k: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def summarize(records: List[Dict]) -> Dict:
    n = len(records)
    k = sum(1 for r in records if r["passed"])
    lo, hi = wilson(k, n)
    cats: Dict[str, int] = {}
    for r in records:
        for c in set(r.get("error_tags", [])):
            cats[c] = cats.get(c, 0) + 1
    mean = lambda key: round(sum(r[key] for r in records) / n, 2) if n else 0.0
    return {
        "n": n,
        "passed": k,
        "rate": k / n if n else 0.0,
        "lower": lo,
        "upper": hi,
        "mean_latency_ms": mean("latency_ms"),
        "mean_errors": mean("n_errors"),
        "error_categories": dict(sorted(cats.items(), key=lambda kv: -kv[1])),
    }


def verdict(dev: Dict, held: Dict) -> Tuple[bool, List[str]]:
    reasons = []
    if held["n"] == 0:
        return False, ["no held-out results"]
    if held["rate"] < MIN_HELDOUT_RATE:
        reasons.append(f"held-out pass rate {held['rate']:.0%} is below {MIN_HELDOUT_RATE:.0%}")
    if held["lower"] < MIN_HELDOUT_LOWER:
        reasons.append(
            f"95% lower bound {held['lower']:.0%} is below {MIN_HELDOUT_LOWER:.0%} (too few cases or too many failures)"
        )
    if dev["n"] and dev["rate"] - held["rate"] > MAX_GAP:
        reasons.append(f"dev beats held-out by {dev['rate'] - held['rate']:.0%} (possible overfitting)")
    return (not reasons), reasons


def parse_range(text: str) -> List[int]:
    a, _, b = text.partition("-")
    return list(range(int(a), int(b or a) + 1))


def load_jsonl(path: Path) -> List[Dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def log_to_day_facts(log_text: str) -> DayFacts:
    """Helper to convert a synthetic log into a canonical DayFacts object."""
    from uuid import uuid4
    from eval.eod_facts import parse_log

    parsed = parse_log(log_text)
    day_str = parsed.date or "2026-11-25"
    raw_events = log_to_raw_events(log_text)
    canonical_events = []
    for r in raw_events:
        p = r["payload"]
        container = p.get("container")
        if not container and p.get("attributes", {}).get("project"):
            container = p["attributes"]["project"]
        canonical_events.append(
            {
                "event_id": str(r.get("event_id", uuid4())),
                "source_type": r.get("source_type", "generic"),
                "source_name": r.get("source_name", "synth"),
                "event_kind": p["event_kind"],
                "occurred_at": p["occurred_at"],
                "duration_seconds": p.get("duration_seconds", 0.0),
                "subject": p.get("subject"),
                "container": container,
                "metrics": p.get("metrics", {}),
                "attributes": p.get("attributes", {}),
            }
        )
    return compute_day_facts(
        employee_id=uuid4(),
        day=day_str,
        tz="UTC",
        events=canonical_events,
        employee_name=parsed.employee,
    )


def run(args) -> None:
    settings = Settings(
        ollama_model=args.model,
        ollama_base_url=args.url or "http://localhost:11434",
    )
    client = OllamaClient(settings)
    service = NarrativeService(conn=None, client=client, settings=settings)

    out = Path(args.out or f"eval/results/narrative_{args.model.replace(':', '_')}.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)

    done = {(r["set"], r["seed"], r["repeat"]) for r in load_jsonl(out)}
    cases = [("dev", s) for s in parse_range(args.dev)] + [("heldout", s) for s in parse_range(args.heldout)]

    print(f"Running narrative evaluation: {len(cases)} cases on model {args.model} -> {out}")
    for name, seed in cases:
        for rep in range(args.repeats):
            if (name, seed, rep) in done:
                continue

            log_text, _ = generate_log(seed)
            facts = log_to_day_facts(log_text)

            prompt = service.build_prompt(facts)
            resp = client.generate(prompt)
            narrative = resp.text.strip()
            errors = validate_narrative(narrative, facts)

            error_tags = []
            for e in errors:
                tag = e.split(":")[0].strip() if ":" in e else e.split()[0]
                error_tags.append(tag)

            rec = {
                "model": args.model,
                "set": name,
                "seed": seed,
                "repeat": rep,
                "profile": profile_for(seed),
                "passed": len(errors) == 0,
                "n_errors": len(errors),
                "error_tags": error_tags,
                "errors": errors[:8],
                "narrative": narrative,
                "latency_ms": resp.latency_ms,
                "load_ms": resp.load_ms,
                "prompt_tokens": resp.prompt_tokens,
                "output_tokens": resp.output_tokens,
            }

            with out.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")

            status = "PASS" if rec["passed"] else "FAIL"
            print(
                f"{name:7} seed {seed:5} {rec['profile']:14} {status} "
                f"{rec['latency_ms'] / 1000:6.1f}s  {', '.join(sorted(set(error_tags)))}"
            )

    report([str(out)])


def report(paths: List[str]) -> None:
    for path_str in paths:
        path = Path(path_str)
        recs = load_jsonl(path)
        if not recs:
            print(f"No records found in {path}")
            continue

        dev = summarize([r for r in recs if r["set"] == "dev"])
        held = summarize([r for r in recs if r["set"] == "heldout"])
        ok, reasons = verdict(dev, held)

        print(f"\n## Narrative Eval: {recs[0]['model']} ({path.name})")
        print("| Set | Cases | Passed | Pass rate | 95% interval | Mean latency | Mean errors |")
        print("|---|---|---|---|---|---|---|")
        for label, s in (("Dev", dev), ("Held-out", held)):
            print(
                f"| {label} | {s['n']} | {s['passed']} | {s['rate']:.0%} | {s['lower']:.0%} to {s['upper']:.0%} "
                f"| {s['mean_latency_ms']} ms | {s['mean_errors']} |"
            )
        print(f"\nError categories (held-out): {held['error_categories'] or 'none'}")
        print(f"VERDICT: {'ACCEPT' if ok else 'NOT YET'}" + ("" if ok else " - " + "; ".join(reasons)))
        bad = [r for r in recs if not r["passed"]][:5]
        for r in bad:
            print(f"  e.g. seed {r['seed']} ({r['profile']}): {r['errors'][0] if r['errors'] else 'error'}")


def revalidate(paths: List[str]) -> None:
    """Revalidate recorded narratives using the current validate_narrative logic."""
    for path_str in paths:
        path = Path(path_str)
        recs = load_jsonl(path)
        if not recs:
            continue
        updated = []
        for r in recs:
            log_text, _ = generate_log(r["seed"])
            facts = log_to_day_facts(log_text)
            narrative = r.get("narrative", "")
            errors = validate_narrative(narrative, facts)
            r["passed"] = len(errors) == 0
            r["n_errors"] = len(errors)
            r["errors"] = errors[:8]
            r["error_tags"] = [e.split(":")[0].strip() if ":" in e else e.split()[0] for e in errors]
            updated.append(r)
        with path.open("w", encoding="utf-8") as fh:
            for r in updated:
                fh.write(json.dumps(r) + "\n")
        print(f"Revalidated {len(updated)} records in {path}")
        report([path_str])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run")
    r.add_argument("--model", default="qwen2.5:1.5b")
    r.add_argument("--url", default="http://localhost:11434")
    r.add_argument("--dev", default="1-10", help="dev seed range (default 1-10)")
    r.add_argument("--heldout", default="1000-1019", help="held-out seed range (default 1000-1019)")
    r.add_argument("--repeats", type=int, default=1)
    r.add_argument("--out", default="")

    p = sub.add_parser("report")
    p.add_argument("files", nargs="+")

    v = sub.add_parser("revalidate")
    v.add_argument("files", nargs="+")

    args = parser.parse_args()
    if args.cmd == "run":
        run(args)
    elif args.cmd == "report":
        report(args.files)
    elif args.cmd == "revalidate":
        revalidate(args.files)
