"""Owner-imported access with and without an upstream login on one authenticated port."""
import base64
import gzip
import json
import os
import socket
import ssl
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import exit_country, check as personal_check
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.providers import test_exit_sample_tls as echo, test_groupproxy214 as clients
from tests.proxies.own import test_teams218 as tls, test_vaultqueue213 as saved
from tests.web.test_quick_start_browser import QuickStartFixture


def prepare(case):
    case.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
    case.upstream = case.enterContext(socket.socket())
    case.upstream.bind(('127.0.0.1', 0))
    case.upstream.listen()
    case.upstream.settimeout(4)
    port = case.upstream.getsockname()[1]
    text = f'http://user1:test-only@edge.invalid:{port}\nhttp://free.invalid:{port}'
    plan = saved.SavedGroup.review(case, text)
    case.rows = case.desk.listing()['items']
    case.now = time.time()
    for entry, country in zip(case.rows, ('DE', 'NL'), strict=True):
        case.observe(entry, country)
    case.post('save-group', **saved.save_request(plan))
    return case.post('open-group')


def without_login(case, profile, port):
    client = clients.http(case, port, profile)
    remote = case.enterContext(case.upstream.accept()[0])
    remote.settimeout(4)
    head = remote.recv(4096)
    case.assertTrue(head.startswith(b'CONNECT site.invalid:443 HTTP/1.1\r\n'))
    case.assertNotIn(b'authorization:', head.lower())
    case.assertNotIn(profile['password'].encode(), head)
    remote.sendall(b'HTTP/1.1 200 OK\r\n\r\nsecond')
    data = client.recv(4096)
    case.assertIn(b' 200 ', data)
    if not data.endswith(b'second'):
        case.assertEqual(client.recv(6), b'second')


def examples(self):
    ca = echo.issue('Mixed group local test')
    pair = echo._leaf_cert(ca)
    cert = self.home / 'echo.pem'
    cert.write_bytes(echo.pem(pair) + echo.private_key(pair))
    self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    self.tls.load_cert_chain(cert)
    context = ssl.create_default_context(cadata=echo.pem(ca).decode())
    self.enterContext(patch.object(proxytool, 'TLS', context))
    self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
    first = geoip.default_path(self.home)
    first.parent.mkdir(exist_ok=True)
    first.write_bytes(gzip.compress(echo.DBIP_CSV.encode()))
    other = self.home / 'second.csv'
    other.write_text(echo.DBIP_CSV + '10.0.0.0,10.0.0.2,FR\n')
    self.enterContext(patch.dict(os.environ, {exit_country.ENV_NAME: str(other)}))
    nodes = [echo.ExitSampleTLSTests._serve(self, [(200, addr.encode())] * 4)
             for addr in (echo.IP_A, echo.IP_B)]
    self.desk.handle('profile-save', dict(tls.PROFILE, interval_min=0))
    # A private access and an authorized free service in separate files.
    private = f'http://user1:test-only@edge.invalid:{nodes[0].server_port}'
    port = nodes[1].server_port
    free = json.dumps(dict(sources=[], freeproxies=[dict(
        type='http', address=dict(hostname='free.invalid', port=port),
        key=f'free.invalid#{port}', auth=None)]))
    return nodes, context, private, free


