"""Private Browser Use subprocess. The Desktop session stays in the parent."""
import asyncio
import json
import os
import sys
from importlib.metadata import version


async def _status(browser, proxy, url, pipe):
    from browser_use.actor.page import Page

    # Only this blank context gets the metered port. Chrome startup traffic
    # runs in the default context, whose proxy cannot resolve.
    client = browser.cdp_client
    context = await client.send.Target.createBrowserContext(params={
        'proxyServer': proxy.server, 'proxyBypassList': '<-loopback>', 'disposeOnDetach': True})
    target = await client.send.Target.createTarget(params={
        'url': 'about:blank', 'browserContextId': context['browserContextId']})
    attached = await client.send.Target.attachToTarget(params={'targetId': target['targetId'], 'flatten': True})
    session = attached['sessionId']
    page = Page(browser, target['targetId'], session_id=session)
    events = asyncio.Queue()

    def paused(event, session_id):
        if session_id == session:
            events.put_nowait(event)

    client.register.Fetch.requestPaused(paused)
    await client.send.Emulation.setScriptExecutionDisabled(params={'value': True}, session_id=session)
    await client.send.Fetch.enable(params={'patterns': [{'urlPattern': '*', 'requestStage': 'Request'}]},
                                   session_id=session)
    pipe.write(b'R')
    if sys.stdin.buffer.readline(4) != b'go\n':
        raise ValueError
    async with asyncio.TaskGroup() as group:
        group.create_task(page.goto(url))
        event = await events.get()
        request = event['request']
        if (event['resourceType'] != 'Document' or request['url'] != url or request['method'] != 'GET'
                or 'responseStatusCode' in event or 'responseErrorReason' in event):
            raise ValueError
        request_id = event['requestId']
        await client.send.Fetch.continueRequest(params={'requestId': request_id, 'interceptResponse': True},
                                                session_id=session)
        response = await events.get()
        if (response['requestId'] != request_id or response['request']['url'] != url
                or 'responseErrorReason' in response):
            raise ValueError
        # Even a successful body must never become a page, download or redirect.
        await client.send.Fetch.failRequest(params={'requestId': request_id, 'errorReason': 'BlockedByClient'},
                                            session_id=session)
        return response['responseStatusCode']


async def _run(data, pipe):
    from browser_use.browser.events import BrowserKillEvent
    from browser_use.browser.profile import BrowserProfile, ProxySettings
    from browser_use.browser.session import BrowserSession

    settings = data['profile']
    profile = BrowserProfile(
        proxy=ProxySettings(server='http://per-context'), allowed_domains=settings['allowed_domains'],
        executable_path=data['chrome'], user_data_dir=None, user_agent=data['user_agent'],
        headless=True, chromium_sandbox=True, enable_default_extensions=False, auto_download_pdfs=False,
        use_cloud=False, ignore_default_args=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-quic', '--disable-component-update',
            '--disable-extensions', '--no-first-run', '--no-default-browser-check', '--enable-automation',
            '--force-webrtc-ip-handling-policy=disable_non_proxied_udp',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--proxy-bypass-list=<-loopback>',
        ])
    browser = BrowserSession(browser_profile=profile)
    if '--no-sandbox' in browser.browser_profile.get_args():
        raise ValueError
    try:
        await browser.start()
        async with asyncio.timeout(15):
            return await _status(browser, ProxySettings(**settings['proxy']), data['url'], pipe)
    finally:
        # The disposable profile has no state to save. Close Chrome directly.
        await browser.event_bus.dispatch(BrowserKillEvent())


if __name__ == '__main__':
    # Windows inherits the same empty job environment as Playwright MCP.
    # Set these before the first SDK import, including in the POSIX client.
    os.environ.update(ANONYMIZED_TELEMETRY='false', BROWSER_USE_CLOUD_SYNC='false',
                      BROWSER_USE_SETUP_LOGGING='false', BROWSER_USE_VERSION_CHECK='false',
                      BROWSER_USE_DISABLE_EXTENSIONS='true', PYTHON_DOTENV_DISABLED='1')
    with os.fdopen(os.dup(1), 'wb', buffering=0) as output:
        os.dup2(2, 1)  # Keep SDK logs off the private protocol.
        data = json.loads(sys.stdin.buffer.readline(8192))
        if version('browser-use') != data['version']:
            output.write(b'V')
        else:
            # The SDK's long-running watchers can outlive Chrome. Bound their
            # cancellation in this single-use process after BrowserKillEvent.
            loop = asyncio.new_event_loop()
            try:
                status = loop.run_until_complete(_run(data, output))
            finally:
                pending = asyncio.all_tasks(loop)
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(asyncio.wait(pending, timeout=1))
                loop.close()
            output.write(str(status).encode('ascii'))
