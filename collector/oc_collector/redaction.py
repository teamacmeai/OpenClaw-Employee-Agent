import re
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

SENSITIVE_PATTERNS = [
    re.compile(r"(^|[/\\])\.env(\..+)?$", re.IGNORECASE),
    re.compile(r"\.pem$", re.IGNORECASE),
    re.compile(r"(^|[/\\])id_rsa(_\w+)?(\.pub)?$", re.IGNORECASE),
    re.compile(r"(credentials|secrets)\.(json|ya?ml|txt|ini)$", re.IGNORECASE),
    re.compile(r"(^|[/\\])\.aws[/\\]credentials$", re.IGNORECASE),
    re.compile(r"(^|[/\\])\.ssh[/\\]", re.IGNORECASE),
]

SECRET_VALUE_PATTERNS = [
    re.compile(r"bearer\s+[a-zA-Z0-9_\-\.]{10,}", re.IGNORECASE),
    re.compile(r"(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,}", re.IGNORECASE),
    re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}", re.IGNORECASE),
    re.compile(r"sk-[A-Za-z0-9]{20,}", re.IGNORECASE),
    re.compile(r"ocl_[a-fA-F0-9]+_[a-fA-F0-9]+", re.IGNORECASE),
]

DEFAULT_DENYLIST = [
    ".git",
    "node_modules",
    ".env",
    "*.pem",
    "id_rsa",
    ".venv",
    "__pycache__",
    "dist",
    "build",
    ".pytest_cache",
]


def is_sensitive_subject(subject: Optional[str]) -> bool:
    if not subject:
        return False
    return any(pattern.search(subject) for pattern in SENSITIVE_PATTERNS)


def is_denylisted_path(path_str: str, denylist: Optional[list[str]] = None) -> bool:
    """Check if a relative path matches any denylist pattern."""
    if not path_str:
        return False
    patterns = denylist or DEFAULT_DENYLIST
    normalized = path_str.replace("\\", "/").strip("/")
    parts = normalized.split("/")

    # Check sensitive subject patterns first (.env, id_rsa, *.pem, credentials, etc.)
    if is_sensitive_subject(normalized):
        return True

    for pattern in patterns:
        clean_pat = pattern.replace("\\", "/").strip("/")
        if not clean_pat:
            continue
        if clean_pat.startswith("*."):
            ext = clean_pat[1:]
            if normalized.endswith(ext):
                return True
        elif clean_pat in parts:
            return True
        elif normalized == clean_pat or normalized.startswith(clean_pat + "/"):
            return True

    return False


def scrub_string(value: str) -> str:
    scrubbed = value
    for pattern in SECRET_VALUE_PATTERNS:
        scrubbed = pattern.sub("[REDACTED_SECRET]", scrubbed)
    return scrubbed


def redact_attributes(attrs: Dict[str, Any]) -> Dict[str, Any]:
    cleaned: Dict[str, Any] = {}
    for k, v in attrs.items():
        if isinstance(v, str):
            cleaned[k] = scrub_string(v)
        else:
            cleaned[k] = v
    return cleaned


def redact_event_subject_and_attributes(
    subject: Optional[str], attributes: Dict[str, Any]
) -> Tuple[Optional[str], Dict[str, Any]]:
    if is_sensitive_subject(subject):
        return None, redact_attributes(attributes)
    return subject, redact_attributes(attributes)
