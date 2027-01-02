"""Every reader of data from strangers in short: good examples, old findings and about a second of damaged ones each."""
from contextlib import redirect_stderr, redirect_stdout
import io
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.sharing import family_lan, trip_kit
from tests.support.offline_guard import offline_network

from . import engine, run
from .targets import KIT, PART, TARGETS

READERS = {target.name: target for target in TARGETS}
SECONDS = float(os.environ.get('PROXY_WORKBENCH_FUZZ_SECONDS', .6))
#: Inputs that once ended in an error which nobody had expected. They stay refused, or read without the broken part.
FOUND = (
    ('other-computer', json.dumps(json.loads(PART) | dict(private=dict(selected=[{}])))),
    ('other-computer', PART.replace('"groups": ["manual"]', '"groups": 1.5')),
    ('other-computer', PART.replace('"subscriptions": [0]', '"subscriptions": 7')),
    ('trip-kit', json.dumps(KIT | dict(files={'servers/trip-de.pwopen': ''})).encode()),
    ('family-phone', b'{"pwbpool":2,"nodes":[{"type":{"":null}}]}'),
)


class Readers(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])

    def test_good_examples_are_read_and_old_findings_stay_repaired(self):
        for target in TARGETS:
            for number, data in enumerate(target.seeds):
                with self.subTest(reader=target.name, example=number):
                    self.assertIsNone(engine.problem(target, data))
                    if target.name != 'trip-kit':           # A whole signed kit cannot be written down here.
                        target.call(data)
        for name, data in FOUND:
            with self.subTest(reader=name):
                self.assertIsNone(engine.problem(READERS[name], data))

    def test_damaged_input_never_breaks_a_reader(self):
        for target in TARGETS:
            with self.subTest(reader=target.name):
                found, tried = engine.fuzz(target, SECONDS, seed=1, least=40)
                self.assertEqual([str(item) for item in found], [])
                self.assertGreaterEqual(tried, 40)

    def test_a_nesting_without_end_is_refused_in_every_place(self):
        # Found in the lists that a person imports and in a pasted list of bridges, on 2 January 2027.
        for target in TARGETS:
            for data in itertools.islice(engine.deep(target.seeds[0]), 3):
                with self.subTest(reader=target.name, size=len(data)):
                    self.assertIsNone(engine.problem(target, data))
        for nest in engine.DEEP:
            self.assertIsNone(engine.problem(READERS['import-document'], '"method": ' + nest))
            self.assertIsNone(engine.problem(READERS['trip-kit'], json.dumps(KIT | dict(manifest=nest)).encode()))

    def test_a_damaged_archive_of_a_kit_has_a_reason_and_an_old_packing_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder).resolve() / 'kit.zip'
            for method, damage in ((zipfile.ZIP_DEFLATED, True), (zipfile.ZIP_BZIP2, False)):
                with zipfile.ZipFile(path, 'w', method) as archive:
                    archive.writestr(trip_kit.MANIFEST, b'{"format": "' + b'xy' * 500 + b'"}')
                raw = bytearray(path.read_bytes())
                if damage:
                    start = raw.index(trip_kit.MANIFEST.encode()) + len(trip_kit.MANIFEST)
                    raw[start:start + 8] = bytes(8)
                    path.write_bytes(raw)
                with self.subTest(method=method), self.assertRaises(UnblockError) as caught:
                    trip_kit.verify_kit(path)
                self.assertEqual(caught.exception.code, 'invalid_kit')

    def test_a_pack_for_a_build_without_a_key_is_refused_with_a_code(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder).resolve() / 'trip.pwpack'
            path.write_bytes(b'{}\n' + bytes(200))            # A whole first line, so that the reader comes to the signature.
            with patch.object(trip_kit.preflight, '_BUILTIN_PUBLISHER', None):
                for read in (lambda: trip_kit._read_pack_header(path, None), lambda: trip_kit._extract_pack_payload(path, None, set())):
                    with self.assertRaises(UnblockError) as caught:
                        read()
                    # The key of the server lists stays in such a build, and nothing is signed by it here.
                    self.assertIn(caught.exception.code, ('trusted_public_key_required', 'invalid_pack_signature'))

    def test_family_phone_damaged_or_deep_json_is_refused(self):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        key, nonce = bytes(32), bytes(12)
        for body in (b'{bad', b'[' * 250_000):
            sealed = nonce + AESGCM(key).encrypt(nonce, body, family_lan._SEAL)
            with self.subTest(size=len(body)):
                with self.assertRaises(UnblockError) as caught:
                    family_lan._open_phone(key, sealed)
                self.assertEqual(caught.exception.code, 'invalid_reply')

    def test_security_md_names_the_real_number_of_readers(self):
        text = (Path(__file__).resolve().parents[2] / 'SECURITY.md').read_text('utf-8')
        self.assertIn(f'for {len(TARGETS)} readers:', text)
        self.assertIn(f'для {len(TARGETS)} мест,', text)


