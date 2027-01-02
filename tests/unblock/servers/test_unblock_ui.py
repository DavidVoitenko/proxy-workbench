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
from unittest import mock

from tests.support import web_support
from tests.support.offline_guard import offline_network


UI = web_support.ROOT / 'proxy_workbench' / 'ui'
SCRIPT = UI / 'unblock.js'
LANGUAGES = 'en ru uk de es fr pt it pl tr zh ja fa ar hi id vi ko ur bn uz kk az my'.split()
SECRET = 'vless://11111111-2222-3333-4444-555555555555@secret-host.test:443?security=reality#Mine'
SUBSCRIPTION = 'https://provider.test/sub/very-secret-token'
INVITE = 'vless://guest-secret@home.test:8443#Home'
CORE = bytes(range(256)) * 20
QR = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 29 29"><path fill="#fff" d="M0 0h29v29H0z"/>'
      '<path d="M2 2h7v7H2zM20 2h7v7h-7zM2 20h7v7H2zM12 4h3v5h-3zM12 13h9v3h-9zM21 20h5v6h-5z"/></svg>')
# No state of the page may ever hold one of these.
HIDDEN = ('secret-host.test', '11111111-2222', 'very-secret-token', 'telegram-secret', 'guest-secret')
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
    from proxy_workbench.unblock.servers import entry_wizard as module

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
        self.public_network = self.blocked = False
        self.records, self.gone = [], None
        self.files, self.sizes, self.refused = {}, {}, []
        self.state = dict(
            ok=True, core=dict(installed=True, version='v1.19.35', download_bytes=14_200_000, platform='darwin-arm64'),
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
        from proxy_workbench.unblock.service import actions as service_actions, jobs as service_jobs  # noqa: F401  (registers every action)
        from proxy_workbench.unblock.nodes.model import UnblockError
        action = body['action']
        self.calls.append(body)
        try:
            service_jobs.read(body)
        except UnblockError as exc:             # The real service would refuse this request of the page.
            self.refused.append((body, exc.code))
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
        # The listed sites can also open without any server: then no node is in use.
        current = next((row for row in usable if row['id'] == getattr(self, 'chosen', None)), usable[0] if usable else None)
        self.state['session'].update(running=True, phase='connected', port=17890, since=time.time() - 300, up=1_200_000, down=84_000_000,
                                     current=current and dict(id=current['id'], name=current['name'], latency_ms=84))
        self.state['events'].append(dict(at=1790000001, code='connected', name=current and current['name']))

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
        if self.blocked and not body.get('upload'):
            return self.job('core.install', lambda: None, code='download_failed')
        if body.get('upload') and self.files[body['upload']] != CORE:
            return self.job('core.install', lambda: None, code='component_not_in_file')
        return self.job('core.install', lambda: self.state['core'].update(installed=True))

    def do_upload_begin(self, body):
        ident = f'upload{len(self.files) + 1}'
        self.files[ident], self.sizes[ident] = b'', body['size']
        return dict(ok=True, upload=ident)

    def do_upload_part(self, body):
        ident, raw = body['upload'], base64.b64decode(body['data'], validate=True)
        if body['offset'] != len(self.files[ident]) or not 0 < len(raw) <= 4 << 20:
            return dict(ok=False, code='upload_out_of_order')
        self.files[ident] += raw
        return dict(ok=True, received=len(self.files[ident]))

    def do_start(self, body):
        kill = body.get('kill_switch', self.state['options'].get('kill_switch', False))     # Left out: as it was.
        if body.get('remember') is not False:
            self.do_save_options({key: value for key, value in body.items() if key != 'remember'})
        self.state['session'].update(running=True, phase='starting', mode=body['mode'], strategy=body['strategy'],
                                     system_proxy=body['system_proxy'], kill_switch=kill)

    def do_save_options(self, body):
        kept = {key: value for key, value in self.state['options'].items() if key == 'kill_switch'}
        self.state['options'] = kept | {key: value for key, value in body.items() if key != 'action'}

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
        return dict(ok=True, entry=self.wizard.public() if self.wizard else dict(step=None))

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
        from proxy_workbench.unblock.sharing import handoff, share
        texts = handoff.qr_chunks(os.urandom(700))
        return dict(ok=True, codes=[share.qr_svg(text) for text in texts], texts=texts, password='maple-river-stone')

    def do_handoff_page(self, body):
        if self.public_network and not body.get('accept_public'):
            return dict(ok=False, code='public_network', reason='open_wifi, large_network')
        self.state['tools']['page'] = dict(running=True, state='waiting', people=3, used=0, seconds=840)
        return dict(ok=True, address='https://192.168.1.5:41234/', code='482913', url='https://192.168.1.5:41234/?c=1', qr_svg=QR,
                    fingerprint='SHA256:page', warnings=['network_unknown'], password='page-pass-word')

    def do_share_page_stop(self, body):
        self.state['tools'].pop('page', None)

    def do_handoff_open(self, body):
        assert len(self.files[body['upload']]) == self.sizes[body['upload']] and 'path' not in body
        if body.get('password') != 'maple-river-stone':
            return dict(ok=False, code='wrong_password')
        files = [dict(name='setup.exe', size=20_000_000, sha256='0' * 64, status='unverified', verified=False, version=None)]
        kept = dict(saved=['/data/unblock/received/setup.exe'], added=2) if body.get('keep') else {}
        return dict(ok=True, files=files, nodes=[{}, {}], skipped=0, sealed=True, expired=False, created=1, expires=None, **kept)

    def do_report_choices(self, body):
        from proxy_workbench.unblock.diagnosis import field_report
        return dict(ok=True, **field_report.choices())

    def do_report_preview(self, body):
        from proxy_workbench.unblock.diagnosis import field_report
        tries = [field_report.Attempt('reality_tcp', 9, 10, 210.0, 'a'), field_report.Attempt('hysteria2', 0, 6, None, 'b')]
        found = field_report.build(tries, operator=body['operator'], region=body.get('region'), network=body['network'], whitelist=False)
        return dict(ok=True, **field_report.preview(found), skipped={})

    def do_address_change(self, body):
        return self.job('address.change', lambda: None, dict(state='changed', changed=True, old='198.51.100.7', new='198.51.100.9', retry_after=0))

    def do_modem_preview(self, body):
        return dict(ok=True, kind=body['kind'], method='data', steps=['disconnect', 'connect'], loses=['connections', 'internet', 'everyone'],
                    seconds=[10, 60], hold=5, min_interval=60, exit='only', needs_allow_main=True, wait=0, address='198.51.100.7',
                    confirm='alone' if body.get('allow_main') else 'spare')

    def do_modem_change(self, body):
        return self.job('modem.change', lambda: None, dict(state='wait', changed=False, old=None, new=None, retry_after=90))

    def do_cloud_unfinished(self, body):
        return dict(ok=True, records=self.records)

    def do_cloud_preview(self, body):
        return dict(ok=True, provider=body['provider'], server=dict(id='1', name=body['server']), old='203.0.113.5', old_kind='primary',
                    creates=dict(kind='primary', at_most=3, keeps=1), detaches=[], deletes=['203.0.113.5'], confirm='confirm-cloud',
                    price=dict(amount='0.50', currency='EUR', per='month', idle_only=False, source='api'), notes=['server_restarts'])

    def do_cloud_rotate(self, body):
        left = [dict(ip='203.0.113.6', kind='primary', reason='not_released', price=None)]
        return self.job('cloud.rotate', lambda: None, dict(ok=True, code=None, old='203.0.113.5', active='203.0.113.8', restored=None,
                                                           tried=['203.0.113.6', '203.0.113.8'], leftovers=left, steps=[]))

    def do_cloud_recover(self, body):
        def done():
            self.records = []
        return self.job('cloud.recover', done, dict(results=[dict(ok=True, active='203.0.113.8', leftovers=[])]))

    def program(self, name, body, ready):
        if 'sha256' not in body:
            return self.job(name + '.start', lambda: None, dict(started=False, sha256='ab' * 32))
        assert body['sha256'] == 'ab' * 32

        def done():
            self.state['tools'][name] = dict(running=True, **ready)
            self.state['nodes'].append(node(700, name=name))
        return self.job(name + '.start', done, dict(started=True, id='n700'))

    def do_psiphon_start(self, body):
        return self.program('psiphon', body, dict(connected=True, tunnels=1, code=None))

    def do_tunnel_resolvers(self, body):
        rows = [dict(transport='udp', resolver='8.8.8.8', usable=False), dict(transport='doh', resolver='1.1.1.1', usable=True)]
        return self.job('tunnel.resolvers', lambda: None, dict(resolvers=rows))

    def do_tunnel_start(self, body):
        return self.program('tunnel', body, dict(state='ready', port=4000, restarts=0, error=None))

    def do_tunnel_server_plan(self, body):
        return dict(ok=True, text='NS t.example.org <script>')

    def do_turn_start(self, body):
        def done():
            self.state['tools']['turn'] = dict(running=True, code='turn_credentials_required', connected=0, streams=[])
        return self.job('turn.start', done, dict(id='n701'))

    def do_tunnel_stop(self, body):
        self.state['tools'].pop('tunnel')

    def do_turn_stop(self, body):
        self.state['tools'].pop('turn')

    def do_volunteer_preview(self, body):
        return dict(ok=True, confirm='confirm-help', settings={}, warnings=['strangers_traffic', 'not_an_exit', 'upload_is_used'])

    def do_volunteer_start(self, body):
        def done():
            self.state['tools']['volunteer'] = dict(running=True, enabled=True, phase='running', people=3, today_mb=120, traffic_mb=4500,
                                                    minutes=80, settings=dict(daily_mb=2000))
        return self.job('volunteer.start', done)

    def do_volunteer_stop(self, body):
        return self.job('volunteer.stop', lambda: self.state['tools'].pop('volunteer'))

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
            dict(id='karing@ios', name='Karing', platform='ios', install_url='https://apps.apple.com/app/id6472431552', kinds=['vless']),
            dict(id='hiddify', name='Hiddify', platform='android', install_url='javascript:alert(1)', kinds=['vless'])])

    def do_share(self, body):
        if body['client'].startswith('karing'):
            profile = dict(name='profile.json', content='{"outbounds": ["' + SECRET + '"]}', encoding='text')
            return dict(ok=True, format='sing-box', links=None, deeplink=None, qr_svg=None, file=profile, skipped=[])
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

    def test_every_id_of_the_page_is_unique(self):
        from collections import Counter
        ids = Counter(re.findall(r'\sid="([^"]+)"', (UI / 'index.html').read_text(encoding='utf-8')))
        self.assertEqual([name for name, count in ids.items() if count > 1], [])

    def test_every_code_of_the_contract_has_a_message_in_every_language(self):
        findings = ('ok dns_poisoned ip_blocked sni_blocked throttled tls_intercepted block_page quic_blocked '
                    'whitelist_only site_refused site_rate_limited offline unknown').split()
        advice = ('encrypted_dns desync use_node use_tcp_node use_reality cdn_front chain dns_tunnel turn_relay '
                  'change_exit_ip wait_retry_after').split()
        phases = 'stopped starting checking connected reconnecting blocked bypass limited apps'.split()
        keys = ([f'why.{code}' for code in findings] + [f'a.{code}' for code in advice] + [f'phase.{code}' for code in phases] +
                [f'routes.{mode}' for mode in ('all', 'blocked', 'except')] +
                [f'strategy.{name}' for name in ('auto', 'fallback', 'balance', 'manual')])
        source = SCRIPT.read_text(encoding='utf-8')
        groups = re.search(r'const groups = \{(.*?)\n  \};', source, re.S)[1]
        names = re.findall(r'^    (\w+): |, (\w+): \'', groups, re.M)
        keys += ['err.' + (first or second) for first, second in names] + ['err.generic', 'err.keyFailed']
        # Text keys used directly by the script and by its page section.
        keys += re.findall(r"label\('([\w.]+[a-zA-Z])'[,)]", source) + re.findall(r"key: '([\w.]+\w)'", source)
        # Buttons and lines get their keys through helpers as well.
        keys += re.findall(r"(?:copyLine\([^\n]*?, |button\(|withSize\()'([\w.]+)'", source) + re.findall(r"\['([a-z]\w*(?:\.\w+)*)', (?:\(\) =>|open|allSites|refresh)", source)
        # Names that the script puts together from a code of the service.
        parts = {'renew': 'changed unchanged unverified wait busy refused unreachable', 'cloud.n': 'restarts drops setup noReturn stays',
                 'cloud': 'monthPrice hourPrice idlePrice noPrice left now', 'handoff.why': 'open_wifi managed_network large_network marked_public',
                 'volunteer.n': 'sees strangers_traffic encrypted_not_readable not_an_exit upload_is_used starts_with_application',
                 'auto.w': 'own bare public proxies reserve tor other', 'auto.s': 'waiting trying failed chosen skipped', 'auto.r': 'killSwitch device none silent consent refused sites nokeys needless closed absent', 'auto': 'open run hint hideHint hide ownAddress',
                 'reserve': 'saved both none refresh', 'must': 'title any hint tooMany used ok failed wait recheck allOpen', 'reach': 'use onSystem onDevice refused',
                 'proxies': 'run reuse checked through low s.search s.check s.counted s.connect', 'name': 'guest friend friendUdp tunnel public', 'note': 'wait waitBare offline lost limited except public limitedReady bareReady bypass server',
                 'now': 'closed direct apps', 'volunteer.p': 'running battery metered schedule daily_limit waiting', 'phone.s': 'send copyThere karing karingName karingFile paste any connect'}
        keys += [f'{name}.{part}' for name, listed in parts.items() for part in listed.split()]
        page = (web_support.ROOT / 'frontend' / 'index' / 'unblock.html').read_text(encoding='utf-8')
        used = set(re.findall(r'data-i18n(?:-[a-z-]+)?="workspace\.unblock\.([\w.]+)"', page))
        everything = self.dictionaries()
        self.assertEqual(set(everything), set(LANGUAGES))
        for code, words in everything.items():
            with self.subTest(language=code):
                missing = [key for key in used | set(keys) if not words.get('workspace.unblock.' + key, '').strip()]
                self.assertEqual(missing, [])
                self.assertTrue(words['nav.unblock'].strip())

    def test_other_devices_have_words(self):
        source = (UI / 'home-devices.js').read_text(encoding='utf-8')
        keys = set(re.findall(r"'(devices\.[\w.]+\w)'", source + SCRIPT.read_text(encoding='utf-8')))
        keys |= {f'devices.{step}.{kind}' for step in ('r2', 'r3') for kind in ('wireguard', 'openclash')}
        keys |= {f'devices.w.{state}' for state in ('waiting', 'opened', 'working')}
        self.assertGreater(len(keys), 25)
        for sink in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'localStorage'):
            self.assertNotIn(sink, source)
        page = (UI / 'index.html').read_text(encoding='utf-8')
        self.assertLess(page.index('src="/home-devices.js"'), page.index('src="/unblock.js"'))
        everything = self.dictionaries()
        for code in ('en', 'ru'):
            self.assertEqual([key for key in keys if not everything[code].get('workspace.unblock.' + key)], [])

    def test_every_button_of_the_entry_wizard_has_words(self):
        module = (web_support.ROOT / 'proxy_workbench' / 'unblock' / 'servers/entry_wizard.py').read_text(encoding='utf-8')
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
        script_ids = set(re.findall(r"\bel\('([\w-]+\w)'", SCRIPT.read_text(encoding='utf-8')))
        self.assertEqual([name for name in script_ids if f'id="ob-{name}"' not in page], [])
        from proxy_workbench.web.assets import UI_ASSETS
        self.assertEqual(UI_ASSETS['/unblock.js'][0], SCRIPT)
        self.assertIn('"ui/unblock.js"', (web_support.ROOT / 'pyproject.toml').read_text(encoding='utf-8'))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Desktop(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        # Without the desktop host the menu leaves this tab out, see gui.py.
        from proxy_workbench.web.panels import OwnerPanelsMixin
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.stub = Stub()
        self.addCleanup(self.assertEqual, self.stub.refused, [])
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        self.context = chrome.new_context(locale='en-US', service_workers='block', viewport=dict(width=1280, height=900))
        self.addCleanup(self.context.close)
        self.context.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
            value: {writeText: async value => { window.fixtureCopy = value; }}});
            const seen = window.fixtureSeen = [];       // The page is large: it is searched here, not handed over at every change.
            new MutationObserver(() => { const now = document.documentElement.outerHTML; seen.push(...HIDDEN.filter(one => now.includes(one))); })
              .observe(document, {subtree: true, childList: true, attributes: true, characterData: true});""".replace('HIDDEN', json.dumps(HIDDEN)))
        self.context.route('**/*', self.route)
        self.page = self.context.new_page()
        self.page.set_default_timeout(8000)
        failures = []
        self.page.on('pageerror', lambda error: failures.append(str(error)))
        self.page.on('response', lambda reply: failures.append(reply.url) if reply.status >= 400 and not self.stub.gone else None)
        self.addCleanup(self.assertEqual, failures, [])

    def route(self, route):
        request = route.request
        if not request.url.startswith(self.url):
            return route.abort()
        if request.url != self.url + 'api/unblock':
            return route.continue_()
        if self.stub.gone == 'closed':
            return route.abort()
        if self.stub.gone == 'restarted':
            return route.fulfill(status=403, json=dict(code='session_required'))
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

    def asked(self, action, count=1):
        """Wait until the page has asked for it so often, and make sure that it was not asked more often."""
        deadline = time.monotonic() + 8
        while self.stub.actions().count(action) < count and time.monotonic() < deadline:
            self.page.wait_for_timeout(50)
        self.assertEqual(self.stub.actions().count(action), count, self.stub.actions())

    def seen(self):
        """Wait until the page has read the state of this moment. An answer that is on its way does not count."""
        def polls():
            return sum(call['action'] == 'state' for call in self.stub.calls)
        before, deadline = polls(), time.monotonic() + 8
        while polls() < before + 2:
            self.assertLess(time.monotonic(), deadline, 'the page reads nothing')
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

    def other_apps(self):
        """Applications of others are one step behind the two roads of the phone panel."""
        phone = self.section('phone')
        phone.locator('#ob-phone-other > summary').click()
        return phone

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
        # The simple view has one question and one button there. The guide waits in the search for tools.
        expect(self.page.locator('#start-guide')).to_be_hidden()
        self.page.keyboard.press('Control+k')
        self.page.locator('#tool-finder-query').fill('import a list')
        self.page.locator('#tool-finder-query').press('Enter')
        expect(self.page.locator('#start-guide')).to_be_visible()
        self.page.goto(self.url)
        expect(self.page.locator('#page-scan')).to_be_visible()
        expect(question).to_be_hidden()

    def test_a_slow_computer_is_asked_as_well(self):
        """On a slow Mac the answers came after four seconds. The question never came, and the newcomer stood before proxy lists."""
        from playwright.sync_api import expect
        self.context.add_init_script("""const real = window.fetch;
            window.fetch = (...ask) => String(ask[0]).includes('/api/defaults') ?
              new Promise(done => setTimeout(done, 5500)).then(() => real(...ask)) : real(...ask);""")
        question = self.page.locator('#first-run')
        self.page.goto(self.url)
        expect(question.locator('h1')).to_be_focused(timeout=20000)
        # Who has begun to work meanwhile is not interrupted.
        self.page.goto('about:blank')
        self.page.goto(self.url)
        self.until("!document.documentElement.classList.contains('start-pending')")
        self.assertFalse(question.is_visible())
        self.page.locator('.nav[data-tab=scan]').click()
        self.page.wait_for_timeout(5000)
        expect(question).to_be_hidden()

    def test_no_press_is_lost_while_the_same_part_works(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='First', last=passed(20)), node(2, name='Second', last=passed(30))]
        self.context.add_init_script("""const real = window.fetch;     // A slow computer.
            window.fetch = (...ask) => String(ask[1]?.body).includes('"enable"') ?
              new Promise(done => setTimeout(done, 1500)).then(() => real(...ask)) : real(...ask);""")
        self.stub.replies['enable'] = dict(ok=True)
        self.open()
        rows = self.section('keys').locator('.ob-node')
        for number in (0, 1):
            rows.nth(number).locator('summary').first.click()
        first, second = [rows.nth(number).get_by_role('button', name='Turn off') for number in (0, 1)]
        first.dblclick()                        # Twice the same button is one press.
        second.click()                          # Another key: it waits, and the page says so.
        expect(self.page.locator('#ob-keys-message')).to_contain_text('One moment, please', timeout=700)
        for _ in range(200):
            asked = [call['ids'] for call in self.stub.calls if call['action'] == 'enable']
            if len(asked) >= 2:
                break
            self.page.wait_for_timeout(100)
        self.page.wait_for_timeout(1500)
        self.assertEqual([call['ids'] for call in self.stub.calls if call['action'] == 'enable'], [['n1'], ['n2']])

    def test_to_disconnect_waits_for_nothing(self):
        from playwright.sync_api import expect
        self.needs('recheck')
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.state['options'] = dict(must_open=['news.test'])
        self.stub.connected()
        self.stub.steps = 60
        self.stub.replies['recheck'] = lambda body: self.stub.job('recheck', lambda: None, dict(checks=[]))
        self.open()
        self.page.get_by_role('button', name='A site stopped opening').click()
        self.until("document.querySelector('#ob-connect')")
        self.page.locator('#ob-connect').click()
        for _ in range(40):
            if 'stop' in self.stub.actions():
                break
            self.page.wait_for_timeout(50)
        self.assertIn('stop', self.stub.actions())

    def test_a_preview_that_takes_long_can_still_be_confirmed(self):
        """On a slow Windows the look for a DNS server took 69 seconds. After 55 the service answers with a job, and the page
        took its result without the confirmation: "Turn on" could not work, and passwords of files were lost in the same way."""
        from playwright.sync_api import expect
        preview = self.stub.do_dns_preview(dict(action='dns.preview'))
        plan = {key: value for key, value in preview.items() if key not in ('ok', 'confirm')}

        def slow(body):
            reply = self.stub.job('dns.preview', lambda: self.stub.state['jobs'][-1].update(more=True), plan)
            return reply
        self.stub.replies['dns.preview'] = slow
        self.stub.replies['answer'] = lambda body: self.stub.state['jobs'][-1].pop('more') and dict(plan, ok=True, confirm=preview['confirm'])
        self.open()
        area = self.section('dns')
        area.locator('#ob-dns-switch').click()
        expect(area.locator('#ob-dns-review')).to_be_visible(timeout=15000)
        area.locator('#ob-dns-apply').click()
        for _ in range(60):
            if 'dns.apply' in self.stub.actions():
                break
            self.page.wait_for_timeout(50)
        self.assertEqual(self.last('dns.apply')['confirm'], preview['confirm'])
        self.assertEqual(self.stub.actions().count('answer'), 1)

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
        expect(self.page.locator('#ob-main-message')).to_contain_text('First add a server')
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
        expect(self.page.locator('#ob-main-message')).to_contain_text('No server answered')

    def test_six_rows_and_the_choice_without_a_key(self):
        from playwright.sync_api import expect
        self.open()
        rows = self.page.locator('#page-unblock > details:not([hidden])')
        expect(rows).to_have_count(7)                           # The others wait until the service says that it knows them.
        self.assertEqual(rows.evaluate_all('rows => rows.filter(row => row.open).length'), 0)
        self.page.locator('#ob-no-key').click()
        ways = self.page.locator('#ob-free > details')
        self.assertEqual(ways.evaluate_all('rows => rows.map(row => row.id)'),
                         ['ob-desync', 'ob-telegram', 'ob-mine-proxy', 'ob-proxies', 'ob-invite', 'ob-tor', 'ob-public', 'ob-psiphon'])
        expect(ways.first).to_be_visible()
        invite = self.section('invite')
        invite.locator('textarea').fill(INVITE)
        invite.get_by_role('button', name='Add').click()
        expect(invite.locator('#ob-invite-message')).to_contain_text('Servers added: 1')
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
        expect(body.get_by_role('button', name='Copy the key')).to_be_visible()
        entry.locator('input[name=address]').fill('no address')
        entry.locator('input[name=price]').fill('250')
        press('Continue')
        expect(body.locator('.ob-bad')).to_be_visible()
        # A refused form keeps the answers.
        self.assertEqual((entry.locator('input[name=address]').input_value(), entry.locator('input[name=price]').input_value()), ('no address', '250'))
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
        expect(body).to_contain_text('Change the firewall · ufw allow 443/tcp')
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
        area.get_by_label('Windows', exact=True).check()
        # There was no list to check the file with, so it was not fetched. Nobody has damaged it.
        self.stub.replies['handoff.download'] = dict(ok=False, code='unverified')
        area.locator('#ob-handoff-file').click()
        expect(area.locator('#ob-handoff-message')).to_contain_text('The app could not be downloaded from any place')
        del self.stub.replies['handoff.download']
        area.locator('#ob-handoff-file').click()
        result = area.locator('#ob-handoff-result')
        expect(result).to_contain_text('workbench-1.pwopen')
        expect(result).to_contain_text('maple-river-stone')
        self.assertRegex(self.last('handoff.download')['name'], r'^proxy-workbench-[0-9.]+-windows-x64-setup\.exe$')
        self.assertEqual(self.last('handoff.create')['ids'], ['n1', 'n2'])
        self.assertNotIn('components', self.last('handoff.create'))     # The installer has it inside.
        result.get_by_role('button', name='Show in folder').click()
        expect(result.get_by_role('button', name='Show in folder')).to_be_enabled()
        self.page.wait_for_timeout(300)
        self.assertEqual(self.last('handoff.reveal')['path'], '/data/unblock/handoff/workbench-1.pwopen')
        self.stub.replies['handoff.reveal'] = dict(ok=False, code='not_found')
        result.get_by_role('button', name='Show in folder').click()
        expect(area.locator('#ob-handoff-message')).to_contain_text('The folder did not open')
        area.locator('#ob-handoff-codes').click()
        expect(result).to_contain_text('Code 1 of 3')
        self.assertTrue(result.locator('img').evaluate('image => image.decode().then(() => image.naturalWidth > 0)'))
        result.get_by_role('button', name='Next').click()
        expect(result).to_contain_text('Code 2 of 3')
        area.get_by_label('Windows', exact=True).uncheck()
        self.stub.public_network = True
        area.locator('#ob-handoff-wifi').click()
        again = area.locator('#ob-handoff-public-run')
        expect(area.locator('#ob-handoff-public-why li')).to_have_text(
            ['This Wi-Fi has no password.', 'This network is very large, like in a hotel or an airport.'])
        expect(again).to_be_disabled()
        area.locator('#ob-handoff-public-agree').check()
        again.click()
        expect(result).to_contain_text('482913')
        expect(result).to_contain_text('Closes in 14 min')
        expect(result).to_contain_text('page-pass-word')
        result.get_by_role('button', name='Stop sharing').click()
        expect(result).to_be_hidden()
        area.locator('#ob-receive > summary').click()
        area.get_by_role('button', name='Check the file').click()
        expect(area.locator('#ob-receive-message')).to_contain_text('Choose a file first')
        gift = os.urandom(9 << 20)
        area.locator('#ob-receive-file').set_input_files(dict(name='gift.pwopen', mimeType='application/octet-stream', buffer=gift))
        area.locator('#ob-receive-password').fill('wrong')
        area.get_by_role('button', name='Check the file').click()
        expect(area.locator('#ob-receive-message')).to_contain_text('The password does not fit')
        area.locator('#ob-receive-password').fill('maple-river-stone')
        self.assertEqual(list(self.stub.files.values()), [gift])
        area.get_by_role('button', name='Check the file').click()
        save = area.get_by_role('button', name='Add the servers and save the files')
        expect(save).to_be_disabled()
        area.locator('#ob-receive-result').get_by_label('Save them anyway').check()
        save.click()
        expect(area.locator('#ob-receive-message')).to_contain_text('Servers added: 2')
        # Neither the second password nor saving sends the file again.
        self.assertEqual(self.stub.actions().count('upload.begin'), 1)
        self.assertEqual([call['offset'] for call in self.stub.calls if call['action'] == 'upload.part'], [0, 4 << 20, 8 << 20])
        expect(area.locator('#ob-receive-message').get_by_role('button', name='Show in folder')).to_be_visible()

    def test_component_can_come_from_a_file_when_the_download_is_blocked(self):
        from playwright.sync_api import expect
        self.stub.state['core'].update(installed=False)
        self.stub.state['nodes'] = [node(1, last=passed(20))]
        self.stub.blocked = True
        self.open()
        box, message = self.page.locator('#ob-core-file'), self.page.locator('#ob-main-message')
        expect(box).to_be_hidden()
        self.page.locator('#ob-connect').click()
        expect(message).to_contain_text('did not download')
        expect(box).to_contain_text('mihomo-darwin-arm64-v1.19.35.gz')
        self.assertEqual(box.locator('#ob-core-file-link').get_attribute('href'), 'https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.35')
        chosen, take = box.locator('input'), box.get_by_role('button', name='Take it from a file')
        chosen.set_input_files(dict(name='other.pwopen', mimeType='application/octet-stream', buffer=b'something else'))
        take.click()
        expect(message).to_contain_text('no component for this computer')
        chosen.set_input_files(dict(name='core.gz', mimeType='application/gzip', buffer=CORE))
        take.click()
        expect(self.page.locator('#ob-state')).to_contain_text('Connected')
        expect(box).to_be_hidden()
        self.assertEqual(self.last('core.install'), dict(action='core.install', confirm=True, upload='upload2'))

    def test_an_app_without_a_code_gets_the_text_and_the_steps(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, last=passed(20))]
        self.open()
        phone = self.other_apps()
        apps = phone.locator('#ob-phone-app')
        # Karing comes first for the iPhone; App Store availability note is shown for iPhone apps.
        expect(apps).to_have_value('karing@ios')
        expect(phone.locator('#ob-phone-store')).to_be_visible()
        phone.locator('#ob-phone-run').click()
        steps = phone.locator('#ob-phone-steps li')
        expect(steps).to_have_count(6)
        expect(steps.nth(2)).to_have_text('In Karing choose “Add Profile”, then “Import From Clipboard”.')
        expect(phone.locator('#ob-phone-qr')).to_be_hidden()
        expect(phone.locator('#ob-phone-file')).to_be_visible()
        phone.get_by_role('button', name='Copy the settings').click()
        expect(phone.locator('#ob-phone-message')).to_contain_text('Copied')
        self.assertIn('outbounds', self.page.evaluate('window.fixtureCopy'))
        self.assertNotIn('11111111-2222', self.page.content())
        apps.select_option('happ')
        expect(phone.locator('#ob-phone-store')).to_contain_text('App Store')
        expect(phone.locator('#ob-phone-store')).to_contain_text('depends on the country')
        phone.locator('#ob-phone-run').click()
        expect(phone.locator('#ob-phone-qr')).to_be_visible()
        expect(steps).to_have_count(0)

    def test_exact_reasons_and_an_unknown_answer(self):
        from playwright.sync_api import expect
        self.open()
        self.section('why')
        message = self.page.locator('#ob-why-message')
        for active, text in ((None, 'Could not find out'), (False, 'no allowed list'), (True, 'Only sites from an allowed list')):
            self.stub.replies['whitelist.check'] = dict(ok=True, active=active, passed=[], blocked=[])
            self.page.locator('#ob-whitelist').click()
            expect(message).to_contain_text(text)
        self.stub.replies['whitelist.check'] = dict(ok=False, code='whitelist_unclear')
        self.page.locator('#ob-whitelist').click()
        expect(message).to_contain_text('Could not find out')
        own = self.section('own')
        own.locator('#ob-own-host').fill('203.0.113.7')
        own.locator('#ob-own-cover').fill('www.example.org')
        own.locator('#ob-own-identity').fill('/tmp/key')
        for code, reason, text in (
                ('ssh_auth_failed', 'sudo_without_password_required', 'allow sudo without a password'), ('ssh_auth_failed', 'login_refused', 'did not let the app in'),
                ('python_required', None, 'apt install python3'), ('debian_or_ubuntu_required', None, 'with Debian or Ubuntu'),
                ('systemd_required', None, 'with Debian or Ubuntu'), ('amd64_or_arm64_required', None, 'processor'),
                ('core_download_failed', None, 'The server could not download'), ('start_failed', None, 'did not start'),
                ('exit_has_second_address', None, 'one more server'), ('wrong_step', None, 'already changed')):
            with self.subTest(code=code, reason=reason):
                self.stub.replies['server.host_key'] = dict(ok=False, code=code, reason=reason)
                own.get_by_role('button', name='See what will change').click()
                expect(own.locator('#ob-own-message')).to_contain_text(text)

    def fold(self, section, name):
        area = self.section(section)
        area.locator(f'#ob-{name} > summary').click()
        return area.locator('#ob-' + name)

    def test_own_devices_and_accounts_change_the_address(self):
        from playwright.sync_api import expect
        self.stub.records = [dict(id='r1', provider='hetzner', at=1790000000)]
        self.open()
        mobile, link = self.fold('ip', 'mobile'), 'https://proxy.test/change?key=private-link'
        mobile.locator('#ob-mobile-link').fill(link)
        mobile.get_by_role('button', name='Change the address').click()
        expect(mobile.locator('#ob-mobile-message')).to_contain_text('Now sites see \u2068198.51.100.9')
        self.assertEqual(self.last('address.save_link'), dict(action='address.save_link', url=link, method='GET', interval=60, allow_http=False))
        self.assertNotIn('private-link', self.page.content())
        self.assertEqual(mobile.locator('#ob-mobile-link').input_value(), '')

        self.page.locator('#ob-modem > summary').click()
        modem = self.page.locator('#ob-modem')
        expect(modem.locator('#ob-modem-password')).to_be_hidden()
        modem.locator('#ob-modem-kind').select_option('keenetic')
        modem.locator('#ob-modem-interface').fill('UsbLte0')
        modem.locator('#ob-modem-password').fill('router-pass')
        modem.get_by_role('button', name='See what will change').click()
        run = modem.locator('#ob-modem-run')
        expect(modem.locator('#ob-modem-review')).to_contain_text('10 to 60 seconds')
        expect(modem.locator('#ob-modem-review')).to_contain_text('Everybody who uses this router')
        expect(run).to_be_disabled()
        modem.locator('#ob-modem-agree').check()
        expect(run).to_be_enabled()
        self.assertEqual(self.last('modem.preview'), dict(action='modem.preview', kind='keenetic', allow_main=True,
                                                          options=dict(interface='UsbLte0', password='router-pass')))
        run.click()
        expect(modem.locator('#ob-modem-message')).to_contain_text('too early')
        self.assertEqual(self.last('modem.change')['confirm'], 'alone')

        self.page.locator('#ob-cloud > summary').click()
        cloud = self.page.locator('#ob-cloud')
        expect(cloud.locator('#ob-cloud-unfinished')).to_contain_text('Hetzner')
        cloud.get_by_role('button', name='Finish it').click()
        expect(cloud.locator('#ob-cloud-unfinished')).to_be_hidden()
        self.assertEqual(self.last('cloud.recover')['provider'], 'hetzner')
        cloud.locator('#ob-cloud-provider').select_option('scaleway')
        cloud.locator('#ob-cloud-server').fill('my-server')
        cloud.locator('#ob-cloud-place').fill('fr-par-1')
        cloud.locator('#ob-cloud-token').fill('cloud-secret-token')
        cloud.get_by_role('button', name='See what will change').click()
        plan, run = cloud.locator('#ob-cloud-review'), cloud.locator('#ob-cloud-run')
        for text in ('€0.50 a month', '203.0.113.5 will be deleted', 'The server will restart'):
            expect(plan).to_contain_text(text)
        self.assertEqual(self.last('cloud.save_token'), dict(action='cloud.save_token', provider='scaleway', token='cloud-secret-token'))
        self.assertEqual(self.last('cloud.preview'), dict(action='cloud.preview', provider='scaleway', place='fr-par-1', server='my-server', keep_old=False))
        self.assertEqual(cloud.locator('#ob-cloud-token').input_value(), '')
        self.assertNotIn('cloud.rotate', self.stub.actions())
        expect(run).to_be_disabled()
        # Another server in the form makes the shown plan worthless.
        cloud.locator('#ob-cloud-server').fill('my-server-2')
        expect(plan).to_be_hidden()
        cloud.get_by_role('button', name='See what will change').click()
        cloud.locator('#ob-cloud-agree').check()
        run.click()
        expect(cloud.locator('#ob-cloud-message')).to_contain_text('now has the address 203.0.113.8')
        expect(cloud.locator('#ob-cloud-message')).to_contain_text('may cost money: 203.0.113.6')
        self.assertEqual(self.last('cloud.rotate')['confirm'], 'confirm-cloud')

    def test_programs_run_only_after_their_sum_was_compared(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, last=passed(20)), node(2, kind='hysteria2', transport='udp', security='tls')]
        self.open()
        psiphon = self.section('psiphon')
        expect(psiphon.locator('#ob-psiphon-start')).to_be_disabled()
        psiphon.locator('#ob-psiphon-program').fill('/opt/ConsoleClient')
        expect(psiphon.locator('#ob-psiphon-start')).to_be_disabled()
        psiphon.locator('#ob-psiphon-config').fill('/opt/psiphon.json')
        psiphon.locator('#ob-psiphon-region').select_option('CA')
        psiphon.locator('#ob-psiphon-start').click()
        expect(psiphon.locator('#ob-psiphon-sum')).to_have_text('ab' * 32)
        fields = dict(action='psiphon.start', program='/opt/ConsoleClient', config='/opt/psiphon.json', region='CA')
        self.assertEqual(self.last('psiphon.start'), fields)
        psiphon.get_by_role('button', name='They are the same, start').click()
        expect(psiphon.locator('#ob-psiphon-message')).to_contain_text('now in your list of keys')
        self.assertEqual(self.last('psiphon.start'), fields | dict(sha256='ab' * 32))
        psiphon.locator('#ob-psiphon-message').get_by_role('button', name='Connect').click()
        expect(self.page.locator('#ob-state')).to_contain_text('Connected')
        self.assertEqual(self.last('select')['id'], 'n700')

        self.section('last')
        self.page.locator('#ob-tunnel > summary').click()
        tunnel = self.page.locator('#ob-tunnel')
        tunnel.locator('#ob-tunnel-domain').fill('t.example.org')
        tunnel.locator('#ob-tunnel-key').fill('0f' * 32)
        tunnel.locator('#ob-tunnel-program').fill('/opt/dnstt-client')
        tunnel.get_by_role('button', name='Turn on').click()
        tunnel.get_by_role('button', name='They are the same, start').click()
        expect(tunnel.locator('#ob-tunnel-message')).to_contain_text('now in your list of keys')
        self.assertEqual(self.last('tunnel.start'), dict(
            action='tunnel.start', domain='t.example.org', public_key='0f' * 32, resolver='https://1.1.1.1', transport='doh', kind='socks',
            program='/opt/dnstt-client', sha256='ab' * 32))
        tunnel.locator('#ob-tunnel-stop').click()
        tunnel.locator('#ob-tunnel-server > summary').click()
        tunnel.locator('#ob-tunnel-address').fill('203.0.113.9')
        tunnel.get_by_role('button', name='Show the steps').click()
        expect(tunnel.locator('#ob-tunnel-plan')).to_have_text('NS t.example.org <script>')
        self.assertEqual(self.last('tunnel.server_plan'), dict(action='tunnel.server_plan', domain='t.example.org', address='203.0.113.9', kind='socks'))

        self.page.locator('#ob-turn > summary').click()
        turn = self.page.locator('#ob-turn')
        turn.locator('#ob-turn-url').fill('turn:turn.test:3478')
        turn.locator('#ob-turn-username').fill('me')
        turn.locator('#ob-turn-password').fill('turn-pass')
        turn.get_by_role('button', name='Turn on').click()
        # A relay without an allocation is not called a success.
        expect(turn.locator('#ob-turn-now')).to_contain_text('did not accept')
        self.assertEqual({key: self.last('turn.start')[key] for key in ('id', 'url', 'username', 'password')},
                         dict(id='n2', url='turn:turn.test:3478', username='me', password='turn-pass'))
        self.assertEqual(turn.locator('#ob-turn-password').input_value(), '')
        turn.locator('#ob-turn-stop').click()
        expect(turn.locator('#ob-turn-form')).to_be_visible()

    def test_helper_sees_the_target_and_a_changed_tor_is_asked_about(self):
        from playwright.sync_api import expect
        self.stub.state['tools']['tor']['available'] = True
        self.stub.replies['entry.task'] = dict(ok=True, target=dict(address='203.0.113.4', port=443, names=['ya.ru']), sites=[], control=[])
        self.stub.replies['entry.answer_task'] = dict(ok=True, answer='pwb://answer')
        self.stub.replies['entry.state'] = dict(ok=True, entry=dict(step=None))
        questions = []
        self.page.on('dialog', lambda dialog: (questions.append(dialog.message), dialog.dismiss() if len(questions) == 1 else dialog.accept()))
        self.open()
        area = self.fold('entry', 'entry-help')
        for sent in (0, 1):
            area.locator('#ob-entry-task').fill('pwb://task')
            area.get_by_role('button', name='Check').click()
            self.until(f'!document.querySelector("#ob-entry-help").hasAttribute("data-ob-busy")')
            self.assertEqual(self.stub.actions().count('entry.answer_task'), sent)
        # The address that is really contacted comes first: anybody can write a well-known name.
        self.assertIn('203.0.113.4:443 (under the name ya.ru)', questions[0])
        expect(area.locator('#ob-entry-help-message')).to_contain_text('The answer is ready')

        def refuse(body):
            self.stub.state['events'].append(dict(at=1790000300, code='tor_ready' if body.get('approve') else 'tor_changed', name=None))
            return dict(ok=True)
        self.stub.replies['tor.start'] = refuse
        tor = self.section('tor')
        tor.locator('#ob-tor-start').click()
        expect(tor.locator('#ob-tor-message')).to_contain_text('Did you update it?')
        tor.get_by_role('button', name='Yes, use the new one').click()
        expect(tor.locator('#ob-tor-message')).to_be_empty()
        self.assertIs(self.last('tor.start')['approve'], True)

    def turn_on_without_a_server(self):
        self.stub.replies['desync.find'] = dict(ok=True, code='found', strategy='split-first')
        self.stub.state['tools']['desync'] = dict(running=True, port=5555, strategy='split-first')
        area = self.section('desync')
        area.locator('#ob-desync-host').fill('https://www.blocked.test/page')
        area.get_by_role('button', name='Find a way').click()
        return area

    def test_a_key_added_after_the_way_without_a_server_serves_every_site(self):
        from playwright.sync_api import expect
        self.open()
        area = self.turn_on_without_a_server()
        area.locator('#ob-desync-message').get_by_role('button', name='Use for the browser and most programs').click()
        state, note, button = (self.page.locator('#ob-' + name) for name in ('state', 'note', 'connect'))
        expect(state).to_have_text('On, without a server')
        expect(note).to_contain_text('blocked.test')
        expect(note).to_contain_text('your own address')
        expect(area.locator('#ob-desync-message')).to_have_text('On for the browser and most programs. Nothing has to be set in the browser.')
        saved, start = self.last('save_options'), self.last('start')
        self.assertEqual((saved['mode'], saved['use_desync'], saved['domains']), ('all', True, ['blocked.test']))
        self.assertEqual((start['mode'], start['remember'], start['system_proxy']), ('blocked', False, True))
        # Off and on again from the main card, also after a restart.
        button.click()
        expect(state).to_have_text('Not connected')
        self.page.reload()
        expect(note).to_contain_text('Can open without a server')
        self.stub.calls.clear()
        button.click()
        expect(state).to_have_text('On, without a server')
        self.assertEqual((self.last('start')['mode'], self.last('start')['remember']), ('blocked', False))
        invite = self.section('invite')
        invite.locator('textarea').fill('Hello! Here is the invitation:\n' + INVITE + '\nhugs')
        invite.get_by_role('button', name='Add').click()
        message = invite.locator('#ob-invite-message')
        expect(message).to_contain_text('Servers added: 1. Lines not recognized: 2.')
        expect(message).to_contain_text('servers are used only for')
        message.get_by_role('button', name='Use my servers for all sites').click()
        expect(state).to_have_text('Connected. You can open sites')
        expect(note).to_contain_text('Through \u2068Mine')
        self.assertEqual(self.last('start')['mode'], 'all')
        self.assertNotIn('remember', self.last('start'))

    def test_a_saved_list_of_sites_is_named_on_the_main_card(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.state['options'] = dict(mode='blocked', domains=['a.test', 'b.test', 'c.test', 'd.test'])
        self.open()
        note = self.page.locator('#ob-note')
        expect(note).to_contain_text('They will be used only for \u2068a.test, b.test, c.test + 1')
        self.page.locator('#ob-connect').click()
        expect(self.page.locator('#ob-state')).to_have_text('Connected, but only for the chosen sites')
        expect(note).to_contain_text('Everything else opens directly')
        self.page.locator('#ob-all-sites').click()
        expect(self.page.locator('#ob-state')).to_have_text('Connected. You can open sites')
        expect(self.page.locator('#ob-all-sites')).to_be_hidden()

    def test_a_packed_component_is_no_download_and_no_question(self):
        from playwright.sync_api import expect
        self.stub.state['core'].update(installed=False, version=None, download_bytes=0)
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.open()
        expect(self.page.locator('#ob-connect')).to_have_text('Connect')
        self.section('keys').get_by_role('button', name='Use · Mine').click()
        expect(self.page.locator('#ob-state')).to_have_text('Connected. You can open sites')
        self.assertEqual([name for name in self.stub.actions() if name in ('core.install', 'start')], ['core.install', 'start'])
        self.stub.state['core'].update(version='v1.19.35')
        self.page.reload()
        self.page.locator('#ob-facts summary').click()
        expect(self.page.locator('#ob-facts')).to_contain_text('mihomo (GPL-3.0)')
        expect(self.page.locator('#ob-core-source')).to_have_attribute(
            'href', 'https://github.com/MetaCubeX/mihomo/tree/v1.19.35')

    def test_no_download_starts_without_its_size_on_the_button(self):
        from playwright.sync_api import expect
        self.stub.state['core'].update(installed=False)
        self.stub.blocked = True
        self.open()
        area = self.turn_on_without_a_server()
        area.locator('#ob-desync-message').get_by_role('button', name='Use for the browser and most programs · download 14 MB').click()
        message = self.page.locator('#ob-main-message')
        expect(message.get_by_role('button', name='Download and connect (14 MB)')).to_be_visible()
        expect(self.page.locator('#ob-core-file')).to_be_visible()
        # A file from somebody else continues what was started, also without a key.
        self.page.locator('#ob-core-file-input').set_input_files(dict(name='core.gz', mimeType='application/gzip', buffer=CORE))
        self.page.locator('#ob-core-file-form button').click()
        expect(self.page.locator('#ob-state')).to_have_text('On, without a server')

        self.stub.state['core'].update(installed=False)
        self.stub.state['session'].update(running=False, phase='stopped', current=None)
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.blocked = False
        self.page.reload()
        self.stub.calls.clear()
        self.section('keys').get_by_role('button', name='Use · Mine').click()
        expect(message).to_contain_text('needs one more part of the app, 14 MB')
        self.assertNotIn('core.install', self.stub.actions())
        message.get_by_role('button', name='Download and connect (14 MB)').click()
        expect(self.page.locator('#ob-state')).to_have_text('Connected. You can open sites')
        self.assertEqual(self.last('start')['strategy'], 'manual')

    def test_a_lost_connection_says_what_happens_to_sites(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.connected()
        self.open()
        note, add, why = (self.page.locator('#ob-' + name) for name in ('note', 'lost-add', 'lost-why'))
        expect(add).to_be_hidden()
        self.stub.state['session'].update(phase='reconnecting', current=None, system_proxy=False)
        expect(note).to_contain_text('No server answers now')
        expect(note).to_contain_text('sites open directly, without protection')
        expect(why).to_be_visible()
        self.stub.state['session'].update(system_proxy=True)
        expect(note).to_contain_text('sites do not open')
        # The emergency stop promises nothing once somebody else has taken the settings away.
        self.stub.state['session'].update(phase='blocked', kill_switch=True)
        expect(self.page.locator('#ob-state')).to_have_text('Internet is paused')
        self.stub.state['session'].update(system_proxy=False)
        expect(self.page.locator('#ob-state')).to_contain_text('Connection lost')
        expect(note).to_contain_text('without protection')
        self.stub.state['session'].update(phase='reconnecting')
        self.stub.state['events'].append(dict(at=1790000400, code='offline', name=None))
        expect(note).to_contain_text('no internet right now')
        expect(add).to_be_hidden()

    def test_advice_without_a_key_leads_to_ways_without_a_key(self):
        from playwright.sync_api import expect
        everything = ('use_node use_tcp_node use_reality cdn_front chain dns_tunnel turn_relay desync encrypted_dns').split()
        self.stub.replies['diagnose'] = dict(ok=True, code='ip_blocked', confidence='high', evidence=[], advice=[dict(action=name) for name in everything])
        self.open()
        area = self.section('why')

        def ask(host):
            area.locator('#ob-host').fill(host)
            area.locator('#ob-why-run').click()
            return area.locator('#ob-why-result')
        result = ask('news.test')
        # Two suggestions that end at the same button are one for the reader.
        expect(result.locator('.ob-fix')).to_have_count(2)
        self.assertEqual(result.locator('.ob-fix button').evaluate_all('rows => rows.map(row => row.textContent)'),
                         ['Ways without my own server', 'Open a site without a server'])
        result.locator('.ob-fix button').first.click()
        expect(self.page.locator('#ob-free > summary')).to_be_focused()
        self.stub.replies['diagnose'] = dict(ok=True, code='site_refused', confidence='high', evidence=[], advice=[dict(action='change_exit_ip')])
        expect(ask('country.test').locator('.ob-fix')).to_contain_text('does not like your address')
        found = [dict(probe='system', stage='dns', outcome='not_found'), dict(probe='doh', stage='dns', outcome='nxdomain')]
        self.stub.replies['diagnose'] = dict(ok=True, code='unknown', confidence='low', evidence=found, advice=[dict(action='use_node')])
        result = ask('newss.test')
        expect(result).to_contain_text('probably misspelled')
        expect(result.locator('.ob-fix')).to_have_count(0)
        self.stub.replies['desync.find'] = dict(ok=False, code='dns_not_found')
        desync = self.section('desync')
        desync.locator('#ob-desync-host').fill('newss.test')
        desync.get_by_role('button', name='Find a way').click()
        expect(desync.locator('#ob-desync-message')).to_contain_text('probably misspelled')
        address = self.section('ip')
        address.locator('#ob-ip-run').click()
        expect(address.locator('#ob-ip-message')).to_contain_text('Sites now see your own address')
        address.get_by_role('button', name='Ways without my own server').click()
        expect(self.page.locator('#ob-free > summary')).to_be_focused()

    def test_a_public_server_is_marked_and_has_no_name_of_its_own(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='My safe server', source='public', last=passed(20))]
        self.stub.state['options'] = dict(allow_public=True)
        self.stub.connected()
        self.open()
        expect(self.page.locator('#ob-public-mark')).to_have_text('Free, a stranger’s')
        expect(self.page.locator('#ob-note')).to_contain_text('Through \u2068a public server')
        expect(self.page.locator('#ob-note')).to_contain_text('do not enter passwords')
        self.assertNotIn('My safe server', self.page.locator('#ob-hero').inner_text())
        self.section('ip')
        self.assertNotIn('My safe server', self.page.locator('#ob-ip-now').inner_text())

    def test_a_revoked_invitation_cannot_be_copied(self):
        from playwright.sync_api import expect
        guests = [dict(id='g1', name='Guest 1', used=0, expires=None, status='active', outdated=False),
                  dict(id='g2', name='Guest 2', used=0, expires=None, status='active', outdated=True)]
        self.stub.replies['sharing.preview'] = dict(ok=True, ports=['8443/tcp'], warnings=[], sees=[], blocked=[], confirm='c')

        def start(body):
            self.stub.state['tools']['sharing'] = dict(running=True, guests=len(guests), used=0, list=guests)
            return dict(ok=True, invite='both links', invites=[dict(id=row['id'], name=row['name'], links=[]) for row in guests])

        def revoke(body):
            guests[:] = [row for row in guests if row['id'] != body['guest']]
            self.stub.state['tools']['sharing'].update(guests=len(guests))
            return dict(ok=True)

        def stop(body):
            self.stub.state['tools']['sharing'] = dict(running=False, guests=0, used=0)
            return dict(ok=True)
        self.stub.replies.update({'sharing.start': start, 'sharing.revoke': revoke, 'sharing.stop': stop})
        self.open()
        area, copy = self.section('help'), self.page.locator('#ob-help-copy')
        area.locator('#ob-help-preview').click()
        expect(area.locator('#ob-help-ports')).to_contain_text('on this computer and on your router: 8443/tcp')
        area.locator('#ob-help-agree').check()
        area.locator('#ob-help-start').click()
        expect(copy).to_be_visible()
        expect(area.locator('#ob-help-list')).to_contain_text('earlier invitation no longer works')
        area.get_by_role('button', name='Turn off · Guest 1').click()
        expect(copy).to_be_hidden()
        area.get_by_role('button', name='Turn off · Guest 2').click()
        expect(area.locator('#ob-help-now')).to_contain_text('Nobody is invited now')
        area.get_by_role('button', name='Invite somebody new').click()
        expect(area.locator('#ob-help-review')).to_be_visible()
        self.assertEqual(self.stub.actions()[-2:], ['sharing.stop', 'sharing.preview'])

    def test_names_reasons_and_full_stops_in_other_languages(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='Friend UDP', last=dict(ok=False, latency_ms=None, code='auth', at=1790000000))]
        self.stub.replies['start'] = dict(ok=False, code='no_working_node')
        self.stub.replies['diagnose'] = dict(ok=True, code='site_rate_limited', confidence='high', evidence=[],
                                             advice=[dict(action='wait_retry_after', seconds=90)])
        self.page.add_init_script("localStorage.setItem('proxy-workbench-lang', 'de')")
        self.open()
        expect(self.section('keys').locator('.ob-node').first).to_contain_text('Freund (UDP)')
        self.page.locator('#ob-connect').click()
        # Every server refused the key, so the network is not to blame.
        words = self.page.evaluate("uiLabel('unblock.err.auth')")
        expect(self.page.locator('#ob-main-message')).to_contain_text(words)
        area = self.section('why')
        area.locator('#ob-host').fill('news.test')
        area.locator('#ob-why-run').click()
        expect(area.locator('.ob-fix p').first).to_contain_text('2 Min.')
        self.assertNotIn('..', area.locator('.ob-fix p').first.inner_text())

    def test_a_closed_or_restarted_app_is_not_called_connected(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.connected()
        self.open()
        state, message = self.page.locator('#ob-state'), self.page.locator('#ob-main-message')
        expect(state).to_have_text('Connected. You can open sites')
        self.stub.gone = 'closed'
        expect(state).to_have_text('Could not get the state')
        expect(self.page.locator('#ob-note')).to_contain_text('not known whether the connection works')
        self.assertEqual(self.page.locator('#ob-hero').get_attribute('data-phase'), 'error')
        self.stub.gone = 'restarted'
        expect(message).to_contain_text('Reload the page.')
        expect(state).to_have_text('Could not get the state')
        self.stub.gone = None
        message.get_by_role('button', name='Reload the page').click()
        expect(state).to_have_text('Connected. You can open sites')

    def test_when_the_application_is_gone_only_its_own_message_stays(self):
        from playwright.sync_api import expect
        self.context.add_init_script("localStorage.setItem('proxy-workbench-lang', 'de');")      # A state, not an English sentence.
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(80))]
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code='nothing_worked', network=None, installing=False, address_open=False)
        self.open()
        message, helps, own = (self.page.locator('#ob-' + name) for name in ('main-message', 'helps', 'home-own'))
        again, ask = self.page.locator('#ob-again'), message.locator('.ob-actions button')
        expect(again).to_be_visible()
        expect(helps).to_be_visible()
        # Neither another search nor another network helps now. One button asks the application itself.
        self.stub.gone = 'closed'
        self.page.evaluate("showTab('scan'); showTab('unblock')")
        for _ in range(2):
            expect(message).to_contain_text('Server ist nicht erreichbar')
            expect(ask).to_have_count(1)
            for other in (again, helps, own):
                expect(other).to_be_hidden()
            ask.click()
        # It answers again, and its own trouble has the usual ways out.
        self.stub.gone = None
        ask.click()
        expect(again).to_be_visible()
        expect(helps).to_be_visible()
        expect(own).to_be_hidden()
        # A page that has never got an answer has no home screen, so it offers nothing of it.
        self.stub.gone = 'closed'
        self.page.reload()
        expect(message).to_contain_text('Server ist nicht erreichbar')
        for other in (again, helps, own, self.page.locator('#ob-tile-country')):
            expect(other).to_be_hidden()

    def test_text_that_is_no_key_does_not_block_the_saved_keys(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='Mine', kind='ss', security='none', last=passed(20))]
        self.stub.state['events'] = [dict(at=1790000000, code='system_proxy_restored', name=None)]
        self.open()
        self.page.locator('#ob-more-keys-summary').click()
        self.page.locator('#ob-text').fill('my key')
        self.page.locator('#ob-add-run').click()
        expect(self.page.locator('#ob-main-message')).not_to_be_empty()
        self.page.locator('#ob-connect').click()
        expect(self.page.locator('#ob-state')).to_have_text('Connected. You can open sites')
        self.page.locator('#ob-facts > summary').click()
        # Shadowsocks has no TLS around it and still encrypts everything.
        expect(self.page.locator('#ob-facts-list')).to_contain_text('built into the key')
        expect(self.section('log')).to_contain_text('previous settings are back')
        expect(self.section('routes')).to_contain_text('Only sites from my list')

    def test_download_has_one_cancel_and_a_true_headline(self):
        from playwright.sync_api import expect
        self.stub.state['core'].update(installed=False)
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.steps = 5
        self.open()
        self.page.locator('#ob-connect').click()
        expect(self.page.locator('#ob-state')).to_have_text('Downloading a part of the app…')
        expect(self.page.locator('#ob-main').get_by_role('button', name='Cancel')).to_have_count(1)
        expect(self.page.locator('#ob-state')).to_have_text('Connected. You can open sites', timeout=20000)
        self.stub.state['session'].update(running=False, phase='stopped', current=None)
        self.stub.replies['start'] = dict(ok=False, code='core_timeout')
        self.page.reload()
        self.page.locator('#ob-connect').click()
        expect(self.page.locator('#ob-main-message')).to_contain_text('started too slowly')

    def test_the_card_follows_what_the_service_says_about_sites(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.state['without_server'] = dict(domains=['blocked.test'])
        self.stub.state['options'] = dict(system_proxy=True)
        self.stub.connected()
        session = self.stub.state['session']
        session.update(way='without_server', mode='blocked', domains=['blocked.test'], sites='connection', current=None, code='auth')
        self.open()
        state, note = self.page.locator('#ob-state'), self.page.locator('#ob-note')
        # A key is there and was refused, so the sites go on without a server.
        expect(state).to_have_text('On, without a server')
        expect(note).to_contain_text('The server did not accept the login')
        session.update(way='key', mode='blocked', domains=['one.test'], code=None, current=dict(id='n1', name='Mine', latency_ms=20, source='personal', tool=None))
        expect(state).to_have_text('Connected, but only for the chosen sites')
        expect(note).to_contain_text('one.test')
        session.update(way='public', mode='all', current=dict(id='x', name='Free VIP', latency_ms=20, source='public', tool=None))
        expect(self.page.locator('#ob-public-mark')).to_be_visible()
        expect(note).not_to_contain_text('Free VIP')
        session.update(way='key', current=dict(id='t', name='DNS tunnel', latency_ms=20, source='personal', tool='tunnel'), sites='direct', system_proxy=False,
                       system_proxy_holder='gateway')
        expect(state).to_have_text('Your browser goes past the VPN')
        expect(note).to_contain_text('Another part of this app')
        session.update(way=None, phase='reconnecting', current=None, sites='closed', code='auth', system_proxy=True, system_proxy_holder=None)
        expect(note).to_contain_text('The server did not accept the login')
        expect(note).to_contain_text('sites do not open')
        session.update(sites='direct', system_proxy=False)
        expect(note).to_contain_text('without protection')

    def test_saved_things_and_programs_are_remembered_by_the_service(self):
        from playwright.sync_api import expect
        from proxy_workbench.unblock.service import actions as service_actions, jobs as service_jobs  # noqa: F401
        if 'programs.choose' not in service_jobs.ACTIONS:
            self.skipTest('the service does not have these actions yet')
        self.stub.state['saved'] = dict(address_link=True, cloud=['hetzner'], programs=dict(psiphon=None, tunnel=None, volunteer=dict(path='/opt/snowflake')))
        found = {'psiphon': ['/opt/ConsoleClient']}
        self.stub.replies['programs.find'] = lambda body: dict(ok=True, found=found.get(body['program'], []))
        self.stub.replies['programs.choose'] = dict(ok=True, path='/opt/psiphon.json')
        self.stub.replies['cloud.servers'] = dict(ok=True, servers=[dict(id='7', name='my-server', location='fsn1', running=True, addresses=['203.0.113.5'])])
        self.stub.replies['sharing.preview'] = dict(ok=True, ports=['443/tcp', '8443/tcp'], router=['443/tcp'], computer=['8443/tcp'], warnings=[], sees=[],
                                                    blocked=[], confirm='c')
        self.open()
        psiphon = self.section('psiphon')
        expect(psiphon.locator('#ob-psiphon-program')).to_have_value('/opt/ConsoleClient')
        # One search after the other: the service refuses two at once.
        self.page.wait_for_timeout(300)
        self.assertEqual([call['program'] for call in self.stub.calls if call['action'] == 'programs.find'][:2], ['psiphon', 'psiphon_config'])
        psiphon.locator('#ob-psiphon-config-choose').click()
        expect(psiphon.locator('#ob-psiphon-config')).to_have_value('/opt/psiphon.json')
        self.assertEqual(self.last('programs.choose')['program'], 'psiphon_config')
        expect(psiphon.locator('#ob-psiphon-start')).to_be_enabled()
        mobile = self.fold('ip', 'mobile')
        expect(mobile).to_contain_text('The link is saved')
        mobile.get_by_role('button', name='Forget the link').click()
        self.page.locator('#ob-cloud > summary').click()
        cloud = self.page.locator('#ob-cloud')
        expect(cloud).to_contain_text('access key of this provider is saved')
        cloud.get_by_role('button', name='Show my servers').click()
        expect(cloud.locator('#ob-cloud-message')).to_contain_text('Servers found: 1')
        self.assertEqual(cloud.locator('#ob-cloud-servers option').evaluate_all('rows => rows.map(row => row.value)'), ['my-server'])
        self.assertIn('address.forget_link', self.stub.actions())
        area = self.section('help')
        area.locator('#ob-help-preview').click()
        expect(area.locator('#ob-help-ports')).to_have_text('Ports that will open on this computer: 8443/tcp. On the router: 443/tcp.')
        self.assertEqual((self.last('sharing.preview')['title'], self.last('sharing.preview')['names']), ('Friend', ['Guest 1']))
        self.stub.state['tools']['sharing'] = dict(running=True, guests=0, used=0, list=[], revoked=[dict(id='g1', name='Guest 1')])
        self.stub.replies['sharing.add_guest'] = dict(ok=True, guest='g2', name='Guest 2', invite='new link', expires=None)
        self.page.reload()
        area = self.section('help')
        area.get_by_role('button', name='Invite somebody new').click()
        expect(area.locator('#ob-help-message')).to_contain_text('Copy the invitation')
        self.assertEqual(self.last('sharing.add_guest')['name'], 'Guest 2')
        self.assertNotIn('sharing.stop', self.stub.actions())

    def new_actions(self):
        """Requests that the service of this tree does not know yet are allowed here, and only here."""
        from contextlib import contextmanager

        @contextmanager
        def allowed():
            before = len(self.stub.refused)
            yield
            self.stub.refused[before:] = [row for row in self.stub.refused[before:] if row[1] != 'unknown_action']
        return allowed()

    def needs(self, action, *fields):
        """Skip while the service of this tree does not take these requests of the page yet."""
        from proxy_workbench.unblock.service import actions as service_actions, jobs as service_jobs  # noqa: F401
        known = service_jobs.ACTIONS.get(action)
        if known is None or set(fields) - set(known.fields):
            self.skipTest(f'the service does not have {action} {" ".join(fields)} yet')

    def test_encrypted_dns_is_not_off_before_the_profile_is_gone(self):
        from playwright.sync_api import expect
        state = dict(ok=True, state='on', method='profile', choice=None, removing=False)
        self.stub.replies['dns.status'] = lambda body: state

        def restore(body):
            state.update(state='waiting_for_user', removing=True)
            return dict(ok=True, state='waiting_for_user', kept=[])
        self.stub.replies['dns.restore'] = restore
        self.open()
        area = self.section('dns')
        switch, message = area.get_by_role('switch'), area.locator('#ob-dns-message')
        expect(switch).to_be_checked()
        for _ in range(2):
            switch.click() if _ == 0 else self.page.reload()
            area = self.section('dns') if _ else area
            expect(message).to_contain_text('remove the profile in System Settings')
            expect(message).not_to_contain_text('Off.')
            expect(switch).to_be_checked()
        state.update(state='off', removing=None)
        self.page.reload()
        self.section('dns')
        expect(switch).not_to_be_checked()
        expect(message).to_be_empty()
        # A profile that still has to be installed is not on either.
        state.update(state='waiting_for_user', removing=False)
        self.page.reload()
        self.section('dns')
        expect(message).to_contain_text('find the new profile and install it')
        expect(switch).not_to_be_checked()
        self.stub.replies['dns.preview'] = dict(ok=False, code='write_failed')
        switch.click()
        expect(message).to_contain_text('The DNS settings of the computer did not change')

    def test_a_received_file_a_wrong_task_and_other_apps_are_explained(self):
        from playwright.sync_api import expect
        self.open()
        self.page.locator('#ob-have-file').click()
        expect(self.page.locator('#ob-receive-file')).to_be_focused()
        self.page.locator('#ob-receive-file').set_input_files(dict(name='gift.pwopen', mimeType='application/octet-stream', buffer=b'gift'))
        self.stub.replies['handoff.open'] = dict(ok=False, code='password_required')
        self.page.locator('#ob-receive-form button').click()
        expect(self.page.locator('#ob-receive-message')).to_contain_text('Enter the password you were told')
        self.stub.replies['entry.state'] = dict(ok=True, entry=dict(step=None))
        self.stub.replies['entry.task'] = dict(ok=False, code='invalid_task')
        task = self.fold('entry', 'entry-help')
        task.locator('#ob-entry-task').fill('hello')
        task.get_by_role('button', name='Check').click()
        expect(task.locator('#ob-entry-help-message')).to_contain_text('This is not a task')

        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.replies['share.clients'] = dict(ok=True, clients=[
            dict(id='karing@ios', name='Karing', platform='ios', install_url='https://apps.apple.com/app/id1'),
            dict(id='happ@desktop', name='Happ', platform='desktop', install_url='https://github.com/x')])
        self.stub.replies['share'] = lambda body: (dict(ok=False, code='unsupported_by_client') if body['client'] == 'karing@ios' else
                                                   dict(ok=True, links=[SECRET], qr_svg=QR, file=None, deeplink=None, skipped=[]))
        self.page.reload()
        phone = self.other_apps()
        phone.locator('#ob-phone-run').click()
        expect(phone.locator('#ob-phone-message')).to_contain_text('Choose another app')
        phone.locator('#ob-phone-app').select_option('happ@desktop')
        phone.locator('#ob-phone-run').click()
        expect(phone.locator('#ob-phone-step')).to_contain_text('nothing to scan')
        expect(phone.locator('#ob-phone-qr')).to_be_hidden()
        expect(phone.locator('#ob-phone-steps li')).to_have_count(2)
        expect(phone.locator('#ob-phone-copy')).to_be_visible()

    def test_what_our_own_check_has_seen_stands_beside_an_application(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        proof = dict(version='2.3.15', opens=['vless', 'hysteria2'], ways=['link'], checked='2027-01-02')
        self.stub.replies['share.clients'] = dict(ok=True, clients=[
            dict(id='v2rayng', name='v2rayNG', platform='android', install_url='https://github.com/x', proof=proof),
            dict(id='happ@android', name='Happ', platform='android', install_url='https://github.com/y', proof=None)])
        self.open()
        phone = self.other_apps()
        line = phone.locator('#ob-phone-proof')
        expect(line).to_have_text('Our own check on January 2, 2027: v2rayNG 2.3.15 opened a page through an own server with these keys: '
                                  'VLESS, Hysteria 2. Your version or your network may differ.')
        phone.locator('#ob-phone-app').select_option('happ@android')
        expect(line).to_be_hidden()             # Where nobody has looked, nothing is said.

    def test_the_interface_alone_offers_no_connection(self):
        from playwright.sync_api import expect
        self.stub.replies['state'] = dict(ok=False, code='disabled')
        self.page.goto(self.url + '#unblock')
        expect(self.page.locator('#ob-main-message')).to_contain_text('not available in the current mode')
        for name in ('hero', 'first', 'why', 'free'):
            expect(self.page.locator('#ob-' + name)).to_be_hidden()

    def test_free_proxies_are_found_checked_and_connected(self):
        from playwright.sync_api import expect
        self.needs('proxies.find', 'site')
        self.stub.steps = 3
        tools = self.stub.state['tools']
        tools['proxies'] = dict(fresh=0, usable=0, checked_at=None, used=0, finding=False)

        def find(body):
            return self.stub.job('proxies.find', lambda: None, dict(found=40))

        def use(body):
            def done():
                self.stub.state['nodes'] = [node(50, name='VIP', server='203.0.113.77', source='public', last=passed(300))]
                tools['proxies'].update(fresh=5, usable=5, checked_at=1790000000, used=5)
            return self.stub.job('proxies.use', done, dict(added=5, tested=40, working=5))
        self.stub.replies.update({'proxies.find': find, 'proxies.use': use})
        self.open()
        area = self.section('proxies')
        run, steps = area.locator('#ob-proxies-run'), area.locator('#ob-proxies-steps')
        expect(run).to_be_disabled()
        area.locator('#ob-proxies-agree').check()
        area.locator('#ob-proxies-site').fill('news.test')
        run.click()
        expect(steps.locator('.ob-now')).to_contain_text('Checking which ones work: ')
        expect(self.page.locator('#ob-state')).to_have_text('Connected. You can open sites', timeout=20000)
        self.assertEqual([name for name in self.stub.actions() if name in ('proxies.find', 'proxies.use', 'start')], ['proxies.find', 'proxies.use', 'start'])
        self.assertEqual(self.last('proxies.find'), dict(action='proxies.find', consent=True, site='news.test'))
        self.assertEqual((self.last('start')['allow_public'], self.last('start')['only']), (True, 'found'))
        expect(area.locator('#ob-proxies-now')).to_contain_text('203.0.113.77')
        expect(self.page.locator('#ob-public-mark')).to_be_visible()
        expect(steps).to_be_hidden()
        tools['proxies']['low'] = True
        expect(self.page.locator('#ob-note')).to_contain_text('Few checked proxies are left')
        expect(self.page.locator('#ob-more-proxies')).to_be_visible()
        self.page.locator('#ob-connect').click()
        self.stub.calls.clear()
        area.get_by_role('button', name='Connect through the 5 already checked').click()
        expect(self.page.locator('#ob-state')).to_have_text('Connected. You can open sites', timeout=20000)
        self.assertNotIn('proxies.find', self.stub.actions())
        self.stub.replies['proxies.use'] = dict(ok=True, added=0, tested=3, working=0)
        self.page.locator('#ob-connect').click()
        run.click()
        expect(area.locator('#ob-proxies-message')).to_contain_text('No free proxy that works was found', timeout=20000)

    def test_chosen_sites_decide_whether_the_connection_is_made(self):
        from playwright.sync_api import expect
        self.needs('start', 'must_open')
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.state['options'] = dict(must_open=[])
        self.open()
        must, message = self.page.locator('#ob-must'), self.page.locator('#ob-must-message')
        must.locator('summary').click()
        must.locator('textarea').fill('\n'.join(f's{number}.test' for number in range(9)))
        must.get_by_role('button', name='Save').click()
        expect(message).to_contain_text('at most 8')
        # What is typed counts without a separate press on "Save".
        must.locator('textarea').fill('https://news.test/a\nmail.test')
        self.stub.replies['start'] = lambda body: self.stub.state['session'].update(
            running=True, phase='starting', checks=[dict(site='news.test', ok=True, code=None), dict(site='mail.test', ok=None, code=None)]) or dict(ok=True)
        self.stub.connected = lambda: None
        self.page.locator('#ob-connect').click()
        checks = self.page.locator('#ob-must-checks li')
        expect(checks).to_have_text(['news.testopens', 'mail.testchecking…'])
        self.assertEqual(self.last('start')['must_open'], ['news.test', 'mail.test'])
        self.stub.state['session'].update(running=False, phase='stopped', code='sites_not_open',
                                          checks=[dict(site='news.test', ok=True, code=None), dict(site='mail.test', ok=False, code='timeout')])
        error = self.page.locator('#ob-main-message')
        expect(error).to_contain_text('did not open through anything the app has: \u2068mail.test')
        expect(checks.nth(1)).to_have_class('ob-failed')
        error.get_by_role('button', name='Ways without my own server').click()
        expect(self.page.locator('#ob-free > summary')).to_be_focused()
        # A site that refuses every server is no fault of the network, and another network would not help.
        self.stub.state['session'].update(checks=[dict(site='news.test', ok=False, code='site_unreachable'), dict(site='mail.test', ok=False, code='site_refused')])
        self.stub.replies['start'] = dict(ok=False, code='sites_not_open', reason='site_refuses_all')
        self.page.locator('#ob-connect').click()
        expect(error).to_contain_text('This site refuses every server: \u2068mail.test\u2069. The network is fine')

    def test_a_site_that_stopped_opening_is_checked_again(self):
        from playwright.sync_api import expect
        self.needs('recheck')
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.state['options'] = dict(must_open=['news.test'])
        self.stub.connected()
        self.open()
        again, message = self.page.get_by_role('button', name='A site stopped opening'), self.page.locator('#ob-main-message')
        self.stub.replies['recheck'] = dict(ok=True, checks=[dict(site='news.test', ok=False, code='timeout')])
        again.click()
        expect(message).to_contain_text('news.test')
        self.stub.replies['recheck'] = dict(ok=True, checks=[dict(site='news.test', ok=True, code=None)])
        again.click()
        expect(message).to_contain_text('All your sites open now')
        # The service looks every few minutes. There was no other server, so the connection stays and says so.
        self.stub.state['session'].update(code='sites_not_open', checks=[dict(site='news.test', ok=False, code='site_captcha')])
        self.stub.state['events'].append(dict(at=1790000100, code='site_stopped_opening', name='Mine', site='news.test', reason='site_captcha'))
        expect(self.page.locator('#ob-note')).to_contain_text('did not open through anything')
        expect(self.page.locator('#ob-must-checks')).to_contain_text('prove that you are human')
        expect(self.section('log')).to_contain_text('A site stopped opening')
        # In a network with an approved list the way out is an address on that list.
        self.stub.replies['recheck'] = dict(ok=False, code='sites_not_open', reason='whitelist_only')
        again.click()
        message.get_by_role('button', name='Only a few sites open here').click()
        expect(self.page.locator('#ob-entry > summary')).to_be_focused()

    def test_the_person_chooses_where_the_connection_applies(self):
        from playwright.sync_api import expect
        self.needs('start', 'device')
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.state['options'] = dict(device=False)
        self.stub.state['capabilities'] = dict(device=True)
        self.open()
        routes = self.section('routes')
        expect(routes.locator('#ob-reach-best')).to_be_visible()
        routes.locator('input[name=ob-reach][value=device]').check()
        routes.get_by_role('button', name='Save').click()
        expect(routes.locator('#ob-routes-message')).to_contain_text('Saved')
        self.assertIs(self.last('save_options')['device'], True)
        plain = self.stub.do_start
        self.stub.replies['start'] = dict(ok=False, code='device_refused')
        self.page.locator('#ob-connect').click()
        message = self.page.locator('#ob-main-message')
        expect(message).to_contain_text('The permission was not given, so nothing changed')
        self.assertEqual((self.last('save_options')['device'], self.last('save_options')['system_proxy']), (False, True))
        self.stub.replies['start'] = lambda body: plain(body) or dict(ok=True)
        message.get_by_role('button', name='Connect').click()
        expect(self.page.locator('#ob-note')).to_contain_text('The browser and most programs go through the VPN')
        self.page.get_by_role('button', name='Where the connection applies').click()
        expect(routes.locator('input[name=ob-reach][value=device]')).to_be_focused()
        self.stub.state['session'].update(device=True)
        expect(self.page.locator('#ob-note')).to_contain_text('The whole computer goes through the VPN')

    def test_an_own_proxy_is_added_from_the_choice_without_a_key(self):
        from playwright.sync_api import expect
        self.open()
        self.page.locator('#ob-no-key').click()
        area = self.section('mine-proxy')
        self.stub.replies['add'] = lambda body: self.stub.state['nodes'].append(node(1, name='Proxy')) or dict(ok=True, added=1, duplicates=0, skipped=[])
        area.locator('textarea').fill('203.0.113.5:8080:login:secret-pass')
        area.get_by_role('button', name='Add').click()
        expect(area.locator('#ob-mine-proxy-message').get_by_role('button', name='Connect')).to_be_visible()
        self.assertEqual(self.last('add')['text'], '203.0.113.5:8080:login:secret-pass')
        self.assertNotIn('secret-pass', self.page.content())

    def test_pasted_proxies_get_their_kind_and_own_ones_are_checked_first(self):
        from playwright.sync_api import expect
        self.needs('proxies.own')
        self.needs('add', 'kind')
        self.stub.state['tools']['proxies'] = dict(fresh=0, usable=0, checked_at=None, used=0, finding=False, low=False)
        self.stub.replies['proxies.own'] = dict(ok=True, rows=[dict(id='17', proxy='198.51.100.7:1080', login=True, status='active')])

        def add(body):
            if 'kind' in body:
                self.stub.state['nodes'].append(node(1, name='Proxy'))
                return dict(ok=True, added=1, duplicates=0, subscriptions=[], skipped=[], detecting=None)
            job = self.stub.job('proxies.detect', lambda: None, dict(added=0, unknown=[dict(line=1, code='proxy_kind_needed')]))
            return dict(ok=True, added=0, duplicates=0, subscriptions=[], skipped=[], detecting=job['job'])
        self.stub.replies['add'] = add
        self.open()
        area, message = self.section('mine-proxy'), self.page.locator('#ob-mine-proxy-message')
        area.locator('textarea').fill('203.0.113.5:8080:login:secret-pass')
        area.get_by_role('button', name='Add').click()
        expect(message).to_contain_text('What kind of proxies are these')
        self.assertNotIn('secret-pass', self.page.content())
        message.get_by_role('button', name='SOCKS5').click()
        expect(message.get_by_role('button', name='Connect')).to_be_visible()
        self.assertEqual(self.last('add'), dict(action='add', text='203.0.113.5:8080:login:secret-pass', kind='socks5'))
        self.stub.replies['proxies.use'] = lambda body: self.stub.job('proxies.use', lambda: None, dict(added=1, tested=1, working=1, skipped={}))
        area.locator('#ob-mine-use').click()
        expect(self.page.locator('#ob-state')).to_have_text('Connected. You can open sites', timeout=20000)
        self.assertEqual(self.last('proxies.use'), dict(action='proxies.use', consent=True, source='own', ids=['17']))
        self.assertEqual(self.last('start')['only'], 'own')

    def looking(self, *outcomes, code=None, allowed=False):
        """The service looks for a way by itself. Each outcome is one step: (way, state, code)."""
        steps = [dict(way=way, state='waiting', code=None) for way, _, _ in outcomes]
        self.stub.state['auto'] = dict(asked=allowed, running=False, steps=[], code=None)
        self.stub.state['core'].update(installed=True)

        def start(body):
            self.stub.state['auto'].update(asked=True, running=True, steps=steps, code=None)
            self.stub.state['options'] = dict(self.stub.state['options'], allow_public=body['allow_public'])
            self.stub.state['session'].update(running=True, phase='checking', code=None, current=None)

            def done():
                for row, (_, state, why) in zip(steps, outcomes):
                    row.update(state=state, code=why)
                self.stub.state['auto'].update(running=False, code=code)
                self.stub.state['session'].update(running=False, phase='stopped', code=code)
                if code is None:
                    self.stub.connected()
                    self.stub.state['session'].update(way='public', mode='all', sites='connection', current=dict(id='p', name='Free VIP', latency_ms=300, source='public', tool=None))
            steps[0]['state'] = 'trying'
            return self.stub.job('auto.start', done, dict(way='proxies'), code)
        self.stub.replies['auto.start'] = start

    def test_the_big_button_finds_a_way_without_a_key(self):
        from playwright.sync_api import expect
        self.needs('auto.start')
        self.looking(('own', 'skipped', 'no_nodes'), ('without_server', 'failed', 'sites_not_open'), ('public', 'failed', 'timeout'), ('proxies', 'chosen', None))
        self.stub.steps = 3
        self.open()
        state, sheet = self.page.locator('#ob-state'), self.page.locator('#ob-find')
        button, home = self.page.locator('#ob-connect'), self.page.locator('#ob-home')
        # One button that says what it does, the country, two quiet lines, and no word about keys.
        expect(button).to_have_text('Connect')
        expect(button).to_have_attribute('title', 'Connect')
        expect(self.page.locator('#ob-headline')).to_have_text('Open blocked sites')
        expect(self.page.locator('#ob-tile-country')).to_contain_text('The fastest one')
        self.assertEqual(self.page.locator('#ob-hero, #ob-home').locator('button:visible, a:visible').evaluate_all("rows => rows.filter(row => !row.closest('#ob-purpose-bar')).map(row => row.id)"),
                         ['ob-connect', 'ob-tile-country', 'ob-home-own', 'ob-home-conf', 'ob-home-ways'])
        expect(home.locator('.ob-tiles')).to_be_hidden()
        self.assertNotRegex(self.page.locator('#page-unblock').inner_text(), r'(?i)\bkeys?\b')
        button.click()
        expect(sheet).to_contain_text('Do not enter passwords or open your bank')
        expect(self.page.locator('#ob-find-warp')).to_be_hidden()     # Its terms are a question of their own, for later.
        # Nothing is chosen in advance, and the way back leads to the button.
        expect(self.page.locator('#ob-find-hint')).to_be_focused()
        sheet.get_by_role('button', name='Cancel').click()
        expect(button).to_be_focused()
        button.click()
        self.assertNotIn('auto.start', self.stub.actions())
        # One answer is the choice and connects at once.
        sheet.get_by_role('button', name='Got it, connect').click()
        expect(sheet).to_be_hidden()
        expect(state).to_have_text('Looking for a working way…')
        expect(button).to_have_text('Looking for a server')
        expect(self.page.locator('#ob-progress li')).to_contain_text(['Checking the network', 'Looking for working servers', 'Opening sites'])
        expect(self.page.locator('#ob-cancel')).to_be_visible()
        expect(state).to_have_text('Connected. You can open sites', timeout=20000)
        expect(button).to_have_text('Disconnect')
        expect(self.page.locator('#ob-public-mark')).to_be_visible()
        expect(self.page.locator('#ob-progress')).to_be_hidden()
        self.assertEqual(self.last('auto.start'), dict(action='auto.start', allow_public=True, use_tor=True))
        # The answer is remembered: the next time the button works at once. The settings row changes it.
        button.click()
        expect(state).to_have_text('Not connected')
        self.stub.calls.clear()
        button.click()
        expect(state).to_have_text('Connected. You can open sites', timeout=20000)
        self.assertEqual(self.last('auto.start')['allow_public'], True)
        self.page.locator('#ob-home-ways').click()
        self.page.locator('#ob-ways button[data-ob-open="routes"]').click()
        routes = self.page.locator('#ob-routes')
        expect(routes.locator('#ob-strangers')).to_be_checked()
        routes.locator('#ob-strangers').uncheck()
        routes.get_by_role('button', name='Save').click()
        expect(routes.locator('#ob-routes-message')).to_contain_text('Saved')
        self.assertIs(self.last('save_options')['allow_public'], False)

    def test_tor_and_warp_have_a_question_of_their_own_and_a_percent(self):
        from playwright.sync_api import expect
        self.needs('auto.start', 'use_tor', 'use_warp')
        self.looking(('public', 'failed', 'timeout'), ('warp', 'skipped', 'warp_not_allowed'), ('tor', 'skipped', 'tor_not_allowed'),
                     code='nothing_worked', allowed=True)
        self.stub.state['auto']['more'] = True
        self.stub.state['options'] = dict(self.stub.state.get('options') or {}, allow_public=True)
        self.stub.state['tools']['tor'] = dict(running=False, progress=0, available=False, download_bytes=20_000_000)
        self.open()
        sheet, more = self.page.locator('#ob-find'), self.page.locator('#ob-help-more')
        self.page.locator('#ob-connect').click()                # Free servers are allowed already, so nothing is asked.
        expect(more).to_be_visible(timeout=20000)
        self.assertEqual(self.last('auto.start'), dict(action='auto.start', allow_public=True))
        expect(more).to_contain_text('may work where the quick ways are closed')
        self.page.locator('#ob-again').click()
        expect(sheet).to_be_visible()
        expect(self.page.locator('#ob-find-hint')).to_have_text('There are two more ways')
        expect(self.page.locator('#ob-find-tor')).to_contain_text('your network can notice it')
        expect(self.page.locator('#ob-find-tor')).to_contain_text(re.compile('downloads (19|20)'))
        expect(self.page.locator('#ob-find-risk')).to_be_hidden()
        expect(self.page.locator('#ob-find-private')).to_be_hidden()
        warp = self.page.locator('#ob-find-warp')
        expect(warp).not_to_be_checked()                        # Terms are accepted by a person or not at all.
        self.assertEqual(sheet.locator('a').get_attribute('href'), 'https://www.cloudflare.com/application/terms/')
        auto = self.stub.state['auto']

        def start(body):
            auto.update(running=True, code=None, more=False, network='open', steps=[
                dict(way='public', state='failed', code='timeout'), dict(way='warp', state='failed', code='warp_no_endpoint'),
                dict(way='tor', state='trying', code=None, stage='download', done=5_000_000, total=20_000_000)])
            self.stub.state['session'].update(running=True, phase='checking', code=None, current=None)
            self.stub.steps = 500
            return self.stub.job('auto.start', lambda: None, dict(way='tor'))
        self.stub.replies['auto.start'] = start
        warp.check()
        sheet.get_by_role('button', name='Try them').click()
        progress = self.page.locator('#ob-progress')
        expect(progress).to_contain_text('Downloading Tor')
        self.assertEqual(self.last('auto.start'), dict(action='auto.start', allow_public=True, use_tor=True, use_warp=True))
        auto['steps'][2].update(stage='connect', done=45, total=100)
        expect(progress).to_contain_text('Connecting to the Tor network')
        expect(progress).to_contain_text('45%')
        self.assertIn('connecting: 45%', self.page.locator('#ob-find-steps').text_content())
        self.assertIn('no answer', self.page.locator('#ob-find-steps').text_content())

    def test_a_silent_own_server_is_asked_about_and_a_stopped_page_can_be_opened(self):
        from playwright.sync_api import expect
        now, state = int(time.time()), self.stub.state
        state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        state['nodes'] = [node(1, last=passed(80))]
        guard = dict(seen={}, guards=True, stopped=dict(total=0, pages=[], kinds={}), opened=[], helpers=False, forged=0,
                     left=None, silent=dict(name='<b>Home</b>', at=now, waiting=False))
        state['guard'] = guard
        state['session'] = dict(state['session'], running=True, phase='blocked', sites='closed', current=None)
        self.page.goto(self.url + '#unblock')
        card = self.page.locator('#ob-guard-ask')
        # One message: the large line says what has happened, the card only asks.
        expect(self.page.locator('#ob-headline')).to_have_text('Your server does not answer')
        expect(card).to_contain_text('\u2068<b>Home</b>\u2069')
        expect(card).not_to_contain_text('does not answer')
        self.assertEqual(card.locator('.pw-guard-line button').evaluate_all('rows => rows.map(row => row.textContent)'), ['Wait for mine', 'Connect a free one'])
        expect(self.page.locator('#ob-again')).to_be_hidden()
        card.get_by_label('Next time connect a free one without asking').check()
        card.get_by_role('button', name='Connect a free one').click()
        expect(card.get_by_role('button', name='Connect a free one')).to_be_enabled()
        self.assertEqual({key: self.last('guard.answer')[key] for key in ('connect', 'always')}, dict(connect=True, always=True))
        guard.update(silent=None, seen=dict(sites=dict(ok=False, at=now)), stopped=dict(
            total=3, pages=[dict(site='old.test', at=now)], kinds=dict(page=1, mail=2)))
        state['session'] = dict(state['session'], phase='connected', sites='connection', way='public', address_hidden=None,
                                current=dict(id=state['nodes'][0]['id'], name='x', latency_ms=80, tool=None, source='public'))
        self.page.goto(self.url + '?ob=guard#unblock')
        rows = self.page.locator('#ob-guard')
        self.page.locator('#ob-guard-all > summary').click()     # What is measured stands above, everything else behind one press.
        expect(rows).to_contain_text('Sites are being forged. Enter no passwords')
        expect(rows).to_contain_text('Not checked yet which address sites see')
        expect(rows.locator('[data-kind="yes"]')).to_have_count(0)
        rows.get_by_role('button', name='Open until I disconnect').click()
        expect(rows.get_by_role('button', name='Open until I disconnect')).to_be_enabled()
        self.assertEqual(self.last('guard.open')['site'], 'old.test')
        expect(rows).to_contain_text('Choose the ports 465 and 993')
        expect(rows).to_contain_text('such as site:8888, still pass')

    def test_a_tick_speaks_only_of_what_was_measured_and_of_this_browser(self):
        from playwright.sync_api import expect
        now, state = int(time.time()), self.stub.state
        state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        state['nodes'] = [node(1, last=passed(80))]
        seen = dict(address=dict(ok=True, at=now, sites=[]), plain=dict(ok=True, at=now, sites=[]),
                    sites=dict(ok=True, at=now, sites=['one.test', 'bank.test']))
        state['guard'] = guard = dict(seen=seen, guards=True, stopped=dict(total=0, pages=[], kinds={}), opened=[],
                                      helpers=False, forged=0, left=None, silent=None)
        state['session'] = before = dict(
            state['session'], running=True, phase='connected', sites='connection', way='public', address_hidden=True, port=4123,
            current=dict(id=state['nodes'][0]['id'], name='x', latency_ms=80, tool=None, source='public'))
        rows, calls = self.page.locator('#ob-guard'), 'Your address is hidden on pages'

        def show(**session):
            state['session'] = dict(before, **session)
            self.page.goto('about:blank')
            self.page.goto(self.url + '?ob=guard#unblock')
        show()
        expect(rows.locator('[data-kind="yes"]')).to_have_count(3)
        expect(rows).to_contain_text('\u2068one.test, bank.test\u2069 · checked at')
        expect(rows).to_contain_text(calls)
        seen['address'].update(ok=False)
        show(address_hidden=False)
        expect(rows).to_contain_text('Sites see your address')
        expect(rows).not_to_contain_text(calls)
        expect(rows).to_contain_text('Calls in the browser and some programs go past the connection')
        # Another program has changed the settings of the system. Nothing that was measured is about this browser.
        seen['address'].update(ok=True)
        show(sites='direct', system_proxy=False)
        expect(rows).to_contain_text('The browser goes past the connection now')
        expect(rows.locator('[data-kind="yes"]')).to_have_count(0)
        expect(rows).not_to_contain_text(calls)
        self.page.goto(self.url + '#unblock')
        expect(self.page.locator('#ob-address-state')).to_have_text('The browser goes past the connection now, and sites see your address')
        # Nothing is left after a forging server: the reason, the advice and the way out.
        guard.update(left=now)
        state['session'] = dict(before, phase='blocked', sites='closed', current=None, code='server_forged', way=None)
        self.page.reload()
        card = self.page.locator('#ob-guard-ask')
        expect(card).to_contain_text('We left a server that forged sites')
        expect(self.page.locator('#ob-open-anyway')).to_be_visible()
        expect(self.page.locator('#ob-note')).to_contain_text('The server forged sites, so we closed the connection')

    def test_a_closed_connection_can_be_ended_and_the_page_chooses_nothing_for_the_person(self):
        from playwright.sync_api import expect
        state = self.stub.state
        state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        state['nodes'], state['capabilities'] = [node(1, last=passed(80))], dict(device=True)
        state['options'] = dict(state['options'], device=False, hide_address=True, kill_switch=False)
        before = state['session']
        state['session'] = dict(before, running=True, phase='blocked', sites='closed', current=None, code='address_unknown')
        self.page.goto(self.url + '#unblock')
        expect(self.page.locator('#ob-note')).to_contain_text('Could not check which address sites see')
        expect(self.page.locator('#ob-guard-ask')).to_be_hidden()       # One card at most, and one way out.
        self.page.locator('#ob-open-anyway').click()
        deadline = time.monotonic() + 8
        while 'stop' not in self.stub.actions():
            self.assertLess(time.monotonic(), deadline)
            self.page.wait_for_timeout(50)
        # The switch for the whole computer brings "stay offline" with it, unless somebody has decided about that.
        state['session'] = dict(before, running=True, phase='connected', sites='connection', way='key', device=False,
                                current=dict(id=state['nodes'][0]['id'], name='x', latency_ms=80, tool=None, source='personal'))
        self.page.reload()
        self.page.locator('#ob-home-ways').click()
        self.page.locator('#ob-device-switch').click()
        deadline = time.monotonic() + 8
        while 'start' not in self.stub.actions():
            self.assertLess(time.monotonic(), deadline)
            self.page.wait_for_timeout(50)
        self.assertIs(self.last('start')['device'], True)
        self.assertNotIn('kill_switch', self.last('start'))

    def test_a_person_learns_that_the_address_is_the_old_one(self):
        from playwright.sync_api import expect
        self.needs('auto.start', 'hide_address')
        self.looking(('without_server', 'skipped', 'address_wanted'), ('public', 'chosen', None), allowed=True)
        self.stub.state['options'] = dict(allow_public=False, hide_address=False)
        self.stub.connected()
        session = self.stub.state['session']
        session.update(way='without_server', mode='blocked', domains=['news.test'], sites='connection', current=None)
        self.stub.state['auto'].update(steps=[dict(way='without_server', state='chosen', code='already_open')])
        self.open()
        note, button = self.page.locator('#ob-note'), self.page.locator('#ob-hide-address')
        shield = self.page.locator('#ob-shield')
        expect(note).to_contain_text('Your sites open here')
        expect(button).to_be_hidden()                       # nobody has measured the address yet
        expect(shield).to_be_hidden()
        session['address_hidden'] = False
        expect(shield).to_have_text('Sites see your own address')
        expect(button).to_be_visible()                       # visible right on the hero
        # The application itself had to leave the server: one calm sentence, and the way back.
        self.stub.state['auto']['address_open'] = True
        self.stub.state['events'].append(dict(at=1790000400, code='address_open', name=None))
        expect(shield).to_have_text('Sites now see your real address')
        expect(button).to_have_text('Find a server')
        self.stub.state['auto']['address_open'] = False
        expect(button).to_have_text('Connect through a server')
        button.click()
        # Another address is a stranger's server here, so the consent comes first and the connection stays.
        sheet = self.page.locator('#ob-find')
        expect(sheet).to_contain_text('server')
        expect(self.page.locator('#ob-connect')).to_have_attribute('title', 'Disconnect')
        self.assertNotIn('auto.start', self.stub.actions())
        session['address_hidden'] = True
        sheet.locator('#ob-find-agree').click()
        expect(self.page.locator('#ob-public-mark')).to_be_visible(timeout=20000)
        self.assertEqual(self.last('auto.start'), dict(action='auto.start', allow_public=True, hide_address=True, use_tor=True))
        expect(shield).to_have_text('Sites in the browser do not see your address')
        expect(button).to_be_hidden()
        self.page.locator('#ob-home-ways').click()
        self.page.locator('#ob-ways button[data-ob-open="routes"]').click()
        routes = self.page.locator('#ob-routes')
        routes.locator('#ob-hide').check()
        routes.get_by_role('button', name='Save').click()
        expect(routes.locator('#ob-routes-message')).to_contain_text('Saved')
        self.assertIs(self.last('save_options')['hide_address'], True)

    def test_when_no_way_works_the_card_says_what_was_tried(self):
        from playwright.sync_api import expect
        self.needs('auto.start')
        self.looking(('own', 'skipped', 'no_nodes'), ('without_server', 'failed', 'sites_not_open'), ('public', 'failed', 'timeout'), ('proxies', 'failed', 'no_free_proxies'),
                     code='nothing_worked')
        self.stub.replies['entry.state'] = dict(ok=True, entry=dict(step=None))
        self.open()
        self.page.locator('#ob-connect').click()
        self.page.locator('#ob-find-agree').click()
        note, again = self.page.locator('#ob-note'), self.page.get_by_role('button', name='Try again')
        expect(note).to_have_text('There is internet, but this network has closed every server that was found.', timeout=20000)
        self.assertIs(self.last('auto.start')['allow_public'], True)
        # One sentence, one large button, a word about another network, and the door for an own proxy.
        expect(self.page.locator('#ob-headline')).to_have_text('Not yet')
        expect(self.page.locator('#ob-main-message')).to_be_hidden()
        expect(again).to_be_visible()
        cards = self.page.locator('#ob-helps > *:visible')
        self.assertEqual(cards.locator('b').all_inner_texts(), ['Switch to another network', 'I have my own proxy', 'Is everything all right?'])
        expect(cards.first).to_contain_text('Turn on the hotspot of your phone')
        self.assertEqual(self.page.get_by_role('button', name='I have my own proxy').count(), 1)
        # The exact ways stay in the details.
        steps = self.page.locator('#ob-find-steps li')
        self.assertEqual(steps.evaluate_all('rows => rows.map(row => row.textContent)'), ['Your own serversnone yet', 'Without a serverdid not help', 'Public serversno answer', 'Free proxiesnone found'])
        # The same result is still there after the page was closed, and a restricted network leads to the wizard.
        self.stub.state['auto']['code'] = self.stub.state['session']['code'] = 'entry_needed'
        self.page.reload()
        self.page.locator('#ob-help-few').click()
        expect(self.page.locator('#ob-panel-title')).to_have_text('Only a few sites open here')

    def test_a_refusal_of_free_servers_is_said_and_can_be_taken_back(self):
        from playwright.sync_api import expect
        self.needs('auto.start')
        self.needs('countries')
        self.looking(('own', 'skipped', 'no_nodes'), ('without_server', 'failed', 'sites_not_open'), ('public', 'skipped', 'consent_required'), code='nothing_worked')
        self.stub.state['options'] = dict(country='', must_open=[], device=False, allow_public=False)
        self.stub.replies['countries'] = dict(ok=True, countries=[dict(country='NL', count=5, own=0, working=3, latency_ms=40)], usual=[], chosen='')
        self.open()
        note, sheet, again = self.page.locator('#ob-note'), self.page.locator('#ob-find'), self.page.locator('#ob-again')
        self.page.locator('#ob-connect').click()
        sheet.get_by_role('button', name='Only without other people’s servers').click()
        # No server was tried, so no network has closed any. The person has switched them off and can switch them on.
        expect(note).to_have_text('You have not allowed free servers, and without them the sites did not open here.', timeout=20000)
        expect(again).to_have_text('Allow free servers')
        again.click()
        expect(sheet).to_be_visible()
        sheet.get_by_role('button', name='Cancel').click()
        # A country takes a server, so the same question comes with it.
        self.page.locator('#ob-tile-country').click()
        self.page.locator('#ob-countries .ob-line').filter(has_text='Netherlands').click()
        expect(sheet).to_be_visible()
        self.assertEqual(self.stub.actions().count('auto.start'), 1)
        sheet.locator('#ob-find-agree').click()
        expect(sheet).to_be_hidden()
        self.assertEqual((self.last('save_options')['country'], self.last('auto.start')['allow_public']), ('NL', True))

    def test_a_download_after_check_and_connect_can_be_cancelled(self):
        from playwright.sync_api import expect
        self.stub.state['core'].update(installed=False)
        self.stub.replies['add'] = lambda body: self.stub.state['nodes'].append(node(1, name='203.0.113.5:8080', kind='http')) or dict(ok=True, added=1, duplicates=0, skipped=[], subscriptions=[], detecting=None)
        self.stub.replies['core.install'] = lambda body: self.stub.job('core.install', lambda: None)
        self.home()
        self.stub.state['core'].update(installed=False)
        self.page.reload()
        self.stub.steps = 500
        for press in ('#ob-cancel', '#ob-connect'):
            self.page.locator('#ob-home-own').click()
            self.page.locator('#ob-text').fill('http://203.0.113.5:8080')
            self.page.locator('#ob-add-run').click()
            expect(self.page.locator('#ob-progress')).to_contain_text('Downloading a part of the app')
            before = self.stub.actions().count('cancel')
            self.page.locator(press).click()
            expect(self.page.locator('#ob-headline')).to_have_text('Open blocked sites')
            self.asked('cancel', before + 1)
        self.assertNotIn('start', self.stub.actions())

    def test_a_choice_during_a_search_begins_it_anew(self):
        from playwright.sync_api import expect
        self.needs('auto.start')
        self.needs('countries')
        self.needs('ai.services')
        self.looking(('public', 'chosen', None), allowed=True)
        self.stub.state['options'] = dict(country='', must_open=[], device=False, allow_public=True)
        self.stub.steps = 500
        self.stub.replies['countries'] = dict(ok=True, countries=[dict(country='CA', count=5, own=0, working=3, latency_ms=40)], usual=[], chosen='')
        self.stub.replies['ai.services'] = dict(ok=True, all='ai', services=[dict(id='claude', name='Claude', site='claude.com', source='https://example.org/', terms=None)], notes=[])
        cancel = self.stub.do_cancel
        self.stub.replies['cancel'] = lambda body: cancel(body) or self.stub.state['auto'].update(running=False) or self.stub.state['session'].update(running=False, phase='stopped') or dict(ok=True)
        self.open()
        searching = self.page.locator('#ob-progress')
        self.page.locator('#ob-connect').click()
        expect(searching).to_be_visible()
        self.page.locator('#ob-tile-country').click()
        self.page.locator('#ob-countries .ob-line').filter(has_text='Canada').click()
        self.until("!document.querySelector('#ob-panel').open")
        expect(searching).to_be_visible()
        self.page.wait_for_timeout(700)
        self.assertEqual(self.stub.actions().count('auto.start'), 2)
        order = [name for name in self.stub.actions() if name in ('auto.start', 'cancel', 'save_options')]
        self.assertEqual(order[-4:], ['auto.start', 'save_options', 'cancel', 'auto.start'])
        self.assertEqual(self.last('save_options')['country'], 'CA')
        # The old search leaves no word behind: only its place was taken.
        expect(self.page.locator('#ob-main-message')).not_to_contain_text('ancelled')
        self.way('ai')
        self.page.locator('#ob-ai-run').click()
        self.asked('auto.start', 3)
        self.assertEqual(self.last('save_options')['must_open'], ['chatgpt', 'claude', 'gemini'])
        self.stub.steps = 1
        self.page.locator('#ob-connect').click()
        expect(self.page.locator('#ob-headline')).to_have_text('Open blocked sites')

    def test_a_search_can_be_cancelled_and_older_services_keep_their_first_screen(self):
        from playwright.sync_api import expect
        self.open()
        expect(self.page.locator('#ob-hero')).to_be_hidden()
        expect(self.page.locator('#ob-text')).to_be_visible()
        self.needs('auto.start')
        self.looking(('proxies', 'failed', 'cancelled'), code='cancelled', allowed=True)
        self.stub.steps = 500
        self.stub.replies['stop'] = lambda body: self.stub.state['auto'].update(running=False, steps=[]) or self.stub.state['session'].update(running=False, phase='stopped') or dict(ok=True)
        cancel = self.stub.do_cancel
        self.stub.replies['cancel'] = lambda body: cancel(body) or self.stub.state['auto'].update(running=False) or self.stub.state['session'].update(running=False, phase='stopped') or dict(ok=True)
        self.page.reload()
        self.page.locator('#ob-connect').click()
        expect(self.page.locator('#ob-progress')).to_contain_text('Looking for working servers')
        # The page that opens in the middle of a search has the same button.
        self.page.reload()
        expect(self.page.locator('#ob-state')).to_have_text('Looking for a working way…')
        self.page.locator('#ob-connect').click()
        expect(self.page.locator('#ob-state')).to_have_text('Not connected')
        self.assertEqual(self.stub.actions().count('stop'), 1)
        self.page.locator('#ob-connect').click()
        expect(self.page.locator('#ob-progress')).to_be_visible()
        self.page.locator('#ob-connect').click()
        expect(self.page.locator('#ob-main-message')).to_contain_text('ancelled')
        self.assertEqual(self.stub.actions().count('cancel'), 1)
        # A second press that comes before the answer of the service still ends the search.
        self.page.evaluate("() => { const button = document.querySelector('#ob-connect'); button.click(); setTimeout(() => button.click()); }")
        self.until("document.querySelector('#ob-main-message').textContent.includes('ancelled')")
        self.page.wait_for_timeout(300)
        self.assertEqual((self.stub.actions().count('cancel'), self.stub.state['auto']['running']), (2, False))

    def test_a_search_that_goes_on_by_itself_says_what_happens_to_sites(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='VIP', source='public', last=passed(20))]
        self.looking(('own', 'waiting', None), ('proxies', 'waiting', None), allowed=True)
        self.stub.connected()
        session = self.stub.state['session']
        session.update(phase='reconnecting', current=None, way=None, sites='closed')
        self.stub.state['auto'].update(running=True, steps=[dict(way='own', state='skipped', code='no_nodes'), dict(way='proxies', state='trying', code=None, done=12, total=60),
                                                            dict(way='reserve', state='skipped', code='not_needed')])
        self.open()
        state, note, steps = self.page.locator('#ob-state'), self.page.locator('#ob-note'), self.page.locator('#ob-progress li')
        expect(state).to_have_text('Looking for a working way…')
        expect(note).to_contain_text('sites do not open')
        expect(steps.nth(1)).to_have_text('Looking for working servers12 of 60')
        # Nothing was closed here at all, so the card must not speak of a block.
        session.update(phase='connected', way='without_server', mode='blocked', domains=['news.test'], sites='connection')
        self.stub.state['auto'].update(running=False, steps=[dict(way='without_server', state='chosen', code='already_open')])
        expect(note).to_contain_text('Your sites open here without any help')
        # Servers of strangers from yesterday are no key: the button looks for a way again.
        self.page.locator('#ob-connect').click()
        expect(state).to_have_text('Not connected')
        self.page.locator('#ob-connect').click()
        expect(state).to_have_text('Connected. You can open sites', timeout=20000)
        self.assertIn('auto.start', self.stub.actions())

    def test_the_reserve_is_shown_refreshed_and_handed_over(self):
        from playwright.sync_api import expect
        self.needs('reserve.refresh')
        self.needs('handoff.create', 'reserve')
        self.stub.state['reserve'] = None
        self.stub.state['options'] = dict(allow_public=True)
        self.stub.replies['entry.state'] = dict(ok=True, entry=dict(step=None))
        self.stub.replies['reserve.refresh'] = lambda body: self.stub.job('reserve.refresh', lambda: self.stub.state.update(reserve=dict(count=4, checked_at=1790000000)), dict(count=4))
        self.stub.replies['handoff.create'] = dict(ok=True, path='/tmp/gift.pwopen', size=1000, password='p')
        self.open()
        entry = self.section('entry')
        expect(entry.locator('#ob-reserve-now')).to_contain_text('Nothing is saved')
        entry.get_by_role('button', name='Refresh').click()
        expect(entry.locator('#ob-reserve-now')).to_contain_text('Saved for restricted networks: 4 servers, checked on', timeout=10000)
        expect(entry.locator('#ob-reserve-note')).to_contain_text('Nothing can be downloaded then')
        self.stub.state['reserve'] = dict(count=40, approved=9, checked_at=1790000000)
        self.page.reload()
        self.section('entry')
        expect(entry.locator('#ob-reserve-now')).to_contain_text('Saved: 40 servers, 9 of them at approved addresses')
        gift = self.section('handoff')
        gift.get_by_label('Add the reserve').check()
        gift.get_by_role('button', name='Make a file').click()
        expect(gift.locator('#ob-handoff-result')).to_be_visible()
        self.assertIs(self.last('handoff.create')['reserve'], True)

    def test_a_phone_is_connected_in_three_steps(self):
        from playwright.sync_api import expect
        self.needs('share', 'reserve')
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.state['reserve'] = dict(count=4, checked_at=1790000000)
        self.stub.state['options'] = dict(allow_public=True)
        self.stub.replies['share.clients'] = dict(ok=True, clients=[
            dict(id='karing@ios', name='Karing', platform='ios', install_url='https://apps.apple.com/app/id1', install_qr=QR),
            dict(id='happ@android', name='Happ', platform='android', install_url='https://github.com/x', install_qr=QR),
            dict(id='workbench-vpn', name='Workbench VPN', platform='android', install_url='https://github.com/y', install_qr=QR)])
        self.stub.replies['share'] = lambda body: dict(ok=True, links=[], qr_svg=None, codes=[QR, QR, QR], file=None, deeplink=None, skipped=[])
        self.open()
        phone = self.other_apps()
        expect(phone.locator('#ob-phone-app')).to_have_value('workbench-vpn')
        phone.locator('#ob-phone-run').click()
        expect(phone.locator('#ob-phone-get')).to_contain_text('1. Scan this code to download')
        expect(phone.locator('#ob-phone-get img')).to_be_visible()
        expect(phone.locator('#ob-phone-step')).to_contain_text('2. Open')
        expect(phone.locator('#ob-phone-last')).to_contain_text('3. Press “Connect”')
        expect(phone.locator('#ob-phone-place')).to_have_text('Code 1 of 3')
        phone.locator('#ob-phone-next').click()
        expect(phone.locator('#ob-phone-place')).to_have_text('Code 2 of 3')
        self.assertIs(self.last('share')['reserve'], True)
        self.stub.replies['share'] = dict(ok=True, links=[SECRET], qr_svg=QR, file=None, deeplink=None, skipped=[])
        phone.locator('#ob-phone-app').select_option('happ@android')
        phone.locator('#ob-phone-run').click()
        expect(phone.locator('#ob-phone-turn')).to_be_hidden()
        self.assertNotIn('reserve', self.last('share'))

    def way(self, name):
        """Everything that the start page does not show stands one press deeper."""
        self.page.locator('#ob-home-ways').click()
        self.page.locator(f'#ob-ways [data-ob-open="{name}"]').click()

    def home(self, **auto):
        self.stub.state['auto'] = dict(dict(asked=True, running=False, steps=[], code=None), **auto)
        self.stub.state['core'].update(installed=True)
        self.stub.state['options'] = dict(country='', must_open=[], device=False, allow_public=True)
        self.open()

    def test_a_country_is_chosen_and_connected_in_one_press(self):
        from playwright.sync_api import expect
        self.needs('countries')
        self.stub.state['nodes'] = [node(1, name='Office', last=passed(20), country='DE')]
        rows = [dict(country='NL', count=5, own=0, working=3, latency_ms=40), dict(country='JP', count=2, own=0, working=1, latency_ms=390), dict(country='GB', count=9, own=0, working=0, latency_ms=None)]
        self.stub.replies['countries'] = dict(ok=True, countries=rows, usual=['FR'], chosen='')
        self.stub.replies['auto.start'] = dict(ok=True, way='public')
        self.home()
        self.page.locator('#ob-tile-country').click()
        area = self.page.locator('#ob-countries')
        expect(area.locator('#ob-country-fastest')).to_have_attribute('aria-pressed', 'true')
        expect(area.locator('.ob-line')).to_contain_text(['Office', 'Netherlands', 'Japan', 'France', 'United Kingdom'])
        expect(area.locator('.ob-line').nth(1)).to_contain_text('fast · 3 working of 5')
        # The others by name, with what the lists say and nothing that nobody has measured.
        expect(area.locator('.ob-line').nth(3)).to_contain_text('We will look for a server there')
        expect(area.locator('.ob-line').nth(4)).to_contain_text('In the lists: 9')
        for words, found in (('gb', 1), ('united k', 1), ('zz', 0)):
            area.locator('#ob-country-find').fill(words)
            expect(area.locator('.ob-line')).to_have_count(found)
        area.locator('#ob-country-find').fill('jap')
        expect(area.locator('.ob-line')).to_have_count(1)
        # Escape first clears the words and then closes the panel. The next click belongs to the page again.
        self.page.keyboard.press('Escape')
        expect(area.locator('#ob-country-find')).to_have_value('')
        expect(area.locator('.ob-line')).to_have_count(5)
        self.page.keyboard.press('Escape')
        self.until("!document.querySelector('#ob-panel').open")
        self.page.locator('#ob-tile-country').click()
        area.locator('.ob-line').filter(has_text='Netherlands').click()
        self.until("!document.querySelector('#ob-panel').open")
        self.assertEqual((self.last('save_options')['country'], self.last('save_options')['strategy']), ('NL', 'auto'))
        for _ in range(100):                                    # It starts after the answer to the choice.
            if 'auto.start' in self.stub.actions():
                break
            self.page.wait_for_timeout(50)
        self.assertIn('auto.start', self.stub.actions())
        # Without a working server there the way out is the fastest country.
        self.stub.state['options']['country'] = 'NL'
        self.stub.state['auto'].update(code='nothing_worked')
        self.stub.state['session'].update(code='nothing_worked')
        self.page.reload()
        expect(self.page.locator('#ob-note')).to_contain_text('Netherlands')
        self.page.get_by_role('button', name='Take the fastest country').click()
        self.until("true")
        self.page.wait_for_timeout(400)
        self.assertEqual(self.last('save_options')['country'], '')

    def abroad(self, **auto):
        """Connected through a stranger's server in the Netherlands."""
        self.stub.state['nodes'] = [node(1, name='x', source='public', last=passed(195), country='NL', country_checked=True), node(2, name='y', source='public', last=passed(204), country='NL', country_checked=True)]
        self.stub.state['session'].update(running=True, phase='connected', way='public', current=dict(self.stub.state['nodes'][0], latency_ms=195), address_hidden=True)
        rows = [dict(country='NL', count=5, own=0, working=2, latency_ms=195), dict(country='JP', count=20, own=0, working=0, latency_ms=None)]
        self.stub.replies['countries'] = dict(ok=True, countries=rows, usual=['FR'], chosen='NL', unnamed=265, due=False)
        self.stub.replies['countries.servers'] = dict(ok=True, country='NL', known=5, left=3, servers=[
            dict(id=row['id'], name=None, own=False, star=False, ok=True, latency_ms=row['last']['latency_ms'], at=1, checked=number == 0) for number, row in enumerate(self.stub.state['nodes'])])
        self.stub.state['auto'] = dict(dict(asked=True, running=False, steps=[], code=None), **auto)
        self.stub.state['core'].update(installed=True)
        self.stub.state['options'] = dict(country='NL', must_open=[], device=False, allow_public=True)
        self.open()

    def test_another_country_is_searched_beside_the_connection(self):
        from playwright.sync_api import expect
        self.needs('countries.servers', 'country')
        self.needs('countries')

        def fails(body):
            self.stub.state['auto']['country'] = dict(country='JP', known=20, left=5, more=True)
            return dict(ok=False, code='nothing_worked', reason='no_server_there')
        self.stub.replies['auto.start'] = fails
        self.abroad()
        self.page.locator('#ob-place').click()
        area = self.page.locator('#ob-countries')
        expect(area.locator('h3').first).to_have_text('Servers: Netherlands')
        expect(area.locator('.ob-server')).to_have_count(2)
        expect(area.locator('.ob-server').nth(1)).to_contain_text('country not checked yet')
        area.locator('.ob-line').filter(has_text='Japan').click()
        # The choice is saved only by the search itself, after a server there has been proven.
        message = self.page.locator('#ob-main-message')
        expect(message).to_contain_text('No working server was found there now: Japan. Your previous connection is still on.')
        self.assertEqual((self.last('save_options')['country'], self.last('auto.start')['country']), ('NL', 'JP'))
        self.assertNotIn('stop', self.stub.actions())
        expect(self.page.locator('#ob-headline')).to_have_text('You are connected')
        message.get_by_role('button', name='Search for more').click()
        self.until("true")
        expect(message).to_contain_text('Japan')
        self.assertEqual([call['country'] for call in self.stub.calls if call['action'] == 'auto.start'], ['JP', 'JP'])

    def test_a_page_opened_during_a_search_beside_the_connection_tells_of_both(self):
        from playwright.sync_api import expect
        self.abroad(running=True, keeps=True, country=dict(country='JP', known=None, left=None, more=False))
        expect(self.page.locator('#ob-headline')).to_have_text('You are connected')
        expect(self.page.locator('#ob-note')).to_have_text('Looking for a working server: Japan. We check the real country before connecting. The present connection stays on until then.')
        # An own server that nobody has looked at makes no checked country.
        self.stub.replies['countries']['countries'].append(dict(country='SE', count=1, own=1, working=0, latency_ms=None))
        self.page.locator('#ob-place').click()
        area = self.page.locator('#ob-country-lists')
        expect(area.locator('.ob-line').filter(has_text='Sweden')).to_contain_text('In the lists: 1')
        expect(area.locator('h3')).to_have_text(['Servers: Netherlands', 'Checked countries', 'More countries'])
        self.assertNotIn('Sweden', area.locator('h3', has_text='Checked countries').evaluate('item => item.nextElementSibling.textContent'))

    def test_one_small_sign_tells_whose_server_it_is(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(84)), node(2, name='Second', last=passed(90))]
        self.stub.connected()
        session, sign = self.stub.state['session'], self.page.locator('#ob-public-mark')
        for way, text, tone in (('key', 'Yours', 'pass'), ('chain', 'Double', 'pass'), ('public', 'Free, a stranger’s', 'warn')):
            with self.subTest(way=way):
                session.update(way=way, mode='all', sites='connection', current=dict(
                    id='n1', name='Mine', latency_ms=84, source='public' if way == 'public' else 'personal', tool=None))
                self.page.goto('about:blank')
                self.home()
                expect(sign).to_have_text(text)
                self.assertIn(tone, sign.get_attribute('class').split())

    def test_places_now_line_and_two_step_search_keep_numbers(self):
        from playwright.sync_api import expect
        self.needs('countries.now')
        now_reply = dict(ok=True, reading=False, countries=10, read_at=int(time.time()) - 60, running=True,
                         country='JP', step='named', widened=False, done=12, total=48, more=None, reserve=False)
        self.stub.replies['countries.now'] = lambda body: now_reply
        self.stub.state['options'] = dict(country='JP', must_open=[], device=False, allow_public=True)
        self.stub.state['auto'] = dict(asked=True, running=True, code=None, keeps=False,
                                       country=dict(country='JP', known=48, left=30, more=True),
                                       steps=[dict(way='public', state='trying', code=None, done=12, total=48)])
        self.stub.state['session'].update(running=True, phase='starting', way=None, current=None)
        self.open()
        expect(self.page.locator('#ob-now')).to_contain_text('Checking servers of Japan: 12 of 48')
        expect(self.page.locator('#ob-progress')).to_contain_text('Checking servers of Japan')
        expect(self.page.locator('#ob-progress')).to_contain_text('12 of 48')
        # Simulate gap between two steps where service reports 0/0: previous count stays visible
        now_reply.update(done=0, total=0)
        self.stub.state['auto']['steps'][0].update(done=0, total=0)
        self.page.wait_for_timeout(2400)
        expect(self.page.locator('#ob-now')).to_contain_text('12 of 48')
        # Step 2: widened to servers that name no country
        now_reply.update(step='rest', widened=True, done=7, total=30)
        self.page.wait_for_timeout(2400)
        expect(self.page.locator('#ob-now')).to_contain_text('Asking servers that name no country (Japan): 7 of 30')
        expect(self.page.locator('#ob-progress')).to_contain_text('Asking servers that name no country')
        expect(self.page.locator('#ob-progress')).to_contain_text('none worked')
        # Preparing the reserve when idle
        self.stub.state['auto']['running'] = False
        self.stub.state['session'].update(running=False, phase='stopped')
        self.stub.state['jobs'].append(dict(id='res1', action='reserve.refresh', done=5, total=20, state='running', code=None, result=None))
        self.page.wait_for_timeout(2400)
        expect(self.page.locator('#ob-now')).to_contain_text(re.compile(r'Preparing the reserve: \d+ of 20'))

    def test_places_countries_orders_regions_one_country_ban_pardon_and_how(self):
        from playwright.sync_api import expect
        self.needs('countries.order', 'order')
        self.needs('countries.ban', 'id')
        self.needs('countries.pardon')
        self.needs('countries.more', 'country')
        now = int(time.time())
        nodes = [node(i, source='public', last=dict(ok=True, latency_ms=100 + i * 20, code=None, at=now - i * 120),
                      country='NL', country_checked=True) for i in range(1, 9)]
        self.stub.state['nodes'] = nodes
        self.stub.state['session'].update(running=True, phase='connected', way='public', port=17890,
                                          current=dict(nodes[0], latency_ms=120), address_hidden=True)
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        self.stub.state['options'] = dict(country='NL', must_open=[], device=False, allow_public=True)
        order = ['speed']
        banned = [0]
        self.stub.replies['countries'] = lambda body: dict(
            ok=True, chosen='NL', usual=[], unnamed=4, due=False, read_at=now - 300,
            order=order[0], banned=banned[0], reading=False,
            countries=[
                dict(country='NL', count=48, own=0, working=8, latency_ms=120),
                dict(country='JP', count=20, own=0, working=2, latency_ms=280),
                dict(country='US', count=115, own=0, working=1, latency_ms=210),
                dict(country='AU', count=7, own=0, working=0, latency_ms=None),
                dict(country='ZA', count=4, own=0, working=0, latency_ms=None),
            ])
        self.stub.replies['countries.order'] = lambda body: (order.__setitem__(0, body['order']) or dict(ok=True, order=body['order']))
        self.stub.replies['countries.servers'] = lambda body: dict(
            ok=True, country=body['country'], known=48, left=10, can_more=True, banned=banned[0],
            servers=[dict(id=r['id'], name=None, own=False, star=i == 0, ok=True,
                          latency_ms=r['last']['latency_ms'], at=r['last']['at'], checked=True)
                     for i, r in enumerate(nodes)] if body['country'] == 'NL' else [])
        self.stub.replies['countries.ban'] = lambda body: (banned.__setitem__(0, 1) or dict(ok=True, banned=1))
        self.stub.replies['countries.pardon'] = lambda body: (banned.__setitem__(0, 0) or dict(ok=True, restored=1, banned=0))
        self.stub.replies['countries.more'] = lambda body: self.stub.job('countries.more', lambda: None, dict(country=body['country'], found=2, checked=10, left=0))
        self.open()
        self.page.locator('#ob-place').click()
        area = self.page.locator('#ob-countries')
        expect(area.locator('#ob-countries-meta')).to_contain_text('countries: 5')
        expect(area.locator('.ob-server')).to_have_count(3)  # the countries stay in sight
        area.get_by_role('button', name='Show all servers: 8').click()
        expect(area.locator('.ob-server')).to_have_count(8)
        expect(area.locator('.ob-server').first).to_contain_text('checked')
        # Order: Most servers -> United States first
        area.get_by_role('button', name='Most servers').click()
        self.until("true")
        self.assertEqual(self.last('countries.order')['order'], 'many')
        expect(area.locator('#ob-country-lists .ob-country-row .ob-line').first).to_contain_text('United States')
        # Order: By region -> all 5 region headings
        area.get_by_role('button', name='By region').click()
        expect(area.locator('#ob-country-lists h3')).to_contain_text(['Europe', 'Asia', 'America', 'Australia and Oceania', 'Africa'])
        # Open One Country view for Netherlands, find more, ban a server, then pardon
        area.locator('.ob-country-open').first.click()
        sheet = self.page.locator('#ob-country')
        expect(sheet).to_be_visible()
        expect(sheet.locator('.ob-server')).to_have_count(8)
        expect(sheet).to_contain_text('Servers found: 8')
        sheet.get_by_role('button', name='Find more servers here').click()
        expect(sheet.locator('#ob-country-message')).to_contain_text('Found more servers: 2.')
        self.assertNotIn('stop', self.stub.actions())
        self.page.once('dialog', lambda d: d.accept())
        sheet.locator('.ob-ban').nth(1).click()
        self.page.wait_for_timeout(300)
        self.assertEqual(self.last('countries.ban')['id'], nodes[1]['id'])
        # Back to Countries -> pardon appears
        self.page.locator('#ob-back').click()
        expect(area.get_by_role('button', name='Allow the servers you turned away: 1')).to_be_visible()
        area.get_by_role('button', name='Allow the servers you turned away: 1').click()
        expect(area.locator('#ob-countries-message')).to_contain_text('may be tried again')
        # How this works (5 short parts)
        area.get_by_role('button', name='How this works').click()
        how = self.page.locator('#ob-how')
        expect(how.locator('.ob-how-part')).to_have_count(5)
        for heading in ('Where the servers come from', 'Why more countries come', 'What a check is', 'What the numbers mean', 'Why a country can be empty'):
            expect(how).to_contain_text(heading)
        # No horizontal overflow at 320 px, as soon as the page has noticed its new width
        self.page.set_viewport_size(dict(width=320, height=700))
        self.until("document.documentElement.dataset.shellLayout === 'narrow'")
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 320)

    def test_places_light_animations_stop_when_reduced_or_hidden(self):
        self.context.close()
        self.context = self.page.context.browser.new_context(
            locale='en-US', service_workers='block', reduced_motion='reduce',
            viewport=dict(width=1280, height=900))
        self.page = self.context.new_page()
        self.page.route('**/api/unblock', lambda route: route.fulfill(
            status=200, content_type='application/json',
            body=json.dumps(self.stub.handle(json.loads(route.request.post_data or '{}')))))
        self.home()
        # With reduced motion every animation on #page-unblock is none
        self.assertEqual(self.page.evaluate("getComputedStyle(document.querySelector('#ob-scene-aurora')).animationName"), 'none')
        # Check CSS rules use steps() / finite animation
        css = (web_support.ROOT / 'frontend' / 'style' / 'unblock.css').read_text(encoding='utf-8')
        self.assertIn('steps(20, end) 1', css)
        self.assertIn('steps(8, end) infinite', css)
        shield_css = (web_support.ROOT / 'frontend' / 'style' / 'shield.css').read_text(encoding='utf-8')
        self.assertIn('steps(24, end) 1;', shield_css)  # the light runs once

    def test_places_fallback_language_has_no_raw_keys(self):
        self.page.goto(self.url + '#unblock')
        self.page.evaluate("localStorage.setItem('proxy-workbench-lang', 'de')")
        self.page.goto('about:blank')
        self.home()
        self.page.locator('#ob-tile-country').click()
        self.page.locator('#ob-countries').get_by_role('button', name='So funktioniert es').click()
        text = self.page.locator('#page-unblock').inner_text()
        self.assertNotIn('workspace.unblock.places.', text)

    def test_everything_of_the_start_page_fits_on_one_screen(self):
        """Connected through a stranger's server, with all the parts that can stand there on a quiet day."""
        self.stub.state['capabilities'] = dict(device=True)
        self.page.set_viewport_size(dict(width=1440, height=900))
        for lang in ('en', 'ru'):
            with self.subTest(lang=lang):
                self.page.goto(self.url + '#unblock')
                self.page.evaluate("code => localStorage.setItem('proxy-workbench-lang', code)", lang)
                self.page.goto('about:blank')
                self.abroad()
                self.page.locator('#ob-check-open').wait_for()
                self.page.wait_for_timeout(500)
                self.assertLessEqual(self.page.locator('#ob-home-ways').evaluate('item => item.getBoundingClientRect().bottom'), 900)
                shown = self.page.evaluate("""() => [...document.querySelectorAll('#ob-hero button, #ob-home button, #ob-home a')].filter(item => item.checkVisibility() && !item.closest('#ob-purpose-bar')).map(item => item.id || item.dataset.obOpen)""")
                self.assertEqual(shown, ['ob-connect', 'ob-place', 'ob-scope-whole', 'ob-check-open', 'ob-sd-hero', 'ob-home-own', 'ob-home-conf', 'ob-home-ways'])

    def test_another_server_and_a_star(self):
        from playwright.sync_api import expect
        self.needs('countries.other')
        self.needs('countries.star', 'id', 'on')
        self.stub.replies['countries.other'] = dict(ok=True, id='n2', country='NL', latency_ms=204)
        self.stub.replies['countries.star'] = dict(ok=True)
        self.abroad()
        expect(self.page.locator('#ob-hero').get_by_role('button', name='Another server')).to_have_count(0)      # One level deeper, with the country.
        self.page.locator('#ob-place').click()
        self.page.locator('#ob-countries').get_by_role('button', name='Another server').click()
        expect(self.page.locator('#ob-main-message')).to_contain_text('Now you use another server.')
        self.assertNotIn('auto.start', self.stub.actions())
        self.page.locator('#ob-place').click()
        star = self.page.locator('#ob-countries .ob-star').nth(1)
        expect(star).to_have_attribute('aria-pressed', 'false')
        star.click()
        self.until("true")
        self.page.wait_for_timeout(300)
        self.assertEqual((self.last('countries.star')['id'], self.last('countries.star')['on']), (self.stub.state['nodes'][1]['id'], True))
        # When no checked one is left, the search begins by itself and leaves the present one on.
        self.stub.replies['countries.other'] = dict(ok=False, code='no_other_server')
        self.stub.replies['auto.start'] = dict(ok=False, code='nothing_worked', reason='no_server_there')
        self.page.locator('#ob-countries').get_by_role('button', name='Another server').click()
        expect(self.page.locator('#ob-main-message')).to_contain_text('No other working server was found now.')

    def test_the_lists_are_read_when_the_countries_are_opened(self):
        from playwright.sync_api import expect
        self.needs('countries.read')
        rows = [dict(country='KH', count=7, own=0, working=0, latency_ms=None)]
        self.stub.replies['countries'] = dict(ok=True, countries=[], usual=['FR', 'KH'], chosen='', due=True)
        self.stub.replies['countries.read'] = dict(ok=True, countries=rows, usual=['FR'], chosen='', unnamed=3, due=False)
        self.home()
        self.page.locator('#ob-tile-country').click()
        area = self.page.locator('#ob-countries')
        expect(area).to_contain_text('In the lists: 7')
        expect(area).to_contain_text('3 more servers name no country.')
        # Without the consent nothing is read, and the page says what is missing.
        self.stub.replies['countries'] = dict(ok=True, countries=[], usual=['FR', 'KH'], chosen='', due=False)
        self.stub.state['options']['allow_public'] = False
        count = self.stub.actions().count('countries.read')
        self.page.goto('about:blank')
        self.open()
        self.page.locator('#ob-tile-country').click()
        expect(area).to_contain_text('is shown after you allow free servers')
        self.assertEqual(self.stub.actions().count('countries.read'), count)

    def test_finding2_hidden_disconnected_countries_asks_before_reading(self):
        from playwright.sync_api import expect
        self.needs('countries.read', 'agree')
        self.stub.state['options'].update(allow_public=True, hide_address=True)
        self.stub.replies['countries'] = dict(ok=True, countries=[], usual=['NL'], chosen='', due=False, read_asks=True)
        self.stub.replies['countries.read'] = lambda body: (
            dict(ok=True, countries=[dict(country='NL', count=5, own=0, working=0, latency_ms=None)], usual=[], chosen='', due=False, read_asks=False)
            if body.get('agree') is True else dict(ok=False, code='shows_address')
        )
        self.home()
        self.page.locator('#ob-tile-country').click()
        area = self.page.locator('#ob-countries')
        self.assertEqual(self.stub.actions().count('countries.read'), 0)
        read_btn = area.get_by_role('button', name='Read lists')
        expect(read_btn).to_be_visible()
        # Cancelling the confirm does not send agree=true.
        self.page.once('dialog', lambda d: d.dismiss())
        read_btn.click()
        self.page.wait_for_timeout(200)
        self.assertFalse(any(c.get('agree') is True for c in self.stub.calls if c['action'] == 'countries.read'))
        # Accepting sends agree=true and updates the list.
        self.page.once('dialog', lambda d: d.accept())
        read_btn.click()
        expect(area).to_contain_text('In the lists: 5')
        self.assertTrue(any(c.get('agree') is True for c in self.stub.calls if c['action'] == 'countries.read'))
        # Russian button label check.
        self.page.evaluate("localStorage.setItem('proxy-workbench-lang', 'ru')")
        self.page.goto('about:blank')
        self.home()
        self.page.locator('#ob-tile-country').click()
        expect(area.get_by_role('button', name='Прочитать списки')).to_be_visible()

    def test_finding7_ban_current_no_double_switch_and_pick_errors_and_connect(self):
        from playwright.sync_api import expect
        self.needs('countries.ban', 'id')
        self.needs('countries.pick', 'id')
        now = int(time.time())
        n1 = node(1, source='public', last=dict(ok=True, latency_ms=80, code=None, at=now), country='NL', country_checked=True)
        self.stub.state['nodes'] = [n1]
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        self.stub.state['options'].update(country='NL', allow_public=True)
        self.stub.state['session'].update(running=True, phase='connected', way='public', port=17890,
                                          current=dict(n1, latency_ms=80), address_hidden=True)
        self.stub.replies['countries'] = dict(ok=True, chosen='NL', usual=[], due=False, read_at=now, order='speed', banned=0, reading=False,
                                              countries=[dict(country='NL', count=2, own=0, working=1, latency_ms=80)])
        self.stub.replies['countries.servers'] = dict(ok=True, country='NL', known=2, left=0, can_more=False, banned=0, servers=[
            dict(id=n1['id'], name=None, own=False, star=False, ok=True, latency_ms=80, at=now, checked=True),
            dict(id='extra12345678901', name=None, own=False, star=False, ok=True, latency_ms=90, at=now, checked=True, extra=True),
        ])
        self.stub.replies['countries.ban'] = dict(ok=True, banned=1)
        self.stub.replies['countries.pick'] = dict(ok=False, code='shield_on')
        self.open()
        self.page.locator('#ob-place').click()
        area = self.page.locator('#ob-countries')
        # Ban current server: must NOT call countries.other afterwards.
        self.page.once('dialog', lambda d: d.accept())
        area.locator('.ob-ban').first.click()
        self.page.wait_for_timeout(300)
        self.assertIn('countries.ban', self.stub.actions())
        self.assertNotIn('countries.other', self.stub.actions())
        # Pick extra server with error: sheet stays open and shows the error.
        area.locator('.ob-server .ob-line').nth(1).click()
        expect(area).to_be_visible()
        expect(area.locator('#ob-countries-message')).not_to_be_empty()
        # Disconnected extra pick: calls countries.pick AND starts connection.
        self.stub.state['session'].update(running=False, phase='stopped', way=None, current=None, port=None)
        self.stub.replies['countries.pick'] = dict(ok=True, id='extra12345678901')
        self.page.goto('about:blank')
        self.open()
        self.page.locator('#ob-tile-country').click()
        area.locator('.ob-server .ob-line').nth(1).click()
        self.asked('start')
        self.assertIn('countries.pick', self.stub.actions())

    def test_finding8_and_9_more_cancel_in_countries_and_now_polling_after_reload(self):
        from playwright.sync_api import expect
        self.needs('countries.more', 'country')
        self.needs('countries.now')
        now = int(time.time())
        n1 = node(1, source='public', last=dict(ok=True, latency_ms=80, code=None, at=now), country='NL', country_checked=True)
        self.stub.state['nodes'] = [n1]
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        self.stub.state['options'].update(country='NL', allow_public=True)
        self.stub.state['session'].update(running=True, phase='connected', way='public', port=17890,
                                          current=dict(n1, latency_ms=80), address_hidden=True)
        self.stub.replies['countries'] = dict(ok=True, chosen='NL', usual=[], due=False, read_at=now, order='speed', banned=0, reading=False,
                                              countries=[dict(country='NL', count=5, own=0, working=1, latency_ms=80)])
        self.stub.replies['countries.servers'] = dict(ok=True, country='NL', known=5, left=4, can_more=True, banned=0, servers=[
            dict(id=n1['id'], name=None, own=False, star=False, ok=True, latency_ms=80, at=now, checked=True),
        ])
        self.stub.replies['countries.now'] = dict(ok=True, reading=False, countries=1, read_at=now, running=False,
                                                  country='', step='', widened=False, done=0, total=0,
                                                  more=dict(country='NL', done=3, total=10), reserve=False)
        # Simulate reload while a countries.more job is already running.
        self.stub.state['jobs'].append(dict(id='more99', action='countries.more', done=3, total=10, state='running', code=None, result=None))
        self.open()
        expect(self.page.locator('#ob-now')).to_contain_text('3 of 10', timeout=5000)
        # Cancel button appears in Countries panel too.
        self.page.locator('#ob-place').click()
        area = self.page.locator('#ob-countries')
        expect(area.get_by_role('button', name='Cancel')).to_be_visible()

    def test_finding11_reload_on_country_sheet_restores_or_falls_back(self):
        from playwright.sync_api import expect
        now = int(time.time())
        n1 = node(1, source='public', last=dict(ok=True, latency_ms=80, code=None, at=now), country='NL', country_checked=True)
        self.stub.state['nodes'] = [n1]
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        self.stub.state['options'].update(country='NL', allow_public=True)
        self.stub.replies['countries'] = dict(ok=True, chosen='NL', usual=[], due=False, read_at=now, order='speed', banned=0, reading=False,
                                              countries=[dict(country='NL', count=5, own=0, working=1, latency_ms=80)])
        self.stub.replies['countries.servers'] = dict(ok=True, country='NL', known=5, left=4, can_more=False, banned=0, servers=[
            dict(id=n1['id'], name=None, own=False, star=False, ok=True, latency_ms=80, at=now, checked=True),
        ])
        self.open()
        self.page.locator('#ob-tile-country').click()
        self.page.locator('#ob-countries .ob-country-open').first.click()
        expect(self.page.locator('#ob-country')).to_be_visible()
        self.assertIn('ob=country%2FNL', self.page.url)
        # Reload restores the Netherlands sheet.
        self.page.reload()
        expect(self.page.locator('#ob-country')).to_be_visible()
        expect(self.page.locator('#ob-panel-title')).to_have_text('Netherlands')
        expect(self.page.locator('#ob-country .ob-server')).to_have_count(1)
        # Direct ?ob=country without a code falls back to Countries panel.
        self.page.goto(self.url + '?ob=country#unblock')
        expect(self.page.locator('#ob-countries')).to_be_visible()

    def test_where_nothing_works_the_countries_that_do_are_offered(self):
        from playwright.sync_api import expect
        self.needs('countries')
        self.stub.replies['countries'] = dict(ok=True, countries=[dict(country='DE', count=9, own=0, working=2, latency_ms=90), dict(country='NL', count=5, own=0, working=0, latency_ms=None)], usual=[], chosen='NL')
        self.home(code='nothing_worked', country=dict(country='NL', known=5, left=0, more=True))
        self.stub.state['options']['country'] = 'NL'
        self.stub.state['session'].update(code='nothing_worked')
        self.page.reload()
        expect(self.page.locator('#ob-note')).to_contain_text('Checked 5 of 5.')
        expect(self.page.locator('#ob-again')).to_have_text('Search for more')
        works = self.page.locator('#ob-help-countries .ob-line')
        expect(works).to_have_count(1)
        expect(works).to_contain_text('Germany')

    def test_a_network_that_wants_something_first_is_named(self):
        from playwright.sync_api import expect
        self.home()
        for reason, words in (('sign_in_first', 'wants a sign-in or a payment first'), ('names_only', 'lets no site through')):
            self.stub.state['auto'].update(asked=True, code='nothing_worked')
            self.stub.state['session'].update(code='nothing_worked', reason=reason)
            self.page.reload()
            expect(self.page.locator('#ob-note')).to_contain_text(words)
            expect(self.page.locator('#ob-note')).not_to_contain_text('has closed every server')

    def test_one_door_leads_to_one_field_for_an_own_proxy(self):
        from playwright.sync_api import expect
        self.home()
        self.page.get_by_role('button', name='I have my own proxy').click()
        area = self.page.locator('#ob-more-keys')
        expect(self.page.locator('#ob-panel-title')).to_have_text('My own proxy')
        # No choice before the field: a title, the field with an example, one button.
        expect(area.locator('#ob-text')).to_be_focused()
        expect(area.locator('#ob-add > label')).to_have_text('Paste a server link or a proxy')
        expect(area.locator('#ob-text-hint')).to_contain_text('203.0.113.5:8080:login:password')
        self.assertEqual(area.locator('button:visible').all_inner_texts(), ['Check and connect'])
        self.assertNotRegex(area.inner_text(), r'(?i)vless|subscription|somebody')
        # Everything else the field accepts is one folded line.
        area.get_by_text('What else fits').click()
        expect(area).to_contain_text('VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC and WireGuard links')
        area.get_by_role('button', name='Open the file').click()
        expect(self.page.locator('#ob-receive-file')).to_be_focused()

    def test_what_experienced_people_need_is_folded_away(self):
        from playwright.sync_api import expect
        self.home()
        words = r'(?i)invit|somebody|\btor\b|warp|tunnel|my servers|set up my own'
        self.assertNotRegex(self.page.locator('#page-unblock').inner_text(), words)
        self.page.locator('#ob-home-ways').click()
        ways, group = self.page.locator('#ob-ways'), self.page.locator('#ob-experts')
        self.assertNotRegex(ways.inner_text(), words)
        expect(ways.locator('.ob-promo')).to_contain_text('Share the app')
        group.locator('summary').click()
        self.assertEqual(group.locator('button').evaluate_all('rows => rows.map(row => row.dataset.obOpen)'), ['keys', 'ports', 'watch', 'own', 'invite', 'help', 'homeexit', 'tor', 'warp', 'last', 'more'])
        for name, title in (('ports', 'Separate address for a browser profile'), ('own', 'My own server'), ('invite', 'An invitation from someone close'), ('tor', 'Tor'), ('last', 'When nothing else gets through')):
            group.locator(f'[data-ob-open={name}]').click()
            expect(self.page.locator('#ob-panel-title')).to_contain_text(title)
            if name == 'invite':        # The way for the other person, in the words that stand on the buttons now.
                way = [self.page.locator('#ob-home-ways'), group.locator('h3'), group.locator('[data-ob-open=help]')]
                for step in way:
                    expect(self.page.locator('#ob-invite-hint')).to_contain_text(step.text_content().strip())
            self.page.keyboard.press('Escape')
            self.until("!document.querySelector('#ob-panel').open")

    def test_a_pasted_proxy_is_checked_before_anything_is_switched_on(self):
        from playwright.sync_api import expect
        self.home()
        self.stub.replies['add'] = lambda body: self.stub.state['nodes'].append(node(1, name='203.0.113.5:8080', kind='http')) or dict(ok=True, added=0, duplicates=0, skipped=[], subscriptions=[], detecting=self.stub.job('proxies.detect', lambda: None, dict(added=1, ids=['n1'], unknown=[]))['job'])
        bad = dict(id='n1', name='203.0.113.5:8080', ok=False, code='proxy_address_refused', latency_ms=None, port=8080, kind='http', address=None, country=None, promised=None, other_country=False)
        self.stub.replies['proxies.check'] = lambda body: self.stub.job('proxies.check', lambda: None, dict(rows=[bad], working=0, mine='198.51.100.77'))
        self.page.locator('#ob-home-own').click()
        self.page.locator('#ob-text').fill('203.0.113.5:8080:login:secret-pass')
        with self.new_actions():
            self.page.locator('#ob-add-run').click()
            message = self.page.locator('#ob-main-message')
            expect(message).to_contain_text('nothing was switched on', timeout=15000)
        # The answer stands under the field, and the panel stays open for another try.
        expect(self.page.locator('#ob-more-keys #ob-main-message')).to_be_visible()
        expect(message).to_contain_text('Add your address in the account of the seller')
        expect(message).to_contain_text('198.51.100.77')
        self.assertNotIn('start', self.stub.actions())
        self.assertNotIn('secret-pass', self.page.content())

    def test_after_a_crash_the_settings_of_the_computer_come_first(self):
        from playwright.sync_api import expect
        self.stub.state.update(recovery=False, restoring=True)
        self.stub.replies['recover'] = dict(ok=False, code='system_proxy_failed', reason='settings_changed')
        self.home()
        # For its first seconds the application does this alone. Real computers were told of a failure meanwhile.
        expect(self.page.locator('#ob-headline')).to_have_text('One moment, please')
        self.assertNotIn('network settings are not back', self.page.locator('#ob-hero').inner_text())
        # A connection that comes back later is seen without a touch of the page.
        self.stub.state.update(restoring=False, returning=True)
        expect(self.page.locator('#ob-headline')).to_have_text('Open blocked sites', timeout=6000)
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.connected()
        expect(self.page.locator('#ob-headline')).to_have_text('You are connected', timeout=6000)
        self.stub.state['session'].update(running=False, phase='stopped', current=None)
        self.stub.state.update(recovery=True, restoring=False, returning=False, nodes=[])
        expect(self.page.locator('#ob-note')).to_contain_text('network settings are not back')
        # Neither another network nor a proxy helps here, so neither is offered.
        expect(self.page.locator('#ob-helps')).to_be_hidden()
        restore = self.page.locator('#ob-again')
        expect(restore).to_have_text('Restore the settings')
        restore.click()
        message = self.page.locator('#ob-main-message')
        expect(message).to_contain_text('press “Restore the settings” again')
        expect(message.get_by_role('button', name='Keep the current settings')).to_be_visible()
        # The service often manages it alone a moment later, and the page notices that by itself.
        self.stub.state['recovery'] = False
        self.page.reload()
        self.stub.state['recovery'] = True
        self.page.reload()
        expect(restore).to_have_text('Restore the settings')
        self.stub.state['recovery'] = False
        expect(self.page.locator('#ob-headline')).to_have_text('Open blocked sites', timeout=6000)

    def test_a_pasted_proxy_comes_before_a_country_chosen_earlier(self):
        from playwright.sync_api import expect
        self.home()
        self.stub.state['options']['country'] = 'DE'
        good = dict(id='n1', name='203.0.113.5:8080', ok=True, code=None, latency_ms=80, port=8080, kind='http', address=None, country='PL', promised=None, other_country=False)
        self.stub.replies['add'] = lambda body: self.stub.state['nodes'].append(node(1, name='203.0.113.5:8080', kind='http')) or dict(ok=True, added=0, duplicates=0, skipped=[], subscriptions=[], detecting=self.stub.job('proxies.detect', lambda: None, dict(added=1, ids=['n1'], unknown=[]))['job'])
        self.stub.replies['proxies.check'] = lambda body: self.stub.job('proxies.check', lambda: None, dict(rows=[good], working=1, mine=None))
        self.page.reload()
        expect(self.page.locator('#ob-country-now')).to_have_text('Germany')
        self.page.locator('#ob-home-own').click()
        self.page.locator('#ob-text').fill('203.0.113.5:8080:login:pass')
        self.page.locator('#ob-add-run').click()
        expect(self.page.locator('#ob-headline')).to_have_text('You are connected', timeout=15000)
        # On a real computer a free server in Germany was used, and nobody asked the proxy that was paid for.
        self.assertEqual(self.last('start')['country'], '')
        # Everything is as promised, so no list pushes the headline out of the window.
        expect(self.page.locator('#ob-main-message')).to_be_empty()

    def test_a_blocked_site_is_opened_through_a_server(self):
        from playwright.sync_api import expect
        self.stub.replies['diagnose'] = dict(ok=True, code='sni_blocked', confidence='high', evidence=[], advice=[dict(action='desync')])
        self.stub.replies['auto.start'] = dict(ok=True, way='public')
        self.home()
        self.way('why')
        self.page.locator('#ob-host').fill('https://news.test/a')
        self.page.locator('#ob-why-run').click()
        result = self.page.locator('#ob-why-result')
        expect(result).to_contain_text('Your network blocks this site')
        result.get_by_role('button', name='Open through a server').click()
        self.until("!document.querySelector('#ob-panel').open")
        self.page.wait_for_timeout(300)
        self.assertEqual(self.last('save_options')['must_open'], ['news.test'])
        self.assertIn('auto.start', self.stub.actions())

    def test_ai_services_are_checked_and_connected(self):
        from playwright.sync_api import expect
        self.needs('ai.services')
        services = [dict(id=name.lower(), name=name, site=name.lower() + '.com', source='https://example.org/terms', terms=None) for name in ('ChatGPT', 'Claude', 'Gemini', 'Grok')]
        self.stub.replies['ai.services'] = dict(ok=True, all='ai', services=services, notes=[dict(id='address', ru='x', en='A note about the account.')])
        self.stub.replies['sites.check'] = dict(ok=True, through=False, country='PL', checks=[dict(site='chatgpt.com', ok=True, code=None, service='chatgpt'), dict(site='gemini.com', ok=False, code='site_country', service='gemini')])
        self.stub.replies['auto.start'] = dict(ok=True, way='public')
        self.home()
        # Somebody who only wants ChatGPT finds it before any connection.
        self.way('ai')
        area = self.page.locator('#ob-ai')
        area.get_by_role('button', name='Claude').click()
        area.locator('#ob-ai-check').click()
        expect(area.locator('#ob-ai-result')).to_contain_text('From your address: Poland')
        expect(area.locator('#ob-ai-result')).to_contain_text('not available in the country of this address')
        self.assertEqual(self.last('sites.check')['sites'], ['chatgpt', 'gemini'])
        area.locator('#ob-ai-run').click()
        self.until("!document.querySelector('#ob-panel').open")
        self.page.wait_for_timeout(300)
        self.assertEqual(self.last('save_options')['must_open'], ['chatgpt', 'gemini'])
        self.assertIn('auto.start', self.stub.actions())

    def test_ai_services_show_opens_counts_and_country_suggestion(self):
        from playwright.sync_api import expect
        self.needs('ai.services')
        services = [dict(id=name.lower(), name=name, site=name.lower() + '.com', source='https://example.org/terms', terms=None) for name in ('ChatGPT', 'Claude', 'Gemini', 'Copilot')]
        self.stub.replies['ai.services'] = dict(ok=True, all='ai', services=services, notes=[], opens=None)
        self.home()
        self.stub.state['options'] = dict(country='HK', must_open=[], device=False, allow_public=True)
        self.page.reload()
        self.way('ai')
        area = self.page.locator('#ob-ai')
        expect(area.locator('#ob-ai-list')).not_to_contain_text('Opens in')
        expect(area.locator('#ob-ai-country')).to_be_hidden()

        # Once a fresh opens.json is present, counts and refusal suggestion appear.
        self.stub.replies['ai.services'] = dict(
            ok=True, all='ai', services=services, notes=[],
            opens=dict(checked_at='2026-12-25T13:00:00Z', services={
                'chatgpt': dict(opened=53, total=55, refused=['HK'], good=['DE', 'NL']),
                'claude': dict(opened=52, total=55, refused=['HK'], good=['DE', 'NL']),
                'gemini': dict(opened=48, total=55, refused=[], good=['DE', 'NL', 'HK']),
                'copilot': dict(opened=54, total=55, refused=[], good=['DE', 'NL', 'HK']),
            }),
        )
        self.page.locator('#ob-close').click()
        self.until("!document.querySelector('#ob-panel').open")
        self.page.locator('#ob-ways [data-ob-open="ai"]').click()
        expect(area.locator('#ob-ai-list')).to_contain_text('Opens in 53 of 55 countries')
        banner = area.locator('#ob-ai-country')
        expect(banner).to_be_visible()
        expect(banner).to_contain_text('Not in the chosen country. Try: Germany, Netherlands')
        banner.get_by_role('button', name='Choose Germany').click()
        self.page.wait_for_timeout(300)
        self.assertEqual(self.last('save_options')['country'], 'DE')
        expect(banner).to_be_hidden()

    def test_each_phone_has_its_own_road(self):
        from playwright.sync_api import expect
        self.needs('share.advise')
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.replies['share.clients'] = dict(ok=True, clients=[dict(id='workbench-vpn', name='Workbench VPN', platform='android', install_url='https://github.com/y', install_qr=QR)])
        self.stub.replies['share'] = dict(ok=True, links=[], qr_svg=None, codes=[QR, QR], file=None, deeplink=None, skipped=[])
        self.stub.replies['share.advise'] = dict(ok=True, clients=[dict(id='happ', name='Happ', count=1)])
        def page(body):
            return dict(ok=False, code='public_network', reason='open_wifi') if not body.get('accept_public') else dict(
                ok=True, address='192.168.1.2:4000', code='4821', url='http://192.168.1.2:4000/', qr_svg=QR, name='Happ', count=1, updates=False, strangers=False, skipped=[])
        self.stub.replies['share.page'] = page
        self.stub.replies['share.wifi'] = dict(ok=False, code='not_running')
        self.home()
        self.way('phone')
        area = self.page.locator('#ob-phone')
        area.get_by_role('button', name='Android').click()
        # One code at a time: two at once would confuse a camera.
        expect(area.locator('.ob-qr-stage img:visible')).to_have_count(1)
        area.get_by_role('button', name='The app is installed').click()
        expect(area.locator('#ob-android-how')).to_contain_text('My own proxy\u2069, press the button with the scan sign')
        expect(area.locator('#ob-android-place')).to_have_text('Code 1 of 2')
        area.locator('#ob-android-done').click()
        expect(area.locator('#ob-android-3')).to_contain_text('Allow VPN')
        area.get_by_role('button', name='iPhone').click()
        area.locator('#ob-apple-manual').click()
        area.get_by_role('button', name='With my server').click()
        message = area.locator('#ob-phone-message')
        expect(message).to_contain_text('This Wi-Fi has no password')
        message.get_by_role('button', name='Share here anyway').click()
        expect(area.locator('#ob-ios-how')).to_contain_text('install \u2068Happ')
        # Safari warns about the page of this computer, and the scanned code fills itself in.
        expect(area.locator('#ob-ios-place')).to_contain_text('Safari warns')
        expect(area.locator('#ob-ios-place')).to_contain_text('If the page asks for a code, it is 4821')
        area.get_by_role('button', name='Another way').click()
        area.locator('#ob-ios-wifi').click()
        expect(message).to_contain_text('First connect this computer')
        # A closed panel keeps nothing of the codes.
        self.page.locator('#ob-close').click()
        self.until("!document.querySelector('#ob-panel').open")
        self.assertEqual(area.locator('.ob-qr-stage:not([data-project-qr]) img[src]').count(), 0)      # The address of the project is no secret.

    def lend(self, **changes):
        """The connection of this computer as `share_home.WifiProxy` shows it."""
        row = dict(running=True, state='waiting', seconds=None, host='192.168.1.2', port=8888, devices=[], asking=[],
                   refused=[], invited=False, moved=False)
        self.stub.state['tools']['wifi'] = row | changes
        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")

    def test_a_console_is_let_in_with_one_press(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.home()
        self.way('phone')
        area = self.page.locator('#ob-phone')
        expect(area.locator('.ob-phone-os-card:visible b')).to_have_text(['Android phone', 'iPhone', 'TV and console', 'Router'])
        area.get_by_role('button', name='TV and console').click()
        expect(area.locator('#ob-phone-other')).to_be_hidden()
        area.locator('#ob-tv-address').click()
        area.get_by_role('button', name='Show the address').click()
        expect(area.locator('#ob-phone-message')).to_contain_text('First connect this computer')
        self.assertNotIn('share.home', self.stub.actions())
        self.stub.connected()
        self.stub.state['session'].update(way='key', mode='all', port=1234)

        def start(body):
            if not body.get('accept_public'):
                return dict(ok=False, code='public_network', reason='open_wifi')
            self.lend()
            return dict(ok=True, host='192.168.1.2', port=8888)
        self.stub.replies['share.home'] = start
        self.lend(running=False)
        self.until("document.querySelector('#ob-hero').dataset.phase === 'connected'")
        area.get_by_role('button', name='Show the address').click()
        area.locator('#ob-phone-message').get_by_role('button', name='Share here anyway').click()
        expect(area.locator('#ob-tv-host')).to_have_text('192.168.1.2')
        expect(area.locator('#ob-tv-port')).to_have_text('8888')
        expect(area.locator('#ob-tv-state')).to_contain_text('Waiting')
        expect(area.locator('#ob-tv-address-step')).to_contain_text('Online play usually goes past it')
        self.lend(asking=[dict(address='192.168.1.23', says='PlayStation')])
        asks = area.locator('#ob-home-asks')
        expect(asks).to_contain_text('192.168.1.23')
        expect(asks).to_contain_text('Is it your console or TV?')

        def allow(body):
            self.lend(devices=[dict(address=body['address'], state='opened', by='hand', says='PlayStation')])
            return dict(ok=True)
        self.stub.replies['share.allow'] = allow
        asks.get_by_role('button', name='Yes, allow').click()
        self.until("!document.querySelector('#ob-home-asks').childElementCount")
        self.assertEqual('192.168.1.23', self.last('share.allow')['address'])
        expect(area.locator('#ob-tv-state')).to_contain_text('Start the internet check')
        expect(area.locator('#ob-home-members')).to_contain_text('PlayStation')
        self.stub.replies['share.forget'] = dict(ok=True)
        area.locator('#ob-home-members').get_by_role('button', name='Remove').click()
        self.until("!document.querySelector('#ob-phone').hasAttribute('data-ob-busy')")
        self.assertEqual('192.168.1.23', self.last('share.forget')['address'])
        expect(area.locator('#ob-phone-message')).to_contain_text('Turn the proxy off on the device too')
        # A second device does not count as working because the first one does, and a no by mistake can be taken back.
        self.stub.replies['share.allow'] = dict(ok=True)
        self.lend(devices=[dict(address='192.168.1.23', state='working', by='hand', says='PlayStation'),
                           dict(address='192.168.1.24', state='opened', by='hand', says=None)],
                  refused=[dict(address='192.168.1.25', says='LG TV')])
        expect(area.locator('#ob-tv-state')).to_contain_text('Start the internet check')
        denied = area.locator('#ob-home-members li').last
        expect(denied).to_contain_text('you said no')
        denied.get_by_role('button', name='Allow').click()
        self.until("!document.querySelector('#ob-phone').hasAttribute('data-ob-busy')")
        self.assertEqual('192.168.1.25', self.last('share.allow')['address'])
        # Behind a new address nothing comes back by itself.
        self.lend(state='paused', moved=True)
        expect(area.locator('#ob-tv-state')).to_contain_text('The address of this computer has changed')
        expect(area.locator('#ob-tv-start')).to_be_visible()
        # What cannot take a proxy is told so, and led to the router.
        area.get_by_role('button', name='Another way').click()
        area.locator('#ob-tv-screen').click()
        expect(area.locator('#ob-tv-screen-step')).to_contain_text('An Xbox has no proxy setting')
        area.locator('#ob-tv-router-too').click()
        expect(area.locator('#ob-road-router')).to_be_visible()

    def test_several_phones_go_through_this_computer(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.connected()
        self.stub.state['session'].update(way='key', mode='all', port=1234)
        count = []

        def wifi(body):
            count.append(1)
            self.lend(state='waiting', devices=[dict(address=f'192.168.1.{20 + at}', state='working', by='code', says='iPhone')
                                                for at in range(len(count) - 1)])
            return dict(ok=True, url='http://192.168.1.2:8888/x', qr_svg=QR, minutes=0, address='192.168.1.2:8888')
        self.stub.replies['share.wifi'] = wifi
        self.stub.replies['share.wifi_stop'] = lambda body: self.stub.state['tools'].pop('wifi') and dict(ok=True)
        self.home()
        self.way('phone')
        area = self.page.locator('#ob-phone')
        area.get_by_role('button', name='iPhone').click()
        area.locator('#ob-apple-manual').click()
        area.locator('#ob-ios-wifi').click()
        expect(area.locator('#ob-ios-state')).to_contain_text('Waiting for the phone')
        expect(area.locator('#ob-ios-state')).to_contain_text('sites see your address')
        expect(area.locator('#ob-ios-more')).to_be_hidden()
        self.lend(state='working', devices=[dict(address='192.168.1.20', state='working', by='code', says='iPhone')])
        area.get_by_role('button', name='One more phone').click()
        expect(area.locator('#ob-ios-state')).to_contain_text('Waiting for the phone')
        expect(area.locator('#ob-home-count')).to_have_text('Devices allowed: 1')
        self.assertEqual(2, len(count))
        # Nobody opened the second code in time: it goes from the screen, and the button makes the next one.
        here = [dict(address='192.168.1.20', state='working', by='code', says='iPhone')]
        self.lend(invited=True, devices=here)
        expect(area.locator('#ob-home-count')).to_have_text('Devices allowed: 1')
        expect(area.locator('#ob-ios-code')).to_be_visible()
        self.until("document.querySelector('#ob-ios-more').hidden")
        self.seen()
        self.lend(invited=False, devices=here)
        expect(area.locator('#ob-ios-state')).to_contain_text('This code no longer works')
        expect(area.locator('#ob-ios-code')).to_be_hidden()
        area.get_by_role('button', name='One more phone').click()
        expect(area.locator('#ob-ios-code')).to_be_visible()
        self.assertEqual(3, len(count))
        area.get_by_role('button', name='Turn off for all').click()
        expect(area.locator('#ob-home-list')).to_be_hidden()
        self.assertIn('share.wifi_stop', self.stub.actions())

    def test_the_start_page_says_that_a_device_asks(self):
        from playwright.sync_api import expect
        self.stub.connected()
        self.home()
        tile = self.page.locator('#ob-tile-asking')
        expect(self.page.locator('#ob-home-ways')).to_be_visible()
        expect(tile).to_be_hidden()                              # Nobody asks, so the start page does not speak of devices.
        self.lend(asking=[dict(address='192.168.1.23', says=None)])
        expect(tile.get_by_text('A device asks for access')).to_be_visible()
        expect(tile.get_by_text('TV, console')).to_be_hidden()
        tile.click()
        expect(self.page.locator('#ob-home-asks')).to_contain_text('Is it yours?')

    def test_a_router_gets_a_file_and_three_steps(self):
        from playwright.sync_api import expect
        self.home()
        self.way('phone')
        area = self.page.locator('#ob-phone')
        area.get_by_role('button', name='Router').click()
        area.locator('#ob-router-openclash').click()
        expect(area.locator('#ob-router-empty')).to_contain_text('A router needs a server of your own')
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20)), node(2, name='Old', last=dict(passed(0), ok=False)),
                                    node(3, name='Tunnel', kind='wireguard'), node(4, name='Second', kind='wireguard'),
                                    node(5, name='Free', source='public', last=passed(9))]
        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        self.stub.replies['share'] = lambda body: dict(ok=True, links=None, qr_svg=None, deeplink=None, skipped=[], file=dict(
            name='profile.yaml' if body['client'].endswith('openclash') else 'Second-1.conf', content='x', encoding='text'))
        with self.page.expect_download() as download:
            area.locator('#ob-router-save').click()
        self.assertEqual('profile.yaml', download.value.suggested_filename)
        self.assertEqual((['n1'], 'router-openclash'), (self.last('share')['ids'], self.last('share')['client']))
        expect(area.locator('#ob-phone-message')).to_contain_text('step 2')
        area.get_by_role('button', name='Another way').click()
        area.locator('#ob-router-wireguard').click()
        area.locator('#ob-router-key').select_option('n4')
        with self.page.expect_download():
            area.locator('#ob-router-save').click()
        self.assertEqual((['n4'], 'router-wireguard'), (self.last('share')['ids'], self.last('share')['client']))
        self.stub.replies['share'] = dict(ok=True, links=None, qr_svg=None, deeplink=None, file=None, skipped=[dict(id='n4', code='unsupported_amnezia')])
        area.locator('#ob-router-save').click()
        expect(area.locator('#ob-phone-message')).to_contain_text('masked kind of WireGuard')
        # Without either of them the computer is the way.
        area.get_by_role('button', name='Another way').click()
        area.locator('#ob-router-none').click()
        expect(area.locator('#ob-road-tv')).to_be_visible()

    def test_the_moment_before_the_system_is_switched_is_no_refusal(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(84), country='NL', country_checked=True)]
        self.stub.connected()
        session, headline = self.stub.state['session'], self.page.locator('#ob-headline')
        for value in (None, False):             # On a real Windows both were seen, for two seconds.
            session.update(way='key', mode='all', sites='direct', system_proxy=value, system_proxy_wanted=True, port=1234)
            self.home()
            expect(headline).to_have_text('One moment, please')
            self.assertNotIn('set up yourself', self.page.locator('#ob-hero').inner_text())
        session.update(system_proxy=True, sites='connection')
        expect(headline).to_have_text('You are connected')
        # Once the system has refused, nobody wants it any more, and the page says so.
        session.update(system_proxy=False, sites='direct', system_proxy_wanted=False)
        expect(headline).to_have_text('Your browser goes past the VPN')

    def test_connected_says_country_speed_and_traffic(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(84), country='NL', country_checked=True)]
        self.stub.connected()
        session = self.stub.state['session']
        session.update(way='key', mode='all', sites='connection', address_hidden=True, since=int(time.time()) - 75, up=1000, down=1000,
                       current=dict(id='n1', name='Mine', latency_ms=84, source='personal', tool=None))
        self.home()
        expect(self.page.locator('#ob-headline')).to_have_text('You are connected')
        expect(self.page.locator('#ob-place')).to_contain_text('Netherlands')
        expect(self.page.locator('#ob-place')).to_contain_text('Fast connection')
        expect(self.page.locator('#ob-shield')).to_have_text('Sites see Netherlands, not you')
        session.update(down=5_001_000, up=1000)
        self.until("parseFloat(document.querySelector('#ob-flow-down').textContent) > 3")
        self.way('ai')
        expect(self.page.locator('#ob-ai')).to_be_visible()

    def test_the_vpn_of_the_computer_says_why_it_is_not_on(self):
        from playwright.sync_api import expect
        self.needs('start', 'device')
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.state['capabilities'] = dict(device=True)
        self.stub.connected()
        self.stub.state['session'].update(way='key', mode='all', sites='connection', device=False)
        self.home()
        switch = self.page.locator('#ob-device-switch')
        expect(switch).to_be_hidden()
        self.page.locator('#ob-home-ways').click()
        expect(self.page.locator('#ob-device-sub')).to_contain_text('The system will ask for your password')
        self.stub.replies['start'] = dict(ok=False, code='pkexec_missing')
        switch.click()
        # What the system answers stands beside the round button, so the page goes back there.
        expect(self.page.locator('#ob-main-message')).to_contain_text('Install the package pkexec')
        expect(self.page.locator('#ob-main-message')).to_be_visible()
        expect(switch).to_have_attribute('aria-checked', 'false')
        self.assertIs(self.last('save_options')['device'], False)
        self.stub.state['session'].update(device=True)
        self.page.reload()
        expect(switch).to_have_attribute('aria-checked', 'true')

    def test_tor_can_be_found_when_its_site_is_blocked(self):
        from playwright.sync_api import expect
        self.open()
        area = self.section('tor')
        expect(area.locator('#ob-tor-missing')).to_contain_text('gettor@torproject.org')
        links = area.locator('#ob-tor-missing a').evaluate_all('rows => rows.map(row => [row.href, row.rel, row.target])')
        self.assertEqual([row[0] for row in links], ['https://archive.org/details/@gettor', 'https://tor.eff.org/'])
        self.assertEqual({(rel, target) for _, rel, target in links}, {('noopener noreferrer', '_blank')})
        self.assertIn('After you start the app again', self.section('telegram').inner_text())
        # Another part of the application holds the proxy settings of the computer.
        self.stub.replies['telegram.start'] = dict(ok=False, code='session_busy')
        self.page.locator('#ob-tg-open').click()
        expect(self.page.locator('#ob-tg-message')).to_contain_text('Another part of this app')

    def test_helping_strangers_is_off_until_the_consent(self):
        from playwright.sync_api import expect
        self.open()
        area = self.section('volunteer')
        expect(area.locator('#ob-volunteer-stop')).to_be_hidden()
        area.locator('#ob-volunteer-program').fill('/opt/snowflake-proxy')
        area.locator('#ob-volunteer-from').fill('22:00')
        area.get_by_role('button', name='See what will change').click()
        expect(area.locator('#ob-volunteer-message')).to_contain_text('Fill in both times')
        area.locator('#ob-volunteer-to').fill('07:30')
        area.get_by_role('button', name='See what will change').click()
        expect(area.locator('#ob-volunteer-notes li')).to_have_count(4)
        self.assertEqual(self.last('volunteer.preview'), dict(action='volunteer.preview', program='/opt/snowflake-proxy', capacity=5,
                                                              hours='22:00-07:30', daily_mb=2000, on_battery=False, on_metered=False))
        run = area.locator('#ob-volunteer-run')
        expect(run).to_be_disabled()
        self.assertNotIn('volunteer.start', self.stub.actions())
        area.locator('#ob-volunteer-agree').check()
        run.click()
        expect(area.locator('#ob-volunteer-now')).to_contain_text('Connections helped: 3. Traffic today: 120 MB / 2 GB, in all: 4.5 GB.')
        self.assertEqual(self.last('volunteer.start')['confirm'], 'confirm-help')
        area.locator('#ob-volunteer-stop').click()
        expect(area.locator('#ob-volunteer-form')).to_be_visible()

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
        phone = self.other_apps()
        phone.locator('#ob-phone-app').select_option('happ')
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
        self.assertEqual(self.page.evaluate('window.fixtureSeen'), [])
        for secret in HIDDEN:
            self.assertNotIn(secret, self.page.content())
        # The observer does see what is there only for a moment.
        self.page.evaluate("async name => { document.body.dataset.probe = name; await null; delete document.body.dataset.probe; }", HIDDEN[0])
        self.assertIn(HIDDEN[0], self.page.evaluate('window.fixtureSeen'))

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
        message.get_by_role('button', name='Use for the browser and most programs').click()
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
        routes.get_by_label('Only sites from my list').check()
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
        expect(own.locator('#ob-own-message')).to_contain_text('Servers added: 1')
        self.assertEqual(self.last('server.install')['confirm'], 'confirm-server')

    def test_pinned_key_can_be_released_and_settings_recovered(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1), node(2)]
        self.stub.state['recovery'] = True
        self.open()
        keep, plain = self.page.locator('#ob-recover-keep'), self.stub.replies
        expect(keep).to_be_hidden()
        # Somebody else changed the settings, so only the person can decide to leave them.
        plain['recover'] = dict(ok=False, code='system_proxy_failed', reason='settings_changed')
        self.page.locator('#ob-recover-run').click()
        expect(self.page.locator('#ob-main-message')).to_contain_text('press “Restore the settings” again')
        del plain['recover']
        keep.click()
        expect(self.page.locator('#ob-recover')).to_be_hidden()
        self.assertIs(self.last('recover')['keep'], True)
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
        for _ in range(4):
            self.page.keyboard.press('Tab')
            order.append(self.page.evaluate("document.activeElement.closest('details')?.id || document.activeElement.id"))
        self.assertEqual(order, ['ob-tile-country', 'ob-more-keys', 'ob-homepc', 'ob-why'])     # "Nearby" waits for the service.
        # The state is a heading. What is said stands beside it, because VoiceOver reads the old text inside of a heading.
        self.assertEqual(self.page.locator('#ob-said').get_attribute('role'), 'status')
        self.assertIsNone(self.page.locator('#ob-state').get_attribute('role'))


if __name__ == '__main__':
    unittest.main()
