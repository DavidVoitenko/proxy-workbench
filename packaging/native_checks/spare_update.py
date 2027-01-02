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
import contextlib
from contextlib import contextmanager
import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import signal
import ssl
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging'), str(Path(__file__).resolve().parent)]

from split_tun import CheckFailed, disposable, require, wait  # noqa: E402

OLDER = '4.6.9'
COMMIT = 'c' * 40
PLACES = ('raw.githubusercontent.com', 'cdn.jsdelivr.net')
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


def _trial_keys(current, public):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    hex64 = re.compile(r'[0-9a-f]{64}')
    if len(current) == 2 and all(isinstance(k, str) and hex64.fullmatch(k) for k in current):
        return (current[0], public)
    other = Ed25519PrivateKey.from_private_bytes(bytes(32)).public_key().public_bytes_raw().hex()
    if other == public:
        other = Ed25519PrivateKey.from_private_bytes(b'\x01' + bytes(31)).public_key().public_bytes_raw().hex()
    return (other, public)


def make(release, fresh, out, key=None):
    """The same steps as spare-places.yml, with a key of its own in the place of that of the project."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from proxy_workbench.delivery import spare_note
    import spare_places as tool

    key = key or Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes_raw().hex()
    spare_note.KEYS = _trial_keys(spare_note.KEYS, public)
    version = next(path.name for path in release.glob('workbench-vpn-*-android-*.apk')).split('-')[2]
    out.mkdir(exist_ok=True)
    pieces = out / 'pieces'
    plan = tool.cut(release, version, pieces, {path.name for path in release.iterdir()} - {tool.SUMS})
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
    if not (out / 'place.pem').exists():
        certificates(out)
    say(f'{version}: {(out / "one.pwpack").stat().st_size >> 20} MiB in one file, {len(note.files)} files in pieces')


# On each system --------------------------------------------------------------------

def before(trial):
    """Change this checkout, so that the program built from it is the one of the day before."""
    import certifi
    row = json.loads((trial / 'trial.json').read_text(encoding='utf-8'))
    spare_path = ROOT / 'proxy_workbench/delivery/spare_note.py'
    spare_text = spare_path.read_text(encoding='utf-8')
    match = re.search(r"KEYS = \('([^']+)',\s*'([^']+)'\)", spare_text)
    require(match is not None, 'source_changed', str(spare_path))
    k0, k1 = _trial_keys((match.group(1), match.group(2)), row['public'])
    for path, old, new in ((ROOT / 'proxy_workbench/base/branding.py', r'PRODUCT_VERSION = "[0-9.]+"', f'PRODUCT_VERSION = "{OLDER}"'),
                           (ROOT / 'pyproject.toml', r'(?m)^version = "[0-9.]+"', f'version = "{OLDER}"'),
                           (spare_path, r"(KEYS = \(')[^']*(',\s*')[^']*('\))", rf'\g<1>{k0}\g<2>{k1}\g<3>')):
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
    class Server(ThreadingHTTPServer):
        def handle_error(self, *_):                 # Who asks for GitHub here does not like the certificate.
            pass

    server = Server(('' if sys.platform == 'darwin' else '127.0.0.1', 443), Place)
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

    def after_a_word_of_github(self, version):
        """GitHub has named this version on an earlier day, in a rollout or by a redirect alone, and was closed afterwards."""
        from proxy_workbench.delivery import rollout
        self.start()
        self.stop()
        # A second start beside the first one only shows the window of that one and ends.
        wait(self.ended, 'did_not_end', 120, 1)
        rollout._remember(self.data, restricted=version)
        require(rollout._saved(self.data)[0] == version, 'not_remembered')
        self.start()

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

    def by_hand(self, version, trial):
        """macOS takes a program without a signature of Apple from nobody but the person. So the file is opened, and the rest is a hand."""
        name = self.status()['file']
        file = Path(self.delivery.per_user_folders(Path.home(), os.environ)['cache']) / 'self-update' / name
        start, size = packed(trial)[name]
        with (trial / 'one.pwpack').open('rb') as one:
            one.seek(start)
            require(file.read_bytes() == one.read(size), 'another_file', name)
        say(f'{name} is downloaded, checked and open. macOS leaves the last step to the person')
        self.stop()
        room, bundle = Path('/tmp/pwb-hand'), self.program.parents[2]
        subprocess.run(['hdiutil', 'detach', '-force', '/Volumes/Proxy Workbench'], capture_output=True, timeout=60)
        room.mkdir(exist_ok=True)
        subprocess.run(['hdiutil', 'attach', '-nobrowse', '-readonly', '-mountpoint', str(room), str(file)], check=True, capture_output=True, timeout=120)
        shutil.rmtree(bundle)
        subprocess.run(['ditto', str(room / bundle.name), str(bundle)], check=True, timeout=120)
        subprocess.run(['hdiutil', 'detach', '-force', str(room)], capture_output=True, timeout=60)
        self.start()
        require(self.status()['current'] == version, 'another_version', str(self.status()))
        say(f'After the drag version {version} answers')

    def install(self, version, trial):
        """The one press. The old program leaves, and the new one says its number on an address of its own."""
        from proxy_workbench.desktop.updates import self_update
        self.update(action='self-install')

        def news():
            with contextlib.suppress(Exception):
                if self.status()['phase'] == 'by_hand':
                    return 'by_hand'
            row = self_update.word(self.data)
            return row and row[0] == version and row
        if wait(news, 'new_version_silent', 300, 1) == 'by_hand':
            return self.by_hand(version, trial)
        say(f'The old program has left, and version {version} answers')
        said = subprocess.run([self.cli(), '--version'], capture_output=True, text=True, timeout=180, env=self.env).stdout
        require(version in said, 'another_version', said[:200])
        say(f'The file on the disk says: {said.strip()}')
        row = json.loads((self.data / 'self-update.json').read_text(encoding='utf-8'))
        require(row['installed']['version'] == version and row['installed']['before'] == OLDER, 'not_recorded', str(row['installed']))

    def cli(self):
        """On Windows the program with a window has no console to answer in."""
        other = self.program.with_name('proxy-workbench-cli.exe')
        return str(other if other.is_file() else self.program)

    def running(self):
        """This check has the same path in its own command, so a name alone is not enough."""
        if os.name == 'nt':
            rows = subprocess.run(['tasklist', '/FI', f'IMAGENAME eq {self.program.name}', '/FO', 'CSV', '/NH'], capture_output=True, text=True, timeout=60).stdout
            return [0] if self.program.name.casefold() in rows.casefold() else []
        rows = [line.strip().partition(' ') for line in subprocess.run(['ps', '-axo', 'pid=,stat=,command='], capture_output=True, text=True, timeout=60).stdout.splitlines()]
        found = {int(pid) for pid, _, rest in rows if str(self.program) in rest and 'spare_update' not in rest and not rest.lstrip().startswith('Z')}
        for place in Path('/proc').glob('[0-9]*/environ'):      # What an AppImage starts runs from a folder with another name.
            with contextlib.suppress(OSError):
                if f'APPIMAGE={self.program}\0'.encode() in place.read_bytes():
                    found.add(int(place.parent.name))
        return sorted(found)

    def ended(self):
        if self.process is not None:
            self.process.poll()
        return not self.running()

    def stop(self):
        """The new program was started by the old one, so it is ended by its name."""
        if self.client is not None:
            self.client.close()
        if os.name == 'nt':
            subprocess.run(['taskkill', '/F', '/T', '/IM', self.program.name], capture_output=True, timeout=60)
        else:
            for pid in self.running():
                with contextlib.suppress(OSError):
                    os.kill(pid, signal.SIGTERM)
        time.sleep(3)


def check_places(program, trial):
    """GitHub is closed. Nobody else is asked before the yes, and after it the new version comes from the spare place."""
    version = json.loads((trial / 'trial.json').read_text(encoding='utf-8'))['version']
    close_github()
    with places(trial) as (asked, cut):
        desk = Desk(program)
        try:
            desk.after_a_word_of_github(version)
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
            wait(lambda: (row := desk.status())['phase'] in ('ready', 'by_hand', 'installing') or row['code'] == 'cut', 'no_download', 300, .2)
            if desk.status()['code'] == 'cut':
                say('The connection was cut once. The next try goes on')
            desk.install(version, trial)
        finally:
            desk.stop()
            say('Asked: ' + ', '.join(sorted(set(asked))))
        require(cut and any(f'/{COMMIT}/v{version}/' in item for item in asked), 'not_from_the_place', str(asked))


def check_file(program, trial):
    """The same without any place: the file from a USB stick, its servers, and the update out of it."""
    version = json.loads((trial / 'trial.json').read_text(encoding='utf-8'))['version']
    close_github()
    desk = Desk(program)
    try:
        desk.after_a_word_of_github(version)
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
        require((row['phase'], row['version']) == ('by_hand' if sys.platform == 'darwin' else 'ready', version), 'not_ready', str(row))
        desk.install(version, trial)
    finally:
        desk.stop()


def check_open(trial):
    """Half a gigabyte with the sources alone: this very file is real, it has an installer for this system, a changed one is refused."""
    import socket
    from tests.support.offline_guard import offline_network
    from proxy_workbench.delivery import spare_note
    from proxy_workbench.unblock.nodes.model import UnblockError
    from proxy_workbench.unblock.sharing import open_kit
    row = json.loads((trial / 'trial.json').read_text(encoding='utf-8'))
    spare_note.KEYS = _trial_keys(spare_note.KEYS, row['public'])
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


# The phone ------------------------------------------------------------------------------

PHONE_OLD, PHONE_NEW = '4.6.9', '4.7.1'
APP, MAIN = 'org.proxyworkbench.vpn', 'org.proxyworkbench.vpn.MainActivity'
#: An address that belongs to nobody. The names of the places lead to it, and the machine leads it to itself.
PLACE, NOWHERE = '198.51.100.7', '198.51.100.8'
#: Encrypted DNS of the app. Without it the app asks the DNS of its network, as behind a strict network.
RESOLVERS = '1.1.1.1 1.0.0.1 8.8.8.8 8.8.4.4 9.9.9.9 149.112.112.112 94.140.14.140 94.140.14.141'.split()


def phone_before(trial):
    """The same for the app: the key of the trial in its three files, and the authority of the places in its core."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from proxy_workbench.delivery import spare_note
    trial.mkdir()
    key = Ed25519PrivateKey.generate()
    (trial / 'trial.key').write_bytes(key.private_bytes_raw())
    certificates(trial)
    app = ROOT / 'native/android-vpn'
    public = key.public_key().public_bytes_raw().hex()
    java_path = app / 'src/update/SpareNote.java'
    py_path = ROOT / 'proxy_workbench/delivery/spare_note.py'
    py_text = py_path.read_text(encoding='utf-8')
    py_match = re.search(r"KEYS = \('([^']+)',\s*'([^']+)'\)", py_text)
    require(py_match is not None, 'source_changed', str(py_path))
    k0, k1 = _trial_keys((py_match.group(1), py_match.group(2)), public)
    py_next, py_count = re.subn(r"(KEYS = \(')[^']*(',\s*')[^']*('\))", rf'\g<1>{k0}\g<2>{k1}\g<3>', py_text)
    require(py_count == 1, 'source_changed', str(py_path))
    py_path.write_text(py_next, encoding='utf-8', newline='\n')
    java_text = java_path.read_text(encoding='utf-8')
    java_next, java_count = re.subn(
        r'(public static final String\[\] KEYS = \{\s*")[^"]*(",\s*")[^"]*("\s*\};)',
        rf'\g<1>{k0}\g<2>{k1}\g<3>',
        java_text,
    )
    require(java_count == 1, 'source_changed', str(java_path))
    java_path.write_text(java_next, encoding='utf-8', newline='\n')
    (app / 'engine/trial.go').write_text(
        'package main\n\nimport "crypto/x509"\n\nfunc init() {\n\tusual := publicRoots\n\tpublicRoots = func() *x509.CertPool {\n'
        '\t\tpool := usual().Clone()\n\t\tpool.AppendCertsFromPEM([]byte(`' + (trial / 'authority.pem').read_text() + '`))\n\t\treturn pool\n\t}\n}\n', encoding='utf-8')
    # The tests of the source have a workflow of their own, and the texts of other languages come when everything is joined.
    build = app / 'build.sh'
    text = build.read_text(encoding='utf-8')
    text, tests = re.subn(r'(?m)^  go test ', '  : go test ', text)
    text, words = re.subn(r' state\.TextsTest ', ' ', text)
    require(tests == words == 1, 'source_changed', str(build))
    build.write_text(text, encoding='utf-8')


