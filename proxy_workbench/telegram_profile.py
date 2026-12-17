"""Export your Fresh SOCKS5 results as a private offline Telegram setup page."""
from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from html import escape
from importlib.resources import files
import json
import sys
import time
from urllib.parse import urlencode

from . import core, exportsvc, personal, route_policy, vpn_sensitive
from .backup_guard import contains_credential
from .corporate_bundle import local_path, publish_private_file
from .secrets import Endpoint
from .vpn_conflicts import read_export


MAX_BATCH = 32


class ProfileError(ValueError):
    """Fixed codes only. No path, proxy URL or input fragment."""


@dataclass(frozen=True)
class _Measurement:
    endpoint: Endpoint
    checked: float
    deadline: float
    latency: float | None


def _stamp(path):
    info = path.lstat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _snapshot(source, error='invalid_result'):
    try:
        path = local_path(source)
        before = _stamp(path)
        raw = read_export(path)
        if before != _stamp(path):
            raise ProfileError('source_changed')
        return before, raw
    except ProfileError:
        raise
    except (OSError, ValueError, TypeError):
        raise ProfileError(error) from None


def _measurement(row):
    if not row['min_target_reliability']:
        raise ProfileError('unconfirmed_result')
    uri = row['proxy']
    if contains_credential(uri):
        raise ProfileError('invalid_result')
    entry = personal.parse_entry(uri)
    endpoint = entry.endpoint
    if entry.username is not None or entry.password is not None or uri != endpoint.canonical:
        raise ProfileError('invalid_result')
    if endpoint.scheme != 'socks5':
        raise ProfileError('socks5_required')
    # Reject numeric shorthand, mapped IPv6 and ambiguous DNS names.
    host = route_policy._host(endpoint.host)
    if type(host) is str and vpn_sensitive._name(host) != host:
        raise ProfileError('invalid_result')
    checked = row['checked_at']
    deadline = min(row['valid_until'], checked + core.DEFAULT_MAX_AGE_SECONDS)
    return _Measurement(endpoint, checked, deadline, row['latency_ms'])


def _measurements(raw, batch):
    try:
        rows = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if batch:
            if type(rows) is not list or not 1 <= len(rows) <= MAX_BATCH:
                raise ProfileError('invalid_batch_size')
        elif type(rows) is not list or len(rows) != 1:
            raise ProfileError('one_result_required')
        # The Fresh projection rejects unsafe URIs and invalid timestamps.
        # Require that it neither repairs a field nor omits extra metadata.
        if json.loads(exportsvc.render_current_results(rows, 'json')) != rows:
            raise ProfileError('invalid_result')
        results = [_measurement(row) for row in rows]
        if batch:
            if len({item.endpoint for item in results}) != len(results):
                raise ProfileError('duplicate_endpoint')
            if any(item.latency is None for item in results):
                raise ProfileError('latency_required')
            results.sort(key=lambda item: item.latency)
        return results
    except ProfileError:
        raise
    except (OSError, ValueError, TypeError, RecursionError, personal.PersonalError):
        raise ProfileError('invalid_result') from None


def _require_fresh(results):
    now = time.time()
    if any(not item.checked <= now < item.deadline for item in results):
        raise ProfileError('stale_result')


def qr_script(anchor):
    if anchor not in ('telegram', 'telegram-batch', 'whatsapp'):
        raise ProfileError('invalid_target')
    try:
        app = files('proxy_workbench').joinpath('ui', 'app.js').read_text(encoding='utf-8')
        start = app.index('function makeQR(')
        encoder = app[start:app.index('\n}', start) + 2]
    except (OSError, ValueError):
        raise ProfileError('qr_unavailable') from None
    # Keep input data out of the script. Each QR uses its own section's link.
    if anchor == 'telegram-batch':
        script = encoder + """
for (const section of document.querySelectorAll('section')) {
  const svg = makeQR(section.querySelector('a').getAttribute('href'));
  if (svg) section.querySelector('div').innerHTML = svg;
}
"""
    else:
        script = encoder + """
const link = document.getElementById('pwb-target').getAttribute('href');
const svg = makeQR(link);
if (svg) document.getElementById('qr').innerHTML = svg;
""".replace("pwb-target", anchor)
    digest = base64.b64encode(hashlib.sha256(script.encode('utf-8')).digest()).decode('ascii')
    return script, digest