def _planted(text):
    """A reader with one mistake behind three conditions."""
    if text.startswith('a') and '::' in text and len(text) > 6:
        raise KeyError('x')
    if text == 'refused':
        raise ValueError


class Engine(unittest.TestCase):
    def test_a_planted_mistake_is_found_and_shortened(self):
        target = engine.Target('planted', _planted, ('a:bcdefgh',), (ValueError,))
        (finding,), tried = engine.fuzz(target, 20, seed=3, most=1)
        self.assertLess(tried, 200_000)
        self.assertTrue(finding.what.startswith('KeyError'))
        self.assertEqual(len(finding.data), 7)
        self.assertTrue(finding.data.startswith('a') and '::' in finding.data)
        self.assertIn('planted: KeyError', str(finding))

    def test_promised_errors_pass_and_a_slow_reader_does_not(self):
        target = engine.Target('planted', _planted, ('x',), (ValueError,))
        self.assertIsNone(engine.problem(target, 'refused'))
        slow = engine.Target('slow', lambda text: time.sleep(.05), ('x',), seconds=.02)
        self.assertIn('takes', engine.problem(slow, 'x').what)

    def test_the_same_number_gives_the_same_inputs(self):
        import random
        for data in ('{"a": [1, {"b": "text"}]}', 'vless://id@example.com:443?type=ws&path=%2F#name', b'\0\1\2\3', b'{"a": 1}'):
            made = [[engine.change(random.Random(7), data, (), ('word',)) for _ in range(3)] for _ in range(2)]
            self.assertEqual(*made)
            self.assertIs(type(made[0][0]), type(data))

    def test_an_endless_reader_and_a_greedy_one_end_the_process_and_show_the_input(self):
        for body, limit, word in (('while True: pass', 'STUCK = 1', 'no end after 1 seconds'),
                                  ('time.sleep(30)', 'peak = lambda: engine.HUNGRY + 1', 'MiB of memory')):
            if word.endswith('memory') and not engine.peak():
                continue                                    # Windows has no such counter in Python.
            script = (f'import time\nfrom tests.fuzz import engine\nengine.{limit}\ndef read(text):\n    {body}\n'
                      "engine.fuzz(engine.Target('endless', read, ('the input',)), 30)")
            done = subprocess.run([sys.executable, '-B', '-c', script], cwd=Path(__file__).resolve().parents[2],
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 70, done.stderr)
            self.assertIn(word, done.stderr)
            self.assertIn("'the input'", done.stderr)

    def test_the_long_run_names_every_finding_and_fails(self):
        finding = engine.Finding('link', 'KeyError: x', 'a.py:1', 'text \ud800')
        for found, code in ((([finding], 5), 1), (([], 5), 0)):
            out = io.StringIO()
            with tempfile.TemporaryDirectory() as folder, redirect_stdout(out), redirect_stderr(io.StringIO()), \
                    patch.object(run, 'one', return_value=('link', *found)), \
                    patch.object(run, 'ProcessPoolExecutor', side_effect=lambda jobs, workers: _Here()) as pool:
                self.assertEqual(run.main(['--only', 'link', '--minutes', '.01', '--out', folder]), code)
                self.assertEqual(len(list(Path(folder).iterdir())), 2 * code)
            self.assertEqual('KeyError: x at a.py:1' in out.getvalue(), bool(code))
            # A copied process would share the event loop of the readers with the others.
            self.assertEqual(pool.call_args.args[1].get_start_method(), 'spawn')


class _Here:
    """The pool of processes, in this one."""
    map = staticmethod(map)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


if __name__ == '__main__':
    unittest.main()
