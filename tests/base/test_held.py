"""A file that is held for a moment is no empty file."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from proxy_workbench.base import held
from proxy_workbench.gateway import password, pool
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.servers import portmap
from proxy_workbench.unblock.service.service import Private, Service
from proxy_workbench.vpn import distribution
from proxy_workbench.vpn.ssh import port_saved
from proxy_workbench.web import documents


class Held(unittest.TestCase):
    """As on Windows: the first look at the file is refused, because somebody replaces it or an antivirus reads it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'saved.json'
        self.refusals = 0
        real = os.open

        def opened(path, *args, **options):
            if self.refusals and str(path) == str(self.path):
                self.refusals -= 1
                raise PermissionError(13, 'held')
            return real(path, *args, **options)
        for patch in (mock.patch.object(held, 'TRIES', 5), mock.patch.object(held, 'PAUSE', .001), mock.patch.object(os, 'open', opened)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_wishes_of_the_person_survive_it(self):
        portmap.save_private(self.path, dict(wanted=True, options=dict(hide_address=True, kill_switch=True)))
        self.refusals = 3
        private = Private(self.path)
        self.assertEqual(private.get('options'), dict(hide_address=True, kill_switch=True))
        private.set(other=1)
        self.assertEqual(json.loads(self.path.read_text('utf-8'))['options'], dict(hide_address=True, kill_switch=True))

    def test_the_account_of_the_sealed_protection_and_the_password_survive_it(self):
        self.path.write_text('{"key": 1}', encoding='utf-8')
        self.path.chmod(0o600)
        self.refusals = 2
        self.assertEqual(port_saved.read_private(self.path), dict(key=1))
        saved = password.load(self.path.parent)
        self.path = self.path.parent / password.FILENAME
        self.refusals = 2
        self.assertEqual(password.load(self.path.parent), saved)

    def test_documents_of_the_page(self):
        self.path.write_text('{"tiers": ["personal"]}', encoding='utf-8')
        real, left = Path.read_text, [2]

        def read(path, *args, **options):
            if left[0]:
                left[0] -= 1
                raise PermissionError(13, 'held')
            return real(path, *args, **options)
        with mock.patch.object(Path, 'read_text', read):
            self.assertEqual(documents.read_json(self.path, {}), dict(tiers=['personal']))

    def test_a_refusal_that_stays_is_told(self):
        portmap.save_private(self.path, {})
        self.refusals = 99
        with self.assertRaises(UnblockError):
            portmap.load_private(self.path)
        self.assertEqual(self.refusals, 94)

    def test_elsewhere_nobody_waits_for_a_right_that_never_comes(self):
        look = mock.Mock(side_effect=PermissionError)
        with mock.patch.object(held, 'TRIES', 1), self.assertRaises(PermissionError):
            held.patiently(look)
        self.assertEqual(look.call_count, 1)


class Remembered(unittest.TestCase):
    """What stays in memory is not thrown away for a moment, and is not kept for ever."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)

    def test_the_forbidden_proxies_stay_forbidden(self):
        rules = self.data / 'denylist.txt'
        rules.write_text('192.0.2.7\n', encoding='utf-8')
        made = pool.Pool.__new__(pool.Pool)
        made.denylist_path, made.denylist_normalizer = rules, None
        made.set_denylist = lambda found: setattr(made, 'denylist', found) or found
        self.assertEqual(made.load_denylist().rules, 1)
        rules.write_text('192.0.2.7\n192.0.2.8\n', encoding='utf-8')
        with mock.patch.object(Path, 'read_text', side_effect=PermissionError):
            self.assertEqual((made.load_denylist().rules, made.denylist.error), (1, None))
            with mock.patch.object(pool.time, 'monotonic', return_value=made._denylist_held + 11):
                self.assertEqual(made.load_denylist().error, 'READ_ERROR', 'a file that nobody can read is told')
        self.assertEqual(made.load_denylist().rules, 2, 'and read as soon as somebody can')

    def test_the_core_does_not_disappear_while_an_antivirus_looks_at_it(self):
        service = Service.__new__(Service)
        service.data, service._core, service._core_held = self.data, (None, None), None
        (self.data / 'vpn-core').mkdir()
        good = dict(ok=True, code='ok', version='1.2.3', platform='linux-x86_64')
        with mock.patch.object(distribution, 'status', return_value=good) as status:
            self.assertTrue(service.core()['installed'])
            (self.data / 'vpn-core' / 'active.json').write_text('{}')
            status.return_value = dict(good, ok=False, code='storage_error')
            self.assertTrue(service.core()['installed'])
            with mock.patch.object(held.time, 'monotonic', return_value=service._core_held + 11):
                self.assertFalse(service.core()['installed'], 'taken away for good, so it is offered again')
            (self.data / 'vpn-core' / 'active.json').write_text('{ }')
            status.return_value = good
            self.assertTrue(service.core()['installed'])


if __name__ == '__main__':
    unittest.main()