def _utc(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')


def _section(item, number):
    endpoint = item.endpoint
    link = 'tg://socks?' + urlencode(dict(server=endpoint.host, port=endpoint.port))
    # Workbench makeQR uses byte mode, level M, up to version 10 (213 bytes).
    if len(link.encode('ascii')) > 213:
        raise ProfileError('qr_too_long')
    suffix = f'-{number}' if number > 1 else ''
    latency = f'{item.latency} ms' if item.latency is not None else 'unavailable'
    return f"""<section>
<h2>{number}. <code>{escape(endpoint.authority)}</code></h2>
<p>Recorded latency {latency}<br>
Checked {_utc(item.checked)}<br>
Measurement expires {_utc(item.deadline)}</p>
<div id="qr{suffix}">Enable JavaScript to display the QR code.</div>
<p><a id="telegram{suffix}" rel="noreferrer" href="{escape(link, quote=True)}">Open in Telegram</a></p>
</section>
"""


def _page(results):
    sections = ''.join(_section(item, i) for i, item in enumerate(results, 1))
    script, digest = qr_script('telegram-batch' if len(results) > 1 else 'telegram')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<title>Telegram SOCKS5 · Proxy Workbench</title></head>
<body><main><h1>Telegram SOCKS5</h1>
<p>Keep this file private. Scan one code or open its link on your device.</p>
<p>Workbench did not test Telegram connectivity or calls. Links have no automatic expiry.
Recheck the address before using an old link.</p>
{sections}</main><script>{script}</script></body></html>
""".encode('utf-8')


def export(source, output, *, confirmed=False, batch=False):
    """Publish exactly one new private HTML document after explicit consent."""
    if confirmed is not True:
        raise ProfileError('confirmation_required')
    if type(batch) is not bool:
        raise ProfileError('invalid_arguments')
    stamp, raw = _snapshot(source)
    results = _measurements(raw, batch)
    _require_fresh(results)
    try:
        target = local_path(output)
        if target.suffix.lower() != '.html':
            raise ProfileError('html_required')
        parent = target.parent.lstat()
        content = _page(results)
        if _snapshot(source, 'source_changed') != (stamp, raw):
            raise ProfileError('source_changed')
        _require_fresh(results)
        publish_private_file(target, content, expected_parent=parent)
    except ProfileError:
        raise
    except FileExistsError:
        raise ProfileError('output_exists') from None
    except (OSError, ValueError, TypeError, NotImplementedError):
        raise ProfileError('write_failed') from None
    status = dict(written=True, format='html', telegram_tested=False)
    if batch:
        status['count'] = len(results)
    return status


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ProfileError('invalid_arguments')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog='proxy-workbench telegram-profile', description=__doc__, allow_abbrev=False)
    parser.add_argument('--file', required=True, action='append', metavar='PATH', help='Fresh JSON file')
    parser.add_argument('--output', required=True, action='append', metavar='PATH', help='New private .html file')
    parser.add_argument('--batch', action='store_true',
                        help=f'Export up to {MAX_BATCH} distinct results in ascending latency order')
    parser.add_argument('--confirm', action='store_true',
                        help='Confirm export of your own addresses that require no credentials')
    return parser


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if len(args.file) != 1 or len(args.output) != 1:
            raise ProfileError('invalid_arguments')
        result = export(args.file[0], args.output[0], confirmed=args.confirm, batch=args.batch)
    except ProfileError as error:
        print(json.dumps(dict(error=str(error))), file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
