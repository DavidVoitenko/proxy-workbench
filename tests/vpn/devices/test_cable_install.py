"""Unit tests for USB cable APK installation using synthetic APKs and a fake adb."""
from __future__ import annotations

import datetime
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import shlex
import socket
import struct
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.x509.oid import NameOID

from proxy_workbench.unblock.connection import runtime
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import service
from proxy_workbench.unblock.sharing import handoff
from proxy_workbench.vpn.devices import cable_install
from proxy_workbench.web import app as gui


def _lp(data: bytes) -> bytes:
    return struct.pack('<I', len(data)) + data


def _make_cert(private_key):
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Test Workbench')])
    now = datetime.datetime.now(datetime.timezone.utc)
    return (x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(private_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=365))
            .sign(private_key, hashes.SHA256()))


def _build_base_zip(abi: str = 'arm64-v8a', include_lib: bool = True) -> tuple[bytes, int]:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_STORED) as zf:
        zf.writestr('AndroidManifest.xml', struct.pack('<HHI', 3, 8, 16) + b'\x00' * 8)
        if include_lib:
            zf.writestr(f'lib/{abi}/libowned.so', b'\x7fELFtest')
    raw = buf.getvalue()
    eocd = raw.rfind(b'PK\x05\x06')
    return raw, eocd


def _sign_zip(raw: bytes, eocd: int, key, cert, *, alg_id: int = 0x0101,
              include_v2: bool = True, include_v3: bool = True,
              strip_attr: bool = False, extra_signer: bool = False,
              min_sdk: int = 24, max_sdk: int = 0x7fffffff,
              extra_pairs: tuple[tuple[int, bytes], ...] = ()) -> tuple[bytes, str]:
    _, _, _, _, cd_size, cd_offset, _ = struct.unpack_from('<4H2LH', raw, eocd + 4)
    before_cd = raw[:cd_offset]
    cd = raw[cd_offset:eocd]
    cert_der = cert.public_bytes(serialization.Encoding.DER)
    spki = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)

    # First pass to determine exact signing block size so EOCD cd_offset matches.
    def build_block(sig_offset: int) -> bytes:
        patched_eocd = bytearray(raw[eocd:])
        struct.pack_into('<I', patched_eocd, 16, sig_offset)
        sections = (memoryview(before_cd), memoryview(cd), patched_eocd)
        digest = cable_install._chunked_digest(sections, 'sha256')
        digests_seq = _lp(_lp(struct.pack('<I', alg_id) + _lp(digest)))
        certs_seq = _lp(_lp(cert_der))

        def make_signer(is_v3: bool) -> bytes:
            attrs = b''
            if not is_v3 and strip_attr:
                attrs = _lp(struct.pack('<II', cable_install._STRIPPING_ATTR_ID, 3))
            if is_v3:
                signed_data = digests_seq + certs_seq + struct.pack('<II', min_sdk, max_sdk) + _lp(attrs)
            else:
                signed_data = digests_seq + certs_seq + _lp(attrs)
            if alg_id == 0x0101:
                sig = key.sign(signed_data, padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32),
                               hashes.SHA256())
            elif alg_id == 0x0103:
                sig = key.sign(signed_data, padding.PKCS1v15(), hashes.SHA256())
            elif alg_id == 0x0201:
                sig = key.sign(signed_data, ec.ECDSA(hashes.SHA256()))
            else:
                raise AssertionError(f'unsupported test alg_id {alg_id:#x}')
            sigs_seq = _lp(_lp(struct.pack('<I', alg_id) + _lp(sig)))
            if is_v3:
                return _lp(signed_data) + struct.pack('<II', min_sdk, max_sdk) + sigs_seq + _lp(spki)
            return _lp(signed_data) + sigs_seq + _lp(spki)

        pairs = []
        if include_v2:
            s = _lp(make_signer(False))
            if extra_signer:
                s = s + s
            pairs.append((cable_install._SIG_V2_ID, _lp(s)))
        if include_v3:
            s = _lp(make_signer(True))
            if extra_signer:
                s = s + s
            pairs.append((cable_install._SIG_V3_ID, _lp(s)))
        pairs.extend(extra_pairs)
        body = b''.join(struct.pack('<QI', len(val) + 4, pid) + val for pid, val in pairs)
        block_size = len(body) + 24
        return struct.pack('<Q', block_size) + body + struct.pack('<Q', block_size) + b'APK Sig Block 42'

    # In section 4, EOCD cd_offset is patched to sig_block_offset (the original cd_offset).
    block = build_block(cd_offset)
    new_eocd = bytearray(raw[eocd:])
    struct.pack_into('<I', new_eocd, 16, cd_offset + len(block))
    return before_cd + block + cd + bytes(new_eocd), hashlib.sha256(cert_der).hexdigest()


