"""Pure-Python view-model for the read-only Markdown report viewer."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from oc_desktop.api.server import ReportSummary

_INLINE_TOKEN_RE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")


@dataclass(frozen=True)
class MarkdownSegment:
    text: str
    tag: Optional[str] = None  # None | "h1" | "h2" | "h3" | "bullet" | "bold" | "code"


def parse_markdown_lines(markdown: str) -> list[list[MarkdownSegment]]:
    """Parse basic Markdown (headings, bullets, bold, code spans) into tagged segments."""
    lines: list[list[MarkdownSegment]] = []
    for raw_line in markdown.splitlines():
        stripped = raw_line.lstrip()
        if stripped.startswith("### "):
            lines.append([MarkdownSegment(stripped[4:], "h3")])
            continue
        if stripped.startswith("## "):
            lines.append([MarkdownSegment(stripped[3:], "h2")])
            continue
        if stripped.startswith("# "):
            lines.append([MarkdownSegment(stripped[2:], "h1")])
            continue

        segments: list[MarkdownSegment] = []
        content = raw_line
        if stripped.startswith("- ") or stripped.startswith("* "):
            segments.append(MarkdownSegment("• ", "bullet"))
            content = stripped[2:]

        pos = 0
        for match in _INLINE_TOKEN_RE.finditer(content):
            if match.start() > pos:
                segments.append(MarkdownSegment(content[pos : match.start()], None))
            token = match.group(0)
            if token.startswith("**") and token.endswith("**"):
                segments.append(MarkdownSegment(token[2:-2], "bold"))
            elif token.startswith("`") and token.endswith("`"):
                segments.append(MarkdownSegment(token[1:-1], "code"))
            pos = match.end()
        if pos < len(content):
            segments.append(MarkdownSegment(content[pos:], None))
        if not segments:
            segments.append(MarkdownSegment("", None))
        lines.append(segments)
    return lines


@dataclass
class ReportsViewModel:
    reports: list[ReportSummary] = field(default_factory=list)
    selected_day: Optional[str] = None
    markdown: str = ""

    def set_reports(self, reports: list[ReportSummary]) -> None:
        self.reports = list(reports)

    def select_report(self, day: str, markdown: str) -> None:
        self.selected_day = day
        self.markdown = markdown

    @property
    def parsed_lines(self) -> list[list[MarkdownSegment]]:
        return parse_markdown_lines(self.markdown)
