# SPDX-License-Identifier: GPL-3.0-only
"""A walk over every page, every sheet and every dialog in four languages: nothing is cut off and nothing is wider than the window.

One run opens the program once for a language and a width and then goes from page to page the way the program itself does.
`PW_PICTURES` saves a picture of every stop."""
from __future__ import annotations

import os
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest import mock

from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.unblock.servers import test_unblock_ui as ui


PAGES = 'unblock scan results gateway mobile sources tools pools keys help'.split()
SIMPLE = 'scan results gateway sources'.split()                 # The other pages do not exist in the simple view.
NOW = 1790000000
# A long German compound, a wide Russian word, a line from right to left, and Burmese with its high marks.
LANGUAGES = ('ru', 'de', 'ar', 'my')

# What a person cannot read on the page that is open: [what, where, words, how many pixels].
AUDIT = r"""(() => {
  const edge = 1.5, out = [], width = document.documentElement.clientWidth;
  const sheets = [...document.querySelectorAll('dialog[open]')].filter(item => item.checkVisibility());
  const root = sheets.at(-1) || document.body;
  const seen = item => item.checkVisibility({checkOpacity: true, checkVisibilityCSS: true});
  const place = item => {
    const path = [];
    for (let at = item; at && at !== document.body && path.length < 4; at = at.parentElement) {
      if (at.id) { path.unshift('#' + at.id); break; }
      path.unshift(at.tagName.toLowerCase() + [...at.classList].slice(0, 2).map(name => '.' + name).join(''));
    }
    return path.join(' > ');
  };
  const tell = (what, item, words, pixels) => out.push([what, place(item), String(words).trim().replace(/\s+/g, ' ').slice(0, 90), Math.round(pixels)]);

  if (document.documentElement.scrollWidth > width + 1) tell('page wider than the window', document.documentElement, document.title, document.documentElement.scrollWidth - width);
  for (const sheet of sheets) for (const box of [sheet, ...sheet.querySelectorAll('#ob-panel-body')]) {
    if (box.scrollWidth > box.clientWidth + 1 && !/hidden|clip/.test(getComputedStyle(box).overflowX)) tell('sheet wider than itself', box, box.id, box.scrollWidth - box.clientWidth);
  }

  // Words of the page: every line against every edge that cuts.
  const styles = new Map(), style = item => styles.get(item) || styles.set(item, getComputedStyle(item)).get(item);
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  for (let text = walker.nextNode(); text; text = walker.nextNode()) {
    const owner = text.parentElement;
    if (!text.data.trim() || owner.closest('script, style, option, svg, textarea, noscript, .code-editor-gutter') || !seen(owner)) continue;
    range.selectNodeContents(text);
    const lines = [...range.getClientRects()].filter(line => line.width > 1 && line.height > 1);
    if (!lines.length) continue;
    const size = parseFloat(style(owner).fontSize);
    let cut = 0, gone = false, rolls = false;
    for (let box = owner; box && !gone; box = box.parentElement) {
      const css = style(box);
      if (box !== owner && css.display === 'contents' || css.display === 'inline') continue;
      const hides = name => /hidden|clip/.test(css[name]), scrolls = /auto|scroll/;
      if (hides('overflowX') || hides('overflowY') || css.clipPath !== 'none') {
        const frame = box.getBoundingClientRect();
        // A box of one point is a word for screen readers, and a folded box has no room at all.
        if (frame.width <= 2 || frame.height <= 2 || css.clipPath !== 'none') { gone = true; break; }
        for (const line of lines) {
          if (hides('overflowX') && !rolls) cut = Math.max(cut, frame.left - line.left - edge, line.right - frame.right - edge);
          // The marks of a letter may leave its line. A third of the letter may not.
          if (hides('overflowY') && !rolls) cut = Math.max(cut, frame.top - line.top - size * .34, line.bottom - frame.bottom - size * .34);
          if (!rolls && (line.bottom < frame.top || line.top > frame.bottom)) { gone = true; break; }
        }
      }
      if (scrolls.test(css.overflowX) && box !== document.body && box.scrollWidth > box.clientWidth) rolls = true;
      if (scrolls.test(css.overflowY) && box !== document.body && box.scrollHeight > box.clientHeight) rolls = true;
      if (css.position === 'fixed') break;
    }
    if (gone) continue;
    if (!rolls) for (const line of lines) cut = Math.max(cut, -line.left - edge, line.right - width - edge);
    if (cut > 0) tell('cut text', owner, text.data, cut);
  }

  for (const box of root.querySelectorAll('*')) {
    if (!box.firstChild && !/^(SELECT|INPUT)$/.test(box.tagName) || !seen(box)) continue;
    const css = style(box);
    if (css.textOverflow === 'ellipsis' && /hidden|clip/.test(css.overflowX) && box.scrollWidth > box.clientWidth + 1 && box.textContent.trim() && !/^(INPUT|SELECT)$/.test(box.tagName)) {
      tell('cut with dots', box, box.textContent, box.scrollWidth - box.clientWidth);
    }
    if (Number(css.webkitLineClamp) && box.scrollHeight > box.clientHeight + 2) tell('cut after some lines', box, box.textContent, box.scrollHeight - box.clientHeight);
  }

  // A movement that never runs must not keep its words invisible: many people have switched the movements off.
  if (!sheets.length) for (const box of document.querySelectorAll('.page.active *')) {
    if (Number(style(box).opacity) < .05 && box.textContent.trim().length > 2 && box.getBoundingClientRect().height > 8 && box.checkVisibility({checkVisibilityCSS: true}) && !box.closest('[aria-hidden="true"], [inert]')) {
      tell('invisible words', box, box.textContent, box.getBoundingClientRect().height);
    }
  }

  // Fields: the chosen line of a list and the example in an empty field.
  // The words are set once more beside the page: a canvas takes other letters for Burmese than the page does.
  const pen = document.body.appendChild(document.createElement('span'));
  pen.style.cssText = 'position: absolute; visibility: hidden; white-space: pre; width: max-content';
  const wide = (field, words) => {
    const css = style(field);
    for (const name of ['fontFamily', 'fontSize', 'fontWeight', 'fontStyle', 'letterSpacing', 'fontVariantNumeric']) pen.style[name] = css[name];
    pen.textContent = words;
    return pen.getBoundingClientRect().width - (field.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight));
  };
  for (const field of root.querySelectorAll('select, input')) {
    if (!seen(field) || field.clientWidth < 12) continue;
    const list = field.tagName === 'SELECT';
    if (list && (field.multiple || field.size > 1)) continue;
    if (!list && (!field.placeholder || field.value)) continue;
    const words = list ? field.selectedOptions[0]?.textContent.trim() : field.placeholder, over = words ? wide(field, words) : 0;
    if (over > edge) tell(list ? 'cut choice of a list' : 'cut example in a field', field, words, over);
  }
  pen.remove();
  return out;
})()"""

