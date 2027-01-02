"""A run started while a background task briefly holds the data folder must wait, not fail."""
from __future__ import annotations

import contextlib
import io
import os
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest import mock

from proxy_workbench.base import asked
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base.maintenance import exclusive_lock


def hold(path, seconds, ready):
    with exclusive_lock(path):
        ready.set()
        time.sleep(seconds)


class DataLockWaitTests(unittest.TestCase):
    def run_export(self, data):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = proxytool.main(['export', '--data', str(data)])
        return code, err.getvalue()

    def test_a_short_background_hold_is_waited_out(self):
        # The desktop app's job runner and scheduler take the lock every second;
        # a scan launched from the interface used to die with "folder busy".
        with tempfile.TemporaryDirectory() as tmp:
            ready = threading.Event()
            holder = threading.Thread(target=hold, args=(Path(tmp) / 'workbench.lock', 0.6, ready))
            holder.start()
            ready.wait(5)
            started = time.monotonic()
            _, err = self.run_export(tmp)
            holder.join()
            self.assertNotIn('already used by another run', err)
            self.assertNotIn('уже используется', err)
            self.assertGreaterEqual(time.monotonic() - started, 0.4)

    def test_a_folder_that_stays_busy_is_still_refused(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(proxytool, 'DATA_LOCK_WAIT_S', 0.3):
            ready = threading.Event()
            holder = threading.Thread(target=hold, args=(Path(tmp) / 'workbench.lock', 1.5, ready))
            holder.start()
            ready.wait(5)
            code, err = self.run_export(tmp)
            holder.join()
            self.assertEqual(code, 2)
            self.assertTrue('already used by another run' in err or 'уже используется' in err, err)

    def test_flush_without_fchmod_does_not_fail_or_leak_temp_file(self):
        # On Windows os.fchmod does not exist; _write_search_file must still
        # write asked-search.json and never leave an open temp file behind.
        asked.reset()
        self.addCleanup(asked.reset)
        asked._record('example.com', False)
        win_os = SimpleNamespace(**{k: v for k, v in vars(os).items() if k != 'fchmod'})
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(asked, 'os', win_os), \
                mock.patch.object(proxytool, 'DATA_LOCK_WAIT_S', 0.3):
            ready = threading.Event()
            holder = threading.Thread(target=hold, args=(Path(tmp) / 'workbench.lock', 0.6, ready))
            holder.start()
            ready.wait(5)
            code, err = self.run_export(tmp)
            holder.join()
            self.assertEqual(code, 2)
            self.assertTrue('already used by another run' in err or 'уже используется' in err, err)
            self.assertTrue((Path(tmp) / asked.SEARCH_FILE).is_file())
            self.assertEqual(list(Path(tmp).glob('.' + asked.SEARCH_FILE + '.*')), [])


if __name__ == '__main__':
    unittest.main()
