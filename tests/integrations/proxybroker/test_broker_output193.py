"""Private queue snapshots through CLI and both Python imports, offline."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.base.storage import db
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate, store_profile, store_result


class QueueOutput(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(quick_find, '_queue', side_effect=AssertionError('unexpected job')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='PRIVATE')))
        self.file = self.home / 'fresh.json'
        self.out = self.home / 'PRIVATE-output'
        now = int(time.time())
        row = dict(country='DE', checked_at=now - 10, valid_until=now + 400,
                   latency_ms=125, min_target_reliability=1)
        self.rows = [dict(row, proxy='http://192.0.2.1:8080'),
                     dict(row, proxy='http://192.0.2.2:8080', valid_until=now - 1),
                     dict(row, proxy='socks5h://[2001:db8::1]:1080', latency_ms=50)]
        self.file.write_text(json.dumps(self.rows + self.rows), encoding='utf-8')
        self.options = ['--file', self.file]

    def cli(self, *args, error=None):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = __main__.main(['proxybroker', *map(str, args)])
        self.assertEqual(code, 2 if error else 0)
        self.assertEqual(err.getvalue(), json.dumps(dict(error=error)) + '\n' if error else '')
        return out.getvalue()

    def save(self, *args, **kwargs):
        self.assertEqual(self.cli(*args, **kwargs), '')

    def test_formats_and_roundtrip_without_another_read(self):
        args = ['find', *self.options, '--sort', 'latency']
        with patch.object(proxybroker, '_read_source', wraps=proxybroker._read_source) as read:
            self.save(*args, '-f', 'txt', '-o', self.out)
            read.assert_called_once()
        self.assertEqual(self.out.read_bytes(), b'[2001:db8::1]:1080\n192.0.2.1:8080\n')
        if os.name == 'posix':
            self.assertEqual(self.out.stat().st_mode & 0o777, 0o600)
        expected = 'socks5h://[2001:db8::1]:1080\nhttp://192.0.2.1:8080\n'
        self.assertEqual(self.cli(*args, '-i', self.out, '-f', 'default', '-o', '-'), expected)
        target = self.home / 'uris'
        self.save('grab', *self.options, '--sort', 'speed', '--format', 'text', '--outfile', target)
        self.assertEqual(target.read_text(), expected)
        for fmt, data in [('json', b'[]\n'), ('txt', b''), ('text', b'')]:
            target = self.home / fmt
            self.save(*args, '-c', 'NL', '-f', fmt, '-o', target)
            self.assertEqual(target.read_bytes(), data)

    def test_page_and_cursor_match_bounded_queue(self):
        async def collect():
            q = asyncio.Queue(maxsize=1)
            broker = proxybroker.Broker(q, file=self.file)
            task = asyncio.create_task(broker.find(page_size=1, outfile=self.out))
            first = await q.get()
            self.assertIsNone(await q.get())
            token = await task
            self.assertIsInstance(token, str)
            self.assertEqual(json.loads(self.out.read_bytes()), dict(items=[first.as_json()], next_cursor=token))
            return token

        cursor = asyncio.run(asyncio.wait_for(collect(), 5))
        last = self.home / 'last.json'
        self.save('grab', *self.options, '--page-size', 1, '--cursor', cursor, '--json', '-o', last)
        page = json.loads(last.read_bytes())
        self.assertIsNone(page['next_cursor'])
        self.assertEqual([item['host'] for item in page['items']], ['2001:db8::1'])

    def test_private_collection_one_read_and_recheck_temporary_import(self):
        conn = self.enterContext(proxytool.Workbench(self.home)).conn
        group = db.create_collection(conn, 'Local', collection_id='col-owner')
        store_profile(conn, 'owned@2', dict(targets=[dict(url='https://service.invalid/PRIVATE')]), revision=2)
        for index, origin in enumerate(('manual', 'public'), 1):
            uri = f'http://192.0.2.{index}:8080'
            endpoint = add_candidate(conn, uri, collection_id=group, origin=origin)
            row = dict(self.rows[0], proxy=uri, endpoint_id=endpoint, check_passed=True)
            store_result(conn, ('owned', uri, row), profile_revision=2, collection_id=group)
        conn.commit()
        args = ['find', '--data', self.home, '--collection', group, '--collection-revision', 1,
                '--profile', 'owned', '--profile-revision', 2, '-o', self.out, '-f', 'json']
        self.save(*args, error='owner_confirmation_required')
        self.assertFalse(self.out.exists())
        with patch.object(quick_find, 'cached', wraps=quick_find.cached) as read:
            self.save(*args, '--confirm-owner')
            read.assert_called_once()
        self.assertEqual([r['host'] for r in json.loads(self.out.read_bytes())], ['192.0.2.1'])
        self.assertNotIn(b'PRIVATE', self.out.read_bytes())

        async def collect():
            source = proxybroker.PrivateCollection(self.home, group, 1, 'owned', 2)
            with proxybroker.local_proxybroker(source=source, confirm_owner=True) as module:
                q = asyncio.Queue()
                broker = module.Broker(q)
                target = self.home / 'legacy'
                await broker.grab(outfile=target, format='txt')
                self.assertEqual(target.read_text(), q.get_nowait().host + ':8080\n')
                self.assertIsNone(q.get_nowait())
                conn.execute("UPDATE membership SET origin='public' WHERE collection_id=?", (group,))
                conn.commit()
                target = self.home / 'rechecked'
                await broker.find(outfile=target, format='json')
                self.assertEqual(target.read_bytes(), b'[]\n')
                self.assertIsNone(q.get_nowait())

        asyncio.run(collect())
        self.assertEqual(conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_refusals_do_not_replace_or_leak_data(self):
        args = ['find', *self.options, '-o']
        original = self.file.read_bytes()
        for bad in (self.file, self.home):
            self.save(*args, bad, error='output_exists')
        self.assertEqual(self.file.read_bytes(), original)
        for bad in ('https://user:PRIVATE@example.invalid/file', '//PRIVATE/file', 'file:PRIVATE',
                    self.home / '..' / self.home.name / 'out', self.home / 'missing' / 'out'):
            self.save(*args, bad, error='output_unavailable')
        for bad in (('-f', 'txt', '--page-size', 1), ('-f', 'json', '--json'), ('-f', 'PRIVATE'),
                    ('--outfile', self.home / 'second'), ('-f', 'txt', '--format', 'json')):
            self.save(*args, self.out, *bad, error='invalid_arguments')
        self.file.write_text(json.dumps(self.rows + [dict(self.rows[0], password='PRIVATE')]))
        self.save(*args, self.out, '--limit', 1, error='invalid_results')
        self.assertEqual(list(self.home.iterdir()), [self.file])

    def test_linked_parent_and_dangling_output_are_refused(self):
        link = self.home / 'parent'
        try:
            link.symlink_to(self.home, target_is_directory=True)
            self.out.symlink_to(self.home / 'absent')
        except OSError:
            self.skipTest('symlinks unavailable')
        args = ['find', *self.options, '-o']
        self.save(*args, link / 'other', error='output_unavailable')
        self.save(*args, self.out, error='output_exists')
        self.assertTrue(self.out.is_symlink())
        self.assertFalse((self.home / 'other').exists())
        self.assertFalse((self.home / 'absent').exists())

    def test_atomic_write_failure_and_racing_destination(self):
        args = ['grab', *self.options, '-o', self.out]
        with patch.object(os, 'fsync', side_effect=OSError('PRIVATE')):
            self.save(*args, error='output_unavailable')
        self.assertEqual(list(self.home.iterdir()), [self.file])
        publish = corporate_bundle._publish

        def race(*args):
            self.out.write_bytes(b'preserve')
            publish(*args)

        with patch.object(corporate_bundle, '_publish', race):
            self.save(*args, error='output_exists')
        self.assertEqual(self.out.read_bytes(), b'preserve')
        self.assertEqual(set(self.home.iterdir()), {self.file, self.out})

    def test_parent_replaced_during_selection_is_refused(self):
        target = self.home / 'target'
        target.mkdir()
        read = proxybroker._read_source

        def swap(*args, **kwargs):
            target.rename(self.home / 'original')
            target.mkdir()
            return read(*args, **kwargs)

        with patch.object(proxybroker, '_read_source', swap):
            self.save('find', *self.options, '-o', target / 'out', error='output_unavailable')
        self.assertEqual(list(target.iterdir()), [])
        self.assertEqual(list((self.home / 'original').iterdir()), [])

    def test_python_refusals_send_one_marker_and_no_rows(self):
        async def collect():
            q = asyncio.Queue()
            with proxybroker.local_proxybroker(file=self.file, confirm_owner=True) as module:
                for broker in (module.Broker(q), proxybroker.Broker(q, file=self.file)):
                    for opts, error in [(dict(outfile=self.file), 'output_exists'),
                                        (dict(outfile='//PRIVATE/secret'), 'output_unavailable'),
                                        (dict(outfile=self.out, format='PRIVATE'), 'invalid_arguments'),
                                        (dict(format='json'), 'invalid_arguments')]:
                        with self.assertRaisesRegex(proxybroker.BrokerError, f'^{error}$'):
                            await broker.grab(**opts)
                        self.assertIsNone(q.get_nowait())
                        self.assertTrue(q.empty())
                    with patch.object(corporate_bundle, 'publish_private_file', side_effect=OSError('PRIVATE')):
                        with self.assertRaisesRegex(proxybroker.BrokerError, '^output_unavailable$'):
                            await broker.find(outfile=self.out)
                    self.assertIsNone(q.get_nowait())
                    self.assertTrue(q.empty())

        asyncio.run(collect())
        self.assertFalse(self.out.exists())
