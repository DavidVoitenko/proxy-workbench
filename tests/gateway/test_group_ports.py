"""Loopback-only group listener tests. The upstream fixtures never forward."""
from contextlib import closing
import json
from pathlib import Path
import socket
import socketserver
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.gateway import group_ports
from proxy_workbench.gateway.rotation import pools
from tests.support.offline_guard import offline_network
from tests.support.gateway_support import export_row as row


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


class GroupPortTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(self.guard, []))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.exports = self.home / 'exports'
        self.exports.mkdir()
        self.manager = self.open()

    def open(self):
        manager = group_ports.GroupPorts(self.home)
        self.addCleanup(manager.close)
        return manager

    def upstream(self, body):
        class FakeProxy(socketserver.StreamRequestHandler):
            def handle(self):
                self.connection.settimeout(2)
                while self.rfile.readline() not in (b'\r\n', b''):
                    pass
                self.wfile.write(b'HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: %d\r\n\r\n' %
                                 len(body) + body)

        server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), FakeProxy)
        thread = threading.Thread(target=server.serve_forever, args=(.03,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return 'http://127.0.0.1:%d' % server.server_address[1]

    def publish(self, records, **status):
        (self.exports / 'ranked.json').write_text(json.dumps(records), encoding='utf-8')
        (self.exports / 'status.json').write_text(json.dumps(status), encoding='utf-8')

    def request(self, port, target='http://127.0.0.1:8000/test'):
        data = bytearray()
        with socket.create_connection(('127.0.0.1', port), timeout=3) as sock:
            sock.sendall(f'GET {target} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n'.encode())
            while chunk := sock.recv(16384):
                data.extend(chunk)
        return bytes(data)

    def save(self, **fields):
        payload = dict(action='save', name='Test')
        payload.update(fields)
        if 'port' not in payload:
            payload['port'] = free_port()
        return self.manager.action(payload)['groups'][-1]

    def action(self, group, action):
        return self.manager.action({'action': action, 'id': group['id']})

    def test_two_ports_isolate_countries_rotate_and_stop_with_the_manager(self):
        rows = [row(self.upstream(name), country=country)
                for name, country in ((b'first', 'DE'), (b'second', 'DE'), (b'other', 'US'))]
        self.publish(rows)
        de = self.save(name='Deutschland', country='de')
        self.assertEqual(de['available'], 2)
        self.assertFalse(de['running'])
        self.action(de, 'start')
        us = self.save(name='US', country='US')
        self.action(us, 'start')
        self.assertEqual({self.request(de['port']).split(b'\r\n\r\n')[1] for _ in range(2)}, {b'first', b'second'})
        self.assertTrue(self.request(us['port']).endswith(b'other'))
        for listener in self.manager._listeners.values():
            self.assertEqual(listener.listen_host, '127.0.0.1')
            self.assertFalse(listener.lan)
            self.assertFalse(listener.token)
        self.publish([rows[-1]])
        self.request(de['port'], '/status')  # synchronize with the gateway refresh
        self.assertEqual(self.manager.status()['groups'][0]['available'], 0)
        self.assertIn(b'502 Bad Gateway', self.request(de['port']))
        self.assertTrue(self.request(us['port']).endswith(b'other'))
        self.manager.close()
        for port in (de['port'], us['port']):
            with self.assertRaises(OSError):
                socket.create_connection(('127.0.0.1', port), timeout=.5)
        with patch.object(group_ports.gateway, 'Background') as start:
            reopened = self.open()
            self.assertEqual([g['running'] for g in reopened.status()['groups']], [False, False])
            start.assert_not_called()

    def test_country_groups_share_the_publication_index_and_drop_old_matches(self):
        de = row('http://192.0.2.1:8001', country='DE')
        us = row('http://192.0.2.2:8002', country='US')
        unknown = row('http://192.0.2.3:8003')
        self.publish([de, us, unknown] + [
            row(f'http://198.51.100.{n}:8000', country='FR') for n in range(1, 101)])
        self.save(country='DE')
        self.save(country='US')
        with patch.object(group_ports.api, 'select', wraps=group_ports.api.select) as select:
            groups = self.manager.status()['groups']
            self.assertEqual([g['available'] for g in groups], [1, 1])
            self.assertEqual([[r['proxy'] for r in call.args[0]] for call in select.call_args_list],
                             [[de['proxy']], [us['proxy']]])
            select.reset_mock()
            self.publish([dict(us, country='DE'), unknown])
            groups = self.manager.status()['groups']
            self.assertEqual([g['available'] for g in groups], [1, 0])
            self.assertEqual([[r['proxy'] for r in call.args[0]] for call in select.call_args_list],
                             [[us['proxy']], []])

    def test_manual_selection_tag_protocol_latency_freshness_and_denylist_intersect(self):
        proxies = [f'http://127.0.0.1:{port}' for port in range(9001, 9006)]
        records = [row(proxy, country='DE') for proxy in proxies]
        records[1]['latency_ms'] = 300
        records[2].update(valid_until=time.time()-1, checked_at=time.time()-60)
        records.append(row('socks5://127.0.0.1:9001', country='DE'))
        self.publish(records)
        tags = {entry['proxy']: {'tags':['News']} for entry in records}
        del tags[proxies[3]]
        (self.home / 'gui-annotations.json').write_text(json.dumps({'entries':tags}))
        group = self.save(protocol='http', country='DE', max_latency=150, tag='news',
                          members=proxies[:4] + [records[-1]['proxy']])
        self.assertEqual(group['available'], 1)
        self.assertEqual(group['member_count'], 5)
        self.assertNotIn('127.0.0.1', self.manager.path.read_text())
        self.assertNotIn('127.0.0.1:9001', json.dumps(group))
        (self.home / 'denylist.txt').write_text(proxies[0])
        self.assertEqual(self.manager.status()['groups'][0]['available'], 0)
        with self.assertRaisesRegex(group_ports.GroupPortError, 'empty_group'):
            self.action(group, 'start')
        self.assertFalse(self.manager._listeners)

    def test_named_pool_checks_active_members_profile_collection_and_revision(self):
        a, b = self.upstream(b'a'), self.upstream(b'b')
        scope = dict(collection_id=db.PUBLIC_COLLECTION_ID, profile='checked', profile_revision=2)
        self.publish([row(a), row(b)], **scope)
        conn, _ = db.open_db(self.home / db.DB_FILENAME)
        with closing(conn):
            store = pools.PoolStore(conn)
            store.create('chosen', collection_id=db.PUBLIC_COLLECTION_ID, profile_id='checked',
                         profile_revision=2, desired=1, minimum=0, reserve=1)
            for address, state in ((a, 'active'), (b, 'reserve')):
                endpoint = db.upsert_endpoint(conn, address)
                db.add_member(conn, db.PUBLIC_COLLECTION_ID, endpoint)
                store.add_member('chosen', endpoint, state, now=time.time())
            group = self.save(pool_id='chosen')
            self.assertEqual(group['available'], 1)
            self.action(group, 'start')
            self.assertTrue(self.request(group['port']).endswith(b'a'))
            store.set_member_state('chosen', db.endpoint_id(a), 'cooldown')
            self.request(group['port'], '/status')
            self.assertIn(b'502 Bad Gateway', self.request(group['port']))
            store.set_member_state('chosen', db.endpoint_id(b), 'active')
            self.request(group['port'], '/status')
            self.assertTrue(self.request(group['port']).endswith(b'b'))
        for mismatch in ({'collection_id':'other'}, {'profile':'other'}, {'profile_revision':3}):
            self.publish([row(a), row(b)], **{**scope, **mismatch})
            self.request(group['port'], '/status')
            self.assertIn(b'502 Bad Gateway', self.request(group['port']))

    def test_budget_is_charged_at_the_listener_and_restored_after_stop(self):
        self.publish([row(self.upstream(b'x' * 2048))])
        group = self.save(limit_bytes=512, period='day')
        self.action(group, 'start')
        self.request(group['port'])
        self.assertIn(b'429 Too Many Requests', self.request(group['port']))
        stopped = self.action(group, 'stop')['groups'][0]
        self.assertEqual(stopped['budget']['used_bytes'], 512)
        reopened = self.open()
        self.assertTrue(reopened.status()['groups'][0]['budget']['exhausted'])
        with self.assertRaisesRegex(group_ports.GroupPortError, 'budget_exhausted'):
            reopened.action({'action':'start', 'id':group['id']})

    def test_invalid_profiles_secrets_and_implicit_start_are_refused(self):
        for bad in ({'host':'0.0.0.0'}, {'lan':True}, {'running':True}, {'protocol':'unknown'},
                    {'token':'fixture'}, {'members':[]}, {'members':['http://u:fixture@127.0.0.1:123']},
                    {'name':'http://u:fixture@host'}, {'port':True}, {'port':0}, {'port':65536},
                    {'country':'de,nl'}, {'max_latency':-1}, {'limit_bytes':-1}, {'period':'hour'}):
            with self.subTest(bad=bad), self.assertRaises(group_ports.GroupPortError):
                self.save(**bad)
        self.assertFalse(self.manager.path.exists())

    def test_interrupted_shutdown_saves_known_usage_without_returning_the_allowance(self):
        self.publish([row(self.upstream(b'x' * 2048))])
        group = self.save(limit_bytes=512)
        self.action(group, 'start')
        listener = self.manager._listeners[group['id']]
        self.request(group['port'])
        self.assertIn(b'429 Too Many Requests', self.request(group['port']))
        try:
            with patch.object(listener, 'close', return_value=None):
                self.manager.close()
            saved = json.loads(self.manager.path.read_text())
            self.assertEqual(saved['groups'][0]['used_bytes'], 512)
            recovered = self.open()
            self.assertTrue(recovered.status()['groups'][0]['budget']['exhausted'])
            with self.assertRaisesRegex(group_ports.GroupPortError, 'budget_exhausted'):
                recovered.action({'action':'start', 'id':group['id']})
        finally:
            listener.close()

    def test_active_reservation_fails_closed_but_clean_stop_releases_the_balance(self):
        self.publish([row(self.upstream(b'small'))])
        group = self.save(limit_bytes=100000)
        self.action(group, 'start')
        held = self.open().status()['groups'][0]['budget']
        self.assertTrue(held['unconfirmed'])
        self.assertEqual(held['remaining_bytes'], 0)
        self.assertTrue(self.request(group['port']).endswith(b'small'))
        self.action(group, 'stop')
        budget = self.open().status()['groups'][0]['budget']
        self.assertGreater(budget['used_bytes'], 0)
        self.assertGreater(budget['remaining_bytes'], 0)

    def test_unspecified_local_and_other_app_listener_targets_are_excluded(self):
        upstream = self.upstream(b'never')
        port = int(upstream.rsplit(':', 1)[1])
        reserved = set()
        manager = group_ports.GroupPorts(self.home, other_ports=lambda: reserved)
        self.addCleanup(manager.close)
        self.publish([row(upstream)])
        group = manager.action(dict(action='save', name='isolated', port=free_port()))['groups'][0]
        manager.action(dict(action='start', id=group['id']))
        reserved.add(port)
        self.assertIn(b'502 Bad Gateway', self.request(group['port']))
        manager.action(dict(action='stop', id=group['id']))
        for host in ('0.0.0.0', '[::]', '127.0.0.1'):
            with self.subTest(host=host):
                self.publish([row(f'http://{host}:{port}')])
                with self.assertRaisesRegex(group_ports.GroupPortError, 'empty_group'):
                    manager.action(dict(action='start', id=group['id']))

    def test_closed_gui_never_recreates_a_manager(self):
        from proxy_workbench.web.app import App
        app = App(self.home)
        app.close()
        with patch.object(group_ports.gateway, 'Background') as start:
            with self.assertRaisesRegex(group_ports.GroupPortError, 'closed'):
                app.groups()
            start.assert_not_called()
        self.assertFalse(self.manager._listeners)

    def test_duplicate_and_busy_port_refuse_without_fallback_and_changes_require_stop(self):
        self.publish([row('http://127.0.0.1:8123')])
        with socket.socket() as busy:
            busy.bind(('127.0.0.1', 0))
            busy.listen()
            group = self.save(port=busy.getsockname()[1])
            with self.assertRaisesRegex(group_ports.GroupPortError, 'duplicate_port'):
                self.save(port=group['port'])
            with self.assertRaisesRegex(group_ports.GroupPortError, 'port_unavailable'):
                self.action(group, 'start')
        self.action(group, 'start')
        for action in ('save', 'delete'):
            with self.assertRaisesRegex(group_ports.GroupPortError, 'stop_first'):
                self.action(group, action)
        self.action(group, 'stop')
        updated = self.manager.action(dict(action='save', id=group['id'], name='Changed'))
        self.assertEqual(updated['groups'][0]['name'], 'Changed')
        self.assertEqual(self.action(group, 'delete')['groups'], [])

    def test_damaged_file_is_not_overwritten_or_activated(self):
        self.manager.path.write_text('broken')
        service = self.open()
        with self.assertRaisesRegex(group_ports.GroupPortError, 'invalid_config'):
            service.action({'action':'save', 'name':'new', 'port':8901})
        self.assertEqual(self.manager.path.read_text(), 'broken')
        self.assertFalse(service._listeners)

    def test_gui_route_uses_the_export_and_requires_the_local_session(self):
        from tests.support import web_support as ws
        proxy = self.upstream(b'checked')
        from proxy_workbench.base import admission as core
        from proxy_workbench.proxies.export import service as exportsvc
        scope = exportsvc.ExportScope(core.Scope(db.PUBLIC_COLLECTION_ID, ws.profile_id(), 1))
        artifact = exportsvc.write_snapshot(self.exports, [ws.measurement(proxy, country='DE')], scope=scope,
                                            options=exportsvc.ExportOptions(readonly=False))
        exportsvc.publish(artifact, self.exports, confirm=True)
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        endpoint = '/api/group-ports'
        fields = dict(action='save', name='Team', country='DE', port=free_port())
        self.assertEqual(server.client.post(endpoint, json=fields, headers={'X-Workbench-Token':''}).status_code, 403)
        self.assertEqual(server.client.get(endpoint).json()['groups'], [])
        reply = server.client.post(endpoint, json=fields)
        self.assertEqual(reply.status_code, 200, reply.text)
        group = reply.json()['groups'][0]
        self.assertEqual(group['available'], 1)
        self.assertFalse(group['running'])
        denied = server.client.post(endpoint, json=dict(fields, lan=True))
        self.assertEqual(denied.status_code, 400)
        self.assertEqual(denied.json()['code'], 'invalid_group')
        started = server.client.post(endpoint, json={'action':'start', 'id':group['id']})
        self.assertTrue(started.json()['groups'][0]['running'])
        self.assertTrue(self.request(group['port']).endswith(b'checked'))
        stopped = server.client.post(endpoint, json={'action':'stop', 'id':group['id']})
        self.assertFalse(stopped.json()['groups'][0]['running'])

    def test_running_group_fails_closed_when_its_tag_is_removed_or_file_is_corrupt(self):
        address = self.upstream(b'match')
        self.publish([row(address), row(self.upstream(b'other'))])
        annotations = self.home / 'gui-annotations.json'
        annotations.write_text(json.dumps({'entries': {address: {'tags': ['News']}}}))
        group = self.save(tag='news')
        self.action(group, 'start')
        self.assertTrue(self.request(group['port']).endswith(b'match'))
        for data in ('{"entries": {}}', 'broken'):
            annotations.write_text(data)
            self.assertEqual(self.manager.status()['groups'][0]['available'], 0)
            self.assertIn(b'502 Bad Gateway', self.request(group['port']))

    def test_group_port_cannot_relay_to_itself_or_sibling_through_export(self):
        first = self.save()
        self.publish([row(f"http://127.0.0.1:{first['port']}"),
                      row(f"socks5://localhost:{first['port']}")])
        second = self.save()
        for group in (first, second):
            with self.assertRaisesRegex(group_ports.GroupPortError, 'empty_group'):
                self.action(group, 'start')
        self.assertFalse(self.manager._listeners)