_FAKE_ADB = r"""
import json, os, sys
from pathlib import Path

home = Path(sys.argv[1]).parent
args = sys.argv[2:]
state = json.loads((home / 'state.json').read_text())
with (home / 'calls').open('a') as log:
    print(*args, file=log)

if args == ['version']:
    if state.get('version_bad'):
        print('Android Debug Bridge version 1.0.32')
    else:
        print('Android Debug Bridge version 1.0.41')
    sys.exit(0)

assert args[:4] == ['-H', '127.0.0.1', '-P', '5037'], args
cmd = args[4:]

if cmd == ['start-server']:
    (home / 'server_started').touch()
    sys.exit(0)

if cmd == ['devices', '-l']:
    print('List of devices attached')
    for row in state.get('devices', []):
        print(row)
    sys.exit(0)

if cmd[0] == '-t' and len(cmd) >= 3:
    tid = cmd[1]
    rest = cmd[2:]
    if rest == ['get-devpath']:
        print(state.get('devpath', 'usb:1-2'))
        sys.exit(0)
    if rest == ['get-serialno']:
        if state.get('swap_on_install') and (home / 'probed').exists():
            print('OTHER_SERIAL')
        else:
            print(state.get('serial', 'SER123'))
        sys.exit(0)
    if rest == ['shell', 'am', 'get-current-user']:
        print(str(state.get('user', 0)))
        sys.exit(0)
    if rest == ['shell', 'getprop', 'ro.build.fingerprint']:
        if state.get('swap_fp') and (home / 'probed').exists():
            print('brand/other/1:14/REL')
        else:
            print(state.get('fingerprint', 'brand/model/1:14/REL'))
        sys.exit(0)
    if rest == ['shell', 'getprop', 'ro.build.version.sdk']:
        print(str(state.get('sdk', 34)))
        sys.exit(0)
    if rest == ['shell', 'getprop', 'ro.build.version.release']:
        print(str(state.get('release', '14')))
        sys.exit(0)
    if rest == ['shell', 'getprop', 'ro.product.model']:
        print(str(state.get('model', 'Pixel Test')))
        sys.exit(0)
    if rest == ['shell', 'getprop', 'ro.product.cpu.abilist']:
        print(str(state.get('abilist', 'arm64-v8a,armeabi-v7a')))
        sys.exit(0)
    if rest[:6] == ['shell', 'pm', 'list', 'packages', '--user', '0']:
        (home / 'probed').touch()
        ver = state.get('installed_after') if (home / 'installed').exists() else state.get('installed_before')
        if ver is not None:
            print(f'package:org.proxyworkbench.vpn versionCode:{ver}')
        sys.exit(0)
    if rest[:7] == ['shell', '-T', '-e', 'none', 'cmd', 'package', 'install']:
        data = sys.stdin.buffer.read()
        (home / 'received_len').write_text(str(len(data)))
        failure = state.get('install_failure')
        if failure:
            print(f'Failure [{failure}: test reason]')
            sys.exit(0)
        (home / 'installed').touch()
        print('Success')
        sys.exit(0)
    if rest == ['shell', 'am', 'start', '--user', '0', '-n', 'org.proxyworkbench.vpn/.MainActivity']:
        if state.get('launch_fail'):
            print('Error: Activity not started')
            sys.exit(1)
        print('Starting: Intent { cmp=org.proxyworkbench.vpn/.MainActivity }')
        sys.exit(0)

sys.exit(2)
"""


