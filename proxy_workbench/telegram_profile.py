"""Export one owner's Fresh SOCKS5 measurement as a private offline Telegram setup page."""
from __future__ import annotations

import argparse
import base64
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
from .vpn_conflicts import read_export


class ProfileError(ValueError):
    """Fixed codes only. No path, proxy URL or input fragment."""


def _measurement(source):
    try:
        raw = read_export(local_path(source))
        rows = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if type(rows) is not list or len(rows) != 1:
            raise ProfileError('one_result_required')
        # The Fresh projection rejects unsafe URIs and invalid timestamps.
        # Require that it neither repairs a field nor omits extra metadata.
        if json.loads(exportsvc.render_current_results(rows, 'json')) != rows:
            raise ProfileError('invalid_result')
        row = rows[0]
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
        return endpoint, checked, deadline
    except ProfileError:
        raise
    except (OSError, ValueError, TypeError, RecursionError, personal.PersonalError):
        raise ProfileError('invalid_result') from None


def qr_script(anchor):
    if anchor not in ('telegram', 'whatsapp'):
        raise ProfileError('invalid_target')
    try:
        app = files('proxy_workbench').joinpath('ui', 'app.js').read_text(encoding='utf-8')
        start = app.index('function makeQR(')
        encoder = app[start:app.index('\n}', start) + 2]
    except (OSError, ValueError):
        raise ProfileError('qr_unavailable') from None
    # The script is identical for every profile. Only the escaped anchor
    # contains input data. Opening the page never launches Telegram.
    script = encoder + """
const link = document.getElementById('pwb-target').getAttribute('href');
const svg = makeQR(link);
if (svg) document.getElementById('qr').innerHTML = svg;
""".replace("pwb-target", anchor)
    digest = base64.b64encode(hashlib.sha256(script.encode('utf-8')).digest()).decode('ascii')
    return script, digest


def _page(endpoint):
    link = 'tg://socks?' + urlencode(dict(server=endpoint.host, port=endpoint.port))
    # Workbench makeQR uses byte mode, level M, up to version 10 (213 bytes).
    if len(link.encode('ascii')) > 213:
        raise ProfileError('qr_too_long')
    script, digest = qr_script('telegram')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<title>Telegram SOCKS5 · Proxy Workbench</title></head>
<body><main><h1>Telegram SOCKS5</h1>
<p>Keep this file private. Scan the code or open the link on your device.</p>
<div id="qr">Enable JavaScript to display the QR code.</div>
<p><a id="telegram" rel="noreferrer" href="{escape(link, quote=True)}">Open in Telegram</a></p>
<p>The saved Workbench check does not verify Telegram connectivity or calls.</p>
</main><script>{script}</script></body></html>
""".encode('utf-8')


def export(source, output, *, confirmed=False):
    """Publish exactly one new private HTML document after explicit consent."""
    if confirmed is not True:
        raise ProfileError('confirmation_required')
    endpoint, checked, deadline = _measurement(source)
    if not checked <= time.time() < deadline:
        raise ProfileError('stale_result')
    try:
        target = local_path(output)
        if target.suffix.lower() != '.html':
            raise ProfileError('html_required')
        parent = target.parent.lstat()
        content = _page(endpoint)
        if not checked <= time.time() < deadline:
            raise ProfileError('stale_result')
        publish_private_file(target, content, expected_parent=parent)
    except ProfileError:
        raise
    except FileExistsError:
        raise ProfileError('output_exists') from None
    except (OSError, ValueError, TypeError, NotImplementedError):
        raise ProfileError('write_failed') from None
    return dict(written=True, format='html', telegram_tested=False)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ProfileError('invalid_arguments')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog='proxy-workbench telegram-profile', description=__doc__, allow_abbrev=False)
    parser.add_argument('--file', required=True, action='append', metavar='PATH', help='One Fresh JSON result')
    parser.add_argument('--output', required=True, action='append', metavar='PATH', help='New private .html file')
    parser.add_argument('--confirm', action='store_true', help='Confirm ownership and export of the private address')
    return parser


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if len(args.file) != 1 or len(args.output) != 1:
            raise ProfileError('invalid_arguments')
        result = export(args.file[0], args.output[0], confirmed=args.confirm)
    except ProfileError as error:
        print(json.dumps(dict(error=str(error))), file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
