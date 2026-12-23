"""Private, read-only previews of a draft check through the loopback HTTP API."""
from contextlib import closing
import json
import shutil
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


ROUTE = '/api/check-plan'
FIELDS = ('targets', 'attempts', 'timeout', 'connect_timeout', 'max_bytes', 'min_success',
          'fail_fast', 'min_anonymity', 'anonymity', 'request_profile')
TARGET_FIELDS = ('name', 'url', 'method', 'statuses', 'contains', 'sha256', 'headers')
DIGEST = 'ef0132ab' * 8


def draft(**options):
    settings = gui.defaults()
    return {key: settings[key] for key in FIELDS} | options


def service(index, **changes):
    return dict(name=f'PRIVATE-service-{index}', url=f'https://item{index}.invalid/PRIVATE-path',
                method='GET', statuses=[200], contains='PRIVATE-text', sha256=DIGEST,
                headers={'X-Request-ID': 'PRIVATE-header'}) | changes


class CheckPlanTests(unittest.TestCase):
    def setUp(self):
        self.home = ws.build_data([], publish=False)
        self.addCleanup(shutil.rmtree, self.home)
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.client, self.app = server.client, server.app

    def post(self, payload, status=200, **options):
        response = self.client.post(ROUTE, json=payload, **options)
        self.assertEqual(response.status_code, status, response.text[:200])
        self.assertEqual(response.headers['cache-control'], 'no-store')
        for marker in ('private-', '.invalid', 'example.com', 'example domain', DIGEST, 'x-request-id',
                       'authorization', str(self.home).lower(), 'traceback', 'sqlite3.'):
            self.assertNotIn(marker, response.text.lower())
        data = response.json()
        if status == 400:
            self.assertEqual(set(data), {'code', 'error', 'target', 'field'})
            self.assertEqual(data['code'], 'invalid_plan')
            self.assertIsInstance(data['error'], str)
            self.assertTrue(data['error'].strip())
            self.assertIn(data['field'], FIELDS + TARGET_FIELDS + (None,))
            self.assertTrue(data['target'] is None or type(data['target']) is int)
        elif status == 200:
            integers = {'attempts', 'targets', 'required', 'allowed', 'minimum_requests',
                        'maximum_requests', 'max_body_bytes'}
            self.assertEqual(set(data), integers | {'timeout_s', 'connect_s', 'fail_fast', 'issues'})
            for key in integers:
                self.assertIs(type(data[key]), int)
            for key in ('timeout_s', 'connect_s'):
                self.assertIn(type(data[key]), (float, int))
            self.assertIs(type(data['fail_fast']), bool)
            self.assertIsInstance(data['issues'], list)
            for issue in data['issues']:
                self.assertEqual(set(issue), {'code', 'target', 'related'})
                self.assertIsInstance(issue['code'], str)
                for key in ('target', 'related'):
                    index = issue[key]
                    if index is not None:
                        self.assertIs(type(index), int)
                        self.assertIn(index, range(data['targets']))
        return data

    def test_defaults_and_thresholds_per_target_with_and_without_early_stop(self):
        self.assertEqual(self.post(draft()), dict(attempts=3, targets=1, required=2, allowed=1,
                         minimum_requests=2, maximum_requests=3, timeout_s=8, connect_s=4,
                         max_body_bytes=1048576, fail_fast=True, issues=[]))
        targets = [service(1), service(2), {'url': 'https://item3.invalid/'}]
        # Three requests per round. Stop on the first failure beyond the allowance.
        for attempts, threshold, fast, required, allowed, minimum in (
                (3, 0, True, 1, 2, 7), (3, 1, True, 3, 0, 1),
                (5, 0.61, True, 4, 1, 4), (5, 0.61, False, 4, 1, 15),
                (3, 0.6666666667, True, 2, 1, 4), (1, 0, False, 1, 0, 3)):
            with self.subTest(attempts=attempts, threshold=threshold, fast=fast):
                body = draft(targets=targets, attempts=attempts, min_success=threshold, fail_fast=fast,
                             timeout=5.75, connect_timeout=1.5, max_bytes=2048, request_profile='minimal',
                             anonymity={'judge_url': 'https://judge.invalid/PRIVATE-judge'}, min_anonymity='elite')
                self.assertEqual(self.post(body), dict(attempts=attempts, targets=3, required=required,
                                 allowed=allowed, minimum_requests=minimum, maximum_requests=3 * attempts,
                                 timeout_s=5.75, connect_s=1.5, max_body_bytes=2048, fail_fast=fast, issues=[]))

    def test_warnings_use_only_codes_and_zero_based_references(self):
        body = draft(targets=[service(1), service(2, method='head'), service(1)],
                     connect_timeout=7, timeout=1.25, min_anonymity='anonymous')
        data = self.post(body)
        self.assertEqual((data['timeout_s'], data['connect_s']), (1.25, 1.25))
        self.assertCountEqual(data['issues'], [
            dict(code='head_body', target=1, related=None),
            dict(code='duplicate_target', target=2, related=0),
            dict(code='connect_capped', target=None, related=None),
            dict(code='missing_judge', target=None, related=None),
        ])

    def test_authentication_and_closed_payload_shape(self):
        body = draft(targets=[service(1)])
        for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
            self.post(body, 403, headers=headers)
        self.assertEqual(self.client.get(ROUTE).status_code, 404)
        for key in FIELDS:
            with self.subTest(missing=key):
                self.post({k: v for k, v in body.items() if k != key}, 400)
        for invalid in ([], gui.defaults(), dict(body, proxies='PRIVATE-input'), dict(body, targets=[]),
                        dict(body, targets=[service(1)] * 21), dict(body, anonymity={}),
                        dict(body, anonymity={'judge_url': '', 'PRIVATE-extra': True})):
            self.post(invalid, 400)
        for target, field in (({'name': 'PRIVATE-name'}, 'url'), (service(2, extra='PRIVATE-extra'), 'targets')):
            data = self.post(dict(body, targets=[service(1), target]), 400)
            self.assertEqual((data['target'], data['field']), (1, field))
        duplicate = '{"attempts": 2, ' + json.dumps(body)[1:]
        for raw in ('{"PRIVATE-key":', duplicate):
            malformed = self.client.post(ROUTE, content=raw)
            self.assertEqual(malformed.status_code, 400)
            self.assertEqual(malformed.json()['code'], 'invalid_plan')
            self.assertNotIn('PRIVATE-', malformed.text)

    def test_validation_identifies_fields_without_echoing_input_or_exception_text(self):
        for field, value in (('attempts', True), ('attempts', 1.5), ('timeout', 301), ('connect_timeout', 0),
                             ('max_bytes', -1), ('min_success', 1.01), ('fail_fast', 1),
                             ('min_anonymity', 'PRIVATE-level'), ('request_profile', 'PRIVATE-profile'),
                             ('anonymity', {'judge_url': 'ftp://judge.invalid/PRIVATE-data'})):
            with self.subTest(field=field):
                data = self.post(draft(**{field: value}), 400)
                self.assertEqual((data['target'], data['field']), (None, field))
        for field, value in (('name', 'PRIVATE-name' * 15), ('url', 'https://PRIVATE-item.invalid:99999/'),
                             ('method', 'PRIVATE-method'), ('statuses', [200, True]), ('contains', ['PRIVATE-text']),
                             ('sha256', DIGEST + '1'), ('headers', {'Authorization': 'PRIVATE-not-a-token'}),
                             ('headers', {'Accept': 'PRIVATE-text\r\nPRIVATE-extra'})):
            with self.subTest(field=field):
                targets = [service(1), service(2), service(3, **{field: value})]
                data = self.post(draft(targets=targets), 400)
                self.assertEqual((data['target'], data['field']), (2, field))
        with patch.object(gui, 'validate', side_effect=ValueError('PRIVATE-validator-detail')) as validate:
            self.post(draft(), 400)
            validate.assert_called()

    def test_success_and_failure_do_not_start_probe_or_change_local_state(self):
        def files():
            return {p.relative_to(self.home): ws.file_snapshot(p)
                    for p in self.home.rglob('*') if p.is_file() and not p.name.endswith('-shm')}

        # A check draft must work independently of the stored settings and publication.
        (self.home / 'gui-settings.json').write_text('{PRIVATE-broken', encoding='utf-8')
        path = self.home / 'proxies.sqlite3'
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as observer, \
                patch.object(self.app, 'save') as save, patch.object(self.app, 'start') as start, \
                patch.object(proxytool, 'request_once') as probe, patch.object(proxytool, 'check_proxy') as check:
            version = observer.execute('PRAGMA data_version').fetchone()[0]
            before = files()
            self.post(draft(targets=[service(1)]))
            self.post(draft(targets=[service(1, method='POST')]), 400)
            self.assertEqual(observer.execute('PRAGMA data_version').fetchone()[0], version)
            self.assertEqual(files(), before)
            for operation in (save, start, probe, check):
                operation.assert_not_called()
