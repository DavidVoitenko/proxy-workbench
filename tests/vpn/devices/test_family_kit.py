"""Offline family handover. Only synthetic Android, core and profile bytes."""
from contextlib import contextmanager
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import family_kit, mobile_kit
from proxy_workbench.delivery import offline_delivery, offline_kit
from proxy_workbench.base import paths
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network
from tests.vpn.devices.test_mobile_kit138 import fixture
from tests.delivery.test_offline_kit import VERSION, body, pack, sha


# The only substitution in the CLI process is the packaged synthetic release.
CLI = """
from pathlib import Path
from proxy_workbench import __main__; from proxy_workbench.vpn import distribution as vpn_distribution
vpn_distribution._MANIFEST = Path.home() / 'pins.json'
raise SystemExit(__main__.main())
"""

# Read the PDF as the recipient would. The QR comes from the rasterized page,
# not the printable HTML or the JSON receipt.
SCAN = """
import PDFKit
import CoreImage
let pdf = PDFDocument(url: URL(fileURLWithPath: CommandLine.arguments[1]))!
let page = pdf.page(at: 0)!
let thumb = page.thumbnail(of: NSSize(width: 1300, height: 1900), for: .mediaBox)
let image = CIImage(data: thumb.tiffRepresentation!)!
let detector = CIDetector(ofType: CIDetectorTypeQRCode, context: nil,
                          options: [CIDetectorAccuracy: CIDetectorAccuracyHigh])!
let codes = detector.features(in: image).compactMap { ($0 as? CIQRCodeFeature)?.messageString }
let result: [String: Any] = ["pages": pdf.pageCount, "text": pdf.string!, "codes": codes]
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: result))
"""


