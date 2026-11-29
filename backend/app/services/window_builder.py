from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4
from pydantic import BaseModel, Field


class WindowItem(BaseModel):
    event_kind: str
    source_type: str
    source_name: str
    subject: Optional[str] = None
    container: Optional[str] = None
    count: int = 1
    duration_seconds: float = 0.0
    metrics: Dict[str, float] = Field(default_factory=dict)
    attributes: Dict[str, Any] = Field(default_factory=dict)


class BuiltWindow(BaseModel):
    window_start: datetime
    window_end: datetime
    active_seconds: float
    idle_seconds: float
    items: List[Dict[str, Any]]


class WindowBuilder:
    """Builds aligned activity windows from a sequence of canonical events.

    - Windows aligned to WINDOW_MINUTES boundaries (e.g. :00, :15, :30, :45).
    - Deduplicates repeat events within DEDUP_SECONDS.
    - Caps items in a window at 200.
    - Aggregates by kind, source, subject and container, keeping each commit and command_run distinct.
    """

    def __init__(
        self,
        window_minutes: int = 15,
        dedup_seconds: float = 5.0,
        max_items: int = 200,
    ) -> None:
        self.window_minutes = window_minutes
        self.dedup_seconds = dedup_seconds
        self.max_items = max_items

    def align_window_start(self, dt: datetime) -> datetime:
        """Floor datetime to the nearest aligned window boundary."""
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        minutes = dt.minute - (dt.minute % self.window_minutes)
        return dt.replace(minute=minutes, second=0, microsecond=0)

    def deduplicate(self, events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Deduplicate repeated events within dedup_seconds window.

        Two events are repeats if they share source_type, source_name, event_kind,
        subject, container and occur within dedup_seconds of each other.
        """
        deduped: List[Dict[str, Any]] = []
        last_seen: Dict[tuple, datetime] = {}

        for ev in events:
            occurred = ev["occurred_at"]
            if occurred.tzinfo is None:
                occurred = occurred.replace(tzinfo=timezone.utc)

            # Never deduplicate commits or command runs
            if ev["event_kind"] in ("commit", "command_run"):
                deduped.append(ev)
                continue

            key = (
                ev["source_type"],
                ev["source_name"],
                ev["event_kind"],
                ev.get("subject"),
                ev.get("container"),
            )
            prev_time = last_seen.get(key)
            if prev_time and (occurred - prev_time).total_seconds() < self.dedup_seconds:
                continue

            last_seen[key] = occurred
            deduped.append(ev)

        return deduped

    def build_windows(
        self,
        events: List[Dict[str, Any]],
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> List[BuiltWindow]:
        """Aggregate events into aligned windows."""
        if not events:
            return []

        # Sort and deduplicate
        sorted_events = sorted(events, key=lambda e: e["occurred_at"])
        clean_events = self.deduplicate(sorted_events)
        if not clean_events:
            return []

        # Determine overall span
        earliest = clean_events[0]["occurred_at"]
        latest = clean_events[-1]["occurred_at"]

        first_window_start = self.align_window_start(start_time or earliest)
        last_window_end = self.align_window_start(end_time or latest) + timedelta(
            minutes=self.window_minutes
        )

        step = timedelta(minutes=self.window_minutes)
        curr_window_start = first_window_start

        event_idx = 0
        total_events = len(clean_events)
        built_windows: List[BuiltWindow] = []

        while curr_window_start < last_window_end:
            curr_window_end = curr_window_start + step

            # Collect events belonging to [curr_window_start, curr_window_end)
            window_events: List[Dict[str, Any]] = []
            while (
                event_idx < total_events
                and clean_events[event_idx]["occurred_at"] < curr_window_end
            ):
                ev = clean_events[event_idx]
                if ev["occurred_at"] >= curr_window_start:
                    window_events.append(ev)
                event_idx += 1

            if window_events:
                window = self._aggregate_window(
                    curr_window_start, curr_window_end, window_events
                )
                built_windows.append(window)

            curr_window_start = curr_window_end

        return built_windows

    def _aggregate_window(
        self,
        window_start: datetime,
        window_end: datetime,
        events: List[Dict[str, Any]],
    ) -> BuiltWindow:
        active_sec = 0.0
        idle_sec = 0.0

        # Aggregation map: key -> dict
        aggregated_items: Dict[tuple, Dict[str, Any]] = {}
        distinct_items: List[Dict[str, Any]] = []

        for ev in events:
            dur = float(ev.get("duration_seconds", 0.0) or 0.0)
            kind = ev["event_kind"]

            if kind == "idle_block":
                idle_sec += dur
            else:
                active_sec += dur

            metrics = ev.get("metrics") or {}
            attrs = ev.get("attributes") or {}

            # Distinct events
            if kind in ("commit", "command_run"):
                item_dict = {
                    "event_kind": kind,
                    "source_type": ev["source_type"],
                    "source_name": ev["source_name"],
                    "subject": ev.get("subject"),
                    "container": ev.get("container"),
                    "count": 1,
                    "duration_seconds": dur,
                    "metrics": dict(metrics),
                    "attributes": dict(attrs),
                }
                distinct_items.append(item_dict)
            else:
                key = (
                    kind,
                    ev["source_type"],
                    ev["source_name"],
                    ev.get("subject"),
                    ev.get("container"),
                )
                if key not in aggregated_items:
                    aggregated_items[key] = {
                        "event_kind": kind,
                        "source_type": ev["source_type"],
                        "source_name": ev["source_name"],
                        "subject": ev.get("subject"),
                        "container": ev.get("container"),
                        "count": 1,
                        "duration_seconds": dur,
                        "metrics": {k: float(v) for k, v in metrics.items()},
                        "attributes": dict(attrs),
                    }
                else:
                    target = aggregated_items[key]
                    target["count"] += 1
                    target["duration_seconds"] += dur
                    for mk, mv in metrics.items():
                        target["metrics"][mk] = target["metrics"].get(mk, 0.0) + float(mv)

        all_items = list(aggregated_items.values()) + distinct_items

        # Cap items at max_items
        if len(all_items) > self.max_items:
            all_items = all_items[: self.max_items]

        return BuiltWindow(
            window_start=window_start,
            window_end=window_end,
            active_seconds=active_sec,
            idle_seconds=idle_sec,
            items=all_items,
        )
