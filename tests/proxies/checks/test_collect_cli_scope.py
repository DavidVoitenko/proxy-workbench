"""The CLI collects, checks and publishes within the selected collection."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.support.workbench_support import add_candidate


ADDRESSES = [f'http://192.0.2.{i}:8080' for i in range(1, 5)]
OUTSIDE = 'http://198.51.100.1:8080'


class CollectCliScopeTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(self.home / db.DB_FILENAME)))
        self.group = db.create_collection(self.conn, 'My list', collection_id='my-list')
        add_candidate(self.conn, OUTSIDE)
        self.listing = self.home / 'input.txt'
        self.calls = []
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))
        self.enterContext(patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')))
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def client(self, proxy, config):
        async def handler(request):
            self.calls.append(proxy)
            return httpx.Response(502 if len(self.calls) == 1 else 200, content=b'fixture')

        return httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)

    def cli(self, command, collection, *, expected=0):
        self.conn.commit()
        args = [command, '--data', str(self.home), '--collection', collection, '--want', '2',
                '--no-sources', '--input', str(self.listing), '--allow-private-endpoints']
        if command == 'run':
            args.extend(['--url', 'https://service.invalid/health', '--attempts', '1',
                         '--prefilter', '0', '--workers', '1', '--rate', '0'])
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            code = __main__.main(args)
        self.assertEqual(code, expected, output.getvalue())

    def members(self, collection):
        return [r[0] for r in p.collection_candidates(self.conn, collection)]

    def test_collect_by_id_stops_after_two_members_in_the_requested_list(self):
        other = db.create_collection(self.conn, 'My list')
        self.listing.write_text('\n'.join(ADDRESSES[:3]), encoding='utf-8')
        self.cli('collect', self.group)
        self.assertEqual(self.members(self.group), ADDRESSES[:2])
        self.assertEqual(self.members(other), [])
        self.assertEqual(self.members(db.PUBLIC_COLLECTION_ID), [OUTSIDE])

    def test_active_name_refills_only_missing_members_even_if_already_in_catalogue(self):
        archived = db.create_collection(self.conn, 'My list')
        db.archive_collection(self.conn, archived)
        add_candidate(self.conn, ADDRESSES[0], collection_id=self.group)
        add_candidate(self.conn, ADDRESSES[1])
        self.listing.write_text('\n'.join([ADDRESSES[0], *ADDRESSES]), encoding='utf-8')
        self.cli('collect', 'My list')
        self.assertEqual(self.members(self.group), ADDRESSES[:2])
        self.assertEqual(self.members(archived), [])
        self.assertCountEqual(self.members(db.PUBLIC_COLLECTION_ID), [OUTSIDE, ADDRESSES[1]])

    def test_satisfied_collection_does_not_open_even_a_missing_input(self):
        for proxy in ADDRESSES[:2]:
            add_candidate(self.conn, proxy, collection_id=self.group)
        self.assertFalse(self.listing.exists())
        self.cli('collect', self.group)
        self.assertEqual(self.members(self.group), ADDRESSES[:2])
        self.assertEqual(self.members(db.PUBLIC_COLLECTION_ID), [OUTSIDE])

    def test_invalid_or_ambiguous_collection_is_refused_before_collecting(self):
        archived = db.create_collection(self.conn, 'Retired')
        db.archive_collection(self.conn, archived)
        db.create_collection(self.conn, 'My list')
        self.listing.write_text(ADDRESSES[0], encoding='utf-8')
        for command in ('collect', 'run'):
            for name in ('missing', 'Retired', archived, 'My list'):
                with self.subTest(command=command, collection=name):
                    with patch.object(p, 'collect', wraps=p.collect) as collect:
                        self.cli(command, name, expected=2)
                        collect.assert_not_called()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM membership').fetchone()[0], 1)
        self.assertEqual(self.members(db.PUBLIC_COLLECTION_ID), [OUTSIDE])

    def test_run_want_counts_successes_and_publishes_only_the_selected_collection(self):
        self.listing.write_text('\n'.join(ADDRESSES), encoding='utf-8')
        self.cli('run', 'My list')
        self.assertEqual(self.members(self.group), ADDRESSES)
        self.assertEqual(self.members(db.PUBLIC_COLLECTION_ID), [OUTSIDE])
        self.assertEqual(len(self.calls), 3)
        self.assertTrue(set(self.calls) <= set(ADDRESSES))
        self.assertCountEqual([row[0] for row in self.conn.execute('SELECT proxy FROM results')], self.calls)
        exports = self.home / 'exports'
        status = json.loads(p.export_file(exports, 'status.json').read_bytes())
        self.assertEqual(status['collection_id'], self.group)
        rows = json.loads(p.export_file(exports, 'ranked.json').read_bytes())
        self.assertCountEqual([row['proxy'] for row in rows], self.calls[1:])
        self.assertTrue(all(row['collection_id'] == self.group for row in rows))
