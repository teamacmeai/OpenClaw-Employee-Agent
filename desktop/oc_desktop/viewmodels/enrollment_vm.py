"""Pure-Python view-model for the enrollment wizard."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from oc_desktop.api.server import NoticeResponse


@dataclass
class EnrollmentViewModel:
    server_url: str = ""
    code: str = ""
    notice_version: str = ""
    notice_markdown: str = ""
    accepted: bool = False
    enrolled: bool = False
    error_message: Optional[str] = None

    def apply_notice(self, notice: NoticeResponse) -> None:
        self.notice_version = notice.version
        self.notice_markdown = notice.markdown
        self.accepted = False
        self.error_message = None

    def can_fetch_notice(self) -> bool:
        return bool(self.server_url.strip())

    def can_enroll(self) -> bool:
        return (
            bool(self.server_url.strip())
            and bool(self.code.strip())
            and bool(self.notice_version.strip())
            and self.accepted
        )

    def validate_for_enroll(self) -> Optional[str]:
        if not self.server_url.strip():
            return "Server URL is required."
        if not self.code.strip():
            return "Enrollment code is required."
        if not self.notice_version.strip():
            return "Please load the privacy notice first."
        if not self.accepted:
            return "You must accept the privacy notice before enrolling."
        return None
