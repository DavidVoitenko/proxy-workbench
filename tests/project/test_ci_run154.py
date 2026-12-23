"""One real command with a synthetic listener. No network or stored passwords."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.desktop import host as desktop
from proxy_workbench.gateway import server as gateway, group_ports
from tests.support.offline_guard import offline_network
from tests.project.test_ci_allow149 import BASE, DENIED, EXACT, HOST, OTHER
from tests.gateway.test_group_metrics import config, group


class CiRunTests(unittest.TestCase):
    def test_scoped_run_then_undo_preserves_usage(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        path = data / group_ports.CONFIG
        first = group('settled', 8171, route_policy=BASE, limit_bytes=8000, used_bytes=700)
        second = group('held', 8172)
        path.write_text(json.dumps(config(first, second)))
        target = ['--data', str(data), '--group', first['id']]
        log = data / 'usage.json'
        log.write_text(json.dumps([dict(host=name, transport='connect') for name in (HOST, OTHER)]))
        query = ['--input', str(log), '--allow', HOST, '--allow', OTHER]
        self.enterContext(patch.dict(os.environ, NO_PROXY='*', ALL_PROXY='invalid', PROXY_WORKBENCH_GATEWAY_TOKEN='old'))
        self.enterContext(patch.object(group_ports._GroupPool, 'refresh', return_value=1))
        self.enterContext(patch.object(gateway, 'new_gateway_token', return_value='fixture-only'))

        async def charge(budget):
            self.assertEqual(budget.remaining_bytes, 42)
            with_transfer = budget.attach()
            with_transfer.write(BytesIO(), b'abc')
            with_transfer.close()

        listener = Mock(lan=False, listen_host=group_ports.HOST, port=8171, token='fixture-only')
        listener.thread.is_alive.side_effect = lambda: not listener.close.called

        def start(folder, **opts):
            self.assertEqual((folder, opts['host'], opts['port'], opts['lan']), (data, '127.0.0.1', 8171, False))
            self.assertEqual((opts['token'], opts['max_session']), ('fixture-only', 10))
            listener.close.reset_mock()
            pool = listener.gateway.pool = opts['pool_factory']()
            self.assertEqual(pool.route_policy.document(), EXACT)
            self.assertFalse(pool.route_policy.allows(OTHER, 443))
            self.assertEqual(json.loads(path.read_bytes())['reserved'], [first['id']])
            asyncio.run(charge(opts['traffic_budget']))
            return listener

        background = self.enterContext(patch.object(gateway, 'Background', side_effect=start))

        def cli(action, *args, status=0, error=None):
            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = __main__.main(['allowlist-from-usage', action, *target, *args])
            self.assertEqual(result, status, stderr.getvalue())
            self.assertEqual(stderr.getvalue().strip(), json.dumps(dict(error=error), separators=(',', ':')) if error else '')
            if action == 'run':
                self.assertEqual(stdout.getvalue(), '')
            else:
                return json.loads(stdout.getvalue())

        def approvals(plan):
            return ['--confirm', plan['plan_id'], '--approve-policy', plan['policy_id']]

        child = data / 'build.py'
        child.write_text("""import os, sys
url = 'http://ci:fixture-only@127.0.0.1:8171'
assert all(os.environ[k] == url for k in ('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy'))
assert not any(k.upper() in ('ALL_PROXY','NO_PROXY','PROXY_WORKBENCH_GATEWAY_TOKEN') for k in os.environ)
assert sys.argv[1:] == ['--help']
sys.exit(7)
""")
        run = ['--timeout', '10', '--max-bytes', '42', '--', sys.executable, '-I', '-B', '-S', str(child), '--help']
        for name in (DENIED, 'gmail.com', 'unknown.example.net'):
            cli('run', '--allow', name, *run, status=2, error='not_eligible')
        cli('run', '--allow', '169.254.169.254', *run, status=2, error='invalid_name')
        background.assert_not_called()
        plan = cli('plan', *query)
        cli('apply', *query, *approvals(plan))
        cli('run', '--allow', HOST, *run, status=7)
        listener.close.assert_called_once()
        saved = json.loads(path.read_bytes())
        self.assertEqual(saved['groups'][0]['route_policy'], plan['policy'])
        self.assertEqual(saved['reserved'], [])
        with patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired('build', 10)):
            cli('run', '--allow', HOST, *run, status=124)
        listener.close.assert_called_once()
        undo = cli('rollback-plan')
        cli('rollback', *approvals(undo))
        self.assertEqual(json.loads(path.read_bytes()), config(dict(first, used_bytes=706, spent_until=0), second))
        journal = (data / desktop.JOURNAL_NAME).read_text()
        for value in ('fixture-only', 'build.py', 'example.test'):
            self.assertNotIn(value, journal)
        events = [json.loads(line) for line in journal.splitlines()]
        self.assertEqual([(e['exit_code'], e['used_bytes']) for e in events if e['event'].endswith('.run')],
                         [(7, 3), (124, 3)])
