"""Offline signed packages. The temporary operator key never leaves this process."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.sites.regions import presets
from tests.support.offline_guard import offline_network


class RegionalPresetTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.package = self.root / 'PRIVATE.json'
        self.data = self.root / 'private-data'
        self.secret = Ed25519PrivateKey.generate()
        self.key = self.secret.public_key().public_bytes_raw().hex()
        self.now = int(time.time())
        self.options = dict(timeout=8, rate=25, workers=16, max_bytes=65536, request_profile='standard')

    def payload(self, revision=3):
        country = dict(warning=dict(en='Review the limits.', ru='Проверьте лимиты.'), options=self.options.copy())
        return dict(schema=1, revision=revision, issued_at=self.now - 120, expires_at=self.now + 600,
                    countries=dict(DE=country, NL=dict(country, options=dict(self.options, rate=5))))

    def write(self, payload):
        canonical = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
        message = b'proxy-workbench-region-presets-v1\0' + canonical
        self.assertEqual(presets.signing_bytes(payload), message)
        signature = base64.b64encode(self.secret.sign(message)).decode()
        raw = json.dumps(dict(payload, signature=signature), indent=2)
        self.package.write_text(raw, encoding='utf-8')
        return raw

    def install(self, revision):
        self.write(self.payload(revision))
        return presets.install(self.data, self.package, self.key, confirmed=True, now=self.now)

    def cli(self, *args, failure=None):
        proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.region_presets', *map(str, args),
                               '--public-key', self.key], capture_output=True, timeout=15,
                              cwd=Path(__file__).resolve().parents[3])
        self.assertEqual(proc.returncode, 2 if failure else 0)
        self.assertEqual(proc.stderr, b'')
        for marker in ('PRIVATE', str(self.root), self.key, 'signature'):
            self.assertNotIn(marker, proc.stdout.decode())
        output = json.loads(proc.stdout)
        if failure:
            self.assertEqual(output, dict(error=failure))
        return output

    def test_cli_review_consent_and_revision_floor_across_processes(self):
        self.write(self.payload())
        self.assertEqual(self.cli('verify', self.package)['countries'], ['DE', 'NL'])
        install = ('install', self.package, '--data', self.data)
        self.cli(*install, failure='confirmation_required')
        self.assertFalse(self.data.exists())
        self.assertEqual(self.cli(*install, '--confirm')['revision'], 3)
        args = ('--data', self.data, '--country', 'de', '--language', 'ru')
        preview = self.cli('show', *args)
        self.assertEqual(preview, dict(country='DE', revision=3, expires_at=self.now + 600,
                                       warning='Проверьте лимиты.', options=self.options))
        self.cli('select', *args, failure='confirmation_required')
        self.assertEqual(self.cli('select', *args, '--confirm'), preview)
        self.write(self.payload(2))
        self.cli(*install, '--confirm', failure='revision_not_newer')
        self.assertEqual(presets.select(self.data, 'NL', self.key, confirmed=True)['options']['rate'], 5)

    def test_signature_is_independent_and_every_read_checks_the_installed_file(self):
        raw = self.write(self.payload())
        other = Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex()
        with self.assertRaisesRegex(presets.PresetError, 'invalid_signature'):
            presets.verify(self.package, other)
        for altered in (raw.replace('standard', 'minimal'), raw.replace('Review', 'Ignore'),
                        raw.replace('"revision": 3', '"revision": 3,"revision": 3')):
            self.package.write_text(altered, encoding='utf-8')
            with self.assertRaises(presets.PresetError):
                presets.install(self.data, self.package, self.key, confirmed=True)
        self.install(3)
        self.install(4)
        folder = self.data / 'region-presets'
        latest = max(folder.glob('*.json'))
        latest.write_text(raw, encoding='utf-8')
        for action in (lambda: self.install(5), lambda: presets.show(self.data, 'DE', self.key)):
            with self.assertRaisesRegex(presets.PresetError, 'invalid_store'):
                action()

    def test_expired_release_still_blocks_rollback_and_failure_keeps_previous_release(self):
        payload = self.payload(9)
        payload['expires_at'] = self.now
        self.write(payload)
        presets.install(self.data, self.package, self.key, confirmed=True, now=self.now - 1)
        with self.assertRaisesRegex(presets.PresetError, 'expired'):
            presets.select(self.data, 'DE', self.key, confirmed=True, now=self.now)
        for revision in (8, 9):
            with self.assertRaisesRegex(presets.PresetError, 'revision_not_newer'):
                self.install(revision)
        self.install(10)
        with patch.object(presets.os, 'replace', side_effect=OSError('PRIVATE')):
            with self.assertRaisesRegex(presets.PresetError, '^storage_error$'):
                self.install(11)
        self.assertEqual(presets.show(self.data, 'DE', self.key)['revision'], 10)

    def test_even_signed_unsafe_or_unknown_options_are_rejected_in_full(self):
        for change in (dict(rate=0), dict(workers=True), dict(max_bytes=1048577), dict(timeout=0),
                       dict(timeout=3.0), dict(request_profile='unknown'), dict(command='PRIVATE'),
                       dict(url='https://PRIVATE.invalid'), dict(dns='automatic'), dict(tunnel=True)):
            payload = self.payload()
            payload['countries']['NL']['options'].update(change)
            self.write(payload)
            with self.subTest(field=next(iter(change))), self.assertRaisesRegex(presets.PresetError, 'invalid_options'):
                presets.install(self.data, self.package, self.key, confirmed=True)
        for warning in ('', 'bad\nline', 'bad\x1b[2J', 'x\u202ey', '<script>'):
            payload = self.payload()
            payload['countries']['NL']['warning']['ru'] = warning
            self.write(payload)
            with self.assertRaisesRegex(presets.PresetError, 'invalid_warning'):
                presets.verify(self.package, self.key)
        self.assertFalse(self.data.exists())

    def test_invalid_times_country_and_consent(self):
        for change in (dict(revision=True), dict(revision=0), dict(schema=True),
                       dict(issued_at=self.now + 1), dict(expires_at=self.now),
                       dict(issued_at=0), dict(countries={}), dict(countries={'ZZ': self.payload()['countries']['DE']})):
            self.write(dict(self.payload(), **change))
            with self.assertRaises(presets.PresetError):
                presets.verify(self.package, self.key, now=self.now)
        self.install(2)
        for stale in (float('nan'), float('inf'), True):
            with self.assertRaisesRegex(presets.PresetError, 'invalid_clock'):
                presets.show(self.data, 'DE', self.key, now=stale)
        with self.assertRaisesRegex(presets.PresetError, 'confirmation_required'):
            presets.select(self.data, 'DE', self.key, confirmed=1)
        with self.assertRaisesRegex(presets.PresetError, 'country_unavailable'):
            presets.select(self.data, 'GB', self.key, confirmed=True)
