"""Parse an activity log into ground-truth facts, build the model prompt, and validate a report.

Usage:
    python eod_facts.py facts  logs/alice_2026-11-25.log
    python eod_facts.py check  logs/alice_2026-11-25.log  out/alice_2026-11-25_eod.md
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

LINE_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})\] (\w+)\s*(.*)$")
KV_RE = re.compile(r'(\w+)=(?:"([^"]*)"|(\S+))')


# ------------------------------------------------------------------ facts ---
@dataclass
class FileStat:
    added: int = 0
    removed: int = 0
    edits: int = 0


@dataclass
class Commit:
    hash: str
    branch: str
    message: str


@dataclass
class Project:
    name: str
    files: dict[str, FileStat] = field(default_factory=dict)
    commits: list[Commit] = field(default_factory=list)
    failures_fixed: int = 0
    failures_open: int = 0
    fixed_cmds: list[str] = field(default_factory=list)
    open_cmds: list[str] = field(default_factory=list)

    @property
    def added(self) -> int:
        return sum(f.added for f in self.files.values())

    @property
    def removed(self) -> int:
        return sum(f.removed for f in self.files.values())

    @property
    def net(self) -> int:
        return self.added - self.removed


@dataclass
class ChromeEntry:
    time: str
    domain: str
    title: str
    tabs: int
    duration: int


@dataclass
class IdleBlock:
    reason: str
    duration: int


@dataclass
class Facts:
    employee: str = ""
    date: str = ""
    active_sec: int = 0
    idle_sec: int = 0
    projects: dict[str, Project] = field(default_factory=dict)
    chrome: list[ChromeEntry] = field(default_factory=list)
    idle_blocks: list[IdleBlock] = field(default_factory=list)
    times: set[str] = field(default_factory=set)

    @property
    def total_commits(self) -> int:
        return sum(len(p.commits) for p in self.projects.values())

    @property
    def total_fixed(self) -> int:
        return sum(p.failures_fixed for p in self.projects.values())

    @property
    def total_open(self) -> int:
        return sum(p.failures_open for p in self.projects.values())

    @property
    def peak(self) -> ChromeEntry | None:
        return max(self.chrome, key=lambda c: c.tabs) if self.chrome else None


def fmt_hm(sec: int) -> str:
    return f"{sec // 3600}h {(sec % 3600) // 60}m"


def parse_log(text: str) -> Facts:
    facts = Facts()
    failing: dict[tuple[str, str], bool] = {}
    idle_reason = ""

    def proj(name: str) -> Project:
        return facts.projects.setdefault(name, Project(name))

    for raw in text.splitlines():
        m = LINE_RE.match(raw.strip())
        if not m:
            continue
        date, time_, kind, rest = m.groups()
        facts.date = facts.date or date
        facts.times.add(time_)
        kv = {k: (q or v) for k, q, v in KV_RE.findall(rest)}
        if kind == "SESSION_START":
            facts.employee = kv.get("user", "")
        elif kind == "SESSION_END":
            facts.active_sec = int(kv["total_active_sec"])
            facts.idle_sec = int(kv["total_idle_sec"])
        elif kind == "IDE_OPEN":
            proj(kv["project"])
        elif kind == "FILE_EDIT":
            f = proj(kv["project"]).files.setdefault(kv["file"], FileStat())
            f.added += int(kv["lines_added"])
            f.removed += int(kv["lines_removed"])
            f.edits += 1
        elif kind == "GIT_COMMIT":
            proj(kv["project"]).commits.append(Commit(kv["hash"], kv["branch"], kv["message"]))
        elif kind == "TERMINAL_RUN":
            p, cmd = proj(kv["project"]), kv["cmd"]
            key = (p.name, cmd)
            if kv["status"] == "FAIL":
                if not failing.get(key):
                    failing[key] = True
            elif kv["status"] == "PASS" and failing.get(key):
                failing[key] = False
                p.failures_fixed += 1
                p.fixed_cmds.append(cmd)
        elif kind == "BROWSER_ACTIVITY":
            facts.chrome.append(ChromeEntry(time_, kv["domain"], kv["title"],
                                            int(kv["active_tabs"]), int(kv["duration_sec"])))
        elif kind == "IDLE_START":
            idle_reason = kv.get("reason", "")
        elif kind == "IDLE_END":
            facts.idle_blocks.append(IdleBlock(idle_reason, int(kv["duration_sec"])))
    for (pname, cmd), is_failing in failing.items():
        if is_failing:
            facts.projects[pname].failures_open += 1
            facts.projects[pname].open_cmds.append(cmd)
    return facts


# ----------------------------------------------------------------- prompt ---
def facts_block(f: Facts) -> str:
    lines = [f"EMPLOYEE: {f.employee}", f"DATE: {f.date}",
             f"ACTIVE_TIME: {f.active_sec} s ({fmt_hm(f.active_sec)})",
             f"IDLE_TIME: {f.idle_sec} s ({fmt_hm(f.idle_sec)})", "PROJECTS:"]
    for p in f.projects.values():
        if not p.files:
            lines.append(f"- {p.name}: opened only, no code changes")
            continue
        lines.append(f"- {p.name}: net {p.net:+d} lines (added {p.added}, removed {p.removed}); "
                     f"commits {len(p.commits)}; test failures fixed {p.failures_fixed}; "
                     f"test failures still open {p.failures_open}")
        for path, s in p.files.items():
            lines.append(f"    file {path}: +{s.added} / -{s.removed} ({s.edits} edit{'s' if s.edits != 1 else ''})")
        for c in p.commits:
            lines.append(f"    commit {c.hash} on {c.branch}: {c.message}")
        for cmd in p.fixed_cmds:
            lines.append(f"    fixed failure: {cmd}")
        for cmd in p.open_cmds:
            lines.append(f"    open failure: {cmd}")
    lines.append(f"TOTALS: commits {f.total_commits}; test failures fixed {f.total_fixed}; "
                 f"test failures still open {f.total_open}")
    pk = f.peak
    if pk:
        lines.append(f"CHROME: peak {pk.tabs} tabs on {pk.domain}; total browsing "
                     f"{sum(c.duration for c in f.chrome)} s")
    if f.chrome:
        lg = max(f.chrome, key=lambda c: c.duration)
        lines.append(f"CHROME_LONGEST_SESSION: {lg.domain} \"{lg.title}\" for {lg.duration} s")
    for b in f.idle_blocks:
        lines.append(f"IDLE_BLOCK: {b.reason} {b.duration} s")
    return "\n".join(lines)


def build_prompt(f: Facts) -> str:
    return f"""Write an End-of-Day (EOD) Markdown report using ONLY the facts below.
