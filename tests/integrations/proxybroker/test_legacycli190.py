"""Owner-defined command groups inside a temporary saved-results import."""
import argparse
import asyncio
import io
import json
import os
import unittest
from contextlib import redirect_stdout

from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker178 as files
from tests.integrations.proxybroker import test_broker231 as release
from tests.integrations.proxybroker import test_broker_match185 as collection
from tests.project import test_brokercli210 as commands

SCRIPT = """import argparse, asyncio
from proxybroker import Broker
from proxybroker.cli import (
    add_broker_args, add_find_args, add_grab_args, add_serve_args, add_limit_arg,
    add_outfile_arg, add_format_arg, add_show_stats_arg, add_help_arg, handle,
)

parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
common = parser.add_argument_group('Saved results')
add_broker_args(common)
add_help_arg(common)
commands = parser.add_subparsers(dest='command', required=True)
for command in ('find', 'grab', 'serve'):
    page = commands.add_parser(command, add_help=False, allow_abbrev=False)
    options = page.add_argument_group('My export options')
    if command != 'grab':
        add_find_args(options)
    add_grab_args(options)
    if command == 'serve':
        add_serve_args(page.add_argument_group('Stored configuration'))
        add_limit_arg(options, 100, 'Local configuration limit')
    else:
        add_limit_arg(options, _def=0)
        add_outfile_arg(options)
        add_format_arg(options)
        add_show_stats_arg(options)
    add_help_arg(options)

args = parser.parse_args()
async def main():
    broker = Broker(timeout=args.timeout, max_conn=args.max_conn, max_tries=args.max_tries,
                    providers=args.providers, judges=args.judges, verify_ssl=args.verify_ssl)
    filters = dict(countries=args.countries, limit=args.limit)
    if args.command == 'grab':
        await broker.grab(**filters)
    elif args.command == 'serve':
        await broker.serve(host=args.host, port=args.port)
    else:
        if args.anon_lvl:
            args.types.remove('HTTP')
            args.types.append(('HTTP', args.anon_lvl))
        await broker.find(types=args.types, strict=args.strict, data=args.data,
                          dnsbl=args.dnsbl, post=args.post, **filters)
    await handle(broker.queue, args.outfile, args.format)
    await broker.queue.join()
    if args.show_stats:
        broker.show_stats()

asyncio.run(main())
"""


def wrapper_parser():
    code = SCRIPT.partition('args = parser.parse_args()')[0]
    namespace = {}
    exec(code, namespace)  # noqa: S102 - the same fixed group definitions as the subprocess
    return namespace['parser']


class PrivateWrapper(unittest.TestCase):
    setUp = collection.StrictTypes.setUp
    add = collection.StrictTypes.add
    cli = commands.QueuePrefix.cli

    def test_owner_group_runs_on_pinned_collection_and_writes_only_the_intersection(self):
        script = self.home / 'my_export.py'
        script.write_text(SCRIPT)
        allowed = self.home / 'allowed.txt'
        allowed.write_text('192.0.2.1:8080\n192.0.2.3:8080\n192.0.2.6:8080\n192.0.2.7:8080\n')
        selected = self.home / 'selected.json'
        data = ''.join(f'192.0.2.{n}:8080\n' for n in range(1, 9))
        before = list(self.conn.iterdump())
        args = ['run', *self.options, '-i', allowed, script, '--provider', allowed, '-t8',
                'find', '--types', 'http', 'HTTPS', '-s', '-c', 'DE', 'NL', '--data', '-', '-f', 'JSON']
        self.assertEqual(self.cli(*args, '-o', selected, '--show-stats', data=data), ('{"selected": 1}\n', ''))
        row, = json.loads(selected.read_bytes())
        self.assertEqual(row['host'], '192.0.2.1')
        self.assertEqual([entry['type'] for entry in row['types']], ['HTTP', 'HTTPS'])
        if os.name == 'posix':
            self.assertEqual(selected.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.cli(*args, data=''), ('[\n\n]', ''))
        self.cli(*args, '-o', selected, data=data, error='output_exists')
        self.assertEqual(json.loads(selected.read_bytes()), [row])
        self.assertEqual(before, list(self.conn.iterdump()))

    def test_release_defaults_and_values_including_config_only_group(self):
        original, _ = release.release_reader()
        with proxybroker.local_proxybroker(source=self.source, confirm_owner=True):
            wrapper = wrapper_parser()
            for flags in (['grab'], ['--log', '-t8', 'grab', '-f'], ['find', '--types', 'http'], ['serve', '--types', 'HTTP'],
                          ['--max-conn', '200', '--max-tries=3', '--timeout', '8', '--log', 'INFO',
                           '--provider', 'west.txt', '--provider', 'east.list', 'grab', '-l12',
                           '--show-stats', '-c', 'de', 'NL', '-f', 'JSON'],
                          ['--judge', 'https://owner.invalid/a', '--judge', 'https://owner.invalid/b', '-ssl',
                           'find', '--types', 'http', 'HTTPS', '--lvl', 'hIGH', 'anonymous', '--post',
                           '--strict', '--dnsbl', 'zone.invalid', '--format', 'default'],
                          ['serve', '--types', 'HTTP', '--host', '127.0.0.1', '--port', '8181', '--max-tries', '1',
                           '--min-req-proxy', '2', '--max-error-rate', '0.2', '--max-resp-time', '3',
                           '--prefer-connect', '--http-allowed-codes', '200', '204', '--backlog', '5', '-l1']):
                with self.subTest(flags=flags):
                    self.assertEqual(vars(wrapper.parse_args(flags)), vars(original.parse_args(flags)))


