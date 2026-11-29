import argparse
import logging
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from uuid import UUID, uuid4

from app.db.pool import close_pool, connection
from app.repositories.window_repo import WindowRepository
from app.services.window_builder import WindowBuilder

logger = logging.getLogger(__name__)


def employee_lock_key(employee_id: UUID) -> int:
    """Generate a 32-bit signed integer key from employee UUID for pg_try_advisory_lock."""
    # Postgres 32-bit advisory lock key space: -2147483648 to 2147483647
    return (employee_id.int % (2**31 - 1))


class ProcessorWorker:
    """Processes unfinalised activity windows for employees under an advisory lock."""

    def __init__(
        self,
        window_minutes: int = 15,
        dedup_seconds: float = 5.0,
        grace_seconds: int = 900,
    ) -> None:
        self.builder = WindowBuilder(
            window_minutes=window_minutes,
            dedup_seconds=dedup_seconds,
        )
        self.grace_seconds = grace_seconds

    def process_employee(
        self,
        employee_id: UUID,
        repo: WindowRepository,
        now: Optional[datetime] = None,
    ) -> int:
        """Process activity windows for a single employee.

        - Acquires an advisory lock for the employee.
        - Checks for late events (events prior to latest finalised window cutoff).
        - Builds aligned windows from all non-late events.
        - Finalises windows whose window_end <= now - grace_seconds.
        - Sets remaining windows as 'ready'.
        - Safe to re-run; returns count of windows created/updated.
        """
        if now is None:
            now = datetime.now(timezone.utc)
        elif now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)

        lock_key = employee_lock_key(employee_id)
        if not repo.try_advisory_lock(lock_key):
            logger.info("Could not acquire advisory lock for employee %s, skipping", employee_id)
            return 0

        try:
            # Check latest finalised window cutoff
            max_finalised_end = repo.get_max_finalised_window_end(employee_id)
            if max_finalised_end:
                if max_finalised_end.tzinfo is None:
                    max_finalised_end = max_finalised_end.replace(tzinfo=timezone.utc)
                # Mark late events that arrived after finalisation
                repo.mark_late_events(employee_id, cutoff=max_finalised_end)

            # Fetch non-late events
            # If we have a finalised cutoff, we can either re-evaluate from cutoff onwards
            # or process all non-late events.
            events = repo.get_events_for_employee(
                employee_id=employee_id,
                start_time=max_finalised_end,
                include_late=False,
            )
            if not events:
                return 0

            built_windows = self.builder.build_windows(events)
            cutoff_time = now - timedelta(seconds=self.grace_seconds)

            count = 0
            for bw in built_windows:
                # Determine status
                status = "finalised" if bw.window_end <= cutoff_time else "ready"

                # Check if window already exists
                existing = repo.get_window(employee_id, bw.window_start)
                window_id = UUID(str(existing["id"])) if existing else uuid4()

                # If existing is already finalised, never overwrite with non-finalised
                if existing and existing.get("status") == "finalised" and status != "finalised":
                    continue

                repo.upsert_window(
                    id=window_id,
                    employee_id=employee_id,
                    window_start=bw.window_start,
                    window_end=bw.window_end,
                    active_seconds=bw.active_seconds,
                    idle_seconds=bw.idle_seconds,
                    items=bw.items,
                    status=status,
                )
                count += 1

            return count
        finally:
            repo.release_advisory_lock(lock_key)

    def run_once(self) -> int:
        """Run one pass over all employees with activity events."""
        total_windows = 0
        with connection() as conn:
            repo = WindowRepository(conn)
            employee_ids = repo.get_distinct_employees_with_events()
            for emp_id in employee_ids:
                total_windows += self.process_employee(emp_id, repo)
        return total_windows

    def run_loop(self, interval_seconds: int = 60) -> None:
        """Run continuously with sleep interval."""
        logger.info("Starting processor worker loop with interval %d seconds", interval_seconds)
        try:
            while True:
                try:
                    processed = self.run_once()
                    logger.info("Processor run complete. Processed/updated %d windows.", processed)
                except Exception as e:
                    logger.error("Error during processor run: %s", e)
                time.sleep(interval_seconds)
        except KeyboardInterrupt:
            logger.info("Processor worker loop stopped by user")


def main() -> None:
    parser = argparse.ArgumentParser(description="Activity window processor worker")
    parser.add_argument("--once", action="store_true", help="Run one processing pass and exit")
    parser.add_argument("--loop", action="store_true", help="Run continuously in a loop")
    parser.add_argument("--interval", type=int, default=60, help="Loop interval in seconds (default: 60)")
    parser.add_argument("--grace", type=int, default=900, help="Grace period in seconds (default: 900)")

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    worker = ProcessorWorker(grace_seconds=args.grace)

    if args.loop:
        worker.run_loop(interval_seconds=args.interval)
    else:
        # Default or --once
        count = worker.run_once()
        print(f"Processed/updated {count} windows.")
        close_pool()


if __name__ == "__main__":
    main()