# Names that somebody else gave: an address, a name of a server. They may end with dots, and the whole name is one click away.
NAMES = re.compile(r'(?:\d{1,3}\.){3}\d|https?://|^[\w.-]+\.(?:txt|json|csv|yaml|conf)$')


def furnish(stub):
    """A person who uses much of it: servers, countries, a friend, a pinned site. An empty page shows no faults."""
    nodes = [ui.node(1, name='Amsterdam Fast', country='NL', last=ui.passed(42)), ui.node(2, name='Berlin 1', country='DE', last=ui.passed(68)),
             ui.node(3, name='Helsinki Core', country='FI', last=ui.failed('timeout'))]
    countries = [dict(country=code, count=count, own=0, working=working, latency_ms=ms)
                 for code, count, working, ms in (('NL', 30, 8, 94), ('FI', 18, 5, 38), ('US', 41, 12, 130), ('GB', 9, 2, 88), ('DE', 40, 0, None))]
    peer = dict(peer_id='pr_0123456789abcdef', label='Trip Laptop', preset='single', ports=[dict(protocol='tcp', port=22)], full_tunnel=False, state='active',
                peer_ip='10.66.0.2', created_at=NOW, invite_expires_at=NOW + 900, expires_at=NOW + 86400, claimed_at=NOW + 100, ended_at=None,
                nat=dict(mode='relay_needed'), connected=True, live_connections=1, last_seen=None)
    homepc = dict(enabled=True, running=True, stopped_by_protection=False, host_tunnel_ip='10.66.0.1', listen_port=51820, protection_conflicts=[],
                  counts=dict(pending=0, active=1, revoked=0, expired=0, connected=1), peers=[peer])
    stub.state.update(
        nodes=nodes, capabilities=dict(device=True),
        auto=dict(asked=True, running=False, steps=[], code=None, network=None, installing=False, address_open=False),
        options=dict(allow_public=True, hide_address=False, kill_switch=False, device=False, system_proxy=True, mode='all', country='', shield='one',
                     must_open=['own.example', 'www.youtube.com'], direct_apps=[], tell_lost=False),
        game=dict(enabled=True, active=False, nat=None, ping=None, baseline=None, silent=None, holds=False, unsuitable=[],
                  minecraft=dict(enabled=False, apps=[], servers=[], waits=None, active=False), invite=dict(running=False, peers=[])),
        shield=dict(level='one', now='one', order='auto', pair=None, proving=False, question=None, code=None),
        pins=dict(enabled=True, paused=None, waiting=[], items=[dict(site='www.example.org', server='n1', name='Amsterdam Fast', state='active')]),
        truth=dict(calls='pass', address=None, other_vpn=False, partly=False, sealed=False, faster=None, test_call=None,
                   purpose=dict(purpose='everything', busy=False, matched=None, note=None, numbers=None, faster_auto=False)))
    stub.state['tools']['homepc'] = homepc
    stub.state['tools']['links'] = dict(waiting=None)
    stub.chosen = 'n1'

    def row(name, place, **more):
        return dict(dict(name=name, open=place, promise=False, alone=False, value=None, count=None, back=None, now=None), **more)
    change = dict(back=dict(action='save_options', country=''), now=dict(action='save_options', country='DE'))
    levels = dict(internet=('ok', 'ok'), clock=('ok', 'ok'), network=('ok', 'ordinary'), other_vpn=('ok', 'ok'), lists=('attention', 'stale'), core=('ok', 'ready'),
                  disk_space=('ok', 'ok'), version=('ok', 'ok'))
    health = [dict(item=item, level=level, code=code, action='refresh_lists' if item == 'lists' else '', extra=dict(version='4.8.0') if item == 'version' else {})
              for item, (level, code) in levels.items()]
    stub.replies.update({
        'homepc.status': dict(ok=True, **homepc),
        'nearby.status': dict(ok=True, mode='normal', protected=False),
        'moving.look': dict(ok=True, servers=3, proxies=2, subscriptions=1, proxies_locked=False, left=['results']),
        'usual': dict(ok=True, rows=[row('country', 'countries', value='DE', **change), row('device', 'routes', alone=True, **change), row('silent', 'routes', **change),
                                     row('hide', 'guard', promise=True)]),
        'links.status': dict(ok=True, supported=True, on=False, stale=False, other=['vmess'], reason='', schemes=['vless', 'vmess', 'ss']),
        'sign_in.status': dict(ok=True, state='idle', active=False, asked=[]),
        'health.check': dict(ok=True, rows=health, level='attention', first=health[4], hidden=True, report='Workbench self-check 1\nversion = 4.8.0\n'),
        'countries': dict(ok=True, order='speed', reading=False, due=False, read_at=NOW, read_asks=False, unnamed=4, banned=1, usual=['FR', 'JP'], countries=countries, chosen=''),
        'countries.servers': lambda body: dict(ok=True, country=body['country'], known=48, left=10, can_more=True, banned=1, servers=[
            dict(id=f'n{number}', name=None, own=False, star=number == 1, ok=True, latency_ms=90 * number, at=NOW, checked=True) for number in (1, 2)]),
        'sites.check': lambda body: stub.job('sites.check', lambda: None, dict(through=True, country='NL', checks=[
            dict(site=site, ok=number % 3 != 0, code=None if number % 3 else 'site_country') for number, site in enumerate(body['sites'])])),
    })


