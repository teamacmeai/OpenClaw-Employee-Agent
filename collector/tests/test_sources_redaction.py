import json
from pathlib import Path
from oc_collector.containers import CollectorContainerResolver
from oc_collector.config import ContainerRule
from oc_collector.redaction import (
    is_denylisted_path,
    is_sensitive_subject,
    redact_event_subject_and_attributes,
    scrub_string,
)


def test_shared_redaction_cases_fixtures():
    fixtures_path = (
        Path(__file__).resolve().parents[2] / "fixtures" / "redaction_cases.json"
    )
    assert fixtures_path.is_file(), f"Missing fixtures file: {fixtures_path}"

    with open(fixtures_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Sensitive subjects
    for sub in data.get("sensitive_subjects", []):
        assert is_sensitive_subject(sub), f"Expected sensitive: {sub}"
        assert is_denylisted_path(sub), f"Expected denylisted: {sub}"

    # Allowed subjects
    for sub in data.get("allowed_subjects", []):
        assert not is_sensitive_subject(sub), f"Expected allowed: {sub}"
        assert not is_denylisted_path(sub), f"Expected not denylisted: {sub}"

    # Denylist paths
    for path in data.get("denylist_paths", []):
        assert is_denylisted_path(path), f"Expected denylisted: {path}"

    # Secret scrubbing
    for case in data.get("secret_scrubbing", []):
        scrubbed = scrub_string(case["input"])
        assert case["expected_contains"] in scrubbed


def test_redact_attributes_scrubbing():
    attrs = {
        "commit_msg": "Fix bug with token ghp_123456789012345678901234567890abcdef",
        "count": 5,
        "clean": "hello world",
    }
    subj, cleaned = redact_event_subject_and_attributes("src/app.py", attrs)
    assert subj == "src/app.py"
    assert "[REDACTED_SECRET]" in cleaned["commit_msg"]
    assert "ghp_" not in cleaned["commit_msg"]
    assert cleaned["count"] == 5
    assert cleaned["clean"] == "hello world"

    # Sensitive subject dropped
    subj, cleaned = redact_event_subject_and_attributes(".env", attrs)
    assert subj is None


def test_collector_container_resolver(tmp_path):
    rules = [
        ContainerRule(name="frontend-app", match_path="web/client"),
    ]
    # Create git repo inside tmp_path
    git_repo = tmp_path / "my-service"
    git_repo.mkdir()
    (git_repo / ".git").mkdir()

    # Create subfolder inside git repo
    sub = git_repo / "pkg" / "util"
    sub.mkdir(parents=True)
    file_in_git = sub / "helper.go"
    file_in_git.touch()

    resolver = CollectorContainerResolver(
        container_rules=rules, allowlisted_roots=[str(tmp_path)]
    )

    # 1. Config rule match
    web_file = tmp_path / "web" / "client" / "src" / "index.js"
    assert resolver.resolve(web_file) == "frontend-app"

    # 2. Git repo name
    assert resolver.resolve(file_in_git) == "my-service"
    assert resolver.get_relative_path(file_in_git) == "pkg/util/helper.go"

    # 3. Allowlisted root first folder
    other_folder = tmp_path / "docs" / "guide.md"
    assert resolver.resolve(other_folder) == "docs"
    assert resolver.get_relative_path(other_folder) == "guide.md"

    # Mark active tracking
    assert resolver.mark_active("my-service") is True
    assert resolver.mark_active("my-service") is False
