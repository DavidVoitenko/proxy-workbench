"""Long-running desktop journals stay bounded even with oversized records."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from proxy_workbench.desktop import profile


class JournalLifetime(unittest.TestCase):
    def setUp(self):
        self.layout = SimpleNamespace(data=Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.path = profile.journal_path(self.layout)

    def test_large_records_do_not_defeat_rotation(self):
        line = json.dumps(dict(event='wake', reason='x' * 4096)) + '\n'
        self.path.write_text(line * 401, encoding='utf-8')
        latest = profile.journal(self.layout, 'platform.sleep', source='clock')
        self.assertLess(self.path.stat().st_size, 512 * 1024)
        self.assertEqual(profile.read_journal(self.layout, 1), [latest])
        for raw in self.path.read_bytes().splitlines():
            self.assertIn('event', json.loads(raw))

    def test_skip_partial_line_and_invalid_records_when_reading_and_trimming(self):
        self.path.write_bytes(b'{"event":"' + b'x' * (2 << 20) + b'"}\n[]\nnull\n{"event":"last"}\n')
        self.assertEqual(profile.read_journal(self.layout), [dict(event='last')])
        profile._trim_journal(self.path)
        self.assertLess(self.path.stat().st_size, 128)
        self.assertEqual(profile.read_journal(self.layout), [dict(event='last')])

    def test_oversized_new_line_cannot_displace_the_history(self):
        before = profile.journal(self.layout, 'platform.sleep')
        profile.journal(self.layout, 'platform.wake', detail='x' * (512 * 1024))
        self.assertEqual(profile.read_journal(self.layout), [before])
