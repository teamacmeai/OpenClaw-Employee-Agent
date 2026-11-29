"""Tests for the EOD report pipeline.

Offline tests (default):   pytest
Live model tests:          pytest -m ollama -s        (needs Ollama running locally)
"""
from pathlib import Path

import pytest

from eod_facts import build_prompt, parse_log, validate_report

HERE = Path(__file__).parent
LOGS = {
    "alice": HERE / "logs" / "alice_2026-11-25.log",
    "nadia": HERE / "logs" / "nadia_2026-11-26.log",
}


def facts(name):
    return parse_log(LOGS[name].read_text(encoding="utf-8"))


def fixture(name):
    return (HERE / "fixtures" / name).read_text(encoding="utf-8")


def tags(errors):
    return {e.split("]")[0].lstrip("[") for e in errors}


# ------------------------------------------------ 1. ground truth from logs ---
def test_alice_facts():
    f = facts("alice")
    assert f.employee == "Alice Rahman" and f.date == "2026-11-25"
    assert (f.active_sec, f.idle_sec) == (23715, 5065)
    assert sum(b.duration for b in f.idle_blocks) == f.idle_sec
    p = f.projects
    assert (p["payment-gateway-api"].added, p["payment-gateway-api"].removed, p["payment-gateway-api"].net) == (90, 24, 66)
    assert (p["merchant-dashboard"].added, p["merchant-dashboard"].removed, p["merchant-dashboard"].net) == (195, 58, 137)
    assert (p["auth-service"].added, p["auth-service"].removed, p["auth-service"].net) == (77, 25, 52)
    stripe = p["payment-gateway-api"].files["src/services/stripeWebhook.ts"]
    assert (stripe.added, stripe.removed, stripe.edits) == (63, 21, 2)
    assert [len(x.commits) for x in p.values()] == [1, 1, 0]
    assert (f.total_commits, f.total_fixed, f.total_open) == (2, 2, 0)
    assert f.peak.tabs == 19 and f.peak.domain == "youtube.com"


def test_nadia_facts():
    f = facts("nadia")
    assert f.employee == "Nadia Karim" and f.date == "2026-11-26"
    assert (f.active_sec, f.idle_sec) == (25649, 4620)
    assert sum(b.duration for b in f.idle_blocks) == f.idle_sec
    p = f.projects
    assert (p["inventory-service"].added, p["inventory-service"].removed, p["inventory-service"].net) == (107, 31, 76)
    assert (p["ops-portal"].added, p["ops-portal"].removed, p["ops-portal"].net) == (124, 165, -41)
    assert p["ops-portal"].files["src/components/OrderGrid.tsx"].edits == 3
    assert p["docs-site"].files == {}
    assert [c.hash for c in p["ops-portal"].commits] == ["7b0ac44", "d91f3e8"]
    assert (f.total_commits, f.total_fixed, f.total_open) == (3, 2, 1)
    assert p["ops-portal"].open_cmds == ["npm run test"]
    assert f.peak.tabs == 21 and f.peak.domain == "notion.so"
    assert max(f.chrome, key=lambda c: c.duration).domain == "youtube.com"


# ------------------------------------------------------ 2. prompt contents ---
@pytest.mark.parametrize("name", ["alice", "nadia"])
def test_prompt_contains_every_fact(name):
    f = facts(name)
    prompt = build_prompt(f)
    assert str(f.active_sec) in prompt and str(f.idle_sec) in prompt
    for p in f.projects.values():
        assert p.name in prompt
        if p.files:
            assert f"net {p.net:+d}" in prompt
        for c in p.commits:
            assert c.hash in prompt
    assert "Do not calculate" in prompt


# ---------------------------------------- 3. the validator itself is trusted ---
@pytest.mark.parametrize("name,report", [("alice", "good_report_alice.md"), ("nadia", "good_report_nadia.md")])
def test_correct_report_passes(name, report):
    assert validate_report(fixture(report), facts(name)) == []


def test_known_bad_report_is_rejected():
    """The real output from the first benchmark run (alice) must fail on the known problems."""
    errors = validate_report(fixture("bad_report_alice.md"), facts("alice"))
    assert {"NET", "FILE", "COMMITS", "FAILURES", "HALLUCINATION", "CHROME", "FORMAT"} <= tags(errors)
    assert any("table.css" in e for e in errors)
    assert any("merchant-dashboard" in e and "COMMITS" in e for e in errors)


MUTATIONS = [
    ("wrong net lines", "(net -41)", "(net -14)", "NET"),
    ("wrong sign on net", "(net -41)", "(net +41)", "NET"),
    ("wrong commit hash", "7b0ac44", "7b0ac45", "HALLUCINATION"),
    ("wrong commit count", "2 commits (", "3 commits (", "COMMITS"),
    ("wrong active time", "25649 s (7h 7m)", "25694 s (7h 12m)", "ACTIVE"),
    ("wrong idle time", "4620 s (1h 17m)", "4062 s (1h 8m)", "IDLE"),
    ("wrong file totals", "+118 / -25", "+88 / -0", "FILE"),
    ("missing file", "- `src/legacy/OrderGrid.jsx`: +6 / -140\n", "", "FILE"),
    ("invented file", "- `src/components/OrderGrid.tsx`: +118 / -25\n",
     "- `src/components/OrderGrid.tsx`: +118 / -25\n- `src/utils/helpers.ts`: +5 / -1\n", "HALLUCINATION"),
    ("wrong chrome duration", "notion.so, 520 s", "notion.so, 250 s", "CHROME"),
    ("wrong peak tabs", "21 tabs", "17 tabs", "CHROME"),
    ("wrong failure count", "1 test failure still open", "5 test failures still open", "FAILURES"),
    ("invented time of day", "## Activity Summary\n", "## Activity Summary\n- Longest idle ended at 18:42:10\n", "HALLUCINATION"),
    ("echoed prompt text", "## Projects & Code Changes", "## Projects & Code Changes (group by project)", "FORMAT"),
]


@pytest.mark.parametrize("label,old,new,tag", MUTATIONS, ids=[m[0] for m in MUTATIONS])
def test_validator_catches_single_mistake(label, old, new, tag):
    good = fixture("good_report_nadia.md")
    assert old in good, f"mutation target not in fixture: {old!r}"
    errors = validate_report(good.replace(old, new, 1), facts("nadia"))
    assert tag in tags(errors), f"{label}: expected a [{tag}] error, got {errors}"


# ------------------------------------------------ 4. live model (optional) ---
@pytest.mark.ollama
@pytest.mark.parametrize("name", ["alice", "nadia"])
def test_model_report_is_correct(name):
    from benchmark_eod_v2 import ollama_available, run

    if not ollama_available():
        pytest.skip("Ollama is not running on localhost:11434")
    _, errors, stats = run(str(LOGS[name]))
    print(stats)
    assert errors == [], "\n" + "\n".join(errors)
