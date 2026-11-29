from pathlib import Path
import shutil
import subprocess
import pytest

from oc_collector.config import CollectorConfig
from oc_collector.containers import CollectorContainerResolver
from oc_collector.models import RawEvent
from oc_collector.sources.git import GitCommitSource
from oc_collector.spool import SpoolStorage


def has_git() -> bool:
    return shutil.which("git") is not None


@pytest.mark.skipif(not has_git(), reason="git executable not found in PATH")
def test_git_commit_source_polling_and_secret_scrubbing(tmp_path):
    # Initialize a temporary git repository
    repo_dir = tmp_path / "test-repo"
    repo_dir.mkdir()

    def run_git(*args):
        subprocess.run(
            ["git", "-C", str(repo_dir)] + list(args),
            check=True,
            capture_output=True,
            text=True,
        )

    run_git("init")
    run_git("config", "user.email", "dev@example.com")
    run_git("config", "user.name", "Developer")

    # Initial commit (seeded)
    f1 = repo_dir / "file1.txt"
    f1.write_text("initial commit\n")
    run_git("add", ".")
    run_git("commit", "-m", "Initial commit")

    spool = SpoolStorage(tmp_path / "spool.db")
    config = CollectorConfig(allowlisted_roots=[str(tmp_path)])
    resolver = CollectorContainerResolver(allowlisted_roots=[str(tmp_path)])

    source = GitCommitSource(config, spool, resolver=resolver)

    emitted = []

    def fake_emit(ev: RawEvent):
        emitted.append(ev)

    # First poll: seeds last seen hash, emits nothing historical
    source.poll_repo(repo_dir, fake_emit)
    assert len(emitted) == 0

    # Make second commit containing a secret token in message
    f2 = repo_dir / "file2.txt"
    f2.write_text("second file\n")
    run_git("add", ".")
    run_git("commit", "-m", "Add file2 with token ghp_123456789012345678901234567890abcdef")

    # Second poll: should pick up commit
    source.poll_repo(repo_dir, fake_emit)

    # Verify emitted events
    kinds = [e.payload["event_kind"] for e in emitted]
    assert "commit" in kinds

    commit_events = [e for e in emitted if e.payload["event_kind"] == "commit"]
    assert len(commit_events) == 1

    ev = commit_events[0]
    payload = ev.payload
    assert payload["container"] == "test-repo"
    assert len(payload["subject"]) == 7  # 7-char hash
    assert payload["metrics"]["files_changed"] >= 1.0

    attrs = payload["attributes"]
    assert attrs["hash"] == payload["subject"]
    assert "[REDACTED_SECRET]" in attrs["message"]
    assert "ghp_" not in attrs["message"]

    # Verify no raw contents leaked
    assert "content" not in payload
    assert "diff" not in payload

    # Third poll without new commits: should emit nothing
    emitted.clear()
    source.poll_repo(repo_dir, fake_emit)
    assert len(emitted) == 0
