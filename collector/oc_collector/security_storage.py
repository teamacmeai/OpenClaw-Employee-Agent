import ctypes
from ctypes import wintypes
import getpass
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from typing import Optional


def default_local_app_data_dir() -> Path:
    """Return the per-user local app-data directory for OpenClaw collector."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "OpenClaw"
    return Path.home() / ".local" / "share" / "openclaw"


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


def dpapi_protect(plaintext: bytes) -> bytes:
    """Encrypt bytes using Windows DPAPI (CryptProtectData) for the current user."""
    if sys.platform != "win32":
        raise NotImplementedError("DPAPI is only available on Windows")

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    in_buf = ctypes.create_string_buffer(plaintext, len(plaintext))
    in_blob = _DATA_BLOB(len(plaintext), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_byte)))
    out_blob = _DATA_BLOB()

    if not crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(out_blob),
    ):
        raise ctypes.WinError()

    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def dpapi_unprotect(ciphertext: bytes) -> bytes:
    """Decrypt bytes using Windows DPAPI (CryptUnprotectData) for the current user."""
    if sys.platform != "win32":
        raise NotImplementedError("DPAPI is only available on Windows")

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    in_buf = ctypes.create_string_buffer(ciphertext, len(ciphertext))
    in_blob = _DATA_BLOB(len(ciphertext), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_byte)))
    out_blob = _DATA_BLOB()

    if not crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(out_blob),
    ):
        raise ctypes.WinError()

    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def restrict_file_acl(path: Path) -> None:
    """Restrict file permissions to the current user only."""
    if sys.platform == "win32":
        user = getpass.getuser()
        # Disable inheritance and grant full control only to current user
        subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", f"{user}:(F)"],
            check=False,
            capture_output=True,
        )
    else:
        os.chmod(path, 0o600)


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Atomically write bytes to path using a temp file and os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


class SecureTokenStore:
    """Manages DPAPI-protected tokens, control bearer secret, control.json, and pairing code."""

    def __init__(self, app_data_dir: Optional[Path | str] = None) -> None:
        self.app_data_dir = Path(app_data_dir) if app_data_dir else default_local_app_data_dir()
        self.app_data_dir.mkdir(parents=True, exist_ok=True)

    def _token_path(self, name: str) -> Path:
        return self.app_data_dir / f"{name}.dpapi"

    def save_token(self, name: str, token: str) -> None:
        """Encrypt and store a token using DPAPI."""
        encrypted = dpapi_protect(token.encode("utf-8"))
        p = self._token_path(name)
        atomic_write_bytes(p, encrypted)
        restrict_file_acl(p)

    def load_token(self, name: str) -> Optional[str]:
        """Load and decrypt a DPAPI-protected token, or None if missing."""
        p = self._token_path(name)
        if not p.is_file():
            return None
        decrypted = dpapi_unprotect(p.read_bytes())
        return decrypted.decode("utf-8")

    def delete_token(self, name: str) -> None:
        p = self._token_path(name)
        if p.is_file():
            p.unlink()

    def get_or_create_bearer_secret(self) -> str:
        """Return the per-user bearer secret for the local control API, creating it if needed."""
        secret_path = self.app_data_dir / "control.secret"
        if secret_path.is_file():
            return secret_path.read_text(encoding="utf-8").strip()
        secret = secrets.token_urlsafe(32)
        atomic_write_bytes(secret_path, secret.encode("utf-8"))
        restrict_file_acl(secret_path)
        return secret

    def write_control_info(self, port: int, pid: Optional[int] = None) -> Path:
        """Write control.json with the bound loopback port."""
        info = {"port": port, "pid": pid if pid is not None else os.getpid()}
        p = self.app_data_dir / "control.json"
        atomic_write_bytes(p, json.dumps(info).encode("utf-8"))
        restrict_file_acl(p)
        return p

    def get_or_create_pairing_code(self) -> str:
        """Return the current browser extension pairing secret, creating it if needed."""
        p = self.app_data_dir / "pairing.secret"
        if p.is_file():
            return p.read_text(encoding="utf-8").strip()
        return self.rotate_pairing_code()

    def rotate_pairing_code(self) -> str:
        """Generate and store a new browser extension pairing secret."""
        p = self.app_data_dir / "pairing.secret"
        code = secrets.token_urlsafe(24)
        atomic_write_bytes(p, code.encode("utf-8"))
        restrict_file_acl(p)
        return code