class Walk:
    """The program, opened once. Every stop is a name and the words of the audit."""

    def __init__(self, case, lang, width, height=None, theme='dark', picture=None):
        from playwright.sync_api import sync_playwright
        from proxy_workbench.desktop.updates import version_notice
        from proxy_workbench.web.panels import OwnerPanelsMixin
        self.case, self.lang, self.width, self.picture, self.found = case, lang, width, picture, []
        case.addCleanup(case.assertEqual, case.enterContext(offline_network()), [])
        case.enterContext(mock.patch.object(version_notice.VersionNotice, 'start'))
        case.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        now = time.time()
        home = web_support.build_data([web_support.measurement(f'{kind}://192.0.2.{number}:{port}', latency=90 * number, country=country, now=now)
                                       for number, (kind, port, country) in enumerate((('http', 8080, 'DE'), ('socks5', 1080, 'NL'), ('https', 3128, 'US')), 1)],
                                      now=now, case=case)
        self.server = web_support.ServerFixture(home)
        case.addCleanup(self.server.close)
        self.url, self.stub = f'http://127.0.0.1:{self.server.server.server_port}/', ui.Stub()
        furnish(self.stub)
        chrome = case.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        case.addCleanup(chrome.close)
        self.context = chrome.new_context(locale=lang, service_workers='block', reduced_motion='reduce', color_scheme=theme,
                                          viewport=dict(width=width, height=height or (900 if width > 500 else 844)))
        case.addCleanup(self.context.close)
        self.context.route('**/*', lambda route: ui.Desktop.route(self, route))
        self.page, self.errors = self.context.new_page(), []
        self.page.set_default_timeout(40000)
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))
        self.page.add_init_script(f"""try {{ localStorage.setItem('proxy-workbench-lang', '{lang}'); localStorage.setItem('proxy-workbench-theme', '{theme}'); }} catch {{}}""")

    def until(self, condition, limit=40):
        end = time.monotonic() + limit
        while not self.page.evaluate(condition):
            if time.monotonic() > end:
                raise AssertionError('never came: ' + condition)
            self.page.wait_for_timeout(50)

    def stop(self, name, full=False):
        """One place where a person stands. Short movements are over before the look."""
        self.page.wait_for_timeout(180)
        if self.picture:
            self.picture(self, name, full)
        for what, where, words, pixels in self.page.evaluate(AUDIT):
            if not NAMES.search(words):
                self.found.append(f'{name}: {what}, {pixels} px, {where}: {words}')

    def start(self, advanced, place='#unblock'):
        self.page.goto('about:blank')
        self.page.goto(self.url)
        self.page.evaluate("mode => localStorage.setItem('proxy-workbench-advanced-v1', mode)", 'yes' if advanced else 'no')
        self.page.goto('about:blank')
        self.page.goto(self.url + place)
        self.until(f"document.documentElement.lang === '{self.lang}'")
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
        self.page.wait_for_timeout(400)

    def first_run(self):
        """The question of the first start. This person has results already, so the page would not ask by itself."""
        self.start(False)
        self.page.evaluate("document.querySelector('#first-run').hidden = false")
        self.stop('first-run')

    def tabs(self, names, prefix, unfold=False):
        for name in names:
            self.page.evaluate(f"showTab('{name}')")
            self.page.wait_for_timeout(250)
            if unfold:
                self.page.evaluate(f"for (const fold of document.querySelectorAll('#page-{name} details:not(#ob-panel *)')) fold.open = true")
            self.stop(prefix + name, full=True)

    def sheets(self):
        return self.page.evaluate("""[...document.querySelectorAll('#ob-panel-body > *')].filter(item => item.id && !item.hidden).map(item => item.id.slice(3))""")

    def go(self, place, unfold=True):
        """The same road as the button Back of the browser takes."""
        self.page.evaluate("""place => { const at = new URL(location.href); place ? at.searchParams.set('ob', place) : at.searchParams.delete('ob');
            at.hash = '#unblock'; history.pushState(null, '', at); dispatchEvent(new PopStateEvent('popstate')); }""", place)
        if unfold:
            self.page.evaluate("for (const fold of document.querySelectorAll('#ob-panel-body > [open] details, #ob-experts')) if (!fold.closest('[hidden]')) fold.open = true")

    def internet(self):
        self.go('ways')
        self.stop('ob-ways', full=True)
        for name in self.sheets():
            self.go('country/NL' if name == 'country' else name)
            if name == 'health':
                self.page.locator('#ob-health-run').click()
                self.page.locator('#ob-health-first').wait_for()
            if name == 'site-doctor':
                self.page.locator('#ob-sd-opens-run').click()
                self.page.locator('#ob-sd-opens-list li').first.wait_for()
            self.stop('ob-' + name, full=True)
        self.go('')

    def moments(self):
        """What stands on the first page and in a sheet only for some minutes: a pause, an offer, an answer, a closed program."""
        state, replies, soon = self.stub.state, self.stub.replies, int(time.time()) + 900
        tray = dict(ok=True, supported=True, enabled=False, override=False, status='off', autostart=True, watch=False, login_supported=True, gateway=False)
        self.context.route(self.url + 'api/tray-settings', lambda route: route.fulfill(json=tray))
        call = dict(loss_pct=3.2, delay_ms=82.4, jitter_ms=7.1, spread_ms=20, bytes_total=460000, offer_other=True, closed=False, real_call_tried=False, verdict='rough', mode='two_servers')
        friend = dict(id='g1', name='Anna', kind='minecraft_java', ports=[dict(protocol='tcp', port=51234)], expires=soon, over=False, seen=None, connected=False, lines=0, outdated=False, silent=[])
        door = dict(running=True, phase='running', waiting=False, by_hand=False, only_ipv6=False, guests=[friend], connected=0, again=False, stopped_by_protection=False)
        server = dict(name='Server of a friend', address='198.51.100.7:443', kind='vless', transport='tcp', security='tls')

        def reset():
            self.stub.connected()
            state['session'].update(way='key', sites='connection', address_hidden=True, system_proxy=True, system_proxy_wanted=True, device=False, code=None, reason=None)
            state.update(pause=dict(kind=None, until=None, can=True, asks=False), previous=None, desktop_way=None, ended=None)
            state['auto'].update(code=None)
            state['truth'].update(faster=None, test_call=None)
            state['truth']['purpose'].update(purpose='everything', matched=None, note=None, numbers=None)
            state['game'].update(silent=None, active=False)

        def see(name, place='', press='', wait=''):
            self.page.goto('about:blank')
            self.page.goto(self.url + (f'?ob={place}' if place else '') + '#unblock')
            self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
            self.page.wait_for_timeout(300)
            if press:
                self.page.locator(press).first.click()
            if wait:
                self.page.locator(wait).first.wait_for()
            self.stop('moment-' + name, full=True)
            reset()

        reset()
        state['pause'] = dict(kind='off', until=soon, can=True, asks=True)
        see('pause', 'pause', '#ob-pause-times [data-minutes="5"]', '#ob-pause-ask')
        state['session'].update(phase='paused', sites='direct', way=None, address_hidden=None)
        state['pause'] = dict(kind='pause', until=soon, can=True, asks=False)
        see('paused')
        state.update(previous=dict(own=False, name=None, country='GB'), desktop_way=dict(firefox=True, chrome=False, window='Google Chrome'))
        state['game'].update(enabled=True, active=True, silent=dict(name='Helsinki Core', waiting=False))
        see('silent')
        state['truth'].update(faster=dict(id='n2', name='Berlin 1', current_kbps=900, spare_kbps=12400))
        state['truth']['purpose'].update(purpose='calls', matched=True, numbers=dict(udp_ms=48, spread_ms=9, loss_pct=4))
        see('faster')
        state['truth'].update(test_call=call)
        replies['calls.check'] = lambda body: self.stub.job('calls.check', lambda: None, result=dict(ok=False, changed=False, needs_device=True, suggested=dict(id='n2', name='Berlin 1', udp_ms=30), apps=[
            dict(app='telegram', name='Telegram', ok=False, code='udp_blocked', udp_ms=None), dict(app='zoom', name='Zoom', ok=True, code=None, udp_ms=42)]))
        see('calls', 'check', '#ob-call-apps-run', '#ob-call-apps-list li')
        state['session'].update(running=False, phase='stopped', current=None, way=None, sites='direct', address_hidden=False, since=None)
        state['ended'] = dict(seconds=4320, bytes=340_000_000, country='NL', at=int(time.time()))
        see('ended')
        state['session'].update(running=False, phase='stopped', current=None, way=None, sites='direct', code='nothing_worked', reason='sign_in_first', since=None)
        state['auto'].update(code='nothing_worked')
        see('sign-in')
        replies['check.break'] = dict(ok=True, status='leaked', fixes=['device'], browser=True, channels=dict(ipv4='leaked', ipv6='unavailable', dns='leaked'), restored=False)
        see('break', 'break', '#ob-break-run', '#ob-break-state')
        replies['sites.slow'] = lambda body: self.stub.job('sites.slow', lambda: None, dict(other_ms=90, peers=1, bytes=2048, code='site', status=200, site_ms=1900, reference_ms=80))
        see('site', 'site-doctor', '#ob-sd-chips button', '#ob-sd-answer')
        replies['link.preview'] = dict(ok=True, confirm='c' * 24, count=1, servers=[server], skipped=0)
        state['tools']['links'] = dict(waiting=dict(kind='vless', at=int(time.time())))
        see('link', 'open-link')
        state['tools']['links'] = dict(waiting=None)
        state['tools']['homepc'] = dict(state['tools']['homepc'], door=door, visit=dict(running=False, again=False, stopped_by_protection=False))
        replies['homepc.status'] = dict(ok=True, **state['tools']['homepc'])
        see('door', 'homepc')
        # The program is gone: three questions stay without an answer.
        self.context.route(self.url + '**', lambda route: route.abort())
        self.page.evaluate("for (let n = 0; n < 3; n++) fetch('/api/state').catch(() => {}); document.dispatchEvent(new Event('visibilitychange'))")
        self.page.locator('dialog.gone').wait_for()
        self.page.evaluate("for (const fold of document.querySelectorAll('dialog.gone details')) fold.open = true")
        self.stop('moment-closed')

    def dialogs(self):
        self.page.keyboard.press('Control+k')
        self.page.locator('#tool-finder[open]').wait_for()
        self.stop('tool-finder')
        self.page.keyboard.press('Escape')
        for name in self.page.evaluate("[...document.querySelectorAll('dialog[id]:not([open])')].map(item => item.id)"):
            if name in ('ob-panel', 'ob-find', 'tool-finder'):
                continue
            self.page.evaluate("name => document.getElementById(name).showModal()", name)
            self.stop('dialog-' + name)
            self.page.evaluate("name => document.getElementById(name).close()", name)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class EveryPageFits(unittest.TestCase):
    maxDiff = None

    def walk(self, lang, width, advanced):
        folder = os.environ.get('PW_PICTURES')

        def picture(walk, name, full):
            walk.page.screenshot(path=str(Path(folder) / f'{lang}_{width}_{"all" if advanced else "simple"}_{name}.png'), full_page=full)
        if not advanced:
            self.enterContext(web_support.folded())         # The simple pages as they open.
        walk = Walk(self, lang, width, picture=picture if folder else None)
        if advanced:                                        # Every folded part stands open here.
            walk.start(True)
            walk.tabs(PAGES, 'page-', unfold=True)
            walk.dialogs()
        else:
            walk.first_run()
            walk.start(False)
            walk.stop('home')
            walk.stub.connected()
            walk.start(False)
            walk.stop('home-connected')
            walk.tabs(SIMPLE, 'simple-')
            walk.page.evaluate("showTab('unblock')")
            walk.internet()
            walk.moments()
        self.assertEqual(walk.errors, [])
        self.assertEqual(walk.found, [])


def add(lang, width, advanced):
    def test(self):
        self.walk(lang, width, advanced)
    test.__name__ = f'test_{lang}_{width}_{"all_pages" if advanced else "internet"}'
    setattr(EveryPageFits, test.__name__, test)


for _lang in LANGUAGES:
    for _width in (390, 1280):
        for _advanced in (False, True):
            add(_lang, _width, _advanced)


if __name__ == '__main__':
    unittest.main()
