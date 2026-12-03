"""Pure-Python view-model for PowerShell terminal capture hook management."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

BEGIN_MARKER = "# >>> OpenClaw Terminal Capture >>>"
END_MARKER = "# <<< OpenClaw Terminal Capture <<<"

DEFAULT_HOOK_SNIPPET = (
    f"{BEGIN_MARKER}\n"
    "$env:OPENCLAW_TERMINAL_CAPTURE = '1'\n"
    "function global:OpenClaw_PromptHook {\n"
    "    if ($env:OPENCLAW_TERMINAL_CAPTURE -eq '1') { }\n"
    "}\n"
    f"{END_MARKER}\n"
)


def default_powershell_profile_path() -> Path:
    docs = Path.home() / "Documents"
    pwsh7 = docs / "PowerShell" / "Microsoft.PowerShell_profile.ps1"
    if pwsh7.parent.exists():
        return pwsh7
    return docs / "WindowsPowerShell" / "Microsoft.PowerShell_profile.ps1"


@dataclass
class TerminalCaptureViewModel:
    profile_path: Path
    snippet: str = DEFAULT_HOOK_SNIPPET
    last_backup_path: Optional[Path] = None

    @classmethod
    def create_default(cls) -> "TerminalCaptureViewModel":
        return cls(profile_path=default_powershell_profile_path())

    def is_installed(self) -> bool:
        if not self.profile_path.exists():
            return False
        text = self.profile_path.read_text(encoding="utf-8")
        return BEGIN_MARKER in text and END_MARKER in text

    def install_with_backup(self) -> Optional[Path]:
        """Backup existing profile (if any) and append marker-wrapped snippet."""
        self.profile_path.parent.mkdir(parents=True, exist_ok=True)
        backup_path: Optional[Path] = None
        if self.profile_path.exists():
            backup_path = self.profile_path.with_suffix(".ps1.bak")
            shutil.copy2(self.profile_path, backup_path)
            existing = self.profile_path.read_text(encoding="utf-8")
        else:
            existing = ""

        if BEGIN_MARKER in existing and END_MARKER in existing:
            self.last_backup_path = backup_path
            return backup_path

        separator = "\n" if existing and not existing.endswith("\n") else ""
        self.profile_path.write_text(existing + separator + self.snippet, encoding="utf-8")
        self.last_backup_path = backup_path
        return backup_path

    def remove_hook(self) -> bool:
        """Remove the marker-wrapped block from the PowerShell profile."""
        if not self.profile_path.exists():
            return False
        text = self.profile_path.read_text(encoding="utf-8")
        start_idx = text.find(BEGIN_MARKER)
        end_idx = text.find(END_MARKER)
        if start_idx == -1 or end_idx == -1 or end_idx < start_idx:
            return False
        end_idx += len(END_MARKER)
        if end_idx < len(text) and text[end_idx] == "\n":
            end_idx += 1
        updated = text[:start_idx] + text[end_idx:]
        self.profile_path.write_text(updated, encoding="utf-8")
        return True
