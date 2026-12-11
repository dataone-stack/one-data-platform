"""Schedule handling: preset options + the natural-language "Custom" syntax Elton uses.

Examples accepted (from Elton's form hints and the 288 custom schedules in use):
  every Monday | every day at 1:00 | every day at 2:00, 7:15 | every day at hour 5, 17
  every 30 minutes from 5 to 22 | every 6 hours | every 2 hours at minutes 30
  every hour from 11 to 15 at minutes 15 | every 4 hour from 6 to 22
"""
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from croniter import croniter

from .config import TIMEZONE

SCHEDULE_OPTIONS = [
    {"label": "On Demand", "value": "on_demand"},
    {"label": "Every 1 hour", "value": "@hourly"},
    {"label": "Every 2 hours", "value": "{minute_interval} 6-22/2 * * *"},
    {"label": "Every 3 hours", "value": "{minute_interval} 6-22/3 * * *"},
    {"label": "Every 6 hours", "value": "{minute_interval} 6-22/6 * * *"},
    {"label": "Every 8 hours", "value": "{minute_interval} 6-22/8 * * *"},
    {"label": "Every 12 hours", "value": "{minute_interval} 6-22/12 * * *"},
    {"label": "Daily", "value": "@daily"},
    {"label": "Weekly", "value": "@weekly"},
    {"label": "Monthly", "value": "@monthly"},
    {"label": "Yearly", "value": "@yearly"},
    {"label": "Custom", "value": "custom"},
]
CUSTOM_EXAMPLES = ["every Monday", "every day at 1:00", "every day at hour 5, 17", "every 30 minutes from 5 to 22",
                   "every 6 hours", "every 2 hours at minutes 30", "every hour from 11 to 15 at minutes 15"]

_DAYS = {"sunday": 0, "monday": 1, "tuesday": 2, "wednesday": 3, "thursday": 4, "friday": 5, "saturday": 6}


class ScheduleError(ValueError):
    pass


def parse_custom(text: str) -> list[str]:
    """Return one or more cron expressions for a custom schedule sentence."""
    s = re.sub(r"\s+", " ", text.strip().lower())
    if not s.startswith("every "):
        raise ScheduleError("Schedule must start with 'every'")
    rest = s[6:]

    if rest in _DAYS:
        return [f"0 0 * * {_DAYS[rest]}"]

    m = re.fullmatch(r"day at ((?:\d{1,2}:\d{2}(?:, ?)?)+)", rest)
    if m:
        crons = {}
        for t in re.findall(r"(\d{1,2}):(\d{2})", m.group(1)):
            h, mi = int(t[0]), int(t[1])
            _check(h, 23), _check(mi, 59)
            crons.setdefault(mi, []).append(str(h))
        return [f"{mi} {','.join(hs)} * * *" for mi, hs in crons.items()]

    m = re.fullmatch(r"day at hours? ((?:\d{1,2}(?:, ?)?)+)", rest)
    if m:
        hours = [str(_check(int(h), 23)) for h in re.findall(r"\d+", m.group(1))]
        return [f"0 {','.join(hours)} * * *"]

    m = re.fullmatch(r"(\d+) minutes?(?: from (\d{1,2}) to (\d{1,2}))?", rest)
    if m:
        n = _check(int(m.group(1)), 59, low=1)
        hours = f"{_check(int(m.group(2)), 23)}-{_check(int(m.group(3)), 23)}" if m.group(2) else "*"
        return [f"*/{n} {hours} * * *"]

    m = re.fullmatch(r"(?:(\d+) )?hours?(?: from (\d{1,2}) to (\d{1,2}))?(?: at minutes? (\d{1,2}))?", rest)
    if m:
        n = int(m.group(1) or 1)
        _check(n, 23, low=1)
        minute = _check(int(m.group(4)), 59) if m.group(4) else 0
        if m.group(2):
            span = f"{_check(int(m.group(2)), 23)}-{_check(int(m.group(3)), 23)}"
            hours = span if n == 1 else f"{span}/{n}"
        else:
            hours = "*" if n == 1 else f"*/{n}"
        return [f"{minute} {hours} * * *"]

    raise ScheduleError(f"Cannot understand schedule: {text!r}")


def _check(v: int, high: int, low: int = 0) -> int:
    if not low <= v <= high:
        raise ScheduleError(f"Value {v} out of range {low}-{high}")
    return v


def resolve(schedule_time: str, custom_schedule: str, pipeline_id: int) -> list[str] | None:
    """Turn the stored schedule into cron list (None = on demand)."""
    if schedule_time in ("", "on_demand", None):
        return None
    if schedule_time == "custom":
        return parse_custom(custom_schedule)
    # Spread load: fixed pseudo-random minute per pipeline, like Elton's {minute_interval}.
    return [schedule_time.replace("{minute_interval}", str(pipeline_id * 7 % 60))]


def next_run(crons: list[str] | None, base: datetime) -> datetime | None:
    """Crons are written in the tenant's local time (Elton schedules run in UTC+7)."""
    if not crons:
        return None
    local = base.astimezone(ZoneInfo(TIMEZONE))
    return min(croniter(c, local).get_next(datetime) for c in crons).astimezone(timezone.utc)


JITTER_SECONDS = 240


def jitter(pipeline_id: int) -> timedelta:
    """Fixed 0-4 min offset per connection so schedules on the same hour don't all start in the same second."""
    return timedelta(seconds=(pipeline_id or 0) * 53 % JITTER_SECONDS)


def next_fire(crons: list[str] | None, pipeline_id: int, after: datetime) -> datetime | None:
    """Next time the scheduler starts this connection: the next cron time, plus its jitter, strictly after `after`."""
    j = jitter(pipeline_id)
    base = next_run(crons, after - j)
    return base + j if base else None
