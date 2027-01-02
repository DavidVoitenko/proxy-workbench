"""Opt-in desktop audit against a disposable loopback Workbench. See docs/program/accessibility.md."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack, closing
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from tests.support.offline_guard import offline_network


TABS = ('scan', 'results', 'gateway', 'sources', 'internet')
#: The tab Internet is five pictures: the question of the first start, before, connected, the countries, and after a break.
INTERNET = ('first start', 'ready', 'connected', 'countries', 'broken')
LANGUAGES = ('en', 'ru')
THEMES = ('light', 'dark')
BLOCKING = ('critical', 'serious')
AXE_SHA256 = '29348999450cdf2849a8e70b7912fc2da85a849da39c0d0d5394f51d4a9ed95c'


def review(page, tab):
    page.locator(f'[data-tab="{tab}"]').press('Enter')
    page.locator(f'#page-{tab}.active h1').wait_for()
    if tab == 'scan':
        if page.locator('#quick-start').get_attribute('open') is None:
            page.locator('#quick-heading').press('Enter')
        page.locator('#quick-goal').wait_for()
    elif tab == 'results':
        page.locator('#result-table[aria-busy=false] #result-rows [data-row-action=recheck]').first.wait_for()
    elif tab == 'sources':
        page.locator('#catalog [data-source-id]').first.wait_for()
        page.locator('#source-compare-card').wait_for()
    elif tab == 'gateway':
        page.locator('#connect-disconnect').wait_for()
    return settled(page)


def settled(page):
    """Wait for the movements of the page and let axe read all of it."""
    return page.evaluate("""async () => {
        await document.fonts.ready;
        // A replaced transition can become idle while its original finished
        // promise remains pending. Wait for the active transitions from this
        // navigation and fail explicitly if the page never settles.
        const pending = document.getAnimations().filter(
            a => Number.isFinite(a.effect?.getComputedTiming().endTime));
        const deadline = performance.now() + 10000;
        while (pending.some(a => a.playState === 'running' || a.pending)) {
            if (performance.now() > deadline) throw new Error('View transitions did not settle');
            await new Promise(resolve => setTimeout(resolve, 32));
        }
        let timer;
        const report = await Promise.race([
            axe.run(document),
            new Promise((_, reject) => {
                timer = setTimeout(() => reject(new Error('Accessibility analysis timed out')), 90000);
            })
        ]).finally(() => clearTimeout(timer));
        const rules = items => items.map(({id, help, impact, nodes}) => ({
            id, help, impact, nodes:nodes.map(n => ({
                target:n.target, impact:n.impact || impact, reason:n.failureSummary
            }))
        }));
        return {axe:report.testEngine.version, passed:report.passes.length,
                violations:rules(report.violations), incomplete:rules(report.incomplete)};
    }""")


def count_violations(view):
    return Counter(node['impact'] for rule in view['violations'] for node in rule['nodes'])


def failed(report):
    return not report['keyboard'] or any(report['totals'].get(level, 0) for level in BLOCKING)


def internet(page, way, state):
    """Bring the tab Internet into one state after the other, with a made-up connection. See tests/support/spoken_way.py."""
    if state == 'first start':
        page.locator('#first-run h1').wait_for()
    elif state == 'ready':
        page.locator('#first-run-unblock').press('Enter')
        page.locator('#ob-hero:not([data-phase=loading]) #ob-connect').wait_for()
    elif state == 'connected':
        page.locator('#ob-connect').press('Enter')
        page.locator('#ob-hero[data-phase=connected] #ob-place').wait_for()
    elif state == 'countries':
        page.locator('#ob-place').press('Enter')
        page.locator('#ob-panel[open] #ob-countries .ob-line').first.wait_for()
    else:
        page.keyboard.press('Escape')
        way.cut()
        page.locator('#ob-again').wait_for()
    return settled(page)


def audit(args, script):
    from playwright.sync_api import sync_playwright
    from proxy_workbench.desktop.updates import version_notice
    from tests.support import web_support as ws
    from tests.support.spoken_way import Way

    report = dict(views=[], totals=Counter(critical=0, serious=0, moderate=0, minor=0))
    with ExitStack() as stack:
        stack.enter_context(patch.object(version_notice.VersionNotice, 'start'))
        case = unittest.TestCase()
        stack.callback(case.doCleanups)
        home = ws.build_data([ws.measurement('http://192.0.2.1:8000', country='DE'),
                              ws.measurement('socks5://192.0.2.2:8080', country='US')], case=case)
        server = stack.enter_context(closing(ws.ServerFixture(home)))
        server.app.personal._factory = lambda: None
        server.app.personal.schedule.background = False
        url = f'http://127.0.0.1:{server.server.server_port}/'
        pw = stack.enter_context(sync_playwright())
        chrome = stack.enter_context(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-component-update', '--disable-sync',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        report['chrome'] = chrome.version
        def views(url, language, theme, names, look):
            """One page in one language and theme, looked at under each of these names."""
            with closing(chrome.new_context(locale=language, service_workers='block',
                                            viewport={'width': 1400, 'height': 980})) as context:
                errors = []

                def local_only(route):
                    if route.request.url.startswith(url):
                        return route.continue_()
                    errors.append('unexpected browser request')
                    return route.abort()

                context.route('**/*', local_only)
                context.add_init_script(f"localStorage.setItem('proxy-workbench-theme', '{theme}');")
                page = context.new_page()
                page.set_default_timeout(15000)
                page.on('pageerror', lambda error: errors.append(type(error).__name__))
                page.goto(url)
                page.wait_for_selector(f'html[lang="{language}"][data-theme="{theme}"]:not(.theme-anim)')
                page.evaluate(script + '\n;void 0')
                for name in names:
                    view = look(page, name)
                    if not view['passed'] or errors:
                        raise RuntimeError(f'Incomplete audit for {language}/{theme}/{name}: {errors}')
                    view.update(language=language, theme=theme, tab=name)
                    counts = count_violations(view)
                    report['totals'].update(counts)
                    report['views'].append(view)
                    print(language, theme, name, dict(counts), flush=True)
                    for rule in view['violations']:
                        targets = [n['target'] for n in rule['nodes'] if n['impact'] in BLOCKING]
                        if targets:
                            print(' ', rule['id'], len(targets), 'example', targets[0], flush=True)

        for language in args.languages:
            for theme in args.themes:
                if tabs := [tab for tab in args.tabs if tab != 'internet']:
                    views(url, language, theme, tabs, review)
                if 'internet' in args.tabs:
                    with Way(language) as way:
                        views(way.url, language, theme, INTERNET, lambda page, state: internet(page, way, state))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--axe', type=Path, required=True, help='Local axe-core 4.14.1 axe.min.js')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--tabs', choices=TABS, nargs='+', default=TABS)
    parser.add_argument('--languages', choices=LANGUAGES, nargs='+', default=LANGUAGES)
    parser.add_argument('--themes', choices=THEMES, nargs='+', default=THEMES)
    args = parser.parse_args()
    if args.output.resolve() == args.axe.resolve():
        parser.error('Choose a report path separate from the axe-core script')
    script = args.axe.read_bytes()
    if hashlib.sha256(script).hexdigest() != AXE_SHA256:
        parser.error('Wrong SHA-256 for axe-core 4.14.1')
    with offline_network() as guard, patch.dict(os.environ, PROXY_WORKBENCH_TEST_CHROME='1'):
        report = audit(args, script.decode())
        suite = unittest.defaultTestLoader.loadTestsFromName('tests.web.test_web_accessibility')
        result = unittest.TextTestRunner().run(suite)
        guard.collect_children()
        if guard or result.skipped or not result.testsRun:
            raise RuntimeError('Network attempt or missing required keyboard tests')
        report['keyboard'] = result.wasSuccessful()
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Totals', dict(report['totals']), 'keyboard', report['keyboard'])
    return int(failed(report))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print(f'Audit failed: {exc}', file=sys.stderr)
        sys.exit(2)
