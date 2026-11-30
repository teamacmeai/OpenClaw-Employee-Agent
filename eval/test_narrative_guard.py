"""Mutation tests and validation tests for validate_narrative."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

try:
    from app.schemas.day_facts import (
        CommitModel,
        DayFacts,
        FileStatModel,
        ProjectFactsModel,
    )
    from eval.narrative_guard import validate_narrative
except ModuleNotFoundError:
    repo_root = Path(__file__).resolve().parent.parent
    backend_dir = repo_root / "backend"
    eval_dir = repo_root / "eval"
    for p in (str(backend_dir), str(eval_dir), str(repo_root)):
        if p not in sys.path:
            sys.path.insert(0, p)
    from app.schemas.day_facts import (
        CommitModel,
        DayFacts,
        FileStatModel,
        ProjectFactsModel,
    )
    try:
        from eval.narrative_guard import validate_narrative
    except ModuleNotFoundError:
        from narrative_guard import validate_narrative


@pytest.fixture
def sample_facts() -> DayFacts:
    return DayFacts(
        employee="Bob Vance",
        date="2026-11-25",
        active_sec=18000,  # 5 hours
        idle_sec=3600,     # 1 hour
        total_commits=2,
        total_fixed=1,
        total_open=0,
        projects={
            "backend": ProjectFactsModel(
                name="backend",
                files={
                    "app/main.py": FileStatModel(added=15, removed=5, edits=2),
                    "tests/test_main.py": FileStatModel(added=20, removed=0, edits=1),
                },
                commits=[
                    CommitModel(hash="a1b2c3d", branch="main", message="feat: add routes"),
                    CommitModel(hash="e4f5a6b", branch="main", message="test: add coverage"),
                ],
                failures_fixed=1,
                failures_open=0,
                added=35,
                removed=5,
                net=30,
            )
        },
    )


def test_valid_grounded_narrative(sample_facts: DayFacts):
    narrative = (
        "Bob Vance worked on backend for 5 hours with 1 hour idle on 2026-11-25. "
        "He contributed 2 commits including a1b2c3d and e4f5a6b on branch main. "
        "Files modified include app/main.py and test_main.py with 30 net lines added. "
        "One unit test failure was fixed."
    )
    errors = validate_narrative(narrative, sample_facts)
    assert not errors, f"Expected valid narrative, got errors: {errors}"


def test_mutation_word_count_limit(sample_facts: DayFacts):
    # Narrative exceeding 120 words
    long_narrative = "Bob Vance worked on backend today. " + " ".join(["word"] * 125)
    errors = validate_narrative(long_narrative, sample_facts)
    assert any("exceeds 120 words" in e for e in errors)


def test_mutation_headings_and_lists(sample_facts: DayFacts):
    with_heading = "# EOD Summary\nBob Vance worked on backend for 5 hours."
    errors = validate_narrative(with_heading, sample_facts)
    assert any("Heading not allowed" in e for e in errors)

    with_bullet = "Bob Vance worked on backend:\n- fixed 1 failure\n- made 2 commits"
    errors = validate_narrative(with_bullet, sample_facts)
    assert any("List bullet not allowed" in e for e in errors)

    with_number_list = "1. Bob worked for 5 hours.\n2. He made 2 commits."
    errors = validate_narrative(with_number_list, sample_facts)
    assert any("Numbered list not allowed" in e for e in errors)


def test_mutation_hallucinated_commit_hash(sample_facts: DayFacts):
    narrative = "Bob pushed commit 9f8e7d6 to main today."
    errors = validate_narrative(narrative, sample_facts)
    assert any("Ungrounded commit hash: 9f8e7d6" in e for e in errors)


def test_mutation_hallucinated_file(sample_facts: DayFacts):
    narrative = "Bob modified unknown_module.py and app/main.py today."
    errors = validate_narrative(narrative, sample_facts)
    assert any("Ungrounded file: unknown_module.py" in e for e in errors)


def test_mutation_hallucinated_number(sample_facts: DayFacts):
    narrative = "Bob resolved 42 tickets and made 99 commits."
    errors = validate_narrative(narrative, sample_facts)
    assert any("Ungrounded number: 42" in e for e in errors)
    assert any("Ungrounded number: 99" in e for e in errors)


def test_mutation_hallucinated_time(sample_facts: DayFacts):
    narrative = "Bob took a lunch break at 14:35:00."
    errors = validate_narrative(narrative, sample_facts)
    assert any("Ungrounded time: 14:35:00" in e for e in errors)
