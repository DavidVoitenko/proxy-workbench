"""A closed service leaves no work for process exit."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import weakref

from proxy_workbench.unblock.service import service
from tests.support.offline_guard import offline_network


class ServiceLifetime(unittest.TestCase):
    def test_repeated_open_close_does_not_accumulate_exit_handlers(self):
        with offline_network() as attempts, tempfile.TemporaryDirectory() as home, \
                patch.object(service, 'atexit') as hooks:
            for _ in range(10):
                with closing(service.Service(home)) as owner:
                    owner.open()
                    owner.open()
                owner.close()
            self.assertEqual(hooks.register.call_count, hooks.unregister.call_count)
        self.assertFalse(attempts)

    def test_exit_still_closes_each_open_folder(self):
        with offline_network() as attempts, tempfile.TemporaryDirectory() as home, \
                patch.object(service, '_owners', weakref.WeakValueDictionary()), \
                closing(service.Service(Path(home) / 'one')) as first, \
                closing(service.Service(Path(home) / 'two')) as second:
            first.open()
            second.open()
            first.close()
            self.assertEqual(list(service._owners.values()), [second])
            service._close_owners()
            self.assertTrue(second._closed)
            self.assertIsNone(second._lock)
            self.assertFalse(service._owners)
        self.assertFalse(attempts)
