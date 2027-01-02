"""A finished program updates itself while GitHub is closed: from the spare places, and from a file without internet.

    python packaging/native_checks/spare_update.py make --release release --fresh fresh.txt --out trial
    python packaging/native_checks/spare_update.py before --trial trial
    python packaging/native_checks/spare_update.py places PROGRAM --trial trial
    python packaging/native_checks/spare_update.py file PROGRAM --trial trial
    python packaging/native_checks/spare_update.py open --trial trial

`make` runs on Linux. It cuts the real files of a published release, signs the note and the file without internet with a key
that it throws away at once, and makes the certificates of three pretended places. `before` changes this checkout: the
program gets an older number, that key beside the real one, and the authority of the pretended places. Nothing else of it is
touched, so it asks the real addresses. `places` and `file` start the program that was built from it, the way a person does.

GitHub and the spare places are names in the hosts file that lead to this computer. Nobody listens there as GitHub. `open`
needs no build: it reads the file of half a gigabyte with the sources, without any network.

Only for the machines of GitHub, which are deleted afterwards. Nothing is published.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging'), str(Path(__file__).resolve().parent)]

from split_tun import disposable, require, wait  # noqa: E402

OLDER = '4.6.9'
COMMIT = 'c' * 40
PLACES = ('raw.githubusercontent.com', 'cdn.jsdelivr.net', 'proxyworkbench.com')
CLOSED = ('github.com', 'api.github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com')
PROJECT = 'DavidVoitenko/proxy-workbench'


def say(text):
    print(f'{datetime.datetime.now():%H:%M:%S}  {text}', flush=True)


# On one Linux machine ------------------------------------------------------------

def certificates(out):
    """An authority for a day and one certificate for the three places. The key of the authority is not kept."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    now = datetime.datetime.now(datetime.timezone.utc)

    def issue(name, key, issuer, signer, *extensions):
        made = (x509.CertificateBuilder().subject_name(name).issuer_name(issuer).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(hours=1))
                .not_valid_after(now + datetime.timedelta(days=2)))
        for extension, critical in extensions:
            made = made.add_extension(extension, critical)
        return made.sign(signer, hashes.SHA256())
    top, leaf = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    who = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Spare places, a check')])
    usage = dict(content_commitment=False, key_encipherment=False, data_encipherment=False, key_agreement=False,
                 encipher_only=False, decipher_only=False)
    authority = issue(who, top, who, top, (x509.BasicConstraints(ca=True, path_length=0), True),
                      (x509.KeyUsage(digital_signature=False, key_cert_sign=True, crl_sign=True, **usage), True),
                      (x509.SubjectKeyIdentifier.from_public_key(top.public_key()), False))
    server = issue(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, PLACES[0])]), leaf, who, top,
                   (x509.BasicConstraints(ca=False, path_length=None), True),
                   (x509.KeyUsage(digital_signature=True, key_cert_sign=False, crl_sign=False, **usage), True),
                   (x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False),
                   (x509.SubjectAlternativeName([x509.DNSName(name) for name in PLACES]), False),
                   (x509.AuthorityKeyIdentifier.from_issuer_public_key(top.public_key()), False))
    pem = serialization.Encoding.PEM
    (out / 'authority.pem').write_bytes(authority.public_bytes(pem))
    (out / 'place.pem').write_bytes(server.public_bytes(pem) + leaf.private_bytes(
        pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))


