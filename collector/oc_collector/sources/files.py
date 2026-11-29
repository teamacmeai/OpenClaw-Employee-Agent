from collections import OrderedDict
from datetime import datetime, timezone
import difflib
import logging
import os
from pathlib import Path
import threading
import time
from typing import Dict, List, Optional, Tuple

try:
    from watchdog.events import FileSystemEvent, FileSystemEventHandler
    from watchdog.observers import Observer
except ImportError:
    FileSystemEvent = object  # type: ignore
    FileSystemEventHandler = object  # type: ignore
    Observer = None  # type: ignore

from oc_collector.config import CollectorConfig
from oc_collector.containers import CollectorContainerResolver
from oc_collector.models import RawEvent, build_raw_event
from oc_collector.redaction import (
    is_denylisted_path,
    is_sensitive_subject,
    redact_event_subject_and_attributes,
)
from oc_collector.sources.base import EmitFn, Source

logger = logging.getLogger("oc_collector.sources.files")

MAX_LRU_ENTRIES = 200
MAX_DIFF_FILE_BYTES = 1024 * 1024  # 1 MB


class FileLRUCache:
    """In-memory LRU tracking last-seen file lines for calculating line deltas.

    Caps at ~200 files. Only text files up to 1 MB are kept. File contents are
    NEVER written to disk or transmitted.
    """

    def __init__(self, capacity: int = MAX_LRU_ENTRIES) -> None:
        self.capacity = capacity
        self.cache: OrderedDict[str, List[str]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, path: str) -> Optional[List[str]]:
        with self._lock:
            if path in self.cache:
                self.cache.move_to_end(path)
                return self.cache[path]
            return None

    def put(self, path: str, lines: List[str]) -> None:
        with self._lock:
            if path in self.cache:
                self.cache.move_to_end(path)
            self.cache[path] = lines
            if len(self.cache) > self.capacity:
                self.cache.popitem(last=False)

    def remove(self, path: str) -> None:
        with self._lock:
            self.cache.pop(path, None)


def compute_line_deltas(
    old_lines: Optional[List[str]], new_lines: List[str]
) -> Tuple[int, int]:
    """Compute (lines_added, lines_removed) using difflib sequence matcher.

    Only counts are returned.
    """
    if old_lines is None:
        return len(new_lines), 0

    matcher = difflib.SequenceMatcher(None, old_lines, new_lines)
    added = 0
    removed = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "replace":
            removed += i2 - i1
            added += j2 - j1
        elif tag == "delete":
            removed += i2 - i1
        elif tag == "insert":
            added += j2 - j1
    return added, removed


class FileChangeAccumulator:
    """Thread-safe debounce and coalesce accumulator per relative path.

    Debounces changes for 2 seconds and coalesces edits into a single file_change event.
    """

    def __init__(
        self,
        emit: EmitFn,
        resolver: CollectorContainerResolver,
        lru: FileLRUCache,
        denylist: List[str],
        debounce_seconds: float = 2.0,
    ) -> None:
        self.emit = emit
        self.resolver = resolver
        self.lru = lru
        self.denylist = denylist
        self.debounce_seconds = debounce_seconds
        self.pending: Dict[str, Dict] = {}
        self._lock = threading.Lock()

    def record_change(
        self,
        full_path: Path,
        change_type: str,
        occurred_at: Optional[datetime] = None,
    ) -> None:
        now = occurred_at or datetime.now(timezone.utc)
        path_str = str(full_path.resolve())

        # Resolve container and relative path
        container = self.resolver.resolve(full_path)
        rel_path = self.resolver.get_relative_path(full_path)

        # Check denylist and sensitivity on both relative path and full path components
        norm_path = path_str.replace("\\", "/")
        if (
            is_denylisted_path(rel_path, self.denylist)
            or is_denylisted_path(norm_path, self.denylist)
            or is_sensitive_subject(rel_path)
            or is_sensitive_subject(norm_path)
        ):
            return

        # Emit project_open if container first time seen
        if self.resolver.mark_active(container):
            open_ev = build_raw_event(
                event_kind="project_open",
                occurred_at=now,
                source_type="file_activity",
                source_name="file-watcher",
                subject=container,
                container=container,
                metrics={},
                attributes={"container": container, "action": "open"},
            )
            self.emit(open_ev)

        # Read new lines if file exists and is under 1 MB
        new_lines: Optional[List[str]] = None
        if change_type != "delete" and full_path.is_file():
            try:
                if full_path.stat().st_size <= MAX_DIFF_FILE_BYTES:
                    with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                        new_lines = f.read().splitlines()
            except Exception:
                new_lines = None

        with self._lock:
            key = f"{container}:{rel_path}"
            if key not in self.pending:
                self.pending[key] = {
                    "container": container,
                    "rel_path": rel_path,
                    "full_path": path_str,
                    "change_types": [change_type],
                    "first_seen": now,
                    "last_seen": time.time(),
                    "edit_count": 1,
                    "new_lines": new_lines,
                }
            else:
                entry = self.pending[key]
                entry["last_seen"] = time.time()
                entry["edit_count"] += 1
                entry["change_types"].append(change_type)
                if new_lines is not None:
                    entry["new_lines"] = new_lines

    def flush_expired(self, force: bool = False) -> None:
        now = time.time()
        to_emit = []

        with self._lock:
            keys = list(self.pending.keys())
            for key in keys:
                entry = self.pending[key]
                if force or (now - entry["last_seen"] >= self.debounce_seconds):
                    to_emit.append(self.pending.pop(key))

        for item in to_emit:
            self._emit_coalesced(item)

    def _emit_coalesced(self, item: Dict) -> None:
        rel_path = item["rel_path"]
        container = item["container"]
        full_path_str = item["full_path"]
        change_types = item["change_types"]
        edit_count = item["edit_count"]
        first_seen = item["first_seen"]
        new_lines = item.get("new_lines")

        # Determine overall change_type
        if "delete" in change_types and change_types[-1] == "delete":
            final_type = "delete"
        elif "create" in change_types and "delete" not in change_types:
            final_type = "create"
        else:
            final_type = "modify"

        old_lines = self.lru.get(full_path_str)
        if final_type == "delete":
            added = 0
            removed = len(old_lines) if old_lines else 0
            self.lru.remove(full_path_str)
        elif new_lines is not None:
            added, removed = compute_line_deltas(old_lines, new_lines)
            self.lru.put(full_path_str, new_lines)
        else:
            added = 0
            removed = 0

        # Clean subject and attributes through redaction
        ext = Path(rel_path).suffix.lstrip(".")
        attrs = {
            "change_type": final_type,
            "extension": ext,
        }
        clean_subject, clean_attrs = redact_event_subject_and_attributes(rel_path, attrs)
        if clean_subject is None:
            return

        ev = build_raw_event(
            event_kind="file_change",
            occurred_at=first_seen,
            source_type="file_activity",
            source_name="file-watcher",
            duration_seconds=0.0,
            subject=clean_subject,
            container=container,
            metrics={
                "lines_added": float(added),
                "lines_removed": float(removed),
                "lines_changed": float(added + removed),
                "edit_count": float(edit_count),
            },
            attributes=clean_attrs,
        )
        self.emit(ev)


