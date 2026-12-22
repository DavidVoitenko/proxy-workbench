"""Open internet tab: the shipped page and scripts against a stub of POST /api/unblock."""
import json
import os
from pathlib import Path
import base64
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
import tempfile
import threading
import time
import unittest

from tests import web_support
from tests.offline_guard import offline_network


UI = web_support.ROOT / 'proxy_workbench' / 'ui'
SCRIPT = UI / 'unblock.js'
LANGUAGES = 'en ru uk de es fr pt it pl tr zh ja'.split()
SECRET = 'vless://11111111-2222-3333-4444-555555555555@secret-host.test:443?security=reality#Mine'
SUBSCRIPTION = 'https://provider.test/sub/very-secret-token'
INVITE = 'vless://invite-secret@home.test:8443#Home'
QR = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 29 29"><path fill="#fff" d="M0 0h29v29H0z"/>'
      '<path d="M2 2h7v7H2zM20 2h7v7h-7zM2 20h7v7H2zM12 4h3v5h-3zM12 13h9v3h-9zM21 20h5v6h-5z"/></svg>')
HOSTILE = '<img src=x onerror="window.pwned=1"> \u202eevil ' + 'long-name-' * 11


def node(number, **changes):
    row = dict(id=f'n{number}', name=f'Server {number}', kind='vless', server=f'192.0.2.{number % 250 + 1}', port=443,
               transport='tcp', security='reality', sni='www.example.org', source='personal', subscription=None,
               enabled=True, last=None)
    return row | changes


def passed(ms):
    return dict(ok=True, latency_ms=ms, code=None, at=1790000000)


EXIT = ('vless://11111111-2222-3333-4444-555555555555@exit.example.org:443?security=reality&pbk='
        + base64.urlsafe_b64encode(bytes(range(32))).decode().rstrip('=')
        + '&sid=0123456789abcdef&fp=chrome&sni=www.example.org&type=tcp&flow=xtls-rprx-vision#Exit')
FINGERPRINT = 'SHA256:abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG'


def quiet_wizard(folder):
    """The real wizard and its real screens. Only the steps that need a network are replaced."""
    from proxy_workbench.unblock import entry_wizard as module

    class Quiet(module.Wizard):
        reading = 'greeted'

        async def _look(self, address=None, names=()):
            seen = tuple(names[:1]) if self.reading == 'greeted' else ()
            return module.Look('computer', True, True, int(time.time()), address, self.reading if address else None, seen, False)

        async def look_at_server(self, user='root', port=22, identity=None):
            key = base64.b64encode(b'\0\0\0\x0bssh-ed25519\0\0\0 ' + bytes(32)).decode()
            access = dict(server=self._facts.address, user=user, identity=self._facts.identity['path'],
                          host_key='ssh-ed25519 ' + key, port=port)
            self._commit(login=dict(access=access, fingerprint=FINGERPRINT, accepted=False), review=None, notice=None)

        async def review(self, fingerprint=None, name=None):
            if not self._facts.login['accepted'] and fingerprint != FINGERPRINT:
                raise module.UnblockError('fingerprint_mismatch')
            self._commit(login=dict(self._facts.login, accepted=True), relay=self._plan(self.exit, 'max.ru').to_dict())
            self._commit(review=dict(changes=[dict(action='create_user', name='pwb'), dict(action='firewall', command='ufw allow 443/tcp')],
                                     warnings=['clock_skew'], confirm='confirm-entry'))

        async def install(self, confirm, *, archive=None, on_progress=None):
            assert confirm == 'confirm-entry'
            self._commit(**dict(module._NOT_INSTALLED, installed=dict(at=1, warnings=[], outside=dict(ok=True))))

        async def _whole(self):
            relay = self.relay
            return module.Look('computer', True, True, int(time.time()), relay.address, 'greeted', (relay.entry.cover,)), dict(delay=180)

    return Quiet(folder)


def failed(code):
    return dict(ok=False, latency_ms=None, code=code, at=1790000000)


