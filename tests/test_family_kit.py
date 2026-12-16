"""Offline family handover. Only synthetic Android, core and profile bytes."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import mobile_kit, offline_kit, vpn_distribution
from tests.offline_guard import offline_network
from tests.test_mobile_kit138 import fixture
from tests.test_offline_kit import VERSION, body, pack, sha


# The only substitution in the CLI process is the packaged synthetic release.
CLI = """
from pathlib import Path
from proxy_workbench import __main__, vpn_distribution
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
        self.assertEqual(result.returncode, int(code != 'ok'))
        self.assertNotIn(str(home).encode(), result.stdout)
        self.assertNotIn(b'PRIVATE', result.stdout)
        doc = json.loads(result.stdout)
        self.assertEqual(doc['code'], code)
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
