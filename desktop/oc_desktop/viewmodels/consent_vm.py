"""Pure-Python view-model for viewing and withdrawing consent."""

from __future__ import annotations

from dataclasses import dataclass

from oc_desktop.api.server import NoticeResponse


@dataclass
class ConsentViewModel:
    notice_version: str = ""
    notice_markdown: str = ""
    withdrawn: bool = False

    def apply_notice(self, notice: NoticeResponse) -> None:
        self.notice_version = notice.version
        self.notice_markdown = notice.markdown

    def mark_withdrawn(self) -> None:
        self.withdrawn = True
