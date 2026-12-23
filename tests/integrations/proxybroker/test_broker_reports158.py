"""Saved queue reports only narrow the current local source."""
import asyncio
import io
import json
import unittest

from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker_match185 as collection, test_broker245 as index
from tests.project import test_brokercli210 as commands
from tests.integrations.proxybroker import test_proxybroker183 as files


class QueueReports(unittest.TestCase):
    setUp = files.AddressSelection.setUp
    cli = files.AddressSelection.cli

    def test_exact_scheme_and_page_only_across_both_output_formats(self):
        opts = ['--file', self.file]
        saved = self.home / 'page.json'
        self.cli('find', *opts, '--page-size', '1', '-o', saved)
        page = json.loads(saved.read_text())
        self.assertTrue(page['next_cursor'])
        self.assertEqual(self.cli('grab', *opts, '-i', saved), self.rows[0]['proxy'] + '\n')
        self.assertEqual(self.cli('find', *opts, '--types', 'HTTPS', '--data', saved), '')
        legacy = self.cli('find', *opts, '--page-size', '1', '--legacy-output')
        self.selection.write_text(legacy)
        self.assertEqual(self.cli('grab', *opts, '-i', self.selection).splitlines(),
                         [r['proxy'] for r in self.rows[:2]])
        self.selection.write_text(self.cli('find', *opts, '--page-size', '1', '-c', 'ZZ'))
        self.assertEqual(self.cli('grab', *opts, '-i', self.selection), '')
        self.cli('find', '--file', saved, error='invalid_results')
        for data in (page, page['items'], legacy):
            with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_filter$'):
                proxybroker._addresses(data, personal_port=True)

    def test_array_current_metadata_ipv6_and_original_cursor_filters(self):
        opts = ['--file', self.file]
        original = json.loads(self.cli('grab', *opts, '--json'))
        rows = [dict(original[i], avg_resp_time=99, country='CH', checked_at=1, valid_until=2) for i in (1, 3)]
        rows.append(dict(original[0], host='192.0.2.3'))  # expired in the current file
        self.selection.write_text(json.dumps(rows))
        page = json.loads(self.cli('find', *opts, '-i', self.selection, '--page-size', '1'))
        self.assertEqual(page['items'], original[1:2])
        args = ['grab', *opts, '-i', self.selection, '--cursor', page['next_cursor'], '--page-size', '10']
        self.selection.write_text(json.dumps([original[0], *rows]))
        self.cli(*args, error='invalid_cursor')
        self.selection.write_text('\n'.join(self.rows[i]['proxy'] for i in (1, 4, 3)))
        self.assertEqual(json.loads(self.cli(*args))['items'], original[3:])

        async def run():
            page = dict(items=rows, next_cursor=None)
            with proxybroker.local_proxybroker(file=self.file, confirm_owner=True) as module:
                for broker in (module.Broker(), proxybroker.Broker(file=self.file)):
                    for data in (page, rows, json.dumps(rows), io.BytesIO(json.dumps(page).encode())):
                        await broker.grab(data=data, countries=['DE'], max_latency_ms=100)
                        self.assertEqual([p.as_json() for p in index.drain(broker.queue)], [original[1], original[3]])
                    await broker.queue.join()
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_bad_tail_and_ambiguous_pages_never_publish(self):
        opts = ['--file', self.file]
        row = json.loads(self.cli('find', *opts, '--json'))[0]
        legacy = json.loads(self.cli('find', *opts, '--json', '--legacy-output'))[0]
        page = dict(items=[row], next_cursor=None)
        target = self.home / 'PRIVATE-target'
        for data in ([row, legacy], [legacy, row], dict(page, extra=True), dict(items=[row]),
                     dict(page, items=[row] * 101), dict(page, items=['192.0.2.1:8080']),
                     dict(page, next_cursor='PRIVATE'), dict(page, items=[], next_cursor='q1' + 'a' * 84)):
            self.selection.write_text(json.dumps(data))
            self.cli('grab', *opts, '-i', self.selection, '-l', '1', '-o', target, error='invalid_filter')
            self.assertFalse(target.exists())
        self.selection.write_text(json.dumps(page).replace('"items":', '"items": [], "items":'))
        script = self.home / 'never.py'
        script.write_text('raise AssertionError("script started")')
        self.cli('run', *opts, '--confirm-owner', '-i', self.selection, script, error='invalid_filter')

        async def run():
            broker = proxybroker.Broker(file=self.file)
            for change in (dict(host='user:PRIVATE@host'), dict(scheme='HTTP'), dict(scheme='file'),
                           dict(port=True), dict(port=65536), dict(checked_at=False), dict(valid_until=1),
                           dict(country='PRIVATE'), dict(avg_resp_time=float('inf')), dict(password='PRIVATE'),
                           dict(types={}), dict(types={'HTTPS': 'High'}), dict(types={'UNKNOWN': None})):
                with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_filter$'):
                    await broker.find(data=[row, dict(row, **change)], limit=1, outfile=target, format='json')
                self.assertEqual(index.drain(broker.queue), [])
                self.assertFalse(target.exists())
            await broker.queue.join()
        asyncio.run(asyncio.wait_for(run(), 5))


class PrivateQueueReports(unittest.TestCase):
    setUp = collection.StrictTypes.setUp
    add = collection.StrictTypes.add
    cli = collection.StrictTypes.cli

    def test_current_protocols_and_launch_scope_win_over_old_report(self):
        before = list(self.conn.iterdump())
        saved = self.home / 'selection.json'
        self.cli('find', '--page-size', '1', '--types', 'HTTPS', '--strict', '-o', str(saved))
        page = json.loads(saved.read_text())
        row, = page['items']
        self.assertEqual((row['scheme'], row['types']), ('http', {'HTTPS': None}))
        rows = [dict(row, host=f'192.0.2.{i}') for i in (1, 2, 3, 6, 7)]
        script = self.home / 'wrapper.py'
        script.write_text('from proxybroker.cli import cli\ncli()\n')
        out, err = commands.QueuePrefix.cli(self, 'run', *self.options, '-i', saved, script,
                                             'find', '--types', 'HTTPS', '-s', '--data', '-', '-f', 'json',
                                             data=json.dumps(rows))
        self.assertEqual(err, '')
        self.assertEqual([item['host'] for item in json.loads(out)], ['192.0.2.1'])

        async def run():
            options = dict(source=self.source, confirm_owner=True)
            with proxybroker.local_proxybroker(**options, data=page, verified_types=True) as module:
                for broker, expected in ((module.Broker(), [1]), (proxybroker.Broker(**options), [1, 2])):
                    await broker.find(data=rows, types=['HTTPS'], strict=True)
                    self.assertEqual([p.host for p in index.drain(broker.queue)], [f'192.0.2.{i}' for i in expected])
                    with self.assertRaisesRegex(proxybroker.BrokerError, '^unsupported_mode$'):
                        await broker.find(data=page, post=True)
                    self.assertEqual(index.drain(broker.queue), [])
        asyncio.run(asyncio.wait_for(run(), 5))
        self.assertEqual(before, list(self.conn.iterdump()))
