from pathlib import Path
from oc_collector.models import RawEvent
from oc_collector.sources.replay import ReplaySource

try:
    from eval.log_to_events import log_to_raw_events
except ImportError:
    from log_to_events import log_to_raw_events


def test_replay_source_matches_log_to_events(tmp_path):
    log_file = Path("eval/logs/alice_2026-11-25.log")
    if not log_file.is_file():
        # Fallback to root or parent path if running from collector/
        log_file = Path("../eval/logs/alice_2026-11-25.log")

    expected_dicts = log_to_raw_events(log_file.read_text(encoding="utf-8"))

    emitted_events = []

    def emit(ev: RawEvent):
        emitted_events.append(ev)

    source = ReplaySource(log_file, speed=0.0)
    source.start(emit)

    assert len(emitted_events) == len(expected_dicts)
    for ev, expected in zip(emitted_events, expected_dicts):
        assert ev.source_type == expected["source_type"]
        assert ev.source_name == expected["source_name"]
        assert ev.payload["event_kind"] == expected["payload"]["event_kind"]
        assert ev.payload["occurred_at"] == expected["payload"]["occurred_at"]
