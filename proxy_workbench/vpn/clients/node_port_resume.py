"""One-use receipts for continuing a private check or selecting passed rows."""
from __future__ import annotations

from contextlib import suppress
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import time

from proxy_workbench.base import branding, local_files as corporate_bundle, local_network
from . import nodes as vpn_nodes
from ..exits import VpnError


CHECKPOINT_NAME = re.compile(r'[a-z][a-z0-9_-]{0,31}')

# Only the consecutive prefix of non-refused measurements can be represented.
# Bare t/u and unprefixed 2xx measurements are legacy entries with no
# recorded stage. Never infer a cause when restoring an older receipt.
_STAGES = dict(o='open', c='connect', b='tls_setup', l='tls', h='send_head', r='read_http')
_FAILURES = {
    't': dict(result='timeout'),
    'u': dict(result='path_unconfirmed'),
    **{prefix + key: dict(result=result, stage=stage)
       for prefix, result in (('t', 'timeout'), ('u', 'path_unconfirmed'))
       for key, stage in _STAGES.items()},
    'uv': dict(result='path_unconfirmed', stage='tls', reason='certificate_unverified'),
    'ue': dict(result='path_unconfirmed', stage='read_http', reason='connection_closed'),
    'ui': dict(result='path_unconfirmed', stage='read_http', reason='invalid_http'),
}
_CODES = {(item['result'], item.get('stage'), item.get('reason')): code for code, item in _FAILURES.items()}
_SUCCESS = re.compile(r'r?2[0-9]{2}-[0-9]{1,10}')
_RESULT = rf"(?:{'|'.join(_FAILURES)}|{_SUCCESS.pattern})"
_ROW = rf'{_RESULT}(?:;{_RESULT}){{0,7}}'
_RECEIPT = re.compile(rf'(?:n[rc]1|nr2)\.([0-9]{{10}})\.([0-9a-f]{{32}})\.({_ROW}(?:,{_ROW}){{0,7}})\.([0-9a-f]{{64}})')


def summarize(checks):
    # A row passes only after every service passed. A failed check ends the row.
    result = dict(checks[-1], checks=checks)
    if result['result'] == 'passed':
        result['elapsed_ms'] = sum(check['elapsed_ms'] for check in checks)
    return result


def _encode(row):
    if 'checks' in row:
        return ';'.join(_encode(check) for check in row['checks'])
    if row['result'] == 'passed':
        prefix = 'r' if row.get('stage') == 'response' else ''
        return f"{prefix}{row['http_status']}-{row['elapsed_ms']}"
    return _CODES[row['result'], row.get('stage'), row.get('reason')]


def _decode(value, services=1):
    if services > 1:
        checks = [_decode(item) for item in value.split(';')]
        if (len(checks) > services or any(item['result'] != 'passed' for item in checks[:-1])
                or len(checks) < services and checks[-1]['result'] == 'passed'):
            raise VpnError('resume_changed')
        return summarize(checks)
    if value in _FAILURES:
        return dict(_FAILURES[value])
    if not _SUCCESS.fullmatch(value):
        raise VpnError('resume_changed')
    status, elapsed = value.removeprefix('r').split('-')
    row = dict(result='passed', http_status=int(status), elapsed_ms=int(elapsed))
    if value.startswith('r'):
        row['stage'] = 'response'
    return row


class _Checkpoint:
    """One named, owner-only receipt. Only the holder of its one-use claim can advance it."""

    def __init__(self, folder, parent, name, *, fresh):
        self.name = name
        self.path = folder / f'.pwb-node-check-{name}.conf'
        self.parent = parent
        self.saved = None
        if fresh:
            if os.path.lexists(self.path):
                raise VpnError('checkpoint_exists')
        else:
            self.saved = self._read()

    def _read(self):
        from .node_port import _private
        try:
            if not os.path.samestat(self.parent, corporate_bundle.local_path(self.path).parent.lstat()):
                raise ValueError
            raw, stamp = _private(self.path)
            return raw.decode('ascii'), stamp
        except FileNotFoundError:
            raise VpnError('checkpoint_missing') from None
        except (ValueError, OSError):
            raise VpnError('checkpoint_changed') from None

    def check(self):
        if self.saved is not None and self._read() != self.saved:
            raise VpnError('checkpoint_changed')

    def reserve(self):
        try:
            corporate_bundle.publish_private_file(self.path, b'pending', expected_parent=self.parent)
        except FileExistsError:
            raise VpnError('checkpoint_exists') from None
        self.saved = self._read()
        if self.saved[0] != 'pending':
            raise VpnError('checkpoint_changed')

    def save(self, receipt):
        with corporate_bundle._directory(self.path.parent) as fd:
            if fd is not None and not os.path.samestat(self.parent, os.fstat(fd)):
                raise VpnError('checkpoint_changed')
            stage = self.path.with_name('.pwb-write-' + os.urandom(16).hex())
            temp = stage.name if fd is not None else stage
            created = {}
            try:
                corporate_bundle._write(fd, temp, receipt.encode('ascii'), created)
                self.check()
                if not os.path.samestat(created[temp], stage.lstat()):
                    raise VpnError('checkpoint_changed')
                os.replace(temp, self.path.name if fd is not None else self.path, src_dir_fd=fd, dst_dir_fd=fd)
            finally:
                with suppress(OSError):
                    if temp in created and os.path.samestat(created[temp], os.stat(temp, dir_fd=fd, follow_symlinks=False)):
                        os.unlink(temp, dir_fd=fd)
        self.saved = self._read()
        if self.saved[0] != receipt:
            raise VpnError('checkpoint_changed')


