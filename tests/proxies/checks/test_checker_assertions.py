"""The ordinary checker and CLI must enforce target rules with no live network."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import socket
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import httpx

from proxy_workbench import __main__
from proxy_workbench.web.api import server as api
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import pipeline, engine as p
from tests.support.workbench_support import add_candidate


URL = 'https://service.invalid/health'
PROXY = 'http://192.0.2.10:8080'
BODY = b'{"items":[{"ok":true,"id":2}]}'
RULE = {'path': 'items.0.ok', 'op': 'equals', 'value': True}


def config(max_bytes=1024, **checks):
    args = SimpleNamespace(attempts=1, timeout=2, max_bytes=max_bytes)
    return p.validate_targets([dict(url=URL, **checks)], args)


def fake_http(handler):
    def client(*args):
        return httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)
    return mock.patch.object(p, 'proxy_client', client)


class TargetRules(unittest.TestCase):
    def test_only_opt_in_profiles_change_identity(self):
        old = config()
        self.assertEqual(old['version'], 2)
        self.assertEqual(old['targets'], [dict(url=URL, method='GET', statuses=list(range(200, 300)),
                                               headers={}, contains=None, sha256=None)])
        new = config(json_assertions=[RULE])
        self.assertEqual(new['version'], 3)
        self.assertEqual(json.loads(json.dumps(new)), new)
        self.assertEqual(new['targets'][0], dict(old['targets'][0], json_assertions=[RULE]))

    def test_invalid_or_empty_checks_rejected_before_io(self):
        invalid = [
            dict(content_type='json'), dict(content_type=None), dict(not_contains=''),
            dict(content_type='text/plain; x=1\r\n'), dict(json_assertions=()),
            dict(not_contains=7), dict(not_contains='x' * 4097), dict(contains='ok', not_contains='ok'),
            dict(min_body_bytes=-1), dict(min_body_bytes=True), dict(max_body_bytes=0),
            dict(min_body_bytes=4, max_body_bytes=3), dict(max_body_bytes=8388609),
            dict(min_body_bytes=1025, max_body_bytes=2048), dict(json_assertions=[]),
            dict(json_assertions=None), dict(json_assertions=[RULE] * 33),
        ]
        for rule in ({'path': 'x', 'op': 'misspelled'}, {'op': 'exists'}, {'path': 'a..b', 'op': 'exists'},
                     {'path': 'a', 'op': 'type'}, {'path': 'x', 'op': 'type', 'value': 'int'},
                     {'path': 'x', 'op': 'equals'}, {'path': 'x', 'op': 'min', 'value': False},
                     {'path': 'x', 'op': 'equals', 'value': float('nan')}):
            invalid.append(dict(json_assertions=[rule]))
        for target in invalid:
            with self.subTest(target=target), self.assertRaises(ValueError):
                config(**target)


class CheckerAssertions(unittest.IsolatedAsyncioTestCase):
    async def check(self, body=BODY, status=200, media='application/json', **checks):
        headers = {'Content-Type': media} if media else {}
        handler = mock.Mock(return_value=httpx.Response(status, content=body, headers=headers))
        with fake_http(handler):
            row = await p.check_proxy(PROXY, config(**checks), p.Rate(0))
        handler.assert_called_once()
        self.assertEqual(handler.call_args.args[0].method, checks.get('method', 'GET'))
        return row

    async def test_real_checker_combines_rules_and_keeps_empty_head_and_get(self):
        row = await self.check(media='Application/JSON; charset=utf-8', content_type='application/json',
                               contains='items', not_contains='denied', sha256=hashlib.sha256(BODY).hexdigest().upper(),
                               min_body_bytes=len(BODY), max_body_bytes=len(BODY), json_assertions=[
                                   RULE, {'path': 'items.-1.id', 'op': 'min', 'value': 2},
                                   {'path': 'items.0.id', 'op': 'type', 'value': 'number'}])
        self.assertTrue(row['is_working'])
        self.assertEqual(row['samples'][0]['bytes'], len(BODY))
        for checks in ({}, {'method': 'HEAD'}, {'method': 'HEAD', 'content_type': 'application/json'}):
            with self.subTest(checks=checks):
                row = await self.check(body=b'', status=204, **checks)
                self.assertEqual(row['successes'], 1)

    async def test_each_failed_rule_is_evidence_of_failure_without_raw_data(self):
        marker = 'private-test-marker'
        for checks, code in [
            (dict(content_type='application/json'), 'CONTENT_TYPE'),
            (dict(media=None, content_type='application/json'), 'CONTENT_TYPE'),
            (dict(not_contains=marker), 'CONTENT_MISMATCH'),
            (dict(min_body_bytes=100), 'BODY_TOO_SMALL'),
            (dict(contains='absent'), 'CONTENT_MISMATCH'),
            (dict(sha256='0' * 64), 'HASH_MISMATCH'),
            (dict(json_assertions=[RULE]), 'JSON_ASSERT'),
            (dict(status=403, statuses=[200], min_body_bytes=100), 'HTTP_403'),
        ]:
            with self.subTest(code=code):
                checks.setdefault('media', 'text/' + marker)
                row = await self.check(body=marker.encode(), **checks)
                self.assertFalse(row['is_working'])
                self.assertEqual(row['successes'], 0)
                self.assertEqual(row['samples'][0]['error'], code)
                self.assertEqual(row['code'], code)
                if code in ('CONTENT_TYPE', 'BODY_TOO_SMALL', 'JSON_ASSERT'):
                    self.assertEqual(row['stage'], 'assertion')
                self.assertNotIn(marker, json.dumps(row))

    async def test_smaller_cap_is_enforced_during_read(self):
        for global_limit, target_limit in [(100, 4), (4, 100)]:
            with self.subTest(global_limit=global_limit):
                row = await self.check(max_bytes=global_limit, max_body_bytes=target_limit)
                self.assertEqual(row['samples'][0]['bytes'], 4)
                self.assertEqual(row['samples'][0]['error'], 'BODY_TOO_LARGE')
                self.assertEqual(row['code'], 'BODY_TOO_LARGE')
                self.assertEqual(row['probe_targets'][0]['body_limit'], 4)
                self.assertFalse(row['is_working'])

    async def test_target_reserves_its_cap_and_obeys_the_remaining_run_budget(self):
        cfg = config(max_body_bytes=16, not_contains='blocked')
        reservation = SimpleNamespace(bytes=3)
        budget = SimpleNamespace(reserve=mock.AsyncMock(return_value=reservation), settle=mock.AsyncMock())
        token = pipeline.CURRENT_REQUEST_BUDGET.set(budget)
        try:
            with fake_http(lambda request: httpx.Response(200, content=BODY)):
                result = await p.request_once(PROXY, cfg['targets'][0], cfg, p.Rate(0))
        finally:
            pipeline.CURRENT_REQUEST_BUDGET.reset(token)
        budget.reserve.assert_awaited_once_with(16)
        budget.settle.assert_awaited_once_with(reservation, 3)
        self.assertEqual((result['ok'], result['error'], result['bytes']), (False, 'BODY_TOO_LARGE', 3))

    async def test_bad_rule_on_a_previously_stored_target_cannot_succeed(self):
        cfg = config()
        cfg['targets'][0]['json_assertions'] = [dict(path='ok', op='typo')]
        with mock.patch.object(p, 'proxy_client') as client:
            row = await p.check_proxy(PROXY, cfg, p.Rate(0))
        client.assert_not_called()
        self.assertFalse(row['is_working'])

    async def test_local_wait_does_not_inflate_request_duration(self):
        cfg = config()
        clock = [10.0]

        async def reserve(cap):
            clock[0] += 5.0
            return SimpleNamespace(bytes=cap)

        def answer(request):
            clock[0] += .017
            return httpx.Response(200, content=BODY)

        budget = SimpleNamespace(reserve=reserve, settle=mock.AsyncMock())
        token = pipeline.CURRENT_REQUEST_BUDGET.set(budget)
        try:
            with fake_http(answer), mock.patch.object(p, 'time', wraps=p.time) as timer:
                timer.monotonic.side_effect = lambda: clock[0]
                result = await p.request_once(PROXY, cfg['targets'][0], cfg, p.Rate(0))
        finally:
            pipeline.CURRENT_REQUEST_BUDGET.reset(token)
        self.assertTrue(result['ok'])
        self.assertEqual(result['ms'], 17)
        budget.settle.assert_awaited_once()

    async def test_json_is_typed_including_nested_values_and_list_membership(self):
        for body, op, expected in [
            (b'{"v":false}', 'equals', 0), (b'{"v":1}', 'equals', True),
            (b'{"v":[{"a":false}]}', 'equals', [{'a': 0}]),
            (b'{"v":[false]}', 'contains', 0), (b'{"v":NaN}', 'min', 1),
            (b'{"v":1e999}', 'min', 1), (b'\xff', 'not_equals', False),
        ]:
            with self.subTest(body=body):
                row = await self.check(body=body, json_assertions=[dict(path='v', op=op, value=expected)])
                self.assertEqual(row['code'], 'JSON_ASSERT')
        row = await self.check(body=b'{"v":false}', json_assertions=[dict(path='v', op='not_equals', value=0)])
        self.assertTrue(row['is_working'])


class CheckerCLI(unittest.TestCase):
    def test_config_scan_persists_failed_assertion_and_profile_readable_by_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            db = data / 'proxies.sqlite3'
            with contextlib.closing(p.open_db(db)) as conn:
                add_candidate(conn, PROXY)
                conn.commit()
            path = data / 'targets.json'
            path.write_text(json.dumps({'targets': [dict(url=URL, json_assertions=[RULE])]}), encoding='utf-8')
            output = io.StringIO()
            handler = mock.Mock(return_value=httpx.Response(200, json={'items': [{'ok': False}]}))
            with fake_http(handler), contextlib.redirect_stdout(output), contextlib.redirect_stderr(output), \
                    mock.patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected connection')), \
                    mock.patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')):
                code = __main__.main(['scan', '--data', str(data), '--config', str(path),
                                      '--attempts', '1', '--workers', '1', '--rate', '0', '--prefilter', '0'])
            self.assertEqual(code, 0, output.getvalue())
            handler.assert_called_once()
            with contextlib.closing(sqlite3.connect(db)) as conn:
                profile_id, payload = conn.execute('SELECT profile_id, payload FROM results').fetchone()
                row = json.loads(payload)
                self.assertEqual(row['successes'], 0)
                self.assertEqual(row['samples'][0]['error'], 'JSON_ASSERT')
                _, _, saved = jobrunner.resolve_profile(SimpleNamespace(conn=conn), profile_id)
                self.assertEqual(saved['targets'][0]['json_assertions'], [RULE])
            service = api.WorkbenchService(data)
            rows, status = service.exports.load()
            self.assertEqual(rows, [])
            self.assertEqual(service.published_profile_id(), profile_id)
            self.assertEqual(service._profile_network(profile_id), saved['request_profile_digest'])
            self.assertEqual(status['exported'], 0)
