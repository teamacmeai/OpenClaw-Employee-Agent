from datetime import datetime, timezone
import logging
import random
import time
from typing import Optional
from uuid import uuid4
import httpx

from oc_collector.config import CollectorConfig
from oc_collector.models import IngestBatch, RawEvent
from oc_collector.spool import SpoolStorage

logger = logging.getLogger("oc_collector.uploader")


class BatchUploader:
    """Batcher and uploader that delivers spooled events to the ingest endpoint."""

    def __init__(
        self,
        config: CollectorConfig,
        spool: SpoolStorage,
        client: Optional[httpx.Client] = None,
        base_backoff: float = 1.0,
        max_backoff: float = 60.0,
    ) -> None:
        self.config = config
        self.spool = spool
        self.client = client
        self.base_backoff = base_backoff
        self.max_backoff = max_backoff

    def compute_backoff(self, retry_count: int, retry_after: Optional[float] = None) -> float:
        if retry_after is not None and retry_after > 0:
            return float(retry_after)
        backoff = min(self.max_backoff, self.base_backoff * (2 ** retry_count))
        jitter = random.uniform(0.0, 0.5 * backoff)
        return backoff + jitter

    def _get_client(self) -> httpx.Client:
        if self.client is not None:
            return self.client
        return httpx.Client(timeout=15.0)

    def upload_one_batch(self) -> bool:
        """Attempt to upload the oldest pending batch or create a new batch from unbatched events.

        Returns True if a batch was successfully uploaded, False otherwise.
        """
        pending = self.spool.get_oldest_pending_batch()
        if pending is None:
            # Try to create a new batch from unbatched events
            if self.spool.count_unbatched_events() == 0:
                return False
            batch_id = str(uuid4())
            sent_at_str = datetime.now(timezone.utc).isoformat()
            events = self.spool.create_batch(batch_id, sent_at_str, max_events=500)
            if not events:
                return False
            retry_count = 0
        else:
            batch_id, sent_at_str, retry_count, events = pending

        ingest_batch = IngestBatch(
            schema_version="1.0",
            batch_id=batch_id,
            sent_at=datetime.fromisoformat(sent_at_str.replace("Z", "+00:00")),
            events=events,
        )

        url = f"{self.config.backend_url.rstrip('/')}/v1/ingest"
        headers = {
            "Authorization": f"Bearer {self.config.device_token}",
            "Content-Type": "application/json",
        }

        # Privacy guard: log only counts and batch_id, NEVER payloads
        logger.info("Uploading batch_id=%s with count=%d (attempt=%d)", batch_id, len(events), retry_count + 1)

        client = self._get_client()
        should_close = self.client is None

        try:
            resp = client.post(
                url,
                headers=headers,
                json=ingest_batch.model_dump(mode="json"),
            )
            if resp.status_code == 202:
                data = resp.json()
                logger.info("Batch %s accepted=%d rejected=%d duplicate=%s", batch_id, data.get("accepted", 0), len(data.get("rejected", [])), data.get("duplicate", False))
                self.spool.mark_batch_sent(batch_id)
                return True
            elif resp.status_code == 429:
                retry_after_hdr = resp.headers.get("Retry-After")
                retry_after_val: Optional[float] = None
                if retry_after_hdr:
                    try:
                        retry_after_val = float(retry_after_hdr)
                    except ValueError:
                        pass
                delay = self.compute_backoff(retry_count, retry_after=retry_after_val)
                logger.warning("Rate limited (429) on batch %s, backoff=%.2fs", batch_id, delay)
                self.spool.record_batch_retry(batch_id)
                return False
            elif 500 <= resp.status_code < 600:
                delay = self.compute_backoff(retry_count)
                logger.warning("Server error (%d) on batch %s, backoff=%.2fs", resp.status_code, batch_id, delay)
                self.spool.record_batch_retry(batch_id)
                return False
            else:
                logger.error("Unexpected status %d on batch %s", resp.status_code, batch_id)
                self.spool.record_batch_retry(batch_id)
                return False
        except httpx.RequestError as exc:
            delay = self.compute_backoff(retry_count)
            logger.warning("Network error on batch %s: %s, backoff=%.2fs", batch_id, exc.__class__.__name__, delay)
            self.spool.record_batch_retry(batch_id)
            return False
        finally:
            if should_close:
                client.close()

    def flush_all(self, max_batches: int = 100) -> int:
        """Flush all pending and unbatched events until spool is empty or a failure occurs.

        Returns number of successfully uploaded batches.
        """
        uploaded = 0
        for _ in range(max_batches):
            if not self.upload_one_batch():
                break
            uploaded += 1
        return uploaded