def phone_make(apk, fresh, trial):
    """A release of the new app. The installers for computers are only the smallest files that pass for some."""
    import hashlib
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from tests.delivery.test_sign_update import dmg, pe
    release = trial / 'release'
    release.mkdir()
    shutil.copy(apk, release / f'workbench-vpn-{PHONE_NEW}-android-x86_64.apk')
    for name, raw in (('windows-x64-setup.exe', pe()), ('macos-arm64.dmg', dmg()), ('linux-x86_64.AppImage', b'\x7fELF' + bytes(60))):
        (release / f'proxy-workbench-{PHONE_NEW}-{name}').write_bytes(raw)
    (release / 'SHA256SUMS').write_text(''.join(
        f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n' for path in sorted(release.iterdir())), encoding='ascii')
    make(release, fresh, trial, Ed25519PrivateKey.from_private_bytes((trial / 'trial.key').read_bytes()))
    raw = bytearray((trial / 'one.pwpack').read_bytes())
    raw[20] ^= 1
    (trial / 'changed.pwpack').write_bytes(raw)


class Phone:
    def __init__(self, serial, shots):
        sys.path.insert(0, str(ROOT / 'native/android-vpn/tests/device'))
        import remote
        self.device = remote.Device(serial, shots)
        self.words = remote.words('values')
        require('1' in (self.shell('getprop', 'ro.boot.qemu'), self.shell('getprop', 'ro.kernel.qemu')), 'emulator_required')

    def shell(self, *command, check=True):
        return self.device.shell(*command, check=check)

    def text(self, name, *values):
        """A text of the app as the phone shows it."""
        text = self.words[name]
        for at, value in enumerate(values, 1):
            text = text.replace(f'%{at}$s', str(value))
        return text

    def seen(self):
        return [(node, node.get('text') or node.get('content-desc') or '') for node in self.device.nodes()]

    def find(self, *wanted, seconds=60, tap=False, name=''):
        """Wait for one of these texts. Returns everything that is on the screen with it."""
        end = time.monotonic() + seconds
        while True:
            rows = self.seen()
            for node, text in rows:
                if any(one in text for one in wanted):
                    if name:
                        self.device.shot(name)
                    if tap:
                        left, top, right, bottom = map(int, re.findall(r'-?\d+', node.get('bounds')))
                        self.shell('input', 'tap', str((left + right) // 2), str((top + bottom) // 2))
                        time.sleep(1.5)
                    return [text for _, text in rows if text]
            require(time.monotonic() < end, 'not_on_the_screen', f'{wanted}: {[text for _, text in rows if text]}')
            time.sleep(1)

    def version(self):
        found = re.search(r'versionName=(\S+)', self.shell('dumpsys', 'package', APP, check=False))
        return found and found[1]

    def fresh(self, apk):
        """The old app as on the day when it was installed."""
        self.device.adb('uninstall', APP, check=False)
        self.device.adb('install', str(apk))
        require(self.version() == PHONE_OLD, 'wrong_version', str(self.version()))
        self.shell('appops', 'set', APP, 'REQUEST_INSTALL_PACKAGES', 'allow')
        if int(self.shell('getprop', 'ro.build.version.sdk')) >= 33:
            self.shell('pm', 'grant', APP, 'android.permission.POST_NOTIFICATIONS')

    def network(self, on):
        self.shell('cmd', 'connectivity', 'airplane-mode', 'disable' if on else 'enable')
        time.sleep(8)
        answer = self.shell('ping -c 1 -W 3 10.0.2.2 > /dev/null 2>&1 && echo reached || echo silent', check=False)
        require(answer.endswith('reached' if on else 'silent'), 'network', answer)

    def open(self, name):
        """A file of the phone, opened as a file manager does."""
        place = f'/storage/emulated/0/Download/{name}'
        self.shell('content', 'call', '--uri', 'content://media', '--method', 'scan_file', '--arg', place, check=False)
        row = wait(lambda: re.search(r'_id=(\d+)', self.shell(
            'content', 'query', '--uri', 'content://media/external/file', '--projection', '_id', '--where', f"\"_data='{place}'\"", check=False)),
            'not_scanned', 40, 2)
        # Android does not let the administrator hand on a file, and the ordinary account of adb may.
        self.shell('su', '2000', 'am', 'start', '-W', '-a', 'android.intent.action.VIEW', '-d', f'content://media/external/file/{row[1]}', '-t', 'application/octet-stream',
                   '--grant-read-uri-permission', '-n', f'{APP}/{MAIN}')

    def install(self):
        """Android asks by itself, in words that differ from version to version. An app that updates itself is often not asked."""
        end = time.monotonic() + 120
        while self.version() != PHONE_NEW:
            require(time.monotonic() < end, 'not_installed', str([text for _, text in self.seen() if text]))
            for node, text in self.seen():
                if text.strip().casefold() in ('update', 'install') and node.get('package', '') != APP:
                    left, top, right, bottom = map(int, re.findall(r'-?\d+', node.get('bounds')))
                    self.shell('input', 'tap', str((left + right) // 2), str((top + bottom) // 2))
                    break
            time.sleep(3)
        say(f'Android has installed {self.version()}')


def phone_pictures(phone):
    """The page of the file for a person to look at: in Russian and in Arabic, by day and by night. Nothing depends on them."""
    for tag in ('ru', 'ar'):
        phone.shell('cmd', 'locale', 'set-app-locales', APP, '--locales', tag, check=False)
        for night in ('no', 'yes'):
            phone.shell('cmd', 'uimode', 'night', night, check=False)
            phone.shell('am', 'force-stop', APP)
            phone.open('one.pwpack')
            time.sleep(15)
            phone.device.shot(f'file {tag} night {night}')
    phone.shell('cmd', 'locale', 'set-app-locales', APP, '--locales', 'en', check=False)
    phone.shell('cmd', 'uimode', 'night', 'no', check=False)
    phone.shell('am', 'force-stop', APP)


def phone_file(phone, apk, trial):
    """No network at all: the file says that it is real, its servers are shown, and the app updates itself from it."""
    phone.fresh(apk)
    for name in ('one.pwpack', 'changed.pwpack'):
        phone.device.adb('push', str(trial / name), f'/sdcard/Download/{name}')
    phone.network(False)
    phone.open('changed.pwpack')
    phone.find(phone.text('kit_foreign')[:40], name='a changed file')
    say('The changed file is refused')
    phone.shell('am', 'force-stop', APP)
    phone_pictures(phone)
    phone.open('one.pwpack')
    rows = phone.find(phone.text('kit_genuine'), seconds=120, name='the file of the project')
    say('; '.join(rows))
    require(any(phone.text('apk_newer') in row for row in rows) and any('Windows, Mac, Linux' in row or 'Linux, Mac, Windows' in row for row in rows),
            'wrong_page', str(rows))
    phone.find(phone.text('receive_add'), tap=True)
    rows = phone.find(phone.text('way_risk')[:30], phone.text('review_add'), name='its servers')
    say('; '.join(rows)[:400])
    phone.device.key('KEYCODE_BACK')
    phone.find(phone.text('update_install', PHONE_NEW), tap=True)
    phone.install()


def phone_places(phone, apk, trial):
    """GitHub is closed. Nobody else hears of this phone before the yes. Then the new version comes from the spare place."""
    phone.network(True)
    phone.fresh(apk)
    with places(trial) as (asked, cut):
        cut.append('the phone takes its file whole')
        phone.shell('am', 'start', '-W', '-n', f'{APP}/{MAIN}')
        time.sleep(45)                              # The app looks by itself after five seconds.
        require(not asked, 'asked_without_a_yes', str(asked))
        say('GitHub is closed, and nobody else was asked')
        phone.shell('am', 'force-stop', APP)
        # The switch "Backup download places" of the page Update, as the app keeps it.
        file = f'/data/data/{APP}/shared_prefs/update.xml'
        owner = phone.shell('stat', '-c', '%u:%g', f'/data/data/{APP}')
        phone.shell(f"mkdir -p /data/data/{APP}/shared_prefs && echo '<?xml version=\"1.0\" encoding=\"utf-8\" standalone=\"yes\" ?><map><boolean name=\"fallback\" value=\"true\" /></map>' > {file} "
                    f"&& chown -R {owner} /data/data/{APP}/shared_prefs && chmod 771 /data/data/{APP}/shared_prefs && chmod 660 {file} && restorecon -R /data/data/{APP}")
        phone.shell('am', 'start', '-W', '-n', f'{APP}/{MAIN}')
        wait(lambda: any(item.endswith('/spare/updates.json') for item in asked), 'not_asked', 120, 2)
        begin = phone.words['face_start']
        if any(begin in text for _, text in phone.seen()):
            phone.find(begin, tap=True)
        phone.find(phone.words['more'], tap=True)
        end = time.monotonic() + 180
        while not any(text.strip() == phone.words['menu_update'] for _, text in phone.seen()):
            require(time.monotonic() < end, 'no_offer', str(asked))
            phone.shell('input', 'swipe', '500', '1500', '500', '600')
            time.sleep(2)
        phone.find(phone.words['menu_update'], tap=True)
        rows = phone.find(phone.text('update_install', PHONE_NEW), phone.words['update_download'], seconds=120, name='the offer')
        say('; '.join(rows)[:300])
        if not any(phone.text('update_install', PHONE_NEW) in row for row in rows):
            phone.find(phone.words['update_download'], tap=True)
        phone.find(phone.text('update_install', PHONE_NEW), seconds=180, tap=True)
        phone.install()
        say('Asked: ' + ', '.join(sorted(set(asked))))
        require(any(f'/{COMMIT}/v{PHONE_NEW}/' in item for item in asked), 'not_from_the_place', str(asked))


def phone_network():
    """What the emulator can reach: the spare place on this machine, and GitHub nowhere. Needs sudo."""
    with open('/etc/hosts', 'a', encoding='utf-8') as hosts:
        hosts.write(''.join(f'{PLACE} {name}\n' for name in PLACES) + ''.join(f'{NOWHERE} {name}\n' for name in CLOSED))

    def rule(*words):
        subprocess.run(['sudo', 'iptables', *words], check=True)
    rule('-t', 'nat', '-A', 'OUTPUT', '-d', PLACE, '-p', 'tcp', '--dport', '443', '-j', 'REDIRECT', '--to-ports', '443')
    rule('-A', 'OUTPUT', '-d', NOWHERE, '-j', 'REJECT')
    for address in RESOLVERS:
        rule('-A', 'OUTPUT', '-d', address, '-p', 'tcp', '-j', 'REJECT')


def check_phone(apk, serial, trial, shots):
    phone = Phone(serial, shots)
    phone.device.adb('root')
    phone.device.adb('wait-for-device')
    time.sleep(3)
    phone.shell('settings', 'put', 'secure', 'disable_secure_windows', '1')
    for check in (phone_file, phone_places):
        say(check.__doc__.splitlines()[0])
        try:
            check(phone, apk, trial)
        except BaseException:
            phone.device.shot('at the end')
            print('\n'.join(line[:240] for line in phone.device.adb('logcat', '-d', check=False).splitlines()
                            if re.search('proxyworkbench|FATAL|UriGrants|Permission Denial', line) and 'uiautomator' not in line)[-6000:], flush=True)
            raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument('step', choices=('make', 'before', 'places', 'file', 'open', 'phone-before', 'phone-make', 'phone-network', 'phone'))
    parser.add_argument('program', nargs='?', type=Path)
    parser.add_argument('--serial', default='emulator-5554')
    parser.add_argument('--shots', type=Path)
    parser.add_argument('--trial', type=Path)
    for name in ('release', 'fresh', 'out'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args(argv)
    disposable(('linux', 'darwin', 'win32'))
    try:
        return run(args)
    except CheckFailed as error:
        say(f'FAILED {error.code}: {error.detail}')
        raise


def run(args):
    if args.step == 'make':
        make(args.release, args.fresh, args.out)
    elif args.step == 'before':
        before(args.trial)
    elif args.step == 'phone-before':
        phone_before(args.trial)
    elif args.step == 'phone-make':
        phone_make(args.program, args.fresh, args.trial)
    elif args.step == 'phone-network':
        phone_network()
    elif args.step == 'phone':
        check_phone(args.program, args.serial, args.trial, args.shots)
    elif args.step == 'open':
        check_open(args.trial)
    else:
        (check_places if args.step == 'places' else check_file)(args.program.resolve(), args.trial)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