class Continuation:
    """Bind the whole series to the first review and the original full selection."""

    def __init__(self, args, raw, source, nodes=None):
        self.services = len(vpn_nodes.hostnames(args.target))
        # The local Desktop owner serializes approvals and tracks gateway
        # identity and network changes, including sleep, in memory.
        self.epoch = getattr(args, 'panel_epoch', None)
        self.network = self._network()
        if not self.network:
            raise VpnError('network_unavailable')
        self.folder = corporate_bundle.local_path(Path(args.data) / '.pwb-node').parent
        self.parent = self.folder.lstat()
        self.scope = ['node-series-v1', branding.PRODUCT_VERSION, self.network, str(self.folder),
                      self.parent.st_dev, self.parent.st_ino, source]
        self.key = hashlib.sha256(raw).digest()
        self.results = []
        self.previous = []
        self.prefix = []
        self.partial = None
        self.selected_check = None
        selection = getattr(args, 'from_check', None)
        self.receipt = selection if selection is not None else args.resume
        self.checkpoint = None
        self.restore_complete = False
        if self.epoch is None:
            name = getattr(args, 'checkpoint', None) or self.receipt
            if name and CHECKPOINT_NAME.fullmatch(name):
                self.scope.extend(['checkpoint-v1', name])
                self.checkpoint = _Checkpoint(self.folder, self.parent, name, fresh=self.receipt is None)
                if self.receipt is not None:
                    self.receipt = self.checkpoint.saved[0]
        if self.receipt is not None:
            match = _RECEIPT.fullmatch(self.receipt)
            # A completed named check can be read back, never executed as a
            # continuation. Raw receipts remain selection-only on completion.
            self.restore_complete = bool(self.checkpoint and selection is None and self.receipt.startswith('nc1.')
                                         and getattr(args, 'restore_completed', False))
            if (not match or selection is None and not self.restore_complete and self.receipt.startswith('nc1.')
                    or not hmac.compare_digest(self._sign(self.receipt.rsplit('.', 1)[0]), match[4])):
                raise VpnError('resume_changed')
            self.issued, self.nonce = int(match[1]), match[2]
            self.results = match[3].split(',')
            if self.receipt.startswith('nr2.'):
                # Only nr2 reserves its last entry for a strict prefix of
                # successes. It can never count as a completed or selectable row.
                prefix = [_decode(value) for value in self.results.pop().split(';')]
                if len(prefix) >= self.services or any(c['result'] != 'passed' for c in prefix):
                    raise VpnError('resume_changed')
                if selection is None:
                    self.prefix = prefix
            if selection is not None:
                # Reject unmeasured or unsuccessful choices before a subscription GET.
                self.selected_check = self.require_passed(args.serve)
        if nodes is not None:
            self.load_nodes(nodes)

    def require_passed(self, row):
        if type(row) is not int or not 1 <= row <= len(self.results):
            raise VpnError('row_not_passed')
        checked = _decode(self.results[row - 1], self.services)
        if checked['result'] != 'passed':
            raise VpnError('row_not_passed')
        return dict(row=row, **checked)

    def load_nodes(self, nodes):
        # A subscription receipt is authenticated before GET. Only the exact
        # pinned response can supply its protocols and total row count.
        self.total = len(nodes)
        complete = self.receipt is not None and self.receipt.startswith('nc1.')
        if (not len(self.results) <= self.total <= vpn_nodes.MAX_NODES
                or complete != (len(self.results) == self.total)):
            raise VpnError('resume_changed')
        if self.selected_check:
            # A port or export rechecks the selected rows from service 1.
            # Prior measurements must never shift the selected indices.
            return
        self.previous = [dict(row=i, protocol=nodes[i - 1].kind, **_decode(value, self.services))
                         for i, value in enumerate(self.results, 1)]

        if self.prefix:
            self.save_prefix(len(self.previous) + 1, self.prefix)

    def save_prefix(self, row, checks):
        self.partial = dict(row=row, checks=list(checks), next_service=len(checks) + 1)

    def preview(self):
        return dict(partial=self.partial) if self.partial else {}

    def _sign(self, payload):
        binding = json.dumps([self.scope, payload]).encode()
        return hmac.digest(self.key, binding, 'sha256').hex()

    def bind(self, approval, *, expected=None):
        if expected is not None and (not self.checkpoint or self.checkpoint.saved != expected):
            raise VpnError('checkpoint_changed')
        if self.receipt is None:
            _, issued, self.nonce, _ = approval.split('.')
            self.issued = int(issued)
        self.check()
        if self.epoch is not None:
            return
        # Concurrent approvals of the same receipt share a single marker.
        # A new preview must never revive a refused or completed tail.
        self.marker = self._marker(self.receipt or approval)
        self.require_unused()

    def require_unused(self):
        if os.path.lexists(self.marker):
            raise VpnError('confirmation_used')

    def restored(self):
        # A competing selection may have used this receipt during the GETs.
        self.check()
        self.require_unused()
        available = [row['row'] for row in self.previous if row['result'] == 'passed']
        result = dict(state='restored', ok=True, completed=self.previous, rows=[], requests=0,
                      expires_at=self.issued + 300, available_rows=available)
        if available:
            result.update(checked_receipt=self.checkpoint.name)
        return result

    def check(self):
        if not 0 <= int(time.time()) - self.issued < 300:
            raise VpnError('review_expired')
        self.check_network()
        if self.checkpoint:
            self.checkpoint.check()

    def _network(self):
        return ['desktop', self.epoch] if self.epoch is not None else local_network.route_addresses()

    def check_network(self):
        if self._network() != self.network:
            raise VpnError('network_changed')

    def _marker(self, value):
        return self.folder / ('.pwb-node-used-' + hashlib.sha256(value.encode()).hexdigest())

    def claim(self, *, value=None):
        if self.epoch is not None:
            return
        # Reviewing the pinned list consumes only its GET approval. All
        # competing approvals to execute a tail still share the receipt.
        marker = self._marker(value) if value else self.marker
        try:
            corporate_bundle.publish_private_file(marker, b'', expected_parent=self.parent)
        except FileExistsError:
            raise VpnError('confirmation_used') from None

    def before_probe(self):
        # The first probe already owns the reviewed approval or receipt.
        # Retire each later prefix *before* sending the next HEAD, so a crash
        # with an unknown outcome cannot replay it or hide a refusal.
        if self.checkpoint.saved is None:
            self.checkpoint.reserve()
        elif self.checkpoint.saved[0] != self.receipt:
            self.claim(value=self.checkpoint.saved[0])

    def save_progress(self, rows):
        self.checkpoint.save(self._receipt(rows))

    def _receipt(self, rows):
        values = list(map(_encode, rows))
        if self.partial:
            values.append(_encode(self.partial))
        prefix = 'nr2' if self.partial else 'nr1' if len(rows) < self.total else 'nc1'
        payload = f"{prefix}.{self.issued}.{self.nonce}.{','.join(values)}"
        return payload + '.' + self._sign(payload)

    def report(self, rows):
        partial = self.partial
        advanced = (len(rows) > len(self.results) or
                    len(rows) == len(self.results) and partial and len(partial['checks']) > len(self.prefix))
        if (not advanced or any(row['result'] == 'target_refused' for row in rows)
                or not 0 <= int(time.time()) - self.issued < 300
                or self._network() != self.network):
            return {}
        unfinished = len(rows) < self.total
        receipt = self._receipt(rows)
        if self.checkpoint:
            self.checkpoint.check()
            if self.checkpoint.saved[0] != receipt or os.path.lexists(self._marker(receipt)):
                return {}
            receipt = self.checkpoint.name
        # Either action consumes the same marker, including across competing
        # approvals. A refusal on a resumed check retires the old selection.
        report = dict(resume=receipt) if unfinished else {}
        if partial:
            report.update(partial=partial)
        available = [row['row'] for row in rows if row['result'] == 'passed']
        if available:
            report.update(available_rows=available, checked_receipt=receipt)
        if report:
            report.update(expires_at=self.issued + 300)
        return report
