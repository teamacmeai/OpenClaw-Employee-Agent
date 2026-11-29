"""Tests that make the evaluation trustworthy. All offline; none need Ollama.

1. the log generator is deterministic and its ground truth matches the parser
2. the validator never rejects a correct report (no false positives) on hundreds of different logs
3. the validator catches every kind of planted mistake (no false negatives)
4. dev and held-out seed sets do not overlap, and the statistics / verdict logic is right
"""
import re

import pytest

from eod_facts import fmt_hm, parse_log, render_report, validate_report
from eod_synth import PROFILES, generate_log
from eval_suite import MAX_GAP, parse_range, summarize, verdict, wilson

SEEDS = range(0, 300)


def tags(errors):
    return {e.split("]")[0].lstrip("[") for e in errors}


# ------------------------------------------------------------ 1. generator ---
def test_generator_is_deterministic():
    assert generate_log(7) == generate_log(7)
    assert generate_log(7)[0] != generate_log(8)[0]


def test_every_profile_is_exercised():
    assert {s % len(PROFILES) for s in SEEDS} == set(range(len(PROFILES)))


@pytest.mark.parametrize("seed", SEEDS)
def test_parser_matches_generator_truth(seed):
    log, truth = generate_log(seed)
    f = parse_log(log)
    assert (f.employee, f.date, f.active_sec, f.idle_sec) == (
        truth["employee"], truth["date"], truth["active_sec"], truth["idle_sec"])
    assert [(c.domain, c.tabs, c.duration) for c in f.chrome] == truth["chrome"]
    assert [(b.reason, b.duration) for b in f.idle_blocks] == truth["idle_blocks"]
    assert list(f.projects) == list(truth["projects"])
    for name, t in truth["projects"].items():
        p = f.projects[name]
        assert {k: [v.added, v.removed, v.edits] for k, v in p.files.items()} == t["files"]
        assert (p.added, p.removed, p.net) == (t["added"], t["removed"], t["net"])
        assert [c.hash for c in p.commits] == t["commits"]
        assert (p.failures_fixed, p.failures_open) == (t["fixed"], t["open"])
        assert sorted(p.fixed_cmds) == sorted(t["fixed_cmds"]) and sorted(p.open_cmds) == sorted(t["open_cmds"])


def test_profiles_produce_the_shapes_they_promise():
    shapes = {}
    for s in SEEDS:
        _, t = generate_log(s)
        shapes.setdefault(s % len(PROFILES), []).append(t)
    assert all(len(t["projects"]) >= 1 and sum(1 for p in t["projects"].values() if p["files"]) == 1
               for t in shapes[1])                                              # single_project
    assert all(not p["commits"] for t in shapes[2] for p in t["projects"].values())      # no_commits
    assert all(not p["files"] for t in shapes[3] for p in t["projects"].values())        # no_edits
    assert all(t["idle_blocks"] == [] for t in shapes[4])                                # no_idle
    assert all(t["chrome"] == [] for t in shapes[5])                                     # no_chrome
    assert all(any(p["net"] < 0 for p in t["projects"].values()) for t in shapes[6])     # negative_net
    assert all(len(t["projects"]) >= 5 for t in shapes[7])                               # large


# ------------------------------------------- 2. no false positives on truth ---
@pytest.mark.parametrize("seed", SEEDS)
def test_validator_accepts_correct_report(seed):
    f = parse_log(generate_log(seed)[0])
    assert validate_report(render_report(f), f) == []


# ----------------------------------------------- 3. no false negatives ---
def _sub(text, old, new):
    assert old in text, f"mutation target missing: {old!r}"
    return text.replace(old, new, 1)


