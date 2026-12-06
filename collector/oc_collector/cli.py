import argparse
import json
import logging
import os
import sys
import threading
import time
from pathlib import Path
from typing import List, Optional
import httpx

from oc_collector.config import CollectorConfig
from oc_collector.consent import ConsentGate
from oc_collector.control.server import ControlServer, ControlState
from oc_collector.security_storage import SecureTokenStore
from oc_collector.models import RawEvent
from oc_collector.platform import get_platform_probes
from oc_collector.policy import merge_policy
from oc_collector.sources.app_focus import AppFocusSource
from oc_collector.sources.browser_bridge import BrowserBridgeState, create_browser_bridge_server
from oc_collector.sources.base import Source
from oc_collector.sources.files import FileWatcherSource
from oc_collector.sources.git import GitCommitSource
from oc_collector.sources.idle import IdleSource
from oc_collector.sources.replay import ReplaySource
from oc_collector.sources.session import SessionSource
from oc_collector.sources.terminal import TerminalSource
from oc_collector.spool import SpoolStorage
from oc_collector.uploader import BatchUploader

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("oc_collector")


def cmd_consent(args: argparse.Namespace, config: CollectorConfig) -> int:
    gate = ConsentGate(config.consent_file_path)
    if args.accept:
        gate.accept()
        print(f"Consent accepted for notice version {gate.status()['notice_version']}.")
        return 0
    st = gate.status()
    print("Consent Status:")
    print(f"  Accepted:        {st['accepted']}")
    print(f"  Notice Version:  {st['notice_version']}")
    print(f"  Accepted At:     {st['accepted_at']}")
    print(f"  Paused:          {st['paused']}")
    print(f"  Capture Allowed: {st['capture_allowed']}")
    return 0


def cmd_pause(args: argparse.Namespace, config: CollectorConfig) -> int:
    gate = ConsentGate(config.consent_file_path)
    gate.pause()
    print("Activity capture paused.")
    return 0


def cmd_resume(args: argparse.Namespace, config: CollectorConfig) -> int:
    gate = ConsentGate(config.consent_file_path)
    if not gate.is_consented():
        print("Error: Cannot resume before consent is accepted. Run 'oc_collector consent --accept' first.", file=sys.stderr)
        return 1
    gate.resume()
    print("Activity capture resumed.")
    return 0


def cmd_status(args: argparse.Namespace, config: CollectorConfig) -> int:
    gate = ConsentGate(config.consent_file_path)
    spool = SpoolStorage(config.spool_db_path, config.spool_size_cap)

    st = gate.status()
    print("=== OpenClaw Collector Status ===")
    print(f"Consent Accepted:    {st['accepted']}")
    print(f"Capture Allowed:     {st['capture_allowed']}")
    print(f"Capture Paused:      {st['paused']}")
    print(f"Backend URL:         {config.backend_url}")
    print(f"Device Token Set:    {'Yes' if bool(config.device_token) else 'No'}")
    print(f"Unbatched Events:    {spool.count_unbatched_events()}")
    print(f"Pending Batches:     {spool.count_pending_batches()}")
    print(f"Total Spooled Evts:  {spool.count_total_events()}")
    print(f"Browser Bridge Port: {config.browser_bridge_port}")
    return 0


def cmd_preview(args: argparse.Namespace, config: CollectorConfig) -> int:
    spool = SpoolStorage(config.spool_db_path, config.spool_size_cap)
    events = spool.get_preview_events(limit=args.limit)
    print(f"Previewing {len(events)} spooled events:")
    for i, ev in enumerate(events, 1):
        print(f"[{i}] source={ev.source_type}/{ev.source_name} kind={ev.payload.get('event_kind')} at={ev.payload.get('occurred_at')}")
        print(f"    subject={ev.payload.get('subject')} container={ev.payload.get('container')}")
        print(f"    metrics={json.dumps(ev.payload.get('metrics', {}))} attributes={json.dumps(ev.payload.get('attributes', {}))}")
    return 0


