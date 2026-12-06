"""Pure-Python view-model for privacy lists and browser pairing."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from oc_desktop.api.local import LocalSettings


@dataclass(frozen=True)
class PrivacyEntry:
    value: str
    locked_by_org: bool = False


@dataclass
class PrivacyListsViewModel:
    allowlisted_roots: list[str] = field(default_factory=list)
    private_folders: list[str] = field(default_factory=list)
    private_apps: list[str] = field(default_factory=list)
    private_domains: list[str] = field(default_factory=list)
    org_locked_apps: list[str] = field(default_factory=list)
    org_locked_domains: list[str] = field(default_factory=list)
    browser_tracking_enabled: bool = False
    browser_connected: bool = False
    bridge_port: int = 18765
    last_rejection_code: Optional[str] = None
    pairing_code: Optional[str] = None

    def apply_settings(self, settings: LocalSettings) -> None:
        self.allowlisted_roots = list(settings.allowlisted_roots)
        self.private_folders = list(settings.private_folders)
        self.private_apps = list(settings.private_apps)
        self.private_domains = list(settings.private_domains)
        self.org_locked_apps = list(settings.org_locked_apps)
        self.org_locked_domains = list(settings.org_locked_domains)
        self.browser_tracking_enabled = settings.browser_tracking_enabled
        self.browser_connected = settings.browser_connected

    def update_bridge_status(self, port: Optional[int], last_rejection_code: Optional[str]) -> None:
        if port is not None:
            self.bridge_port = port
        self.last_rejection_code = last_rejection_code

    def add_watched_folder(self, path: str) -> bool:
        cleaned = path.strip()
        if not cleaned or cleaned in self.allowlisted_roots:
            return False
        self.allowlisted_roots.append(cleaned)
        return True

    def remove_watched_folder(self, path: str) -> bool:
        if path in self.allowlisted_roots:
            self.allowlisted_roots.remove(path)
            return True
        return False

    def add_private_folder(self, path: str) -> bool:
        cleaned = path.strip()
        if not cleaned or cleaned in self.private_folders:
            return False
        self.private_folders.append(cleaned)
        return True

    def remove_private_folder(self, path: str) -> bool:
        if path in self.private_folders:
            self.private_folders.remove(path)
            return True
        return False

    def add_private_app(self, app_name: str) -> bool:
        cleaned = app_name.strip().lower()
        if not cleaned or cleaned in self.private_apps or cleaned in self.org_locked_apps_lower:
            return False
        self.private_apps.append(cleaned)
        return True

    def remove_private_app(self, app_name: str) -> bool:
        if app_name.lower() in self.org_locked_apps_lower:
            return False
        if app_name in self.private_apps:
            self.private_apps.remove(app_name)
            return True
        return False

    def add_private_domain(self, domain: str) -> bool:
        cleaned = domain.strip().lower()
        if not cleaned or cleaned in self.private_domains or cleaned in self.org_locked_domains_lower:
            return False
        self.private_domains.append(cleaned)
        return True

    def remove_private_domain(self, domain: str) -> bool:
        if domain.lower() in self.org_locked_domains_lower:
            return False
        if domain in self.private_domains:
            self.private_domains.remove(domain)
            return True
        return False

    @property
    def org_locked_apps_lower(self) -> set[str]:
        return {a.lower() for a in self.org_locked_apps}

    @property
    def org_locked_domains_lower(self) -> set[str]:
        return {d.lower() for d in self.org_locked_domains}

    @property
    def app_entries(self) -> list[PrivacyEntry]:
        entries = [PrivacyEntry(value=a, locked_by_org=True) for a in self.org_locked_apps]
        locked = self.org_locked_apps_lower
        for a in self.private_apps:
            if a.lower() not in locked:
                entries.append(PrivacyEntry(value=a, locked_by_org=False))
        return entries

    @property
    def domain_entries(self) -> list[PrivacyEntry]:
        entries = [PrivacyEntry(value=d, locked_by_org=True) for d in self.org_locked_domains]
        locked = self.org_locked_domains_lower
        for d in self.private_domains:
            if d.lower() not in locked:
                entries.append(PrivacyEntry(value=d, locked_by_org=False))
        return entries

    def to_settings_payload(self) -> dict[str, Any]:
        return {
            "allowlisted_roots": list(self.allowlisted_roots),
            "private_folders": list(self.private_folders),
            "private_apps": list(self.private_apps),
            "private_domains": list(self.private_domains),
        }
