from __future__ import annotations

from typing import Optional

from app.schemas.day_facts import DayFacts


def _pl(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def fmt_hm(sec: int) -> str:
    return f"{sec // 3600}h {(sec % 3600) // 60}m"


def render_report(
    facts: DayFacts,
    narrative: Optional[str] = None,
    container_label: str = "project",
) -> str:
    """Render deterministic Markdown report from DayFacts.

    Sections:
    - # EOD Report: {employee} ({date})
    - ## Projects & Code Changes (or container_label equivalent)
    - ## Activity Summary
    - ## Issues Resolved & Status
    - ## Highlights (only if narrative is present and non-empty)

    Sections for missing data (e.g. no chrome/browser domains, no apps) are omitted.
    """
    emp_name = facts.employee or "Employee"
    lines = [f"# EOD Report: {emp_name} ({facts.date})", ""]

    # 1. Projects & Code Changes
    lines.extend(["## Projects & Code Changes", ""])
    edited = [p for p in facts.projects.values() if p.files]
    if not edited:
        lines.extend(["No code changes were recorded.", ""])
    else:
        for p in edited:
            lines.append(f"### {p.name} (net {p.net:+d})")
            for path, st in p.files.items():
                lines.append(f"- `{path}`: +{st.added} / -{st.removed} ({_pl(st.edits, 'edit')})")
            lines.append("")

    opened = [p.name for p in facts.projects.values() if not p.files]
    if opened:
        lines.extend([f"Opened with no code changes: {', '.join(opened)}.", ""])

    # 2. Activity Summary
    lines.extend(["## Activity Summary"])

    if facts.chrome:
        domain_totals: dict[str, int] = {}
        for entry in facts.chrome:
            dom = entry.domain or "other"
            domain_totals[dom] = domain_totals.get(dom, 0) + (entry.duration or 0)
        top_domains = sorted(domain_totals.items(), key=lambda kv: kv[1], reverse=True)[:5]
        dom_strs = [f"{dom} ({fmt_hm(secs)})" for dom, secs in top_domains]
        lines.append(f"- Top browser domains: {', '.join(dom_strs)}")

        peak_entry = max(facts.chrome, key=lambda c: (c.tabs or 0))
        longest_session = max(facts.chrome, key=lambda c: (c.duration or 0))
        pk_tabs = peak_entry.tabs or 0
        pk_dom = peak_entry.domain or ""
        pk_dur = peak_entry.duration or 0
        lg_dom = longest_session.domain or ""
        lg_dur = longest_session.duration or 0
        lines.append(f"- Chrome peak: {pk_tabs} tabs ({pk_dom}, {pk_dur} s)")
        lines.append(f"- Longest Chrome session: {lg_dom}, {lg_dur} s")

    lines.extend([
        f"- Active time: {facts.active_sec} s ({fmt_hm(facts.active_sec)})",
        f"- Idle time: {facts.idle_sec} s ({fmt_hm(facts.idle_sec)})",
    ])

    if facts.apps:
        top_apps = sorted(facts.apps, key=lambda a: a.seconds, reverse=True)[:5]
        app_strs = [f"{a.app_name} ({fmt_hm(a.seconds)})" for a in top_apps]
        lines.append(f"- Top applications: {', '.join(app_strs)}")

    lines.append("")

    # 3. Issues Resolved & Status
    lines.extend(["## Issues Resolved & Status"])
    for p in facts.projects.values():
        c = _pl(len(p.commits), "commit")
        if p.commits:
            c += " (" + ", ".join(f"`{x.hash}`" for x in p.commits) + ")"
        t = f"{_pl(p.failures_fixed, 'test failure')} fixed"
        if p.failures_open:
            t += f", {_pl(p.failures_open, 'test failure')} still open"
        lines.append(f"- {p.name}: {c}, {t}.")

    lines.append(
        f"- Total: {_pl(facts.total_commits, 'commit')}, "
        f"{_pl(facts.total_fixed, 'test failure')} fixed, "
        f"{facts.total_open} still open."
    )

    # 4. Highlights (optional narrative)
    if narrative and narrative.strip():
        lines.extend(["", "## Highlights", "", narrative.strip()])

    return "\n".join(lines) + "\n"
