"""Owner defaults from the public CLI with two nonforwarding HTTP listeners."""

from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.sites import reference_store
from tests.sites import test_integrity_run as fixture
from tests.support.workbench_support import add_candidate


class ReferenceCLI(unittest.TestCase):
    def setUp(self):
        fixture.IntegrityRun.setUp(self)
        self.data = self.home / 'private-data'
        self.path = '/assets/my-check.js'
        self.enterContext(patch.object(fixture, 'CONTROL', self.path))
        self.url = fixture.ORIGIN + self.path
        self.addresses = [f'http://127.0.0.1:{s.server_port}' for s in self.servers]

    def command(self, args, expected=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = entry.main([*args, '--data', str(self.data)])
        self.assertEqual(code, expected, err.getvalue()[:300])
        return out.getvalue()

    def install(self):
        self.command(
            [
                'reference-store',
                'set',
                '--origin',
                fixture.ORIGIN,
                '--pair',
                self.path,
                str(self.control),
                '--confirm',
            ]
        )

    def direct(self, expected=0):
        for server in self.servers:
            server.calls.clear()
        text = self.command(
            [
                'test',
                *self.addresses,
                '--url',
                self.url,
                '--json',
                '--allow-private-endpoints',
                '--workers',
                '2',
                '--attempts',
                '1',
                '--rate',
                '0',
            ],
            expected,
        )
        for server in self.servers:
            self.assertEqual(server.calls, [self.url])
        self.assertNotIn(fixture.APPEND.decode().strip(), text)
        return json.loads(text)['items']

    def test_user_url_defaults_match_change_missing_without_extra_get(self):
        self.servers[1].body += fixture.APPEND
        self.assertTrue(all('reference_state' not in item for item in self.direct()))
        self.install()
        good, bad = self.direct(1)
        self.assertEqual((good['reference_state'], bad['reference_state']), ('matched', 'changed'))
        self.assertTrue(good['ok'])
        self.assertFalse(bad['ok'])
        self.servers[1].code = 404
        self.assertEqual(self.direct(1)[1]['reference_state'], 'unverified')
        self.command(
            ['reference-store', 'remove', '--origin', fixture.ORIGIN, '--revision', '1', '--confirm']
        )
        self.servers[1].code = 200
        self.assertTrue(all('reference_state' not in item for item in self.direct()))

    def test_scan_publishes_only_the_matching_endpoint_and_remembers_the_rule(self):
        self.install()
        self.servers[1].body += fixture.APPEND
        with closing(proxytool.open_db(self.data / db.DB_FILENAME)) as conn:
            collection = db.create_collection(conn, 'ours')
            for addr in self.addresses:
                add_candidate(conn, addr, collection_id=collection, origin='manual')
            conn.commit()
        self.command(
            [
                'scan',
                '--collection',
                collection,
                '--url',
                self.url,
                '--attempts',
                '1',
                '--workers',
                '2',
                '--allow-private-endpoints',
                '--prefilter',
                '0',
                '--rate',
                '0',
            ]
        )
        with closing(proxytool.open_db(self.data / db.DB_FILENAME)) as conn:
            results = {
                addr: json.loads(body) for addr, body in conn.execute('SELECT proxy,payload FROM results')
            }
            (profile,) = conn.execute(
                'SELECT config FROM profiles WHERE id IN (SELECT profile FROM results)'
            ).fetchone()
        self.assertTrue(json.loads(profile)['reference_defaults'][0])
        self.assertEqual(set(results), set(self.addresses))
        self.assertEqual(
            [results[addr]['samples'][0]['reference'] for addr in self.addresses], ['matched', 'mismatch']
        )
        self.assertEqual([s.calls for s in self.servers], [[self.url], [self.url]])
        from proxy_workbench.web.api.server import Exports

        rows, status = Exports(self.data / 'exports').load()
        self.assertEqual([row['proxy'] for row in rows], [self.addresses[0]])

    def test_profile_is_frozen_per_origin_and_explicit_assertions_have_priority(self):
        self.install()
        config = self.home / 'targets.json'
        targets = [
            {'url': self.url},
            {'url': self.url, 'contains': 'ok'},
            {'url': self.url, 'method': 'HEAD'},
            {'url': self.url + '?revision=1'},
            {'url': self.url, 'sha256': '0' * 64},
            {'url': self.url},
        ]
        config.write_text(json.dumps({'targets': targets}))
        args = proxytool.parser().parse_args(
            ['run', '--config', str(config), '--data', str(self.data), '--no-sources']
        )
        with patch.object(reference_store, '_load', wraps=reference_store._load) as read:
            saved = proxytool.target_config(args)
        self.assertEqual(read.call_count, 1)
        self.assertEqual(
            [bool(x) for x in saved['reference_defaults']], [True, False, False, False, False, True]
        )
        self.command(
            ['reference-store', 'remove', '--origin', fixture.ORIGIN, '--revision', '1', '--confirm']
        )
        self.assertNotIn('reference_defaults', proxytool.target_config(args))
        self.assertEqual(len(proxytool._CheckRun(1, saved).references), 2)
        with self.assertRaises(proxytool.WorkbenchError):
            proxytool._CheckRun(1, dict(saved, reference_defaults=[]))
