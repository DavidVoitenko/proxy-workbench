"""What /v1 describes and what it does: key limits, pages, rules, errors and the rotation window."""
from __future__ import annotations

import json
import shutil
import socket
import threading
import time
import unittest

from proxy_workbench.gateway.rotation import pools as pools_module
from proxy_workbench.proxies.checks import engine as proxytool, service_catalog
from proxy_workbench.proxies.jobs import runner
from proxy_workbench.web import app as gui
from proxy_workbench.web.api import keys as apikeys, server as api, v1 as apiv1
from tests.support import web_support as ws

PROXY = 'http://192.0.2.1:8000'


class ApiCase(unittest.TestCase):
    def setUp(self):
        self.home = ws.build_data([ws.measurement(PROXY, latency=50, age=10)], publish=False)
        self.addCleanup(shutil.rmtree, self.home, True)
        conn = proxytool.open_db(self.home / 'proxies.sqlite3')
        try:
            proxytool.export(conn, ws.profile_id(), self.home / 'exports', collection_id='public-base',
                             active_profile_path=self.home / 'last-profile.txt')
        finally:
            conn.close()
        self.manager = api.key_manager(self.home)
        self.manager.iterations = 1000
        self.addCleanup(self.manager.conn.close)
        self.admin = self.manager.bootstrap_admin(local_trusted=True, name='admin',
                                                  permissions=sorted(apikeys.PERMISSIONS))
        self.service = api.WorkbenchService(self.home, key_store=self.manager)
        self.v1 = apiv1.ApiV1(self.service, api.LegacyKeyStore(None, self.manager))
        self.counter = 0

    def call(self, method, path, body=None, *, secret=None, query='', headers=None):
        self.counter += 1
        head = {'Host': '127.0.0.1', 'Authorization': f'Bearer {secret or self.admin.secret}'}
        if method != 'GET':
            head.update({'Idempotency-Key': f'k-{self.counter}', 'Content-Type': 'application/json'})
        head.update(headers or {})
        payload = json.dumps(body).encode('utf-8') if body is not None else b''
        return self.v1.handle(apiv1.Request(method, path, query=query, headers=head, body=payload))

    def ok(self, method, path, body=None, status=200, **options):
        answer = self.call(method, path, body, **options)
        self.assertEqual(answer.status_code, status, answer.text)
        return answer.json()

    def refused(self, status, code, method, path, body=None, **options):
        error = self.ok(method, path, body, status=status, **options)['error']
        self.assertEqual(error['code'], code, error)
        return error

    def key(self, *permissions, **fields):
        """A new key with these rights, or with all of them."""
        return self.ok('POST', '/v1/keys', dict({'name': 'k', 'permissions': sorted(permissions or apikeys.PERMISSIONS)},
                                                **fields))

    def endpoint(self):
        with proxytool.Workbench(self.home) as bench:
            return bench.conn.execute('SELECT id FROM endpoints LIMIT 1').fetchone()[0]

    def pool(self, name='foreign', **fields):
        self.ok('POST', '/v1/pools', dict({'name': name, 'collection_id': 'public-base', 'desired': 1}, **fields))
        endpoint = self.endpoint()
        with proxytool.Workbench(self.home) as bench:
            bench.pools().add_member(name, endpoint, pools_module.MEMBER_ACTIVE, now=time.time())
            bench.conn.commit()
        return endpoint