class ExportWrapper(unittest.TestCase):
    setUp = files.Migration.setUp
    scope = files.Migration.scope
    cli = commands.QueuePrefix.cli

    def test_own_flat_group_default_limit_help_and_snapshot(self):
        with self.scope() as module:
            from proxybroker.cli import (
                add_find_args,
                add_help_arg,
                add_limit_arg,
                add_outfile_arg,
                handle,
            )
            parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
            options = parser.add_argument_group('My options')
            options.add_argument('--label')
            add_find_args(options)
            add_limit_arg(options, _def=1, _help='First matching record')
            add_help_arg(options)
            add_outfile_arg(options)
            with redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as result:
                parser.parse_args(['-h'])
            self.assertEqual(result.exception.code, 0)
            self.assertIn('First matching record', out.getvalue())
            wanted = self.directory / 'wanted.txt'
            wanted.write_text('one.invalid:8080\n')
            target = self.directory / 'output.json'
            ns = parser.parse_args(['--types', 'http', '--label', 'my report', '--data', str(wanted), '-o', str(target)])
            self.assertEqual((ns.label, ns.limit), ('my report', 1))
            self.assertFalse(target.exists())
            wanted.write_text('four.invalid:8080\n')

            async def report():
                broker = module.Broker()
                await broker.find(types=ns.types, data=ns.data, limit=ns.limit)
                await handle(broker.queue, ns.outfile, 'json')
            asyncio.run(report())
            self.assertEqual(json.loads(target.read_bytes())[0]['host'], 'one.invalid')

    def test_grab_and_no_server_or_publication_on_refusal(self):
        script = self.directory / 'export.py'
        script.write_text(SCRIPT)
        args = ['run', '--file', self.file, '--confirm-owner', script]
        out, err = self.cli(*args, 'grab', '-c', 'nl', '-f', 'JSON', '-l1')
        self.assertEqual(err, '')
        self.assertEqual([row['host'] for row in json.loads(out)], ['two.invalid'])
        self.cli(*args, 'serve', '--types', 'HTTP', error='unsupported_mode')
        target = self.directory / 'PRIVATE-target'
        self.cli(*args, 'find', '--types', 'http', '-o', target, '--data', '-',
                 data='user:PRIVATE@one.invalid:8080\n', error='invalid_filter')
        self.assertFalse(target.exists())

    def test_no_tuning_duplicate_controls_or_remote_paths(self):
        with self.scope():
            parser = wrapper_parser()
            base = ['find', '--types', 'HTTP']
            for flags in (['--log', 'PRIVATE', 'grab'], ['-t9', 'grab'], ['--max-tries', '1', 'grab'], ['--max-conn=10', 'grab'],
                          ['--max-tries=3', '--max-tries=3', 'grab'], ['--verify-ssl', 'grab'],
                          ['--provider', 'https://PRIVATE.invalid/a.txt', 'grab'],
                          ['serve', '--types', 'HTTP', '--host', 'PRIVATE.invalid'],
                          [*base, '--data', 'https://PRIVATE.invalid/data'], [*base, '--post'],
                          [*base, '--lvl', 'High'], [*base, '--dnsbl', 'zone.invalid'],
                          [*base, '-ssl1'], [*base, '-f', 'txt'], [*base, '-l0', '--limit', '2'],
                          [*base, '--types', 'HTTPS'], [*base, '-o', '-', '--outfile', '-'],
                          [*base, '-f', 'json', '--format', 'default'], [*base, '-c', 'DE', '-c', 'FR']):
                with self.subTest(flags=flags), self.assertRaises(proxybroker.BrokerError) as error:
                    parser.parse_args(flags)
                self.assertNotIn('PRIVATE', str(error.exception))

    def test_retained_builders_parsers_and_named_buffers_expire(self):
        target = self.directory / 'PRIVATE-target'
        with self.scope():
            from proxybroker.cli import add_limit_arg
            parser = wrapper_parser()
            ns = parser.parse_args(['grab', '-o', str(target)])
        with self.scope():
            from proxybroker.cli import outformat
            with self.assertRaisesRegex(proxybroker.BrokerError, '^scope_closed$'):
                add_limit_arg(argparse.ArgumentParser())
            with self.assertRaisesRegex(proxybroker.BrokerError, '^scope_closed$'):
                parser.parse_args(['grab'])
            with self.assertRaisesRegex(proxybroker.BrokerError, '^scope_closed$'), outformat(ns.outfile, 'json'):
                self.fail()
        self.assertFalse(target.exists())
