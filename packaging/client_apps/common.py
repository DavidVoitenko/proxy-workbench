"""What the checks of other applications share: pinned programs, the page that only the server can reach, and the keys."""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tarfile
import zipfile
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PINS = json.loads((HERE / 'pins.json').read_text('utf-8'))
#: It has to look like a place in the internet: v2rayNG sends addresses of documentation and every other special network past
#: the VPN by its own rules. This one is in a network that is not open to the public, and the machines of the check drop it,
#: so nobody there is asked. Only the own server has it, on its loopback interface.
PAGE = '11.11.11.80'
PORT = 8088                             # Windows keeps port 80 for itself.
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


def _rows(text):
    """The code of our window as bytes of a grey picture, white frame and all: (width, rows)."""
    from proxy_workbench.unblock.sharing import share
    matrix = share.qr_matrix(text)
    white, scale = [False] * (len(matrix) + 8), 8
    framed = [white] * 4 + [[False] * 4 + row + [False] * 4 for row in matrix] + [white] * 4
    lines = [b''.join((b'\0' if dark else b'\xff') * scale for dark in row) for row in framed]
    return len(white) * scale, [line for line in lines for _ in range(scale)]


def picture(text, path):
    """The same as a PNG file, for the gallery of a phone."""
    width, rows = _rows(text)

    def part(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    Path(path).write_bytes(b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', width, len(rows), 8, 0, 0, 0, 0))
                           + part(b'IDAT', zlib.compress(b''.join(b'\0' + row for row in rows))) + part(b'IEND', b''))
    return path


def read_picture(text):
    """What ZXing finds in the picture of this text. Many applications on phones have the same reader."""
    import numpy
    import zxingcpp
    width, rows = _rows(text)
    found = zxingcpp.read_barcodes(numpy.frombuffer(b''.join(rows), dtype='uint8').reshape(len(rows), width))
    return found[0].text if len(found) == 1 else None
