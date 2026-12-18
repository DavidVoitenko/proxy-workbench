"""N33. Opt-in Compose acceptance in a disposable Linux VM with only loopback."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
DATA = '/app/data/workspace'
PROBE = ROOT / 'packaging/verify_workspace_docker.py'


@unittest.skipUnless(sys.platform == 'linux' and os.environ.get('PWB_DISPOSABLE_DOCKER') == '1',
                     'requires an explicitly selected disposable offline Linux VM')
class WorkspaceDocker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if [name for _, name in socket.if_nameindex()] != ['lo']:
            raise RuntimeError('requires loopback only')
        cls.home = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.blank = cls.home / 'blank.env'
        cls.blank.touch()
        cls.image = 'workspace-test-' + secrets.token_hex(8) + ':local'
        cls.env = dict(PATH=os.environ['PATH'], HOME=str(cls.home), DOCKER_CONFIG=str(cls.home),
                       DOCKER_HOST='unix:///var/run/docker.sock')
        if os.environ.get('DOCKER_BUILDKIT') == '0':
            cls.env['DOCKER_BUILDKIT'] = '0'
        subprocess.run(['docker', 'build', '--network=none', '--pull=false', '-t', cls.image, '.'],
                       cwd=ROOT, env=cls.env, timeout=180, check=True)
        cls.override = cls.home / 'offline.yml'
        cls.override.write_text('services:\n' + ''.join(
            f'  {role}:\n    image: {cls.image}\n' +
            ('    network_mode: none\n    ports: !reset []\n' if role.startswith('api') else '')
            for role in ('workspace', 'workspace-yaml', 'api', 'api-yaml')), encoding='utf-8')

    def test_json(self):
        self.exercise('json')

    def test_yaml(self):
        self.exercise('yaml')

    def exercise(self, fmt):
        yaml = fmt == 'yaml'
        setup, api = ('workspace-yaml', 'api-yaml') if yaml else ('workspace', 'api')
        project = 'workspace-' + fmt + '-' + secrets.token_hex(8)
        token = secrets.token_hex(24)
        env = dict(self.env, PROXY_WORKBENCH_API_TOKEN=token)
        if yaml:
            plan = self.home / 'plan.yaml'
            plan.write_bytes((ROOT / 'examples/workspace-plan.yaml').read_bytes() +
                             b'\nruntime:\n  api_token_env: PROXY_WORKBENCH_API_TOKEN\n')
            env['PW_WORKSPACE_YAML_FILE'] = str(plan)

        def compose(*args, expected=0, script=None):
            result = subprocess.run(
                ['docker', 'compose', '--progress', 'plain', '--env-file', str(self.blank), '-p', project,
                 '-f', 'compose.workspace.yml', '-f', str(self.override), *args],
                cwd=ROOT, env=env, input=script, capture_output=True, text=True, timeout=65)
            if token in result.stdout + result.stderr:
                self.fail('API token exposed in command output')
            self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
            if expected and not result.stdout.strip():
                # Compose progress and the CLI's single-line refusal share stderr.
                for line in result.stderr.splitlines():
                    if line.startswith('{'):
                        return line
                self.fail(result.stderr)
            return result.stdout.strip()

        run = ('run', '--rm', '-T', '--no-deps', '--pull', 'never')

        def cli(*args, expected=0):
            return json.loads(compose(*run, setup, *args, expected=expected))

        flags = ('--yaml',) if yaml else ()
        args = (*flags, '--data', DATA, '/app/plan.' + fmt)
        preview = cli()
        self.assertEqual(preview['status'], 'create')
        confirm = ('--confirm', preview['plan_id'])
        approval = ('--approve-policy', preview['policy_id'])
        self.assertEqual(cli('apply', *args, *confirm, expected=2)['error'], 'policy_confirmation_required')
        created = cli('apply', *args, *confirm, *approval)
        self.assertEqual(created['status'], 'created')
        self.assertEqual(cli('apply', *args, *confirm, *approval, expected=2)['error'], 'stale_plan')
        again = cli()
        self.assertEqual(again['status'], 'noop')
        self.assertFalse(again['will_write'])
        repeat = cli('apply', *args, '--confirm', again['plan_id'])
        self.assertEqual(repeat['status'], 'noop')
        self.assertFalse(repeat['applied'])
        self.assertEqual(repeat['files'], again['files'])
        self.assertEqual(cli(), again)
        print(f'{fmt} create, separate policy approval, stale ID refusal and noop OK', flush=True)

        script = PROBE.read_text(encoding='utf-8')
        compose('--profile', api, 'up', '-d', '--no-build', '--pull', 'never', '--wait',
                '--wait-timeout', '50', api)
        try:
            live = json.loads(compose('exec', '-T', api, 'python', '-', 'api', script=script))
            refs = created['profile_refs']
            self.assertEqual({p['id']: (p['desired'], p['profile_id'], p['profile_revision'])
                              for p in live['pools']},
                             {p['id']: (p['desired'], refs[p['profile']]['profile_id'],
                                        refs[p['profile']]['profile_revision']) for p in preview['sections']['pools']})
            schedule, = live['schedules']
            self.assertEqual((schedule['id'], schedule['pool_id']), ('refill-eu-basic', 'eu-basic'))
            self.assertFalse(schedule['enabled'])
            compose('logs', api)
            print(f'{fmt} healthy {api}, /status, /v1/pools and /v1/schedules OK', flush=True)
        finally:
            compose('--profile', api, 'down')

        portable = '/app/data/portable.' + fmt
        export = ('export', *flags, '--data', DATA, '--output', portable)
        review = cli(*export)
        self.assertFalse(review['written'])
        write = (*export, '--confirm', review['export_id'])
        self.assertTrue(cli(*write)['written'])
        self.assertEqual(cli(*write, expected=2)['error'], 'target_conflict')
        self.assertEqual(cli('plan', *flags, '--data', DATA, portable, expected=2)['status'], 'conflict')
        self.assertEqual(cli('apply', *flags, '--data', DATA, portable,
                             *confirm, *approval, expected=2)['error'], 'target_conflict')
        new = (*flags, '--data', '/app/data/restored', portable)
        restore = cli('plan', *new)
        for key in ('sources', 'pools', 'schedules', 'groups'):
            self.assertEqual(restore['sections'][key], preview['sections'][key])
        for key in ('id', 'digest', 'is_default'):
            self.assertCountEqual([row[key] for row in restore['sections']['profiles']],
                                  [row[key] for row in preview['sections']['profiles']])
        result = cli('apply', *new, '--confirm', restore['plan_id'], '--approve-policy', restore['policy_id'])
        self.assertEqual(result['status'], 'created')
        check = compose(*run, '--entrypoint', 'python', setup, '-', fmt, script=script)
        self.assertEqual(json.loads(check)['restored_keys'], 0)
        print(f'{fmt} workspace complete, export, overwrite refusal and key-free restore OK', flush=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
