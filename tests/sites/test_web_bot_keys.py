"""Ephemeral Ed25519 keys only. No user keyring, network or system trust."""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.sites import web_bot_keys as keys


class DirectoryTests(unittest.TestCase):
    def test_exact_public_members_and_thumbprint(self):
        private = Ed25519PrivateKey.generate()
        public = private.public_key()
        encoded = base64.b64encode(public.public_bytes_raw(), altchars=b'-_').decode().rstrip('=')
        canonical = ('{"crv":"Ed25519","kty":"OKP","x":"' + encoded + '"}').encode()
        kid = base64.urlsafe_b64encode(hashlib.sha256(canonical).digest()).decode().rstrip('=')
        self.assertEqual(keys.thumbprint(public), kid)
        report = keys.directory(private)
        self.assertEqual(report, {'keys': [dict(kty='OKP', crv='Ed25519', x=encoded, kid=kid, use='sig')]})
        keys.lookup(json.loads(json.dumps(report)), kid).verify(private.sign(b'local'), b'local')
        with self.assertRaises(keys.KeyErrorWBA):
            keys.thumbprint(private)
        with self.assertRaises(keys.KeyErrorWBA):
            keys.directory(public)

    def test_rotation_validates_entire_document(self):
        entries = [keys.directory(Ed25519PrivateKey.generate())['keys'][0] for _ in range(17)]
        for row in entries[:16]:
            public = keys.lookup({'keys': entries[:16]}, row['kid'])
            self.assertEqual(keys.thumbprint(public), row['kid'])
        first, second = entries[:2]
        alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
        alternate = second['x'][:-1] + alphabet[alphabet.index(second['x'][-1]) + 1]
        bad = [None, {}, {'keys': []}, {'keys': 'bad'}, {'keys': entries},
               {'keys': [first], 'private': True}, {'keys': [first, first]}, {'keys': [first, None]}]
        for change in (dict(crv='X25519'), dict(kty='EC'), dict(use='enc'), dict(x='*' * 43),
                       dict(x=alternate), dict(x=second['x'] + '='), dict(kid=first['kid']),
                       dict(kid=[]), dict(x=None), dict(d='secret'), dict(alg='EdDSA')):
            bad.append({'keys': [first, {**second, **change}]})
        for document in bad:
            with self.assertRaisesRegex(keys.KeyErrorWBA, '^key_directory_invalid$'):
                keys.lookup(document, first['kid'])
        for keyid in (None, {}, 'secret', second['kid']):
            with self.assertRaisesRegex(keys.KeyErrorWBA, '^key_not_found$'):
                keys.lookup({'keys': [first]}, keyid)


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'requires POSIX private modes')
class KeyFileTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path = self.home / 'secret-marker.pem'

    def test_roundtrip_and_no_overwrite(self):
        private = keys.generate(self.path)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        expected = private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption())
        self.assertEqual(self.path.read_bytes(), expected)
        with self.assertRaisesRegex(keys.KeyErrorWBA, '^key_exists$'):
            keys.generate(self.path)
        self.assertEqual(self.path.read_bytes(), expected)
        keys.load(self.path).public_key().verify(private.sign(b'message'), b'message')
        self.assertEqual(list(self.home.iterdir()), [self.path])

    def test_concurrent_creators_publish_once(self):
        def create(_):
            try:
                return keys.generate(self.path)
            except keys.KeyErrorWBA as exc:
                self.assertEqual(exc.code, 'key_exists')
        with ThreadPoolExecutor(max_workers=8) as pool:
            winners = [private for private in pool.map(create, range(16)) if private is not None]
        self.assertEqual(len(winners), 1)
        self.assertEqual(keys.directory(keys.load(self.path)), keys.directory(winners[0]))
        self.assertEqual(list(self.home.iterdir()), [self.path])

    def test_short_write_and_flush_failure(self):
        for fault in (patch.object(os, 'write', return_value=3),
                      patch.object(os, 'fsync', side_effect=OSError('secret-marker'))):
            with fault, self.assertRaisesRegex(keys.KeyErrorWBA, '^key_write_failed$'):
                keys.generate(self.path)
            self.assertEqual(list(self.home.iterdir()), [])

    def test_disallow_links_including_parent_and_unsafe_permissions(self):
        target = self.home / 'target'
        keys.generate(target)
        self.path.symlink_to(target)
        alias = self.home / 'alias'
        alias.symlink_to(self.home, target_is_directory=True)
        for action in (keys.generate, keys.load):
            for path in (self.path, alias / 'unused', self.home / '..' / self.home.name / 'unused'):
                with self.assertRaises(keys.KeyErrorWBA) as exc:
                    action(path)
                self.assertEqual(str(exc.exception), exc.exception.code)
                self.assertNotIn(str(path), str(exc.exception))
        self.assertFalse((self.home / 'unused').exists())
        target.chmod(0o644)
        with self.assertRaisesRegex(keys.KeyErrorWBA, '^key_unsafe_permissions$'):
            keys.load(target)
        target.chmod(0o600)
        os.link(target, self.home / 'hardlink')
        with self.assertRaises(keys.KeyErrorWBA):
            keys.load(target)

    def test_bad_data_and_swapped_file(self):
        keys.generate(self.path)
        good = self.path.read_bytes()
        other = ec.generate_private_key(ec.SECP256R1()).private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        for data in (b'', b'secret-marker', good + good, b'prefix' + good, good + b'secret-marker',
                     good[:-20], b'a' * 4097, other):
            self.path.write_bytes(data)
            with self.assertRaisesRegex(keys.KeyErrorWBA, '^key_invalid$'):
                keys.load(self.path)
        self.path.write_bytes(good)
        replacement = self.home / 'replacement'
        keys.generate(replacement)
        read = os.read

        def swap(fd, size):
            data = read(fd, size)
            os.replace(replacement, self.path)
            return data

        with patch.object(os, 'read', side_effect=swap), self.assertRaises(keys.KeyErrorWBA):
            keys.load(self.path)
