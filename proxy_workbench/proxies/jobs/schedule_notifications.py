"""Schedule notification channels, state changes and duplicate suppression."""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Mapping, Optional, Protocol

from .schedule_messages import ScheduleError, message

#: How many sent notifications and dispatch reports a notifier keeps in memory.
NOTIFIER_HISTORY = 200

#: Notification codes. `code` is machine-readable, the text comes from MESSAGES through i18n.tr.
NOTIFY_PAUSED = 'SCHEDULE_PAUSED'
NOTIFY_RESUMED = 'SCHEDULE_RESUMED'
NOTIFY_QUIET = 'SCHEDULE_QUIET_HOURS'
NOTIFY_WINDOW = 'SCHEDULE_OUTSIDE_WINDOW'
NOTIFY_BUDGET = 'BUDGET_EXHAUSTED'
NOTIFY_BUDGET_RESET = 'BUDGET_RESET'
NOTIFY_BELOW_MINIMUM = 'BELOW_MINIMUM'
NOTIFY_RECOVERED = 'RECOVERED'
NOTIFY_POWER = 'POWER_RESTRICTED'
NOTIFY_SKIPPED = 'SCHEDULE_SKIPPED'
NOTIFICATION_CODES = (
    NOTIFY_PAUSED, NOTIFY_RESUMED, NOTIFY_QUIET, NOTIFY_WINDOW, NOTIFY_BUDGET,
    NOTIFY_BUDGET_RESET, NOTIFY_BELOW_MINIMUM, NOTIFY_RECOVERED, NOTIFY_POWER, NOTIFY_SKIPPED,
)

SEVERITY_INFO = 'info'
SEVERITY_WARNING = 'warning'
SEVERITY_CRITICAL = 'critical'

CHANNEL_IN_APP = 'in_app'
CHANNEL_OS = 'os'
CHANNEL_EMAIL = 'email'
CHANNEL_WEBHOOK = 'webhook'
#: Channels that leave the machine. They are silent until a target is selected by the user.
EXTERNAL_CHANNELS = (CHANNEL_EMAIL, CHANNEL_WEBHOOK)
SKIP_NO_CHANNEL = 'channel_not_selected'
SKIP_NO_TARGET = 'target_not_configured'
SKIP_TARGET_OFF = 'target_disabled'
SKIP_NOT_CONFIRMED = 'not_user_confirmed'
SKIP_NO_IMPLEMENTATION = 'channel_not_implemented'


@dataclass(frozen=True)
class Target:
    """A delivery destination the user selected. Only a label: no address, no secret."""

    label: str
    enabled: bool = False
    user_confirmed: bool = False

    def to_dict(self) -> dict:
        return {'label': self.label, 'enabled': self.enabled, 'user_confirmed': self.user_confirmed}


@dataclass(frozen=True)
class NotificationConfig:
    """Which channels the user turned on. External channels are silent until configured."""

    in_app: bool = True
    os_notifications: bool = False
    email: Optional[Target] = None
    webhook: Optional[Target] = None

    def channel_enabled(self, channel: str) -> bool:
        if channel == CHANNEL_IN_APP:
            return self.in_app
        if channel == CHANNEL_OS:
            return self.os_notifications
        target = self.email if channel == CHANNEL_EMAIL else self.webhook if channel == CHANNEL_WEBHOOK else None
        if channel not in EXTERNAL_CHANNELS:
            return False
        return bool(target and target.enabled and target.user_confirmed)

    def skip_reason(self, channel: str) -> str:
        if channel == CHANNEL_IN_APP:
            return '' if self.in_app else SKIP_NO_CHANNEL
        if channel == CHANNEL_OS:
            return '' if self.os_notifications else SKIP_NO_CHANNEL
        if channel not in EXTERNAL_CHANNELS:
            return SKIP_NO_CHANNEL
        target = self.email if channel == CHANNEL_EMAIL else self.webhook
        if target is None:
            return SKIP_NO_TARGET
        if not target.enabled:
            return SKIP_TARGET_OFF
        if not target.user_confirmed:
            return SKIP_NOT_CONFIRMED
        return ''

    def to_dict(self) -> dict:
        return {'in_app': self.in_app, 'os_notifications': self.os_notifications,
                'email': self.email.to_dict() if self.email else None,
                'webhook': self.webhook.to_dict() if self.webhook else None}

    @classmethod
    def from_dict(cls, data: object) -> 'NotificationConfig':
        if not isinstance(data, Mapping):
            return cls()
        def target(key: str) -> Optional[Target]:
            value = data.get(key)
            if not isinstance(value, Mapping):
                return None
            return Target(label=str(value.get('label') or key),
                          enabled=bool(value.get('enabled', False)),
                          user_confirmed=bool(value.get('user_confirmed', False)))
        return cls(in_app=bool(data.get('in_app', True)),
                   os_notifications=bool(data.get('os_notifications', False)),
                   email=target('email'), webhook=target('webhook'))


