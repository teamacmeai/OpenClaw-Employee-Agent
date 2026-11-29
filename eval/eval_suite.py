"""Overfitting-aware evaluation of the EOD report model.

  python eval_suite.py run --model qwen2.5:1.5b            # ~30 cases, resumable
  python eval_suite.py run --model qwen2.5:3b --heldout 1000-1019
  python eval_suite.py report results/*.jsonl              # summary + verdict (paste into the deck)

DEV seeds are logs you may look at and tune on. HELD-OUT seeds must never be inspected or tuned on.
If you do change the prompt after seeing held-out failures, move HELD-OUT to a fresh range (e.g. 2000-2019).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from eod_facts import build_prompt, parse_log, validate_report
from eod_synth import generate_log, profile_for

# Pre-registered pass criteria: agree on these BEFORE running, and do not change them afterwards.
MIN_HELDOUT_RATE = 0.90
MIN_HELDOUT_LOWER = 0.70      # lower end of the 95% Wilson interval
MAX_GAP = 0.15                # dev pass rate minus held-out pass rate


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def summarize(records: list[dict]) -> dict:
    n = len(records)
    k = sum(1 for r in records if r["passed"])
    lo, hi = wilson(k, n)
    cats: dict[str, int] = {}
    for r in records:
        for c in set(r["error_tags"]):
            cats[c] = cats.get(c, 0) + 1
    mean = lambda key: round(sum(r[key] for r in records) / n, 2) if n else 0.0
    return {"n": n, "passed": k, "rate": k / n if n else 0.0, "lower": lo, "upper": hi,
            "mean_total_s": mean("total_s"), "mean_errors": mean("n_errors"),
            "error_categories": dict(sorted(cats.items(), key=lambda kv: -kv[1]))}


def verdict(dev: dict, held: dict) -> tuple[bool, list[str]]:
    reasons = []
    if held["n"] == 0:
        return False, ["no held-out results"]
    if held["rate"] < MIN_HELDOUT_RATE:
        reasons.append(f"held-out pass rate {held['rate']:.0%} is below {MIN_HELDOUT_RATE:.0%}")
    if held["lower"] < MIN_HELDOUT_LOWER:
        reasons.append(f"95% lower bound {held['lower']:.0%} is below {MIN_HELDOUT_LOWER:.0%} (too few cases or too many failures)")
    if dev["n"] and dev["rate"] - held["rate"] > MAX_GAP:
        reasons.append(f"dev beats held-out by {dev['rate'] - held['rate']:.0%} (possible overfitting)")
    return (not reasons), reasons


def parse_range(text: str) -> list[int]:
    a, _, b = text.partition("-")
    return list(range(int(a), int(b or a) + 1))


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def run(args) -> None:
    from benchmark_eod_v2 import generate, ollama_available

    if not ollama_available():
        sys.exit("Ollama is not running on localhost:11434")
    out = Path(args.out or f"results/{args.model.replace(':', '_')}.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {(r["set"], r["seed"], r["repeat"]) for r in load_jsonl(out)}
    cases = [("dev", s) for s in parse_range(args.dev)] + [("heldout", s) for s in parse_range(args.heldout)]
    for name, seed in cases:
        for rep in range(args.repeats):
            if (name, seed, rep) in done:
                continue
            log, _ = generate_log(seed)
            Path("out/synth").mkdir(parents=True, exist_ok=True)
            Path(f"out/synth/seed_{seed}.log").write_text(log, encoding="utf-8")
            facts = parse_log(log)
            data = generate(build_prompt(facts), model=args.model)
            report = data["response"].strip() + "\n"
            Path(f"out/synth/seed_{seed}_{rep}_{args.model.replace(':', '_')}.md").write_text(report, encoding="utf-8")
            errors = validate_report(report, facts)
            rec = {"model": args.model, "set": name, "seed": seed, "repeat": rep, "profile": profile_for(seed),
                   "passed": not errors, "n_errors": len(errors),
                   "error_tags": [e.split("]")[0].lstrip("[") for e in errors], "errors": errors[:8],
                   "total_s": round(data.get("total_duration", 0) / 1e9, 2),
                   "generate_s": round(data.get("eval_duration", 0) / 1e9, 2),
                   "prompt_tokens": data.get("prompt_eval_count"), "output_tokens": data.get("eval_count")}
            with out.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
            print(f"{name:7} seed {seed:5} {rec['profile']:14} {'PASS' if rec['passed'] else 'FAIL'} "
                  f"{rec['total_s']:6.1f}s  {', '.join(sorted(set(rec['error_tags'])))}")
    report([str(out)])


def report(paths: list[str]) -> None:
    for path in paths:
        recs = load_jsonl(Path(path))
        if not recs:
            continue
        dev = summarize([r for r in recs if r["set"] == "dev"])
        held = summarize([r for r in recs if r["set"] == "heldout"])
        ok, reasons = verdict(dev, held)
        print(f"\n## {recs[0]['model']}")
        print("| Set | Cases | Passed | Pass rate | 95% interval | Mean time | Mean errors |")
        print("|---|---|---|---|---|---|---|")
        for label, s in (("Dev", dev), ("Held-out", held)):
            print(f"| {label} | {s['n']} | {s['passed']} | {s['rate']:.0%} | {s['lower']:.0%} to {s['upper']:.0%} "
                  f"| {s['mean_total_s']} s | {s['mean_errors']} |")
        print(f"\nError categories (held-out): {held['error_categories'] or 'none'}")
        print(f"VERDICT: {'ACCEPT' if ok else 'NOT YET'}" + ("" if ok else " - " + "; ".join(reasons)))
        bad = [r for r in recs if not r["passed"]][:5]
        for r in bad:
            print(f"  e.g. seed {r['seed']} ({r['profile']}): {r['errors'][0]}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--model", default="qwen2.5:1.5b")
    r.add_argument("--dev", default="1-10", help="dev seed range, e.g. 1-10")
    r.add_argument("--heldout", default="1000-1019", help="held-out seed range")
    r.add_argument("--repeats", type=int, default=1)
    r.add_argument("--out", default="")
    p = sub.add_parser("report")
    p.add_argument("files", nargs="+")
    a = ap.parse_args()
    run(a) if a.cmd == "run" else report(a.files)
