"""What the checks of other applications share: pinned programs, the page that only the server can reach, and the keys."""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PINS = json.loads((HERE / 'pins.json').read_text('utf-8'))
#: An address of the sink for stray questions, AS112 (RFC 7535). Applications must take it for a place in the internet:
#: addresses of documentation go past the VPN in v2rayNG. The machines of the check drop it, so nobody there is asked.
PAGE = '192.31.196.80'
WORDS = 'through the server'


def fetch(name, system, folder):
    """The pinned file of another project, checked. It is never run before its SHA-256 is right."""
    url, digest = PINS[name][system]
    path = Path(folder) / url.rpartition('/')[2]
    if not path.exists():
        subprocess.run(['curl', '-q', '-fsSL', '--proto', '=https', '--retry', '4', '-o', str(path), url], check=True)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise SystemExit(f'SHA-256 mismatch: {path.name}')
    return path


def program(name, system, folder):
    """The one program inside an archive, by its name and not by its path."""
    archive, suffix = fetch(name, system, folder), '.exe' if system == 'windows' else ''
    target = Path(folder) / f'{name}{suffix}'
    if target.exists():                 # Windows does not let anybody write over a program that runs.
        return target
    if archive.suffix == '.zip':
        with zipfile.ZipFile(archive) as packed:
            member = next(item for item in packed.namelist() if item.lower().endswith('.exe') and name in item.lower()
                          or not suffix and item.rpartition('/')[2] == name)
            body = packed.read(member)
    elif archive.name.endswith('.tar.gz'):
        with tarfile.open(fileobj=io.BytesIO(archive.read_bytes())) as packed:
            member = next(item for item in packed if item.isfile() and item.name.rpartition('/')[2] == name)
            body = packed.extractfile(member).read()
    else:
        body = gzip.decompress(archive.read_bytes())
    target.write_bytes(body)
    target.chmod(0o755)
    return target


class Owner:
    """The application of the person who owns the server, by its commands."""

    def __init__(self, data):
        self.data = str(data)

    def run(self, *words, given=None, timeout=420):
        done = subprocess.run([sys.executable, '-m', 'proxy_workbench', 'unblock', *words, '--data', self.data, '--json'],
                              input=given, capture_output=True, text=True, encoding='utf-8', timeout=timeout, cwd=ROOT,
                              env=dict(os.environ, PYTHONUTF8='1', PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring'))
        lines = [line for line in done.stdout.splitlines() if line.startswith('{')]
        reply = json.loads(lines[-1]) if lines else {}
        if done.returncode or not reply.get('ok'):
            # No key is in here: the answers of a failure have a code only.
            raise SystemExit(f'unblock {words[0]} {words[1] if len(words) > 1 else ""}: {reply.get("code") or done.stderr[-800:]} {reply.get("detail") or ""}')
        return reply

    def keys(self):
        return self.run('list')['nodes']

    def give(self, ident, client):
        """What the window shows when this key is handed to this application, or the reason why it is not."""
        try:
            return self.run('share', ident, '--client', client)
        except SystemExit as refused:
            return dict(links=None, qr_svg=None, file=None, deeplink=None, refused=str(refused))


def picture(text, path):
    """The code of our window as a picture, white frame and all."""
    import numpy
    from proxy_workbench.unblock.sharing import share
    rows = numpy.array(share.qr_matrix(text), dtype=bool)
    framed = numpy.pad(rows, 4, constant_values=False)
    image = numpy.where(framed, 0, 255).astype('uint8').repeat(8, 0).repeat(8, 1)
    import cv2
    cv2.imwrite(str(path), image)
    return path


def read_picture(path):
    """The text that somebody else's reader finds in the picture."""
    import cv2
    return cv2.QRCodeDetector().detectAndDecode(cv2.imread(str(path)))[0]
