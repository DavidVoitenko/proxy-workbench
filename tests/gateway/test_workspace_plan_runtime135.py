"""API credentials are resolved only at service startup. Never bind a socket."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.web.api import server as api
from proxy_workbench.gateway import container_health
from proxy_workbench.proxies.checks import engine as proxytool


BASE = 'schema: 1\nsources:\n  set: quick\n'
DECLARATION = BASE + 'runtime:\n  api_token_env: PROXY_WORKBENCH_API_TOKEN\n'
MARKER = 'synthetic-only-runtime-135'


class WorkspaceRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.home / 'plan.yaml'
        self.data = self.home / 'workspace'
        self.source.write_text(DECLARATION, encoding='utf-8')
        self.enterContext(patch.dict(os.environ, {'HOME': str(self.home)}, clear=True))

    def cli(self, command, *args, expected=0):
        stream = io.StringIO()
        argv = ['workspace-plan', command, '--yaml']
        if command != 'check':
            argv += ['--data', str(self.data)]
        with redirect_stdout(stream), redirect_stderr(stream):
            code = __main__.main([*argv, *args, str(self.source)])
        self.assertNotIn(MARKER, stream.getvalue())
        self.assertEqual(code, expected, stream.getvalue())
        return json.loads(stream.getvalue())

    def test_only_service_uses_environment_and_rotation_does_not_change_approval(self):
        no_env = self.cli('plan')
        self.assertEqual(no_env['sections']['runtime'], {'api_token_env': container_health.API_TOKEN})
        os.environ[container_health.API_TOKEN] = MARKER
        self.assertEqual(self.cli('plan'), no_env)
        self.assertTrue(self.cli('check')['ok'])
        self.cli('apply', '--confirm', no_env['plan_id'])
        before = {p: p.read_bytes() for p in self.data.iterdir() if p.is_file()}
        self.assertTrue(all(MARKER.encode() not in content for content in before.values()))
        del os.environ[container_health.API_TOKEN]
        self.assertEqual(self.cli('check-runtime', expected=2)['error'], 'runtime_variable_missing')
        for bad in ('', ' ' + MARKER, MARKER + '\n', MARKER + 'é'):
            os.environ[container_health.API_TOKEN] = bad
            self.cli('check-runtime', expected=2)
        for token in (MARKER, MARKER + '-rotated'):
            os.environ[container_health.API_TOKEN] = token
            self.assertEqual(self.cli('check-runtime'), {'ok': True})
            # The Compose command uses serve's environment default. Replace
            # only the actual network boundary, before any server is created.
            args = proxytool.parser().parse_intermixed_args(
                ['serve', '--data', str(self.data), '--host', '0.0.0.0'])
            log = io.StringIO()
            with patch.object(api, 'make_api_server') as make, redirect_stdout(log), redirect_stderr(log):
                make.return_value.server_port = 8765
                self.assertEqual(proxytool.serve(args), 0)
                self.assertEqual(make.call_args.args[3], token)
            self.assertNotIn(MARKER, log.getvalue())
        self.assertEqual({p: p.read_bytes() for p in self.data.iterdir() if p.is_file()}, before)

    def test_changed_or_absent_declaration_does_not_authorize_startup(self):
        original = self.cli('plan')
        self.cli('apply', '--confirm', original['plan_id'])
        os.environ[container_health.API_TOKEN] = MARKER
        self.source.write_text(DECLARATION + '# changed\n', encoding='utf-8')
        self.assertEqual(self.cli('check-runtime', expected=2)['error'], 'runtime_plan_mismatch')
        self.source.write_text(BASE, encoding='utf-8')
        self.assertNotEqual(self.cli('check')['normalized_sha256'], original['normalized_sha256'])
        self.assertEqual(self.cli('check-runtime', expected=2)['error'], 'runtime_reference_required')

    def test_no_literals_interpolation_arbitrary_names_or_extra_fields(self):
        for value in (MARKER, 'PATH', 'PROXY_WORKBENCH_GATEWAY_TOKEN', 'null', '{}',
                      '"${PROXY_WORKBENCH_API_TOKEN}"', 'PROXY_WORKBENCH_API_TOKEN\n  token: ' + MARKER,
                      'PROXY_WORKBENCH_API_TOKEN\n  api_token_env: PATH'):
            self.source.write_text(BASE + 'runtime:\n  api_token_env: ' + value + '\n', encoding='utf-8')
            self.assertFalse(self.cli('check', expected=1)['ok'])
            self.cli('plan', expected=2)
        self.assertFalse(self.data.exists())

    def test_compose_uses_the_same_declaration_and_never_puts_token_in_argv(self):
        compose = (Path(__file__).resolve().parents[2] / 'compose.workspace.yml').read_text(encoding='utf-8')
        service = compose.split('  api-yaml:\n', 1)[1].split('\nvolumes:', 1)[0]
        self.assertIn('volumes: *yaml-volumes', service)
        self.assertIn('PROXY_WORKBENCH_API_TOKEN:\n', service)
        commands = service.split('command:', 1)[1]
        self.assertLess(commands.index('check-runtime --yaml --data /app/data/workspace /app/plan.yaml'),
                        commands.index('exec python -m proxy_workbench serve'))
        self.assertNotIn('--api-token', commands)
        self.assertNotIn('PROXY_WORKBENCH_API_TOKEN', commands)
