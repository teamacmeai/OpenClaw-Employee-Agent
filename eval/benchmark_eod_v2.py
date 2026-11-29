"""Facts-grounded EOD benchmark: Python computes the numbers, the model only writes the report.

Usage:  python benchmark_eod_v2.py logs/alice_2026-11-25.log
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

from eod_facts import build_prompt, parse_log, validate_report

OLLAMA_URL = "http://localhost:11434"
MODEL = "qwen2.5:1.5b"


def ollama_available(timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=timeout):
            return True
    except Exception:
        return False


def generate(prompt: str, model: str = MODEL, timeout: float = 600) -> dict:
    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "stream": False,
        "keep_alive": "10m",
        "options": {"num_ctx": 4096, "num_thread": 6, "temperature": 0.1, "num_predict": 900},
    }).encode("utf-8")
    req = urllib.request.Request(f"{OLLAMA_URL}/api/generate", data=payload,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run(log_path: str, out_dir: str = "out") -> tuple[str, list[str], dict]:
    start = time.perf_counter()
    facts = parse_log(Path(log_path).read_text(encoding="utf-8"))
    data = generate(build_prompt(facts))
    report = data["response"].strip() + "\n"
    out = Path(out_dir) / f"{Path(log_path).stem}_eod.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    ns = 1e9
    stats = {
        "total_s": round(time.perf_counter() - start, 2),
        "load_s": round(data.get("load_duration", 0) / ns, 2),
        "prompt_eval_s": round(data.get("prompt_eval_duration", 0) / ns, 2),
        "generate_s": round(data.get("eval_duration", 0) / ns, 2),
        "prompt_tokens": data.get("prompt_eval_count"),
        "output_tokens": data.get("eval_count"),
        "report_file": str(out),
    }
    return report, validate_report(report, facts), stats


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    _, errors, stats = run(sys.argv[1])
    print(stats)
    print("PASS: report matches the log" if not errors else "FAIL:\n" + "\n".join(errors))
    sys.exit(1 if errors else 0)
