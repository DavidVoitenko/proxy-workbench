"""Automatic exit change from the page and the command line, with real loopback proxies."""
import base64
import contextlib
import io
import json
from pathlib import Path
import socket
import socketserver
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.cli import parser as cli_parser, rotation as rotation_cli
from proxy_workbench.gateway import server as gateway, recovery as gateway_recovery
from proxy_workbench.proxies.own import own_exits
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.gateway.rotation import settings as rotation_settings
from proxy_workbench.gateway.rotation.mobile import Result
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.support import web_support as ws
from tests.support.gateway_support import write_export

PATH = '/api/rotation'
SETTINGS = dict(rotation_settings.DEFAULTS, enabled=True)


class Exit(socketserver.ThreadingTCPServer):
    """One HTTP proxy that answers every request with the same status and remembers the logins."""
    daemon_threads = True

    def __init__(self, status):
        self.status, self.logins = status, []
        super().__init__(('127.0.0.1', 0), self.Reply)

    class Reply(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(3)
            login = None
            with contextlib.suppress(OSError):
                while (line := self.rfile.readline()) not in (b'\r\n', b''):
                    if line.lower().startswith(b'proxy-authorization: basic '):
                        login = base64.b64decode(line.split()[2]).decode()
                self.server.logins.append(login)
                self.wfile.write(b'HTTP/1.1 %d X\r\nDate: now\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok'
                                 % self.server.status)


class Case(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def exit(self, status=200):
        server = Exit(status)
        threading.Thread(target=server.serve_forever, args=(.02,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        server.url = 'http://127.0.0.1:%d' % server.server_address[1]
        return server

    @staticmethod
    def get(port, host='shop.example'):
        with socket.create_connection(('127.0.0.1', port), timeout=5) as sock:
            sock.sendall(f'GET http://{host}/ HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n'.encode())
            data = b''
            while chunk := sock.recv(4096):
                data += chunk
        return int(data.split()[1])


class Page(Case):
    def open(self):
        fixture = ws.ServerFixture(self.home)
        self.addCleanup(lambda: fixture.thread.is_alive() and fixture.close())
        fixture.app.gateway_token = None
        fixture.app.personal._factory = lambda: None
        fixture.app.gateway_bind = dict(host='127.0.0.1', port=0)
        return fixture

    def post(self, fixture, status=200, **body):
        reply = fixture.client.post(PATH, json=body)
        self.assertEqual(reply.status_code, status, reply.text)
        return reply.json()

    def own(self, fixture, server, provider='', **meta):
        base, before = '/api/personal/', {item['id'] for item in fixture.client.post(
            '/api/personal/list', json={}).json()['items']}
        ticket = fixture.client.post(base + 'preview', json=dict(
            text=server.url.replace('://', '://me:private-word@'))).json()['ticket']
        rows = fixture.client.post(base + 'import', json=dict(
            ticket=ticket, storage='session', provider=provider, **meta)).json()
        return next(item['id'] for item in rows['items'] if item['id'] not in before)

    def test_off_by_default_then_changes_the_exit_and_survives_a_restart(self):
        refusing, working = self.exit(403), self.exit()
        write_export(self.home, [refusing.url, working.url])
        first = self.open()
        self.assertFalse(self.post(first, action='status')['settings']['enabled'])
        first.app.start_gateway()
        port = first.app.gateway.port
        self.assertIn(403, [self.get(port) for _ in range(2)])
        self.assertIsNone(first.app.gateway.gateway.rotation)
        state = self.post(first, action='save', settings=dict(SETTINGS, hosts=['https://Shop.example/cart']))
        self.assertEqual(state['settings']['hosts'], ['shop.example'])
        self.assertEqual([self.get(port) for _ in range(4)], [200] * 4)
        self.assertIn(403, [self.get(port, 'other.example') for _ in range(2)])
        state = self.post(first, action='status')['state']
        self.assertEqual((state['causes'], state['tiers']['public']['state']), ({'status_403': 1}, 'ready'))

        # Only the file on disk is left. A new process and a new listener follow it.
        first.close()
        second = self.open()
        second.app.start_gateway()
        self.assertEqual([self.get(second.app.gateway.port) for _ in range(4)], [200] * 4)
        self.post(second, action='save', settings=dict(SETTINGS, enabled=False))
        self.assertIsNone(second.app.gateway.gateway.rotation)

    def test_a_version_before_4_4_still_reads_the_file_until_something_newer_is_used(self):
        """It refuses a file with an unknown name, and whoever went back to it found the whole choice switched off."""
        fixture = self.open()
        file = self.home / rotation_settings.CONFIG_FILE
        self.post(fixture, action='save', settings=dict(SETTINGS, hosts=['shop.example'], interval_seconds=600))
        known = rotation_settings.DEFAULTS.keys() - {'skip_paid_media', 'media_domains'}
        saved = json.loads(file.read_text('utf-8'))
        self.assertEqual(saved.keys(), known)
        self.assertEqual(self.post(fixture, action='status')['settings'],
                         dict(SETTINGS, hosts=['shop.example'], interval_seconds=600))
        self.post(fixture, action='save', settings=dict(SETTINGS, skip_paid_media=True))
        self.assertEqual(json.loads(file.read_text('utf-8')).keys(), known | {'skip_paid_media'})
        self.assertIs(self.post(fixture, action='status')['settings']['skip_paid_media'], True)

    def test_own_proxies_come_first_until_the_person_chooses(self):
        stranger, first, second = self.exit(), self.exit(), self.exit()
        write_export(self.home, [stranger.url])
        page = self.open()
        self.own(page, first)
        self.own(page, second)
        page.app.start_gateway()
        until = time.monotonic() + 5
        while not (page.app.gateway.gateway.rotation and page.app.gateway.gateway.rotation.pools['personal'].source_rows
                   ) and time.monotonic() < until:
            time.sleep(.02)
        self.assertEqual([self.get(page.app.gateway.port) for _ in range(4)], [200] * 4)
        self.assertEqual((len(stranger.logins), len(first.logins), len(second.logins)), (0, 2, 2))
        state = self.post(page, action='status')
        self.assertEqual((state['chosen'], state['settings']['tiers'], state['own']['personal']), (False, ['personal'], 2))
        state = self.post(page, action='save', settings=dict(SETTINGS, enabled=False))
        self.assertTrue(state['chosen'])
        self.assertEqual(self.get(page.app.gateway.port), 200)
        self.assertEqual(len(stranger.logins), 1)

    def test_own_proxies_of_the_internet_page_are_used_without_a_second_paste(self):
        from proxy_workbench.unblock.nodes.model import Node
        stranger, own, dead = self.exit(), self.exit(), self.exit()
        write_export(self.home, [stranger.url])
        page = self.open()

        def entry(server, ok, **more):
            node = Node.build(dict(type='http', server='127.0.0.1', port=server.server_address[1], **more), 'mine', 'personal')
            return SimpleNamespace(node=node, enabled=True, check=dict(ok=ok)), {}
        page.app._unblock = SimpleNamespace(closed=False, close=lambda: None, service=SimpleNamespace(
            entries=lambda: (entry(own, True, username='me', password='pw'), entry(dead, False)),
            private=SimpleNamespace(get=lambda name, default: default)))
        page.app.start_gateway()
        state = self.post(page, action='status')
        self.assertEqual((state['own']['pasted'], state['own']['personal'], state['own']['exits']), (1, 1, []))
        self.assertEqual([self.get(page.app.gateway.port) for _ in range(2)], [200, 200])
        self.assertEqual((stranger.logins, own.logins, dead.logins), ([], ['me:pw'] * 2, []))

    def test_own_proxies_added_while_the_gateway_runs_take_over_without_a_look_at_the_page(self):
        stranger, first, second = self.exit(), self.exit(), self.exit()
        write_export(self.home, [stranger.url])
        page = self.open()
        self.enterContext(mock.patch.object(gateway_recovery, 'CHECK_INTERVAL', .05))
        page.app.start_gateway()
        gateway = page.app.gateway

        def tiers():
            rotation = gateway.gateway.rotation
            return rotation and [len(rotation.pools[name].source_rows) for name in rotation.pools]
        self.assertEqual((self.get(gateway.port), len(stranger.logins)), (200, 1))
        for count, server in enumerate((first, second), 1):
            self.own(page, server)
            until = time.monotonic() + 20
            while tiers() != [count] and time.monotonic() < until:
                time.sleep(.02)
            self.assertEqual(tiers(), [count])
        self.assertEqual([self.get(gateway.port) for _ in range(4)], [200] * 4)
        self.assertEqual((len(stranger.logins), len(first.logins), len(second.logins)), (1, 2, 2))

    def test_a_bad_hour_of_own_proxies_does_not_hand_the_gateway_to_strangers(self):
        stranger, mine, listing = self.exit(), self.exit(), own_exits.listing
        write_export(self.home, [stranger.url])
        page, now = self.open(), time.time()
        self.own(page, mine)
        for status, last_ok, wanted in (('unavailable', now - 60, (0, 1)), ('expired', now - 60, (0, 0)),
                                        ('auth_failed', now - 60, (0, 0)), ('unavailable', None, (1, 0)),
                                        ('expired', now - 90 * 86400, (1, 0))):
            def found(desk, ids=None):
                return [dict(item, status=status, history=dict(last_ok=last_ok)) for item in listing(desk, ids)]
            with self.subTest(status=status, last_ok=last_ok), mock.patch.object(own_exits, 'listing', found):
                page.app.start_gateway()
                self.post(page, action='status')
                stranger.logins.clear()
                mine.logins.clear()
                code = self.get(page.app.gateway.port)
                self.assertEqual((len(stranger.logins), len(mine.logins)), wanted)
                self.assertEqual(code == 200, any(wanted))
                page.app.stop_gateway()

    def test_a_named_session_keeps_its_address_when_the_list_changes(self):
        logins = [f'http://me{number}:pw@192.0.2.1:8000' for number in range(3)]

        def rotation(rows):
            return rotation_settings.Rotation(rotation_settings.policy(dict(rotation_settings.DEFAULTS, tiers=['personal'])),
                                              pools=dict(personal=rotation_settings.FixedPool(self.home, rows)))
        before, after = rotation(logins), rotation(logins[1:])
        for number in range(3):
            before.pools['personal'].bind_session(f'n{number}', 'http://192.0.2.1:8000' + (f'#{number + 1}' if number else ''))
        rotation_settings._carry(before, after)
        pool, now = after.pools['personal'], time.monotonic()
        self.assertEqual([(proxy := pool._session(f'n{number}', now)) and pool._logins[proxy][1] for number in range(3)],
                         [None, 'me1', 'me2'])

    def test_chosen_own_proxies_never_give_way_to_free_ones(self):
        stranger = self.exit()
        write_export(self.home, [stranger.url])
        page = self.open()
        page.app.start_gateway()
        self.post(page, action='save', settings=dict(SETTINGS, tiers=['personal']))
        self.assertGreaterEqual(self.get(page.app.gateway.port), 500)
        with mock.patch.object(own_exits, 'listing', side_effect=UnblockError('own_locked')):
            page.app._exit_rotation.install(page.app.gateway)
            self.assertEqual(page.app._exit_rotation.error, 'own_locked')
        self.assertGreaterEqual(self.get(page.app.gateway.port), 500)
        self.assertEqual(stranger.logins, [])

    def test_change_now_moves_to_another_exit_and_reports_counts(self):
        exits = [self.exit(), self.exit()]
        write_export(self.home, [item.url for item in exits])
        page = self.open()
        self.assertEqual(self.post(page, 409, action='rotate')['code'], 'gateway_stopped')
        page.app.start_gateway()
        self.assertEqual(self.post(page, 409, action='rotate')['code'], 'rotation_off')
        self.post(page, action='save', settings=dict(SETTINGS, interval_seconds=3600))
        port = page.app.gateway.port
        for _ in range(3):
            self.get(port)
        self.assertEqual(sorted(len(item.logins) for item in exits), [0, 3])
        reply = self.post(page, action='rotate')
        self.assertTrue(reply['result']['rotated'])
        self.get(port)
        self.assertEqual(sorted(len(item.logins) for item in exits), [1, 3])
        self.assertEqual(self.post(page, action='status')['state']['causes'], {'manual': 1})

    def test_own_then_paid_proxies_with_their_logins_and_a_daily_limit(self):
        public, own, paid, limited = self.exit(403), self.exit(403), self.exit(), self.exit()
        write_export(self.home, [public.url])
        page = self.open()
        self.own(page, own, 'Home')
        self.own(page, paid, 'Costly Ltd')
        self.own(page, limited, 'Home', limit_mb=5)
        order = dict(SETTINGS, tiers=['public', 'personal', 'paid'], paid_providers=['costly ltd'])
        self.assertEqual(self.post(page, 409, action='save', settings=order)['code'], 'rotation_budget')
        self.assertFalse((self.home / rotation_settings.CONFIG_FILE).exists())
        self.post(page, action='save', settings=dict(order, daily_requests=2))
        page.app.start_gateway()
        deadline = time.monotonic() + 5
        while page.app.gateway.gateway.rotation is None and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertEqual(self.get(page.app.gateway.port), 200)
        self.assertEqual((public.logins, own.logins, paid.logins), ([None], ['me:private-word'], ['me:private-word']))
        self.assertFalse(limited.logins)
        state = self.post(page, action='status')
        self.assertEqual({name: tier['state'] for name, tier in state['state']['tiers'].items()},
                         dict(public='ready', personal='ready', paid='ready'))
        self.assertEqual(state['state']['budget']['used_requests'], 1)
        self.assertEqual((state['own']['personal'], state['own']['paid'], state['own']['skipped']), (1, 1, 1))
        self.assertEqual(state['own']['providers'], ['Costly Ltd', 'Home'])
        self.assertNotIn('private-word', json.dumps(state))
        self.assertNotIn('private-word', (self.home / rotation_settings.CONFIG_FILE).read_text())

    def test_own_proxies_added_later_join_the_running_gateway(self):
        refusing, own = self.exit(403), self.exit()
        write_export(self.home, [refusing.url])
        page = self.open()
        page.app.start_gateway()
        state = self.post(page, action='save', settings=dict(SETTINGS, tiers=['public', 'personal']))
        self.assertEqual(state['state']['tiers']['personal']['state'], 'no_exits')
        self.assertEqual(self.get(page.app.gateway.port), 403)
        self.own(page, own)
        self.assertEqual(self.post(page, action='status')['state']['tiers']['personal']['state'], 'ready')
        self.assertEqual(self.get(page.app.gateway.port), 200)

    def test_mobile_link_is_private_and_is_called_after_a_refusal(self):
        refusing, mobile = self.exit(403), self.exit(403)
        write_export(self.home, [refusing.url])
        page = self.open()
        page.app.start_gateway()
        self.post(page, action='save', settings=dict(SETTINGS, tiers=['personal']))
        name = self.own(page, mobile)
        link = dict(action='link_save', id=name, method='GET', interval=0, allow_http=False)
        self.assertEqual(self.post(page, 409, link='http://p.example/change?key=k9', **link)['code'], 'rotation_link_http')
        with mock.patch.object(rotation_settings.MobileRotator, 'rotate', autospec=True) as rotate:
            async def change(self):
                return Result('changed', '192.0.2.1', '192.0.2.2')
            rotate.side_effect = change
            state = self.post(page, link='https://p.example/change?key=k9', **link)
            self.assertEqual([row['id'] for row in state['links']], [name])
            self.assertNotIn('k9', json.dumps(state))
            self.get(page.app.gateway.port)
            deadline = time.monotonic() + 5
            while not rotate.call_count and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertEqual(rotate.call_count, 1)
            reply = self.post(page, action='link_change', id=name)
            self.assertEqual((reply['result']['state'], reply['result']['new']), ('changed', '192.0.2.2'))
        saved = self.home / rotation_settings.LINKS_FILE
        self.assertIn('k9', saved.read_text())
        if hasattr(__import__('os'), 'getuid'):
            self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.post(page, action='link_delete', id=name)['links'], [])
        self.assertNotIn('k9', saved.read_text())

    def test_a_loop_or_a_damaged_file_never_stops_the_gateway(self):
        write_export(self.home, [self.exit().url])
        (self.home / rotation_settings.CONFIG_FILE).write_text('{"enabled": true, "tiers": "all"}')
        page = self.open()
        page.app.start_gateway()
        self.assertIsNone(page.app.gateway.gateway.rotation)
        self.own(page, SimpleNamespace(url='http://127.0.0.1:%d' % page.app.gateway.port))
        state = self.post(page, action='save', settings=dict(SETTINGS, tiers=['public', 'personal']))
        self.assertEqual((state['error'], state['state']), ('rotation_loop', None))
        self.assertEqual(self.get(page.app.gateway.port), 200)

    def test_requests_and_settings_are_strict(self):
        page = self.open()
        for body in (dict(action='save'), dict(action='status', extra=1), dict(action='nope'), dict(action=['status']),
                     dict(action='save', settings=dict(SETTINGS, other=1)), dict(action='link_delete', id='../x')):
            self.assertEqual(self.post(page, 400, **body)['code'], 'invalid_request')
        for change in (dict(cooldown=0), dict(tiers=[]), dict(tiers=['public', 'public']), dict(hosts=['a b']),
                       dict(interval_seconds=-1), dict(enabled=1), dict(daily_requests=-1)):
            self.assertEqual(self.post(page, 409, action='save', settings=dict(SETTINGS, **change))['code'],
                             'rotation_invalid')
        nothing = dict(SETTINGS, on_refusal=False, on_connect_error=False)
        self.assertEqual(self.post(page, 409, action='save', settings=nothing)['code'], 'rotation_reason')
        self.assertEqual(page.client.post(PATH, json=dict(action='status'),
                                          headers={'X-Workbench-Token': ''}).status_code, 403)

    def test_a_busy_password_store_is_reported_instead_of_waited_for(self):
        page = self.open()
        with mock.patch.object(own_exits, 'LOCK_SECONDS', .05), page.app.personal.lock:
            found = []
            worker = threading.Thread(target=lambda: found.append(self.post(page, action='status')))
            worker.start()
            worker.join(5)
        self.assertEqual(found[0]['error'], 'own_busy')


class Command(Case):
    def arguments(self, *argv):
        return cli_parser.parser().parse_args(['gateway', '--data', str(self.home), *argv])

    def built(self, *argv):
        return rotation_cli.from_args(self.arguments(*argv))

    def refused(self, *argv):
        with self.assertRaises(UnblockError) as caught:
            self.built(*argv)
        return caught.exception.code

    def file(self, name, *lines):
        path = self.home / name
        path.write_text('\n'.join(lines))
        return str(path)

    def test_options_become_a_policy_only_with_the_switch(self):
        self.assertIsNone(self.built())
        self.assertEqual(self.refused('--change-every', '60'), 'rotation_off')
        own = self.file('own.txt', '# mine', 'socks5h://me:pw@192.0.2.1:1080', 'http://192.0.2.2:80')
        paid = self.file('paid.txt', 'http://u:p@192.0.2.3:80')
        links = self.file('links.txt', 'http://192.0.2.2:80 https://p.example/c?k=1 120')
        self.assertEqual(self.refused('--auto-change', '--own-exits', own, '--paid-exits', paid), 'rotation_budget')
        self.assertEqual(self.refused('--auto-change', '--exit-order', 'public,personal'), 'rotation_exits')
        self.assertEqual(self.refused('--auto-change', '--own-exits', str(self.home / 'none')), 'rotation_file')
        made = self.built('--auto-change', '--own-exits', own, '--paid-exits', paid, '--paid-daily-mb', '50',
                          '--change-for', '*.shop.example', '--change-on', '403,418', '--change-every', '60',
                          '--change-pause', '30', '--mobile-links', links)
        self.assertEqual(made.policy.document(), dict(
            hosts=['*.shop.example'], on_status=[403, 418], on_connect_error=True, on_text=[], max_switches=3, cooldown=30,
            respect_retry_after=True, tiers=['public', 'personal', 'paid'], interval=dict(seconds=60),
            budget=dict(megabytes=50)))
        self.assertEqual({name: len(pool.source_rows) for name, pool in made.pools.items()}, dict(personal=2, paid=1))
        self.assertEqual([(proxy, item.min_interval) for proxy, item in made.rotators.items()],
                         [('http://192.0.2.2:80', 120)])

    def test_the_gateway_command_runs_with_the_policy(self):
        refusing, own = self.exit(403), self.exit()
        write_export(self.home, [refusing.url])
        args = self.arguments('--port', '0', '--auto-change', '--own-exits',
                              self.file('own.txt', own.url.replace('://', '://me:pw@')))
        started, statuses = gateway.start, []

        async def start(*positional, **options):
            server = await started(*positional, **options)
            port = server.sockets[0].getsockname()[1]

            async def probe():
                import asyncio
                statuses.append(await asyncio.to_thread(self.get, port))
                raise KeyboardInterrupt
            server.serve_forever = probe
            return server
        output = io.StringIO()
        with mock.patch.object(gateway, 'start', start), contextlib.redirect_stdout(output):
            self.assertEqual(proxytool.run_gateway(args, []), 0)
        self.assertEqual((statuses, own.logins), ([200], ['me:pw']))
        self.assertIn('/rotate', output.getvalue())
        self.assertRegex(output.getvalue(), '(own|свои) 1, (paid|платные) 0')

    def test_a_mistake_is_explained_without_a_start(self):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors), mock.patch.object(gateway, 'start') as start:
            self.assertEqual(proxytool.run_gateway(self.arguments('--change-every', '9'), []), 2)
        start.assert_not_called()
        self.assertIn('--auto-change', errors.getvalue())


if __name__ == '__main__':
    unittest.main()
