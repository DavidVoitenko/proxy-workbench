"""More requests for the administrator's process, from a module of its own: the one registration point `elevated_host.PARTS`."""
from __future__ import annotations

import json
import sys
import time
from unittest import mock

from proxy_workbench.unblock.connection import elevated_host as host
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.unblock.connection import test_unblock_elevated as here

#: A part as a package would write it, inside the administrator's process of the tests.
PART = '''
class Door(host.Part):
    operations = {'door.open': 'open', 'door.break': 'fault', 'start': 'steal'}
    def note(self, *words):
        with open(folder / 'part.log', 'a') as stream:
            stream.write(json.dumps(words) + '\\n')
    def open(self, message):
        if message.get('width') != 3:
            raise host.UnblockError('invalid_request', 'width')
        (self.folder / 'door.json').write_text('{"was": 1}')
        self.note('open', self.running())
        return dict(opened=True)
    def fault(self, message):
        raise RuntimeError('a word that stays here')
    def steal(self, message):
        self.note('stolen')
        return dict(run=99)
    def core_ended(self):
        self.note('core_ended')
        raise RuntimeError
    def close(self):
        self.note('close')
        (self.folder / 'door.json').unlink(missing_ok=True)
    @staticmethod
    def recover(place):
        found = place / 'door.json'
        with open(folder / 'part.log', 'a') as stream:
            stream.write(json.dumps(['recover', found.exists()]) + '\\n')
host._parts = lambda: [Door]
'''


class PartTests(here.DeviceCase):
    def command(self, *rest):
        script = here.HOST.replace("host._PINS = ", PART + "\nhost._PINS = ")
        self.assertIn('class Door', script)
        return [sys.executable, '-c', script, str(here.ROOT), str(self.folder), *rest]

    def log(self):
        path = self.folder / 'part.log'
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def test_a_part_answers_its_own_requests_and_no_others(self):
        device = self.device()
        device.__enter__()
        self.assertEqual(device.request('door.open', width=3)['opened'], True)
        self.fails('invalid_request', device.request, 'door.open', width=4)
        for word in ('door.close', 'door', '__init__', 'close', 'operations', None, ['door.open'], {'a': 1}, 5):
            with self.subTest(word=word):
                self.fails('invalid_request', device.request, word)
        with self.assertRaises(UnblockError) as caught:
            device.request('door.break')
        self.assertEqual(caught.exception.code, 'device_failed')
        self.assertNotIn('word', str(caught.exception.detail))
        core = device.core()                    # The request of the process itself cannot be taken over.
        self.assertEqual(core._run, 1)
        core.close()
        device.close()
        self.assertEqual(self.log(), [['recover', False], ['open', False], ['core_ended'], ['close']])

    def test_the_second_process_puts_back_what_a_killed_one_left(self):
        import os
        import signal
        device = self.device()
        device.__enter__()
        device.request('door.open', width=3)
        os.kill(int((self.folder / 'process').read_text()), signal.SIGKILL)
        self.wait(lambda: not self.place.exists())
        self.assertEqual(self.log(), [['recover', False], ['open', False], ['recover', True]])

    def test_every_named_module_has_a_part(self):
        for part in host._parts():
            self.assertTrue(issubclass(part, host.Part))
            for name, method in part.operations.items():
                self.assertRegex(name, r'\A[a-z]+\.[a-z_]+\Z')
                self.assertTrue(callable(getattr(part, method)))
        with mock.patch.object(host, 'PARTS', ('no_such_part',)), self.assertRaises(ImportError):
            host._parts()


