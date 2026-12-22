"""Early dispatch retains the same storage boundaries and return codes."""
from contextlib import ExitStack
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import proxytool as cli


class EarlyDispatchTests(unittest.TestCase):
    def dispatch(self, command, items=(), last_good=False, result=None):
        calls = []
        data = Mock()
        data.mkdir.side_effect = lambda **kw: calls.append(('mkdir', kw))
        parser = cli.parser()
        args = parser.parse_args([command, *items])
        args.last_good, args.data, args.country = last_good, data, 'DE'
        resources = Mock()

        class PastEarlyCommands(Exception):
            pass

        def mark(name, value):
            def call(*args, **kwargs):
                calls.append(name)
                return value
            return call

        with ExitStack() as stack:
            for obj, name, value in ((cli.cli_messages, 'numeric_options', None),
                                     (cli.cli_export, 'prepare_export', None),
                                     (cli.os, 'umask', 0),
                                     (cli, 'test_proxies', result),
                                     (cli, 'management_command', result),
                                     (cli, 'serve', result),
                                     (cli, 'run_gateway', result),
                                     (cli, 'print_proxies', result),
                                     (cli, 'bench_chain', result)):
                stack.enter_context(patch.object(obj, name, side_effect=mark(name, value)))
            stack.enter_context(patch.object(cli, 'load_local_denylist', side_effect=PastEarlyCommands))
            if command == 'scan':
                with self.assertRaises(PastEarlyCommands):
                    cli._dispatch(parser, args, resources)
            else:
                self.assertIs(cli._dispatch(parser, args, resources), result)
            resources.callback.assert_not_called()
        return calls

    def test_return_and_setup_order(self):
        before = ['numeric_options', 'prepare_export']
        mkdir = ('mkdir', {'parents': True, 'exist_ok': True})
        for command, items, good, after, result in (
                ('test', [], False, ['test_proxies'], None),
                ('schedule', ['preview'], False, ['umask', 'management_command'], 0),
                ('backup', [], True, ['umask', 'management_command'], 2),
                ('serve', [], False, ['umask', mkdir, 'serve'], None),
                ('gateway', [], False, ['umask', mkdir, 'run_gateway'], 0),
                ('get', [], False, ['umask', mkdir, 'print_proxies'], 1),
                ('bench', [], False, ['umask', mkdir, 'bench_chain'], 2),
                ('scan', [], False, ['umask', mkdir], None)):
            with self.subTest(command=command):
                self.assertEqual(self.dispatch(command, items, good, result), before + after)
