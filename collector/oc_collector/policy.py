from datetime import datetime, time, timezone
from typing import Optional, Set


DAY_MAP = {
    "mon": 0, "monday": 0,
    "tue": 1, "tuesday": 1,
    "wed": 2, "wednesday": 2,
    "thu": 3, "thursday": 3,
    "fri": 4, "friday": 4,
    "sat": 5, "saturday": 5,
    "sun": 6, "sunday": 6,
}


def is_within_working_hours(
    working_hours_spec: Optional[str],
    dt: Optional[datetime] = None,
) -> bool:
    """Check if the given datetime is within working hours.

    Format of working_hours_spec:
      - None or empty string: always True (no restrictions)
      - "08:00-19:00" -> applied Monday to Friday (weekdays by default)
      - "08:00-19:00:mon,tue,wed,thu,fri" -> explicit days
      - "09:00-17:00:all" -> every day
    """
    if not working_hours_spec or not working_hours_spec.strip():
        return True

    if dt is None:
        dt = datetime.now(timezone.utc)
    else:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)

    spec = working_hours_spec.strip().lower()
    days_spec: Optional[str] = None
    if spec.count(":") >= 3:
        # e.g. "08:00-19:00:all" or "08:00-19:00:mon,tue,wed"
        time_part, days_spec = spec.rsplit(":", 1)
    elif spec.count(":") == 2:
        # "08:00-19:00" -> time range only (no days_spec)
        time_part = spec
    elif spec.count(":") == 1:
        # e.g. "9-17:all" or single time
        if any(c in spec.split(":")[-1] for c in ("all", "mon", "tue", "wed", "thu", "fri", "sat", "sun", "week")):
            time_part, days_spec = spec.rsplit(":", 1)
        else:
            time_part = spec
    else:
        time_part = spec

    # Default days: Monday (0) to Friday (4)
    allowed_days: Set[int] = {0, 1, 2, 3, 4}
    if days_spec:
        if days_spec in ("all", "*"):
            allowed_days = {0, 1, 2, 3, 4, 5, 6}
        elif days_spec in ("weekdays", "weekday"):
            allowed_days = {0, 1, 2, 3, 4}
        elif days_spec in ("weekends", "weekend"):
            allowed_days = {5, 6}
        else:
            custom_days = set()
            for d in days_spec.split(","):
                d = d.strip()
                if d in DAY_MAP:
                    custom_days.add(DAY_MAP[d])
            if custom_days:
                allowed_days = custom_days

    # Check weekday
    if dt.weekday() not in allowed_days:
        return False

    # Check time range
    if "-" in time_part:
        start_str, end_str = time_part.split("-", 1)
        start_t = datetime.strptime(start_str.strip(), "%H:%M").time()
        end_t = datetime.strptime(end_str.strip(), "%H:%M").time()

        current_t = dt.time()
        if start_t <= end_t:
            return start_t <= current_t <= end_t
        else:
            # Over midnight
            return current_t >= start_t or current_t <= end_t

    return True