@dataclass(frozen=True)
class Notification:
    """A state change worth telling the user about. `data` holds plain numbers only."""

    subject: str
    code: str
    at: float
    severity: str = SEVERITY_INFO
    data: tuple[tuple[str, object], ...] = ()

    @property
    def dedup_key(self) -> str:
        return f'{self.subject}:{self.code}'

    def get(self, key: str, default: object = None) -> object:
        return dict(self.data).get(key, default)

    def text(self) -> str:
        values = ', '.join(f'{key}={value}' for key, value in self.data)
        return message(self.code, self.subject, self.get('reason', '')) + (f' [{values}]' if values else '')

    def to_dict(self) -> dict:
        return {'subject': self.subject, 'code': self.code, 'at': self.at, 'severity': self.severity,
                'data': dict(self.data)}


@dataclass(frozen=True)
class Delivery:
    """Proof that a channel was asked to send. The body is the localized text, nothing else."""

    channel: str
    target_ref: str
    notification: Notification
    at: float

    def to_dict(self) -> dict:
        return {'channel': self.channel, 'target_ref': self.target_ref, 'at': self.at,
                'code': self.notification.code, 'subject': self.notification.subject,
                'severity': self.notification.severity, 'data': dict(self.notification.data)}


@dataclass(frozen=True)
class DispatchReport:
    deliveries: tuple[Delivery, ...] = ()
    skipped: tuple[tuple[str, str], ...] = ()

    def to_dict(self) -> dict:
        return {'deliveries': [{'channel': item.channel, 'target_ref': item.target_ref,
                                'code': item.notification.code, 'subject': item.notification.subject}
                               for item in self.deliveries],
                'skipped': [{'channel': channel, 'reason': reason} for channel, reason in self.skipped]}


class Channel(Protocol):
    """Delivery implementation. The owner of the channel holds the address and any secret."""

    name: str

    def send(self, notification: Notification) -> None: ...


class Dispatcher:
    """Hands a notification to the channels the user turned on.

    Nothing leaves the process unless a channel is enabled, has a target and the
    target was confirmed by the user; every other case is reported as skipped
    with a reason instead of being sent quietly.
    """

    def __init__(self, config: Optional[NotificationConfig] = None,
                 channels: Optional[Mapping[str, Channel]] = None):
        self.config = config or NotificationConfig()
        self.channels = dict(channels or {})

    def dispatch(self, notification: Notification) -> DispatchReport:
        delivered: list[Delivery] = []
        skipped: list[tuple[str, str]] = []
        candidates = [CHANNEL_IN_APP, CHANNEL_OS, *EXTERNAL_CHANNELS]
        for channel in candidates:
            if not self.config.channel_enabled(channel):
                skipped.append((channel, self.config.skip_reason(channel) or SKIP_NO_CHANNEL))
                continue
            implementation = self.channels.get(channel)
            if implementation is None:
                skipped.append((channel, SKIP_NO_IMPLEMENTATION))
                continue
            target = self.config.email if channel == CHANNEL_EMAIL else self.config.webhook
            implementation.send(notification)
            delivered.append(Delivery(channel=channel, target_ref=target.label if target else channel,
                                      notification=notification, at=notification.at))
        return DispatchReport(tuple(delivered), tuple(skipped))


