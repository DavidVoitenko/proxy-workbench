import sys, time, tempfile
from pathlib import Path
from unittest import mock
from playwright.sync_api import sync_playwright
from proxy_workbench.web.panels import OwnerPanelsMixin
from tests.support import web_support
from tests.unblock.servers.test_unblock_ui import Stub, node, passed
out = Path(sys.argv[1]); out.mkdir(exist_ok=True)
runs = [r.split(':') for r in sys.argv[2].split(',')]        # lang:theme:size
only = set(sys.argv[3].split(',')) if len(sys.argv) > 3 else None
SIZE = dict(wide=(1280, 900), narrow=(390, 844))
with mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True), tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
    server = web_support.ServerFixture(Path(folder)); url = f'http://127.0.0.1:{server.server.server_port}/'
    stub = Stub(); tray = dict(ok=True, supported=True, enabled=False, override=False, status='off', autostart=False, watch=False, login_supported=True, gateway=False)
    def fresh():
        stub.state.update(auto=dict(asked=True, running=False, steps=[], code=None), nodes=[node(1, name='One', country='DE', country_checked=True, last=passed(40)), node(2, name='Two', country='NL', country_checked=True, last=passed(60))],
            options=dict(mode='all', strategy='auto', domains=[], direct_domains=[], chain=[], system_proxy=True, allow_public=True, hide_address=False, device=False, shield='one', country=''),
            pause=dict(kind=None, until=None, can=True, asks=False, shared=False), previous=None, recent=['DE', 'NL'], capabilities=dict(device=True), truth=dict(sealed=False), game=dict(silent=None)); stub.state['tools'].pop('wifi', None)
        stub.state['session'] = dict(running=True, phase='connected', way='key', mode='all', strategy='auto', sites='connection', device=False, system_proxy=True, address_hidden=True, since=int(time.time()) - 120, port=17890, current=dict(id='n1', name='One', latency_ms=40, source='personal', tool=None), up=1, down=2)
    def route(r):
        if not r.request.url.startswith(url): return r.abort()
        if r.request.url == url + 'api/unblock': return r.fulfill(json=stub.handle(r.request.post_data_json))
        if r.request.url == url + 'api/tray-settings': return r.fulfill(json=tray)
        return r.continue_()
    fresh(); stub.handle({'action':'state'})
    browser = pw.chromium.launch(headless=True, args=['--disable-gpu'])
    for lang, theme, size in runs:
            w, h = SIZE[size]
            page = browser.new_page(locale=lang, viewport=dict(width=w, height=h), service_workers='block'); page.set_default_timeout(60000)
            page.add_init_script(f"localStorage.setItem('proxy-workbench-theme', '{theme}'); localStorage.setItem('proxy-workbench-lang', '{lang}')")
            page.route('**/*', route); errors = []; page.on('pageerror', lambda e: errors.append(str(e)))
            def shot(label, ob=''):
                if only and label not in only: return
                page.goto('about:blank'); page.goto(url + ob + '#unblock'); page.locator('#ob-connect').wait_for(state='attached'); page.wait_for_function("() => document.querySelector('#ob-hero')?.dataset.lens && !document.querySelector('#ob-home').hidden", timeout=60000); page.wait_for_timeout(3500); page.screenshot(path=str(out / f'{lang}-{theme}-{size}-{label}.png'), full_page=False)
                wide = page.evaluate('document.documentElement.scrollWidth - innerWidth')
                if wide > 0: print('WIDE', lang, theme, size, label, wide)
            fresh(); stub.state['previous'] = dict(id='n2', own=True, name='Two', country='NL', left=90); shot('connected')
            fresh(); stub.state['game']['silent'] = dict(id='n1', name='One', waiting=False, at=1); stub.state['session'].update(phase='blocked', sites='closed', current=None, way=None); stub.state['pause']['can'] = False; shot('silent')
            fresh(); stub.state['pause'] = dict(kind='pause', until=int(time.time()) + 900, can=True, asks=False); stub.state['session'].update(phase='paused', sites='direct', way=None, address_hidden=None); shot('paused')
            shot('pausedsheet', '?ob=pause')
            fresh(); stub.state['pause'].update(kind='off', until=int(time.time()) + 3000); shot('sheet', '?ob=pause')
            fresh(); stub.state['pause'].update(asks=True); shot('ask', '?ob=pause-15')
            fresh(); stub.state['session'] = dict(stub.state['session'], phase='stopped', running=False, current=None, way=None, sites='direct'); stub.state['pause']['can'] = False; shot('empty', '?ob=pause')
            fresh(); stub.state['pause']['can'] = False; stub.state['pause']['shared'] = True; shot('others', '?ob=pause')
            fresh(); stub.state['tools']['wifi'] = dict(running=True); shot('wifi', '?ob=pause')
            fresh(); shot('countries', '?ob=countries')
            print(lang, theme, size, errors, flush=True); page.close()
    browser.close(); server.close()
