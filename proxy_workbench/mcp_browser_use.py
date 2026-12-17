"""Check one HTTPS status through the Desktop Browser Use export, without an LLM."""
from __future__ import annotations

import argparse
import json
import os
import re
import selectors
import signal
import subprocess
import tempfile
from contextlib import suppress
from pathlib import Path

from . import branding, browser_check, developer_export, mcp_playwright
from .change_monitor import MonitorError
from .change_monitor_desktop import DesktopSession

VERSION = '0.11.9'


def _chrome():
    for path in ('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
                 '/opt/google/chrome/chrome', '/usr/bin/google-chrome'):
        if Path(path).is_file() and os.access(path, os.X_OK):
            return path
    raise MonitorError('browser_missing')


def _probe(client_python, profile, url, preflight):
    if os.name != 'posix' or not Path(client_python).is_absolute():
        raise MonitorError('browser_use_unavailable')
    script = Path(__file__).with_name('mcp_browser_use_client.py')
    request = {'profile': profile, 'url': url, 'chrome': _chrome(), 'version': VERSION,
               'user_agent': branding.REQUEST_PROFILES['workbench']['User-Agent']}
    # Do not let the SDK read the host's environment, working directory or stdin.
    with tempfile.TemporaryDirectory(prefix='pwb-bu-', dir='/tmp') as tmp:
        env = {'HOME': tmp, 'TMPDIR': tmp, 'PATH': '/usr/bin:/bin', 'LANG': 'en_US.UTF-8',
               'ANONYMIZED_TELEMETRY': 'false', 'BROWSER_USE_CLOUD_SYNC': 'false',
               'BROWSER_USE_SETUP_LOGGING': 'false', 'BROWSER_USE_VERSION_CHECK': 'false',
               'BROWSER_USE_DISABLE_EXTENSIONS': 'true', 'PYTHON_DOTENV_DISABLED': '1'}
        with subprocess.Popen([client_python, '-I', '-B', script], start_new_session=True,
                              cwd=tmp, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as child:
            try:
                child.stdin.write(json.dumps(request).encode() + b'\n')
                child.stdin.flush()
                with selectors.DefaultSelector() as selector:
                    selector.register(child.stdout, selectors.EVENT_READ)
                    if not selector.select(25):
                        raise MonitorError('browser_use_timeout')
                ready = child.stdout.read(1)
                if ready == b'V':
                    raise MonitorError('browser_use_version_refused')
                if ready != b'R':
                    raise MonitorError('browser_use_unavailable')
                # Recheck before page.goto, even before a speculative TLS handshake.
                before = preflight()
                answer, _ = child.communicate(b'go\n', timeout=20)
            finally:
                if child.returncode is None:
                    with suppress(ProcessLookupError):
                        os.killpg(child.pid, signal.SIGKILL)
    if child.returncode or not re.fullmatch(rb'[2-5][0-9]{2}', answer):
        raise MonitorError('navigation_blocked')
    return before, int(answer)


def check(desktop, *, config, confirm_owner, path, robots, client_python):
    if browser_check.normalize_domain(confirm_owner) != confirm_owner:
        raise MonitorError('invalid_domain')
    origin = 'https://' + confirm_owner
    policy = mcp_playwright._approve(robots, origin, path)
    try:
        profile = mcp_playwright._read(config, 2048)
    except (OSError, ValueError, RecursionError):
        raise MonitorError('invalid_profile') from None
    if not isinstance(profile, dict) or not isinstance(profile.get('proxy'), dict):
        raise MonitorError('invalid_profile')
    proxy = profile['proxy'].get('server')
    if (not isinstance(proxy, str)
            or profile != {'proxy': {'server': proxy}, 'allowed_domains': [confirm_owner]}):
        raise MonitorError('personal_route_changed')
    # Both Desktop formats are projections of the same single-host grant.
    # The existing meter operation also binds access ID and live session revision.
    projection = developer_export._playwright_settings(proxy, [confirm_owner])

    def meter():
        return mcp_playwright._meter(desktop, projection, confirm_owner)

    initial = meter()

    def preflight():
        if policy != mcp_playwright._approve(robots, origin, path):
            raise MonitorError('robots_refused')
        current = meter()
        if current[:3] != initial[:3] or current[3] > initial[3]:
            raise MonitorError('personal_route_changed')
        return current

    try:
        before, status = _probe(client_python, profile, origin + path, preflight)
    except subprocess.TimeoutExpired:
        raise MonitorError('browser_use_timeout') from None
    except (OSError, subprocess.SubprocessError):
        raise MonitorError('browser_use_unavailable') from None
    after = meter()
    if after[:3] != before[:3] or after[3] >= before[3]:
        raise MonitorError('measurement_unavailable')
    return {'ok': 200 <= status < 300, 'browser_use': VERSION, 'http_status': status, 'limit_bytes': after[2],
            'remaining_bytes': after[3], 'measured_bytes': before[3] - after[3]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     epilog='Pipe the trusted Desktop owner session JSON on stdin '
                                            '(api_port, api_token, access_id).')
    parser.add_argument('--config', required=True, help='absolute path to the Browser Use export')
    parser.add_argument('--confirm-owner', required=True, help='one exact owned DNS name')
    parser.add_argument('--path', required=True, help='literal approved path beginning with /')
    parser.add_argument('--robots', required=True, help='absolute path to reviewed local rules JSON')
    parser.add_argument('--client-python', required=True,
                        help=f'absolute path to trusted local Python with browser-use {VERSION}')
    args = parser.parse_args(argv)
    try:
        report = check(DesktopSession.from_stdin(), **vars(args))
    except (MonitorError, browser_check.BrowserCheckError) as exc:
        report = {'ok': False, 'error': str(exc)}
    print(json.dumps(report))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