class LimitedKeys(ApiCase):
    """A key limited to one collection or pool neither reads nor changes the others."""

    def setUp(self):
        super().setUp()
        self.mine = self.ok('POST', '/v1/collections', {'name': 'mine'})['id']
        self.limited = self.key(collections=[self.mine])['secret']

    def test_a_pool_of_another_collection_stays_as_it_is(self):
        endpoint = self.pool()
        before = self.ok('GET', '/v1/pools/foreign')
        for method, path, body in (
                ('GET', '/v1/pools/foreign', None), ('GET', '/v1/pools/foreign/status', None),
                ('PATCH', '/v1/pools/foreign', {'desired': 7, 'revision': 1}),
                ('POST', '/v1/pools/foreign/start', {'watch': False}), ('POST', '/v1/pools/foreign/pause', {}),
                ('POST', '/v1/pools/foreign/refill', {}), ('POST', '/v1/pools/foreign/recheck', {'max_seconds': 1}),
                ('POST', '/v1/gateway/bindings', {'listener': 'x', 'pool_id': 'foreign', 'revision': 1}),
                ('POST', '/v1/reservations/acquire', {'pool_id': 'foreign', 'ttl_s': 30}),
                ('POST', '/v1/reservations/feedback', {'pool_id': 'foreign', 'endpoint_id': endpoint, 'ok': False})):
            with self.subTest(path=path, method=method):
                self.refused(404, 'E_STATE_NOT_FOUND', method, path, body, secret=self.limited)
        self.assertEqual(self.ok('GET', '/v1/pools/foreign'), before)
        self.assertEqual(self.ok('GET', '/v1/pools/foreign/members')['items'][0]['state'], 'active')
        self.assertEqual(self.ok('GET', '/v1/gateway/bindings')['items'], [])
        self.assertEqual(self.service.reservations.held(), [])
        self.assertNotIn('pool_recheck', [job['kind'] for job in self.ok('GET', '/v1/jobs')['items']])

    def test_a_pool_is_created_only_inside_the_limits(self):
        self.refused(404, 'E_STATE_NOT_FOUND', 'POST', '/v1/pools',
                     {'name': 'new', 'collection_id': 'public-base'}, secret=self.limited)
        one_pool = self.key(pools=['own'])['secret']
        self.refused(404, 'E_STATE_NOT_FOUND', 'POST', '/v1/pools', {'name': 'new'}, secret=one_pool)
        self.assertEqual(self.ok('GET', '/v1/pools')['items'], [])
        self.ok('POST', '/v1/pools', {'name': 'own'}, secret=one_pool)
        self.ok('POST', '/v1/pools', {'name': 'mine', 'collection_id': self.mine}, secret=self.limited)

    def test_a_source_that_the_list_hides_has_no_page_and_no_refresh(self):
        source = self.ok('GET', '/v1/sources', query='limit=1')['items'][0]['id']
        self.assertEqual(self.ok('GET', '/v1/sources', secret=self.limited)['items'], [])
        self.refused(404, 'E_STATE_NOT_FOUND', 'GET', f'/v1/sources/{source}', secret=self.limited)
        self.refused(404, 'E_STATE_NOT_FOUND', 'POST', f'/v1/sources/{source}/refresh', {}, secret=self.limited)
        self.assertEqual(self.ok('GET', '/v1/jobs')['items'], [])

    def test_periods_are_compared_in_the_collection_that_the_key_was_checked_for(self):
        seen = []

        def cohort(bench, sources, **spec):
            seen.append(spec)
            raise ValueError('enough')
        original, proxytool.Workbench.source_cohort = proxytool.Workbench.source_cohort, cohort
        self.addCleanup(setattr, proxytool.Workbench, 'source_cohort', original)
        periods = [{'start': 1, 'end': 2}, {'start': 2, 'end': 3}]
        self.refused(400, 'E_VALIDATION_FIELD', 'POST', '/v1/sources/compare/cohorts',
                     {'sources': ['a', 'b'], 'collection_id': self.mine, 'min_success': .9, 'cohorts': periods},
                     secret=self.limited)
        self.assertEqual(seen, [{'collection_id': self.mine, 'min_success': .9, 'start': 1, 'end': 2,
                                 'label': 'window-1'}])

    def test_a_file_with_references_to_passwords_needs_the_right_for_them(self):
        made = self.ok('POST', '/v1/exports', {'kind': 'published', 'include_secrets': True}, status=202)
        path = f"/v1/exports/{made['artifact_id']}/download/ranked.json"
        error = self.refused(403, 'E_AUTH_PERMISSION', 'GET', path,
                             secret=self.key('read.export.artifact', 'jobs.read')['secret'])
        self.assertEqual(error['details']['required'], 'export.secret')
        self.assertEqual(self.call('GET', path, secret=self.key(
            'read.export.artifact', 'export.secret')['secret']).status_code, 200)