def make(release, fresh, out):
    """The same steps as spare-places.yml, with a key of its own in the place of that of the project."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from proxy_workbench.unblock.nodes import signed_list
    import spare_places as tool

    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes_raw().hex()
    signed_list.KEYS = (signed_list.KEYS[0], public)
    version = next(path.name for path in release.glob('workbench-vpn-*-android-arm64.apk')).split('-')[2]
    out.mkdir()
    pieces = out / 'pieces'
    plan = tool.cut(release, version, pieces)
    shutil.rmtree(pieces / f'v{version}')               # The check takes them out of the one file, see `Place`.
    raw = fresh.read_bytes()
    note = tool.sign(dict(action='publish', version=version, withdrawn=['4.6.5']), plan, COMMIT, None, raw, out / 'spare',
                     now=int(time.time()), signer=key.sign)
    tool.check(out / 'spare')
    with (out / 'one.pwpack').open('wb') as one:
        one.write((out / 'spare' / tool.HEAD).read_bytes() + raw)
        for name in sorted(name for name in note.files if name in tool.pack.platforms(version)):
            with (release / name).open('rb') as stream:
                shutil.copyfileobj(stream, one, 1 << 20)
    # The portable ZIP of Windows is no part of the one file, and no check here asks for it.
    (out / 'trial.json').write_text(json.dumps(dict(version=version, public=public)), encoding='utf-8')
    certificates(out)
    say(f'{version}: {(out / "one.pwpack").stat().st_size >> 20} MiB in one file, {len(note.files)} files in pieces')


# On each system --------------------------------------------------------------------

def before(trial):
    """Change this checkout, so that the program built from it is the one of the day before."""
    import certifi
    row = json.loads((trial / 'trial.json').read_text(encoding='utf-8'))
    for path, old, new in ((ROOT / 'proxy_workbench/base/branding.py', r'PRODUCT_VERSION = "[0-9.]+"', f'PRODUCT_VERSION = "{OLDER}"'),
                           (ROOT / 'pyproject.toml', r'(?m)^version = "[0-9.]+"', f'version = "{OLDER}"'),
                           (ROOT / 'proxy_workbench/unblock/nodes/signed_list.py', r"(KEYS = \('[0-9a-f]{64}',\s+')[0-9a-f]{64}", rf'\g<1>{row["public"]}')):
        text, count = re.subn(old, new, path.read_text(encoding='utf-8'))
        require(count == 1, 'source_changed', str(path))
        path.write_text(text, encoding='utf-8', newline='\n')
    with open(certifi.where(), 'ab') as bundle:
        bundle.write(b'\n' + (trial / 'authority.pem').read_bytes())
    say(f'This checkout is version {OLDER} now and knows the key of the trial')


def packed(trial):
    """{name: (offset, size)} of the installers inside of the one file."""
    from proxy_workbench.delivery import offline_pack as pack
    with (trial / 'one.pwpack').open('rb') as stream:
        line = stream.readline(1 << 16)
    files, at, rows = json.loads(line)['files'], len(line) + 64, {}
    for name in (pack._FRESH, *sorted(files.keys() - {pack._FRESH})):
        rows[name], at = (at, files[name]['size']), at + files[name]['size']
    return rows


@contextmanager
def places(trial):
    """The three places on this computer. One has the files, one the note alone, one has nothing. One answer is cut once."""
    from proxy_workbench.delivery import spare_note
    row = json.loads((trial / 'trial.json').read_text(encoding='utf-8'))
    note_raw, rows = (trial / 'spare/updates.json').read_bytes(), packed(trial)
    asked, cut = [], []

    class Place(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def do_GET(self):
            host, path = self.headers.get('Host', ''), self.path
            asked.append(host + path)
            body = None
            if (host, path) in ((PLACES[0], f'/{PROJECT}/spare/updates.json'), (PLACES[1], f'/gh/{PROJECT}@spare/updates.json')):
                body = note_raw
            piece = re.fullmatch(rf'/{PROJECT}/{COMMIT}/v{re.escape(row["version"])}/(.+?)(?:\.(\d\d))?', path)
            if host == PLACES[0] and piece and piece[1] in rows:
                start, size = rows[piece[1]]
                number = int(piece[2] or 1) - 1
                with (trial / 'one.pwpack').open('rb') as stream:
                    stream.seek(start + number * spare_note.PIECE)
                    body = stream.read(min(spare_note.PIECE, size - number * spare_note.PIECE) if piece[2] else size)
            self.send_response(200 if body is not None else 404)
            self.send_header('Content-Length', str(len(body or b'')))
            self.end_headers()
            if body is not None and piece and piece[2] == '02' and not cut:
                cut.append(path)
                self.wfile.write(body[:len(body) // 2])
                self.close_connection = True
                return
            self.wfile.write(body or b'')

        def log_message(self, *_):
            pass

    # macOS gives a low port to everybody, but only on all addresses at once.
    server = ThreadingHTTPServer(('' if sys.platform == 'darwin' else '127.0.0.1', 443), Place)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(trial / 'place.pem')
    server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield asked, cut
    finally:
        server.shutdown()
        server.server_close()


def close_github():
    """Names of GitHub and of the spare places lead to this computer. As GitHub nobody answers with a certificate."""
    path = Path(os.environ.get('SystemRoot', 'C:/Windows'), 'System32/drivers/etc/hosts') if os.name == 'nt' else Path('/etc/hosts')
    text = path.read_text(encoding='utf-8', errors='replace')
    if PLACES[0] not in text:
        rows = ''.join(f'127.0.0.1 {name}\n::1 {name}\n' if os.name != 'nt' else f'127.0.0.1 {name}\n' for name in (*PLACES, *CLOSED))
        path.write_text(text.rstrip('\n') + '\n' + rows, encoding='utf-8')
    import socket
    for name in (*PLACES, *CLOSED):
        found = {row[4][0] for row in socket.getaddrinfo(name, 443)}
        require(found <= {'127.0.0.1', '::1'}, 'github_open', f'{name}: {found}')


class Desk:
    """The program as the page sees it."""

    def __init__(self, program):
        import verify_delivery as delivery
        self.program, self.delivery = Path(program), delivery
        home = Path.home()
        self.data = (self.program.with_name(self.program.name + '.profile') / 'data' if self.program.suffix == '.AppImage'
                     else delivery.per_user_folders(home, os.environ)['data'])
        self.env = {key: value for key, value in os.environ.items() if not key.startswith(('GITHUB_', 'ACTIONS_', 'RUNNER_', 'PYTHON', 'PROXY_WORKBENCH_'))}
        self.env.update(PROXY_WORKBENCH_LANG='en', BROWSER='true', PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring')
        self.process = self.client = self.base = None

    def start(self):
        say(f'Start {self.program}')
        marker = self.data / 'gui-address.json'
        previous = self.delivery._marker_version(marker)
        self.process = subprocess.Popen([str(self.program), '--no-browser', '--port', '0', '--api-port', '0', '--no-gateway'], env=self.env,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port, page = self.delivery.wait_for_gui_page(marker, self.process, 180, previous_marker=previous)
        self.enter(port, page)

    def enter(self, port, page):
        import httpx
        self.base = f'http://127.0.0.1:{port}'
        self.client = httpx.Client(headers=self.delivery.browser_headers(self.base, page), trust_env=False, timeout=180)

    def post(self, path, body):
        answer = self.client.post(self.base + path, json=body)
        require(answer.status_code == 200, 'refused', f'{path} {body}: {answer.status_code} {answer.text[:300]}')
        return answer.json()

    def update(self, **body):
        return self.post('/api/version-notice', body)['own']

    def status(self):
        answer = self.client.get(self.base + '/api/version-notice')
        answer.raise_for_status()
        return answer.json()['own']

    def until(self, phase, seconds):
        """Wait for a phase of the update and say how it goes."""
        end, told = time.monotonic() + seconds, None
        while True:
            row = self.status()
            line = f'{row["phase"]} {row["version"]} {row["progress"] if row["progress"] is not None else ""} {row["code"]}'.strip()
            if line != told:
                say('  ' + line)
                told = line
            if row['phase'] == phase:
                return row
            require(time.monotonic() < end, 'too_slow', line)
            time.sleep(1)

    def install(self, version):
        """The one press. The old program leaves, and the new one says its number on an address of its own."""
        from proxy_workbench.desktop.updates import self_update
        self.update(action='self-install')
        say('The old program leaves')
        found = wait(lambda: (row := self_update.word(self.data)) and row[0] == version and row, 'new_version_silent', 300, 1)
        say(f'Version {found[0]} answers')
        said = subprocess.run([self.cli(), '--version'], capture_output=True, text=True, timeout=180, env=self.env).stdout
        require(version in said, 'another_version', said[:200])
        say(f'The file on the disk says: {said.strip()}')
        row = json.loads((self.data / 'self-update.json').read_text(encoding='utf-8'))
        require(row['installed']['version'] == version and row['installed']['before'] == OLDER, 'not_recorded', str(row['installed']))

    def cli(self):
        """On Windows the program with a window has no console to answer in."""
        other = self.program.with_name('proxy-workbench-cli.exe')
        return str(other if other.is_file() else self.program)

    def stop(self):
        """The new program was started by the old one, so it is ended by its name."""
        if self.client is not None:
            self.client.close()
        if os.name == 'nt':
            subprocess.run(['taskkill', '/F', '/T', '/IM', self.program.name], capture_output=True, timeout=60)
        else:
            subprocess.run(['pkill', '-f', str(self.program)], capture_output=True, timeout=60)
        time.sleep(3)


def check_places(program, trial):
    """GitHub is closed. Nobody else is asked before the yes, and after it the new version comes from the spare place."""
    version = json.loads((trial / 'trial.json').read_text(encoding='utf-8'))['version']
    close_github()
    with places(trial) as (asked, cut):
        desk = Desk(program)
        desk.start()
        try:
            row = desk.status()
            require(row['can_install'] and row['current'] == OLDER and not row['fallback_enabled'], 'wrong_program', str(row))
            time.sleep(25)                              # The first question comes 20 seconds after a start.
            desk.until('unchecked', 120)
            require(desk.status()['code'] == 'offline' and not [item for item in asked if 'updates.json' in item], 'asked_without_a_yes', str(asked))
            say('GitHub is closed, and nobody else was asked')
            desk.update(action='self-fallback', enabled=True, mirror='')
            desk.update(action='self-check')
            row = desk.until('available', 120)
            require((row['version'], row['source_verified']) == (version, 'ed25519'), 'wrong_offer', str(row))
            say(f'{version} is offered by {row["source"]}')
            # One answer is cut on purpose. What has come stays, and the second press goes on from there.
            desk.update(action='self-install')
            wait(lambda: (row := desk.status())['phase'] in ('ready', 'installing') or row['code'] == 'cut', 'no_download', 300, .2)
            if desk.status()['code'] == 'cut':
                say('The connection was cut once. The next try goes on')
            desk.install(version)
        finally:
            desk.stop()
            say('Asked: ' + ', '.join(sorted(set(asked))))
        require(cut and any(f'/{COMMIT}/v{version}/' in item for item in asked), 'not_from_the_place', str(asked))


def check_file(program, trial):
    """The same without any place: the file from a USB stick, its servers, and the update out of it."""
    version = json.loads((trial / 'trial.json').read_text(encoding='utf-8'))['version']
    close_github()
    desk = Desk(program)
    desk.start()
    try:
        path = str((trial / 'one.pwpack').resolve())
        found = desk.post('/api/unblock', dict(action='kit.look', path=path))
        require(found.get('ok'), 'refused_file', str(found))
        mine = next(row for row in found['files'] if row['here'])
        say(f'{found["kind"]} {found["version"]} ({found["relation"]}), {found["servers"]} servers, this computer: {mine["name"]}')
        require((found['version'], found['relation'], found['apps'], found['list']) == (version, 'newer', '', ''), 'wrong_answer', str(found))
        kept = desk.post('/api/unblock', dict(action='kit.take', path=path, servers=True))
        require(kept.get('ok') and kept['reserve'] > 0, 'no_servers', str(kept))
        say(f'{kept["reserve"]} servers were added')
        kept = desk.post('/api/unblock', dict(action='kit.take', path=path, files=[mine['name']]))
        require(kept.get('ok') and Path(kept['saved'][0]).stat().st_size == mine['size'], 'not_saved', str(kept))
        row = desk.update(action='self-kit', version=version)
        require((row['phase'], row['version']) == ('ready', version), 'not_ready', str(row))
        desk.install(version)
    finally:
        desk.stop()


def check_open(trial):
    """Half a gigabyte with the sources alone: this very file is real, it has an installer for this system, a changed one is refused."""
    import socket
    from tests.support.offline_guard import offline_network
    from proxy_workbench.unblock.nodes import signed_list
    from proxy_workbench.unblock.nodes.model import UnblockError
    from proxy_workbench.unblock.sharing import open_kit
    row = json.loads((trial / 'trial.json').read_text(encoding='utf-8'))
    signed_list.KEYS = (signed_list.KEYS[0], row['public'])
    path, data = trial / 'one.pwpack', trial / 'data'
    folder = data / 'unblock/received'
    data.mkdir(mode=0o700)
    (data / 'unblock').mkdir(mode=0o700)
    folder.mkdir(mode=0o700)
    with offline_network() as attempts:
        begun = time.monotonic()
        found = open_kit.look(path, data)
        mine = next(item for item in found['files'] if item['here'])
        say(f'{found["version"]}, {found["servers"]} servers, for this computer: {mine["name"]}. {time.monotonic() - begun:.1f} s')
        require(len(found['files']) >= 6 and not found['apps'] and not found['list'], 'wrong_answer', str(found))
        _, saved, _ = open_kit.take(path, data, folder, names=[mine['name']])
        start, size = packed(trial)[mine['name']]
        with path.open('rb') as one, open(saved[0], 'rb') as copy:
            one.seek(start)
            require(copy.read() == one.read(size), 'another_file')
        require(len(open_kit.take(path, data, folder, servers=True)[2]) > 0, 'no_servers')
        with path.open('r+b') as stream:                # One byte of an installer for another system.
            stream.seek(-1000, os.SEEK_END)
            letter = stream.read(1)
            stream.seek(-1000, os.SEEK_END)
            stream.write(bytes([letter[0] ^ 1]))
        try:
            open_kit.look(path, data)
        except UnblockError as refused:
            require(refused.code == 'incomplete_pack', 'wrong_refusal', refused.code)
            say('One other byte: refused')
        else:
            require(False, 'changed_file_taken')
    require(not attempts, 'network_used', str(attempts))
    say(f'No network was used on {sys.platform} {"" if os.name == "nt" else os.uname().machine} {socket.gethostname()}')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument('step', choices=('make', 'before', 'places', 'file', 'open'))
    parser.add_argument('program', nargs='?', type=Path)
    parser.add_argument('--trial', type=Path)
    for name in ('release', 'fresh', 'out'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args(argv)
    disposable(('linux', 'darwin', 'win32'))
    if args.step == 'make':
        make(args.release, args.fresh, args.out)
    elif args.step == 'before':
        before(args.trial)
    elif args.step == 'open':
        check_open(args.trial)
    else:
        (check_places if args.step == 'places' else check_file)(args.program.resolve(), args.trial)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
