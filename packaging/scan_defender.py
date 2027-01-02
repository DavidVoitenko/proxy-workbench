"""Look at the finished files of a release with Microsoft Defender before people get them.

    python packaging/scan_defender.py FOLDER... [--result defender.json]     on a Windows machine of GitHub
    python packaging/scan_defender.py --page defender.json                   the line on the download page, at home

First Defender gets the newest data and has to prove itself: it must find the harmless test text that every scanner knows,
also inside of a ZIP in a ZIP, and must find nothing in an ordinary file. The machines of GitHub have most of Defender
switched off, and a scan that looks at nothing would be green for ever. Then it looks at every file by itself. A package of
macOS and Linux is opened for it as well, as far as 7-Zip can. A finding ends the release and names the file.

Defender runs with -DisableRemediation: it deletes nothing, looks into archives and leaves out no folder.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FORMAT = 'proxy-workbench-defender-v1'
#: The EICAR text in two parts. In one piece a scanner would report this very file on the computers of people.
TEST_TEXT = ('X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-', 'ANTIVIRUS-TEST-FILE!$H+H*')
#: Older data is no answer about a release of today.
FRESH = timedelta(days=2)
LARGE = 140 << 20
PACKAGES = ('.AppImage', '.dmg', '.deb', '.rpm')
SECONDS = 900


class ScanError(Exception):
    """Defender does not work here, or it has found something."""


def require(ok, message):
    if not ok:
        raise ScanError(message)


def run(*command, seconds=SECONDS):
    return subprocess.run([str(part) for part in command], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=seconds, check=False)


def words(done):
    return done.stdout.decode('utf-8', 'replace').replace('\0', '')


class Defender:
    def __init__(self, program=None):
        self.program = program or self._find()

    @staticmethod
    def _find():
        """The newest platform. The one in Program Files came with the system and can be years old."""
        platform = Path(os.environ['ProgramData']) / 'Microsoft' / 'Windows Defender' / 'Platform'
        found = [path for path in platform.glob('*/MpCmdRun.exe')] if platform.is_dir() else []
        found.sort(key=lambda path: [int(number) for number in re.findall(r'\d+', path.parent.name)])
        found.insert(0, Path(os.environ['ProgramFiles']) / 'Windows Defender' / 'MpCmdRun.exe')
        found = [path for path in found if path.is_file()]
        require(found, 'This Windows has no Microsoft Defender')
        return found[-1]

    def renew(self):
        """Newest data first. The second source is asked when the first one does not answer."""
        for source in ((), ('-MMPC',)):
            done = run(self.program, '-SignatureUpdate', *source)
            if done.returncode == 0:
                break
            print('Defender data:', words(done)[-400:], flush=True)
        self.program = self._find()         # An update can bring a new platform along.

    def state(self):
        script = ('$s = Get-MpComputerStatus; @{engine = $s.AMEngineVersion; signatures = $s.AntivirusSignatureVersion; '
                  'renewed = $s.AntivirusSignatureLastUpdated.ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")} | '
                  'ConvertTo-Json -Compress')
        shell = Path(os.environ['SystemRoot']) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
        done = run(shell, '-NoProfile', '-NonInteractive', '-Command', script, seconds=120)
        try:
            return json.loads(words(done).strip().splitlines()[-1])
        except (ValueError, IndexError):
            raise ScanError(f'Microsoft Defender does not tell its state: {words(done)[-400:]}') from None

    def finds(self, path):
        """The names of what Defender has found in a file or folder. An empty list means that it has looked and found nothing."""
        done = run(self.program, '-Scan', '-ScanType', '3', '-File', path, '-DisableRemediation')
        said = words(done)
        threats = sorted(set(re.findall(r'^Threat\s*:\s*(\S.*?)\s*$', said, re.M)))
        if done.returncode == 0 and not threats:
            return []
        require(threats, f'Microsoft Defender could not look at {Path(path).name} (code {done.returncode}): {said[-600:]}')
        return threats


def packed(content, name='test.com'):
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, content)
    return memory.getvalue()


def large(path, content):
    """A ZIP as large as our own ones, with the content at its very end. Some scanners leave such files out."""
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_STORED) as archive:
        with archive.open('noise.bin', 'w', force_zip64=True) as output:
            for _ in range(LARGE >> 20):
                output.write(os.urandom(1 << 20))
        archive.writestr('test.com', content)


def prove(defender, folder):
    """The test text has to be found in all four ways, and an ordinary file must stay without a finding."""
    test = ''.join(TEST_TEXT).encode('ascii')
    for name, content, expected in (('ordinary.txt', b'Nothing to see here.\r\n', False), ('test.com', test, True),
                                    ('test.zip', packed(test), True),
                                    ('test-inside.zip', packed(packed(test), 'test.zip'), True), ('test-large.zip', None, True)):
        path = Path(folder) / name
        if content is None:
            large(path, test)
        else:
            path.write_bytes(content)
        found = defender.finds(path)
        path.unlink(missing_ok=True)
        require(bool(found) is expected, f'Microsoft Defender does not work on this machine: {name} gave {found}')
    print(f'Microsoft Defender finds the test text, also in a ZIP inside of a ZIP and at the end of {LARGE >> 20} MB', flush=True)


def seven_zip():
    found = shutil.which('7z') or Path(os.environ.get('ProgramFiles', '')) / '7-Zip' / '7z.exe'
    return found if Path(found).is_file() else None


def file_system(image, folder):
    """The file system behind the small program at the beginning of an AppImage, as a file of its own."""
    with image.open('rb') as source:
        head = source.read(64)
        require(head[:5] == b'\x7fELF\x02' and len(head) == 64, f'{image.name} is no 64-bit AppImage')
        start = int.from_bytes(head[40:48], 'little') + int.from_bytes(head[58:60], 'little') * int.from_bytes(head[60:62], 'little')
        source.seek(start)
        target = Path(folder) / 'image.squashfs'
        with target.open('wb') as output:
            shutil.copyfileobj(source, output)
    return target


def unpack(path, folder, tool):
    """Open a package of another system for Defender. False when 7-Zip does not know how."""
    source = file_system(path, folder) if path.name.endswith('.AppImage') else path
    target = Path(folder) / 'inside'
    for _ in range(3):          # A .deb holds data.tar, a .rpm a .cpio, and these hold the files.
        done = run(tool, 'x', '-y', f'-o{target}', source)
        if not target.is_dir() or not any(target.iterdir()):
            print(f'{path.name} stays closed: {words(done)[-200:].strip()}', flush=True)
            return False
        inner = [item for item in target.iterdir() if re.fullmatch(r'.*\.cpio|data(?:\.tar.*)?', item.name) and item.is_file()]
        if len(inner) != 1:
            return True
        source, target = inner[0], target / 'files'
    return True


def look(defender, folders, *, tool=None):
    """Every file by itself, so that a finding has a name. Returns the rows of the report."""
    rows, found = [], []
    for folder in folders:
        folder = Path(folder).resolve()     # Defender has a working folder of its own and would not find the file.
        files = sorted(path for path in folder.rglob('*') if path.is_file())
        require(files, f'There is nothing in {folder}')
        for path in files:
            name = path.relative_to(folder).as_posix()
            threats, opened = defender.finds(path), None
            if path.name.endswith(PACKAGES) and tool:
                with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
                    opened = unpack(path, temp, tool)
                    if opened:
                        threats += defender.finds(Path(temp) / 'inside')
            with path.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            rows.append(dict(name=name, sha256=digest, bytes=path.stat().st_size, **({} if opened is None else dict(opened=opened))))
            if threats:
                found.append(dict(name=name, threats=threats))
                print(f'::error title=Microsoft Defender has found something in {name}::{", ".join(threats)}. The release stops here.')
            print(f'{"FOUND" if threats else "clean"}  {name}{"" if opened is None else "  (opened)" if opened else "  (closed)"}', flush=True)
    return rows, found


def scan(folders, result=None, *, now=None):
    now = now or datetime.now(timezone.utc)
    defender = Defender()
    defender.renew()
    state = defender.state()
    renewed = datetime.fromisoformat(state['renewed'].replace('Z', '+00:00'))
    require(now - renewed < FRESH, f'The data of Microsoft Defender is from {state["renewed"]}')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        prove(defender, temp)
    rows, found = look(defender, folders, tool=seven_zip())
    report = dict(format=FORMAT, date=now.strftime('%Y-%m-%dT%H:%M:%SZ'), **state, files=rows, found=found)
    if result:
        Path(result).write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')
    line = (f'Microsoft Defender, {report["date"]}, data {state["signatures"]}: {len(rows)} files, '
            + ('nothing found' if not found else 'found something in ' + ', '.join(row['name'] for row in found)))
    print(line, flush=True)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as output:
            print(line + '\n', file=output)
    return not found


def read(path):
    """A report without a finding, and the version whose files it is about."""
    report = json.loads(Path(path).read_text(encoding='utf-8'))
    require(report.get('format') == FORMAT and report.get('found') == [] and report.get('files'), 'This report does not say that the files are clean')
    versions = {match[1] for row in report['files'] if (match := re.match(r'proxy-workbench-([0-9]+(?:\.[0-9]+){2})-windows-x64-setup\.exe', row['name']))}
    require(len(versions) == 1, 'This report is not about one release')
    return report, versions.pop()


def same_files(path, digests):
    """Whether these very files of the release were looked at. Names the first one that was not."""
    report, _ = read(path)
    seen = {row['name']: row['sha256'] for row in report['files']}
    return next((name for name in sorted(digests) if seen.get(name) != digests[name]), None)


def page(path, config=ROOT / 'docs' / '_config.yml'):
    """Write the date and the version of the data into the configuration of the website."""
    report, version = read(path)
    text = config.read_text(encoding='utf-8')
    block = (f'  defender:\n    version: "{version}"\n    date: "{report["date"][:10]}"\n'
             f'    signatures: "{report["signatures"]}"\n    files: {len(report["files"])}\n')
    require(re.fullmatch(r'[0-9.]{3,40}', report['signatures']) and re.fullmatch(r'\d{4}-\d\d-\d\d', report['date'][:10]), 'Unexpected report')
    text, count = re.subn(r'^  defender:\n(?:    .*\n)+', lambda _: block, text, flags=re.M)
    require(count == 1, '_config.yml has no place for the answer of Microsoft Defender')
    config.write_text(text, encoding='utf-8')
    return version


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument('folders', nargs='*', type=Path)
    parser.add_argument('--result', type=Path, metavar='FILE', help='write the report as JSON')
    parser.add_argument('--page', type=Path, metavar='REPORT', help='put the result of a release on the download page')
    args = parser.parse_args(argv)
    if bool(args.folders) == bool(args.page):
        parser.error('Name the folders to look at, or the report for the page')
    try:
        if args.page:
            print('The download page names the result for', page(args.page))
            return 0
        if sys.platform != 'win32' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
            parser.error('Only for a Windows machine of GitHub')
        return 0 if scan(args.folders, args.result) else 1
    except (ScanError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(f'::error title=Microsoft Defender did not look at the files::{str(error).splitlines()[0]}', flush=True)
        print(error, file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
