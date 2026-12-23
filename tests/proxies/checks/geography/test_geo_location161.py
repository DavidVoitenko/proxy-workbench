"""The CLI describes the selected workspace even with a different default."""
from __future__ import annotations

import gzip
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from proxy_workbench.proxies.checks.geography import geoip
from tests.support.offline_guard import offline_network


class ActiveFolder(unittest.TestCase):
    def test_explicit_folder_and_both_machine_readable_databases(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        default, chosen = root / 'default', root / 'my data'
        country = geoip.default_path(chosen)
        country.parent.mkdir(parents=True)
        country.write_bytes(gzip.compress(b'192.0.2.0,192.0.2.255,NL\n'))
        result = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'geo', 'status', '--json', '--data', str(chosen)],
            text=True, capture_output=True, check=True, timeout=30,
            cwd=Path(__file__).resolve().parents[4], env={**os.environ, 'PROXY_WORKBENCH_DATA': str(default)})
        report = json.loads(result.stdout)
        self.assertEqual(Path(report['data']).resolve(), chosen)
        self.assertEqual(Path(report['country']['path']), country)
        self.assertTrue(report['country']['available'])
        self.assertTrue(report['country']['stale'])
        self.assertIsNone(report['country']['version'])
        self.assertEqual(Path(report['provider']['path']), geoip.asn_path(chosen))
        self.assertFalse(report['provider']['available'])
        self.assertEqual(report['provider']['error'], 'GEOIP_ABSENT')
        self.assertFalse(default.exists())