class Stub:
    """The contract in memory. A job finishes `steps` state reads after its start."""

    def __init__(self):
        self.calls, self.steps, self.replies = [], 1, {}
        self.in_flight = self.overlap = 0
        self.lock = threading.Lock()
        self.finish = {}
        self.wizard = self.dns = None
        self.public_network = False
        self.state = dict(
            ok=True, core=dict(installed=True, version='v1.19.35', download_bytes=14_200_000),
            session=dict(running=False, phase='stopped', mode='all', strategy='auto', current=None, port=None,
                         system_proxy=True, kill_switch=False, up=0, down=0, since=None),
            nodes=[], subscriptions=[], tools=dict(
                desync=dict(running=False, port=None, strategy=None), telegram=dict(running=False, port=None),
                tor=dict(available=False, running=False, progress=0), sharing=dict(running=False, guests=0, used=0)),
            jobs=[], events=[], options={})

    def actions(self):
        return [call['action'] for call in self.calls if call['action'] != 'state']

    def job(self, action, done, result=None, code=None):
        ident = f'job{len(self.state["jobs"]) + 1}'
        self.state['jobs'].append(dict(id=ident, action=action, done=0, total=self.steps, state='running', code=None, result=None))
        self.finish[ident] = (done, result, code)
        return dict(ok=True, job=ident)

    def tick(self):
        for job in self.state['jobs']:
            if job['state'] == 'running':
                job['done'] += 1
                if job['done'] >= job['total']:
                    effect, result, code = self.finish[job['id']]
                    effect()
                    job.update(state='failed' if code else 'done', code=code, result=result)

    def handle(self, body):
        action = body['action']
        self.calls.append(body)
        if action in self.replies:
            reply = self.replies[action]
            return reply(body) if callable(reply) else reply
        if action == 'state':
            self.tick()
            if self.state['session']['phase'] == 'starting':
                self.connected()
                return json.loads(json.dumps(self.state | dict(session=self.state['session'] | dict(phase='checking'))))
            return self.state
        method = getattr(self, 'do_' + re.sub(r'\W', '_', action), None)
        return (method(body) if method else None) or dict(ok=True)

    def connected(self):
        usable = [row for row in self.state['nodes'] if row['enabled']]
        current = next((row for row in usable if row['id'] == getattr(self, 'chosen', None)), usable[0] if usable else node(0))
        self.state['session'].update(running=True, phase='connected', port=17890, since=time.time() - 300, up=1_200_000,
                                     down=84_000_000, current=dict(id=current['id'], name=current['name'], latency_ms=84))
        self.state['events'].append(dict(at=1790000001, code='connected', name=current['name']))

    def do_add(self, body):
        lines = [line for line in body['text'].splitlines() if line.strip()]
        good = [line for line in lines if '://' in line]
        skipped = [dict(line=body['text'].splitlines().index(line) + 1, code='invalid_link') for line in lines if '://' not in line]
        first = len(self.state['nodes']) + 1
        self.state['nodes'] += [node(first + index, name='Mine') for index in range(len(good))]
        return dict(ok=True, added=len(good), duplicates=0, skipped=skipped)

    def do_subscribe(self, body):
        def done():
            first = len(self.state['nodes']) + 1
            self.state['nodes'] += [node(first + index, subscription='s1') for index in range(3)]
            self.state['subscriptions'] = [dict(id='s1', host='provider.test', count=3, updated=1790000000, error=None,
                                                used=2e9, total=50e9, expires=1900000000)]
        return self.job('subscribe', done, dict(added=3))

    def do_core_install(self, body):
        return self.job('core.install', lambda: self.state['core'].update(installed=True))

    def do_start(self, body):
        self.state['options'] = {key: value for key, value in body.items() if key != 'action'}
        self.state['session'].update(running=True, phase='starting', mode=body['mode'], strategy=body['strategy'],
                                     system_proxy=body['system_proxy'], kill_switch=body['kill_switch'])

    def do_save_options(self, body):
        self.state['options'] = {key: value for key, value in body.items() if key != 'action'}

    def do_stop(self, body):
        self.state['session'].update(running=False, phase='stopped', current=None, port=None)

    def do_select(self, body):
        self.chosen = body['id']
        self.state['session']['selected'] = None if body['id'] == 'auto' else body['id']
        if self.state['session']['running']:
            self.connected()

    def do_remove(self, body):
        self.state['nodes'] = [row for row in self.state['nodes'] if row['id'] not in body.get('ids', ())
                               and (row['subscription'] is None or row['subscription'] != body.get('subscription'))]

    def do_enable(self, body):
        for row in self.state['nodes']:
            if row['id'] in body['ids']:
                row['enabled'] = body['enabled']

    def do_rename(self, body):
        next(row for row in self.state['nodes'] if row['id'] == body['id'])['name'] = body['name']

    def do_test(self, body):
        def done():
            for index, row in enumerate(self.state['nodes']):
                if row['id'] in body.get('ids', [row['id']]):
                    row['last'] = failed('timeout') if index % 3 == 2 else passed(40 + index)
        return self.job('test', done)

    def do_cancel(self, body):
        next(job for job in self.state['jobs'] if job['id'] == body['job']).update(state='cancelled')

    def do_diagnose(self, body):
        return self.job('diagnose', lambda: None, dict(
            code='sni_blocked', confidence=0.4, evidence=[dict(probe='tls_real_name', outcome='reset')],
            advice=[dict(action='desync'), dict(action='use_node'), dict(action='made_up')]))

    def do_desync_find(self, body):
        return self.job('desync.find', lambda: None, dict(strategy='split-2', trials=4))

    def do_desync_start(self, body):
        self.state['tools']['desync'].update(running=True, port=18080, strategy=body['strategy'])

    def do_telegram_start(self, body):
        self.state['tools']['telegram'].update(running=True, port=1443)
        return dict(ok=True, link='tg://proxy?server=127.0.0.1&port=1443&secret=telegram-secret')

    def do_public_collect(self, body):
        def done():
            self.state['nodes'] += [node(900 + index, source='public', name=f'Public {index}') for index in range(2)]
        return self.job('public.collect', done)

    def do_sharing_preview(self, body):
        return dict(ok=True, ports=['8443/tcp'], warnings=['provider_terms', 'carrier_nat'], confirm='confirm-share')

    def do_sharing_start(self, body):
        self.state['tools']['sharing'].update(running=True, guests=1, list=[dict(id='g1', name='Guest 1', used=5e6)])
        return dict(ok=True, invite=INVITE)

    def do_sharing_invite(self, body):
        return dict(ok=True, invite=INVITE)

    def do_sharing_revoke(self, body):
        self.state['tools']['sharing'].update(guests=0, list=[])

    def do_server_host_key(self, body):
        return self.job('server.host_key', lambda: None, dict(host_key='ssh-ed25519 AAAA', fingerprint='SHA256:abc'))

    def do_recover(self, body):
        return self.job('recover', lambda: self.state.update(recovery=False))

    def do_server_preview(self, body):
        return dict(ok=True, changes=['Create the user pwb', 'Open TCP 443'], confirm='confirm-server', fingerprint='SHA256:abc')

    def do_server_install(self, body):
        return self.job('server.install', lambda: self.state['nodes'].append(node(700, name='My server')), dict(nodes=1))

    def do_entry_state(self, body):
        return dict(ok=True, entry=self.wizard.public())

    def do_entry_act(self, body):
        import asyncio
        screen = {}

        def press():
            with ThreadPoolExecutor(1) as pool:         # Playwright already runs a loop in this thread.
                screen.update(pool.submit(asyncio.run, self.wizard.act(body['step'], **body['values'])).result())
        return self.job('entry.act', press, screen)

    def do_entry_use(self, body):
        self.state['nodes'] += [node(800, name='Entry'), node(801, name='Exit')]
        self.state['options'] = dict(mode='except', chain=['n800', 'n801'], direct_domains=['ya.ru'])
        return dict(ok=True, ids=['n800', 'n801'])

    def do_handoff_download(self, body):
        return self.job('handoff.download', lambda: None, dict(path='/tmp/' + body['name'], mirror='github'))

    def do_handoff_create(self, body):
        return dict(ok=True, path='/data/unblock/handoff/workbench-1.pwopen', size=22_000_000, nodes=len(body['ids']), password='maple-river-stone')

    def do_handoff_codes(self, body):
        from proxy_workbench.unblock import handoff, share
        texts = handoff.qr_chunks(os.urandom(700))
        return dict(ok=True, codes=[share.qr_svg(text) for text in texts], texts=texts, password='maple-river-stone')

    def do_handoff_page(self, body):
        if self.public_network and not body.get('accept_public'):
            return dict(ok=False, code='public_network')
        self.state['tools']['page'] = dict(running=True, state='waiting', people=3, used=0, seconds=840)
        return dict(ok=True, address='https://192.168.1.5:41234/', code='482913', url='https://192.168.1.5:41234/?c=1', qr_svg=QR,
                    fingerprint='SHA256:page', warnings=['network_unknown'])

    def do_share_page_stop(self, body):
        self.state['tools'].pop('page', None)

    def do_handoff_open(self, body):
        if body.get('password') != 'maple-river-stone':
            return dict(ok=False, code='wrong_password')
        files = [dict(name='setup.exe', size=20_000_000, sha256='0' * 64, status='unverified', verified=False, version=None)]
        kept = dict(saved=['/data/unblock/received/setup.exe'], added=2) if body.get('keep') else {}
        return dict(ok=True, files=files, nodes=[{}, {}], skipped=0, sealed=True, expired=False, created=1, expires=None, **kept)

    def do_report_choices(self, body):
        from proxy_workbench.unblock import field_report
        return dict(ok=True, **field_report.choices())

    def do_report_preview(self, body):
        from proxy_workbench.unblock import field_report
        tries = [field_report.Attempt('reality_tcp', 9, 10, 210.0, 'a'), field_report.Attempt('hysteria2', 0, 6, None, 'b')]
        found = field_report.build(tries, operator=body['operator'], region=body.get('region'), network=body['network'], whitelist=False)
        return dict(ok=True, **field_report.preview(found), skipped={})

    def do_dns_status(self, body):
        return dict(ok=True, state=self.dns or 'off', method=None, choice=None)

    def do_dns_preview(self, body):
        return dict(ok=True, method='profile', choice=dict(id='quad9', name='Quad9', protocol='doh', addresses=['9.9.9.9']), port=None,
                    admin=False, commands=['open encrypted-dns.mobileconfig'], notes=['confirm_in_settings'], confirm='confirm-dns')

    def do_dns_apply(self, body):
        def done():
            self.dns = 'waiting_for_user'
        return self.job('dns.apply', done, dict(state='waiting_for_user'))

    def do_dns_restore(self, body):
        def done():
            self.dns = 'off'
        return self.job('dns.restore', done, dict(state='off'))

    def do_share_clients(self, body):
        return dict(ok=True, clients=[
            dict(id='happ', name='Happ', platform='ios', install_url='https://apps.apple.com/app/happ', kinds=['vless']),
            dict(id='hiddify', name='Hiddify', platform='android', install_url='javascript:alert(1)', kinds=['vless'])])

    def do_share(self, body):
        return dict(ok=True, format='links', links=[SECRET], deeplink=None, qr_svg=QR, file=None, skipped=[])