class Pools(ApiCase):
    def test_a_failed_proxy_rests_for_the_time_of_the_pool(self):
        endpoint = self.pool()
        answer = self.ok('POST', '/v1/reservations/feedback',
                         {'pool_id': 'foreign', 'endpoint_id': endpoint, 'ok': False})
        self.assertEqual(answer['member_state'], 'cooldown')
        self.ok('POST', '/v1/pools/foreign/refill', {})
        self.assertEqual(self.ok('GET', '/v1/pools/foreign/members')['items'][0]['state'], 'cooldown')
        self.ok('POST', '/v1/reservations/feedback', {'pool_id': 'foreign', 'endpoint_id': endpoint, 'ok': True})
        self.assertEqual(self.ok('GET', '/v1/pools/foreign/members')['items'][0]['state'], 'active')

    def test_every_described_rule_is_stored(self):
        rules = {'cooldown_s': 60, 'max_age_seconds': 3600, 'countries': ['DE'], 'quota': {'exit_ip': 1, 'country': 2}}
        policy = self.ok('POST', '/v1/pools', {'name': 'p', 'policy': rules})['policy']
        self.assertEqual([policy['cooldown_seconds'], policy['max_age_seconds'], policy['countries'], policy['quota']],
                         [60, 3600, ['DE'], {'exit_ip': 1, 'country': 2}])
        policy = self.ok('PATCH', '/v1/pools/p', {'revision': 1, 'policy': {'cooldown_s': 30}})['policy']
        self.assertEqual(policy['cooldown_seconds'], 30)
        described = next(field for route in apiv1.ROUTES if route.operation == 'pools.create'
                         for field in route.body if field.name == 'policy')
        self.assertEqual({field.name for field in described.shape}, set(rules))


class Keys(ApiCase):
    def test_the_previous_secret_works_until_the_window_ends_but_manages_no_keys(self):
        key = self.key()
        self.ok('POST', f"/v1/keys/{key['id']}/rotate", {'rotation_grace_seconds': 60})
        self.ok('GET', '/v1/results', secret=key['secret'])
        self.refused(401, 'E_AUTH_ROTATION_GRACE', 'GET', '/v1/keys', secret=key['secret'])
        self.ok('POST', f"/v1/keys/{key['id']}/rotate", {})
        self.refused(401, 'E_AUTH_INVALID', 'GET', '/v1/results', secret=key['secret'])

    def test_a_subscription_ends_with_its_age_or_its_date(self):
        now = time.time()
        for fields, left in (({'max_age_seconds': 60}, 60), ({'max_age_seconds': 60, 'expires_at': now + 30}, 30),
                             ({'max_age_seconds': 60, 'expires_at': now + 90}, 60), ({'max_age_seconds': 0}, None)):
            with self.subTest(fields=fields):
                ends = self.ok('POST', '/v1/subscriptions', dict({'name': 's'}, **fields))['expires_at']
                self.assertEqual(ends, None) if left is None else self.assertAlmostEqual(ends, now + left, delta=20)

    def test_lists_of_keys_and_subscriptions_have_pages(self):
        for name in ('one', 'two', 'three'):
            self.key('read.status', name=name)
            self.ok('POST', '/v1/subscriptions', {'name': name})
        for path, total in (('/v1/keys', 7), ('/v1/subscriptions', 3)):
            with self.subTest(path=path):
                names, query = [], 'limit=2'
                while query:
                    page = self.ok('GET', path, query=query)
                    self.assertLessEqual(len(page['items']), 2)
                    names += [item['id'] for item in page['items']]
                    query = page['next_cursor'] and 'limit=2&cursor=' + page['next_cursor']
                self.assertEqual(len(set(names)), total)
                self.assertEqual(len(names), total)

    def test_a_refused_change_says_what_is_wrong_with_it(self):
        key = self.key('read.status')['id']
        for body in ({'expires_at': 1}, {'name': '   '}, {}):
            with self.subTest(body=body):
                error = self.refused(400, 'E_VALIDATION_FIELD', 'PATCH', f'/v1/keys/{key}', dict(body, revision=1))
                self.assertTrue(error['details']['reason'])
                self.assertTrue(error['action'])
        self.refused(404, 'E_STATE_NOT_FOUND', 'PATCH', '/v1/keys/none', {'name': 'x', 'revision': 1})

    def test_no_number_makes_a_key_endless(self):
        for bad in (float('nan'), float('inf')):
            for options in ({'ttl_s': bad}, {'expires_at': bad}, {'rate_limit': {'requests': 5, 'window_s': bad}}):
                with self.subTest(options=options), self.assertRaises(apikeys.ApiKeyError):
                    self.manager.create(actor=self.admin.key_id, name='x', permissions=[], **options)
            with self.assertRaises(apikeys.ApiKeyError):
                self.manager.rotate(self.admin.key_id, actor=self.admin.key_id, grace_s=bad)
        for days in ('nan', 'inf', True):
            with self.subTest(days=days), self.assertRaises(ValueError):
                gui.App.key_ttl({'ttl_days': days})
        self.ok('GET', '/v1/keys')


