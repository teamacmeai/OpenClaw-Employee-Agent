"""File logging setup with secret/token redaction."""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_SECRET_PATTERN = re.compile(
    r"(Bearer\s+\S+|ocu_\S+|ocd_\S+|token['\"]?\s*[:=]\s*['\"]?\S+)",
    re.IGNORECASE,
)


class RedactingFilter(logging.Filter):
    """Scrubs potential bearer tokens or credentials from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _SECRET_PATTERN.sub("[REDACTED]", record.msg)
        if record.args:
            record.args = tuple(
                _SECRET_PATTERN.sub("[REDACTED]", a) if isinstance(a, str) else a
                for a in record.args
            )
        return True


def setup_logging(log_file: Path, level: int = logging.INFO) -> logging.Logger:
    """Configure rotating file logging without secrets or payloads."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("oc_desktop")
    logger.setLevel(level)
    if not logger.handlers:
        handler = RotatingFileHandler(
            log_file, maxBytes=512_000, backupCount=3, encoding="utf-8"
        )
        formatter = logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s"
        )
        handler.setFormatter(formatter)
        handler.addFilter(RedactingFilter())
        logger.addHandler(handler)
    return logger
