"""Pure-Python view-model for the activity log (Pending and Sent)."""

from __future__ import annotations

from dataclasses import dataclass, field

from oc_desktop.api.local import ActivityEventItem

NEVER_CAPTURED_ITEMS: tuple[str, ...] = (
    "File contents or source code",
    "Window titles",
    "Full URLs, paths, or query strings",
    "Incognito / private browser tabs",
    "Credentials, tokens, or passwords",
)


@dataclass
class ActivityLogViewModel:
    active_tab: str = "pending"  # "pending" | "sent"
    kind_filter: str = ""
    day_filter: str = ""
    items: list[ActivityEventItem] = field(default_factory=list)

    def set_tab(self, tab: str) -> None:
        if tab in ("pending", "sent"):
            self.active_tab = tab

    def set_filters(self, kind: str = "", day: str = "") -> None:
        self.kind_filter = kind.strip()
        self.day_filter = day.strip()

    def set_items(self, items: list[ActivityEventItem]) -> None:
        self.items = list(items)

    @property
    def filtered_items(self) -> list[ActivityEventItem]:
        kind_q = self.kind_filter.lower()
        day_q = self.day_filter
        result: list[ActivityEventItem] = []
        for item in self.items:
            if kind_q and kind_q not in item.event_kind.lower():
                continue
            if day_q and not item.occurred_at.startswith(day_q):
                continue
            result.append(item)
        return result

    @property
    def available_kinds(self) -> list[str]:
        return sorted({item.event_kind for item in self.items if item.event_kind})
