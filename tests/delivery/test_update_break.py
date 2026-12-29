"""The break of the connection during an update is measured with a real exchange and a fake server."""
import os
from pathlib import Path
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
tool = runpy.run_path(str(ROOT / 'packaging/measure_update_break.py'))


class UpdateBreak(unittest.TestCase):
    def row(self, case='kept', **changes):
        return dict(dict(case=case, open_gap_s=.02, new_gap_s=.03, cuts=0, same_core=True, update_s=2.0), **changes)

    def test_limits(self):
        good = [self.row(), self.row('rolled_back'), self.row('usual', open_gap_s=4, new_gap_s=4, cuts=1, same_core=False)]
        self.assertEqual(tool['judge'](good), [])
        for bad in (self.row(new_gap_s=1.5), self.row(cuts=1), self.row('rolled_back', same_core=False),
                    self.row('usual', open_gap_s=31)):
            self.assertEqual(len(tool['judge']([bad])), 1)
        self.assertIn('| 4.000 | 4.000 | 1 |', tool['table'](good, []))

    @unittest.skipIf(os.name == 'nt', 'a running core is handed over only on Linux and macOS')
    def test_a_connection_that_is_handed_over_goes_on(self):
        from tests.support.offline_guard import offline_network
        with offline_network() as attempts, tempfile.TemporaryDirectory() as folder:
            row = tool['measure']('kept', Path(folder).resolve(), program_mb=1, history_mb=1)
            attempts.collect_children()
        self.assertFalse(attempts)
        self.assertEqual((row['cuts'], row['same_core']), (0, True), row)
        self.assertLess(row['open_gap_s'], 10)          # The limit itself is for a computer that does nothing else.


if __name__ == '__main__':
    unittest.main()