def sources(home, label):
    apk, license_file = home / 'demo.apk', home / 'license.txt'
    apk.write_bytes(fixture())
    license_file.write_text('Public test license.\n', encoding='utf-8')
    digest = sha(apk.read_bytes())
    mobile = mobile_kit.create(home / 'android', apk=apk, apk_sha256=digest, name=label,
                               version='1.0', source_url='https://example.invalid/source',
                               license_id='LicenseRef-Test', license_file=license_file,
                               confirm_redistribution=True)
    targets = {}
    for target in offline_kit.PLATFORMS:
        member = f'mihomo-{target}.exe' if target.startswith('windows-') else None
        name = f'mihomo-{target}-{VERSION}.' + ('zip' if member else 'gz')
        archive = pack(target)
        targets[target] = dict(archive=name, archive_size=len(archive), archive_sha256=sha(archive),
                               size=len(body(target)), sha256=sha(body(target)), member=member)
        if target == 'linux-amd64':
            (home / 'archive.gz').write_bytes(archive)
    pins = home / 'pins.json'
    pins.write_text(json.dumps(dict(version=VERSION, targets=targets)), encoding='ascii')
    with patch.object(vpn_distribution, '_MANIFEST', pins):
        offline_kit.create(home / 'cores', [home / 'archive.gz'])
    return digest, mobile['manifest_sha256']


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private Windows mkdir support')
class FamilyKit(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def cli(self, home, *args, password='', code='ok'):
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
        result = subprocess.run([sys.executable, '-c', CLI, 'family-kit', *map(str, args)],
                                env=env, input=(password + '\n').encode(), capture_output=True, timeout=60)
        self.assertEqual(result.stderr, b'')
        self.assertNotIn(str(home).encode(), result.stdout)
        self.assertNotIn(b'PRIVATE', result.stdout)
        doc = json.loads(result.stdout)
        self.assertEqual(doc['code'], code)
        self.assertEqual(result.returncode, int(code != 'ok'))
        self.assertEqual(doc['ok'], code == 'ok')
        return doc

    def scan(self, pdf):
        result = subprocess.run(['/usr/bin/swift', '-', str(pdf)], input=SCAN.encode(),
                                capture_output=True, check=True, timeout=240)
        return json.loads(result.stdout)

    def transfer(self, label, *, pdf):
        sender, recipient = self.root / label, self.root / ('recipient ' + label)
        sender.mkdir()
        recipient.mkdir()
        apk, mobile = sources(sender, label)
        shutil.copyfile(sender / 'pins.json', recipient / 'pins.json')
        profile = sender / 'PRIVATE.json'
        profile.write_text(json.dumps({'route': {}, 'outbounds': [{'type': 'direct', 'tag': 'PRIVATE ' + label}]},
                                      ensure_ascii=False) + '\n', encoding='utf-8')
        password = 'PRIVATE test ' + label
        source = sender / 'transfer'
        receipt = self.cli(sender, 'create', '--kit', source, '--apk-sha256', apk,
                           '--mobile-kit', sender / 'android', '--offline-kit', sender / 'cores',
                           '--mobile-manifest-sha256', mobile, '--profile', profile,
                           '--profile-format', 'sing-box', '--confirm-profile', '--passphrase-stdin',
                           '--pdf-guide' if pdf else '--print-guide', password=password)
        transfer = recipient / 'handover'
        if pdf:
            shutil.copytree(source, transfer)
            self.assertEqual({p.name for p in transfer.iterdir()}, {'kit', 'PRINT.pdf'})
            self.assertFalse(receipt['pdf_requires_print'])
            folder = transfer / receipt['kit_subdirectory']
        else:
            # Exercise the same directory boundary without a browser in the default suite.
            folder = shutil.copytree(source, transfer / 'kit')
            (transfer / 'PRINT.pdf').write_bytes(b'outside the verified inventory')
        digest = receipt['manifest_sha256']
        self.assertEqual(sha((folder / 'FAMILY-KIT.json').read_bytes()), digest)
        common = ['--kit', folder, '--apk-sha256', apk]
        verified = self.cli(recipient, 'verify', *common, '--manifest-sha256', digest)
        self.assertTrue(verified['encrypted_profile'])
        ticket = 'PWBFAMILY1-' + digest
        self.assertIn(ticket, (folder / 'PRINT.html').read_text(encoding='utf-8'))
        for path in folder.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'PRIVATE test ', path.read_bytes())
                self.assertNotIn(b'PRIVATE ', path.read_bytes())
        if pdf:
            sheet = transfer / 'PRINT.pdf'
            self.assertEqual(sha(sheet.read_bytes()), receipt['pdf_sha256'])
            read = self.scan(sheet)
            self.assertEqual(read['pages'], 1)
            self.assertEqual(read['codes'], [ticket])
            for text in ('Проверка', 'Verification', apk, ticket, '--profile-into'):
                self.assertIn(text, read['text'])
            self.assertNotIn('PRIVATE', read['text'])
            ticket = read['codes'][0]
        receive = ['receive', *common, '--confirm-plaintext', '--passphrase-stdin']
        self.cli(recipient, *receive, '--scan', ticket, '--profile-into', transfer / 'private',
                 password=password, code='separate_destination_required')
        self.assertFalse((transfer / 'private').exists())
        target = recipient / 'private'
        self.cli(recipient, *receive, '--scan', 'PWBFAMILY1-' + '0' * 64, '--profile-into', target,
                 code='family_manifest_mismatch')
        self.cli(recipient, *receive, '--scan', ticket, '--profile-into', target,
                 password='PRIVATE incorrect', code='profile_unlock_failed')
        self.assertFalse(target.exists())
        received = self.cli(recipient, *receive, '--scan', ticket, '--profile-into', target, password=password)
        self.assertTrue(received['plaintext_written'])
        output = target / 'personal-device.json'
        self.assertEqual(list(target.iterdir()), [output])
        self.assertEqual(output.read_bytes(), profile.read_bytes())
        if os.name == 'posix':
            for path in (target, output):
                self.assertEqual(path.stat().st_mode & 0o077, 0)
        self.cli(recipient, 'verify', *common, '--manifest-sha256', digest)

    def test_receive(self):
        self.transfer('Sample client', pdf=False)

    @unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('WORKBENCH_FAMILY_PDF_TEST') == '1',
                         'opt in with local Playwright, Chromium and Swift on macOS')
    def test_pdf_handover(self):
        for label in ('Sample client', 'Тестовый клиент'):
            with self.subTest(label=label):
                self.transfer(label, pdf=True)