class WatchdogHandler(FileSystemEventHandler):
    """Watches watchdog filesystem events and forwards to accumulator."""

    def __init__(self, accumulator: FileChangeAccumulator) -> None:
        super().__init__()
        self.accumulator = accumulator

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.accumulator.record_change(Path(event.src_path), "create")

    def on_modified(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.accumulator.record_change(Path(event.src_path), "modify")

    def on_deleted(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.accumulator.record_change(Path(event.src_path), "delete")

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.accumulator.record_change(Path(event.src_path), "delete")
            if hasattr(event, "dest_path") and event.dest_path:
                self.accumulator.record_change(Path(event.dest_path), "create")


class FileWatcherSource(Source):
    """Watches allowlisted roots for file changes using watchdog observer."""

    def __init__(
        self,
        config: CollectorConfig,
        resolver: Optional[CollectorContainerResolver] = None,
        debounce_seconds: float = 2.0,
    ) -> None:
        self.config = config
        self.allowlisted_roots = config.allowlisted_roots or [str(Path.cwd())]
        self.resolver = resolver or CollectorContainerResolver(
            config.container_rules, self.allowlisted_roots
        )
        self.lru = FileLRUCache(capacity=MAX_LRU_ENTRIES)
        self.debounce_seconds = debounce_seconds
        self.accumulator: Optional[FileChangeAccumulator] = None
        self._observer: Optional[Observer] = None
        self._stop_event = threading.Event()
        self._timer_thread: Optional[threading.Thread] = None

    @property
    def name(self) -> str:
        return "files"

    def start(self, emit: EmitFn) -> None:
        self._stop_event.clear()
        self.accumulator = FileChangeAccumulator(
            emit=emit,
            resolver=self.resolver,
            lru=self.lru,
            denylist=self.config.denylist,
            debounce_seconds=self.debounce_seconds,
        )

        if Observer is None:
            logger.warning("watchdog is not installed or available. FileWatcherSource cannot observe roots.")
            return

        self._observer = Observer()
        handler = WatchdogHandler(self.accumulator)

        valid_roots = 0
        for root_str in self.allowlisted_roots:
            p = Path(root_str).resolve()
            if p.is_dir():
                self._observer.schedule(handler, str(p), recursive=True)
                valid_roots += 1
                logger.info(f"FileWatcherSource observing: {p}")

        if valid_roots == 0:
            logger.warning("No valid allowlisted roots found to observe.")

        self._observer.start()

        # Start background timer to flush expired debounced changes
        def debounce_worker() -> None:
            while not self._stop_event.is_set():
                if self._stop_event.wait(0.5):
                    break
                if self.accumulator:
                    self.accumulator.flush_expired()

        self._timer_thread = threading.Thread(target=debounce_worker, daemon=True, name="FileWatcherDebounce")
        self._timer_thread.start()

        logger.info("FileWatcherSource started.")
        while not self._stop_event.is_set():
            self._stop_event.wait(1.0)

    def stop(self) -> None:
        self._stop_event.set()
        if self._observer:
            try:
                self._observer.stop()
                self._observer.join(timeout=2.0)
            except Exception:
                pass
        if self._timer_thread:
            self._timer_thread.join(timeout=2.0)
        if self.accumulator:
            self.accumulator.flush_expired(force=True)
        logger.info("FileWatcherSource stopped.")
