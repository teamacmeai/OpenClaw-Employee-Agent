import httpx
from oc_collector.config import CollectorConfig
from oc_collector.models import build_raw_event
from oc_collector.spool import SpoolStorage
from oc_collector.uploader import BatchUploader


def test_uploader_success(tmp_path):
    db_path = tmp_path / "spool.db"
    spool = SpoolStorage(db_path)
    config = CollectorConfig(backend_url="http://testbackend", device_token="dev-tok-123")

    for i in range(3):
        spool.append_event(build_raw_event("file_change", "2026-11-29T10:00:00Z"))

    sent_requests = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        sent_requests.append(request)
        assert request.headers.get("Authorization") == "Bearer dev-tok-123"
        return httpx.Response(202, json={"batch_id": "test", "accepted": 3, "rejected": [], "duplicate": False})

    client = httpx.Client(transport=httpx.MockTransport(handle_request))
    uploader = BatchUploader(config, spool, client=client)

    assert uploader.upload_one_batch() is True
    assert len(sent_requests) == 1
    assert spool.count_unbatched_events() == 0
    assert spool.count_total_events() == 0


def test_uploader_retries_reuse_same_batch_id(tmp_path):
    db_path = tmp_path / "spool.db"
    spool = SpoolStorage(db_path)
    config = CollectorConfig(backend_url="http://testbackend", device_token="tok")

    spool.append_event(build_raw_event("commit", "2026-11-29T10:00:00Z"))

    attempts = 0

    def handle_request(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            # 500 failure
            return httpx.Response(500, text="Internal error")
        return httpx.Response(202, json={"batch_id": "retry-ok", "accepted": 1, "rejected": [], "duplicate": False})

    client = httpx.Client(transport=httpx.MockTransport(handle_request))
    uploader = BatchUploader(config, spool, client=client)

    # First attempt fails
    assert uploader.upload_one_batch() is False
    assert spool.count_pending_batches() == 1
    pending1 = spool.get_oldest_pending_batch()
    assert pending1 is not None
    batch_id_1, _, retry_1, _ = pending1
    assert retry_1 == 1

    # Second attempt succeeds and reuses batch_id_1
    assert uploader.upload_one_batch() is True
    assert spool.count_pending_batches() == 0
    assert spool.count_total_events() == 0


def test_uploader_backoff_calculation():
    config = CollectorConfig()
    spool = SpoolStorage(":memory:")
    uploader = BatchUploader(config, spool, base_backoff=2.0, max_backoff=30.0)

    # Respects Retry-After header
    assert uploader.compute_backoff(retry_count=0, retry_after=12.5) == 12.5

    # Exponential backoff within bounds
    b0 = uploader.compute_backoff(retry_count=0)
    assert 2.0 <= b0 <= 3.0  # 2 + [0..1]

    b2 = uploader.compute_backoff(retry_count=2)
    assert 8.0 <= b2 <= 12.0  # 8 + [0..4]

    b_capped = uploader.compute_backoff(retry_count=10)
    assert 30.0 <= b_capped <= 45.0  # 30 + [0..15]
