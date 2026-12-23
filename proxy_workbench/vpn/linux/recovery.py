"""Local TUN history. Ordinary status treats it as advisory. Never proves leak safety."""
from __future__ import annotations

import json
import re

from proxy_workbench.base.route_policy import unique_fields


_TOKEN = re.compile('[a-f0-9]{32}')
_CAUSES = {'core_crash', 'core_exit', 'network_change', 'network_unavailable', 'wake', 'route_loss', 'portal'}
_FAILURES = {'guard_error', 'guard_mismatch', 'expired', 'exhausted'}
_UNKNOWN = 'unknown'


def record_stop(token):
    """Record an accepted Desktop stop without recording the user's identity in the message."""
    if isinstance(token, str) and _TOKEN.fullmatch(token) and int(token, 16):
        try:
            import syslog
            syslog.syslog(syslog.LOG_INFO, 'PWB1 manual ' + token)
        except (ImportError, OSError, RuntimeError):
            pass


def _gap(cause, start=None):
    return dict(cause=cause, start_ms=start, duration_ms=None, outcome=_UNKNOWN,
                guard_check=_UNKNOWN)


def _supervisor(payload, token):
    prefix = 'PWB1 ' + token + ' '
    if not payload.startswith(prefix) or len(payload) > 512:
        raise ValueError
    timeline = []
    origin = last = None
    pending = None
    items = payload[len(prefix):].split(',')
    for index, item in enumerate(items):
        clock, event = item.split(':')
        if not re.fullmatch('[0-9]{1,15}', clock):
            raise ValueError
        stamp = int(clock)
        if last is None:
            if event in _FAILURES or event in ('portal', 'network_unavailable'):
                if len(items) != 1:
                    raise ValueError
                return [dict(_gap(event), outcome='blocked',
                             guard_check=event if event.startswith('guard_') else _UNKNOWN)]
            if event != 'started':
                raise ValueError
            origin = last = stamp
            continue
        if stamp < last:
            raise ValueError
        last = stamp
        if event in _CAUSES and pending is None and len(timeline) < 4:
            pending = _gap(event, stamp - origin)
            timeline.append(pending)
        elif pending and len(timeline) <= 3 and event in ('recovered', 'recovered_changed'):
            pending.update(duration_ms=stamp - origin - pending['start_ms'], outcome='recovered',
                           uplink_changed=event == 'recovered_changed', guard_check='matched_at_recovery')
            pending = None
        elif pending and event in _FAILURES and index == len(items) - 1:
            pending.update(outcome='blocked', reason=event)
            if event.startswith('guard_'):
                pending['guard_check'] = event
        else:
            raise ValueError
    return timeline


def _journal(read, name, uid, token):
    # journalctl supplies the trusted unit and invocation metadata independently
    # of the message. Select only the helper records and this user's stop request.
    manual = 'PWB1 manual ' + token
    query = read('journalctl', '--no-pager', '--quiet', '--boot', '--reverse', '--lines=64',
                 '--output=json', '--output-fields=_SYSTEMD_UNIT,_SYSTEMD_INVOCATION_ID,_UID,MESSAGE',
                 '--grep=^PWB1 ', '_SYSTEMD_UNIT=' + name, '+', '_UID=' + str(uid), 'MESSAGE=' + manual)
    if query is None or query.returncode or query.stderr:
        return [], False
    events = []
    requested = False
    rows = query.stdout.splitlines()
    if len(rows) > 64:
        raise ValueError
    for line in reversed(rows):
        row = json.loads(line, object_pairs_hook=unique_fields)
        if not isinstance(row, dict):
            raise ValueError
        message = row.get('MESSAGE')
        if message == manual and row.get('_UID') == str(uid):
            requested = True
            continue
        invocation = row.get('_SYSTEMD_INVOCATION_ID')
        clock = row.get('__MONOTONIC_TIMESTAMP')
        if (row.get('_SYSTEMD_UNIT') != name or not isinstance(message, str)
                or not isinstance(invocation, str) or not _TOKEN.fullmatch(invocation)
                or not int(invocation, 16) or not isinstance(clock, str)
                or not re.fullmatch('[0-9]{1,18}', clock)):
            raise ValueError
        stamp = int(clock)
        if events and stamp < events[-1][0]:
            raise ValueError
        events.append((stamp, invocation, message))
    return events, requested


