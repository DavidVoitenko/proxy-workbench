"""One fixed Playwright MCP probe. No client command, script or environment from the export."""
from __future__ import annotations

from contextlib import contextmanager, suppress
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import tempfile
import time

from proxy_workbench.base import branding, route_policy
from ..monitor.pages import MonitorError


VERSION = '0.0.86'
_PREFIXES = ('/opt/homebrew', '/usr/local', '/usr')
# This version's initPage runs before browser_tabs(list) returns. Pin the launcher,
# resolution metadata and bundles that implement interception and MCP.
_PINNED = {
    'cli.js': '70dab09ab9a5bc1943fb78e2655f00af7349f9931073833919f19c5d7d786ad6',
    'package.json': '5fbc2c81e0681865bb7b26a9eee9c4c3d243bd3989076cef5c2d176c07670895',
    'node_modules/playwright-core/package.json': 'dfde272f6408969baaf3ca21841902351aca3128b9406f66f6ce71bf657f4466',
    'node_modules/playwright-core/lib/coreBundle.js': 'ca14765f60a3bb3976ccd698f2d5dccf440fcec74c1ca0a1d12f637abea48194',
    'node_modules/playwright-core/lib/utilsBundle.js': 'bcb99695f2c2df02f132ddbc093e205d60f2355577127d24dac20a2e4f50890b',
}


def _verify(package):
    for name, digest in _PINNED.items():
        with (package / name).open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
                raise MonitorError('mcp_version_refused')


def _installed():
    if os.name == 'posix':
        for prefix in map(Path, _PREFIXES):
            package = prefix / 'lib/node_modules/@playwright/mcp'
            if not package.exists():
                continue
            node = (prefix / 'bin/node').resolve(strict=True)
            if node.name != 'node' or not node.is_relative_to(prefix):
                raise MonitorError('mcp_installation_refused')
            for path in [node, *(package / name for name in _PINNED)]:
                info = path.stat()
                if (not path.is_file() or path.resolve(strict=True) != path
                        or info.st_uid not in (0, os.getuid()) or info.st_mode & 0o022):
                    raise MonitorError('mcp_installation_refused')
            _verify(package)
            return node, package / 'cli.js'
    raise MonitorError('mcp_unavailable')


# A dedicated CDP session sees responses before the browser follows redirects.
# Record status outside MCP content so site-controlled text never acts as proof.
_GATE = """
const fs = require('node:fs');
const url = JSON.parse(fs.readFileSync('target.json', 'utf8'));
exports.default = async ({page}) => {
  const cdp = await page.context().newCDPSession(page);
  let sent = false;
  let received = false;
  cdp.on('Fetch.requestPaused', async event => {
    const {requestId, request, resourceType, responseStatusCode: status} = event;
    if (resourceType === 'Document' && request.method === 'GET' &&
        request.url === url && !event.responseErrorReason) {
      if (!sent && status === undefined) {
        sent = true;
        await cdp.send('Fetch.continueRequest', {requestId});
        return;
      }
      if (sent && !received && Number.isInteger(status)) {
        received = true;
        fs.writeFileSync('status', String(status), {flag: 'wx'});
        if (status >= 200 && status < 300) {
          await cdp.send('Fetch.continueResponse', {requestId});
          return;
        }
      }
    }
    await cdp.send('Fetch.failRequest', {requestId, errorReason: 'BlockedByClient'});
  });
  await cdp.send('Fetch.enable', {patterns: [
    {urlPattern: '*', requestStage: 'Request'}, {urlPattern: '*', requestStage: 'Response'}
  ]});
  fs.writeFileSync('ready', '1', {flag: 'wx'});
};
"""


def _settings():
    return dict(browser=dict(
        launchOptions=dict(chromiumSandbox=True, timeout=10000, args=[
            '--disable-background-networking', '--disable-sync', '--disable-quic',
            '--disable-component-update', '--force-webrtc-ip-handling-policy=disable_non_proxied_udp',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
            # Keep MCP from adding its AutomationControlled override.
            '--disable-blink-features=',
        ]),
        contextOptions=dict(javaScriptEnabled=False, serviceWorkers='block', acceptDownloads=False,
                            ignoreHTTPSErrors=False, userAgent=branding.REQUEST_PROFILES['workbench']['User-Agent'])))


def _arguments(root, node, cli, proxy, origin, *, chrome=None):
    settings = _settings()
    if chrome is not None:
        settings['browser']['launchOptions']['executablePath'] = str(chrome)
    (root / 'settings.json').write_text(json.dumps(settings), encoding='utf-8')
    (root / 'gate.cjs').write_text(_GATE, encoding='utf-8')
    return [node, cli, '--isolated', '--proxy-server', proxy, '--allowed-origins', origin,
            '--browser', 'chrome', '--headless', '--no-webmcp', '--snapshot-mode', 'none',
            '--timeout-navigation', '10000', '--config', 'settings.json', '--init-page', 'gate.cjs']


