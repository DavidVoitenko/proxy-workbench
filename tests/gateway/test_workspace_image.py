"""Exercise the headless image's declared runtime tree, without running Docker."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import module_tree
from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[2]


def context_filter():
    """Apply .dockerignore as the builder does: the last matching line decides."""
    rules = []
    for line in (ROOT / '.dockerignore').read_text().splitlines():
        if line and not line.startswith('#'):
            pattern = re.escape(line.removeprefix('!').rstrip('/'))
            pattern = pattern.replace(r'\*\*', '.*').replace(r'\*', '[^/]*')
            rules.append((re.compile(pattern), line.startswith('!')))

    def admitted(path):
        name = path.relative_to(ROOT)
        names = [name.as_posix(), *(parent.as_posix() for parent in name.parents[:-1])]
        result = True
        for pattern, keep in rules:
            if any(pattern.fullmatch(item) for item in names):
                result = keep
        return result
    return admitted


class WorkspaceImage(unittest.TestCase):
    def test_every_copied_file_reaches_the_builder(self):
        admitted = context_filter()
        for line in (ROOT / 'Dockerfile').read_text().splitlines():
            if line.startswith('COPY ') and '--from' not in line:
                for pattern in line.split()[1:-1]:
                    found = [path for path in ROOT.glob(pattern.rstrip('/')) if path.is_dir() or admitted(path)]
                    self.assertTrue(found, pattern)

    def test_bundled_gallery_and_new_workspace_without_source_checkout(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        app, data = home / 'app', home / 'data'
        app.mkdir()
        data.mkdir()
        instructions = (ROOT / 'Dockerfile').read_text().splitlines()
        admitted = context_filter()
        for line in instructions:
            if not line.startswith('COPY '):
                continue
            *patterns, dest = line.split()[1:]
            folder = app / dest
            folder.mkdir(parents=True, exist_ok=True)
            for pattern in patterns:
                for source in ROOT.glob(pattern):
                    base = source if source.is_dir() else source.parent
                    for path in source.rglob('*') if source.is_dir() else [source]:
                        if path.is_file() and admitted(path):
                            target = folder / path.relative_to(base)
                            target.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copyfile(path, target)
        self.assertFalse((app / 'examples').exists())
        self.assertFalse((app / 'pyproject.toml').exists())
        self.assertTrue((app / 'proxy_workbench/gallery/service-basic.json').is_file())
        spec = app / 'plan.json'
        shutil.copyfile(ROOT / 'examples/workspace-plan.json', spec)
        location = str(data / 'workspace')
        env = dict(os.environ, HOME=str(home), PROXY_WORKBENCH_DATA=location)
        env.pop('PROXY_WORKBENCH_API_TOKEN', None)
        env.pop('PROXY_WORKBENCH_GATEWAY_TOKEN', None)

        def run(*args):
            reply = subprocess.run([sys.executable, '-B', '-m', *args], cwd=app, env=env,
                                   capture_output=True, timeout=30, stdin=subprocess.DEVNULL)
            self.assertEqual(reply.returncode, 0, reply.stderr[:500])
            return reply.stdout

        resolved = subprocess.check_output(
            [sys.executable, '-B', '-c', 'from pathlib import Path; import proxy_workbench as p; '
             'print(Path(p.__file__).resolve().parent == Path.cwd() / "proxy_workbench")'],
            cwd=app, env=env, timeout=10)
        self.assertEqual(resolved.strip(), b'True')
        check = json.loads(run('proxy_workbench', 'workspace-plan', 'check', '--strict', str(spec)))
        self.assertTrue(check['ok'])
        plan = json.loads(run('proxy_workbench', 'workspace-plan', 'plan', '--data', location, str(spec)))
        self.assertFalse(Path(location).exists())
        result = json.loads(run('proxy_workbench', 'workspace-plan', 'apply', '--data', location, str(spec),
                                '--confirm', plan['plan_id'], '--approve-policy', plan['policy_id']))
        self.assertEqual(result['status'], 'created')
        run('proxy_workbench.gateway.container_health', 'check')
        # The release runs both of these in the finished image before it is pushed.
        run('proxy_workbench', '--version')
        with patch.dict(env, PROXY_WORKBENCH_API_TOKEN='fixture-api', PROXY_WORKBENCH_GATEWAY_TOKEN='fixture-gateway'):
            run('proxy_workbench.gateway.container_health', 'preflight')
        self.assertFalse((app / 'proxy_workbench/ui').exists())
        self.assertFalse(list(app.rglob('__pycache__')))
        self.assertEqual(list(module_tree.modules(app / 'proxy_workbench')),
                         list(module_tree.modules(ROOT / 'proxy_workbench')))
        packed = {path.relative_to(app).as_posix() for path in (app / 'proxy_workbench/unblock').rglob('*.json')}
        self.assertEqual(packed, {path.relative_to(ROOT).as_posix() for path in (ROOT / 'proxy_workbench/unblock').rglob('*.json')})

        yaml_spec = app / 'plan.yaml'
        shutil.copyfile(ROOT / 'examples/workspace-plan.yaml', yaml_spec)
        yaml_location = str(data / 'from-yaml')
        cli = ('proxy_workbench', 'workspace-plan')
        inspected = json.loads(run(*cli, 'check', '--yaml', '--strict', str(yaml_spec)))
        self.assertTrue(inspected['ok'])
        args = ('--yaml', '--data', yaml_location, str(yaml_spec))
        prospect = json.loads(run(*cli, 'plan', *args))
        reference = json.loads(run(*cli, 'plan', '--data', yaml_location, str(spec)))
        # A confirmation binds the original bytes, not just the normalized
        # settings. JSON and YAML must not reuse one another's approval.
        self.assertEqual(prospect['normalized_sha256'], reference['normalized_sha256'])
        self.assertNotEqual(prospect['source_sha256'], reference['source_sha256'])
        self.assertNotEqual(prospect['plan_id'], reference['plan_id'])
        self.assertNotEqual(prospect['policy_id'], reference['policy_id'])
        self.assertFalse(Path(yaml_location).exists())
        created = json.loads(run(*cli, 'apply', *args, '--confirm', prospect['plan_id'],
                                 '--approve-policy', prospect['policy_id']))
        self.assertEqual(created['status'], 'created')
        env['PROXY_WORKBENCH_DATA'] = yaml_location
        run('proxy_workbench.gateway.container_health', 'check')
