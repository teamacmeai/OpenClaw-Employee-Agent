import re
import secrets
import string

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Documented Argon2id parameters:
# - time_cost=2, memory_cost=19456 KiB (19 MiB), parallelism=1 (OWASP minimum for Argon2id,
#   safe for CPU-only 8 GB hosts while remaining resistant to GPU cracking).
_HASHER = PasswordHasher(
    time_cost=2,
    memory_cost=19456,
    parallelism=1,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)

# Pre-computed dummy hash for constant-time verification when username does not exist.
_DUMMY_HASH = _HASHER.hash("openclaw-dummy-password-for-timing-normalization")

_USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,32}$")

_COMMON_PASSWORDS = frozenset(
    {
        "1234567890",
        "12345678901",
        "123456789012",
        "password123",
        "password1234",
        "qwerty12345",
        "admin123456",
        "letmein1234",
        "welcome1234",
        "changeme123",
        "openclaw123",
        "0000000000",
        "1111111111",
        "aaaaaaaaaa",
    }
)


class PasswordPolicyError(ValueError):
    """Raised when a username or password violates policy."""


def normalize_username(username: str) -> str:
    """Normalize and validate a staff username (3-32 chars from a-z 0-9 . _ -)."""
    normalized = username.strip().lower()
    if not _USERNAME_RE.match(normalized):
        raise PasswordPolicyError(
            "Username must be 3-32 characters using only a-z, 0-9, '.', '_', or '-'."
        )
    return normalized


def validate_password_policy(
    password: str,
    username: str | None = None,
    display_name: str | None = None,
) -> None:
    """Validate password length (10-128) and reject trivial/common passwords."""
    if not isinstance(password, str) or len(password) < 10 or len(password) > 128:
        raise PasswordPolicyError("Password must be between 10 and 128 characters.")
    lowered = password.strip().lower()
    if username and lowered == username.strip().lower():
        raise PasswordPolicyError("Password must not equal the username.")
    if display_name and lowered == display_name.strip().lower():
        raise PasswordPolicyError("Password must not equal the display name.")
    if lowered in _COMMON_PASSWORDS:
        raise PasswordPolicyError("Password is too common.")


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    if not password or not password_hash:
        return False
    try:
        return _HASHER.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def dummy_verify(password: str) -> None:
    """Run a constant-time Argon2id verify against a dummy hash for unknown usernames."""
    verify_password(password, _DUMMY_HASH)


def generate_temp_password(length: int = 16) -> str:
    """Generate a strong random temporary password."""
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*-_"
    return "".join(secrets.choice(alphabet) for _ in range(length))
