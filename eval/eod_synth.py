"""Seeded synthetic activity-log generator with exact ground truth.

generate_log(seed) always returns the same log for the same seed, in the same format as the
real logs, plus a `truth` dict built independently of parse_log (so the parser is tested too).
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

PROFILES = ["random", "single_project", "no_commits", "no_edits", "no_idle",
            "no_chrome", "negative_net", "large", "random", "random"]

NAMES = ["Alice Rahman", "Marcus Lee", "Nadia Karim", "Tanvir Ahmed", "Priya Nair",
         "Omar Haddad", "Sofia Marin", "Kenji Sato", "Lena Fischer", "Rafi Chowdhury"]
PROJECTS = ["billing-service", "search-api", "mobile-app", "data-pipeline", "admin-portal",
            "auth-gateway", "notifications-worker", "reporting-dashboard", "inventory-service",
            "docs-site", "infra-scripts", "checkout-web"]
STEMS = ["orderSync", "userCache", "tokenRefresh", "invoiceBuilder", "searchIndex", "rateLimiter",
         "eventBus", "paymentRouter", "configLoader", "metricsExporter", "pageLayout", "formState"]
TEMPLATES = ["src/services/{n}.ts", "src/components/{n}.tsx", "src/hooks/{n}.ts", "app/{n}.py",
             "internal/{n}.go", "src/styles/{n}.css", "lib/{n}.js", "src/{n}.rs"]
CMDS = ["npm run test", "pytest", "go test ./...", "npm run lint", "cargo test", "npm run build"]
DOMAINS = [("stackoverflow.com", "Handling retries in async code"), ("github.com", "Pull request review"),
           ("docs.python.org", "asyncio reference"), ("youtube.com", "Conference talk recording"),
           ("jira.company.internal", "Sprint board"), ("notion.so", "Release checklist"),
           ("figma.com", "Dashboard mockups"), ("tanstack.com", "Table pagination docs"),
           ("grafana.company.internal", "Latency dashboard"), ("reddit.com", "Architecture discussion")]
IDLE_REASONS = ["no_keyboard_mouse_input", "screen_locked"]
SCENARIOS = {"pass": ["PASS"], "fixed": ["FAIL", "PASS"], "open": ["FAIL"],
             "double_fix": ["FAIL", "FAIL", "PASS"], "fixed_then_open": ["FAIL", "PASS", "FAIL"]}
SCENARIO_COUNTS = {"pass": (0, 0), "fixed": (1, 0), "open": (0, 1), "double_fix": (1, 0),
                   "fixed_then_open": (1, 1)}


def profile_for(seed: int) -> str:
    return PROFILES[seed % len(PROFILES)]


def generate_log(seed: int, profile: str | None = None) -> tuple[str, dict]:
    """Deterministic for a given seed. Time gaps shrink automatically if a day would run past 22:00."""
    for scale in (1.0, 0.7, 0.5, 0.35, 0.25):
        try:
            return _generate(seed, profile, scale)
        except OverflowError:
            continue
    raise RuntimeError(f"could not fit seed {seed} into one day")


def _generate(seed: int, profile: str | None, scale: float) -> tuple[str, dict]:
    rnd = random.Random(seed)
    profile = profile or profile_for(seed)
    employee = rnd.choice(NAMES)
    t = datetime(2026, 11, rnd.randint(2, 27), rnd.randint(8, 9), rnd.randint(0, 59), rnd.randint(0, 59))
    start, lines = t, []

    def emit(kind: str, rest: str = "") -> None:
        lines.append(f"[{t:%Y-%m-%d %H:%M:%S}] {kind} {rest}".rstrip())

    def tick(lo: int, hi: int) -> None:
        nonlocal t
        lo = max(1, int(lo * scale))
        hi = max(lo, int(hi * scale))
        t += timedelta(seconds=rnd.randint(lo * 60, hi * 60))

    spacing = (2, 9) if profile == "large" else (6, 25)
    n_proj = {"single_project": 1, "large": 5}.get(profile, rnd.randint(2, 4))
    names = rnd.sample(PROJECTS, n_proj + (1 if rnd.random() < 0.35 else 0))
    editing = set() if profile == "no_edits" else set(names[:n_proj])
    order = names[:]
    rnd.shuffle(order)
    first_editing = next((p for p in order if p in editing), None)

    n_chrome = 0 if profile == "no_chrome" else rnd.randint(1, 6)
    n_idle = 0 if profile == "no_idle" else rnd.randint(1, 3)
    tabs_pool = rnd.sample(range(3, 31), n_chrome)
    dur_pool = rnd.sample(range(60, 900, 7), n_chrome)
    chrome_left, idle_left = n_chrome, n_idle
    truth = {"projects": {}, "chrome": [], "idle_blocks": []}

    def emit_chrome() -> None:
        nonlocal chrome_left
        chrome_left -= 1
        tick(2, 10)
        dom, title = rnd.choice(DOMAINS)
        tabs, dur = tabs_pool.pop(), dur_pool.pop()
        emit("BROWSER_ACTIVITY", f'app="Chrome" active_tabs={tabs} domain="{dom}" title="{title}" duration_sec={dur}')
        truth["chrome"].append((dom, tabs, dur))

    def emit_idle() -> None:
        nonlocal idle_left, t
        idle_left -= 1
        tick(5, 15)
        reason = rnd.choice(IDLE_REASONS)
        emit("IDLE_START", f'reason="{reason}"')
        dur = max(60, int(rnd.randint(300, 3600) * scale))
        t += timedelta(seconds=dur)
        emit("IDLE_END", f"duration_sec={dur} ({dur // 60}m {dur % 60:02d}s)")
        truth["idle_blocks"].append((reason, dur))

    emit("SESSION_START", f'user="{employee}" workstation="DEV-PC-{rnd.randint(1, 30):02d}"')
    for p in order:
        tick(3, 15)
        emit("IDE_OPEN", f'project="{p}" editor="VSCode"')
        pt = {"files": {}, "commits": [], "fixed": 0, "open": 0, "fixed_cmds": [], "open_cmds": []}
        truth["projects"][p] = pt
        if p in editing:
            k = rnd.randint(4, 5) if profile == "large" else rnd.randint(1, 4)
            paths = [tpl.format(n=stem) for tpl, stem in zip(rnd.sample(TEMPLATES, k), rnd.sample(STEMS, k))]
            edits = []
            for path in paths:
                edits += [path] * rnd.randint(1, 3 if profile == "large" else 4)
            edits = edits[:8]
            rnd.shuffle(edits)
            negative = profile == "negative_net" and p == first_editing
            for path in edits:
                tick(*spacing)
                a = rnd.randint(1, 120)
                r = a + rnd.randint(10, 90) if negative else rnd.randint(0, 60)
                emit("FILE_EDIT", f'project="{p}" file="{path}" lines_added={a} lines_removed={r}')
                fs = pt["files"].setdefault(path, [0, 0, 0])
                fs[0] += a
                fs[1] += r
                fs[2] += 1
            for cmd in rnd.sample(CMDS, rnd.randint(0, 2)):
                scenario = rnd.choices(list(SCENARIOS), weights=[3, 3, 2, 1, 1])[0]
                for status in SCENARIOS[scenario]:
                    tick(2, 12)
                    if status == "PASS":
                        emit("TERMINAL_RUN", f'project="{p}" cmd="{cmd}" status="PASS" exit_code=0')
                    else:
                        emit("TERMINAL_RUN", f'project="{p}" cmd="{cmd}" status="FAIL" exit_code=1 error="assertion failed"')
                fx, op = SCENARIO_COUNTS[scenario]
                pt["fixed"] += fx
                pt["open"] += op
                if fx:
                    pt["fixed_cmds"].append(cmd)
                if op:
                    pt["open_cmds"].append(cmd)
            if profile != "no_commits":
                for _ in range(rnd.choice([0, 1, 1, 2])):
                    tick(2, 10)
                    while True:
                        h = "".join(rnd.choice("0123456789abcdef") for _ in range(7))
                        if any(c.isdigit() for c in h) and any(c.isalpha() for c in h):
                            break
                    emit("GIT_COMMIT", f'project="{p}" branch="feat/{rnd.choice(STEMS)}" hash="{h}" '
                                       f'message="update {rnd.choice(STEMS)}" files_changed={rnd.randint(1, 5)}')
                    pt["commits"].append(h)
        for _ in range(rnd.randint(0, 2)):
            if chrome_left:
                emit_chrome()
        if idle_left and rnd.random() < 0.6:
            emit_idle()
    while chrome_left:
        emit_chrome()
    while idle_left:
        emit_idle()
    tick(5, 20)
    if t.hour >= 22:
        raise OverflowError
    total = int((t - start).total_seconds())
    idle_sum = sum(d for _, d in truth["idle_blocks"])
    truth.update(employee=employee, date=f"{start:%Y-%m-%d}", idle_sec=idle_sum, active_sec=total - idle_sum)
    emit("SESSION_END", f'user="{employee}" total_active_sec={total - idle_sum} total_idle_sec={idle_sum}')
    for pt in truth["projects"].values():
        pt["added"] = sum(v[0] for v in pt["files"].values())
        pt["removed"] = sum(v[1] for v in pt["files"].values())
        pt["net"] = pt["added"] - pt["removed"]
    return "\n".join(lines) + "\n", truth