class ApkVerifyTests(unittest.TestCase):
    def setUp(self):
        self.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.rsa_cert = _make_cert(self.rsa_key)
        self.ec_key = ec.generate_private_key(ec.SECP256R1())
        self.ec_cert = _make_cert(self.ec_key)

    def test_pinned_cert_matches_release_file(self):
        pin = (Path(__file__).resolve().parents[3] / 'native/android-vpn/release/certificate.sha256').read_text().strip()
        self.assertEqual(cable_install.ANDROID_CERT_SHA256, pin)

    def test_valid_v2_and_v3_rsa_and_ecdsa(self):
        for key, cert, alg_id in ((self.rsa_key, self.rsa_cert, 0x0101),
                                  (self.rsa_key, self.rsa_cert, 0x0103),
                                  (self.ec_key, self.ec_cert, 0x0201)):
            with self.subTest(alg_id=hex(alg_id)):
                raw, eocd = _build_base_zip('arm64-v8a')
                signed, cert_sha = _sign_zip(raw, eocd, key, cert, alg_id=alg_id, strip_attr=True)
                cable_install.verify_apk_bytes(signed, abi='arm64-v8a', expected_cert_sha256=cert_sha)

    def test_wrong_cert_rejected(self):
        raw, eocd = _build_base_zip('arm64-v8a')
        signed, _ = _sign_zip(raw, eocd, self.rsa_key, self.rsa_cert)
        with self.assertRaisesRegex(UnblockError, 'signer_mismatch'):
            cable_install.verify_apk_bytes(signed, abi='arm64-v8a', expected_cert_sha256='0' * 64)

    def test_tampered_bytes_rejected(self):
        raw, eocd = _build_base_zip('arm64-v8a')
        signed, cert_sha = _sign_zip(raw, eocd, self.rsa_key, self.rsa_cert)
        tampered = bytearray(signed)
        tampered[40] ^= 0x01
        with self.assertRaisesRegex(UnblockError, 'apk_signature_failed'):
            cable_install.verify_apk_bytes(bytes(tampered), abi='arm64-v8a', expected_cert_sha256=cert_sha)

    def test_v3_stripping_protection_enforced(self):
        raw, eocd = _build_base_zip('arm64-v8a')
        signed, cert_sha = _sign_zip(raw, eocd, self.rsa_key, self.rsa_cert,
                                     include_v2=True, include_v3=False, strip_attr=True)
        with self.assertRaisesRegex(UnblockError, 'apk_signature_failed'):
            cable_install.verify_apk_bytes(signed, abi='arm64-v8a', expected_cert_sha256=cert_sha)

    def test_multiple_signers_and_missing_abi_rejected(self):
        raw, eocd = _build_base_zip('arm64-v8a')
        signed_multi, cert_sha = _sign_zip(raw, eocd, self.rsa_key, self.rsa_cert, extra_signer=True)
        with self.assertRaisesRegex(UnblockError, 'apk_signature_failed'):
            cable_install.verify_apk_bytes(signed_multi, abi='arm64-v8a', expected_cert_sha256=cert_sha)

        raw_no_lib, eocd_no_lib = _build_base_zip('arm64-v8a', include_lib=False)
        signed_no_lib, cert_sha = _sign_zip(raw_no_lib, eocd_no_lib, self.rsa_key, self.rsa_cert)
        with self.assertRaisesRegex(UnblockError, 'invalid_apk'):
            cable_install.verify_apk_bytes(signed_no_lib, abi='arm64-v8a', expected_cert_sha256=cert_sha)

    def test_v31_block_rejected(self):
        raw, eocd = _build_base_zip('arm64-v8a')
        foreign_signed, _ = _sign_zip(raw, eocd, self.ec_key, self.ec_cert,
                                      alg_id=0x0201, include_v2=False, include_v3=True, min_sdk=33)
        sig_off, cd_off, _ = cable_install._find_zip_sections(foreign_signed)
        foreign_v3 = cable_install._parse_sig_block_pairs(foreign_signed, sig_off, cd_off)[cable_install._SIG_V3_ID]
        signed, cert_sha = _sign_zip(raw, eocd, self.rsa_key, self.rsa_cert,
                                     include_v2=True, include_v3=True,
                                     extra_pairs=((cable_install._SIG_V31_ID, foreign_v3),))
        with self.assertRaisesRegex(UnblockError, 'apk_signature_failed'):
            cable_install.verify_apk_bytes(signed, abi='arm64-v8a', expected_cert_sha256=cert_sha)


