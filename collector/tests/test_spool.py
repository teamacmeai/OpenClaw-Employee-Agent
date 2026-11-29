from oc_collector.models import build_raw_event
from oc_collector.spool import SpoolStorage


def test_spool_append_and_size_cap_eviction(tmp_path):
    db_path = tmp_path / "test_spool.db"
    # Spool with cap of 5 events
    spool = SpoolStorage(db_path, size_cap=5)

    for i in range(10):
        ev = build_raw_event(
            event_kind="file_change",
            occurred_at="2026-11-29T10:00:00Z",
            attributes={"seq": i},
        )
        spool.append_event(ev)

    assert spool.count_unbatched_events() == 5
    preview = spool.get_preview_events(limit=10)
    assert len(preview) == 5
    # Oldest 5 (0..4) should have been evicted; remaining are 5..9
    seqs = [p.payload["attributes"]["seq"] for p in preview]
    assert seqs == [5, 6, 7, 8, 9]


def test_spool_create_and_mark_batch_sent(tmp_path):
    db_path = tmp_path / "test_spool.db"
    spool = SpoolStorage(db_path, size_cap=100)

    for i in range(4):
        ev = build_raw_event(
            event_kind="commit",
            occurred_at="2026-11-29T10:00:00Z",
            attributes={"idx": i},
        )
        spool.append_event(ev)

    assert spool.count_unbatched_events() == 4
    assert spool.count_pending_batches() == 0

    # Create batch of 3 events
    events = spool.create_batch(batch_id="b-1", sent_at_str="2026-11-29T10:05:00Z", max_events=3)
    assert events is not None
    assert len(events) == 3
    assert spool.count_unbatched_events() == 1
    assert spool.count_pending_batches() == 1

    pending = spool.get_oldest_pending_batch()
    assert pending is not None
    batch_id, sent_at, retry_count, p_events = pending
    assert batch_id == "b-1"
    assert retry_count == 0
    assert len(p_events) == 3

    # Mark sent
    spool.mark_batch_sent("b-1")
    assert spool.count_pending_batches() == 0
    assert spool.count_unbatched_events() == 1
    assert spool.count_total_events() == 1
