"""One real private check worker with synthetic HTTPX responses and no resolver."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import statistics
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import (
    desk as personal, check as personal_check, history as personal_history, reference as personal_reference,
)
from proxy_workbench.sites import reference_store
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_personal_reference import ALTERED, JS, fingerprint, response


ORIGIN = 'https://owned.invalid'
PATH = '/assets/current.js'
TARGET = ORIGIN + PATH
TEXT = b'fixture-only-marker\r\n'


class SavedReferenceTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.home / 'PRIVATE-file.js'
        self.source.write_bytes(JS)
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.desk.schedule.background = False
        self.addCleanup(self.desk.close)
        ticket = self.desk.handle('preview', dict(text='http://proxy.invalid:8041'))['ticket']
        row, = self.desk.handle('import', dict(ticket=ticket, storage='session', provider='Alpha'))['items']
        self.key = row['id']
        self.requests = []
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.enterContext(patch.object(personal_check, 'private_client', side_effect=self.client))

    def client(self, endpoint, address, auth, config):
        def answer(request):
            self.requests.append(request)
            if isinstance(self.reply, Exception):
                raise self.reply
            return self.reply() if callable(self.reply) else self.reply
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False, follow_redirects=False)

    def cli(self, action, *args, origin=ORIGIN, error=None):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = reference_store.main([action, '--data', str(self.home), '--origin', origin, *map(str, args)])
        self.assertEqual(code, 2 if error else 0)
        for marker in ('PRIVATE', 'owned.invalid', PATH, str(self.home), fingerprint(JS)['sha256']):
            self.assertNotIn(marker, output.getvalue() + errors.getvalue())
        if error:
            self.assertEqual(json.loads(errors.getvalue()), dict(error=error))
            return None
        return json.loads(output.getvalue())

    def install(self):
        text = self.home / 'PRIVATE-text'
        text.write_bytes(TEXT)
        self.assertEqual(self.cli('set', '--pair', PATH, self.source, '--pair', '/status.txt', text, '--confirm'),
                         dict(count=2, revision=1))

    def measure(self, reply, *, target=TARGET, defaults=True, **rules):
        self.reply = reply
        body = dict(ids=[self.key], target=target, **rules)
        before = len(self.requests)
        start = time.perf_counter_ns()
        self.desk.handle('check', body, apply_saved_reference=defaults)
        self.desk.worker.join(5)
        elapsed = (time.perf_counter_ns() - start) / 1e6
        self.assertFalse(self.desk.running)
        self.assertEqual(self.desk.progress.get('checked'), 1)
        self.assertEqual(len(self.requests), before + 1)
        req = self.requests[-1]
        self.assertEqual((req.method, str(req.url)), ('GET', target))
        self.assertNotIn(fingerprint(JS)['sha256'], str(req.headers))
        self.assertEqual(body, dict(ids=[self.key], target=target, **rules))
        item, = self.desk.handle('list', {})['items']
        self.assertNotIn('fixture-only-marker', json.dumps(item))
        return item['history']['sites'][0], elapsed

    def test_exact_origin_path_and_existing_get_detect_changes_and_unavailable_bytes(self):
        self.install()
        self.source.unlink()
        for data, state in ((JS, 'matched'), (ALTERED, 'changed')):
            item, _ = self.measure(response(data))
            self.assertEqual(item['reference_status'], state)
            self.assertEqual(item['profile_id'], personal_history.profile_id(dict(url=TARGET, reference=fingerprint(JS))))
        for reply in (response(JS, status=404), response(JS, status=302, Location='https://other.invalid/private'),
                      response(JS, **{'Content-Range': 'bytes 0-5/100'}), httpx.ConnectError('PRIVATE')):
            item, _ = self.measure(reply)
            self.assertEqual(item['reference_status'], 'unverified')
        item, _ = self.measure(response(TEXT), target=ORIGIN + '/status.txt')
        self.assertEqual(item['reference_status'], 'matched')
        for target in ('http://owned.invalid' + PATH, 'https://owned.invalid:8443' + PATH,
                       'https://other.invalid' + PATH, TARGET + '?v=1', ORIGIN + '/assets/Current.js'):
            item, _ = self.measure(response(JS), target=target)
            self.assertIsNone(item['reference_status'])
        self.assertEqual(reference_store.lookup(self.home, 'https://OWNED.INVALID:443' + PATH), fingerprint(JS))

    def test_replacement_is_versioned_and_existing_profile_keys_stay_stable(self):
        self.install()
        saved = self.desk.handle('profile-save', dict(storage='session', name='Plain', target=TARGET))['profiles']
        plain, _ = self.measure(response(JS), defaults=False)
        self.assertEqual(plain['profile_id'], saved[0]['id'])
        self.assertIsNone(plain['reference_status'])
        old, _ = self.measure(response(JS))
        self.source.write_bytes(ALTERED)
        self.cli('set', '--pair', PATH, self.source, '--confirm', error='revision_changed')
        self.assertEqual(self.cli('show'), dict(count=2, revision=1))
        self.cli('set', '--pair', PATH, self.source, '--revision', 1, '--confirm')
        changed, _ = self.measure(response(JS))
        self.assertEqual(changed['reference_status'], 'changed')
        self.assertNotEqual(changed['profile_id'], old['profile_id'])
        explicit, _ = self.measure(response(JS), reference=fingerprint(JS))
        self.assertEqual(explicit['profile_id'], old['profile_id'])
        self.assertEqual(explicit['reference_status'], 'matched')
        keyword, _ = self.measure(response(JS), contains='export')
        self.assertIsNone(keyword['reference_status'])
        self.assertEqual(self.desk.handle('list', {})['profiles'], saved)
        self.cli('remove', '--revision', 2, '--confirm')
        final, _ = self.measure(response(JS))
        self.assertEqual(final['profile_id'], saved[0]['id'])

    def test_schedule_and_trial_use_their_approved_profile_with_a_default_present(self):
        self.install()
        ticket = self.desk.handle('preview', dict(text='http://second.invalid:8051'))['ticket']
        self.desk.handle('import', dict(ticket=ticket, storage='session', provider='Beta'))
        saved, = self.desk.handle('profile-save', dict(storage='session', name='Plain', target=TARGET,
                                                       expected_status=200))['profiles']
        self.reply = lambda: response(JS)
        plan = self.desk.schedule
        plan.action(dict(action='create', confirm=True, ids=[self.key], storage='session',
                         profile_id=saved['id'], interval_min=15))
        plan.clock = lambda: time.time() + 960
        self.assertIsNotNone(plan.action(dict(action='run-due'))['started'])
        self.desk.worker.join(5)
        self.assertIsNotNone(plan.action(dict(action='run-due'))['finished'])
        self.assertEqual(len(self.requests), 1)
        preview = self.desk.handle('provider-trial', dict(action='preview', storage='session',
                                   providers=['Alpha', 'Beta'], profile_id=saved['id'], sample=1))
        self.assertTrue(preview['ready'])
        self.desk.handle('provider-trial', dict(action='start', ticket=preview['ticket'],
                         selection_digest=preview['selection_digest'], confirm=True))
        self.desk.worker.join(5)
        self.assertEqual(len(self.requests), 3)
        for item in self.desk.handle('list', {})['items']:
            site, = item['history']['sites']
            self.assertEqual(site['profile_id'], saved['id'])
            self.assertIsNone(site['reference_status'])

    def test_origin_consent_exact_paths_and_atomic_replacement(self):
        self.cli('set', '--pair', PATH, self.source, error='confirmation_required')
        self.assertFalse((self.home / 'personal-references').exists())
        for origin in ('https://user:PRIVATE@owned.invalid', ORIGIN + '/path', ORIGIN + '?x', 'ftp://owned.invalid'):
            self.cli('show', origin=origin, error='invalid_origin')
        for path in (PATH, '/a/../current.js', '//other.invalid/x', PATH + '?x', '/%61.js', 'current.js',
                     *personal_reference.SITE_FILES):
            self.cli('set', '--pair', PATH, self.source, '--pair', path, self.source,
                     '--confirm', error='invalid_reference')
        self.cli('set', '--pair', PATH, self.source, '--confirm', origin='http://owned.invalid')
        self.assertIsNone(reference_store.lookup(self.home, TARGET))
        self.assertEqual(reference_store.lookup(self.home, 'http://owned.invalid' + PATH), fingerprint(JS))
        self.install()
        for path in (self.home / 'personal-references').glob('*.json'):
            content = path.read_text()
            for marker in ('PRIVATE', PATH, 'owned.invalid', 'fixture-only-marker'):
                self.assertNotIn(marker, content)
        with patch.object(reference_store.os, 'replace', side_effect=OSError('PRIVATE')):
            self.cli('remove', '--revision', 1, '--confirm', error='unavailable')
        self.assertEqual(self.cli('show'), dict(count=2, revision=1))

    def test_corrupt_store_stops_before_transport_and_explicit_rules_remain_available(self):
        self.install()
        path, = (self.home / 'personal-references').glob('*.json')
        path.write_text('{"schema":1,"schema":1}')
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_target'):
            self.desk.handle('check', dict(ids=[self.key], target=TARGET))
        self.assertFalse(self.requests)
        explicit, _ = self.measure(response(JS), reference=fingerprint(JS))
        self.assertEqual(explicit['reference_status'], 'matched')


def benchmark(repeats=20):
    """Same endpoint, URL, GET and bytes, alternating the order of the two runs."""
    case = SavedReferenceTests()
    try:
        case.setUp()
        case.install()
        durations = {False: [], True: []}
        counts = {False: 0, True: 0}
        for index in range(repeats + 1):
            for enabled in ((False, True) if index % 2 else (True, False)):
                before = len(case.requests)
                site, elapsed = case.measure(response(JS), defaults=enabled)
                case.assertEqual(site['reference_status'], 'matched' if enabled else None)
                if index:
                    durations[enabled].append(elapsed)
                    counts[enabled] += len(case.requests) - before
        return {key: dict(gets=counts[enabled], median_ms=round(statistics.median(durations[enabled]), 3))
                for enabled, key in ((False, 'plain'), (True, 'saved'))}
    finally:
        case.doCleanups()


if __name__ == '__main__':
    print(json.dumps(benchmark()))
