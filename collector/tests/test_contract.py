import json
from pathlib import Path
from oc_collector.models import build_raw_event


def test_events_match_ph04_ingest_fixtures():
    fixtures_path = Path("fixtures/ingest_batches.json")
    if not fixtures_path.is_file():
        fixtures_path = Path("../fixtures/ingest_batches.json")

    batches = json.loads(fixtures_path.read_text(encoding="utf-8"))
    assert len(batches) > 0

    # Ensure our collector RawEvent / build_raw_event produces compliant structures
    for batch in batches:
        for ev_data in batch["events"]:
            raw_payload = ev_data["payload"]
            built_event = build_raw_event(
                event_kind=raw_payload.get("event_kind", "unknown"),
                occurred_at=raw_payload.get("occurred_at", "2026-11-29T10:00:00Z"),
                source_type=ev_data["source_type"],
                source_name=ev_data["source_name"],
                duration_seconds=raw_payload.get("duration_seconds", 0.0),
                subject=raw_payload.get("subject"),
                container=raw_payload.get("container"),
                metrics=raw_payload.get("metrics"),
                attributes=raw_payload.get("attributes"),
            )
            # Verify built event dict contains standard keys
            assert "event_id" in built_event.payload
            assert built_event.payload["event_kind"] == raw_payload.get("event_kind", "unknown")
            assert built_event.source_type == ev_data["source_type"]
            assert built_event.source_name == ev_data["source_name"]
