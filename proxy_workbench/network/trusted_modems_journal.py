"""Offline replay of a single USB group. No modem access or reusable connection data."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import secrets
import tempfile

from proxy_workbench.base.route_policy import unique_fields
from .trusted_modems_port import _PATH_LOSS, _WATCH_LOSS, _limits
from proxy_workbench.vpn.exits import VpnError


_FORMAT = 'usb-modem-journal-v1'
_LINE = 16384
_MAX = 128 * 1024 ** 2
_STOPS = _PATH_LOSS | {
    'expired', 'traffic_limit', 'group_traffic_limit', 'signal', 'mobile_resume_timeout',
    'mobile_bind_unavailable', 'mobile_port_unavailable', 'unsupported_tools', 'permission_denied',
    'credentials_required', 'base_connection_missing', 'state_changed', 'plugin_unavailable',
    'busctl_unavailable', 'ip_unavailable', 'ordinary_user_required', 'unsupported_platform',
}
_WATCH_STOPS = {'mobile_profile_mismatch', 'mobile_sim_mismatch', 'mobile_gsm_required'}


def _require(condition):
    if not condition:
        raise ValueError


def _integer(value, low, high):
    _require(type(value) is int and low <= value <= high)
    return value


def _usage(maximum, used, final):
    return dict(max_bytes=maximum, last_observed_used_bytes=used, used_bytes=used if final else None,
                remaining_bytes=maximum - used if final else None)


@dataclass
class _Slot:
    number: int
    maximum: int
    window: int | None
    port: int | None
    used: int = 0
    state: str = 'listening'
    interruptions: int = 0
    returns: int = 0
    reactivations: int = 0
    last_loss: str | None = None
    last_return: str | None = None
    stop: str | None = None

    def summary(self):
        return dict(selected=self.number, last_state=self.state, interruptions=self.interruptions,
                    resumptions=self.returns, reactivations=self.reactivations, last_resume=self.last_return,
                    last_interruption_reason=self.last_loss, stop_reason=self.stop,
                    **_usage(self.maximum, self.used, self.stop is not None))

    def observe(self, event, watch, exhausted):
        state = event['state']
        _require(not self.stop and state in ('paused', 'resumed', 'stopped'))
        fields = {'state', 'selected', 'used_bytes'}
        used = _integer(event['used_bytes'], self.used, self.maximum)
        paused = self.state == 'paused'
        _require(not paused or used == self.used)
        if state != 'stopped':
            _require(self.window and not exhausted and used < self.maximum)
            if self.port is not None:
                _integer(event.pop('port'), self.port, self.port)
        if state == 'paused':
            fields.update(('reason', 'resume_seconds'))
            _require(not paused and event['reason'] in (_PATH_LOSS | _WATCH_LOSS if watch else _PATH_LOSS))
            _integer(event['resume_seconds'], self.window, self.window)
            self.interruptions += 1
            self.last_loss = event['reason']
        elif state == 'resumed':
            _require(paused)
            if watch:
                fields.add('reactivated')
                _require(type(event['reactivated']) is bool)
            changed = event.get('reactivated', False)
            self.last_return = 'new_activation' if changed else 'original_activation'
            self.reactivations += changed
            self.returns += 1
        else:
            fields.add('reason')
            reason = event['reason']
            _require(reason in _STOPS or watch and reason in _WATCH_STOPS)
            if self.window:
                # A path check enters recovery first. A mismatch on an established
                # socket can also stop the slot directly during connection setup.
                losses = _PATH_LOSS | _WATCH_LOSS if watch else _PATH_LOSS
                _require(reason not in losses or (reason == 'mobile_path_mismatch' and not paused))
            _require(reason != 'mobile_resume_timeout' or paused)
            _require(reason != 'group_traffic_limit' or exhausted)
            _require(reason != 'traffic_limit' or used == self.maximum)
            _require(reason not in ('expired', 'signal', 'group_traffic_limit') or used < self.maximum)
            _require(reason != 'signal' or not exhausted)
            self.stop = reason
        _require(event.keys() == fields)
        self.state, self.used = state, used


class _Budget:
    """Reconcile asynchronous per-slot observations against each shared snapshot."""

    def __init__(self, budget, slots):
        self.maximum = _integer(budget['max_bytes'], 1, sum(s.maximum for s in slots.values()))
        self.used = 0
        self.pending = {}
        _require(self.read(budget) == 0)

    def read(self, row):
        _require(type(row) is dict and row.keys() == {'max_bytes', 'used_bytes', 'remaining_bytes'})
        _integer(row['max_bytes'], self.maximum, self.maximum)
        used = _integer(row['used_bytes'], self.used, self.maximum)
        _integer(row['remaining_bytes'], self.maximum - used, self.maximum - used)
        return used

    def reconcile(self, slots, slot, before, used, eligible):
        # A neighbor's snapshot may include our bytes long before we report them.
        # Keep unassigned charges oldest first, grouped by the slots still able
        # to account for them. A paused slot cannot spend until it resumes.
        self.pending[eligible] = self.pending.get(eligible, 0) + used - self.used
        self.used = used
        delta = slot.used - before
        pending = {}
        for owners, charge in self.pending.items():
            if slot.number in owners:
                paid = min(delta, charge)
                charge -= paid
                delta -= paid
                owners = owners - {slot.number}
            if charge:
                pending[owners] = pending.get(owners, 0) + charge
        _require(delta == 0)
        # Owner sets are nested. Every older prefix must fit the remaining
        # capacity of those slots, even if a different slot just resumed.
        total = 0
        for owners, charge in pending.items():
            total += charge
            _require(total <= sum(slots[n].maximum - slots[n].used for n in owners))
        self.pending = pending


class _Session:
    def __init__(self):
        self.slots = {}
        self.budget = None
        self.finished = False
        self.truncated = False
        self.session = None
        self.saved_id = secrets.token_hex(16)

    def start(self, event):
        _require(event['state'] == 'listening' and type(event['slots']) is list and 1 <= len(event['slots']) <= 64)
        self.saved = 'format' in event
        if self.saved:
            _require(event.pop('format') == _FORMAT and self.session)
            self.source_tagged = event.pop('source_tagged')
            _require(type(self.source_tagged) is bool)
        else:
            _require(event.pop('host') == '127.0.0.1' and event.pop('username') == 'workbench')
            self.source_tagged = self.session is not None
        self.watch = 'watch_profile' in event
        _require(not self.watch or event['watch_profile'] is True)
        ports = set()
        for row in event['slots']:
            number = _integer(row['slot'], 1, 64)
            _require(number not in self.slots and _limits(0, row['seconds'], row['max_bytes']))
            port = None
            if not self.saved:
                port = _integer(row.pop('port'), 1024, 65535)
                _require(port not in ports)
                ports.add(port)
            window = None
            if self.watch or 'resume_seconds' in row:
                window = _integer(row['resume_seconds'], 1, row['seconds'])
            _require(row.keys() - {'resume_seconds'} == {'slot', 'seconds', 'max_bytes'})
            self.slots[number] = _Slot(number, row['max_bytes'], window, port)
        if 'group_budget' in event:
            self.budget = _Budget(event['group_budget'], self.slots)
        _require(event.keys() - {'watch_profile', 'group_budget'} == {'state', 'slots'})
        event.update(format=_FORMAT, source_tagged=self.source_tagged)

    def update(self, event):
        if event['state'] == 'group_stopped':
            _require(self.budget and all(s.stop for s in self.slots.values()))
            totals = {k: v for k, v in event.items() if k != 'state'}
            _require(self.budget.read(totals) == self.budget.used == sum(s.used for s in self.slots.values()))
            self.finished = True
            return
        slot = self.slots[_integer(event['selected'], 1, 64)]
        before = slot.used
        # A signal stops the entire group. Peers may still report a failure,
        # expiry or their final counters, but no further activity is possible.
        signalled = any(s.stop == 'signal' for s in self.slots.values())
        _require(not signalled or event['state'] == 'stopped')
        budget = self.budget
        if budget is None:
            slot.observe(event, self.watch, False)
            self.finished = all(s.stop for s in self.slots.values())
            return
        snapshot = event.pop('group_budget')
        used = budget.read(snapshot)
        _require(not signalled or used == budget.used)
        eligible = frozenset(n for n, s in self.slots.items() if not s.stop and s.state != 'paused')
        slot.observe(event, self.watch, used == budget.maximum)
        budget.reconcile(self.slots, slot, before, used, eligible)
        event['group_budget'] = snapshot

    def accept(self, event, index):
        _require(type(event) is dict and not self.finished and not self.truncated)
        if self.slots and self.saved and event == {'state': 'truncated'}:
            self.truncated = True
            return
        _require(event.pop('command') == 'modems' and event.pop('applied') is False)
        if index == 1 and 'session_id' in event:
            self.session = event['session_id']
            _require(re.fullmatch('[a-f0-9]{32}', self.session))
        if self.session:
            _require(event.pop('session_id') == self.session)
            _integer(event.pop('sequence'), index, index)
        if index == 1:
            self.start(event)
        else:
            self.update(event)
        # Give even old untagged sources a fresh, journal-local sequence.
        event.update(command='modems', applied=False, session_id=self.saved_id, sequence=index)

    def summary(self):
        _require(self.slots)
        budget = self.budget
        return dict(state='journal', complete=self.finished, truncated_line=self.truncated,
                    watch_profile=self.watch, session_checked=self.source_tagged,
                    slots=[slot.summary() for slot in self.slots.values()],
                    group_budget=_usage(budget.maximum, budget.used, self.finished) if budget else None)


def _replay(stream, output=None):
    session = _Session()
    size = saved_size = index = 0
    try:
        _require(not stream.isatty())
        while line := stream.readline(_LINE + 1):
            index += 1
            size += len(line)
            _require(size <= _MAX and len(line) <= _LINE and line.isascii())
            try:
                event = json.loads(line, object_pairs_hook=unique_fields)
            except json.JSONDecodeError as exc:
                # A cut write may end inside a field name, boolean or delimiter.
                # Never discard a complete record or a broken interior line.
                tail = line[exc.pos:]
                _require(session.slots and not session.finished and not session.truncated
                         and line.startswith('{') and not line.endswith('\n')
                         and (not tail or exc.msg.startswith('Unterminated string')
                              or 'true'.startswith(tail) or 'false'.startswith(tail)))
                session.truncated = True
                event = {'state': 'truncated'}
            else:
                session.accept(event, index)
            if output is not None:
                record = json.dumps(event, separators=(',', ':')) + '\n'
                saved_size += len(record)
                _require(saved_size <= _MAX and len(record) <= _LINE)
                output.write(record)
        return session.summary()
    except (ValueError, KeyError, TypeError, RecursionError):
        raise VpnError('invalid_mobile_journal') from None


def run(args, stream):
    if (args.save_journal and (args.read_journal or len(args.save_journal) != 1)
            or args.require_review or args.watch_profile or args.confirm_owned_service
            or any(v is not None for v in (args.select, args.gateway, args.preflight, args.start_ports,
                                           args.seconds, args.max_bytes, args.diagnostic_port))):
        raise VpnError('invalid_arguments')
    try:
        if args.read_journal:
            return _replay(stream)
        path = Path(args.save_journal[0])
        if os.name != 'posix' or not path.name or str(path).startswith('//'):
            raise VpnError('unsafe_path')
        # Publish only a validated journal. link() never replaces an existing
        # file or follows a destination symlink, including a dangling one.
        with tempfile.NamedTemporaryFile('w', encoding='ascii', dir=path.parent, prefix='.modems-') as output:
            result = _replay(stream, output)
            output.flush()
            os.fchmod(output.fileno(), 0o600)
            os.fsync(output.fileno())
            os.link(output.name, path)
        return result
    except FileExistsError:
        raise VpnError('mobile_journal_exists') from None
    except OSError:
        raise VpnError('mobile_journal_unavailable') from None
