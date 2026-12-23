"""Opt-in resource ceilings for future checks and schedule firings in one desktop session."""
from __future__ import annotations

import os

from ..checks import engine as proxytool
from . import schedule as scheduler


def _cpu_count():
    try:
        # process_cpu_count honors CPU affinity on Python 3.13 and newer.
        if hasattr(os, 'process_cpu_count'):
            return os.process_cpu_count() or 1
        if hasattr(os, 'sched_getaffinity'):
            return len(os.sched_getaffinity(0)) or 1
        return os.cpu_count() or 1
    except (OSError, NotImplementedError):
        return 1


def _fd_slots():
    """Mirror fit_workers' headroom without asking the OS to raise any limits."""
    try:
        import resource
        soft, _ = resource.getrlimit(resource.RLIMIT_NOFILE)
        if soft != resource.RLIM_INFINITY:
            return max(1, (soft - proxytool.RESERVED_FDS - 32) // proxytool.FDS_PER_REQUEST)
    except (ImportError, AttributeError, OSError, ValueError):
        pass
    return None


def recommendation(*, signal=None):
    if signal is None:
        signal = scheduler.read_system_signal()
    battery = scheduler.power_decision(
        scheduler.PowerPolicy(on_battery=scheduler.POWER_PAUSE), signal).restricted
    slots = _fd_slots()
    ceiling = min(32, 4 * _cpu_count())
    if slots is not None:
        ceiling = min(ceiling, slots)
    if battery:
        ceiling = max(1, ceiling // 2)
    return dict(recommended_workers=ceiling, fd_slots=slots,
                on_battery=signal.on_battery if signal.battery_supported else None)


def check_limits(workers, rate, advice):
    """Derive a single launch's concurrency and pacing from one power sample."""
    workers = min(advice['recommended_workers'], max(1, workers // 2))
    # A zero rate means unlimited, so eco supplies a finite rate.
    return dict(workers=workers, rate=min(rate or workers, workers))


def limits(settings):
    """Apply the advice once, to validated worker options, preserving the form."""
    advice = recommendation()
    launch = check_limits(settings['workers'], settings['rate'], advice)
    workers = launch['workers']
    prefilter = min(settings['prefilter'], workers)
    if advice['fd_slots'] is not None:
        prefilter = min(prefilter, max(0, advice['fd_slots'] - workers))
    return dict(launch, prefilter=prefilter)


def action(app, payload):
    """Read with {}, or set only the explicit boolean opt-in for this session."""
    if type(payload) is not dict or (payload and (set(payload) != {'enabled'} or type(payload['enabled']) is not bool)):
        raise ValueError('Expected an empty object or a boolean enabled field.')
    advice = recommendation()
    with app.mutex:
        if payload:
            app.eco_enabled = payload['enabled']
            app.schedule_eco()
        return dict(advice, enabled=getattr(app, 'eco_enabled', False) is True)
