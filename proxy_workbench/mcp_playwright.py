"""Check one owned HTTPS page using the Desktop Playwright MCP export and local Chrome."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import time

from . import branding, browser_check, developer_export, mcp_robots, route_policy
from .change_monitor import MonitorError
from .change_monitor_desktop import DesktopSession
from .corporate_pac import _read_local_bytes


def _read(path, limit):
    raw = _read_local_bytes(path, 'profile', limit=limit)
    return json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)


def _approve(robots, origin, path):
    try:
        policy = _read(robots, 128 * 1024)
        if (not 0 <= time.time() - Path(robots).lstat().st_mtime <= 86400
                or type(policy) is not dict or set(policy) != {'origin', 'robots_txt'}
                or policy['origin'] != origin or not mcp_robots._PATH.fullmatch(path)
                or len(path) > 2048 or '//' in path or {'.', '..'}.intersection(path.split('/'))
                or not mcp_robots._permitted(path, mcp_robots._rules(policy['robots_txt']), require_allow=True)):
            raise ValueError
        return policy
    except (OSError, ValueError, RecursionError):
        raise MonitorError('robots_refused') from None


def _meter(desktop, profile, owner):
    reply = desktop._post('/api/developer-export', dict(action='playwright-meter', access_id=desktop.access_id))
    port = reply.get('port')
    proxy = f'http://127.0.0.1:{port}'
    limit, left = reply.get('limit_bytes'), reply.get('remaining_bytes')
    revision = reply.get('revision')
    if (type(port) is not int or not 1024 <= port <= 65535 or port == desktop.api_port
            or type(limit) is not int or type(left) is not int or not 0 < left <= limit
            or type(revision) is not str or not re.fullmatch('[a-f0-9]{64}', revision)
            or profile != developer_export._playwright_settings(proxy, [owner])
            or reply.get('content') != json.dumps(profile, indent=2, ensure_ascii=True) + '\n'):
        raise MonitorError('personal_route_changed')
    return proxy, revision, limit, left


def _navigate(context, url):
    """Gate the request and its response before Chromium can follow a redirect."""
    from playwright.sync_api import Error

    page = context.new_page()
    cdp = context.new_cdp_session(page)
    sent = False
    status = None

    def intercept(event):
        nonlocal sent, status
        request = event['request']
        params = dict(requestId=event['requestId'])
        if event.get('responseErrorReason'):
            # Preserve the network error, including a disappeared proxy.
            cdp.send('Fetch.continueResponse', params)
            return
        if (event.get('resourceType') == 'Document' and request['url'] == url
                and request['method'] == 'GET'):
            if not sent and 'responseStatusCode' not in event:
                sent = True
                cdp.send('Fetch.continueRequest', params)
                return
            if sent and status is None and 'responseStatusCode' in event:
                status = event['responseStatusCode']
                if 200 <= status < 300:
                    cdp.send('Fetch.continueResponse', params)
                    return
        cdp.send('Fetch.failRequest', dict(params, errorReason='BlockedByClient'))

    cdp.on('Fetch.requestPaused', intercept)
    cdp.send('Fetch.enable', {'patterns': [{'urlPattern': '*', 'requestStage': stage}
                                           for stage in ('Request', 'Response')]})
    try:
        response = page.goto(url, wait_until='domcontentloaded', timeout=10000)
    except Error as exc:
        if status is not None and not 200 <= status < 300:
            return status
        raise MonitorError(browser_check._classify_navigation_error(str(exc))) from None
    if not sent or not response or response.status != status or page.url != url:
        raise MonitorError('navigation_blocked')
    return status


def check(desktop, *, config, confirm_owner, path, robots, mcp_stdio=False):
    """Use a trusted owner session. Never execute commands in the exported JSON."""
    if browser_check.normalize_domain(confirm_owner) != confirm_owner:
        raise MonitorError('invalid_domain')
    origin = 'https://' + confirm_owner
    policy = _approve(robots, origin, path)
    try:
        profile = _read(config, 2048)
    except (OSError, ValueError, RecursionError):
        raise MonitorError('invalid_profile') from None
    initial = _meter(desktop, profile, confirm_owner)

    def preflight():
        if policy != _approve(robots, origin, path):
            raise MonitorError('robots_refused')
        before = _meter(desktop, profile, confirm_owner)
        if initial[:3] != before[:3] or before[3] > initial[3]:
            raise MonitorError('personal_route_changed')
        return before

    if mcp_stdio:
        from . import mcp_playwright_stdio
        before, status = mcp_playwright_stdio.navigate(initial[0], origin, path, preflight)
    else:
        sync_playwright, error, _ = browser_check._load_playwright()
        try:
            with sync_playwright() as pw, closing(browser_check._launch_browser(pw, 'chrome', 10)) as browser:
                with closing(browser.new_context(
                        proxy={'server': initial[0]}, service_workers='block', java_script_enabled=False,
                        accept_downloads=False, ignore_https_errors=False,
                        user_agent=branding.REQUEST_PROFILES['workbench']['User-Agent'])) as context:
                    before = preflight()
                    status = _navigate(context, origin + path)
        except error:
            raise MonitorError('browser_failed') from None
    after = _meter(desktop, profile, confirm_owner)
    if after[:3] != before[:3] or after[3] >= before[3]:
        raise MonitorError('measurement_unavailable')
    report = dict(ok=200 <= status < 300, http_status=status, limit_bytes=after[2],
                  remaining_bytes=after[3], measured_bytes=before[3] - after[3])
    if mcp_stdio:
        report.update(transport='stdio', playwright_mcp=mcp_playwright_stdio.VERSION)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     epilog='Pipe the trusted Desktop owner session JSON on stdin '
                                            '(api_port, api_token, access_id).')
    parser.add_argument('--config', required=True, help='absolute path to the Playwright MCP export')
    parser.add_argument('--confirm-owner', required=True, help='one exact owned DNS name')
    parser.add_argument('--path', required=True, help='literal approved path beginning with /')
    parser.add_argument('--robots', required=True, help='absolute path to the reviewed local rules JSON')
    parser.add_argument('--mcp-stdio', action='store_true',
                        help='use the installed @playwright/mcp 0.0.86 over stdio with local Chrome')
    args = parser.parse_args(argv)
    try:
        report = check(DesktopSession.from_stdin(), **vars(args))
    except (MonitorError, browser_check.BrowserCheckError) as exc:
        report = dict(ok=False, error=exc.code if isinstance(exc, browser_check.BrowserCheckError) else str(exc))
    print(json.dumps(report))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