def cmd_flush(args: argparse.Namespace, config: CollectorConfig) -> int:
    gate = ConsentGate(config.consent_file_path)
    if not gate.is_consented():
        print("Error: Consent has not been accepted.", file=sys.stderr)
        return 1
    spool = SpoolStorage(config.spool_db_path, config.spool_size_cap)
    uploader = BatchUploader(config, spool)

    app_data_dir = (
        Path(config.local_app_data_dir)
        if config.local_app_data_dir
        else (Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local" / "share"))) / "OpenClaw")
    )
    token_store = SecureTokenStore(app_data_dir)
    if not config.device_token:
        stored_device_token = token_store.load_token("device_token")
        if stored_device_token:
            config.device_token = stored_device_token
    control_state = ControlState(
        config=config,
        spool=spool,
        consent=gate,
        token_store=token_store,
        uploader=uploader,
    )
    control_server = ControlServer(control_state, port=config.control_port)
    control_server.start()
    print("Flushing spool to backend...")
    uploaded = uploader.flush_all(max_batches=args.max_batches)
    print(f"Successfully uploaded {uploaded} batches.")
    return 0


def cmd_doctor(args: argparse.Namespace, config: CollectorConfig) -> int:
    print(f"Checking connectivity to {config.backend_url}...")
    if not config.device_token:
        print("[FAIL] Device token is empty. Set COLLECTOR_DEVICE_TOKEN or configure in collector.toml.")
        return 1

    url = f"{config.backend_url.rstrip('/')}/v1/device/whoami"
    headers = {"Authorization": f"Bearer {config.device_token}"}
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                print("[OK] Device authenticated successfully:")
                print(f"     Employee ID:    {data.get('employee_id')}")
                print(f"     Workstation ID: {data.get('workstation_id')}")
                return 0
            elif resp.status_code == 401:
                print(f"[FAIL] 401 Unauthorized: Invalid or revoked device token.")
                return 1
            else:
                print(f"[FAIL] Unexpected response: {resp.status_code} {resp.text}")
                return 1
    except Exception as exc:
        print(f"[FAIL] Connection error: {exc}")
        return 1


def cmd_hook_snippet(args: argparse.Namespace, config: CollectorConfig) -> int:
    shell = getattr(args, "shell", "powershell").lower()
    hooks_dir = Path(__file__).resolve().parent / "hooks"

    if shell in ("powershell", "ps1", "pwsh"):
        hook_file = hooks_dir / "powershell_hook.ps1"
        print("# --- Add this snippet to your $PROFILE ---")
        if hook_file.is_file():
            print(hook_file.read_text(encoding="utf-8"))
        print("# Trigger Invoke-OpenClawPreCommand in your prompt function or Set-PSReadLineKeyHandler.")
        print("# ----------------------------------------")
        return 0
    elif shell in ("bash", "sh", "zsh"):
        hook_file = hooks_dir / "bash_hook.sh"
        print("# --- Add this snippet to your ~/.bashrc or ~/.zshrc ---")
        if hook_file.is_file():
            print(hook_file.read_text(encoding="utf-8"))
        print("# Trigger openclaw_preexec in your PROMPT_COMMAND or preexec hook.")
        print("# -----------------------------------------------------")
        return 0
    else:
        print(f"Unknown shell '{shell}'. Supported: powershell, bash.", file=sys.stderr)
        return 1


def cmd_run(args: argparse.Namespace, config: CollectorConfig) -> int:
    gate = ConsentGate(config.consent_file_path)
    if not gate.is_consented():
        print("Error: Collector cannot run before consent is accepted.", file=sys.stderr)
        print("Run: oc_collector consent --accept", file=sys.stderr)
        return 1

    spool = SpoolStorage(config.spool_db_path, config.spool_size_cap)
    uploader = BatchUploader(config, spool)

    app_data_dir = (
        Path(config.local_app_data_dir)
        if config.local_app_data_dir
        else (Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local" / "share"))) / "OpenClaw")
    )
    token_store = SecureTokenStore(app_data_dir)
    if not config.device_token:
        stored_device_token = token_store.load_token("device_token")
        if stored_device_token:
            config.device_token = stored_device_token
    control_state = ControlState(
        config=config,
        spool=spool,
        consent=gate,
        token_store=token_store,
        uploader=uploader,
    )
    control_server = ControlServer(control_state, port=config.control_port)
    control_server.start()

    def emitter(event: RawEvent) -> None:
        if gate.is_capture_allowed():
            spool.append_event(event)

    pairing_secret_file = app_data_dir / "pairing.secret"
    pairing_secret = (
        pairing_secret_file.read_text(encoding="utf-8").strip()
        if pairing_secret_file.exists()
        else ""
    )
    try:
        control_state.policy_syncer.sync_once()
    except Exception as exc:
        logging.getLogger("oc_collector.cli").warning("Initial policy sync failed: %s", exc)
    def _bridge_policy() -> dict:
        org = control_state.policy_syncer.org_policy.get("policy", control_state.policy_syncer.org_policy)
        work = list(dict.fromkeys([*(org.get("work_domains") or []), *(control_state.local_settings.get("work_domains") or [])]))
        private = list(dict.fromkeys(control_state.local_settings.get("private_domains") or []))
        denied = list(dict.fromkeys(org.get("denied_domains") or []))
        return {
            "browser_tracking_enabled": bool(org.get("browser_tracking_enabled", False)),
            "work_domains": work,
            "private_domains": private,
            "denied_domains": denied,
        }

    def _update_browser_mark(domain: str, mark: str) -> dict:
        with control_state.lock:
            work = list(control_state.local_settings.get("work_domains", []))
            private = list(control_state.local_settings.get("private_domains", []))
            work = [d for d in work if d != domain]
            private = [d for d in private if d != domain]
            if mark == "work":
                work.append(domain)
            elif mark == "private":
                private.append(domain)
            control_state.local_settings["work_domains"] = work
            control_state.local_settings["private_domains"] = private
            control_state.settings_path.parent.mkdir(parents=True, exist_ok=True)
            control_state.settings_path.write_text(
                json.dumps(control_state.local_settings, indent=2), encoding="utf-8"
            )
            return _bridge_policy()

    bridge_state = BrowserBridgeState(
        pairing_secret=pairing_secret,
        get_policy=_bridge_policy,
        update_mark=_update_browser_mark,
        on_events=lambda events: [
            emitter(
                RawEvent(
                    source_type="browser",
                    source_name="extension",
                    payload={
                        "event_kind": "browser_activity",
                        "occurred_at": ev.get("ts") or datetime.now(timezone.utc).isoformat(),
                        "subject": ev.get("domain"),
                        "container": None,
                        "metrics": {
                            "duration_sec": ev.get("duration_seconds", 0),
                            "active_tabs": ev.get("open_tabs", 0),
                        },
                        "attributes": {"domain": ev.get("domain", "")},
                    },
                )
            )
            for ev in events
        ],
    )
    control_state.browser_bridge_state = bridge_state
    bridge_server = None
    try:
        bridge_server = create_browser_bridge_server(bridge_state, port=config.browser_bridge_port)
        threading.Thread(target=bridge_server.serve_forever, daemon=True).start()
    except OSError as exc:
        logger.error("Browser bridge failed to bind port %d: %s", config.browser_bridge_port, exc)
        control_state.browser_bridge_error = f"port_busy:{config.browser_bridge_port}"

    sources: List[Source] = []
    session_src: Optional[SessionSource] = None
    idle_src: Optional[IdleSource] = None
    app_focus_src: Optional[AppFocusSource] = None

    if args.source == "replay":
        if not args.log:
            print("Error: --log path required when --source replay", file=sys.stderr)
            return 1
        replay_source = ReplaySource(args.log, speed=args.speed)
        sources.append(replay_source)
    else:
        # Resolve platform probes for live sources
        fg_probe = None
        idle_probe = None
        try:
            fg_probe, idle_probe = get_platform_probes()
        except NotImplementedError as exc:
            if args.source in ("session", "idle", "app_focus", "all"):
                logger.warning("Platform probes not implemented on this OS: %s", exc)

        if args.source in ("session", "all"):
            if idle_probe:
                session_src = SessionSource(config, spool, idle_probe)
                sources.append(session_src)
        if args.source in ("idle", "all"):
            if idle_probe:
                idle_src = IdleSource(config, idle_probe)
                sources.append(idle_src)
        if args.source in ("app_focus", "all"):
            if fg_probe:
                app_focus_src = AppFocusSource(config, fg_probe)
                sources.append(app_focus_src)
        if args.source in ("terminal", "all"):
            sources.append(TerminalSource(config))
        if args.source in ("files", "all"):
            sources.append(FileWatcherSource(config))
        if args.source in ("git", "all"):
            sources.append(GitCommitSource(config, spool))

    threads: List[threading.Thread] = []
    for s in sources:
        t = threading.Thread(target=s.start, args=(emitter,), daemon=True, name=f"Source-{s.name}")
        threads.append(t)
        t.start()

    stop_event = threading.Event()
    uploader_lock = threading.Lock()

    def uploader_loop() -> None:
        while not stop_event.is_set():
            if stop_event.wait(timeout=config.batch_interval_seconds):
                break
            with uploader_lock:
                uploader.flush_all(max_batches=10)

    uploader_thread = threading.Thread(target=uploader_loop, daemon=True, name="Uploader")
    uploader_thread.start()

    logger.info("Collector started. Press Ctrl+C to terminate.")
    try:
        if args.source == "replay":
            for t in threads:
                t.join()
            logger.info("Replay finished. Flushing spool...")
            stop_event.set()
            with uploader_lock:
                uploader.flush_all(max_batches=50)
        else:
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Shutting down collector...")
    finally:
        stop_event.set()
        bridge_server.shutdown()
        bridge_server.server_close()
        control_server.stop()
        for s in sources:
            s.stop()
        if idle_src:
            idle_src.flush_on_exit(emitter)
        if app_focus_src:
            app_focus_src.flush_on_exit(emitter)
        if session_src:
            session_src.close_current_session(emitter)
        with uploader_lock:
            uploader.flush_all(max_batches=50)
        logger.info("Collector stopped.")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="oc_collector", description="OpenClaw Activity Collector")
    parser.add_argument("--config", "-c", default="collector.toml", help="Path to collector.toml")

    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    # consent
    p_consent = subparsers.add_parser("consent", help="Inspect or accept employee consent")
    p_consent.add_argument("--accept", action="store_true", help="Accept the data collection notice")

    # pause & resume
    subparsers.add_parser("pause", help="Pause event capture")
    subparsers.add_parser("resume", help="Resume event capture")

    # status
    subparsers.add_parser("status", help="Show collector and spool status")

    # preview
    p_prev = subparsers.add_parser("preview", help="Preview spooled events")
    p_prev.add_argument("--limit", type=int, default=20, help="Number of events to display")

    # flush
    p_flush = subparsers.add_parser("flush", help="Flush spooled events to backend immediately")
    p_flush.add_argument("--max-batches", type=int, default=50, help="Max batches to flush")

    # doctor
    subparsers.add_parser("doctor", help="Check backend connectivity and device token")

    # hook-snippet
    p_hook = subparsers.add_parser("hook-snippet", help="Print shell hook snippet for terminal activity capture")
    p_hook.add_argument("--shell", default="powershell", choices=["powershell", "bash"], help="Shell type")

    # run
    p_run = subparsers.add_parser("run", help="Run the collector service")
    p_run.add_argument(
        "--source",
        default="all",
        choices=["replay", "files", "git", "session", "idle", "app_focus", "terminal", "all"],
        help="Source to run",
    )
    p_run.add_argument("--log", help="Path to eval log file (for --source replay)")
    p_run.add_argument("--speed", type=float, default=0.0, help="Replay speed multiplier (0.0=instant)")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = CollectorConfig.load_toml(args.config)

    commands = {
        "consent": cmd_consent,
        "pause": cmd_pause,
        "resume": cmd_resume,
        "status": cmd_status,
        "preview": cmd_preview,
        "flush": cmd_flush,
        "doctor": cmd_doctor,
        "hook-snippet": cmd_hook_snippet,
        "run": cmd_run,
    }

    handler = commands.get(args.subcommand)
    if not handler:
        parser.print_help()
        return 1
    return handler(args, config)


if __name__ == "__main__":
    sys.exit(main())