Rules: copy every number, file path and commit hash exactly. Do not calculate anything. Do not invent files, commits, tests or times of day.
Use exactly these three sections, with these headings:
## Projects & Code Changes   (one sub-heading per project with its net lines, then each file with +added / -removed; skip projects with no code changes)
## Activity Summary   (active time, idle time, Chrome peak tabs and the longest Chrome session)
## Issues Resolved & Status   (per project: commits with hashes, test failures fixed, test failures still open)

FACTS:
{facts_block(f)}
"""


# --------------------------------------------------------------- renderer ---
def _pl(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def render_report(f: Facts) -> str:
    """A fully correct report written by code. Used to prove the validator has no false positives."""
    L = [f"# EOD Report: {f.employee} ({f.date})", "", "## Projects & Code Changes", ""]
    edited = [p for p in f.projects.values() if p.files]
    if not edited:
        L += ["No code changes were recorded.", ""]
    for p in edited:
        L.append(f"### {p.name} (net {p.net:+d})")
        for path, st in p.files.items():
            L.append(f"- `{path}`: +{st.added} / -{st.removed} ({_pl(st.edits, 'edit')})")
        L.append("")
    opened = [p.name for p in f.projects.values() if not p.files]
    if opened:
        L += [f"Opened with no code changes: {', '.join(opened)}.", ""]
    L += ["## Activity Summary"]
    if f.chrome:
        domain_totals: dict[str, int] = {}
        for entry in f.chrome:
            dom = entry.domain or "other"
            domain_totals[dom] = domain_totals.get(dom, 0) + (entry.duration or 0)
        top_domains = sorted(domain_totals.items(), key=lambda kv: kv[1], reverse=True)[:5]
        dom_strs = [f"{dom} ({fmt_hm(secs)})" for dom, secs in top_domains]
        L.append(f"- Top browser domains: {', '.join(dom_strs)}")
        pk, lg = f.peak, max(f.chrome, key=lambda c: c.duration)
        L += [f"- Chrome peak: {pk.tabs} tabs ({pk.domain}, {pk.duration} s)",
              f"- Longest Chrome session: {lg.domain}, {lg.duration} s"]
    L += [f"- Active time: {f.active_sec} s ({fmt_hm(f.active_sec)})",
          f"- Idle time: {f.idle_sec} s ({fmt_hm(f.idle_sec)})"]
    L += ["", "## Issues Resolved & Status"]
    for p in f.projects.values():
        c = _pl(len(p.commits), "commit")
        if p.commits:
            c += " (" + ", ".join(f"`{x.hash}`" for x in p.commits) + ")"
        t = f"{_pl(p.failures_fixed, 'test failure')} fixed"
        if p.failures_open:
            t += f", {_pl(p.failures_open, 'test failure')} still open"
        L.append(f"- {p.name}: {c}, {t}.")
    L.append(f"- Total: {_pl(f.total_commits, 'commit')}, {_pl(f.total_fixed, 'test failure')} fixed, "
             f"{f.total_open} still open.")
    return "\n".join(L) + "\n"


# -------------------------------------------------------------- validator ---
def _num(n: int) -> str:
    return rf"(?<![\d.,]){n}(?!\d|\.\d)"


def _has(text: str, n: int) -> bool:
    return re.search(_num(n), text) is not None


def _has_signed(text: str, n: int) -> bool:
    if n > 0:  # a positive net must not be written with a minus sign
        return re.search(rf"(?<![\d.,\-\u2212\u2013])\+?{n}(?!\d|\.\d)", text) is not None
    if n == 0:
        return re.search(r"(?<![\d.,])[+\-\u2212\u2013]?0(?!\d|\.\d)", text) is not None
    return re.search(rf"(?<![\d.,])[-\u2212\u2013]\s?{-n}(?!\d|\.\d)", text) is not None


def _net_values(text: str) -> list[int]:
    """Numbers written right next to the word 'net', e.g. 'net +66', 'Net: -41', '66 net'."""
    sign = lambda x: -1 if x[:1] in "-\u2212\u2013" else 1
    vals = []
    for m in re.finditer(r"net\b[^\d+\-\u2212\u2013\n]{0,25}([+\-\u2212\u2013]?\s?\d+)(?![\d.])", text, re.I):
        x = m.group(1).replace(" ", "")
        vals.append(sign(x) * int(x.lstrip("+-\u2212\u2013")))
    for m in re.finditer(r"(?<![\d.,])([+\-\u2212\u2013]?\d+)\s*(?:lines?\s*)?net\b", text, re.I):
        x = m.group(1)
        vals.append(sign(x) * int(x.lstrip("+-\u2212\u2013")))
    return vals


def _hms(sec: int) -> set[str]:
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return {f"{h}:{m:02d}:{s:02d}", f"{h:02d}:{m:02d}:{s:02d}"}


def _duration_mentioned(text: str, sec: int, label: str = "") -> bool:
    if label:
        about = [ln for ln in text.splitlines() if label in ln.lower()]
        if about and sec != 0:
            text = "\n".join(about)
    if sec == 0 and label:  # a bare 0 anywhere would match, so look only at lines about this label
        return any(label in ln.lower() and (re.search(r"(?<![\d.,])0(?!\d)", ln) or "none" in ln.lower())
                   for ln in text.splitlines())
    if _has(text, sec) or re.search(_num(sec).replace(str(sec), f"{sec:,}"), text):
        return True
    h, m_floor, m_round = sec // 3600, (sec % 3600) // 60, round((sec % 3600) / 60)
    for hh, mm in re.findall(r"(\d+)\s*h(?:ours?|rs?)?[\s,]*(?:and\s*)?(\d+)\s*m", text, re.I):
        if int(hh) == h and int(mm) in (m_floor, m_round):
            return True
    return any(x in text for x in _hms(sec)) or bool(
        re.search(rf"(?<![\d:]){h}:{m_floor:02d}(?![\d:])", text))


GENERIC_LABELS = {"www", "docs", "mail", "app", "api", "internal", "company", "com", "org",
                  "io", "so", "net", "dev", "co", "edu", "gov"}


def _norm(s: str) -> str:
    return s.lower().replace(" ", "")


def validate_report(report: str, facts: Facts) -> list[str]:
    errors: list[str] = []
    add = errors.append
    low = report.lower()

    # ---- format
    for label, pat in [("Projects & Code Changes", r"projects\s*(?:&|and)\s*code changes"),
                       ("Activity Summary", r"activity summary"),
                       ("Issues Resolved & Status", r"issues resolved")]:
        if not re.search(rf"^#{{2,3}}\s.*{pat}", report, re.I | re.M):
            add(f"[FORMAT] missing section heading: {label}")
    if "group by project" in low or "net lines added/removed)" in low:
        add("[FORMAT] prompt instructions were copied into the report")
    if report.count("```") % 2:
        add("[FORMAT] unbalanced code fence")

    # ---- attribute each line to a project (handles nested bullets)
    names = list(facts.projects)
    attributed: dict[str, list[str]] = {n: [] for n in names}
    claims: list[tuple[str, str | None, bool]] = []  # (line, owner, is_total)
    current: str | None = None
    for line in report.splitlines():
        if re.match(r"^#{1,2}\s", line):
            current = None
        mentioned = [n for n in names if n.lower() in line.lower()]
        if len(mentioned) == 1:
            current = mentioned[0]
            owner = current
        elif len(mentioned) > 1:
            current, owner = None, None
        else:
            owner = current
        if owner:
            attributed[owner].append(line)
        claims.append((line, owner, "total" in line.lower()))

    # ---- per-project net lines and per-file totals
    for p in facts.projects.values():
        if not p.files:
            continue
        lines_p = attributed[p.name]
        if p.net not in _net_values("\n".join(lines_p)):
            add(f"[NET] {p.name}: net {p.net:+d} not found next to the word 'net' "
                f"(added {p.added}, removed {p.removed})")
        bases = {os.path.basename(fp): fp for fp in p.files}
        blocks: dict[str, list[str]] = {fp: [] for fp in p.files}
        cur = None
        for ln in lines_p:
            if any(n.lower() in ln.lower() for n in names):
                cur = None
            hit = [b_ for b_ in bases if b_ in ln]
            if hit:
                cur = bases[max(hit, key=len)]
            elif not ln.strip() or ln.lstrip().startswith("#"):
                cur = None
            if cur:
                blocks[cur].append(ln)
        for path, st in p.files.items():
            if not blocks[path]:
                add(f"[FILE] {p.name}: missing file {path}")
                continue
            blk = re.sub(r"\(?\b\d+\s+edits?\b\)?", "", "\n".join(blocks[path]), flags=re.I)
            need = {st.added: 1}
            need[st.removed] = need.get(st.removed, 0) + 1
            if any(len(re.findall(_num(n), blk)) < c for n, c in need.items()):
                add(f"[FILE] {p.name}: {path} should be +{st.added} / -{st.removed}")

    # ---- commits and test-failure counts
    def allowed_commits(owner, is_total):
        if is_total:
            return {facts.total_commits}
        if owner:
            return {len(facts.projects[owner].commits)}
        return {len(p.commits) for p in facts.projects.values()} | {facts.total_commits}

    def allowed_failures(owner, is_total):
        if is_total:
            return {facts.total_fixed, facts.total_open, facts.total_fixed + facts.total_open}
        if owner:
            p = facts.projects[owner]
            return {p.failures_fixed, p.failures_open, p.failures_fixed + p.failures_open}
        out = set()
        for p in facts.projects.values():
            out |= {p.failures_fixed, p.failures_open, p.failures_fixed + p.failures_open}
        return out | {facts.total_fixed, facts.total_open, facts.total_fixed + facts.total_open}

    for line, owner, is_total in claims:
        c_nums = [int(x) for x in re.findall(r"\b(\d{1,3})\s+commits?", line, re.I)]
        c_nums += [int(x) for x in re.findall(r"commits?(?:\s+made)?[\s:*\-]*?(\d{1,3})(?!\w)", line, re.I)]
        for n in c_nums:
            ok = allowed_commits(owner, is_total)
            if n not in ok:
                add(f"[COMMITS] {'total' if is_total else owner or 'overall'}: report says {n}, log has {sorted(ok)}")
        f_nums = [int(x) for x in re.findall(r"\b(\d{1,3})\s+(?:test\s+|unit\s+)?(?:failures?|failing)", line, re.I)]
        f_nums += [int(x) for x in re.findall(
            r"failures?(?:\s+fixed|\s+resolved)?[\s:*\-]*?(\d{1,3})(?!\w)", line, re.I)]
        for n in f_nums:
            ok = allowed_failures(owner, is_total)
            if n not in ok:
                add(f"[FAILURES] {'total' if is_total else owner or 'overall'}: report says {n}, log has {sorted(ok)}")

    real_hashes = {c.hash for p in facts.projects.values() for c in p.commits}
    for h in sorted(real_hashes):
        if h not in report:
            add(f"[COMMITS] commit {h} is missing")

    # ---- hallucination checks
    for h in set(re.findall(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7}\b", report)):
        if h not in real_hashes:
            add(f"[HALLUCINATION] commit hash {h} is not in the log")
    known_files = {fp for p in facts.projects.values() for fp in p.files}
    known_bases = {os.path.basename(fp) for fp in known_files}
    for tok in set(re.findall(r"[\w./-]+\.(?:ts|tsx|js|jsx|py|go|css|md|json|ya?ml|rs|java)\b", report)):
        if tok not in known_files and os.path.basename(tok) not in known_bases:
            add(f"[HALLUCINATION] file {tok} is not in the log")
    allowed_hms = set(facts.times)
    for sec in [facts.active_sec, facts.idle_sec] + [b.duration for b in facts.idle_blocks] \
            + [c.duration for c in facts.chrome]:
        allowed_hms |= _hms(sec)
    allowed_hms |= {t.lstrip("0") or "0" for t in facts.times}
    for tok in set(re.findall(r"(?<![\d:])\d{1,2}:\d{2}:\d{2}(?![\d:])", report)):
        if tok not in allowed_hms and tok.lstrip("0") not in allowed_hms:
            add(f"[HALLUCINATION] time {tok} is not a log time or a real duration")

    # ---- active / idle
    if not _duration_mentioned(report, facts.active_sec, "active"):
        add(f"[ACTIVE] active time {facts.active_sec} s ({fmt_hm(facts.active_sec)}) not found")
    if not _duration_mentioned(report, facts.idle_sec, "idle"):
        add(f"[IDLE] idle time {facts.idle_sec} s ({fmt_hm(facts.idle_sec)}) not found")

    # ---- chrome
    pk = facts.peak
    if pk:
        if not _has(report, pk.tabs):
            add(f"[CHROME] peak tab count {pk.tabs} not found")
        for line in report.splitlines():
            tab_nums = [int(x) for x in re.findall(r"(\d+)\s+(?:active\s+)?tabs?", line, re.I)]
            if any(n > pk.tabs for n in tab_nums):
                add(f"[CHROME] tab count above the real peak {pk.tabs}: {line.strip()[:70]}")
            if "peak" in line.lower() and any(n != pk.tabs for n in tab_nums):
                add(f"[CHROME] peak should be {pk.tabs} tabs: {line.strip()[:70]}")
        dom_keys = {c.domain: [x for x in c.domain.lower().split(".") if x not in GENERIC_LABELS]
                    for c in facts.chrome}
        for line in report.splitlines():
            nl = _norm(line)
            hit = {d for d, ks in dom_keys.items() if any(k in nl for k in ks)}
            if len(hit) != 1:
                continue
            d = next(iter(hit))
            real = {c.duration for c in facts.chrome if c.domain == d}
            real_min = {x // 60 for x in real} | {round(x / 60) for x in real}
            for n in re.findall(r"(\d+)\s*(?:s\b|secs?\b|seconds?\b)", line, re.I):
                if int(n) not in real:
                    add(f"[CHROME] {d}: {n} s is not in the log (log has {sorted(real)})")
            for n in re.findall(r"(\d+)\s*min", line, re.I):
                if int(n) not in real_min:
                    add(f"[CHROME] {d}: {n} min is not in the log (log has {sorted(real)} s)")
    return errors


# -------------------------------------------------------------------- CLI ---
if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "facts":
        print(facts_block(parse_log(Path(sys.argv[2]).read_text(encoding="utf-8"))))
    elif len(sys.argv) >= 4 and sys.argv[1] == "check":
        f = parse_log(Path(sys.argv[2]).read_text(encoding="utf-8"))
        errs = validate_report(Path(sys.argv[3]).read_text(encoding="utf-8"), f)
        print("\n".join(errs) if errs else "PASS: report matches the log")
        sys.exit(1 if errs else 0)
    else:
        print(__doc__)
