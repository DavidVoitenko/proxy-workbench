"""The look at a release with Microsoft Defender: it has to prove itself, names a finding and never counts a failure as clean."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import release_checksums
    import scan_defender as check

NOW = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
SETUP = 'proxy-workbench-4.8.0-windows-x64-setup.exe'


class Imitation(check.Defender):
    """A scanner that finds a text in the bytes of a file, also below the ZIPs that it opens."""

    def __init__(self, *, blind=(), renewed='2027-01-02T09:00:00Z', words=(b'EICAR', b'BAD')):
        self.blind, self.renewed, self.words, self.seen, self.fails = blind, renewed, words, [], ()

    def renew(self):
        self.seen.append('renewed')

    def state(self):
        return dict(engine='1.1.1', signatures='1.443.12.0', renewed=self.renewed)

    def finds(self, path):
        path = Path(path)
        files = [path] if path.is_file() else [item for item in path.rglob('*') if item.is_file()]
        self.seen.append(path.name)
        if path.name in self.fails:
            raise check.ScanError('could not look')
        found = []
        for file in files:
            raw = file.read_bytes()
            if 'large' in self.blind and len(raw) > 1 << 19:
                continue
            while raw[:2] == b'PK' and 'zip' not in self.blind:
                with check.zipfile.ZipFile(io.BytesIO(raw)) as archive:
                    raw = archive.read(archive.namelist()[-1])
            found += [word.decode() for word in self.words if word in raw and word.decode() not in self.blind]
        return found


class Case(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.files = self.home / 'files'
        self.files.mkdir()
        for name in (SETUP, 'proxy-workbench-4.8.0-macos-arm64.dmg'):
            (self.files / name).write_bytes(b'good ' + name.encode())
        self.report = self.home / 'defender.json'

    def scan(self, defender, **options):
        out = io.StringIO()
        with patch.object(check, 'LARGE', 1 << 20), patch.object(check, 'Defender', return_value=defender), patch.object(check, 'seven_zip', return_value=None), \
                patch.dict(check.os.environ, {'GITHUB_STEP_SUMMARY': ''}), redirect_stdout(out):
            result = check.scan([self.files], self.report, now=NOW, **options)
        return result, out.getvalue()


class Scan(Case):
    def test_a_clean_release(self):
        result, said = self.scan(Imitation())
        self.assertTrue(result)
        report = json.loads(self.report.read_text())
        self.assertEqual((report['date'], report['signatures'], report['found']), ('2027-01-02T12:00:00Z', '1.443.12.0', []))
        self.assertEqual([row['name'] for row in report['files']], ['proxy-workbench-4.8.0-macos-arm64.dmg', SETUP])
        self.assertIn('2 files, nothing found', said)

    def test_a_finding_names_the_file_and_ends_the_release(self):
        (self.files / SETUP).write_bytes(b'BAD')
        result, said = self.scan(Imitation())
        self.assertFalse(result)
        self.assertIn(f'::error title=Microsoft Defender has found something in {SETUP}::BAD', said)
        self.assertEqual(json.loads(self.report.read_text())['found'], [dict(name=SETUP, threats=['BAD'])])
        with self.assertRaises(check.ScanError):
            check.read(self.report)             # Such a report is never good for the page or for the list.

    def test_a_scanner_that_sees_nothing_is_no_answer(self):
        for blind in (('EICAR',), ('zip',), ('large',)):
            with self.subTest(blind=blind), self.assertRaisesRegex(check.ScanError, 'does not work on this machine'):
                self.scan(Imitation(blind=blind))
        with self.assertRaisesRegex(check.ScanError, 'does not work'):        # It complains about everything.
            self.scan(Imitation(words=(b'Nothing', b'EICAR')))
        with self.assertRaisesRegex(check.ScanError, 'is from'):
            self.scan(Imitation(renewed='2026-12-30T12:00:00Z'))
        broken = Imitation()
        broken.fails = (SETUP,)
        with self.assertRaisesRegex(check.ScanError, 'could not look'):
            self.scan(broken)
        self.assertFalse(self.report.exists())
        (self.home / 'empty').mkdir()
        with self.assertRaisesRegex(check.ScanError, 'nothing in'):
            check.look(Imitation(), [self.home / 'empty'])

    def test_what_defender_says(self):
        defender, answers = check.Defender.__new__(check.Defender), []
        defender.program = 'MpCmdRun.exe'
        found = (2, 'Scan starting...\r\nThreat                  : Virus:DOS/EICAR_Test_File\r\nResources               : 1 total\r\n')
        for (code, text), expected in (((0, 'Scanning x found no threats.\r\n'), []), (found, ['Virus:DOS/EICAR_Test_File']),
                                       ((0, found[1]), ['Virus:DOS/EICAR_Test_File']),
                                       ((2, 'CmdTool: Failed with hr = 0x800106ba.'), None), ((1, ''), None)):
            with patch.object(check, 'run', side_effect=lambda *args: answers.append(args) or check.subprocess.CompletedProcess(args, code, text.encode())):
                if expected is None:
                    with self.assertRaisesRegex(check.ScanError, 'could not look'):
                        defender.finds('x')
                else:
                    self.assertEqual(defender.finds('x'), expected)
        # Without this word Defender leaves out whole disks on these machines and deletes what it finds.
        self.assertTrue(all('-DisableRemediation' in args for args in answers))

    def test_the_test_text_stands_nowhere_in_one_piece(self):
        whole = ''.join(check.TEST_TEXT)
        self.assertEqual(len(whole), 68)
        for path in (Path(check.__file__), Path(__file__)):
            self.assertNotIn(whole, path.read_text(encoding='utf-8'))

    def test_the_file_system_of_an_appimage(self):
        head = bytearray(64)
        head[:5] = b'\x7fELF\x02'
        head[40:48], head[58:60], head[60:62] = (100).to_bytes(8, 'little'), (64).to_bytes(2, 'little'), (2).to_bytes(2, 'little')
        image = self.home / 'x.AppImage'
        image.write_bytes(bytes(head) + bytes(228 - 64) + b'hsqs rest')
        self.assertEqual(check.file_system(image, self.home).read_bytes(), b'hsqs rest')
        image.write_bytes(b'#!/bin/sh\n' + bytes(64))
        with self.assertRaises(check.ScanError):
            check.file_system(image, self.home)

    def test_opened_packages_are_looked_at_from_the_inside(self):
        def unpack(path, folder, tool):
            (Path(folder) / 'inside').mkdir()
            (Path(folder) / 'inside' / 'program').write_bytes(b'BAD')
            return True

        with patch.object(check, 'unpack', unpack), redirect_stdout(io.StringIO()):
            rows, found = check.look(Imitation(), [self.files], tool='7z')
        self.assertEqual([row.get('opened') for row in rows], [True, None])
        self.assertEqual([row['name'] for row in found], ['proxy-workbench-4.8.0-macos-arm64.dmg'])


class Page(Case):
    def test_the_page_gets_the_date_and_only_for_these_files(self):
        self.scan(Imitation())
        config = self.home / '_config.yml'
        text = 'release:\n  version: "4.8.0"\n  defender:\n    version: ""\n    date: ""\n    signatures: ""\n    files: 0\n  checksums:\n    - "x"\n'
        config.write_text(text)
        self.assertEqual(check.page(self.report, config), '4.8.0')
        self.assertEqual(config.read_text(), text.replace('""', '"4.8.0"', 1).replace('date: ""', 'date: "2027-01-02"')
                         .replace('signatures: ""', 'signatures: "1.443.12.0"').replace('files: 0', 'files: 2'))
        site = (ROOT / 'docs/_config.yml').read_text(encoding='utf-8')
        self.assertRegex(site, r'(?m)^  defender:\n    version: "[0-9.]*"\n    date: "[0-9-]*"\n    signatures: "[0-9.]*"\n    files: \d+\n')
        layout = (ROOT / 'docs/_layouts/download.html').read_text(encoding='utf-8')
        self.assertIn('{%- if site.release.defender.version == version %}', layout)

    def test_the_common_list_waits_for_these_very_bytes(self):
        self.scan(Imitation())
        digests = {row['name']: row['sha256'] for row in json.loads(self.report.read_text())['files']}
        self.assertIsNone(check.same_files(self.report, digests))
        self.assertEqual(check.same_files(self.report, {**digests, 'new.exe': 'f' * 64}), 'new.exe')
        origin = release_checksums.origin
        command = ['v4.8.0', str(self.home / 'assets'), '--repo', origin.REPOSITORY, '--commit', 'a' * 40, '--scanned', str(self.report)]
        said = io.StringIO()
        with patch.object(origin, 'release_info', return_value=('a' * 40, {**digests, SETUP: '0' * 64})), \
                patch.object(origin, 'gh', side_effect=AssertionError('went on')), redirect_stderr(said), \
                patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
            self.assertEqual(release_checksums.main(command), 1)
        self.assertIn(SETUP, said.getvalue())

    def test_only_on_a_machine_of_github(self):
        with patch.dict(check.os.environ, {'RUNNER_ENVIRONMENT': ''}), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            check.main([str(self.files)])


if __name__ == '__main__':
    unittest.main()