@unittest.skipUnless(os.name == 'posix', 'fake adb uses a POSIX executable')
class CableProbeAndInstallTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='pwb-cable-test-'))).resolve()
        self.adb = self.home / 'adb'
        self.adb.write_text('#!/bin/sh\nexec ' + shlex.quote(sys.executable) +
                            ' -I -S -c ' + shlex.quote(_FAKE_ADB) + ' "$0" "$@"\n')
        self.adb.chmod(0o700)
        self.calls = self.home / 'calls'
        self.server_protocol = 41
        self.enterContext(patch.object(cable_install, '_probe_server', side_effect=lambda timeout=3.0: self.server_protocol))
        self.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.rsa_cert = _make_cert(self.rsa_key)
        self.enterContext(patch.object(cable_install, 'ANDROID_CERT_SHA256',
                                       hashlib.sha256(self.rsa_cert.public_bytes(serialization.Encoding.DER)).hexdigest()))
        self.set_state()

    def set_state(self, **overrides):
        base = {
            'devices': ['SER123 device usb:1-2 transport_id:8'],
            'serial': 'SER123',
            'devpath': 'usb:1-2',
            'fingerprint': 'brand/model/1:14/REL',
            'sdk': 34,
            'release': '14',
            'model': 'Pixel Test',
            'abilist': 'arm64-v8a,armeabi-v7a',
            'user': 0,
            'installed_before': None,
            'installed_after': 4001001,
        }
        base.update(overrides)
        (self.home / 'state.json').write_text(json.dumps(base))

    def signed_apk(self, abi: str = 'arm64-v8a') -> bytes:
        raw, eocd = _build_base_zip(abi)
        signed, _ = _sign_zip(raw, eocd, self.rsa_key, self.rsa_cert)
        return signed

    def test_no_adb_returns_google_url(self):
        result = cable_install.probe(version='4.1.1', find=lambda: None)
        self.assertEqual(result.state, 'no_adb')
        self.assertEqual(result.download_url, cable_install.PLATFORM_TOOLS_URL)

    def test_find_adb_in_downloads_requires_safe_permissions(self):
        folder = self.home / 'fake-home' / 'Downloads' / 'platform-tools'
        folder.mkdir(parents=True)
        folder.chmod(0o755)
        adb = folder / 'adb-test-pwb'
        adb.write_text('#!/bin/sh\nexit 0\n')
        adb.chmod(0o755)
        env = {'HOME': str(self.home / 'fake-home'), 'PATH': ''}
        with patch.dict(os.environ, env, clear=True), \
                patch.object(cable_install, '_adb_filename', return_value='adb-test-pwb'):
            self.assertEqual(cable_install.find_adb(), adb.resolve())
            # Windows puts what it extracts into a folder with the name of the archive.
            system = {'darwin': 'darwin', 'win32': 'windows'}.get(sys.platform, 'linux')
            around = folder.parent / f'platform-tools-latest-{system}'
            around.mkdir()
            folder.rename(around / 'platform-tools')
            self.assertEqual(cable_install.find_adb(), (around / 'platform-tools' / 'adb-test-pwb').resolve())
            (around / 'platform-tools').rename(folder)

            adb.chmod(0o757)
            self.assertIsNone(cable_install.find_adb())
            adb.chmod(0o755)

            folder.chmod(0o777)
            self.assertIsNone(cable_install.find_adb())
            folder.chmod(0o755)

            with patch.object(os, 'geteuid', return_value=adb.lstat().st_uid + 1):
                self.assertIsNone(cable_install.find_adb())

            real_adb = self.home / 'real-adb-test-pwb'
            adb.rename(real_adb)
            adb.symlink_to(real_adb)
            self.assertIsNone(cable_install.find_adb())

    def test_old_adb_and_version_mismatch(self):
        self.set_state(version_bad=True)
        self.assertEqual(cable_install.probe(version='4.1.1', find=lambda: self.adb).code, 'unsupported_adb')
        self.set_state()
        self.server_protocol = 40
        res = cable_install.probe(version='4.1.1', find=lambda: self.adb)
        self.assertEqual((res.state, res.code), ('failed', 'adb_server_version_mismatch'))
        self.assertNotIn('start-server', self.calls.read_text())

    def test_start_server_when_not_running(self):
        answers = iter([None, 41, 41, 41, 41, 41, 41, 41, 41, 41, 41, 41])
        with patch.object(cable_install, '_probe_server', side_effect=lambda timeout=3.0: next(answers, 41)):
            res = cable_install.probe(version='4.1.1', find=lambda: self.adb)
        self.assertEqual(res.state, 'ready')
        self.assertTrue((self.home / 'server_started').exists())

    def test_probe_states(self):
        self.set_state(devices=[])
        self.assertEqual(cable_install.probe(version='4.1.1', find=lambda: self.adb).state, 'no_phone')

        self.set_state(devices=['emulator-5554 device transport_id:1', '192.168.1.5:5555 device transport_id:2'])
        self.assertEqual(cable_install.probe(version='4.1.1', find=lambda: self.adb).state, 'no_phone')

        self.set_state(devices=['SER123 device usb:1-2 transport_id:8'], devpath='unknown')
        self.assertEqual(cable_install.probe(version='4.1.1', find=lambda: self.adb).state, 'no_phone')

        self.set_state(devices=['SER123 unauthorized usb:1-2 transport_id:8'])
        self.assertEqual(cable_install.probe(version='4.1.1', find=lambda: self.adb).state, 'unauthorized')

        self.set_state(devices=['SER1 device usb:1-1 transport_id:1', 'SER2 device usb:1-2 transport_id:2'])
        multi = cable_install.probe(version='4.1.1', find=lambda: self.adb)
        self.assertEqual((multi.state, multi.count), ('multiple_phones', 2))

        self.set_state(devices=['SER123 offline usb:1-2 transport_id:8'])
        offline = cable_install.probe(version='4.1.1', find=lambda: self.adb)
        self.assertEqual((offline.state, offline.code), ('failed', 'device_offline'))

        self.set_state(user=10)
        self.assertEqual(cable_install.probe(version='4.1.1', find=lambda: self.adb).code, 'primary_user_required')

        self.set_state(sdk=25, release='7.1.1')
        old = cable_install.probe(version='4.1.1', find=lambda: self.adb)
        self.assertEqual((old.state, old.sdk_int), ('android_too_old', 25))
        for sdk, release in ((26, '8.0.0'), (28, '9')):
            self.set_state(sdk=sdk, release=release)
            self.assertNotEqual(cable_install.probe(version='4.1.1', find=lambda: self.adb).state, 'android_too_old')

        self.set_state(abilist='mips')
        self.assertEqual(cable_install.probe(version='4.1.1', find=lambda: self.adb).code, 'unsupported_abi')

        self.set_state(installed_before=4001001)
        same = cable_install.probe(version='4.1.1', find=lambda: self.adb)
        self.assertEqual((same.state, same.newer), ('already_installed', False))

        self.set_state(installed_before=4002000)
        newer = cable_install.probe(version='4.1.1', find=lambda: self.adb)
        self.assertEqual((newer.state, newer.newer), ('already_installed', True))

    def test_abi_selection_and_serial_hidden_from_public(self):
        for abilist, expected_abi, expected_apk in (
            ('arm64-v8a,armeabi-v7a', 'arm64-v8a', 'workbench-vpn-4.1.1-android-arm64.apk'),
            ('armeabi-v7a,armeabi', 'armeabi-v7a', 'workbench-vpn-4.1.1-android-armv7.apk'),
            ('x86_64,x86', 'x86_64', 'workbench-vpn-4.1.1-android-x86_64.apk'),
        ):
            with self.subTest(abilist=abilist):
                self.set_state(abilist=abilist)
                res = cable_install.probe(version='4.1.1', find=lambda: self.adb)
                self.assertEqual((res.state, res.abi, res.apk_name), ('ready', expected_abi, expected_apk))
                pub = json.dumps(res.public())
                self.assertNotIn('SER123', pub)
                self.assertNotIn('brand/model', pub)

    def test_fresh_install_update_and_launch_failure(self):
        apk = self.signed_apk('arm64-v8a')
        self.set_state(installed_before=None, installed_after=4001001)
        plan = cable_install.probe(version='4.1.1', find=lambda: self.adb).plan
        stages = []
        result = cable_install.install_apk(plan, apk, progress=stages.append)
        self.assertEqual(result['installed'], True)
        self.assertEqual(result['action'], 'install')
        self.assertEqual(result['launched'], True)
        self.assertEqual(stages, [2, 3, 4])
        self.assertEqual(int((self.home / 'received_len').read_text()), len(apk))
        calls = self.calls.read_text()
        self.assertIn('install -R --user 0', calls)
        self.assertIn('am start --user 0 -n org.proxyworkbench.vpn/.MainActivity', calls)
        self.assertNotIn('uninstall', calls)

        # Update uses -r and still succeeds even if am start fails.
        (self.home / 'installed').unlink()
        self.set_state(installed_before=4000000, installed_after=4001001, launch_fail=True)
        plan = cable_install.probe(version='4.1.1', find=lambda: self.adb).plan
        result = cable_install.install_apk(plan, apk)
        self.assertEqual((result['installed'], result['action'], result['launched']), (True, 'update', False))
        self.assertIn('install -r --user 0', self.calls.read_text())

    def test_android_8_and_9_get_only_the_words_that_they_know(self):
        apk = self.signed_apk('arm64-v8a')
        for sdk, before, words in ((26, None, 'install --user 0'), (27, 4000000, 'install -r --user 0'),
                                   (28, None, 'install -R --user 0'), (29, None, 'install -R --user 0')):
            with self.subTest(sdk=sdk):
                (self.home / 'installed').unlink(missing_ok=True)
                self.calls.write_text('')
                self.set_state(sdk=sdk, installed_before=before, installed_after=4001001)
                plan = cable_install.probe(version='4.1.1', find=lambda: self.adb).plan
                self.assertTrue(cable_install.install_apk(plan, apk)['installed'])
                call, = (line for line in self.calls.read_text().splitlines() if ' install ' in line)
                self.assertIn(words + f' -S {len(apk)}', call)
                self.assertFalse(call.rstrip().endswith(' -'))      # Android takes it for an unknown option and refuses.

    def test_install_refusals_never_uninstall(self):
        apk = self.signed_apk('arm64-v8a')
        for android_err, code in (
            ('INSTALL_FAILED_UPDATE_INCOMPATIBLE', 'incompatible_update'),
            ('INSTALL_FAILED_INSUFFICIENT_STORAGE', 'insufficient_storage'),
            ('INSTALL_FAILED_USER_RESTRICTED', 'device_policy_refused'),
            ('INSTALL_FAILED_ABORTED', 'installation_cancelled'),
        ):
            with self.subTest(android_err=android_err):
                self.set_state(install_failure=android_err)
                plan = cable_install.probe(version='4.1.1', find=lambda: self.adb).plan
                with self.assertRaisesRegex(UnblockError, code):
                    cable_install.install_apk(plan, apk)
        self.assertNotIn('uninstall', self.calls.read_text())

    def test_device_changed_rejected(self):
        apk = self.signed_apk('arm64-v8a')
        self.set_state(swap_fp=True)
        plan = cable_install.probe(version='4.1.1', find=lambda: self.adb).plan
        with self.assertRaisesRegex(UnblockError, 'device_changed'):
            cable_install.install_apk(plan, apk)


class CableApiTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name).resolve()
        self.server = gui.make_server(self.data)
        thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.app = self.server.app
        self.host = SimpleNamespace(server=self.server, app=self.app, _quitting=False)
        self.app._unblock = self.panel = service.Panel(self.host)
        self.panel.service.manager = runtime._Manager(None, self.data / 'proxy', None, None)

        def finish():
            self.server.shutdown()
            thread.join(5)
            self.app.close()
            self.server.server_close()
        self.addCleanup(finish)
        self.origin = f'http://127.0.0.1:{self.server.server_port}'
        self.headers = {
            'Content-Type': 'application/json', 'Origin': self.origin, 'X-Workbench-Request': 'gui',
            'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin', 'Sec-Fetch-Dest': 'empty'}
        _, reply = self.send({}, path='/api/session')
        self.headers['X-Workbench-Session'] = reply['session']

    def send(self, body, *, path='/api/unblock', **changes):
        headers = {name: value for name, value in {**self.headers, **changes}.items() if value is not None}
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=20)
        try:
            conn.request('POST', path, json.dumps(body), headers)
            resp = conn.getresponse()
            raw = resp.read()
        finally:
            conn.close()
        return resp.status, json.loads(raw)

    def test_requires_session_and_same_origin(self):
        for changes in ({'X-Workbench-Session': None}, {'Origin': 'https://example.org'}, {'X-Workbench-Request': None}):
            with self.subTest(changes=list(changes)):
                self.assertEqual(self.send({'action': 'cable.status'}, **changes)[0], 403)

    def _wait_job(self, started):
        self.assertTrue(started['ok'])
        job_id = started['job']
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            _, st = self.send({'action': 'state'})
            job = next((row for row in st['jobs'] if row['id'] == job_id), None)
            if job and job['state'] != 'running':
                return job
            time.sleep(0.05)
        self.fail(f'job {job_id} did not finish')

    def test_status_never_downloads_and_install_requires_confirm(self):
        plan = cable_install.CablePlan(
            serial='SER1', transport='8', fingerprint='f' * 64, abi='arm64-v8a',
            apk_name='workbench-vpn-4.1.1-android-arm64.apk', version='4.1.1',
            target_version_code=4001001, installed_version_code=None,
            adb_path=Path('/usr/bin/adb'), adb_stamp=(1, 2, 1, 10, 1, 1), protocol=41,
        )
        ready = cable_install.ProbeResult(
            state='ready', action='install', abi=plan.abi, apk_name=plan.apk_name,
            version=plan.version, model='Pixel', android_version='14', plan=plan,
        )
        with patch.object(cable_install, 'probe', return_value=ready), \
                patch.object(handoff, 'download') as mock_dl:
            status, reply = self.send({'action': 'cable.status'})
            self.assertEqual((status, reply['ok'], reply['state']), (200, True, 'ready'))
            token = reply['confirm']
            mock_dl.assert_not_called()

            # Repeated poll keeps the same token for the unchanged phone.
            _, reply2 = self.send({'action': 'cable.status'})
            self.assertEqual(reply2['confirm'], token)

        # Missing or wrong token rejected.
        bad_missing = self._wait_job(self.send({'action': 'cable.install'})[1])
        self.assertEqual((bad_missing['state'], bad_missing['code']), ('failed', 'confirm_required'))
        bad_wrong = self._wait_job(self.send({'action': 'cable.install', 'confirm': 'bad'})[1])
        self.assertEqual((bad_wrong['state'], bad_wrong['code']), ('failed', 'confirm_expired'))

        # Valid token downloads once, verifies, installs and launches.
        fake_item = SimpleNamespace(read=lambda: b'apk-bytes')
        fake_dl = SimpleNamespace(item=fake_item)
        with patch.object(handoff, 'download', return_value=fake_dl) as mock_dl, \
                patch.object(cable_install, 'verify_apk_bytes') as mock_verify, \
                patch.object(cable_install, 'install_apk',
                             return_value={'installed': True, 'action': 'install', 'version': '4.1.1',
                                           'abi': 'arm64-v8a', 'apk_name': plan.apk_name, 'launched': True}):
            job = self._wait_job(self.send({'action': 'cable.install', 'confirm': token})[1])
            self.assertEqual(job['state'], 'done')
            self.assertEqual(job['result']['installed'], True)
            self.assertEqual(job['result']['launched'], True)
            mock_dl.assert_called_once()
            mock_verify.assert_called_once()

        # Replaying the consumed token fails.
        replayed = self._wait_job(self.send({'action': 'cable.install', 'confirm': token})[1])
        self.assertEqual((replayed['state'], replayed['code']), ('failed', 'confirm_expired'))


if __name__ == '__main__':
    unittest.main()