class PagesAndSelections(ApiCase):
    def test_short_lists_keep_the_limit(self):
        self.ok('POST', '/v1/collections', {'name': 'mine'})
        for name in ('a', 'b', 'c'):
            self.ok('POST', '/v1/pools', {'name': name})
        for name in ('a', 'b'):
            self.ok('POST', '/v1/profiles', {'name': name, 'targets': [{'id': 'google-204'}]})
        for path in ('/v1/collections', '/v1/pools', '/v1/profiles'):
            with self.subTest(path=path):
                every = [item['id'] for item in self.ok('GET', path)['items']]
                first = self.ok('GET', path, query='limit=1')
                second = self.ok('GET', path, query='limit=1&cursor=' + first['next_cursor'])
                self.assertEqual([item['id'] for item in first['items'] + second['items']], every[:2])

    def test_every_measurement_of_an_address_can_be_read(self):
        endpoint = self.endpoint()
        with proxytool.Workbench(self.home) as bench:
            bench.conn.execute('PRAGMA foreign_keys=OFF')
            bench.conn.executemany(
                'INSERT INTO observations(id, endpoint_id, access_id, access_revision, profile_id, profile_revision, '
                "finished_at, verdict) VALUES (?, ?, 'a', 1, 'p', 1, ?, 'pass')",
                # Two checks can end in the same moment. No page may repeat or lose one.
                [(f'o{number}', endpoint, number // 2) for number in range(203)])
            bench.conn.commit()
        path, seen = f'/v1/results/{endpoint}/observations', []
        page = self.ok('GET', path)
        self.assertEqual(len(page['items']), 200)
        seen += page['items']
        page = self.ok('GET', path, query='cursor=' + page['next_cursor'])
        seen += page['items']
        self.assertIsNone(page['next_cursor'])
        self.assertEqual([item['id'] for item in seen], [f'o{number}' for number in range(202, -1, -1)])
        self.assertEqual(len(self.ok('GET', path, query='limit=3')['items']), 3)

    def test_a_selection_has_pages_and_no_invented_name(self):
        wanted = 'endpoint_ids=' + self.endpoint()
        page = self.ok('GET', '/v1/results/selection', query=wanted + '&limit=1')
        self.assertEqual([item['proxy'] for item in page['items']], [PROXY])
        self.assertIsNone(page['next_cursor'])
        self.assertEqual(self.ok('GET', '/v1/results/selection')['items'], [])
        error = self.refused(400, 'E_VALIDATION_FIELD', 'GET', '/v1/results/selection', query='selection_id=s1')
        self.assertEqual(error['details']['field'], 'selection_id')

    def test_an_import_with_an_old_revision_changes_nothing(self):
        mine = self.ok('POST', '/v1/collections', {'name': 'mine'})['id']
        self.ok('PATCH', f'/v1/collections/{mine}', {'name': 'ours', 'revision': 1})
        body = {'content': 'http://8.8.8.8:80\n', 'mode': 'replace'}
        self.refused(409, 'E_CONFLICT_REVISION', 'POST', f'/v1/collections/{mine}/imports', dict(body, revision=1))
        self.assertEqual(self.ok('GET', f'/v1/collections/{mine}/members')['total'], 0)
        self.ok('POST', f'/v1/collections/{mine}/imports', dict(body, revision=2), status=202)
        self.assertEqual(self.ok('GET', f'/v1/collections/{mine}/members')['total'], 1)


class ProfilesAndSources(ApiCase):
    def test_every_ready_set_becomes_a_profile_that_a_check_can_run(self):
        sets = self.ok('GET', '/v1/profiles/presets')['items']
        self.assertEqual([item['id'] for item in sets],
                         [item.set_id for item in service_catalog.load_catalog().service_sets])
        for item in sets:
            with self.subTest(set=item['id']):
                self.assertTrue(item['name'] and item['description'] and item['targets'])
                made = self.ok('POST', '/v1/profiles', {
                    'name': item['id'], **{name: item[name] for name in ('targets', 'rule', 'k') if name in item}})
                with proxytool.Workbench(self.home) as bench:
                    spec = bench.profiles().get(made['id'], made['revision']).spec
                    config, _, groups = runner._scan_config(bench, spec.as_dict())
                self.assertEqual(set(groups), {target['id'] for target in item['targets']})
                self.assertTrue(all(target['url'] for target in config['targets']))

    def test_a_wrong_profile_revision_is_named(self):
        error = self.refused(400, 'E_VALIDATION_FIELD', 'GET', '/v1/profiles/web@first')
        self.assertEqual(error['details']['field'], 'id')

    def test_the_status_of_a_refresh_belongs_to_its_job(self):
        source = self.ok('GET', '/v1/sources', query='limit=1')['items'][0]['id']
        job = self.ok('POST', f'/v1/sources/{source}/refresh', {}, status=202)['job_id']
        status = self.ok('GET', f'/v1/sources/{source}/refresh/{job}')
        self.assertEqual([status['job_id'], status['state']], [job, 'succeeded'])
        self.refused(404, 'E_STATE_NOT_FOUND', 'GET', f'/v1/sources/{source}/refresh/job-none')
        self.refused(404, 'E_STATE_NOT_FOUND', 'POST', f'/v1/sources/{source}/refresh', {'collection_id': 'none'})

    def test_an_unknown_order_or_state_of_sources_is_named(self):
        for field in ('sort', 'state'):
            for path in ('/v1/sources', '/v1/sources/catalog'):
                error = self.refused(400, 'E_VALIDATION_FIELD', 'GET', path, query=field + '=nothing')
                self.assertEqual(error['details']['field'], field)

    def test_a_source_says_where_its_interval_and_limit_are_set(self):
        for field, place in (('interval_minutes', '/v1/schedules'), ('max_bytes', 'budget.max_bytes')):
            error = self.refused(400, 'E_VALIDATION_FIELD', 'POST', '/v1/sources',
                                 {'url': 'https://example.org/a.txt', 'format': 'text', field: 5})
            self.assertIn(place, error['details']['reason'])


class OddRequests(ApiCase):
    def test_odd_numbers_get_an_answer(self):
        self.pool()
        for header in ('\xb2', '1' * 5000):
            error = self.refused(400, 'E_VALIDATION_FIELD', 'PATCH', '/v1/pools/foreign', {'desired': 2},
                                 headers={'If-Match': header})
            self.assertEqual(error['details']['field'], 'If-Match')
        for field, number in (('expires_at', 10 ** 400), ('concurrency', 2 ** 63)):
            self.refused(400, 'E_VALIDATION_FIELD', 'POST', '/v1/keys', {'name': 'x', 'permissions': [], field: number})
        self.refused(400, 'E_VALIDATION_FIELD', 'POST', '/v1/checks/collect', {'profile_revision': 2 ** 63})

    def test_an_old_key_of_a_request_is_named_and_not_a_running_job(self):
        again = {'Idempotency-Key': 'change-001'}
        self.ok('POST', '/v1/checks/collect', {'want': 1}, status=202, headers=again)
        # The short memory of answers ends after a while, the job stays.
        self.v1 = apiv1.ApiV1(self.service, self.v1.keys)
        self.refused(409, 'E_CONFLICT_IDEMPOTENCY', 'POST', '/v1/checks/collect', {'want': 2}, headers=again)

    def test_a_country_that_is_no_code_is_named(self):
        error = self.refused(400, 'E_VALIDATION_FIELD', 'GET', '/v1/results', query='country=Germany')
        self.assertEqual(error['details']['field'], 'country')
        self.ok('GET', '/v1/results', query='country=DE,NL')

    def test_a_refusal_before_the_body_says_that_the_connection_ends(self):
        server = apiv1.ApiV1(self.service, api.LegacyKeyStore(None, self.manager),
                             apiv1.ApiConfig(host='127.0.0.1', port=0, max_body_bytes=64)).make_server()
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close(), thread.join(2)))
        host = f'Host: 127.0.0.1:{server.server_port}\r\n'
        for status, request in (
                (413, f'POST /v1/collections HTTP/1.1\r\n{host}Authorization: Bearer {self.admin.secret}\r\n'
                      'Content-Length: 1000\r\n\r\n' + 'x' * 128),
                (400, f'GET /v1/version HTTP/1.1\r\n{host}{host}\r\n')):
            with self.subTest(status=status), socket.create_connection(server.server_address, timeout=5) as sock:
                sock.sendall(request.encode('latin-1'))
                answer = b''
                while part := sock.recv(4096):
                    answer += part
                head = answer.partition(b'\r\n\r\n')[0].decode('latin-1')
                self.assertEqual(head.split()[1], str(status), head)
                self.assertIn('\r\nConnection: close', head)


class Listener(ApiCase):
    def test_the_list_of_listeners_tells_whether_a_proxy_answers(self):
        for reply, running in ((b'\x05\x00', True), (b'HTTP/1.0 400 no\r\n\r\n', False)):
            with self.subTest(reply=reply), socket.create_server(('127.0.0.1', 0)) as server:
                def serve(server=server, reply=reply):
                    with server.accept()[0] as client:
                        client.recv(3)
                        client.sendall(reply)
                threading.Thread(target=serve, daemon=True).start()
                revision = self.ok('GET', '/v1/gateway/config')['revision']
                self.ok('PATCH', '/v1/gateway/config',
                        {'listen_port': server.getsockname()[1], 'revision': revision})
                self.assertIs(self.ok('GET', '/v1/gateway/listeners')['items'][0]['running'], running)
        self.assertIs(self.ok('GET', '/v1/gateway/listeners')['items'][0]['running'], False)


class ResumedEvents(unittest.TestCase):
    def test_a_resumed_stream_says_that_the_key_ended(self):
        class Once(apiv1.KeyStore):
            calls = 0

            def verify(self, secret):
                self.calls += 1
                return apiv1.Principal('k1', permissions=frozenset(apiv1.PERMISSIONS)) if self.calls == 1 else None

            def audit(self, record):
                pass

        class Events(apiv1.Service):
            def queue_state(self):
                return {'depth': 0}

            def invoke(self, operation, call):
                first = call.query['cursor_seq'] + 1
                return 'job:job-1', [{'seq': number, 'type': 'x', 'data': {}} for number in range(first, first + 3)]
        v1 = apiv1.ApiV1(Events(), Once(), apiv1.ApiConfig(sse_reverify_s=0.0))
        answer = v1.handle(apiv1.Request(
            'GET', '/v1/jobs/job-1/events', query='cursor=' + apiv1.encode_cursor('job:job-1', 5),
            headers={'Host': '127.0.0.1', 'Authorization': 'Bearer tok'}))
        frames = list(answer.stream)
        event = json.loads(frames[0].partition('data: ')[2])
        self.assertEqual([len(frames), event['type'], event['code'], event['seq']],
                         [1, 'session.closed', 'E_AUTH_INVALID', 6])


if __name__ == '__main__':
    unittest.main()
