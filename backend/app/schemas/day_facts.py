from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class FileStatModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    added: int = Field(default=0, ge=0)
    removed: int = Field(default=0, ge=0)
    edits: int = Field(default=0, ge=0)


class CommitModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hash: str = Field(..., min_length=1)
    branch: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)


class ProjectFactsModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    files: Dict[str, FileStatModel] = Field(default_factory=dict)
    commits: List[CommitModel] = Field(default_factory=list)
    failures_fixed: int = Field(default=0, ge=0)
    failures_open: int = Field(default=0, ge=0)
    fixed_cmds: List[str] = Field(default_factory=list)
    open_cmds: List[str] = Field(default_factory=list)
    added: int = Field(default=0, ge=0)
    removed: int = Field(default=0, ge=0)
    net: int = Field(default=0)


class BrowserEntryModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    time: Optional[str] = None
    domain: Optional[str] = None
    title: Optional[str] = None
    tabs: Optional[int] = Field(default=None, ge=0)
    duration: Optional[int] = Field(default=None, ge=0)


class IdleBlockModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="")
    duration: int = Field(..., ge=0)


class AppUsageModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    app_name: str = Field(..., min_length=1)
    seconds: int = Field(..., ge=0)
    context_tag: Optional[str] = None


class DayFacts(BaseModel):
    """Ground truth facts for an employee over a single day."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    employee_id: Optional[str] = None
    employee: str = Field(default="")
    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    active_sec: int = Field(..., ge=0)
    idle_sec: int = Field(..., ge=0)
    projects: Dict[str, ProjectFactsModel] = Field(default_factory=dict)
    chrome: Optional[List[BrowserEntryModel]] = Field(default=None)
    apps: Optional[List[AppUsageModel]] = Field(default=None)
    idle_blocks: List[IdleBlockModel] = Field(default_factory=list)
    total_commits: int = Field(default=0, ge=0)
    total_fixed: int = Field(default=0, ge=0)
    total_open: int = Field(default=0, ge=0)
    peak_tabs: Optional[int] = Field(default=None, ge=0)
    peak_domain: Optional[str] = None
    longest_session_domain: Optional[str] = None
    longest_session_title: Optional[str] = None
    longest_session_duration: Optional[int] = Field(default=None, ge=0)