@dataclass(frozen=True)
class NotifyPolicy:
    """Dedup and hysteresis for one watched subject.

    `enter_below` opens an alert, `exit_above` closes it: values between the two
    are the dead band that stops flapping. `min_events` requires that many
    confirming observations before the first alert, so a single noisy sample
    says nothing.
    """

    enter_below: Optional[float] = None
    exit_above: Optional[float] = None
    min_events: int = 1
    repeat_window_s: float = 1800.0
    reset_after_s: float = 21600.0
    alert_on_unknown: bool = False

    def __post_init__(self):
        if self.min_events < 1:
            raise ScheduleError('E_VALIDATION_FIELD', 'notify.min_events',
                                'ожидалось >= 1', 'expected >= 1')
        if (self.enter_below is not None and self.exit_above is not None
                and self.exit_above < self.enter_below):
            raise ScheduleError('E_VALIDATION_FIELD', 'notify.exit_above',
                                'порог восстановления ниже порога тревоги',
                                'recovery threshold is below the alert threshold')
        if self.repeat_window_s < 0 or self.reset_after_s < 0:
            raise ScheduleError('E_VALIDATION_FIELD', 'notify.repeat_window_s',
                                'ожидалось >= 0', 'expected >= 0')

    def to_dict(self) -> dict:
        return {'enter_below': self.enter_below, 'exit_above': self.exit_above, 'min_events': self.min_events,
                'repeat_window_s': self.repeat_window_s, 'reset_after_s': self.reset_after_s,
                'alert_on_unknown': self.alert_on_unknown}

    @classmethod
    def from_dict(cls, data: object, field_name: str = 'notify') -> 'NotifyPolicy':
        if data is None:
            return cls()
        if not isinstance(data, Mapping):
            raise ScheduleError('E_VALIDATION_SCHEMA', field_name,
                                f'ожидался объект уведомлений, получено {type(data).__name__}',
                                f'expected a notify object, got {type(data).__name__}')
        known = {key: data[key] for key in cls().to_dict() if key in data}
        return cls(**known)


@dataclass(frozen=True)
class Change:
    """A state transition of a watched subject, already debounced."""

    subject: str
    from_state: str
    to_state: str
    at: float
    value: Optional[float] = None

    def to_dict(self) -> dict:
        return {'subject': self.subject, 'from': self.from_state, 'to': self.to_state, 'at': self.at,
                'value': self.value}


STATE_OK = 'ok'
STATE_ALERT = 'alert'
STATE_UNKNOWN = 'unknown'


