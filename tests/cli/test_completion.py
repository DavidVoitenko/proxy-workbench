"""Static shell completion scripts, generated and exercised without a real workspace."""
import argparse
import ast
from contextlib import redirect_stderr, redirect_stdout
import inspect
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.cli import completion
from proxy_workbench.reports import doctor
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network


NAMES = dict(collections=['PublicDemo'], profiles=['Slow', 'Fast'], pools=['Europe', 'Europe', 'Test-2'],
             groups=['Workgroup'], tags=['LocalTag'])


class CompletionTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])
        self.env = dict(HOME=str(self.home), ZDOTDIR=str(self.home), XDG_CONFIG_HOME=str(self.home),
                        POWERSHELL_TELEMETRY_OPTOUT='1', POWERSHELL_UPDATECHECK='Off',
                        PATH=os.defpath, LC_ALL='C', HISTFILE=os.devnull)

    def cli(self, *args, stdin='', expected=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch.object(sys, 'stdin', io.StringIO(stdin)):
            self.assertEqual(completion.main(args), expected)
        if expected:
            self.assertFalse(out.getvalue())
            self.assertTrue(err.getvalue())
        else:
            self.assertFalse(err.getvalue())
        return out.getvalue() + err.getvalue()

    def test_module_entry_only_writes_a_script_to_stdout(self):
        env = dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_DATA=str(self.home / 'private'),
                   PROXY_WORKBENCH_API_TOKEN='private-canary')
        child = subprocess.run([sys.executable, '-m', 'proxy_workbench.completion', 'bash'],
                               cwd=Path(__file__).resolve().parents[2], env=env, input='', text=True,
                               capture_output=True, timeout=90)      # It reads every parser, and the machine may be busy.
        self.attempts.collect_children()
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(child.stdout, self.cli('bash'))
        self.assertNotIn('private-canary', child.stdout + child.stderr)
        self.assertFalse((self.home / 'private').exists())

    def test_grammar_is_from_both_parsers_without_defaults_or_lookups(self):
        with patch.object(proxytool.paths, 'default_data', side_effect=AssertionError), \
                patch.object(sqlite3, 'connect', side_effect=AssertionError), \
                patch.object(proxytool, 'Workbench', side_effect=AssertionError), \
                patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN='private-canary'):
            parser = proxytool.parser(defaults=False)
            self.assertIsNone(parser.get_default('gateway_token'))
            values, table = completion._grammar({})
            verbs = next(item.choices for item in parser._actions if item.dest == 'command')
            self.assertTrue(set(verbs).issubset(table['root']))
            self.assertEqual(set(table['after/pool']), set(proxytool.POOL_SUBCOMMANDS))
            self.assertEqual(set(table['after/sources']), set(proxytool.SOURCE_SUBCOMMANDS))
            self.assertEqual(set(table['flags/doctor']), set(doctor.parser()._option_string_actions))
            self.assertIn('--admin-token', values)
            self.assertNotIn('--progress-file', table['flags'])
            for shell in ('bash', 'zsh', 'fish', 'powershell'):
                script = self.cli(shell, '--names-stdin', stdin=json.dumps(NAMES))
                self.assertIn('PublicDemo', script)
                self.assertIn('--port-details', script)
                self.assertIn('--check-as-collected', script)
                for marker in ('private-canary', 'eval ', 'Invoke-Expression', '192.0.2.', 'http://', 'https://'):
                    self.assertNotIn(marker, script)

    def test_direct_routes_and_subcommands_match_their_actual_option_parsers(self):
        # The dispatcher uses a literal first-word test for each standalone
        # tool. Keep source inspection here, out of frozen/wheel runtime.
        tree = ast.parse(inspect.getsource(entry.main))
        routes = set()
        for branch in tree.body[0].body:
            if (isinstance(branch, ast.If) and isinstance(branch.test, ast.Compare)
                    and ast.unparse(branch.test.left) == 'argv[:1]'):
                verb, = ast.literal_eval(branch.test.comparators[0])
                routes.add(verb)
        values, table = completion._grammar({})
        self.assertIn('doctor', routes)
        self.assertEqual(set(table['root']), set(table['cli']) | routes | {'gui'})
        tools = {key.split('/')[1] for key in table if key.startswith('flags/')}
        self.assertEqual(tools, routes | {'gui'})

        class Parsed(BaseException):
            pass

        def stop(parser, *args, **kwargs):
            raise Parsed(parser)

        def compare(path, *parsers):
            expected = {flag for parser in parsers for flag in parser._option_string_actions}
            self.assertEqual(set(table['flags/' + path]), expected, path)
            for action in (action for parser in parsers for action in parser._actions):
                if isinstance(action, argparse._SubParsersAction):
                    self.assertEqual(set(table['after/' + path]), set(action.choices), path)
                    for sub, child in action.choices.items():
                        compare(path + '/' + sub, child)
                for flag in action.option_strings:
                    expects_value = flag in values or flag in table.get('operand/' + path, ())
                    self.assertEqual(expects_value, action.nargs != 0, (path, flag))
                    if action.choices:
                        self.assertEqual(set(table[f'value/{path}/{flag}']), set(action.choices), (path, flag))

        # Stop at parsing, even for tools that construct argparse inside
        # main. The --help argument also protects against accidental work.
        with patch.object(argparse.ArgumentParser, 'parse_args', stop), \
                patch.object(argparse.ArgumentParser, 'parse_known_args', stop), \
                patch.object(proxytool.paths, 'default_data', side_effect=AssertionError), \
                patch.object(sqlite3, 'connect', side_effect=AssertionError), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            for verb in sorted(routes):
                with self.subTest(verb=verb):
                    if verb == 'vpn-leaks':  # strict non-argparse stdin and paired-file modes
                        self.assertEqual(entry.main([verb, '--help']), 0)
                        self.assertEqual(set(table['flags/' + verb]), {'--help', '-h', '--before', '--after', '--policy', '--webrtc-before', '--webrtc-after', '--timezone'})
                        self.assertTrue({'--before', '--after', '--policy', '--webrtc-before', '--webrtc-after'} <= set(values))
                        continue
                    with self.assertRaises(Parsed) as captured:
                        entry.main([verb, '--help'])
                    parsers = [captured.exception.args[0]]
                    if verb == 'quick-find':
                        # The dispatcher selects a separate parser for saved plans.
                        with self.assertRaises(Parsed) as resumed:
                            entry.main([verb, '--resume', 'example.plan', '--help'])
                        parsers.append(resumed.exception.args[0])
                        self.assertIn('--resume', parsers[1]._option_string_actions)
                        self.assertIn('--plan', parsers[0]._option_string_actions)
                        with self.assertRaises(Parsed) as batch:
                            entry.main([verb, '--cached-batch', 'filters.json', '--help'])
                        parsers.append(batch.exception.args[0])
                        self.assertIn('--cached-batch', parsers[2]._option_string_actions)
                        self.assertNotIn('--plan', parsers[2]._option_string_actions)
                        with self.assertRaises(Parsed) as inspected:
                            entry.main([verb, '--inspect-plan', 'example.plan', '--help'])
                        parsers.append(inspected.exception.args[0])
                        self.assertEqual(set(parsers[-1]._option_string_actions),
                                         {'-h', '--help', '--data', '--json', '--inspect-plan', '--region-key'})
                    compare(verb, *parsers)

    def test_nested_actions_and_option_scopes(self):
        values, table = completion._grammar({})
        self.assertIn('setup', table['after/dev-clients'])
        self.assertEqual(table['after/dev-clients/setup'], ['apply', 'check', 'plan', 'restore', 'status'])
        self.assertFalse(any('/' in word for words in table.values() for word in words))
        self.assertIn('--revision', table['flags/dev-clients/setup/apply'])
        self.assertNotIn('--revision', table['flags/dev-clients/setup/plan'])
        self.assertNotIn('--text', values)
        self.assertIn('--text', table['operand/'])
        self.assertNotIn('--text', table.get('operand/provider-cost', ()))

    def test_subparser_name_cannot_inject_another_level(self):
        parser = argparse.ArgumentParser()
        parser.add_subparsers().add_parser('setup/plan')
        with patch('proxy_workbench.integrations.dev.clients._parser', return_value=parser):
            self.cli('bash', expected=2)

    def test_registered_entry_and_module_generate_identical_scripts(self):
        with patch.object(proxytool.paths, 'default_data', side_effect=AssertionError):
            for shell in ('bash', 'zsh', 'fish', 'powershell'):
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(entry.main(['completion', shell]), 0)
                self.assertEqual(out.getvalue(), self.cli(shell))
                for marker in ('@TOOLS@', '@NESTED@', '@VALUES@', '@TABLE@'):
                    self.assertNotIn(marker, out.getvalue())

    def test_regular_parser_keeps_its_existing_defaults(self):
        with patch.object(proxytool.paths, 'default_data', return_value=self.home), \
                patch.dict(os.environ, PROXY_WORKBENCH_API_TOKEN='test-only'):
            parser = proxytool.parser()
            self.assertEqual(parser.get_default('api_token'), 'test-only')
            self.assertEqual(parser.get_default('data'), self.home)

    def test_unsafe_input_is_refused_without_echo_or_partial_script(self):
        bad = ['$(touch marker)', 'x;touch marker', 'bad\nname', "a'b", 'a*', 'a[1]', 'a b', '-x',
               'pwk_sample', 'pwg_sample', 'grt_sample', 'secret-canary', 'http://user:pass@192.0.2.1:8080', '192.0.2.1', 'B'*33]
        for name in bad:
            with self.subTest(value=name):
                error = self.cli('bash', '--names-stdin', stdin=json.dumps(dict(pools=['Good', name])), expected=2)
                self.assertNotIn(name, error)
        for data in ('{', '[]', '{"unknown": []}', '{"profiles": "abc"}', '{"pools":[],"pools":[]}',
                     ' ' * (64 * 1024) + '{}'):
            self.cli('zsh', '--names-stdin', stdin=data, expected=2)
        self.assertNotIn('private-canary', self.cli('private-canary', expected=2))

    def shell(self, args, stdin, *, timeout=10):
        result = subprocess.run(args, cwd=self.home, env=self.env, input=stdin,
                                timeout=timeout, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertFalse((self.home / 'marker').exists())
        return result.stdout.splitlines()

    def check_shell(self, shell):
        path = shutil.which(shell)
        if not path:
            self.skipTest(f'{shell} unavailable')
        if shell == 'bash':
            args = [path, '--noprofile', '--norc']
            setup = "COMP_WORDBREAKS=' ='\n"
            invoke = r"""
    COMP_WORDS=(proxy-workbench "$@")
    COMP_CWORD=$#
    _proxy_workbench_complete
    for hit in "${COMPREPLY[@]}"; do printf '%s\n' "$hit"; done
"""
        else:
            args = [path, '-f']
            setup = "autoload -Uz compinit\ncompinit -i -D\ncompadd() { shift; printf '%s\\n' \"$@\"; }\n"
            invoke = r"""
    words=(proxy-workbench "$@")
    CURRENT=$(($# + 1))
    _proxy_workbench_complete
"""
        commands = r"""
show dev-clients set
show dev-clients setup pl
show dev-clients setup apply --confirm --rev
show dev-clients setup plan --rev
show dev-clients setup plan --project apply --tool do
show dev-clients setup check --scope us
show dev-clients setup status --sco
show dev-clients setup restore --rec
show dev-clients setup -- ap
show dev-clients setup apply --revision ''
show provider-cost --text --out
show source redact --text ''
show --text pool sources comp
show quick-find --res
show quick-find --resume ''
show vpn-rea
show vpn --sta
show vpn --archive local.tar --sta
show orphans --archive --off
show vpn --workers
show vpn --protocol so
show vpn-grants --data 'a b' jou
show vpn-grants revoke ''
show vpn-policy dry-run host --ex
show group-plan apply file --con
show group-plan export --con
show group-plan export --group Wo
show group-plan export --tag Loc
show integrity rule --status 200 --newlines cr
show integrity report --sample-encoding gz
show export-events --status --lim
show network-lab --profile rec
show group-plan check file --str
show domain-blocklist compile one two --str
show domain-blocklist inspect --format ad
show home-metrics --format pr
show vpn-conflicts report --format mac
show explain-check report --lang r
show offline-kit install --ki
show profile-gallery export --mai
show profile-gallery export --name Fa
show source-assessment --profile Sl
show corporate-check --proxy ''
show research-report --bef
show completion pow
show doc
show doctor --port-d
show doctor --explain E_DATA_WR
show --data 'pool' sources comp
show pool status Eu
show pool --name Te
show profile show Fa
show run --collection Pu
show run --protocol so
show run --protocol = so
show run --protocol=ht
COMP_WORDBREAKS=' '
show run --format=j
show run --check-as-c
show run --progress-f
show run --api-token ''
show run --url ''
show run -- '*'
show run '$(touch marker)'
show --data '`touch marker`' do
show run '*'
show run '['
"""
        source = setup + self.cli(shell, '--names-stdin', stdin=json.dumps(NAMES)) + 'show() {\n' + invoke + '}\n'
        assignment = ['http', 'https'] if shell == 'bash' else ['--protocol=http', '--protocol=https']
        self.assertEqual(self.shell(args, source + commands), [
            'setup', 'plan', '--revision', 'docker', 'user', '--scope', '--recover', '--output', 'compare', '--resume',
            'vpn-readiness', '--status', '--status', '--offline-copy', 'journal', '--help', '-h', '--exit-id', '--confirm', 'Workgroup', 'LocalTag',
            'crlf', 'gzip', '--limit', 'recover-after-failures', '--strict', '--strict',
            'adblock', 'prometheus', 'macos-netstat', 'ru', '--kit', '--maintainer', 'Fast', 'Slow', '--before',
            'powershell', 'doctor', '--port-details', 'E_DATA_WRITE', 'compare', 'Europe', 'Test-2', 'Fast', 'PublicDemo',
            'socks4', 'socks5', 'socks4', 'socks5', *assignment, '--format=json', '--check-as-collected',
            'doctor'])

    def test_bash_completion(self):
        self.check_shell('bash')

    def test_zsh_completion(self):
        self.check_shell('zsh')

    @unittest.skipUnless(shutil.which('fish'), 'Fish unavailable')
    def test_fish_completion(self):
        source = self.cli('fish', '--names-stdin', stdin=json.dumps(NAMES)) + """
complete -C 'proxy-workbench dev-clients set'
complete -C 'proxy-workbench dev-clients setup pl'
complete -C 'proxy-workbench dev-clients setup apply --confirm --rev'
complete -C 'proxy-workbench dev-clients setup plan --project apply --tool do'
complete -C 'proxy-workbench dev-clients setup check --scope us'
complete -C 'proxy-workbench dev-clients setup status --sco'
complete -C 'proxy-workbench dev-clients setup restore --rec'
complete -C 'proxy-workbench provider-cost --text --out'
complete -C 'proxy-workbench quick-find --res'
complete -C 'proxy-workbench doctor --port-d'
complete -C 'proxy-workbench group-plan apply file --con'
complete -C 'proxy-workbench home-metrics --format pr'
complete -C 'proxy-workbench group-plan export --group Wo'
complete -C 'proxy-workbench group-plan export --tag Loc'
"""
        results = self.shell([shutil.which('fish'), '--no-config'], source)
        for expected in ('setup', 'plan', '--revision', 'docker', 'user', '--scope', '--recover', '--output', '--resume',
                         '--port-details', '--confirm', 'prometheus', 'Workgroup', 'LocalTag'):
            self.assertIn(expected, results)

    @unittest.skipUnless(shutil.which('pwsh'), 'PowerShell unavailable')
    def test_powershell_completion(self):
        source = self.cli('powershell', '--names-stdin', stdin=json.dumps(NAMES)) + """
foreach ($line in 'proxy-workbench dev-clients set', 'proxy-workbench dev-clients setup pl',
                 'proxy-workbench dev-clients setup apply --confirm --rev',
                 'proxy-workbench dev-clients setup plan --project apply --tool do',
                 'proxy-workbench dev-clients setup check --scope us',
                 'proxy-workbench dev-clients setup status --sco', 'proxy-workbench dev-clients setup restore --rec',
                 'proxy-workbench provider-cost --text --out', 'proxy-workbench quick-find --res',
                 'proxy-workbench doctor --port-d', 'proxy-workbench group-plan apply file --con',
                 'proxy-workbench home-metrics --format pr', 'proxy-workbench group-plan export --group Wo',
                 'proxy-workbench group-plan export --tag Loc') {
    (TabExpansion2 $line $line.Length).CompletionMatches.CompletionText
}
"""
        script = self.home / 'completion.ps1'
        script.write_text(source)
        # Starting .NET with a fresh HOME can take over ten seconds when
        # tests and packaged builds run in parallel. Keep the actual completion
        # results subject to the same assertions as the other shells.
        results = self.shell([shutil.which('pwsh'), '-NoProfile', '-NonInteractive', '-File', str(script)],
                             '', timeout=40)
        for expected in ('setup', 'plan', '--revision', 'docker', 'user', '--scope', '--recover', '--output', '--resume',
                         '--port-details', '--confirm', 'prometheus', 'Workgroup', 'LocalTag'):
            self.assertIn(expected, results)