def mutations(report, f):
    """Plant one mistake at a time. Yields (label, mutated_report, expected_tag)."""
    edited = [p for p in f.projects.values() if p.files]
    if edited:
        p = edited[0]
        yield "wrong net", _sub(report, f"(net {p.net:+d})", f"(net {p.net + 7:+d})"), "NET"
        if p.net != 0:
            yield "flipped net sign", _sub(report, f"(net {p.net:+d})", f"(net {-p.net:+d})"), "NET"
        path, st = next(iter(p.files.items()))
        old = f"- `{path}`: +{st.added} / -{st.removed}"
        yield "wrong added lines", _sub(report, old, f"- `{path}`: +{st.added + 3} / -{st.removed}"), "FILE"
        yield "wrong removed lines", _sub(report, old, f"- `{path}`: +{st.added} / -{st.removed + 3}"), "FILE"
        line = next(x for x in report.splitlines() if x.startswith(f"- `{path}`"))
        yield "missing file", report.replace(line + "\n", "", 1), "FILE"
        yield "invented file", _sub(report, line, line + "\n- `src/invented/helpers.ts`: +5 / -1"), "HALLUCINATION"
    for p in f.projects.values():
        issue = next(x for x in report.splitlines() if x.startswith(f"- {p.name}:"))
        n = len(p.commits)
        bad_n = n + 2
        yield (f"wrong commit count ({p.name})",
               report.replace(issue, re.sub(r"\d+ commits?", f"{bad_n} commits", issue, 1), 1), "COMMITS")
        bad_f = p.failures_fixed + p.failures_open + 1
        yield (f"wrong failures fixed ({p.name})",
               report.replace(issue, re.sub(r"\d+ test failures? fixed", f"{bad_f} test failures fixed", issue, 1), 1),
               "FAILURES")
        if p.commits:
            yield f"wrong hash ({p.name})", _sub(report, p.commits[0].hash, "0badf00"), "COMMITS"
    yield "wrong active time", _sub(report, f"{f.active_sec} s ({fmt_hm(f.active_sec)})", "99999 s (27h 46m)"), "ACTIVE"
    yield "wrong idle time", _sub(report, f"{f.idle_sec} s ({fmt_hm(f.idle_sec)})", "88888 s (24h 41m)"), "IDLE"
    yield "invented time of day", _sub(report, "## Activity Summary\n",
                                       "## Activity Summary\n- Longest idle ended at 23:58:59\n"), "HALLUCINATION"
    yield "missing section", _sub(report, "## Activity Summary", "Summary"), "FORMAT"
    yield "echoed prompt", _sub(report, "## Projects & Code Changes", "## Projects & Code Changes (group by project)"), "FORMAT"
    if f.chrome:
        pk = f.peak
        yield "wrong peak tabs", _sub(report, f"{pk.tabs} tabs ({pk.domain}, {pk.duration} s)",
                                      f"{pk.tabs + 4} tabs ({pk.domain}, {pk.duration} s)"), "CHROME"
        yield "wrong peak duration", _sub(report, f"({pk.domain}, {pk.duration} s)",
                                          f"({pk.domain}, {pk.duration + 111} s)"), "CHROME"


@pytest.mark.parametrize("seed", range(0, 100))
def test_validator_catches_every_planted_mistake(seed):
    f = parse_log(generate_log(seed)[0])
    report = render_report(f)
    missed = [label for label, bad, tag in mutations(report, f) if tag not in tags(validate_report(bad, f))]
    assert not missed, f"validator missed: {missed}"


# ------------------------------------------ 4. split and statistics logic ---
def test_dev_and_heldout_seeds_do_not_overlap():
    dev, held = set(parse_range("1-10")), set(parse_range("1000-1019"))
    assert not dev & held
    assert len({generate_log(s)[0] for s in dev | held}) == len(dev | held)  # all distinct logs


def test_wilson_interval():
    lo, hi = wilson(20, 20)
    assert 0.83 < lo < 0.85 and hi == 1.0           # a perfect 20/20 is only ~84% certain
    lo, hi = wilson(0, 0)
    assert (lo, hi) == (0.0, 0.0)
    lo, hi = wilson(18, 20)
    assert 0.69 < lo < 0.71


def _recs(n, passed, name="x"):
    return [{"set": name, "passed": i < passed, "error_tags": [] if i < passed else ["CHROME"],
             "n_errors": 0 if i < passed else 1, "total_s": 30.0} for i in range(n)]


def test_verdict_rules():
    dev = summarize(_recs(10, 10))
    ok, why = verdict(dev, summarize(_recs(20, 20)))
    assert ok and not why
    ok, why = verdict(dev, summarize(_recs(20, 18)))        # 90% but the 95% lower bound is only ~70%
    assert ok == (summarize(_recs(20, 18))["lower"] >= 0.70)
    ok, why = verdict(dev, summarize(_recs(20, 15)))        # 75% held-out
    assert not ok and any("below" in w for w in why)
    ok, why = verdict(summarize(_recs(10, 10)), summarize(_recs(20, 17)))
    assert not ok
    assert verdict(dev, summarize([]))[0] is False
    assert MAX_GAP == 0.15
