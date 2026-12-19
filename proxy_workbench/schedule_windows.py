"""Local windows, quiet hours and daily slots across timezone transitions."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Mapping, Optional, Sequence
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .schedule_messages import ScheduleError

UTC = timezone.utc

WEEKDAY_NAMES = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
ALL_WEEKDAYS = WEEKDAY_NAMES

DST_SKIP = 'skip'
DST_SHIFT = 'shift'
DST_POLICIES = (DST_SKIP, DST_SHIFT)


def _tz(name: str) -> ZoneInfo:
    if not isinstance(name, str) or not name.strip():
        raise ScheduleError('E_VALIDATION_FIELD', 'timezone', 'нужен IANA-идентификатор', 'need an IANA name')
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, KeyError, OSError) as exc:
        raise ScheduleError('E_VALIDATION_FIELD', 'timezone',
                            f'неизвестная зона {name!r}', f'unknown timezone {name!r}') from exc


def _weekdays(value: object, field_name: str = 'weekdays') -> tuple[str, ...]:
    if value is None:
        return ALL_WEEKDAYS
    if isinstance(value, str):
        value = [value]
    try:
        items = tuple(str(day).strip().lower()[:3] for day in value)
    except TypeError as exc:
        raise ScheduleError('E_VALIDATION_FIELD', field_name,
                            'нужен список дней недели', 'need a list of weekdays') from exc
    unknown = [day for day in items if day not in WEEKDAY_NAMES]
    if unknown:
        raise ScheduleError('E_VALIDATION_FIELD', field_name,
                            f'неизвестные дни недели: {", ".join(unknown)}',
                            f'unknown weekdays: {", ".join(unknown)}')
    if not items:
        raise ScheduleError('E_VALIDATION_FIELD', field_name,
                            'пустой список дней недели', 'empty weekday list')
    return items


def parse_hhmm(value: object, field_name: str = 'time') -> int:
    """'HH:MM' (or a minute count) -> minutes since local midnight. 24:00 is not accepted."""
    if isinstance(value, bool):
        raise ScheduleError('E_VALIDATION_FIELD', field_name, 'ожидалось время ЧЧ:ММ', 'expected HH:MM')
    if isinstance(value, int):
        if 0 <= value < 24 * 60:
            return int(value)
        raise ScheduleError('E_VALIDATION_FIELD', field_name,
                            f'вне диапазона 0..1439: {value}', f'outside 0..1439: {value}')
    if not isinstance(value, str):
        raise ScheduleError('E_VALIDATION_FIELD', field_name,
                            'ожидалось время ЧЧ:ММ', 'expected HH:MM')
    text = value.strip()
    parts = text.split(':')
    if len(parts) != 2 or len(parts[0]) not in (1, 2) or len(parts[1]) != 2 or not all(p.isdigit() for p in parts):
        raise ScheduleError('E_VALIDATION_FIELD', field_name,
                            f'ожидалось время ЧЧ:ММ, получено {value!r}', f'expected HH:MM, got {value!r}')
    hours, minutes = int(parts[0]), int(parts[1])
    if hours > 23 or minutes > 59:
        raise ScheduleError('E_VALIDATION_FIELD', field_name,
                            f'вне диапазона 00:00..23:59: {value!r}', f'outside 00:00..23:59: {value!r}')
    return hours * 60 + minutes


def format_hhmm(minutes: int) -> str:
    return f'{minutes // 60:02d}:{minutes % 60:02d}'


def local_instants(tz: ZoneInfo, naive: datetime) -> list[datetime]:
    """UTC instants whose local wall clock equals `naive`.

    One for an ordinary time, two inside a DST fold, none inside a DST gap.
    """
    found: list[datetime] = []
    for fold in (0, 1):
        moment = naive.replace(tzinfo=tz, fold=fold).astimezone(UTC)
        if moment.astimezone(tz).replace(tzinfo=None) == naive and moment not in found:
            found.append(moment)
    return sorted(found)


def dst_gap_transition(tz: ZoneInfo, naive: datetime) -> datetime:
    """UTC instant at which the wall clock jumps over `naive`.

    Binary search on the UTC offset: between the two fold interpretations of a
    nonexistent wall time the offset changes exactly once.
    """
    low = naive.replace(tzinfo=tz, fold=0).astimezone(UTC)
    high = naive.replace(tzinfo=tz, fold=1).astimezone(UTC)
    if low == high:
        return low
    if low > high:
        low, high = high, low
    step = timedelta(seconds=1)
    while high - low > step:
        middle = low + (high - low) / 2
        if middle.astimezone(tz).utcoffset() == low.astimezone(tz).utcoffset():
            low = middle
        else:
            high = middle
    return high


def _boundary(tz: ZoneInfo, day: date, minute: int, *, which: str) -> Optional[datetime]:
    """UTC instant of a window boundary on a local date.

    Fold: `start` takes the earlier pass so the window opens with the first one,
    `end` takes the later one so the window covers both. Gap: both take the
    transition instant, so the window begins and ends where the clock jumps.
    """
    naive = datetime(day.year, day.month, day.day) + timedelta(minutes=minute)
    found = local_instants(tz, naive)
    if len(found) == 1:
        return found[0]
    if len(found) == 2:
        return found[0] if which == 'start' else found[1]
    return dst_gap_transition(tz, naive)


def slot_instant(tz: ZoneInfo, day: date, minute: int, dst_policy: str = DST_SKIP) -> Optional[datetime]:
    """UTC instant of one daily slot, or None when the wall time does not exist and policy is skip."""
    naive = datetime(day.year, day.month, day.day) + timedelta(minutes=minute)
    found = local_instants(tz, naive)
    if found:
        return found[0]
    if dst_policy == DST_SHIFT:
        return dst_gap_transition(tz, naive)
    return None


@dataclass(frozen=True)
class Window:
    """Local wall-clock range, possibly crossing midnight.

    `start` later than `end` means the window runs over midnight into the next
    day; the weekday list then names the days the window *opens* on.
    """

    start: int
    end: int
    weekdays: tuple[str, ...] = ALL_WEEKDAYS
    label: str = ''

    def __post_init__(self):
        if not 0 <= self.start < 24 * 60 or not 0 <= self.end < 24 * 60:
            raise ScheduleError('E_VALIDATION_FIELD', 'window',
                                f'вне 00:00..23:59: {format_hhmm(self.start)}-{format_hhmm(self.end)}',
                                f'outside 00:00..23:59: {format_hhmm(self.start)}-{format_hhmm(self.end)}')
        if self.start == self.end:
            raise ScheduleError('E_VALIDATION_FIELD', 'window',
                                'пустое окно: начало равно концу', 'empty window: start equals end')

    @classmethod
    def parse(cls, text: object, weekdays: object = None, label: str = '') -> 'Window':
        """'09:00-18:00' -> Window. An open range ('09:00-') means until midnight."""
        if not isinstance(text, str) or '-' not in text:
            raise ScheduleError('E_VALIDATION_FIELD', 'window',
                                f'ожидалось "ЧЧ:ММ-ЧЧ:ММ", получено {text!r}', f'expected "HH:MM-HH:MM", got {text!r}')
        left, _, right = text.partition('-')
        start = parse_hhmm(left.strip(), 'window.start')
        if not right.strip():
            end = 24 * 60 - 1
        else:
            end = parse_hhmm(right.strip(), 'window.end')
        return cls(start=start, end=end, weekdays=_weekdays(weekdays), label=label)

    @property
    def crosses_midnight(self) -> bool:
        return self.start > self.end

    def contains(self, local: datetime) -> bool:
        """Is this *local* moment inside the window? A fold is open on both passes."""
        if local.tzinfo is None:
            raise ScheduleError('E_VALIDATION_FIELD', 'moment',
                                'нужен момент с зоной', 'need an aware moment')
        minutes = local.hour * 60 + local.minute
        today = WEEKDAY_NAMES[local.weekday()]
        yesterday = WEEKDAY_NAMES[(local.weekday() + 6) % 7]
        if not self.crosses_midnight:
            return today in self.weekdays and self.start <= minutes < self.end
        if minutes >= self.start:
            return today in self.weekdays
        return minutes < self.end and yesterday in self.weekdays

    def intervals_on(self, tz: ZoneInfo, day: date) -> list[tuple[datetime, datetime]]:
        """UTC (start, end) pairs this window is open on a local date. Empty means closed all day."""
        name = WEEKDAY_NAMES[day.weekday()]
        if name not in self.weekdays:
            return []
        if self.crosses_midnight:
            start = _boundary(tz, day, self.start, which='start')
            end = _boundary(tz, day + timedelta(days=1), self.end, which='end')
        else:
            start = _boundary(tz, day, self.start, which='start')
            end = _boundary(tz, day, self.end, which='end')
        if start is None or end is None or end <= start:
            return []
        return [(start, end)]

    def _days_around(self, at: datetime, tz: ZoneInfo) -> Iterable[date]:
        local = at.astimezone(tz)
        base = local.date()
        for offset in (-1, 0, 1, 2):
            yield base + timedelta(days=offset)

    def next_open(self, after: datetime, tz: ZoneInfo, horizon_days: int = 10) -> Optional[datetime]:
        """First open instant at or after `after`, or None when the window never opens again."""
        first = after.astimezone(tz).date() - timedelta(days=1)
        last = after.astimezone(tz).date() + timedelta(days=horizon_days)
        day = first
        while day <= last:
            for start, end in self.intervals_on(tz, day):
                if after < start:
                    return start
                if start <= after < end:
                    return after
            day += timedelta(days=1)
        return None

    def current_close(self, at: datetime, tz: ZoneInfo) -> Optional[datetime]:
        """End of the open stretch that contains `at`, or None when closed."""
        for day in self._days_around(at, tz):
            for start, end in self.intervals_on(tz, day):
                if start <= at < end:
                    return end
        return None

    def to_dict(self) -> dict:
        return {'window': f'{format_hhmm(self.start)}-{format_hhmm(self.end)}',
                'weekdays': list(self.weekdays), 'label': self.label}

    @classmethod
    def from_dict(cls, data: object, field_name: str = 'window') -> 'Window':
        if not isinstance(data, Mapping):
            raise ScheduleError('E_VALIDATION_FIELD', field_name,
                                f'ожидался объект окна, получено {type(data).__name__}',
                                f'expected a window object, got {type(data).__name__}')
        text = data.get('window') or data.get('range')
        if text is None and 'start' in data:
            text = f'{format_hhmm(parse_hhmm(data.get("start"), field_name))}-' \
                   f'{format_hhmm(parse_hhmm(data.get("end"), field_name))}'
        return cls.parse(text, data.get('weekdays'), str(data.get('label') or ''))


@dataclass(frozen=True)
class Slot:
    """One daily instant in local wall-clock time. Used by schedules of kind 'slots'."""

    at: int
    weekdays: tuple[str, ...] = ALL_WEEKDAYS
    label: str = ''

    def __post_init__(self):
        if not 0 <= self.at < 24 * 60:
            raise ScheduleError('E_VALIDATION_FIELD', 'slot',
                                f'вне 00:00..23:59: {format_hhmm(self.at)}', f'outside 00:00..23:59: {format_hhmm(self.at)}')

    @classmethod
    def parse(cls, text: object, weekdays: object = None, label: str = '') -> 'Slot':
        return cls(at=parse_hhmm(text, 'slot'), weekdays=_weekdays(weekdays), label=label)

    def instant_on(self, tz: ZoneInfo, day: date, dst_policy: str = DST_SKIP) -> Optional[datetime]:
        if WEEKDAY_NAMES[day.weekday()] not in self.weekdays:
            return None
        return slot_instant(tz, day, self.at, dst_policy)

    def to_dict(self) -> dict:
        return {'at': format_hhmm(self.at), 'weekdays': list(self.weekdays), 'label': self.label}

    @classmethod
    def from_dict(cls, data: object, field_name: str = 'slot') -> 'Slot':
        if not isinstance(data, Mapping):
            raise ScheduleError('E_VALIDATION_FIELD', field_name,
                                f'ожидался объект слота, получено {type(data).__name__}',
                                f'expected a slot object, got {type(data).__name__}')
        return cls.parse(data.get('at'), data.get('weekdays'), str(data.get('label') or ''))


def in_windows(windows: Sequence[Window], at: datetime, tz: ZoneInfo) -> bool:
    """True when no window is configured (always open) or `at` is inside one of them."""
    if not windows:
        return True
    return any(window.contains(at.astimezone(tz)) for window in windows)


def windows_next_open(windows: Sequence[Window], after: datetime, tz: ZoneInfo) -> Optional[datetime]:
    if not windows:
        return after
    candidates = [window.next_open(after, tz) for window in windows]
    return min((item for item in candidates if item is not None), default=None)


def quiet_until(quiet: Sequence[Window], at: datetime, tz: ZoneInfo) -> Optional[datetime]:
    """End of the quiet stretch containing `at`, or None when `at` is not quiet."""
    if not quiet:
        return None
    for window in quiet:
        if window.contains(at.astimezone(tz)):
            return window.current_close(at, tz)
    return None


def next_slots(tz: ZoneInfo, slots: Sequence[Slot], after: datetime, dst_policy: str = DST_SKIP,
               horizon_days: int = 14) -> tuple[Optional[datetime], int]:
    """Next slot instant strictly after `after` and how many slots were skipped as nonexistent.

    One instant per local date: the fold does not double a slot and a gap either
    shifts it to the transition or is reported as skipped.
    """
    first = after.astimezone(tz).date()
    skipped = 0
    for offset in range(horizon_days + 1):
        day = first + timedelta(days=offset)
        moments = sorted(item for item in (slot.instant_on(tz, day, dst_policy) for slot in slots)
                         if item is not None)
        missing = sum(1 for slot in slots
                      if WEEKDAY_NAMES[day.weekday()] in slot.weekdays
                      and slot.instant_on(tz, day, dst_policy) is None)
        skipped += missing
        for moment in moments:
            if moment > after:
                return moment, skipped
    return None, skipped
