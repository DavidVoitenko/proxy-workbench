"""Check one owned HTTPS page using the Desktop Playwright MCP export and local Chrome."""
from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import re
import time

from proxy_workbench.base import branding, route_policy
from proxy_workbench.sites import browser_check
from ..dev import export as developer_export
from . import robots as mcp_robots
from ..monitor.pages import MonitorError
from ..monitor.desktop import DesktopSession
from proxy_workbench.network.corporate.pac import _read_local_bytes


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


@dataclass(frozen=True, repr=False)
class _Meter:
    proxy: str
    revision: str
    limit: int
    left: int
    routed: bool
    ticket: str | None

    def same_session(self, other):
        return (self.proxy == other.proxy and self.revision == other.revision
                and self.limit == other.limit and self.routed == other.routed)


def _meter(desktop, profile, owner, action='playwright-meter', **values):
    reply = desktop._post('/api/developer-export', dict(action=action, access_id=desktop.access_id, **values))
    routed, ticket = reply.get('routed'), reply.get('ticket')
    port = reply.get('port')
    proxy = f'http://127.0.0.1:{port}'
    limit, left = reply.get('limit_bytes'), reply.get('remaining_bytes')
    revision = reply.get('revision')
    if (type(port) is not int or not 1024 <= port <= 65535 or port == desktop.api_port
            or type(limit) is not int or type(left) is not int or not 0 < left <= limit
            or type(routed) is not bool
            or action == 'browser-begin' and (not routed or type(ticket) is not str
                                              or not re.fullmatch('[a-f0-9]{64}', ticket))
            or type(revision) is not str or not re.fullmatch('[a-f0-9]{64}', revision)
            or profile != developer_export._playwright_settings(proxy, [owner])
            or reply.get('content') != json.dumps(profile, indent=2, ensure_ascii=True) + '\n'):
        raise MonitorError('personal_route_changed')
    return _Meter(proxy, revision, limit, left, routed, ticket)


class _Probe:
    """One approved navigation. Each invocation pins its own live device session."""

    def __init__(self, desktop, profile, owner, robots, path, policy):
        self.args = desktop, profile, owner
        self.rules = robots, 'https://' + owner, path
        self.policy = policy
        self.initial = _meter(*self.args)

    def preflight(self):
        if self.policy != _approve(*self.rules):
            raise MonitorError('robots_refused')
        initial = self.initial
        options = dict(action='browser-begin', revision=initial.revision) if initial.routed else {}
        before = _meter(*self.args, **options)
        if not initial.same_session(before) or before.left > initial.left:
            raise MonitorError('personal_route_changed')
        return before

    def report(self, before, status):
        options = (dict(action='browser-finish', revision=before.revision, ticket=before.ticket, status=status)
                   if before.routed else {})
        after = _meter(*self.args, **options)
        if not before.same_session(after) or after.left >= before.left:
            raise MonitorError('measurement_unavailable')
        return dict(ok=200 <= status < 300, http_status=status, limit_bytes=after.limit,
                    remaining_bytes=after.left, measured_bytes=before.left - after.left)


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
    probe = _Probe(desktop, profile, confirm_owner, robots, path, policy)
    proxy = probe.initial.proxy
    if mcp_stdio:
        from . import playwright_stdio as mcp_playwright_stdio
        before, status = mcp_playwright_stdio.navigate(proxy, origin, path, probe.preflight)
    else:
        sync_playwright, error, _ = browser_check._load_playwright()
        try:
            with sync_playwright() as pw, closing(browser_check._launch_browser(pw, 'chrome', 10)) as browser:
                with closing(browser.new_context(
                        proxy={'server': proxy}, service_workers='block', java_script_enabled=False,
                        accept_downloads=False, ignore_https_errors=False,
                        user_agent=branding.REQUEST_PROFILES['workbench']['User-Agent'])) as context:
                    before = probe.preflight()
                    status = _navigate(context, origin + path)
        except error:
            raise MonitorError('browser_failed') from None
    report = probe.report(before, status)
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