def verify_paths(self, users, port, context, nodes):
    for user, expected in zip(users, (echo.IP_A, echo.IP_B), strict=True):
        for _ in range(2):
            with socket.create_connection(('127.0.0.1', port), timeout=5) as raw:
                auth = base64.b64encode((user['username'] + ':' + user['password']).encode())
                raw.sendall(b'CONNECT echo.example.test:443 HTTP/1.1\r\nHost: echo.example.test:443\r\n'
                            b'Proxy-Authorization: Basic ' + auth + b'\r\n\r\n')
                self.assertIn(b' 200 ', raw.recv(4096))
                with context.wrap_socket(raw, server_hostname='echo.example.test') as conn:
                    conn.sendall(b'GET /ip HTTP/1.1\r\nHost: echo.example.test\r\nConnection: close\r\n\r\n')
                    with conn.makefile('rb') as reply:
                        self.assertEqual(reply.read().split(b'\r\n\r\n', 1)[1], expected.encode())
    for i, node in enumerate(nodes):
        self.assertEqual(len(node.tunnels), 3)
        for _, headers in node.tunnels:
            self.assertEqual(headers.get('Proxy-Authorization'), None if i else
                             'Basic ' + base64.b64encode(b'user1:test-only').decode())
        for _, headers in node.requests:
            self.assertNotIn('Proxy-Authorization', headers)

@unittest.skipUnless(file_vault.supported(), 'encrypted file required')
class Mixed(unittest.TestCase):
    setUp = saved.SavedGroup.setUp
    post = saved.SavedGroup.post
    observe = saved.SavedGroup.observe

    def request(self, plan):
        self.assertEqual([e['line'] for e in plan['exits']], [1])
        self.assertEqual([e['line'] for e in plan['no_login_exits']], [2])
        return dict(batch=plan['batch'], confirm=True, port=clients.spare_port(), confirm_no_login=[2],
                    profiles=plan['exits'] + plan['no_login_exits'])

    def test_conflict_or_oversize_in_either_input_blocks_both(self):
        private = 'http://user1:test-only@edge.invalid:8080'
        second = 'http://free.invalid:8080'
        result = self.post('preview', text=private, additional=private + '\n' + second)
        self.assertEqual((result['valid'], result['duplicates']), (2, 1))
        result = self.post('preview', text=private, additional=private.replace('test-only', 'replacement'))
        self.assertIsNone(result['ticket'])
        self.assertEqual(result['issues'], [dict(line=2, code='conflicting_password')])
        result = self.post('preview', 409, text=private, additional='\n'.join([second] * 1000))
        self.assertEqual(result['code'], 'too_many_rows')
        self.post('preview', 409, text=private, additional=second + ' ' * (2 * 1024**2 - len(second)))
        self.post('preview', 400, text=private, additional=None)
        self.assertFalse(self.desk.listing()['items'])

    def test_failed_upstream_never_uses_the_other_login(self):
        args = self.request(prepare(self))
        current = self.post('start-group-port', **args)
        paid, free = current['profiles']
        client = clients.http(self, args['port'], free)
        with self.upstream.accept()[0] as remote:
            remote.settimeout(4)
            self.assertNotIn(b'authorization:', remote.recv(4096).lower())
            remote.sendall(b'HTTP/1.1 407 Proxy Authentication Required\r\nContent-Length: 0\r\n\r\n')
        self.assertNotIn(b' 200 ', client.recv(4096))
        self.upstream.setblocking(False)
        with self.assertRaises(BlockingIOError):
            self.upstream.accept()
        self.upstream.settimeout(4)
        other = clients.http(self, args['port'], paid)
        clients.upstream(self, 1)
        self.assertIn(b' 200 ', other.recv(4096))
        self.post('stop-group-port', confirm=True, binding=current['binding'])

    def test_reviews_are_scoped_to_exact_lines_and_upstream_mode(self):
        plan = prepare(self)
        args = self.request(plan)
        approved, basic = args['profiles']
        bare = dict(args)
        del bare['confirm_no_login']
        self.post('start-group-port', 409, **bare)
        self.post('start-group-port', 409, **dict(args, confirm_no_login=[1, 2]))
        for lines in ([True], '2', True, [2, 2], []):
            self.post('start-group-port', 400, **dict(args, confirm_no_login=lines))
        self.post('start-group-port', 409, **dict(args, profiles=[approved, dict(basic, proof=approved['proof'])]))
        self.post('start-group-port', 409, **basic, batch=plan['batch'], confirm=True, port=args['port'])
        self.observe(self.rows[1], 'NL', age=901)
        self.post('start-group-port', 409, **args)
        self.assertNotIn('no_login_exits', self.post('open-group'))
        self.assertIsNone(self.desk.listener)

    def test_pinned_routes_survive_restart_but_permission_and_local_passwords_do_not(self):
        plan = prepare(self)
        args = self.request(plan)
        current = self.post('start-group-port', **args, remember=plan['slot'])
        a, b = current['profiles']
        self.assertIn(b' 407 ', clients.http(self, args['port'], dict(b, password=a['password'])).recv(4096))
        client = clients.http(self, args['port'], a)
        clients.upstream(self, 1)
        self.assertIn(b' 200 ', client.recv(4096))
        without_login(self, b, args['port'])
        self.post('stop-group-port', confirm=True, binding=current['binding'])
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=saved.PHRASE))
        plan = self.post('open-group')
        restore = dict(self.request(plan), port=args['port'], resume=plan['slot'])
        del restore['confirm_no_login']
        self.post('start-group-port', 409, **restore)
        reopened = self.post('start-group-port', **restore, confirm_no_login=[2])
        fresh = reopened['profiles'][1]
        self.assertNotEqual(fresh['password'], b['password'])
        self.assertIn(b' 407 ', clients.http(self, args['port'], b).recv(4096))
        without_login(self, fresh, args['port'])
        self.post('stop-group-port', confirm=True, binding=reopened['binding'])
        self.assertEqual(self.desk.listing()['items'][1]['traffic_bytes'], 12)

    def test_two_real_tls_checks_and_private_client_paths(self):
        nodes, context, private, free = examples(self)
        preview = self.post('preview', text=private, additional=free)
        self.assertEqual([s['offset'] for s in preview['sources']], [0, 1])
        self.assertEqual((preview['valid'], preview['authenticated']), (2, 1))
        request = dict(ticket=preview['ticket'], storage='file')
        request['comparison'] = self.post('compare', **request)['comparison']
        imported = self.post('import', **request, include_batch=True, confirm=True)
        scope = self.post('review-group', batch=imported['batch'])
        self.post('save-group', **saved.save_request(scope))
        plan = self.post('open-group')
        self.post('check-group', batch=plan['batch'], approval=plan['approval'], confirm=True,
                  profile=plan['profiles'][0]['token'])
        self.desk.worker.join(8)
        plan = self.post('review-group', batch=plan['batch'])
        args = self.request(plan)
        self.assertEqual([r['country'] for r in args['profiles']], ['DE', 'NL'])
        ready = self.post('start-group-port', **args)
        verify_paths(self, ready['profiles'], args['port'], context, nodes)
        self.post('stop-group-port', confirm=True, binding=ready['binding'])


