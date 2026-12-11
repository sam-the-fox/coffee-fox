import re
from datetime import UTC, datetime, timedelta

from discord.ext.commands import Converter
from discord.utils import TimestampStyle, format_dt

from coffee.utils import CoffeeFoxException

_DURATION_REGEX = re.compile(r"(\d+)(s|m|h|d|w|mo|y)", re.IGNORECASE)


def parse_duration(input: str) -> timedelta:
    """Parses the input string as a duration.
    Valid input is in the format [integer][unit] repeating. Valid units are
    s (seconds), m (minutes), h (hours), d (days), w (weeks, 7 days),
    mo (months, 30 days), y (years, 365 days).

    :raises CoffeeFoxException: If the input string is invalid.
    """

    matches = _DURATION_REGEX.findall(input.lower())
    if len(matches) == 0:
        raise CoffeeFoxException("Invalid duration. Valid units are `s|m|h|d|w|mo|y`.")
    duration = _MatchedDuration()
    for m in matches:
        n = int(m[0])
        match m[1]:
            case "s":
                duration.seconds += n
            case "m":
                duration.minutes += n
            case "h":
                duration.hours += n
            case "d":
                duration.days += n
            case "w":
                duration.weeks += n
            case "mo":
                duration.months += n
            case "y":
                duration.years += n
    return duration.to_timedelta()


class Duration(Converter):
    async def convert(self, ctx, argument) -> timedelta:
        return parse_duration(argument)


class _MatchedDuration:
    seconds: int
    minutes: int
    hours: int
    days: int
    weeks: int
    months: int
    years: int

    def __init__(self):
        self.seconds = 0
        self.minutes = 0
        self.hours = 0
        self.days = 0
        self.weeks = 0
        self.months = 0
        self.years = 0

    def to_timedelta(self) -> timedelta:
        days = self.days + (self.months * 30) + (self.years * 365)

        return timedelta(
            seconds=self.seconds,
            minutes=self.minutes,
            hours=self.hours,
            days=days,
            weeks=self.weeks,
        )

    def __str__(self) -> str:
        s = []
        if self.seconds != 0:
            s.append(f"seconds={self.seconds}")
        if self.minutes != 0:
            s.append(f"minutes={self.minutes}")
        if self.hours != 0:
            s.append(f"hours={self.hours}")
        if self.days != 0:
            s.append(f"days={self.days}")
        if self.weeks != 0:
            s.append(f"weeks={self.weeks}")
        if self.months != 0:
            s.append(f"months={self.months}")
        if self.years != 0:
            s.append(f"years={self.years}")

        if len(s) == 0:
            s.append("seconds=0")

        return f"<MatchedDuration {', '.join(s)}>"


_INDEFINITE_CUTOFF = timedelta(days=100 * 365)


def indefinite_time(time: datetime, style: TimestampStyle | None = None) -> str:
    if time - datetime.now(UTC) < _INDEFINITE_CUTOFF:
        return f"until {format_dt(time, style)}"
    return "indefinitely"