class FamilyKitFileStamp(unittest.TestCase):
    def test_windows_snapshot_time_across_lstat_and_fstat(self):
        payload = b'abc'
        digest = sha(payload)
        base = dict(st_dev=1, st_ino=2, st_nlink=1, st_size=len(payload),
                    st_mtime_ns=100, st_ctime_ns=200, st_birthtime_ns=200)
        lstat_info = SimpleNamespace(**base)
        fstat_info = SimpleNamespace(**dict(base, st_ctime_ns=300))

        class FakeStage:
            def __init__(self):
                self.dirs = []
                self.files = {}

            def mkdir(self, path):
                self.dirs.append(path)

            @contextmanager
            def write(self, path, *, sha256=None):
                buffer = io.BytesIO()
                yield buffer
                self.files[path] = (buffer.getvalue(), sha256)

        src = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (src / 'item.bin').write_bytes(payload)
        dst = src / 'out'
        current = fstat_info

        @contextmanager
        def fake_read(_path, *, private=True):
            yield io.BytesIO(payload), current

        with patch.object(paths, 'os', SimpleNamespace(name='nt')), \
                patch.object(vpn_distribution, '_read', fake_read):
            stamp = offline_delivery._file_stamp(lstat_info)
            self.assertEqual(offline_delivery._file_stamp(fstat_info), stamp)
            snapshot = (stamp, {'item.bin': ('file', *stamp)})
            stage = FakeStage()
            family_kit._copy_component(src, dst, snapshot, stage)
            self.assertEqual(stage.dirs, [dst])
            self.assertEqual(stage.files, {dst / 'item.bin': (payload, digest)})

            for field, value in (('st_dev', 9), ('st_ino', 9), ('st_nlink', 2),
                                 ('st_size', 4), ('st_mtime_ns', 101), ('st_birthtime_ns', 201)):
                with self.subTest(field=field):
                    current = SimpleNamespace(**dict(base, st_ctime_ns=300, **{field: value}))
                    self.assertNotEqual(offline_delivery._file_stamp(current), stamp)
                    with self.assertRaises(VpnError) as exc:
                        family_kit._copy_component(src, dst, snapshot, FakeStage())
                    self.assertEqual(exc.exception.code, 'changed_file')

            reads = iter((fstat_info, SimpleNamespace(**dict(base, st_ctime_ns=300, st_mtime_ns=101))))

            @contextmanager
            def changing_read(_path, *, private=True):
                yield io.BytesIO(payload), next(reads)

            out_stage = FakeStage()
            with patch.object(vpn_distribution, '_read', changing_read):
                with self.assertRaises(VpnError) as exc:
                    family_kit._copy_component(src, dst, snapshot, out_stage)
                self.assertEqual(exc.exception.code, 'changed_file')
            self.assertEqual(out_stage.files, {})

        with patch.object(paths, 'os', SimpleNamespace(name='posix')), \
                patch.object(vpn_distribution, '_read', fake_read):
            current = fstat_info
            posix_stamp = offline_delivery._file_stamp(lstat_info)
            self.assertEqual(posix_stamp, stamp)
            self.assertNotEqual(offline_delivery._file_stamp(fstat_info), posix_stamp)
            with self.assertRaises(VpnError) as exc:
                family_kit._copy_component(src, dst, (posix_stamp, {'item.bin': ('file', *posix_stamp)}), FakeStage())
            self.assertEqual(exc.exception.code, 'changed_file')
