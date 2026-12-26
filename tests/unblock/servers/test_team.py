"""Small-team owner commands, isolated stores and loopback listeners only."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.unblock.nodes import links
from proxy_workbench.unblock.servers import portmap, team
from proxy_workbench.unblock.sharing import friend
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.sharing.grants import GrantStore
from proxy_workbench.web.api import team_access
from tests.support.offline_guard import offline_network
from tests.unblock.sharing.test_unblock_friend import FakeCore, PUBLIC
from tests.vpn.sharing.test_vpn_grants import A, LIVE
from tests.web.api import test_team_access as api_fixture


@unittest.skipUnless(os.name == 'posix', 'Linux server commands need a private Unix socket')
class Commands(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.guard, [])
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory(dir='/tmp'))).resolve()
        self.start = self.enterContext(patch.object(friend, '_start_core', side_effect=AssertionError))
        self.enterContext(patch.object(portmap, 'own_networks', return_value=()))
        self.enterContext(patch.object(portmap.PortMap, 'open', side_effect=AssertionError('router')))
        self.serve = ['serve', '--address', PUBLIC, '--cover', 'cover.example.test']

    def words(self, *args):
        return ['--data', str(self.data), *args]

    def call(self, *args, ok=True):
        out = io.StringIO()
        if args == ('list',):
            args = ('list', '--json')
        with redirect_stdout(out):
            code = team.main(self.words(*args))
        self.assertEqual(code, int(not ok))
        result = json.loads(out.getvalue())
        self.assertIs(result['ok'], ok)
        for part in ('vless://', 'hysteria2://', 'pwg_', 'pwk_', 'private_key', 'password'):
            self.assertNotIn(part, out.getvalue())
        return result

    def test_ten_people_off_until_confirmed_and_no_changes_to_other_sharing(self):
        other = self.data / 'unblock' / 'friend.json'
        portmap.save_private(other, {'schema': 'other'})
        for n in range(10):
            self.call('add', f'p{n}', 'phone', '--days', '7', '--mb', '900', '--mbit', '5')
        self.assertEqual(self.call('add', 'extra', 'pc', ok=False)['error'], 'team_full')
        for device in ('tablet', 'pc'):
            self.call('add', 'p0', device)
        self.call('add', 'p0', 'fourth', ok=False)
        self.call('add', 'p0', 'phone', ok=False)
        before = self.call('list')
        self.assertEqual(len(before['people']), 10)
        self.assertEqual(set(before['people'][0]['devices']), {'phone', 'tablet', 'pc'})
        device = before['people'][0]['devices']['phone']
        self.assertEqual((device['daily_mb'], device['mbit']), (900, 5))
        with redirect_stdout(io.StringIO()) as table:
            self.assertEqual(team.main(self.words('list')), 0)
        self.assertIn('p0               phone', table.getvalue())
        self.assertIn('0.0/900', table.getvalue())
        review = self.call(*self.serve)
        self.assertTrue(review['preview'])
        self.assertEqual((review['phase'], review['tcp']), ('stopped', 8443))
        self.call('invite', 'p0', 'pc', ok=False)
        self.assertEqual(self.call('list'), before)
        self.assertEqual(portmap.load_private(other), {'schema': 'other'})
        self.start.assert_not_called()

    def test_input_limits_and_unsafe_files(self):
        self.call('add', 'p1', 'phone')
        before = self.call('list')
        for args in (['add', '../p2', 'pc'], ['add', 'p2', 'p/c'], ['add', 'p2', 'pc', '--days', '0'],
                     ['add', 'p2', 'pc', '--mb', '-1'], ['add', 'p2', 'pc', '--mbit', '100001'],
                     [*self.serve, '--port', '22'], [*self.serve, '--address', '127.0.0.1'],
                     ['leave', 'p', '--confirm'], ['leave', 'p1', '--conf']):
            self.call(*args, ok=False)
        self.assertEqual(self.call('list'), before)
        self.assertFalse(team._ipv4('::1', ()))
        self.assertFalse(team._ipv4('2606:4700:4700::1111', ()))
        self.assertFalse(team._ipv4('192.168.1.1', ()))
        self.assertTrue(team._ipv4(PUBLIC, ()))
        path = self.data / 'team' / 'unblock' / 'friend.json'
        saved = portmap.load_private(path)
        saved['guests'][0]['name'] = 'guest'
        portmap.save_private(path, saved)
        self.call('list', ok=False)
        path.write_bytes(b' ' * (1024 * 1024 + 1))
        self.call('list', ok=False)
        path.unlink()
        path.symlink_to(self.data / 'other')
        self.call('list', ok=False)

    def test_bad_socket_and_lock_files_never_replace_other_files(self):
        self.call('add', 'p1', 'phone')
        root = self.data / 'team'
        path = root / 'control.sock'
        path.write_text('occupied')
        self.call(*self.serve, '--confirm', ok=False)
        self.assertEqual(path.read_text(), 'occupied')
        lock = root / 'owner.lock'
        lock.unlink()
        lock.symlink_to(path)
        self.call('add', 'p1', 'pc', ok=False)
        self.start.assert_not_called()

    def test_unreadable_access_file_does_not_keep_server_keys_alive(self):
        self.call('add', 'p1', 'phone')
        self.call('add', 'p2', 'pc')
        path = self.data / 'team' / 'access.json'
        portmap.save_private(path, ['damaged'])
        self.assertTrue(self.call('leave', 'p1', ok=False)['access_unreadable'])
        result = self.call('leave', 'p1', '--confirm', ok=False)
        self.assertEqual(result['closed']['devices'], ['phone'])
        self.assertEqual(result['failed']['bindings'], 'unreadable')
        portmap.save_private(path, {})
        self.assertEqual([row['member'] for row in self.call('list')['people']], ['p2'])

    def test_live_command_removes_both_devices_and_stops_cleanly(self):
        self.call('add', 'kit', 'phone', '--mb', '1')
        self.call('add', 'kit', 'pc')
        self.call('add', 'kit2', 'pc')
        with socket.socket() as reserve:
            reserve.bind(('127.0.0.1', 0))
            number = reserve.getsockname()[1]
        args = [*self.serve, '--port', str(number), '--confirm']
        core = FakeCore()
        self.start.side_effect = lambda _: core
        started = threading.Event()
        session, errors = [], []
        serve = team.Team.serve

        def ready(owner, *options):
            result = serve(owner, *options)
            session.append(owner)
            started.set()
            return result

        def run():
            try:
                team.run(self.words(*args))
            except BaseException as exc:
                errors.append(exc)
                started.set()

        with patch.object(team.Team, 'serve', ready), redirect_stdout(io.StringIO()):
            worker = threading.Thread(target=run, daemon=True)
            worker.start()
            try:
                self.assertTrue(started.wait(15))
                self.assertEqual(errors, [])
                self.assertEqual(self.call('list')['phase'], 'running')
                owner, = session
                sharing = owner.sharing
                self.assertEqual(sharing.plan.port, number)
                self.assertIsNone(sharing.plan.hysteria_port)
                self.assertEqual(len(core.documents[-1]['listeners']), 1)
                self.assertEqual(core.documents[-1]['rules'][-1], 'MATCH,REJECT')
                old = owner._devices('kit')
                other = owner._devices('kit2')['pc']
                accounts = dict(sharing._relay.accounts)
                accounts[old['phone']].take(1_000_000)
                phone = self.call('list')['people'][0]['devices']['phone']
                self.assertEqual((phone['status'], phone['used_mb']), ('daily_limit', 1))
                invite = self.data / self.call('invite', 'kit', 'pc')['file']
                self.assertEqual(invite.stat().st_mode & 0o777, 0o600)
                self.assertEqual(links.parse_link(invite.read_text().strip()).port, number)
                self.call('invite', 'kit', 'pc', ok=False)
                review = self.call('leave', 'kit')
                self.assertTrue(review['preview'])
                self.assertEqual(review['devices'], ['pc', 'phone'])
                self.assertEqual(set(sharing._relay.accounts), {*old.values(), other})
                result = self.call('leave', 'kit', '--confirm')
                self.assertCountEqual(result['closed']['devices'], old)
                for ident in old.values():
                    self.assertEqual(accounts[ident].closed, 'revoked')
                    self.assertNotIn(ident, {user.name for user in sharing.plan.users})
                self.assertIs(sharing._relay.accounts[other], accounts[other])
                self.assertIsNone(accounts[other].closed)
                self.assertEqual(self.call('list')['people'][0]['member'], 'kit2')
            finally:
                if worker.is_alive() and session:
                    self.call('stop')
                worker.join(15)
            self.assertFalse(worker.is_alive())
            self.assertEqual(errors, [])
        self.assertFalse(core.alive())
        self.assertFalse((self.data / 'team' / 'control.sock').exists())
        self.assertEqual(self.call('list')['phase'], 'stopped')
        with socket.socket() as probe:
            self.assertNotEqual(probe.connect_ex(('127.0.0.1', number)), 0)
        self.assertEqual(set(team.Team(self.data).sharing.guests), {other})
        self.call('leave', 'kit2', '--confirm')
        self.call(*args, ok=False)
        self.assertEqual(self.call('list')['people'], [])
        self.start.assert_called_once()

    def grant(self, member):
        store = GrantStore(self.data)
        ident = store.issue([A], available=LIVE, confirm=True).grant['id']
        self.call('bind', member, ident)
        return ident

    def test_partial_failure_is_visible_and_retry_does_not_restore_keys(self):
        self.call('add', 'kit', 'pc')
        one, two = self.grant('kit'), self.grant('kit')
        original = GrantStore.revoke

        def fail_one(store, ident):
            if ident == one:
                raise VpnError('store_unavailable')
            return original(store, ident)

        with patch.object(GrantStore, 'revoke', fail_one):
            result = self.call('leave', 'kit', '--confirm', ok=False)
        self.assertEqual(result['closed'], dict(devices=['pc'], grant=[two], api=[]))
        self.assertEqual(result['failed']['grant'], [one])
        self.call('add', 'kit', 'new', ok=False)
        self.assertEqual(self.call('leave', 'kit', '--confirm')['closed']['grant'], [one])
        self.assertEqual(GrantStore(self.data).status()['active'], 0)
        self.assertEqual(self.call('list')['people'], [])

    def test_one_departure_reaches_real_grant_and_api_stores(self):
        api_fixture.TeamAccessTestCase.setUp(self)
        self.call('add', 'kit', 'pc')
        self.call('add', 'kit2', 'pc')
        first, second = self.grant('kit'), self.grant('kit2')
        self.call('bind', 'kit2', first, ok=False)
        self.call('bind', 'kit', self.owner_issued.key_id, ok=False)
        keys = {}
        for member in ('kit', 'kit2'):
            request = dict(guest=member, collections=['col-pub-a'])
            preview = team_access.preview(self.data, **request)
            issued = team_access.issue(self.data, **request, confirm=preview['confirm'],
                                       secret_out=self.secrets_dir / member)
            keys[member] = issued['key']['id']
            self.call('bind', member, keys[member])
        self.assertEqual(self.call('leave', 'kit')['access'], {first: 'grant', keys['kit']: 'api'})
        self.assertEqual(GrantStore(self.data).status()['active'], 2)
        closed = self.call('leave', 'kit', '--confirm')['closed']
        self.assertEqual(closed, dict(devices=['pc'], grant=[first], api=[keys['kit']]))
        self.assertEqual({row['id']: row['state'] for row in GrantStore(self.data).status()['grants']},
                         {first: 'revoked', second: 'active'})
        guests = team_access.list_guests(self.data)['items']
        self.assertEqual({row['guest']: row['state'] for row in guests}, {'kit': 'revoked', 'kit2': 'active'})
