from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field

CURRENT_NOTICE_VERSION = "1.0"


class ConsentRecord(BaseModel):
    accepted: bool = False
    notice_version: str = CURRENT_NOTICE_VERSION
    accepted_at: Optional[str] = None
    paused: bool = False
    paused_at: Optional[str] = None


class ConsentGate:
    """Gate verifying employee consent and capture pause state."""

    def __init__(self, consent_path: Path | str = "consent.json") -> None:
        self.consent_path = Path(consent_path)

    def _read_record(self) -> ConsentRecord:
        if not self.consent_path.is_file():
            return ConsentRecord()
        try:
            data = json.loads(self.consent_path.read_text(encoding="utf-8"))
            return ConsentRecord(**data)
        except Exception:
            return ConsentRecord()

    def _write_record(self, record: ConsentRecord) -> None:
        self.consent_path.parent.mkdir(parents=True, exist_ok=True)
        self.consent_path.write_text(record.model_dump_json(indent=2), encoding="utf-8")

    def is_consented(self) -> bool:
        rec = self._read_record()
        return rec.accepted and rec.notice_version == CURRENT_NOTICE_VERSION

    def is_paused(self) -> bool:
        rec = self._read_record()
        return rec.paused

    def is_capture_allowed(self) -> bool:
        """True only if accepted notice and not paused."""
        rec = self._read_record()
        return rec.accepted and (rec.notice_version == CURRENT_NOTICE_VERSION) and not rec.paused

    def accept(self, version: str = CURRENT_NOTICE_VERSION) -> None:
        rec = self._read_record()
        rec.accepted = True
        rec.notice_version = version
        rec.accepted_at = datetime.now(timezone.utc).isoformat()
        rec.paused = False
        rec.paused_at = None
        self._write_record(rec)

    def pause(self) -> None:
        rec = self._read_record()
        rec.paused = True
        rec.paused_at = datetime.now(timezone.utc).isoformat()
        self._write_record(rec)

    def resume(self) -> None:
        rec = self._read_record()
        rec.paused = False
        rec.paused_at = None
        self._write_record(rec)

    def status(self) -> Dict[str, Any]:
        rec = self._read_record()
        return {
            "accepted": rec.accepted,
            "notice_version": rec.notice_version,
            "accepted_at": rec.accepted_at,
            "paused": rec.paused,
            "paused_at": rec.paused_at,
            "capture_allowed": self.is_capture_allowed(),
        }
