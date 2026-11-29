from datetime import datetime, timezone
import logging
from pathlib import Path
import subprocess
import threading
from typing import Dict, List, Optional, Set

from oc_collector.config import CollectorConfig
from oc_collector.containers import CollectorContainerResolver
from oc_collector.models import RawEvent, build_raw_event
from oc_collector.redaction import redact_event_subject_and_attributes, scrub_string
from oc_collector.sources.base import EmitFn, Source
from oc_collector.spool import SpoolStorage

logger = logging.getLogger("oc_collector.sources.git")


class GitCommitSource(Source):
    """Polls git repositories every interval seconds for new commits.

    Emits 'commit' events (7-char hash, branch, message truncated to 100 chars
    and secret-scrubbed, files changed count).
    Persists the last seen commit hash per repo in the spool database.
    """

    def __init__(
        self,
        config: CollectorConfig,
        spool: SpoolStorage,
        resolver: Optional[CollectorContainerResolver] = None,
        poll_interval_seconds: Optional[float] = None,
    ) -> None:
        self.config = config
        self.spool = spool
        self.allowlisted_roots = config.allowlisted_roots or [str(Path.cwd())]
        self.resolver = resolver or CollectorContainerResolver(
            config.container_rules, self.allowlisted_roots
        )
        self.poll_interval = poll_interval_seconds or float(
            config.sampling_intervals.get("git", 30)
        )
        self._stop_event = threading.Event()

    @property
    def name(self) -> str:
        return "git"

    def discover_repos(self) -> List[Path]:
        """Find git repository root paths under allowlisted roots."""
        repos: Set[Path] = set()
        for root_str in self.allowlisted_roots:
            p = Path(root_str).resolve()
            if (p / ".git").is_dir() or (p / ".git").is_file():
                repos.add(p)
                continue
            # Look one level down for multi-repo roots
            try:
                for sub in p.iterdir():
                    if sub.is_dir() and ((sub / ".git").is_dir() or (sub / ".git").is_file()):
                        repos.add(sub)
            except Exception:
                pass
        return sorted(list(repos))

    def _run_git_cmd(self, repo_dir: Path, args: List[str]) -> Optional[str]:
        try:
            res = subprocess.run(
                ["git", "-C", str(repo_dir)] + args,
                capture_output=True,
                text=True,
                check=True,
                timeout=10,
            )
            return res.stdout.strip()
        except Exception as exc:
            logger.debug(f"Git command failed in {repo_dir}: {args} -> {exc}")
            return None

    def get_current_branch(self, repo_dir: Path) -> str:
        branch = self._run_git_cmd(repo_dir, ["rev-parse", "--abbrev-ref", "HEAD"])
        return branch or "unknown"

    def get_current_head(self, repo_dir: Path) -> Optional[str]:
        head = self._run_git_cmd(repo_dir, ["rev-parse", "HEAD"])
        return head if head else None

    def poll_repo(self, repo_dir: Path, emit: EmitFn) -> None:
        repo_str = str(repo_dir)
        last_hash = self.spool.get_repo_last_hash(repo_str)
        current_head = self.get_current_head(repo_dir)

        if not current_head:
            return

        # If repo is seen for the first time
        if not last_hash:
            # Seed with current HEAD so we don't dump the entire historic git log
            self.spool.set_repo_last_hash(repo_str, current_head)
            return

        if current_head == last_hash:
            return

        # Fetch commits since last_hash in chronological order (oldest first)
        log_format = "%H%x1f%aI%x1f%s"
        out = self._run_git_cmd(
            repo_dir,
            ["log", "--reverse", f"--pretty=format:{log_format}", f"{last_hash}..{current_head}"],
        )

        if not out:
            # If revision range was invalid (e.g. rebase), reset to current head
            self.spool.set_repo_last_hash(repo_str, current_head)
            return

        container = self.resolver.resolve(repo_dir)
        branch = self.get_current_branch(repo_dir)

        # Emit project_open if container first time seen
        if self.resolver.mark_active(container):
            open_ev = build_raw_event(
                event_kind="project_open",
                occurred_at=datetime.now(timezone.utc),
                source_type="generic",
                source_name="git-vcs",
                subject=container,
                container=container,
                metrics={},
                attributes={"container": container, "action": "open"},
            )
            emit(open_ev)

        latest_seen_hash = last_hash
        for line in out.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split("\x1f")
            if len(parts) < 3:
                continue
            full_hash, iso_date, message = parts[0], parts[1], parts[2]
            short_hash = full_hash[:7]

            # Count files changed in this commit
            stat_out = self._run_git_cmd(
                repo_dir, ["show", "--stat", "--oneline", full_hash]
            )
            files_changed = 1
            if stat_out:
                # Last line typically: "X files changed, Y insertions(+), Z deletions(-)"
                lines = stat_out.splitlines()
                if len(lines) > 1 and "file" in lines[-1]:
                    try:
                        files_changed = int(lines[-1].split("file")[0].strip())
                    except ValueError:
                        files_changed = 1

            # Message truncated to 100 chars and secret-scrubbed
            scrubbed_msg = scrub_string(message[:100])

            attrs = {
                "hash": short_hash,
                "branch": branch,
                "message": scrubbed_msg,
                "project": container,
            }

            clean_subject, clean_attrs = redact_event_subject_and_attributes(
                short_hash, attrs
            )

            ev = build_raw_event(
                event_kind="commit",
                occurred_at=iso_date,
                source_type="generic",
                source_name="git-vcs",
                duration_seconds=0.0,
                subject=clean_subject or short_hash,
                container=container,
                metrics={"files_changed": float(files_changed)},
                attributes=clean_attrs,
            )
            emit(ev)
            latest_seen_hash = full_hash

        # Update last seen hash in spool
        self.spool.set_repo_last_hash(repo_str, latest_seen_hash)

    def start(self, emit: EmitFn) -> None:
        self._stop_event.clear()
        logger.info("GitCommitSource started.")

        while not self._stop_event.is_set():
            repos = self.discover_repos()
            for r in repos:
                if self._stop_event.is_set():
                    break
                try:
                    self.poll_repo(r, emit)
                except Exception as exc:
                    logger.debug(f"Error polling git repo {r}: {exc}")

            self._stop_event.wait(self.poll_interval)

    def stop(self) -> None:
        self._stop_event.set()
        logger.info("GitCommitSource stopped.")
