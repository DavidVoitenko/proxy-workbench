"""One-use receipts for continuing a private check or selecting one passed row."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import time

from . import branding, corporate_bundle, local_network, vpn_nodes
from .vpn_exits import VpnError


# Only the consecutive prefix of non-refused measurements can be represented.
_RESULT = r'(?:t|u|2[0-9]{2}-[0-9]{1,10})'
_ROW = rf'{_RESULT}(?:;{_RESULT}){{0,7}}'
_RECEIPT = re.compile(rf'n[rc]1\.([0-9]{{10}})\.([0-9a-f]{{32}})\.({_ROW}(?:,{_ROW}){{0,7}})\.([0-9a-f]{{64}})')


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
        return f"{row['http_status']}-{row['elapsed_ms']}"
    return {'timeout': 't', 'path_unconfirmed': 'u'}[row['result']]


def _decode(value, services=1):
    if services > 1:
        checks = [_decode(item) for item in value.split(';')]
        if (len(checks) > services or any(item['result'] != 'passed' for item in checks[:-1])
                or len(checks) < services and checks[-1]['result'] == 'passed'):
            raise VpnError('resume_changed')
        return summarize(checks)
    if ';' in value:
        raise VpnError('resume_changed')
    if value in ('t', 'u'):
        return dict(result='timeout' if value == 't' else 'path_unconfirmed')
    status, elapsed = value.split('-')
    return dict(result='passed', http_status=int(status), elapsed_ms=int(elapsed))


class Continuation:
    """Bind the whole series to the first review and the original full selection."""

    def __init__(self, args, raw, source, nodes=None):
        self.services = len(vpn_nodes.hostnames(args.target))
        self.network = local_network.route_addresses()
        if not self.network:
            raise VpnError('network_unavailable')
        self.folder = corporate_bundle.local_path(Path(args.data) / '.pwb-node').parent
        self.parent = self.folder.lstat()
        self.scope = ['node-series-v1', branding.PRODUCT_VERSION, self.network, str(self.folder),
                      self.parent.st_dev, self.parent.st_ino, source]
        self.key = hashlib.sha256(raw).digest()
        self.results = []
        self.previous = []
        self.selected_check = None
        selection = getattr(args, 'from_check', None)
        self.receipt = selection if selection is not None else args.resume
        if self.receipt is not None:
            match = _RECEIPT.fullmatch(self.receipt)
            if (not match or selection is None and not self.receipt.startswith('nr1.')
                    or not hmac.compare_digest(self._sign(self.receipt.rsplit('.', 1)[0]), match[4])):
                raise VpnError('resume_changed')
            self.issued, self.nonce = int(match[1]), match[2]
            self.results = match[3].split(',')
            if selection is not None:
                # Reject unmeasured or unsuccessful choices before a subscription GET.
                row = args.serve
                if type(row) is not int or not 1 <= row <= len(self.results):
                    raise VpnError('row_not_passed')
                checked = _decode(self.results[row - 1], self.services)
                if checked['result'] != 'passed':
                    raise VpnError('row_not_passed')
                self.selected_check = dict(row=row, **checked)
        if nodes is not None:
            self.load_nodes(nodes)

    def load_nodes(self, nodes):
        # A subscription receipt is authenticated before GET. Only the exact
        # pinned response can supply its protocols and total row count.
        self.total = len(nodes)
        complete = self.receipt is not None and self.receipt.startswith('nc1.')
        if (not len(self.results) <= self.total <= vpn_nodes.MAX_NODES
                or complete != (len(self.results) == self.total)):
            raise VpnError('resume_changed')
        if self.selected_check:
            # The port rechecks one row. Batch results must never be counted
            # among its new measurements or shift the selected index.
            return
        self.previous = [dict(row=i, protocol=nodes[i - 1].kind, **_decode(value, self.services))
                         for i, value in enumerate(self.results, 1)]

    def _sign(self, payload):
        binding = json.dumps([self.scope, payload]).encode()
        return hmac.digest(self.key, binding, 'sha256').hex()

    def bind(self, approval):
        if self.receipt is None:
            _, issued, self.nonce, _ = approval.split('.')
            self.issued = int(issued)
        self.check()
        # Concurrent approvals of the same receipt share a single marker.
        # A new preview must never revive a refused or completed tail.
        self.marker = self._marker(self.receipt or approval)
        if os.path.lexists(self.marker):
            raise VpnError('confirmation_used')

    def check(self):
        if not 0 <= int(time.time()) - self.issued < 300:
            raise VpnError('review_expired')
        self.check_network()

    def check_network(self):
        if local_network.route_addresses() != self.network:
            raise VpnError('network_changed')

    def _marker(self, value):
        return self.folder / ('.pwb-node-used-' + hashlib.sha256(value.encode()).hexdigest())

    def claim(self, *, fetch_review=None):
        # Reviewing the pinned list consumes only its GET approval. All
        # competing approvals to execute a tail still share the receipt.
        marker = self._marker(fetch_review) if fetch_review else self.marker
        try:
            corporate_bundle.publish_private_file(marker, b'', expected_parent=self.parent)
        except FileExistsError:
            raise VpnError('confirmation_used') from None

    def report(self, rows):
        if (len(rows) <= len(self.results) or any(row['result'] == 'target_refused' for row in rows)
                or not 0 <= int(time.time()) - self.issued < 300
                or local_network.route_addresses() != self.network):
            return {}
        values = ','.join(map(_encode, rows))
        partial = len(rows) < self.total
        prefix = 'nr1' if partial else 'nc1'
        payload = f'{prefix}.{self.issued}.{self.nonce}.{values}'
        receipt = payload + '.' + self._sign(payload)
        # Either action consumes the same marker, including across competing
        # approvals. A refusal on a resumed check retires the old selection.
        report = dict(resume=receipt) if partial else {}
        available = [row['row'] for row in rows if row['result'] == 'passed']
        if available:
            report.update(available_rows=available, checked_receipt=receipt)
        if report:
            report.update(expires_at=self.issued + 300)
        return report
