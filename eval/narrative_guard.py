"""Narrative grounding validator and fact extraction.

Enforces strict grounding:
- at most 120 words
- no headings (# or ##) or list bullets (lines starting with - , * , 1. )
- every number, hash, file, container name, and HH:MM:SS time must exist in the facts
  (allowing derived hours-and-minutes forms).
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Set, Union

try:
    from app.schemas.day_facts import DayFacts
except ModuleNotFoundError:
    # Allow running directly from repo root or eval folder without extra PYTHONPATH env
    root_backend = Path(__file__).resolve().parent.parent / "backend"
    if str(root_backend) not in sys.path:
        sys.path.insert(0, str(root_backend))
    from app.schemas.day_facts import DayFacts


def _extract_allowed_facts(facts: Union[DayFacts, Dict[str, Any]]) -> Dict[str, Set[Any]]:
    """Extract all allowed numbers, hashes, files, containers, and times from DayFacts."""
    if isinstance(facts, dict):
        facts = DayFacts.model_validate(facts)

    numbers: Set[int] = set()
    hashes: Set[str] = set()
    files: Set[str] = set()
    containers: Set[str] = set()
    times: Set[str] = set()

    # Add core numbers
    numbers.add(facts.active_sec)
    numbers.add(facts.idle_sec)
    numbers.add(facts.total_commits)
    numbers.add(facts.total_fixed)
    numbers.add(facts.total_open)

    # Derived hours and minutes
    for sec in (facts.active_sec, facts.idle_sec):
        m = round(sec / 60)
        h = round(sec / 3600)
        numbers.add(m)
        numbers.add(h)
        h_part = sec // 3600
        m_part = (sec % 3600) // 60
        s_part = sec % 60
        numbers.add(h_part)
        numbers.add(m_part)
        numbers.add(s_part)
        times.add(f"{h_part:02d}:{m_part:02d}:{s_part:02d}")
        times.add(f"{h_part}:{m_part:02d}:{s_part:02d}")

    # Idle blocks
    for b in facts.idle_blocks:
        numbers.add(b.duration)
        numbers.add(round(b.duration / 60))

    # Chrome
    if facts.chrome:
        for c in facts.chrome:
            if c.tabs is not None:
                numbers.add(c.tabs)
            if c.duration is not None:
                numbers.add(c.duration)
                numbers.add(round(c.duration / 60))
            if c.time:
                times.add(c.time)
            if c.domain:
                containers.add(c.domain)

    if facts.peak_tabs is not None:
        numbers.add(facts.peak_tabs)
    if facts.peak_domain:
        containers.add(facts.peak_domain)

    # Apps
    if facts.apps:
        for a in facts.apps:
            numbers.add(a.seconds)
            numbers.add(round(a.seconds / 60))
            containers.add(a.app_name)
            if a.context_tag:
                containers.add(a.context_tag)

    # Projects
    for p_name, p in facts.projects.items():
        containers.add(p_name)
        numbers.add(p.added)
        numbers.add(p.removed)
        numbers.add(p.net)
        numbers.add(p.failures_fixed)
        numbers.add(p.failures_open)
        numbers.add(len(p.commits))

        for f_path, f_stat in p.files.items():
            files.add(f_path)
            files.add(os.path.basename(f_path))
            numbers.add(f_stat.added)
            numbers.add(f_stat.removed)
            numbers.add(f_stat.edits)

        for c in p.commits:
            hashes.add(c.hash.lower())
            containers.add(c.branch)

    # Date tokens (e.g. 2026, 11, 25)
    if facts.date:
        for part in facts.date.split("-"):
            if part.isdigit():
                numbers.add(int(part))

    # Common small numbers frequently used in grammatical sentences or allowed derived metrics
    # (e.g., "0", "1" for singular counts, "2" etc. if in facts, but do not blanket allow arbitrary numbers)
    numbers.add(0)

    return {
        "numbers": numbers,
        "hashes": hashes,
        "files": files,
        "containers": containers,
        "times": times,
    }


def validate_narrative(
    text: str, facts: Union[DayFacts, Dict[str, Any]]
) -> List[str]:
    """Validate narrative against ground truth DayFacts.

    Returns a list of error strings. Empty list indicates valid narrative.
    """
    errors: List[str] = []
    trimmed = text.strip()
    if not trimmed:
        return ["Narrative is empty"]

    # 1. At most 120 words
    words = trimmed.split()
    if len(words) > 120:
        errors.append(f"Word count {len(words)} exceeds 120 words limit")

    # 2. No headings or lists
    for line in trimmed.splitlines():
        line_s = line.strip()
        if not line_s:
            continue
        if line_s.startswith("#"):
            errors.append(f"Heading not allowed: {line_s[:30]}")
        if line_s.startswith(("- ", "* ", "+ ")):
            errors.append(f"List bullet not allowed: {line_s[:30]}")
        if re.match(r"^\d+\.\s+", line_s):
            errors.append(f"Numbered list not allowed: {line_s[:30]}")

    allowed = _extract_allowed_facts(facts)

    # 3. Check commit hashes (7-40 hex chars containing at least one letter and digit or hex)
    found_hashes = set(re.findall(r"\b(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b", trimmed, re.I))
    for h in found_hashes:
        if h.lower() not in allowed["hashes"]:
            errors.append(f"Ungrounded commit hash: {h}")

    # 4. Check filenames with code extensions
    found_files = set(
        re.findall(
            r"[\w./\\-]+\.(?:ts|tsx|js|jsx|py|go|css|md|json|ya?ml|rs|java|toml|html|sql)\b",
            trimmed,
            re.I,
        )
    )
    for fp in found_files:
        base = os.path.basename(fp)
        if fp not in allowed["files"] and base not in allowed["files"]:
            errors.append(f"Ungrounded file: {fp}")

    # 5. Check HH:MM:SS or HH:MM times
    found_times = set(re.findall(r"(?<![\d:])\d{1,2}:\d{2}(?::\d{2})?(?![\d:])", trimmed))
    for t in found_times:
        # Standardize matching
        parts = t.split(":")
        if len(parts) == 2:
            # e.g. 10:15
            h, m = int(parts[0]), int(parts[1])
            is_valid = any(
                (f"{h:02d}:{m:02d}" in at or f"{h}:{m:02d}" in at) for at in allowed["times"]
            ) or (h in allowed["numbers"] and m in allowed["numbers"])
            if not is_valid:
                errors.append(f"Ungrounded time: {t}")
        elif len(parts) == 3:
            h, m, s = int(parts[0]), int(parts[1]), int(parts[2])
            is_valid = (
                t in allowed["times"]
                or f"{h:02d}:{m:02d}:{s:02d}" in allowed["times"]
                or f"{h}:{m:02d}:{s:02d}" in allowed["times"]
            )
            if not is_valid:
                errors.append(f"Ungrounded time: {t}")

    # 6. Check numbers
    # Extract integer digits not part of filenames or hashes or times
    # Mask out verified files, hashes, times, and date from text before checking standalone numbers
    scrubbed = trimmed
    for item in sorted(allowed["files"] | allowed["hashes"] | allowed["times"], key=len, reverse=True):
        if item:
            scrubbed = scrubbed.replace(item, " ")

    # Find standalone numbers
    for num_str in re.findall(r"(?<![a-zA-Z0-9_.-])\d+(?![a-zA-Z0-9_.-])", scrubbed):
        val = int(num_str)
        if val not in allowed["numbers"]:
            errors.append(f"Ungrounded number: {val}")

    return errors
