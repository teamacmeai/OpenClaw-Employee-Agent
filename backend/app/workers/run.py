from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional
from uuid import UUID

# Ensure backend directory is in sys.path when invoked from repository root or backend
backend_dir = Path(__file__).resolve().parent.parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.clients.ollama import OllamaClient
from app.config import get_settings
from app.db.pool import close_pool
from app.workers.scheduler import WorkerScheduler

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m app.workers.run",
        description="Worker runner and scheduler for processing windows, heartbeats, and daily reports.",
    )
    parser.add_argument(
        "--once",
        choices=["heartbeat", "eod", "late", "windows"],
        help="Run a specific task once and exit.",
    )
    parser.add_argument(
        "--day",
        type=str,
        help="Target date for the run (YYYY-MM-DD). Defaults to today (or yesterday for late).",
    )
    parser.add_argument(
        "--employee",
        type=str,
        help="Target specific employee UUID.",
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Run continuously as scheduler daemon.",
    )
    return parser.parse_args()


def run_scheduler_loop(scheduler: WorkerScheduler) -> None:
    """Continuous scheduler loop:

    - Windows processed every 60 s
    - Facts-only heartbeat report every HEARTBEAT_INTERVAL_HOURS
    - EOD report at EOD_TIME (default 18:00 Asia/Dhaka)
    - Late report regeneration at 09:00 Asia/Dhaka
    """
    settings = scheduler.settings
    tz = scheduler.get_tz()

    last_windows_run = datetime.min.replace(tzinfo=tz)
    last_heartbeat_run = datetime.min.replace(tzinfo=tz)
    last_eod_day: Optional[date] = None
    last_late_day: Optional[date] = None

    eod_hour, eod_min = map(int, settings.eod_time.split(":"))
    late_hour, late_min = 9, 0

    logger.info(
        "Starting worker scheduler daemon. EOD target: %s %s, Heartbeat interval: %d hours.",
        settings.eod_time, settings.eod_timezone, settings.heartbeat_interval_hours
    )

    try:
        while True:
            now_local = datetime.now(tz)
            today = now_local.date()

            # 1. Process windows every 60s
            if (now_local - last_windows_run).total_seconds() >= 60:
                try:
                    scheduler.run_windows_pass()
                except Exception as e:
                    logger.error("Error in scheduled window processing: %s", e)
                last_windows_run = now_local

            # 2. Heartbeat report every HEARTBEAT_INTERVAL_HOURS
            heartbeat_interval_sec = settings.heartbeat_interval_hours * 3600
            if (now_local - last_heartbeat_run).total_seconds() >= heartbeat_interval_sec:
                try:
                    scheduler.run_heartbeat()
                except Exception as e:
                    logger.error("Error in scheduled heartbeat run: %s", e)
                last_heartbeat_run = now_local

            # 3. EOD report at EOD_TIME
            if last_eod_day != today:
                if (now_local.hour > eod_hour) or (now_local.hour == eod_hour and now_local.minute >= eod_min):
                    try:
                        logger.info("Triggering scheduled EOD report run for %s", today)
                        scheduler.run_eod(target_day=today)
                        last_eod_day = today
                    except Exception as e:
                        logger.error("Error in scheduled EOD run: %s", e)

            # 4. Late report regeneration at 09:00
            if last_late_day != today:
                if (now_local.hour > late_hour) or (now_local.hour == late_hour and now_local.minute >= late_min):
                    yesterday = today - timedelta(days=1)
                    try:
                        logger.info("Triggering scheduled late report regeneration for yesterday (%s)", yesterday)
                        scheduler.run_late_regeneration(target_day=yesterday)
                        last_late_day = today
                    except Exception as e:
                        logger.error("Error in scheduled late regeneration run: %s", e)

            time.sleep(10)
    except KeyboardInterrupt:
        logger.info("Worker scheduler stopped by user.")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    args = parse_args()
    settings = get_settings()
    client = OllamaClient(settings)
    scheduler = WorkerScheduler(settings=settings, client=client)

    target_day: Optional[date] = None
    if args.day:
        target_day = datetime.strptime(args.day, "%Y-%m-%d").date()

    target_employee: Optional[UUID] = None
    if args.employee:
        target_employee = UUID(args.employee)

    try:
        if args.once == "heartbeat":
            c = scheduler.run_heartbeat(target_day=target_day, target_employee=target_employee)
            print(f"Heartbeat completed: {c} reports generated.")
        elif args.once == "eod":
            c = scheduler.run_eod(target_day=target_day, target_employee=target_employee)
            print(f"EOD completed: {c} reports generated.")
        elif args.once == "late":
            c = scheduler.run_late_regeneration(target_day=target_day, target_employee=target_employee)
            print(f"Late regeneration completed: {c} reports regenerated.")
        elif args.once == "windows":
            c = scheduler.run_windows_pass()
            print(f"Windows processing completed: {c} windows processed/updated.")
        elif args.loop:
            run_scheduler_loop(scheduler)
        else:
            # Default if no arguments: run windows once
            c = scheduler.run_windows_pass()
            print(f"Windows pass: {c} windows processed/updated. Use --loop or --once [heartbeat|eod|late].")
    finally:
        close_pool()


if __name__ == "__main__":
    main()
