"""Local export receipt survives a process exit before acknowledgement."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import events, service as exportsvc
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import NOW, rows, scope


class InboxTests(unittest.TestCase):
    def test_exit_after_commit_and_retry_in_fresh_process(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = home / 'exports'
        secret = 'SYNTHETIC-INBOX-CANARY'
        self.enterContext(patch.dict(os.environ, {events.WEBHOOK_ENV: secret}))

        def publish():
            artifact = exportsvc.write_snapshot(root, rows(), scope=scope(), now=NOW,
                                                options=exportsvc.ExportOptions(readonly=False),
                                                extra=dict(private=secret))
            exportsvc.publish(artifact, root, confirm=True)
            return hashlib.sha256(artifact.generation.encode('ascii')).hexdigest()

        def run(*options, crash=False):
            # Terminate at the first user-visible acknowledgement. No graceful
            # close, rollback or lock cleanup can run in this process.
            command = ['-m', 'proxy_workbench']
            if crash:
                command = ['-c', """
import os
from proxy_workbench import __main__; from proxy_workbench.proxies.export import events as export_events
def stop(result, **fields):
    os._exit(79 if result == 'collected' else 80)
export_events._log = stop
raise SystemExit(__main__.main())
"""]
            process = subprocess.run([sys.executable, *command, 'export-events', '--data', str(home), *options],
                                     capture_output=True, timeout=15)
            self.assertEqual(process.returncode, 79 if crash else 0, process.stderr)
            self.assertEqual(process.stderr, b'')
            if crash:
                self.assertEqual(process.stdout, b'')
                return
            return json.loads(process.stdout)

        first = publish()
        run('--collect', '--once', crash=True)
        self.assertEqual(run('--collect', '--once'), dict(result='already_collected', seq=1, event_id=first))
        second = publish()
        self.assertEqual(run('--collect', '--once'), dict(result='collected', seq=2, event_id=second))
        report = run('--inbox')
        self.assertEqual(report['retained'], 2)
        self.assertEqual(report['latest_seq'], 2)
        self.assertEqual([(e['seq'], e['event_id']) for e in report['events']], [(1, first), (2, second)])
        for event in report['events']:
            self.assertEqual(event['summary'], dict(published_at=NOW, scope_candidates=3,
                                                   checked=3, passed=3, exported=3))
        self.assertFalse((home / events.JOURNAL).exists())
        raw = (home / events.INBOX).read_bytes() + json.dumps(report).encode()
        for forbidden in (secret.encode(), b'203.0.113.', b'.generation-', b'http://'):
            self.assertNotIn(forbidden, raw)
