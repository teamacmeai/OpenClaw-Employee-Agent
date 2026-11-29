from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4
from pydantic import BaseModel, ConfigDict, Field


class RawEvent(BaseModel):
    """Raw incoming event formatted for ingest."""

    model_config = ConfigDict(extra="forbid")

    source_type: str
    source_name: str
    payload: Dict[str, Any]


class IngestBatch(BaseModel):
    """Batch of raw events sent to the ingest endpoint."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    batch_id: str
    sent_at: datetime
    events: List[RawEvent] = Field(..., max_length=500)


def build_raw_event(
    event_kind: str,
    occurred_at: datetime | str,
    source_type: str = "generic",
    source_name: str = "collector",
    duration_seconds: float = 0.0,
    subject: Optional[str] = None,
    container: Optional[str] = None,
    metrics: Optional[Dict[str, float]] = None,
    attributes: Optional[Dict[str, Any]] = None,
    event_id: Optional[UUID | str] = None,
) -> RawEvent:
    """Build a RawEvent with payload shape expected by the generic adapter."""
    if isinstance(occurred_at, datetime):
        if occurred_at.tzinfo is None:
            occurred_at = occurred_at.replace(tzinfo=timezone.utc)
        occurred_at_str = occurred_at.isoformat()
    else:
        occurred_at_str = str(occurred_at)

    clean_metrics: Dict[str, float] = {}
    if metrics:
        for k, v in metrics.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                clean_metrics[k] = float(v)

    clean_attrs: Dict[str, Any] = {}
    if attributes:
        for k, v in attributes.items():
            if isinstance(v, (str, int, float, bool)):
                clean_attrs[k] = v

    payload: Dict[str, Any] = {
        "event_id": str(event_id or uuid4()),
        "event_kind": event_kind,
        "occurred_at": occurred_at_str,
        "duration_seconds": float(duration_seconds or 0.0),
        "subject": subject,
        "container": container,
        "metrics": clean_metrics,
        "attributes": clean_attrs,
    }

    return RawEvent(
        source_type=source_type,
        source_name=source_name,
        payload=payload,
    )