@contextmanager
def _server(root, proxy, origin):
    node, cli = _installed()
    argv = _arguments(root, node, cli, proxy, origin)
    env = dict(HOME=str(root), TMPDIR=str(root), PATH='/usr/bin:/bin', LANG='en_US.UTF-8')
    with subprocess.Popen(argv, cwd=root, env=env, start_new_session=True, bufsize=0,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as child:
        try:
            yield child
        finally:
            child.stdin.close()
            # Closing the input asks the server to tear down its isolated
            # browser. A slow Chrome exit must never trigger a second GET.
            try:
                child.wait(timeout=12)
            except subprocess.TimeoutExpired:
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
                raise MonitorError('mcp_shutdown_timeout') from None
    if child.returncode:
        raise MonitorError('mcp_unavailable')


@contextmanager
def _reader(stream, deadline):
    if os.name == 'nt':
        from .playwright_windows import read_block
        yield lambda: read_block(stream, deadline)
        return
    with selectors.DefaultSelector() as selector:
        selector.register(stream, selectors.EVENT_READ)

        def read():
            if time.monotonic() >= deadline or not selector.select(deadline - time.monotonic()):
                raise MonitorError('mcp_timeout')
            return stream.read(16384)

        yield read


def _exchange(child, deadline, number, method, params):
    if time.monotonic() >= deadline:
        raise MonitorError('mcp_timeout')
    message = dict(jsonrpc='2.0', method=method, params=params)
    if number is not None:
        message['id'] = number
    raw = json.dumps(message).encode() + b'\n'
    if child.stdin.write(raw) != len(raw):
        raise MonitorError('mcp_unavailable')
    if number is None:
        return
    data = bytearray()
    with _reader(child.stdout, deadline) as read:
        total = 0
        while True:
            block = read()
            if not block:
                raise MonitorError('mcp_unavailable')
            data.extend(block)
            total += len(block)
            if total > 65536:
                raise MonitorError('mcp_protocol_error')
            while b'\n' in data:
                line, _, data = data.partition(b'\n')
                reply = json.loads(line, object_pairs_hook=route_policy.unique_fields)
                # The server announces its tools when the isolated browser starts.
                if reply == dict(method='notifications/tools/list_changed', jsonrpc='2.0'):
                    continue
                if (not isinstance(reply, dict) or reply.get('jsonrpc') != '2.0'
                        or type(reply.get('id')) is not int or reply['id'] != number
                        or 'error' in reply or not isinstance(reply.get('result'), dict)):
                    raise MonitorError('mcp_protocol_error')
                result = reply['result']
                if method == 'tools/call' and (not isinstance(result.get('content'), list)
                                               or type(result.get('isError', False)) is not bool):
                    raise MonitorError('mcp_protocol_error')
                return result


def _probe(child, root, url, preflight):
    deadline = time.monotonic() + 35
    protocol = '2025-06-18'
    hello = _exchange(child, deadline, 1, 'initialize', dict(
        protocolVersion=protocol, capabilities={}, clientInfo=dict(name='ProxyWorkbench', version='1')))
    # initialize reports the bundled playwright-core version, not the npm CLI version.
    info = hello.get('serverInfo')
    if (hello.get('protocolVersion') != protocol or not isinstance(info, dict)
            or info.get('name') != 'Playwright' or info.get('version') != '1.66.0-alpha-2026-11-18'):
        raise MonitorError('mcp_version_refused')
    _exchange(child, deadline, None, 'notifications/initialized', {})
    tabs = _exchange(child, deadline, 2, 'tools/call', dict(name='browser_tabs', arguments=dict(action='list')))
    if tabs.get('isError', False) is not False or not (root / 'ready').is_file():
        raise MonitorError('mcp_browser_unavailable')
    before = preflight()
    result = _exchange(child, deadline, 3, 'tools/call', dict(name='browser_navigate', arguments=dict(url=url)))
    status_file = root / 'status'
    if not status_file.is_file():
        raise MonitorError('navigation_blocked')
    status = int(status_file.read_text('ascii'))
    if not 200 <= status <= 599 or status < 300 and result.get('isError', False) is not False:
        raise MonitorError('navigation_blocked')
    return before, status


def navigate(proxy, origin, path, preflight):
    try:
        if os.name == 'nt':
            from . import playwright_windows as mcp_playwright_windows
            return mcp_playwright_windows.navigate(proxy, origin, path, preflight)
        if os.name != 'posix':
            raise MonitorError('mcp_unavailable')
        # Keep the private path short enough for Playwright's local Unix socket.
        with tempfile.TemporaryDirectory(prefix='pwb-mcp-', dir='/tmp') as tmp:
            root = Path(tmp)
            (root / 'target.json').write_text(json.dumps(origin + path), encoding='utf-8')
            with _server(root, proxy, origin) as child:
                return _probe(child, root, origin + path, preflight)
    except MonitorError:
        raise
    except (OSError, subprocess.SubprocessError):
        raise MonitorError('mcp_unavailable') from None
    except (ValueError, RecursionError):
        raise MonitorError('mcp_protocol_error') from None