class StateWatcher:
    """Turns a stream of observations into at most two notifications per episode.

    Ten identical degraded observations produce one change, and recovery
    produces the second. A value oscillating inside the hysteresis band produces
    none at all.
    """

    def __init__(self, subject: str, policy: NotifyPolicy, state: str = STATE_OK):
        self.subject = subject
        self.policy = policy
        self.state = state
        self._pending = 0
        self._last_value: Optional[float] = None
        self.observations = 0
        #: How many state changes this watcher has produced. A count, not a history:
        #: an in-app process may tick for weeks and must not grow a list per episode.
        self.episodes = 0

    def _would_alert(self, value: Optional[float]) -> bool:
        if value is None:
            return self.policy.alert_on_unknown
        if self.state == STATE_ALERT:
            return self.policy.exit_above is None or value < self.policy.exit_above
        if self.policy.enter_below is None:
            return False
        return value < self.policy.enter_below

    def observe(self, value: Optional[float], at: float) -> Optional[Change]:
        """Feed one observation. Returns a Change only when the state actually moved."""
        self.observations += 1
        self._last_value = value
        alerting = self._would_alert(value)
        if not alerting:
            self._pending = 0
            if self.state == STATE_ALERT:
                change = Change(self.subject, STATE_ALERT, STATE_OK, at, value)
                self.state = STATE_OK
                self.episodes += 1
                return change
            if self.state == STATE_UNKNOWN and value is not None:
                self.state = STATE_OK
            return None
        if self.state == STATE_ALERT:
            self._pending = 0
            return None
        self._pending += 1
        if self._pending < self.policy.min_events:
            return None
        self._pending = 0
        self.state = STATE_ALERT
        self.episodes += 1
        return Change(self.subject, STATE_OK, STATE_ALERT, at, value)

    def pending(self) -> int:
        return self._pending

    def last_value(self) -> Optional[float]:
        return self._last_value


class Notifier:
    """Deduplicates notifications and hands them to the dispatcher.

    The same subject and code fire once per `repeat_window_s`, and a repeat is
    possible again only after `reset_after_s` of silence. Suppressed events are
    counted, so the UI can show that something happened without spamming.
    """

    def __init__(self, dispatcher: Optional[Dispatcher] = None, config: Optional[NotificationConfig] = None,
                 now: Callable[[], float] = time.time):
        self.dispatcher = dispatcher or Dispatcher(config)
        self.now = now
        #: Bounded so a long-running process does not keep a growing audit trail in memory.
        self.sent: deque[Notification] = deque(maxlen=NOTIFIER_HISTORY)
        self.suppressed: dict[str, int] = {}
        self.reports: deque[DispatchReport] = deque(maxlen=NOTIFIER_HISTORY)
        self._last_sent: dict[str, float] = {}
        self._last_seen: dict[str, float] = {}

    def wants(self, change: Change, policy: NotifyPolicy) -> bool:
        key = f'{change.subject}:{change.to_state}'
        at = self.now()
        last = self._last_sent.get(key)
        if last is not None and at - last < policy.repeat_window_s:
            return False
        seen = self._last_seen.get(key)
        if (last is not None and seen is not None and at - seen < policy.repeat_window_s
                and at - last >= policy.reset_after_s):
            return False
        return True

    def emit(self, notification: Notification, policy: Optional[NotifyPolicy] = None) -> DispatchReport:
        """Send once per window, otherwise count it as suppressed."""
        policy = policy or NotifyPolicy()
        at = self.now()
        key = notification.dedup_key
        self._last_seen[key] = at
        last = self._last_sent.get(key)
        if last is not None and at - last < policy.repeat_window_s:
            self.suppressed[key] = self.suppressed.get(key, 0) + 1
            return DispatchReport()
        self._last_sent[key] = at
        self.sent.append(notification)
        report = self.dispatcher.dispatch(notification)
        self.reports.append(report)
        return report

    def for_change(self, change: Change, policy: NotifyPolicy, severity: str = SEVERITY_WARNING) -> DispatchReport:
        """Translate a state change into the matching notification code."""
        if not self.wants(change, policy):
            self.suppressed[f'{change.subject}:{change.to_state}'] = \
                self.suppressed.get(f'{change.subject}:{change.to_state}', 0) + 1
            return DispatchReport()
        code = NOTIFY_BELOW_MINIMUM if change.to_state == STATE_ALERT else NOTIFY_RECOVERED
        notification = Notification(subject=change.subject, code=code, at=change.at, severity=severity,
                                    data=(('reason', change.to_state), ('value', change.value),
                                          ('from', change.from_state)))
        return self.emit(notification, policy)

    def suppressed_count(self, key: Optional[str] = None) -> int:
        if key is None:
            return sum(self.suppressed.values())
        return self.suppressed.get(key, 0)
