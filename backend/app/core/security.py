import hashlib
import hmac
import secrets

TOKEN_PREFIX_SCHEME = "ocl"
USER_TOKEN_PREFIX_SCHEME = "ocu"


def generate_device_token() -> tuple[str, str, str]:
    """Generate a high-entropy device token.

    Format: ocl_<prefix>_<secret>
    Returns: (raw_token, prefix, token_hash)
    Prefix is 8 hex chars (4 bytes), secret is 32 hex chars (16 bytes).
    """
    prefix = secrets.token_hex(4)
    secret = secrets.token_hex(16)
    token = f"{TOKEN_PREFIX_SCHEME}_{prefix}_{secret}"
    token_hash = hash_token(token)
    return token, prefix, token_hash


def generate_user_token() -> tuple[str, str, str]:
    """Generate a high-entropy user token.

    Format: ocu_<prefix>_<secret>
    Returns: (raw_token, prefix, token_hash)
    Prefix is 8 hex chars (4 bytes), secret is 32 hex chars (16 bytes).
    """
    prefix = secrets.token_hex(4)
    secret = secrets.token_hex(16)
    token = f"{USER_TOKEN_PREFIX_SCHEME}_{prefix}_{secret}"
    token_hash = hash_token(token)
    return token, prefix, token_hash


def hash_token(token: str) -> str:
    """Compute SHA-256 hex digest of a token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_token_hash(token: str, expected_hash: str) -> bool:
    """Verify raw token against expected hash using constant-time comparison."""
    computed_hash = hash_token(token)
    return hmac.compare_digest(computed_hash, expected_hash)


_ENROLLMENT_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_enrollment_code() -> tuple[str, str]:
    """Generate a 12-char unambiguous enrollment code formatted as XXXX-XXXX-XXXX.

    Returns: (formatted_code, code_hash)
    """
    chars = [secrets.choice(_ENROLLMENT_ALPHABET) for _ in range(12)]
    formatted = f"{''.join(chars[0:4])}-{''.join(chars[4:8])}-{''.join(chars[8:12])}"
    return formatted, hash_enrollment_code(formatted)


def hash_enrollment_code(code: str) -> str:
    """Normalize (strip hyphens/spaces, uppercase) and SHA-256 hash an enrollment code."""
    normalized = code.replace("-", "").replace(" ", "").strip().upper()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