class Source(unittest.TestCase):
    def dictionaries(self):
        tool = web_support.ROOT / 'packaging' / 'locale_coverage.py'
        from runpy import run_path
        return {code: values for code, (values, _) in run_path(str(tool))['catalogs'](UI).items()}

    def test_script_parses_and_never_builds_markup_from_data(self):
        if not shutil.which('node'):
            self.skipTest('node is required')
        subprocess.run(['node', '--check', str(SCRIPT)], check=True, capture_output=True, timeout=60)
        source = SCRIPT.read_text(encoding='utf-8')
        for sink in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'localStorage', 'sessionStorage'):
            self.assertNotIn(sink, source)

    def test_every_code_of_the_contract_has_a_message_in_every_language(self):
        findings = ('ok dns_poisoned ip_blocked sni_blocked throttled tls_intercepted block_page quic_blocked '
                    'whitelist_only site_refused site_rate_limited offline unknown').split()
        advice = ('encrypted_dns desync use_node use_tcp_node use_reality cdn_front chain dns_tunnel turn_relay '
                  'change_exit_ip wait_retry_after').split()
        phases = 'stopped starting checking connected reconnecting blocked'.split()
        keys = ([f'why.{code}' for code in findings] + [f'a.{code}' for code in advice] + [f'phase.{code}' for code in phases] +
                [f'routes.{mode}' for mode in ('all', 'blocked', 'except')] +
                [f'strategy.{name}' for name in ('auto', 'fallback', 'balance', 'manual')])
        source = SCRIPT.read_text(encoding='utf-8')
        groups = re.search(r'const groups = \{(.*?)\n  \};', source, re.S)[1]
        names = re.findall(r'^    (\w+): |, (\w+): \'', groups, re.M)
        keys += ['err.' + (first or second) for first, second in names] + ['err.generic', 'err.keyFailed']
        # Text keys used directly by the script and by its page section.
        keys += re.findall(r"label\('([\w.]+[a-zA-Z])'[,)]", source) + re.findall(r"key: '([\w.]+)'", source)
        page = (web_support.ROOT / 'frontend' / 'index' / 'unblock.html').read_text(encoding='utf-8')
        used = set(re.findall(r'data-i18n(?:-[a-z-]+)?="workspace\.unblock\.([\w.]+)"', page))
        everything = self.dictionaries()
        self.assertEqual(set(everything), set(LANGUAGES))
        for code, words in everything.items():
            with self.subTest(language=code):
                missing = [key for key in used | set(keys) if not words.get('workspace.unblock.' + key, '').strip()]
                self.assertEqual(missing, [])
                self.assertTrue(words['nav.unblock'].strip())

    def test_every_button_of_the_entry_wizard_has_words(self):
        module = (web_support.ROOT / 'proxy_workbench' / 'unblock' / 'entry_wizard.py').read_text(encoding='utf-8')
        labels = set(re.findall(r"_button\('(\w+)'", module)) | set(re.findall(r"label='(\w+)'", module))
        labels |= {f'check_by_{name}' for name in ('computer', 'phone', 'friend')}
        needs = {name for line in re.findall(r"_button\('\w+', '\w+'((?:, '\w+')+)", module) for name in re.findall(r"'(\w+)'", line)}
        words = self.dictionaries()['en']
        self.assertGreater(len(labels), 15)
        missing = [f'b.{name}' for name in labels] + [f'f.{name}' for name in needs]
        self.assertEqual([key for key in missing if 'workspace.unblock.entry.' + key not in words], [])
        source = SCRIPT.read_text(encoding='utf-8')
        self.assertEqual([name for name in labels if not re.search(rf'\b{name}\b', source)], [])

    def test_default_view_has_no_internal_terms(self):
        # Technical labels live under `d.` and are shown only inside Details.
        for code, words in self.dictionaries().items():
            for key, text in words.items():
                if key.startswith('workspace.unblock.') and not key.startswith('workspace.unblock.d.'):
                    self.assertNotRegex(text, r'(?i)\b(outbound|sni|url-test|mihomo|clash|dpi|desync|reality|cdn)\b', f'{code} {key}')

    def test_tab_is_registered_like_the_other_main_tabs(self):
        page = (UI / 'index.html').read_text(encoding='utf-8')
        self.assertEqual(page.count('<script src="/unblock.js" defer></script>'), 1)
        self.assertEqual(page.count('data-tab="unblock"'), 1)
        self.assertEqual(page.count('id="page-unblock"'), 1)
        script_ids = set(re.findall(r"\bel\('([\w-]+)'", SCRIPT.read_text(encoding='utf-8')))
        self.assertEqual([name for name in script_ids if f'id="ob-{name}"' not in page], [])
        from proxy_workbench.gui_assets import UI_ASSETS
        self.assertEqual(UI_ASSETS['/unblock.js'][0], SCRIPT)
        self.assertIn('"ui/unblock.js"', (web_support.ROOT / 'pyproject.toml').read_text(encoding='utf-8'))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Desktop(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.stub = Stub()
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        self.context = chrome.new_context(locale='en-US', service_workers='block', viewport=dict(width=1280, height=900))
        self.addCleanup(self.context.close)
        self.context.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
            value: {writeText: async value => { window.fixtureCopy = value; }}});
            const seen = window.fixtureSeen = [];
            new MutationObserver(() => seen.push(document.documentElement.outerHTML))
              .observe(document, {subtree: true, childList: true, attributes: true, characterData: true});""")
        self.context.route('**/*', self.route)
        self.page = self.context.new_page()
        self.page.set_default_timeout(8000)
        failures = []
        self.page.on('pageerror', lambda error: failures.append(str(error)))
        self.page.on('response', lambda reply: failures.append(reply.url) if reply.status >= 400 else None)
        self.addCleanup(self.assertEqual, failures, [])

    def route(self, route):
        request = route.request
        if not request.url.startswith(self.url):
            return route.abort()
        if request.url != self.url + 'api/unblock':
            return route.continue_()
        body = request.post_data_json
        route.fulfill(json=self.stub.handle(body))

    def open(self):
        self.page.goto(self.url + '#unblock')
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")

    def until(self, condition):
        # wait_for_function evaluates strings in the page, which its CSP rightly refuses.
        deadline = time.monotonic() + 8
        while not self.page.evaluate(condition):
            self.assertLess(time.monotonic(), deadline, condition)
            self.page.wait_for_timeout(50)

    def section(self, name):
        """Open a row the way a person does: first the groups around it."""
        area = self.page.locator('#ob-' + name)
        closed = area.evaluate("""node => { const ids = [];
            for (let row = node; row; row = row.parentElement.closest('details')) if (!row.open) ids.unshift(row.id);
            return ids; }""")
        for ident in closed:
            self.page.locator(f'#{ident} > summary').click()
        return area

    def last(self, action):
        return next(call for call in reversed(self.stub.calls) if call['action'] == action)

    def test_first_launch_asks_once_and_the_answer_opens_next_time(self):
        from playwright.sync_api import expect
        self.page.goto(self.url)
        question = self.page.locator('#first-run')
        expect(question.locator('h1')).to_be_focused()
        expect(question.locator('button')).to_have_count(2)
        # Closed without an answer: the lists the application made itself are not somebody's data.
        self.page.goto('about:blank')
        self.page.goto(self.url)
        expect(question.locator('h1')).to_be_focused()
        expect(self.page.locator('#page-scan')).to_be_hidden()
        self.page.keyboard.press('Tab')
        self.page.keyboard.press('Enter')
        expect(question).to_be_hidden()
        expect(self.page.locator('#page-unblock h1')).to_be_focused()
        # The tab belongs to the simple mode and must not switch the advanced one on.
        expect(self.page.locator('#workspace-mode')).to_have_attribute('aria-pressed', 'false')
        expect(self.page.locator('.nav[data-tab=pools]')).to_be_hidden()
        self.page.goto(self.url)
        expect(self.page.locator('#page-unblock')).to_be_visible()
        # Tools for proxy lists do not distract here, and both parts stay in the menu.
        expect(self.page.locator('#start-guide')).to_be_hidden()
        expect(self.page.locator('footer [data-i18n="footer.tagline"]')).to_be_hidden()
        self.page.locator('#start-tab').select_option('scan')
        self.page.locator('.nav[data-tab=scan]').click()
        expect(self.page.locator('#page-scan')).to_be_visible()
        expect(self.page.locator('#start-guide')).to_be_visible()
        self.page.goto(self.url)
        expect(self.page.locator('#page-scan')).to_be_visible()
        expect(question).to_be_hidden()

    def test_an_existing_installation_is_not_asked(self):
        from playwright.sync_api import expect
        # The same sign of earlier work that keeps the advanced tools on screen.
        self.context.add_init_script("localStorage.setItem('proxy-workbench-advanced-v1', 'yes')")
        self.page.goto(self.url)
        expect(self.page.locator('#workspace-mode')).to_be_visible()
        self.page.wait_for_timeout(600)
        expect(self.page.locator('#first-run')).to_be_hidden()
        expect(self.page.locator('#page-scan')).to_be_visible()

    def test_paste_download_connect_and_see_the_result(self):
        from playwright.sync_api import expect
        self.stub.state['core']['installed'] = False
        self.open()
        connect, state = self.page.locator('#ob-connect'), self.page.locator('#ob-state')
        # Without a key there is nothing to connect.
        expect(connect).to_be_hidden()
        add, field = self.page.locator('#ob-add-run'), self.page.locator('#ob-text')
        add.click()
        expect(self.page.locator('#ob-main-message')).to_contain_text('First add a key')
        expect(field).to_be_focused()
        self.assertEqual(self.stub.actions(), [])
        field.fill(SECRET)
        add.click()
        expect(connect).to_have_text('Download and connect (14 MB)')
        expect(connect).to_be_focused()
        expect(state).to_have_text('Not connected')
        self.assertEqual(field.input_value(), '')
        connect.click()
        expect(state).to_have_text('Connected. You can open sites')
        expect(self.page.locator('#ob-note')).to_contain_text('Mine')
        expect(self.page.locator('#ob-note')).to_contain_text('84 ms')
        expect(connect).to_have_text('Disconnect')
        self.assertEqual(self.stub.actions(), ['add', 'core.install', 'start'])
        self.assertIs(self.last('core.install')['confirm'], True)
        start = self.last('start')
        self.assertEqual({key: start[key] for key in ('mode', 'strategy', 'system_proxy', 'allow_public')},
                         dict(mode='all', strategy='auto', system_proxy=True, allow_public=False))
        connect.click()
        expect(state).to_have_text('Not connected')
        expect(self.page.locator('#ob-main-message')).to_be_empty()
        # A start that failed later leaves its reason in the session.
        self.stub.state['session']['code'] = 'no_working_nodes'
        self.page.reload()
        expect(self.page.locator('#ob-main-message')).to_contain_text('No key answered')

    def test_five_rows_and_the_choice_without_a_key(self):
        from playwright.sync_api import expect
        self.open()
        rows = self.page.locator('#page-unblock > details')
        expect(rows).to_have_count(5)
        self.assertEqual(rows.evaluate_all('rows => rows.filter(row => row.open).length'), 0)
        self.page.locator('#ob-no-key').click()
        ways = self.page.locator('#ob-free > details')
        self.assertEqual(ways.evaluate_all('rows => rows.map(row => row.id)'),
                         ['ob-desync', 'ob-telegram', 'ob-invite', 'ob-tor', 'ob-public'])
        expect(ways.first).to_be_visible()
        invite = self.section('invite')
        invite.locator('textarea').fill(INVITE)
        invite.get_by_role('button', name='Add').click()
        expect(invite.locator('#ob-invite-message')).to_contain_text('Keys added: 1')
        self.assertEqual(invite.locator('textarea').input_value(), '')
        expect(self.page.locator('#ob-connect')).to_be_visible()

    def test_shared_shell_fits_every_language(self):
        self.page.add_init_script("localStorage.setItem('proxy-workbench-start-guide-v1', '1')")
        self.open()
        self.page.evaluate("document.querySelector('#recent-errors').hidden = false")
        wrong = []
        for code in LANGUAGES:
            self.page.locator('#lang-toggle').click()
            self.page.locator(f'.lang-menu-item[data-code={code}]').click()
            self.until(f'document.documentElement.lang === "{code}"')
            for width in (360, 768, 1024, 1280):
                self.page.set_viewport_size(dict(width=width, height=800))
                self.page.wait_for_timeout(60)
                found = self.page.evaluate("""() => { const wide = document.documentElement.clientWidth, out = [];
                    const all = 'header button, header .local-badge, .brand, aside.sidebar .nav, aside.sidebar .nav > span[data-i18n], footer > *';
                    for (const item of document.querySelectorAll(all)) {
                      const box = item.getBoundingClientRect(), name = item.id || item.dataset.tab || item.className || item.tagName;
                      if (!item.checkVisibility({visibilityProperty: true}) || !box.width) continue;
                      if (box.left < -1 || box.right > wide + 1) out.push('outside ' + name);
                      if (item.scrollWidth > item.clientWidth + 1 && getComputedStyle(item).fontSize !== '0px') out.push('cut ' + name);
                      const x = box.left + box.width / 2, y = box.top + box.height / 2, top = document.elementFromPoint(x, y);
                      if (top && !item.contains(top) && !top.contains(item)) out.push('covered ' + name);
                    }
                    const menu = [...document.querySelectorAll('aside.sidebar .nav')].filter(item => item.checkVisibility());
                    for (let at = 1; at < menu.length; at++) {
                      const gap = menu[at].getBoundingClientRect().top - menu[at - 1].getBoundingClientRect().bottom;
                      if (gap > 16) out.push('gap before ' + menu[at].dataset.tab);
                    }
                    return out; }""")
                wrong += [f'{code} {width}: {item}' for item in found]
        self.assertEqual(wrong, [])

    def test_entry_wizard_shows_one_step_and_asks_before_installing(self):
        from playwright.sync_api import expect
        self.stub.wizard = quiet_wizard(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.stub.state['nodes'] = [node(1)]
        self.open()
        entry = self.section('entry')
        body, press = entry.locator('#ob-entry-body'), lambda name: entry.get_by_role('button', name=name, exact=True).click()
        expect(body.locator('h3')).to_have_text('Check the network')
        expect(body.locator('.button.primary')).to_have_count(1)
        press('Check from this computer')
        expect(body).to_contain_text('Step 2 of 7')
        entry.locator('textarea[name=link]').fill(EXIT)
        press('Continue')
        expect(body.locator('h3')).to_have_text('Whose name is on the server')
        expect(body.locator('h3')).to_be_focused()
        go = entry.get_by_role('button', name='Continue')
        expect(go).to_be_disabled()
        self.assertFalse({'look_at_server', 'review', 'install'} & {call.get('step') for call in self.stub.calls})
        body.get_by_role('checkbox').check()
        go.click()
        expect(body).to_contain_text('That is only a hint')
        entry.locator('input[name=address]').fill('51.250.10.7')
        press('Continue')
        # A published list and a check in this network never look alike.
        expect(body.locator('.ob-hinted')).to_have_count(1)
        expect(body.locator('.ob-proven')).to_contain_text('not checked yet')
        self.stub.wizard.reading = 'silent'
        press('Check from this computer')
        expect(body.locator('.ob-proven .badge.fail')).to_contain_text('no, checked')
        self.stub.wizard.reading = 'greeted'
        press('Check from this computer')
        expect(body.locator('.ob-proven .badge.pass')).to_contain_text('yes, checked')
        press('Start setting up')
        expect(body).to_contain_text(FINGERPRINT)
        press('They are the same')
        expect(body).to_contain_text('Open the port · ufw allow 443/tcp')
        press('Set up the server')
        expect(body).to_contain_text('Step 7 of 7')
        press('Check from this computer')
        expect(body).to_contain_text('Everything works.')
        self.assertNotIn('11111111-2222', self.page.content())
        press('Connect')
        expect(self.page.locator('#ob-state')).to_contain_text('Connected')
        self.assertEqual((self.last('start')['mode'], self.last('start')['chain']), ('except', ['n800', 'n801']))

    def test_handing_over_without_internet(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, last=passed(20)), node(2, last=passed(30))]
        self.open()
        area = self.section('handoff')
        area.get_by_label('Windows').check()
        area.locator('#ob-handoff-file').click()
        result = area.locator('#ob-handoff-result')
        expect(result).to_contain_text('workbench-1.pwopen')
        expect(result).to_contain_text('maple-river-stone')
        self.assertRegex(self.last('handoff.download')['name'], r'^proxy-workbench-[0-9.]+-windows-x64-setup\.exe$')
        self.assertEqual(self.last('handoff.create')['ids'], ['n1', 'n2'])
        area.locator('#ob-handoff-codes').click()
        expect(result).to_contain_text('Code 1 of 3')
        self.assertTrue(result.locator('img').evaluate('image => image.decode().then(() => image.naturalWidth > 0)'))
        result.get_by_role('button', name='Next').click()
        expect(result).to_contain_text('Code 2 of 3')
        area.get_by_label('Windows').uncheck()
        self.stub.public_network = True
        area.locator('#ob-handoff-wifi').click()
        again = area.locator('#ob-handoff-public-run')
        expect(again).to_be_disabled()
        area.locator('#ob-handoff-public-agree').check()
        again.click()
        expect(result).to_contain_text('482913')
        expect(result).to_contain_text('Closes in 14 min')
        result.get_by_role('button', name='Stop sharing').click()
        expect(result).to_be_hidden()
        area.locator('#ob-receive > summary').click()
        area.locator('#ob-receive-path').fill('/tmp/gift.pwopen')
        area.locator('#ob-receive-password').fill('wrong')
        area.get_by_role('button', name='Check the file').click()
        expect(area.locator('#ob-receive-message')).to_contain_text('The password does not fit')
        area.locator('#ob-receive-password').fill('maple-river-stone')
        area.get_by_role('button', name='Check the file').click()
        save = area.get_by_role('button', name='Add the keys and save the files')
        expect(save).to_be_disabled()
        area.get_by_label('Save them anyway').check()
        save.click()
        expect(area.locator('#ob-receive-message')).to_contain_text('Keys added: 2')

    def test_report_is_read_before_it_can_leave(self):
        from playwright.sync_api import expect
        self.open()
        area = self.section('report')
        area.locator('#ob-report-country').select_option('ru')
        area.locator('#ob-report-operator').select_option('ru-mts')
        area.locator('#ob-report-region').select_option('ru-volga')
        link = area.locator('#ob-report-github')
        expect(link).to_be_hidden()
        area.get_by_role('button', name='Show the text').click()
        text = area.locator('#ob-report-text')
        expect(text).to_contain_text('operator = ru-mts')
        expect(text).to_contain_text('reality_tcp = works, fast')
        expect(area).to_contain_text('fewer people could have written this')
        self.assertTrue(link.get_attribute('href').startswith('https://github.com/'))
        area.get_by_label('Kind of internet').select_option('home')
        expect(link).to_be_hidden()
        self.assertIsNone(link.get_attribute('href'))

    def test_encrypted_dns_changes_nothing_before_the_preview_is_confirmed(self):
        from playwright.sync_api import expect
        self.open()
        area = self.section('dns')
        switch = area.get_by_role('switch')
        expect(switch).not_to_be_checked()
        switch.click()
        expect(area.locator('#ob-dns-review')).to_contain_text('Quad9')
        expect(switch).not_to_be_checked()
        self.assertNotIn('dns.apply', self.stub.actions())
        area.get_by_role('button', name='Turn on').click()
        expect(area.locator('#ob-dns-message')).to_contain_text('install it')
        expect(switch).to_be_checked()
        self.assertEqual(self.last('dns.apply')['confirm'], 'confirm-dns')
        switch.click()
        expect(area.locator('#ob-dns-message')).to_contain_text('The previous settings are back')
        expect(switch).not_to_be_checked()

    def test_secrets_never_return_to_the_document(self):
        from playwright.sync_api import expect
        self.open()
        field = self.page.locator('#ob-text')
        field.fill(SECRET + '\n' + SUBSCRIPTION + '\nnot a key')
        self.page.locator('#ob-add-run').click()
        message = self.page.locator('#ob-main-message')
        expect(message).to_contain_text('Lines not recognized: 1')
        message.locator('summary').click()
        expect(message).to_contain_text('3 · invalid_link')
        self.assertEqual(field.input_value(), '')
        self.assertEqual(self.last('subscribe')['url'], SUBSCRIPTION)
        self.assertNotIn(SUBSCRIPTION, self.last('add')['text'])
        phone = self.section('phone')
        phone.locator('#ob-phone-run').click()
        code = phone.locator('#ob-phone-qr')
        expect(code).to_be_visible()
        self.assertTrue(code.get_attribute('src').startswith('data:image/svg+xml'))
        self.assertTrue(code.evaluate('image => image.decode().then(() => image.naturalWidth > 0)'))
        phone.locator('#ob-phone-copy').click()
        self.until('window.fixtureCopy !== undefined')
        self.assertEqual(self.page.evaluate('window.fixtureCopy'), SECRET)
        phone.locator('#ob-phone-app').select_option('hiddify')
        expect(phone.locator('#ob-phone-install')).to_be_hidden()
        self.assertIsNone(code.get_attribute('src'))
        free = self.section('telegram')
        free.locator('#ob-tg-open').click()
        expect(free.locator('#ob-tg-message')).to_contain_text('confirm there')
        helping = self.section('help')
        helping.locator('#ob-help-preview').click()
        start = helping.locator('#ob-help-start')
        expect(start).to_be_disabled()
        helping.locator('#ob-help-agree').check()
        start.click()
        expect(helping.locator('#ob-help-copy')).to_be_visible()
        guest = helping.locator('#ob-help-list li')
        guest.get_by_role('button', name='Copy invitation').click()
        self.until(f"window.fixtureCopy === '{INVITE}'")
        guest.get_by_role('button', name='Turn off').click()
        expect(guest).to_have_count(0)
        self.assertEqual(self.last('sharing.revoke')['guest'], 'g1')
        history = '\n'.join(self.page.evaluate('window.fixtureSeen')) + self.page.content()
        for secret in ('secret-host.test', '11111111-2222', 'very-secret-token', 'telegram-secret', 'invite-secret'):
            self.assertNotIn(secret, history)

    def test_names_from_strangers_are_text_and_500_keys_arrive_in_portions(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name=HOSTILE, last=passed(5))] + [
            node(index, last=passed(20 + index) if index % 2 else failed('refused')) for index in range(2, 501)]
        self.page.set_viewport_size(dict(width=360, height=740))
        self.open()
        area = self.section('keys')
        rows = area.locator('.ob-node')
        expect(rows).to_have_count(50)
        expect(rows.first.locator('.ob-name')).to_have_text(HOSTILE)
        self.assertEqual(rows.first.locator('img').count(), 0)
        self.assertIsNone(self.page.evaluate('window.pwned ?? null'))
        expect(area.locator('#ob-shown')).to_have_text('Shown 50 of 500')
        area.locator('#ob-show-more').click()
        expect(rows).to_have_count(100)
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 360)
        rows.first.locator('details > summary').click()
        expect(rows.first).to_contain_text('192.0.2.2:443')
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 360)
        area.locator('#ob-search').fill('Server 499')
        expect(rows).to_have_count(1)
        area.locator('#ob-search').fill('')
        self.page.once('dialog', lambda dialog: dialog.accept())
        area.locator('#ob-remove-bad').click()
        expect(self.page.locator('#ob-key-count')).to_have_text('250')
        self.assertEqual(len(self.last('remove')['ids']), 250)

    def test_list_keeps_focus_and_open_details_while_results_arrive(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(index) for index in range(1, 7)]
        self.open()
        area = self.section('keys')
        row = area.locator('.ob-node').filter(has_text='Server 2')
        row.locator('details > summary').click()
        self.stub.steps = 2
        area.locator('#ob-test-all').click()
        toggle = row.get_by_role('button', name='Turn off')
        toggle.focus()
        expect(row).to_contain_text('41 ms')
        expect(toggle).to_be_focused()
        expect(row.locator('details')).to_have_attribute('open', '')
        toggle.press('Enter')
        expect(row.get_by_role('button', name='Turn on')).to_be_focused()
        self.assertEqual(self.last('enable'), dict(action='enable', ids=['n2'], enabled=False))
        row.get_by_role('button', name='Rename').click()
        self.page.keyboard.press('ControlOrMeta+A')
        self.page.keyboard.type('Home')
        self.page.keyboard.press('Enter')
        expect(area.locator('.ob-name').filter(has_text='Home')).to_have_count(1)

    def test_reason_and_the_suggested_fix(self):
        from playwright.sync_api import expect
        self.open()
        why = self.section('why')
        why.locator('#ob-host').fill('https://www.blocked.example/page?x=1')
        why.locator('#ob-host').press('Enter')
        result = why.locator('#ob-why-result')
        expect(result).to_contain_text('recognizes this site by its name')
        expect(result).to_contain_text('This is a guess')
        self.assertEqual(self.last('diagnose')['host'], 'www.blocked.example')
        self.assertFalse(result.get_by_text('tls_real_name').is_visible())
        result.get_by_text('Details', exact=True).click()
        expect(result.get_by_text('tls_real_name')).to_be_visible()
        expect(result.locator('.button.primary')).to_have_count(1)
        result.locator('.button.primary').click()
        message = self.page.locator('#ob-desync-message')
        expect(message).to_contain_text('127.0.0.1:18080')
        self.assertEqual(self.last('desync.start')['strategy'], 'split-2')
        # Without any key the same way can serve every program on the computer.
        message.get_by_role('button', name='Use for the whole computer').click()
        self.until("document.querySelector('#ob-hero').dataset.phase === 'connected'")
        start = self.last('start')
        self.assertEqual((start['mode'], start['domains'], start['use_desync'], start['system_proxy']),
                         ('blocked', ['blocked.example'], True, True))

    def test_every_finding_advice_and_unknown_code_is_readable(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1)]
        self.open()
        why, codes = self.section('why'), (
            'ok dns_poisoned ip_blocked sni_blocked throttled tls_intercepted block_page quic_blocked whitelist_only '
            'site_refused site_rate_limited offline brand_new_code').split()
        advice = ('encrypted_dns desync use_node use_tcp_node use_reality cdn_front chain dns_tunnel turn_relay '
                  'change_exit_ip wait_retry_after').split()
        texts = set()
        for index, code in enumerate(codes):
            self.stub.replies['diagnose'] = lambda body, code=code, step=index: self.stub.job(
                'diagnose', lambda: None, dict(code=code, confidence=0.9, evidence=[], advice=[
                    dict(action=advice[step % len(advice)], seconds=90)]))
            why.locator('#ob-host').fill(f'site{index}.example')
            why.locator('#ob-why-run').click()
            expect(why.locator('#ob-why-result h3')).to_have_text(f'site{index}.example')
            text = why.locator('#ob-why-result > .ob-message').inner_text()
            self.assertNotIn('workspace.', why.locator('#ob-why-result').inner_text())
            texts.add(text)
        self.assertEqual(len(texts), len(codes))
        for code in ('zzz_unknown', 'no_working_nodes', 'binary_mismatch'):
            self.stub.replies['start'] = dict(ok=False, code=code)
            self.page.locator('#ob-connect').click()
            message = self.page.locator('#ob-main-message')
            expect(message.locator('dd')).to_have_text(code)
            self.assertFalse(message.locator('dd').is_visible())
            self.assertNotIn(code, message.locator('.ob-message').inner_text())

    def test_public_servers_and_sharing_need_a_visible_risk_and_consent(self):
        from playwright.sync_api import expect
        self.open()
        free = self.section('public')
        run = free.locator('#ob-public-run')
        expect(free.locator('#ob-public-risk')).to_be_visible()
        expect(run).to_be_disabled()
        self.assertNotIn('public.collect', self.stub.actions())
        free.locator('#ob-public-agree').check()
        run.click()
        expect(free.locator('#ob-public-message')).to_contain_text('Servers found: 2')
        self.assertIs(self.last('public.collect')['consent'], True)
        self.assertIs(self.stub.state['options']['allow_public'], True)
        free.locator('#ob-public-agree').uncheck()
        expect(run).to_be_disabled()
        self.until("!document.querySelector('#ob-public').hasAttribute('data-ob-busy')")
        self.assertIs(self.stub.state['options']['allow_public'], False)
        self.page.locator('#ob-connect').click()
        expect(self.page.locator('#ob-main-message')).to_contain_text('Only public servers are left')
        self.assertNotIn('start', self.stub.actions())
        helping = self.section('help')
        expect(helping.locator('#ob-help-risk')).to_be_visible()
        helping.locator('#ob-help-preview').click()
        expect(helping.locator('#ob-help-review')).to_contain_text('8443')
        helping.locator('#ob-help-agree').check()
        helping.locator('#ob-help-days').fill('7')
        expect(helping.locator('#ob-help-start')).to_be_disabled()
        expect(helping.locator('#ob-help-review')).to_be_hidden()

    def test_routes_are_saved_and_applied(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1), node(2)]
        self.open()
        routes = self.section('routes')
        routes.get_by_label('Only blocked sites').check()
        routes.locator('#ob-routes-save').click()
        expect(routes.locator('#ob-routes-message')).to_contain_text('Add at least one site')
        routes.locator('#ob-domains').fill('https://www.News.example/today\nvideo.example')
        routes.get_by_label('Stay offline if the connection drops').check()
        routes.locator('#ob-routes-save').click()
        expect(routes.locator('#ob-routes-message')).to_contain_text('Saved.')
        saved = self.last('save_options')
        self.assertEqual((saved['mode'], saved['domains'], saved['kill_switch']),
                         ('blocked', ['news.example', 'video.example'], True))
        self.page.locator('#ob-connect').click()
        expect(self.page.locator('#ob-state')).to_contain_text('Connected')
        routes.get_by_label('Everything', exact=False).first.check()
        routes.locator('#ob-routes-save').click()
        expect(routes.locator('#ob-routes-now')).to_have_text('Everything')
        self.assertEqual(self.last('start')['mode'], 'all')

    def test_polling_stops_when_idle_or_hidden_and_never_overlaps(self):
        self.stub.state['nodes'] = [node(1), node(2, server='198.51.100.7', last=passed(9))]
        self.page.add_init_script("""const real = window.fetch; window.flight = {now: 0, most: 0, states: 0};
            window.fetch = async (path, options) => {
              if (path !== '/api/unblock' || !String(options?.body).includes('"state"')) return real(path, options);
              flight.states += 1; flight.most = Math.max(flight.most, ++flight.now);
              try { return await real(path, options); } finally { flight.now -= 1; }
            };""")
        self.open()
        count = lambda: self.page.evaluate('flight.states')
        idle = count()
        self.page.wait_for_timeout(2600)
        self.assertEqual(count(), idle)
        self.page.locator('#ob-connect').click()
        self.until("document.querySelector('#ob-hero').dataset.phase === 'connected'")
        before = count()
        self.page.wait_for_timeout(4500)
        self.assertIn(count() - before, (2, 3))
        self.page.locator('.nav[data-tab=scan]').click()
        hidden = count()
        self.page.wait_for_timeout(2600)
        self.assertLessEqual(count() - hidden, 1)
        self.assertEqual(self.page.evaluate('flight.most'), 1)

    def test_a_late_state_does_not_replace_the_result_of_an_action(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1)]
        self.open()
        # Hold the answer of one state request, then let an action finish before it.
        self.page.evaluate("""() => { const real = window.fetch; let held = false;
            window.fetch = async (path, options) => {
              const reply = await real(path, options);
              if (!held && path === '/api/unblock' && String(options?.body).includes('"state"')) {
                held = true; await new Promise(done => { window.release = done; });
              }
              return reply;
            }; }""")
        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        self.until('window.release !== undefined')
        self.stub.state['nodes'] = [node(1), node(2)]
        area = self.section('keys')
        area.locator('.ob-node').first.locator('details > summary').click()
        area.locator('.ob-node').first.get_by_role('button', name='Turn off').click()
        self.until("performance.getEntriesByName(location.origin + '/api/unblock').length >= 2")
        self.page.evaluate('window.release()')
        expect(area.locator('.ob-node').filter(has_text='Off')).to_have_count(1)
        expect(self.page.locator('#ob-key-count')).to_have_text('2')

    def test_change_address_and_own_server(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1), node(2, server='198.51.100.7', last=passed(9)), node(3, server='192.0.2.2')]
        self.open()
        address = self.section('ip')
        address.locator('#ob-ip-run').click()
        expect(address.locator('#ob-ip-message')).to_contain_text('Connect first')
        self.page.locator('#ob-connect').click()
        expect(address.locator('#ob-ip-now')).to_contain_text('Server 1')
        address.locator('#ob-ip-run').click()
        expect(address.locator('#ob-ip-message')).to_contain_text('Server 2')
        self.assertEqual(self.last('select')['id'], 'n2')
        own = self.section('own')
        for name, value in dict(host='203.0.113.9', identity='~/.ssh/id_ed25519', cover='https://www.example.org/').items():
            own.locator('#ob-own-' + name).fill(value)
        own.locator('#ob-own-host').press('Enter')
        expect(own.locator('#ob-own-changes li')).to_have_count(2)
        self.assertEqual(self.last('server.preview')['cover'], 'www.example.org')
        self.assertNotIn('domain', self.last('server.preview'))
        # The key was asked from the server, so the person must see what to compare.
        self.assertEqual(self.last('server.preview')['host_key'], 'ssh-ed25519 AAAA')
        expect(own.locator('#ob-own-compare')).to_contain_text('SHA256:abc')
        own.locator('#ob-own-install').click()
        expect(own.locator('#ob-own-message')).to_contain_text('Keys added: 1')
        self.assertEqual(self.last('server.install')['confirm'], 'confirm-server')

    def test_pinned_key_can_be_released_and_settings_recovered(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1), node(2)]
        self.stub.state['recovery'] = True
        self.open()
        self.page.locator('#ob-recover-run').click()
        expect(self.page.locator('#ob-recover')).to_be_hidden()
        area = self.section('keys')
        area.get_by_role('button', name='Use · Server 2').click()
        expect(self.page.locator('#ob-note')).to_contain_text('Server 2')
        self.assertEqual(self.last('start')['strategy'], 'manual')
        area.locator('#ob-auto').click()
        expect(area.locator('#ob-auto')).to_be_hidden()
        self.assertEqual(self.last('select')['id'], 'auto')
        self.assertEqual(self.last('start')['strategy'], 'auto')

    def test_language_switch_and_keyboard_order(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, last=failed('auth'))]
        self.open()
        area = self.section('keys')
        area.locator('.ob-node details > summary').click()
        for code in LANGUAGES[1:]:
            self.page.locator('#lang-toggle').click()
            self.page.locator(f'.lang-menu-item[data-code={code}]').click()
            self.until(f'document.documentElement.lang === "{code}"')
            self.assertNotIn('workspace.', self.page.locator('#page-unblock').inner_text())
            self.assertNotIn('Not connected', self.page.locator('#ob-state').inner_text())
        self.page.locator('#ob-connect').focus()
        order = []
        for _ in range(3):
            self.page.keyboard.press('Tab')
            order.append(self.page.evaluate("document.activeElement.closest('details')?.id"))
        self.assertEqual(order, ['ob-more-keys', 'ob-why', 'ob-free'])
        self.assertEqual(self.page.locator('#ob-state').get_attribute('role'), 'status')


if __name__ == '__main__':
    unittest.main()