@unittest.skipUnless(file_vault.supported(), 'encrypted file required')
class Desktop(QuickStartFixture):
    observe = saved.SavedGroup.observe
    post = saved.SavedGroup.post

    def test_two_local_exports_share_one_review_in_chrome(self):
        from playwright.sync_api import expect
        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')
        card.get_by_role('button', name='Import my exported list').click()
        card.locator('input[type=file]').set_input_files([
            dict(name='own.txt', mimeType='text/plain', buffer=b'http://owner:test-only@edge.invalid:8080'),
            dict(name='free.csv', mimeType='text/csv', buffer=b'host,port,protocol\nfree.invalid,8080,http')])
        card.get_by_role('button', name='Review records').click()
        expect(card).to_contain_text('File 2 · CSV · add 1')
        self.assertNotIn('test-only', card.inner_text())
        card.locator('select').select_option('session')
        card.get_by_role('checkbox').check()
        self.page.once('dialog', lambda d: d.accept())
        card.get_by_role('button', name='Import to My proxies').click()
        expect(card.locator('p[role=status]')).to_contain_text('Added 2')
        self.assertCountEqual([v['auth'] for v in self.app.personal.listing()['items']], [True, False])

    def test_migrate_two_lists_check_country_and_use_both_logins_in_chrome(self):
        from playwright.sync_api import expect
        self.desk = self.app.personal
        self.desk.handle('vault-create', dict(password=saved.PHRASE, confirm=True))
        nodes, context, private, free = examples(self)
        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')
        self.page.on('dialog', lambda d: d.accept())

        def click(name):
            card.get_by_role('button', name=name).click()

        click('Import my exported list')
        card.locator('input[type=file]').set_input_files([
            dict(name='own.txt', mimeType='text/plain', buffer=private.encode()),
            dict(name='free.json', mimeType='application/json', buffer=free.encode())])
        click('Review records')
        expect(card).to_contain_text('File 2 · Scrapoxy Proxy List')
        card.locator('select').first.select_option('file')
        card.get_by_role('checkbox').check()
        click('Import to My proxies')
        click('Review all matching accounts')
        click('Save group in encrypted file')
        expect(card).to_contain_text('Group saved.')
        click('Open saved Scrapoxy group')
        card.get_by_label('Saved check profile').select_option(index=1)
        click('Check all matching accounts')
        card.get_by_label('Assign clients to different accounts').check()
        labels = ['Line 1 · DE', 'Line 2 · NL · No upstream login']
        for name in labels:
            card.get_by_role('checkbox', name=name).check()
        card.get_by_label('I have permission to use the selected proxies', exact=False).check()
        port = clients.spare_port()
        card.get_by_label('Fixed local port').fill(str(port))
        click('Start protected group gateway')
        users = []
        for i, name in enumerate(labels, 1):
            line = card.get_by_role('group', name=name)
            expect(line).to_contain_text('workbench-' + str(i))
            line.get_by_role('button', name='Show temporary password').click()
            users.append(dict(username='workbench-' + str(i), password=line.locator('code').inner_text()))
        verify_paths(self, users, port, context, nodes)
        click('Stop private gateway')
        expect(card.get_by_label('Fixed local port')).to_be_visible()
        self.assertIsNone(self.desk.listener)

    def test_explicit_consent_for_each_mixed_group(self):
        from playwright.sync_api import expect
        self.desk = self.app.personal
        self.desk.handle('vault-create', dict(password=saved.PHRASE, confirm=True))
        prepare(self)
        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')
        card.get_by_role('button', name='Import my exported list').click()
        card.get_by_role('button', name='Open saved Scrapoxy group').click()
        card.get_by_label('Assign clients to different accounts').check()
        card.get_by_role('checkbox', name='Line 1 · DE').check()
        choice = card.get_by_role('checkbox', name='Line 2 · NL · No upstream login')
        choice.check()
        launch = card.get_by_role('button', name='Start protected group gateway')
        allow = card.get_by_role('checkbox', name='I have permission to use the selected proxies')
        expect(launch).to_be_disabled()
        allow.check()
        expect(launch).to_be_enabled()
        choice.uncheck()
        choice.check()
        expect(allow).not_to_be_checked()
        allow.check()
        port = clients.spare_port()
        card.get_by_label('Fixed local port').fill(str(port))
        dialogs = []
        self.page.once('dialog', lambda d: (dialogs.append(d.message), d.accept()))
        launch.click()
        line = card.get_by_role('group', name='Line 2 · NL · No upstream login')
        expect(line).to_contain_text('workbench-2')
        self.assertIn('Lines without an upstream login · 2', dialogs[0])
        line.get_by_role('button', name='Show temporary password').click()
        without_login(self, dict(username='workbench-2', password=line.locator('code').inner_text()), port)
        self.page.once('dialog', lambda d: d.accept())
        card.get_by_role('button', name='Stop private gateway').click()
        expect(card.get_by_label('Fixed local port')).to_be_visible()
        self.assertIsNone(self.desk.listener)