def _crash(message):
    return bool(re.fullmatch(r'PWB1 stopped (?:exit-code exited [1-9][0-9]{0,2}|'
                             r'(?:signal killed|core-dump dumped) [A-Z0-9]+)', message))


def _restarts(events, count, token, limited):
    """Only contiguous complete systemd restart pairs preceding the current invocation."""
    if not events or events[-1][1] != token:
        return []
    stop = events.pop() if events[-1][2].startswith('PWB1 stopped ') else None
    if limited:
        # The rejected start increments NRestarts without launching a new core.
        if not count or not stop or not _crash(stop[2]):
            raise ValueError
        count -= 1
    seen = set()
    pairs = []
    for index in range(count + 1):
        ready, current, marker = events.pop()
        if current in seen or marker != 'PWB1 ready' or index == 0 and current != token:
            raise ValueError
        seen.add(current)
        if index == count:
            break
        down, previous, failure = events.pop()
        if not _crash(failure) or not events or events[-1][1] != previous:
            raise ValueError
        pairs.append((down, ready))
    origin = ready
    timeline = [dict(_gap('core_crash', (down - origin) // 1000),
                     duration_ms=(up - down) // 1000, outcome='recovered')
                for down, up in reversed(pairs)]
    if stop:
        at, _, message = stop
        gap = _gap('core_crash' if _crash(message) else _UNKNOWN, (at - origin) // 1000)
        if limited:
            gap.update(outcome='blocked', reason='start_limit')
        timeline.append(gap)
    return timeline


def _report(timeline):
    return dict(outcome=timeline[-1]['outcome'] if timeline else _UNKNOWN,
                timeline=timeline, leak_evidence=_UNKNOWN)


def recovered_ms(details, recovery):
    """Extract boot time only from a live, validated supervisor recovery."""
    text = details.get('StatusText')
    if (not text or recovery['outcome'] != 'recovered'
            or recovery['timeline'][-1]['guard_check'] != 'matched_at_recovery'):
        return None
    # summary() validated the full history, token and ordering with _supervisor.
    return int(text.rsplit(',', 1)[-1].split(':', 1)[0])


def summary(core, details, read, unit, name, uid):
    token = details.get('InvocationID', '')
    if (core not in ('running', 'stopped', 'failed') or not _TOKEN.fullmatch(token)
            or not int(token, 16)):
        return _report([])
    try:
        text = details['StatusText']
        if core == 'running':
            if text:
                return _report(_supervisor(text, token))
            if details['NRestarts'] == '0':
                return _report([])
        events, manual = _journal(read, name, uid, token)
        fresh = {}
        if unit(name, fresh)[0] != core or fresh != details:
            return _report([])
        if events and events[-1][1] != token:
            return _report([])
        # The supervisor sends complete snapshots. A service manager restart
        # replaces the entire invocation so never merge supervisor snapshots.
        for _, invocation, message in reversed(events):
            if invocation != token:
                break
            if message.startswith('PWB1 ' + token + ' '):
                text = message
                break
        if text:
            timeline = _supervisor(text, token)
        elif events:
            count = details['NRestarts']
            if not re.fullmatch('[0-9]{1,2}', count):
                raise ValueError
            limited = core == 'failed' and details['Result'] == 'start-limit-hit'
            timeline = _restarts(events, int(count), token, limited)
        else:
            timeline = []
        if core == 'stopped' and manual and details['Result'] == 'success':
            if timeline and timeline[-1]['outcome'] == _UNKNOWN:
                if timeline[-1]['cause'] == _UNKNOWN:
                    timeline[-1].update(cause='manual_stop', outcome='stopped')
                    return _report(timeline)
                else:
                    timeline[-1]['reason'] = 'manual_stop'
            timeline.append(dict(_gap('manual_stop'), outcome='stopped'))
        elif core != 'running' and timeline and timeline[-1]['outcome'] == 'recovered':
            # A previous recovery does not explain the final service exit.
            timeline.append(_gap(_UNKNOWN))
        return _report(timeline)
    except (ValueError, TypeError, IndexError, RecursionError):
        return _report([])
