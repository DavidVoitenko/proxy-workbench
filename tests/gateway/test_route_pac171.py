"""Client PAC review and export on synthetic loopback groups only."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.network.corporate import pac as corporate_pac
from proxy_workbench.gateway import server as gateway, group_ports
from proxy_workbench.base import route_policy
from tests.support.gateway_support import write_export
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_ports import free_port


class ClientPAC(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.root / 'routes.json'
        self.out = self.root / 'client.pac'
        self.args = ['to-pac', str(self.source)]
        self.enterContext(patch.object(gateway.Pool, 'reserve', side_effect=AssertionError('unexpected relay')))

    def tearDown(self):
        self.guard.collect_children()
        self.assertEqual(self.guard, [])

    def rules(self, *rows):
        self.source.write_text(json.dumps(dict(schema=1, rules=list(rows))), encoding='utf-8')

    def group(self, name='Synthetic group', *, denied=False):
        if not hasattr(self, 'manager'):
            write_export(self.root, ['http://192.0.2.1:8080'])
            self.manager = group_ports.GroupPorts(self.root)
            self.addCleanup(self.manager.close)
            self.args.extend(['--data', str(self.root)])
        port = free_port()
        key = self.manager.action(dict(action='save', name=name, port=port))['groups'][-1]['id']
        if denied:
            self.manager.action(dict(action='policy-set', id=key, policy=dict(schema=1, rules=[])))
        self.manager.action(dict(action='start', id=key))
        self.args.extend(['--approved-group', f'{key}:{port}'])
        return key, port

    def cli(self, target='docs.example.test', *, extra=(), error=None, child=False):
        args = [*self.args, '--target', target, *extra]
        if child:
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'route-policy', *args],
                                  cwd=Path(__file__).resolve().parents[2], capture_output=True,
                                  text=True, timeout=15, check=False)
            rc, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
        else:
            with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
                rc = route_policy.main(args)
            stdout, stderr = out.getvalue(), err.getvalue()
        self.assertEqual(rc, 2 if error else 0, stderr)
        self.assertEqual(stdout if error else stderr, '')
        if error:
            self.assertEqual(json.loads(stderr), dict(error=error))
            return
        return json.loads(stdout)

    def save(self, review):
        return ['--out', str(self.out), '--confirm', review['confirm']]

    def test_cli_preview_export_and_static_pac_match_in_order(self):
        first, one = self.group(denied=True)
        second, two = self.group('Second pool')
        before = self.manager.path.read_bytes()
        self.rules(dict(match='private.example.test', action='block'),
                   dict(match='own.example.test', action='direct'),
                   dict(match='docs.example.test', action='group', group=first),
                   dict(match='*.example.test', action='group', group=second))
        self.args.extend(['--approved-direct', 'own.example.test'])
        review = self.cli('https://DOCS.example.test./hidden', child=True)
        self.assertFalse(review['saved'] or self.out.exists())
        self.assertEqual(review['decision'], dict(action='group', group=first, port=one, rule=3,
                                                   reason='matched', group_policy=dict(
                                                       action='block', rule=None, reason='default_block')))
        self.assertEqual(self.cli(extra=self.save(review), child=True), dict(review, saved=True))
        self.assertEqual(self.manager.path.read_bytes(), before)
        body = self.out.read_text(encoding='ascii')
        self.assertEqual(hashlib.sha256(self.out.read_bytes()).hexdigest(), review['pac_sha256'])
        if os.name == 'posix':
            self.assertEqual(self.out.stat().st_mode & 0o777, 0o600)
        for marker in ('hidden', 'Synthetic group', '192.0.2.1', 'Second pool', 'dnsResolve', '; DIRECT'):
            self.assertNotIn(marker, body + json.dumps(review))
        self.assertNotIn(first, body)
        self.assertEqual(body.count('DIRECT'), 1)
        program, digest = corporate_pac._load_program(self.out, review['pac_sha256'], require_pin=True)
        deny = 'PROXY 127.0.0.1:9'
        for host, rule, action, directive in (
                ('private.example.test', 1, 'block', deny),
                ('own.example.test.', 2, 'direct', 'DIRECT'),
                ('docs.example.test', 3, 'group', f'PROXY 127.0.0.1:{one}'),
                ('a.b.example.test.', 4, 'group', f'PROXY 127.0.0.1:{two}'),
                ('example.test', None, 'block', deny),
                ('notexample.test', None, 'block', deny),
                ('192.0.2.1', None, 'block', deny)):
            with self.subTest(host=host):
                result = self.cli(host)['decision']
                self.assertEqual((result['rule'], result['action']), (rule, action))
                self.assertEqual(corporate_pac._evaluate(program, '', host, digest)[0], directive)
        self.assertEqual(corporate_pac._evaluate(program, '', 'Private.example.test', digest)[0], deny)
        self.cli(extra=self.save(review), error='output_exists')
        self.assertEqual(self.out.read_text(encoding='ascii'), body)

    def test_group_port_and_listener_must_agree_at_both_steps(self):
        key, port = self.group()
        self.rules(dict(match='docs.example.test', action='group', group=key))
        review = self.cli()
        self.args[-1] = f'{key}:{free_port()}'
        with patch('http.client.HTTPConnection', side_effect=AssertionError('unapproved port')):
            self.cli(error='group_port_mismatch')
        self.args[-1] = f'{key}:{port}'
        self.manager.action(dict(action='stop', id=key))
        self.cli(extra=self.save(review), error='group_not_running_or_mismatch')
        self.manager.action(dict(action='save', id=key, name='New settings'))
        self.manager.action(dict(action='start', id=key))
        self.cli(extra=self.save(review), error='confirmation_mismatch')
        # A listener on the saved port with a different pool binding cannot stand in.
        pool = self.manager._listeners[key].gateway.pool
        with patch.object(pool, 'default_binding', gateway.Binding(pool_id='foreign')):
            self.cli(error='group_not_running_or_mismatch')
        self.assertFalse(self.out.exists())

    def test_no_implicit_direct_and_no_unapproved_ports(self):
        self.rules()
        with patch('http.client.HTTPConnection', side_effect=AssertionError('unexpected network')):
            plan = self.cli()
            self.assertEqual(plan['decision'], dict(action='block', reason='default_block', rule=None))
            self.cli(extra=self.save(plan))
            self.assertNotIn('DIRECT', self.out.read_text(encoding='ascii'))
            self.rules(dict(match='one.example', action='direct'))
            self.cli(error='direct_approval_required')
            self.cli(extra=['--approved-direct', 'other.example'], error='direct_approval_required')
            self.rules(dict(match='two.example', action='group', group='a'*16))
            self.cli(error='group_approval_required')
            for invalid in ('http://user:secret@example.test', 'a'*16 + ':9', 'a'*16 + ':65536'):
                self.cli(extra=['--approved-group', invalid], error='invalid_group_approval')

    def test_reject_unsafe_json_even_in_an_unreachable_rule(self):
        for row in (None, {}, dict(action='DIRECT', match='own.test'),
                    dict(action='direct', match='*.own.test'),
                    dict(action='direct', match='mail.google.com'),
                    dict(action='direct', match='metadata.goog'),
                    dict(action='direct', match='localhost'),
                    dict(action='direct', match='127.0.0.1'),
                    dict(action='direct', match='a.local'),
                    dict(action='block', match='bad.test"; return "DIRECT'),
                    dict(action='group', group='a'*16, match='*.google.com'),
                    dict(action='group', group='a'*16, match='a.test', port=9000),
                    dict(action='group', group='https://user:secret@remote.test', match='a.test')):
            with self.subTest(row=row):
                self.rules(dict(action='block', match='*.own.test'), row)
                self.cli(error='invalid_client_policy')
        for raw in ('function FindProxyForURL(){return "DIRECT";}',
                    '{"schema":1,"rules":[],"rules":[]}', '{"schema":true,"rules":[]}'):
            self.source.write_text(raw, encoding='utf-8')
            self.cli(error='invalid_client_policy')
        self.rules()
        self.cli('https://user:secret@target.test/', error='invalid_target', child=True)
        self.assertFalse(self.out.exists())

    def test_offline_review_pins_exact_json_and_refuses_links(self):
        self.rules(dict(match='own.example', action='direct'))
        self.args.extend(['--approved-direct', 'own.example'])
        review = self.cli('own.example')
        self.cli(extra=['--out', str(self.out)], error='output_and_confirmation_required')
        self.source.write_bytes(self.source.read_bytes() + b' ')
        self.cli(extra=self.save(review), error='confirmation_mismatch')
        self.assertFalse(self.out.exists())
        if os.name == 'posix':
            self.out.symlink_to(self.source)
            self.cli(extra=self.save(self.cli()), error='output_exists')
            self.assertTrue(self.out.is_symlink())
