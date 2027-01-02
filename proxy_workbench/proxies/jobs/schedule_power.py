"""Platform power probes and policies for battery power and metered networks."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Mapping, Optional

from .schedule_budgets import CHEAP_CLASSES, WORKBENCH_CLASSES
from .schedule_messages import ScheduleError

POWER_IGNORE = 'ignore'
POWER_PAUSE = 'pause'
POWER_BELOW_PERCENT = 'pause_below_percent'
POWER_CHEAP_ONLY = 'cheap_only'
BATTERY_POLICIES = (POWER_IGNORE, POWER_PAUSE, POWER_BELOW_PERCENT)
METERED_POLICIES = (POWER_IGNORE, POWER_PAUSE, POWER_CHEAP_ONLY)
UNKNOWN_AS_METERED = 'treat_as_metered'
UNKNOWN_AS_UNMETERED = 'treat_as_unmetered'
UNKNOWN_METERED_POLICIES = (UNKNOWN_AS_METERED, UNKNOWN_AS_UNMETERED)


@dataclass(frozen=True)
class PowerSignal:
    """What the operating system tells us about power and network cost.

    `*_supported` is the honest part: an OS that exposes nothing leaves the
    value None with the flag False, and no policy is invented from that.
    """

    on_battery: Optional[bool] = None
    battery_percent: Optional[int] = None
    metered: Optional[bool] = None
    battery_supported: bool = False
    metered_supported: bool = False
    source: str = 'none'

    def to_dict(self) -> dict:
        return {'on_battery': self.on_battery, 'battery_percent': self.battery_percent,
                'metered': self.metered, 'battery_supported': self.battery_supported,
                'metered_supported': self.metered_supported, 'source': self.source}

    @classmethod
    def unknown(cls) -> 'PowerSignal':
        return cls()


@dataclass(frozen=True)
class PowerPolicy:
    """What to do when the OS does say something. Off by default, as F15 requires."""

    on_battery: str = POWER_IGNORE
    battery_min_percent: Optional[int] = None
    metered: str = POWER_IGNORE
    unknown_metered: str = UNKNOWN_AS_METERED

    def __post_init__(self):
        if self.on_battery not in BATTERY_POLICIES:
            raise ScheduleError('E_VALIDATION_FIELD', 'power.on_battery',
                                f'неизвестная политика {self.on_battery!r}', f'unknown policy {self.on_battery!r}')
        if self.metered not in METERED_POLICIES:
            raise ScheduleError('E_VALIDATION_FIELD', 'power.metered',
                                f'неизвестная политика {self.metered!r}', f'unknown policy {self.metered!r}')
        if self.unknown_metered not in UNKNOWN_METERED_POLICIES:
            raise ScheduleError('E_VALIDATION_FIELD', 'power.unknown_metered',
                                f'неизвестная политика {self.unknown_metered!r}',
                                f'unknown policy {self.unknown_metered!r}')
        if self.battery_min_percent is not None and not 0 <= self.battery_min_percent <= 100:
            raise ScheduleError('E_VALIDATION_FIELD', 'power.battery_min_percent',
                                'ожидалось 0..100', 'expected 0..100')

    def to_dict(self) -> dict:
        return {'on_battery': self.on_battery, 'battery_min_percent': self.battery_min_percent,
                'metered': self.metered, 'unknown_metered': self.unknown_metered}

    @classmethod
    def from_dict(cls, data: object, field_name: str = 'power') -> 'PowerPolicy':
        if data is None:
            return cls()
        if not isinstance(data, Mapping):
            raise ScheduleError('E_VALIDATION_SCHEMA', field_name,
                                f'ожидался объект политики, получено {type(data).__name__}',
                                f'expected a policy object, got {type(data).__name__}')
        known = {key: data[key] for key in cls().to_dict() if key in data}
        return cls(**known)


@dataclass(frozen=True)
class PowerDecision:
    """Whether the OS signal restricts the work, and which stages may still run."""

    restricted: bool
    reason: str
    stages: tuple[str, ...]
    signal: PowerSignal

    def to_dict(self) -> dict:
        return {'restricted': self.restricted, 'reason': self.reason, 'stages': list(self.stages),
                'signal': self.signal.to_dict()}


POWER_SIGNAL_ABSENT = 'power_signal_absent'
POWER_BATTERY = 'battery_restriction'
POWER_METERED = 'metered_restriction'
POWER_METERED_UNKNOWN = 'metered_unknown_conservative'
POWER_NONE = 'power_policy_off'


def power_decision(policy: PowerPolicy, signal: PowerSignal) -> PowerDecision:
    """Apply the metered/battery policy to what the OS reported.

    No signal means no restriction: F15 applies these policies only where the
    OS provides one. A signal that exists but says "unknown" is treated as the
    conservative default, and the reason says so.
    """
    stages = WORKBENCH_CLASSES
    if policy.on_battery == POWER_IGNORE and policy.metered == POWER_IGNORE:
        return PowerDecision(False, POWER_NONE, stages, signal)

    if signal.battery_supported and signal.on_battery:
        if policy.on_battery == POWER_PAUSE:
            return PowerDecision(True, POWER_BATTERY, stages, signal)
        if (policy.on_battery == POWER_BELOW_PERCENT and policy.battery_min_percent is not None
                and signal.battery_percent is not None and signal.battery_percent < policy.battery_min_percent):
            return PowerDecision(True, POWER_BATTERY, stages, signal)

    if signal.metered_supported:
        metered = signal.metered
        reason = POWER_METERED
        if metered is None:
            if policy.unknown_metered == UNKNOWN_AS_UNMETERED:
                return PowerDecision(False, POWER_NONE, stages, signal)
            metered, reason = True, POWER_METERED_UNKNOWN
        if metered:
            if policy.metered == POWER_PAUSE:
                return PowerDecision(True, reason, stages, signal)
            if policy.metered == POWER_CHEAP_ONLY:
                return PowerDecision(False, reason, CHEAP_CLASSES, signal)
    return PowerDecision(False, POWER_SIGNAL_ABSENT, stages, signal)


def eco_power_policy(policy: PowerPolicy) -> PowerPolicy:
    """The owner's policy as desktop eco mode applies it to calendar firings.

    Eco mode only tightens: confirmed battery power pauses the firing at any
    charge.  An owner's own `pause` stays as it is, `pause_below_percent`
    becomes the stricter `pause`, and the metered rules are left untouched.
    """
    if policy.on_battery == POWER_PAUSE:
        return policy
    return replace(policy, on_battery=POWER_PAUSE)


def _linux_power(sysfs: Path) -> PowerSignal:
    on_battery: Optional[bool] = None
    percent: Optional[int] = None
    try:
        supplies = sorted(path for path in sysfs.iterdir() if path.is_dir())
    except OSError:
        return PowerSignal()
    for supply in supplies:
        try:
            kind = (supply / 'type').read_text().strip()
        except OSError:
            continue
        try:
            # A mouse or a headset reports its own battery here too.
            if (supply / 'scope').read_text().strip() == 'Device':
                continue
        except OSError:
            pass
        if kind == 'Mains':
            try:
                online = (supply / 'online').read_text().strip() == '1'
            except OSError:
                continue
            # One plugged in adapter is enough, whatever the others say.
            on_battery = not online and on_battery is not False
        elif kind == 'Battery':
            try:
                percent = int((supply / 'capacity').read_text().strip())
            except (OSError, ValueError):
                pass
    if on_battery is None and percent is None:
        return PowerSignal()
    # Linux exposes no portable network-cost signal; we do not invent one.
    return PowerSignal(on_battery=on_battery, battery_percent=percent, metered=None,
                       battery_supported=True, metered_supported=False, source='sysfs')


def _macos_power(runner: Callable[..., object]) -> PowerSignal:
    try:
        finished = runner(['pmset', '-g', 'batt'], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return PowerSignal()
    if getattr(finished, 'returncode', 1) != 0:
        return PowerSignal()
    on_battery: Optional[bool] = None
    percent: Optional[int] = None
    for line in (getattr(finished, 'stdout', '') or '').splitlines():
        text = line.strip()
        if text.startswith('Now drawing from'):
            on_battery = 'Battery Power' in text
        elif on_battery is not None and percent is None and '%' in text:
            try:
                percent = int(text.rsplit('%', 1)[0].strip().split()[-1])
            except ValueError:
                percent = None
    if on_battery is None:
        return PowerSignal()
    # pmset does not report network cost, so the metered policy has no signal to act on here.
    return PowerSignal(on_battery=on_battery, battery_percent=percent, metered=None,
                       battery_supported=True, metered_supported=False, source='pmset')


def _windows_power() -> PowerSignal:
    """Read Kernel32's SYSTEM_POWER_STATUS without an optional dependency."""
    import ctypes

    class SystemPowerStatus(ctypes.Structure):
        _fields_ = [('ACLineStatus', ctypes.c_ubyte), ('BatteryFlag', ctypes.c_ubyte),
                    ('BatteryLifePercent', ctypes.c_ubyte), ('SystemStatusFlag', ctypes.c_ubyte),
                    ('BatteryLifeTime', ctypes.c_uint32), ('BatteryFullLifeTime', ctypes.c_uint32)]

    status = SystemPowerStatus()
    read = ctypes.windll.kernel32.GetSystemPowerStatus
    read.argtypes = [ctypes.POINTER(SystemPowerStatus)]
    read.restype = ctypes.c_int
    if not read(ctypes.byref(status)):
        return PowerSignal()
    on_battery = status.ACLineStatus == 0 if status.ACLineStatus in (0, 1) else None
    percent = status.BatteryLifePercent if status.BatteryLifePercent <= 100 else None
    if status.BatteryFlag != 255 and status.BatteryFlag & 128:
        on_battery, percent = False, None
    return PowerSignal(on_battery=on_battery, battery_percent=percent,
                       battery_supported=True, metered_supported=False, source='kernel32')
