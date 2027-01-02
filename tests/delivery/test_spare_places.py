"""The signed note of the spare places: who may write it, what it can bring, and an update while GitHub is silent."""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.delivery import fallback_sources, offline_pack as pack, release_provenance as origin, rollout, spare_note
from proxy_workbench.desktop.updates import self_install as install, self_release as release, self_update
from proxy_workbench.unblock.nodes import signed_list
from tests.delivery.test_fallback_sources import _MirrorServer
from tests.delivery.test_sign_update import dmg, pe

ROOT = Path(__file__).resolve().parents[2]
NEW, OLD = '9.2.0', '9.0.0'
COMMIT = 'c' * 40
PROJECT = '/DavidVoitenko/proxy-workbench'
LIST_KEYS = signed_list.KEYS                # the real server-list keys
NAME = f'proxy-workbench-{NEW}-linux-x86_64.AppImage'
NOW = 1_800_000_000


def tool():
    spec = importlib.util.spec_from_file_location('spare_places', ROOT / 'packaging/spare_places.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def rows(files, piece=None):
    """The rows of a note for these files, cut where the test wants it."""
    found = {}
    for name, raw in files.items():
        parts = [raw[at:at + piece] for at in range(0, len(raw), piece)] if piece else [raw]
        found[name] = dict(size=len(raw), sha256=sha(raw), pieces=[[len(part), sha(part)] for part in parts])
    return found


class Signed(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.list_key = Ed25519PrivateKey.generate()
        self.enterContext(patch.object(spare_note, 'KEYS', (self.key.public_key().public_bytes_raw().hex(),)))
        self.enterContext(patch.object(signed_list, 'KEYS', (self.list_key.public_key().public_bytes_raw().hex(),)))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def note(self, version=NEW, files=None, *, withdrawn=(), places=None, made=NOW, key=None, piece=None):
        files = {NAME: b'program'} if files is None and version else files or {}
        return spare_note.write(version=version, made=made, withdrawn=withdrawn, files=rows(files, piece),
                                places=dict(github_raw=COMMIT) if places is None else places, sign=(key or self.key).sign)

    def refused(self, raw, code):
        with self.assertRaises(spare_note.Refused) as caught:
            spare_note.read(raw)
        self.assertEqual(caught.exception.code, code)


class Note(Signed):
    def test_says_what_was_signed(self):
        note = spare_note.read(self.note(files={NAME: b'0123456789'}, piece=4, withdrawn=('9.1.0',)))
        self.assertEqual((note.version, note.withdrawn, note.places), (NEW, ('9.1.0',), {'github_raw': COMMIT}))
        file = note.files[NAME]
        self.assertEqual([piece.path for piece in file.pieces], [f'v{NEW}/{NAME}.{n:02d}' for n in (1, 2, 3)])
        self.assertEqual((file.size, file.sha256), (10, sha(b'0123456789')))
        self.assertEqual(spare_note.read(self.note()).files[NAME].pieces[0].path, f'v{NEW}/{NAME}')

    def test_every_change_and_every_other_key_is_refused(self):
        raw = self.note()
        self.refused(raw.replace(b'9.2.0', b'9.9.0'), 'not_signed')
        self.refused(self.note(key=Ed25519PrivateKey.generate()), 'not_signed')
        for broken in (b'', b'{}', b'[]', b'\xff', raw[:-20], b'{"version":"9.2.0"}', b' ' * (spare_note.MAX_NOTE + 1),
                       raw.replace(b'"format"', b'"format": 1, "format"')):
            self.refused(broken, 'foreign')

    def test_a_list_of_servers_never_passes_for_a_program(self):
        """The first line of a list that the project has published, with the real signature. The reader has the real keys here."""
        raw = (ROOT / 'tests/fixtures/spare/signed-list-head.txt').read_bytes()
        message, _, signature = raw.strip().rpartition(b' ')
        with patch.object(signed_list, 'KEYS', LIST_KEYS):
            self.assertTrue(spare_note.verified(b'', message, base64.b64decode(signature), keys=LIST_KEYS),
                            'the sample has a right server-list signature')
            self.refused(raw, 'foreign')
            self.refused(json.dumps(dict(format=spare_note.FORMAT, text=message.decode(), signature=signature.decode())).encode(),
                         'not_signed')

    def test_list_key_and_spare_key_are_rejected_in_both_directions(self):
        # A spare note signed with LIST_SIGNING_KEY is refused.
        self.refused(self.note(key=self.list_key), 'not_signed')
        # A server list signed with SPARE_SIGNING_KEY is refused.
        head = signed_list.head('fresh.txt', b'trojan://a@b.example:443\n', '2026-12-24T03:00:00Z', self.key.sign)
        self.assertIsNone(signed_list.proved('fresh.txt', head + b'trojan://a@b.example:443\n', signed_list.KEYS))
        # A .pwpack head signed with LIST_SIGNING_KEY is refused.
        line = b'{"a":1}\n'
        with self.assertRaises(pack.VpnError):
            pack._signature(pack._keys(None), line, self.list_key.sign(pack.DOMAIN + line))
        # And with SPARE_SIGNING_KEY it succeeds.
        pack._signature(pack._keys(None), line, self.key.sign(pack.DOMAIN + line))
        # Placeholder keys refuse every note cleanly without crashing.
        with patch.object(spare_note, 'KEYS', ('UNSET_SPARE_KEY_PRIMARY', 'UNSET_SPARE_KEY_BACKUP')):
            self.assertFalse(spare_note.configured())
            self.refused(self.note(), 'not_signed')
            self.assertEqual(pack._keys(None), ())

    def test_a_note_passes_neither_for_a_list_nor_for_the_file_without_internet(self):
        row = json.loads(self.note())
        head = b'# signed 1 fresh.txt 2026-12-24T03:00:00Z 50 ' + b'0' * 32
        self.assertIsNone(signed_list.proved('fresh.txt', head + b' ' + row['signature'].encode() + b'\nx\n', signed_list.KEYS))
        with self.assertRaises(pack.VpnError):
            pack._signature(pack._keys(None), row['text'].encode(), base64.b64decode(row['signature']))
        # And the other way round: what was signed as the head of that file is no note.
        line = b'{"a":1}\n'
        self.refused(json.dumps(dict(format=spare_note.FORMAT, text=line.decode(), signature=base64.b64encode(
            self.key.sign(pack.DOMAIN + line)).decode())).encode(), 'not_signed')

    def test_a_signed_text_that_makes_no_sense_is_refused(self):
        good = dict(version=NEW, made=1, withdrawn=[], places={}, files=rows({NAME: b'x'}))
        for change in (dict(version='9.2'), dict(version='../9.2.0'), dict(made=0), dict(made=True), dict(withdrawn=[NEW]),
                       dict(withdrawn=['1.0.0'] * 33), dict(places=dict(github_raw='main')), dict(files={}), dict(version=''),
                       dict(files=rows({'proxy-workbench-9.1.0.dmg': b'x'})), dict(files=rows({f'../{NAME}': b'x'})),
                       dict(files={NAME: dict(size=2, sha256=sha(b'x'), pieces=[[1, sha(b'x')]])}),
                       dict(files={NAME: dict(size=1, sha256=sha(b'y'), pieces=[[1, sha(b'x')]])}),
                       dict(files={NAME: dict(size=1, sha256=sha(b'x'), pieces=[])})):
            with self.subTest(change=change):
                text = json.dumps(dict(good, **change))
                raw = json.dumps(dict(format=spare_note.FORMAT, text=text, signature=base64.b64encode(
                    self.key.sign(spare_note.PURPOSE + text.encode())).decode())).encode()
                self.refused(raw, 'foreign')
        # A field of a later version does not stop this one.
        text = json.dumps(dict(good, later=dict(x=1), places=dict(other_place='')))
        raw = json.dumps(dict(format=spare_note.FORMAT, text=text, signature=base64.b64encode(
            self.key.sign(spare_note.PURPOSE + text.encode())).decode())).encode()
        self.assertEqual((spare_note.read(raw).version, spare_note.read(raw).places), (NEW, {}))

    def test_the_folder_is_a_commit_and_not_a_branch(self):
        self.assertEqual(spare_note.folder('github_raw', fallback_sources.GITHUB_RAW_UPDATES, COMMIT),
                         f'https://raw.githubusercontent.com{PROJECT}/{COMMIT}')
        self.assertEqual(spare_note.folder('jsdelivr', fallback_sources.JSDELIVR_UPDATES, COMMIT),
                         f'https://cdn.jsdelivr.net/gh{PROJECT}@{COMMIT}')
        self.assertEqual(spare_note.folder('custom', 'https://files.example/pwb/', ''), 'https://files.example/pwb')


class Places(Signed):
    """GitHub is silent. Two spare places of our own, on this computer."""

    PROGRAM = bytes(range(256)) * 40            # 10240 bytes in three pieces

    def setUp(self):
        super().setUp()
        self.data = self.home / 'data'
        self.data.mkdir(mode=0o700)
        self.github, self.raw, self.cdn = (_MirrorServer() for _ in range(3))
        for server in (self.github, self.raw, self.cdn):
            self.addCleanup(server.close)
        for path in ('/api', '/site/releases/latest', f'/site/releases/download/v{NEW}/SHA256SUMS',
                     f'/site/releases/download/v{NEW}/{NAME}'):
            self.github.serve(path, b'', status=503)
        self.origins = (('github_raw', f'{self.raw.base}{PROJECT}/spare'), ('jsdelivr', f'{self.cdn.base}/gh{PROJECT}@spare'))
        self.pieces = [f'{PROJECT}/{COMMIT}/v{NEW}/{NAME}.{n:02d}' for n in (1, 2, 3)]
        self.good = self.note(files={NAME: self.PROGRAM}, piece=4096)

    def serve_notes(self, raw=None, cdn=None):
        for server, path, body in ((self.raw, f'{PROJECT}/spare/updates.json', raw), (self.cdn, f'/gh{PROJECT}@spare/updates.json', cdn)):
            if body is not None:
                server.serve(path, body)

    def serve_pieces(self, *numbers):
        for number in numbers or (0, 1, 2):
            self.raw.serve(self.pieces[number], self.PROGRAM[number * 4096:(number + 1) * 4096])

    def source(self, origins=None):
        found = release.Release(api=self.github.base + '/api', site=self.github.base + '/site', hosts={self.github.host},
                                scheme='http', fallback_origins=self.origins if origins is None else origins)
        found.data, found.current = self.data, OLD
        return found

    def app(self, **changes):
        target = self.home / 'program.AppImage'
        target.write_bytes(b'old')
        return self_update.SelfUpdate(self.data, self.home / 'cache', source=self.source(**changes), current=OLD,
                                      place=install.Installation('linux-appimage', target, 'linux-x86_64.AppImage'))

    def look(self, app):
        with patch.object(app, '_sync_fallback'):
            app.look()
        return app.status()

    def test_a_new_version_comes_in_pieces_and_jsdelivr_gives_no_file(self):
        self.serve_notes(self.good, self.good)
        self.serve_pieces()
        app = self.app()
        status = self.look(app)
        self.assertEqual((status['phase'], status['version'], status['code']), ('ready', NEW, ''))
        self.assertEqual((app.folder / NAME).read_bytes(), self.PROGRAM)
        self.assertEqual(sorted(path.name for path in app.folder.iterdir() if path.name != 'install.lock'), [NAME])
        self.assertEqual((status['source'], status['source_verified']), ('github_raw', 'ed25519+sha256'))
        self.assertEqual(set(self.cdn.hits), {f'/gh{PROJECT}@spare/updates.json'})

    def test_without_a_yes_nobody_is_asked(self):
        self.serve_notes(self.good, self.good)
        app = self.app()
        self.assertFalse(fallback_sources.load_settings(self.data)['enabled'])
        app.look()                                  # With the real switch, which is off from the beginning.
        self.assertEqual((app.status()['code'], app.status()['version']), ('offline', ''))
        self.assertEqual(self.raw.hits + self.cdn.hits, [])

    def test_github_stays_the_first_place(self):
        self.serve_notes(self.good, self.good)
        self.github.serve('/api', json.dumps(dict(tag_name=f'v{OLD}', draft=False, prerelease=False, body='')).encode())
        self.assertEqual(self.source().latest()[0], OLD)
        self.assertEqual(self.raw.hits + self.cdn.hits, [])

    def test_the_note_of_one_place_leads_to_the_files_of_another(self):
        self.serve_notes(self.note(OLD, {f'proxy-workbench-{OLD}-linux-x86_64.AppImage': b'old'}), self.good)
        self.serve_pieces()
        self.assertEqual(self.look(self.app())['phase'], 'ready')

    def test_a_changed_piece_never_becomes_a_file(self):
        self.serve_notes(self.good)
        self.serve_pieces()
        self.raw.serve(self.pieces[1], b'\0' * 4096)
        app = self.app()
        status = self.look(app)
        self.assertEqual((status['phase'], status['code']), ('available', 'wrong_checksum'))
        self.assertFalse((app.folder / NAME).exists())
        self.assertEqual((app.folder / (NAME + '.spare')).read_bytes(), self.PROGRAM[:4096])
        # Another place with the right piece helps, and what is there is not asked for again.
        own = _MirrorServer()
        self.addCleanup(own.close)
        for number, path in enumerate(self.pieces):
            own.serve('/mine' + path.partition(COMMIT)[2], self.PROGRAM[number * 4096:(number + 1) * 4096])
        app.source._fallback_origins = (*self.origins, ('custom', own.base + '/mine'))
        self.assertEqual(self.look(app)['phase'], 'ready')
        self.assertNotIn('/mine' + self.pieces[0].partition(COMMIT)[2], own.hits)
        self.assertEqual((app.folder / NAME).read_bytes(), self.PROGRAM)

    def test_a_cut_download_goes_on_with_the_next_piece(self):
        self.serve_notes(self.good)
        self.serve_pieces(0)
        self.raw.serve(self.pieces[1], b'', status=503)
        app = self.app()
        self.assertEqual(self.look(app)['code'], 'cut')
        self.assertIn('cut', self_update.SOON)
        self.raw.hits.clear()
        self.serve_pieces(1, 2)
        self.assertEqual(self.look(app)['phase'], 'ready')
        self.assertNotIn(self.pieces[0], self.raw.hits)
        self.assertEqual((app.folder / NAME).read_bytes(), self.PROGRAM)

    def test_damage_on_this_computer_is_noticed(self):
        self.serve_notes(self.good)
        self.serve_pieces()
        source, folder = self.source(), self.home / 'dl'
        folder.mkdir()
        (folder / (NAME + '.spare')).write_bytes(self.PROGRAM[:4096] + b'x' * 9000)
        source.fetch(NEW, NAME, sha(self.PROGRAM), folder)
        self.assertEqual((folder / NAME).read_bytes(), self.PROGRAM)

    def test_wrong_words_bring_nothing(self):
        stranger = self.note(files={NAME: self.PROGRAM}, piece=4096, key=Ed25519PrivateKey.generate())
        a_list = signed_list.head('fresh.txt', b'x\n', '2026-12-24T03:00:00Z', self.key.sign) + b'x\n'
        for name, raw, code in (('stranger', stranger, 'not_signed'), ('changed', self.good.replace(b'9.2.0', b'9.3.0'), 'not_signed'),
                                ('a list instead of a program', a_list, 'offline'), ('a page', b'<html>', 'offline'),
                                ('bytes', b'\xff\xfe', 'not_signed')):
            with self.subTest(name):
                self.serve_notes(raw)
                self.serve_pieces()
                app = self.app()
                status = self.look(app)
                self.assertEqual((status['version'], status['phase'], status['code']), ('', 'unchecked', code))
                self.assertFalse(any(path.name.startswith('proxy') for path in app.folder.iterdir()) if app.folder.exists() else False)

    def test_an_older_version_is_never_offered(self):
        for version in ('8.9.9', OLD):
            with self.subTest(version):
                self.serve_notes(self.note(version, {f'proxy-workbench-{version}-linux-x86_64.AppImage': b'x'}))
                status = self.look(self.app())
                self.assertEqual((status['version'], status['phase']), ('', 'current'))

    def test_a_version_that_was_taken_back_disappears_and_stays_away(self):
        self.serve_notes(self.good, self.good)
        self.serve_pieces()
        app = self.app()
        self.assertEqual(self.look(app)['phase'], 'ready')
        # One place knows it, the other one has stayed behind and still offers the version.
        self.serve_notes(self.good, self.note('', withdrawn=(NEW,), places={}))
        status = self.look(app)
        self.assertEqual((status['version'], status['phase']), ('', 'current'))
        self.assertFalse((app.folder / NAME).exists())
        self.assertTrue(rollout.stopped(self.data, NEW))
        # It is remembered when both places are behind again, also after a new start.
        self.serve_notes(self.good, self.good)
        self.assertEqual(self.look(self.app())['version'], '')

    def test_a_first_group_that_was_seen_earlier_does_not_hold_up_a_signed_version(self):
        """GitHub has answered once, in a rollout or only by a redirect, and now it is closed. The note is signed after the rollout."""
        self.serve_notes(self.good)
        self.serve_pieces()
        rollout._remember(self.data, restricted=NEW)
        target, left = self.home / 'program.AppImage', []
        target.write_bytes(b'old')
        app = rollout._packaged(self_update)(self.data, self.home / 'cache', current=OLD, leave=lambda: left.append(1) or True,
                                             place=install.Installation('appimage', target, 'linux-x86_64.AppImage'))
        for name, value in vars(self.source()).items():
            if name not in ('data', 'current', 'port'):
                setattr(app.source, name, value)
        self.assertEqual(self.look(app)['phase'], 'ready')
        self.assertTrue(app.wanted(), 'the end of the program installs it as well')
        app.action({'action': 'self-install'})
        self.assertEqual((left, app.status()['phase'], app.status()['code']), ([1], 'installing', ''))

    def test_a_place_that_is_behind_or_replays_an_older_note_is_ignored(self):
        # Cross-mirror replay: older note offers NEW, newer note withdraws NEW.
        self.serve_notes(self.note(NEW, {NAME: self.PROGRAM}, made=NOW + 10, piece=4096),
                         self.note('', {}, withdrawn=(NEW,), places={}, made=NOW + 20))
        self.serve_pieces()
        app = self.app()
        self.assertEqual(self.look(app)['version'], '')
        self.assertGreaterEqual(rollout.spare_made(self.data), NOW + 20)

        # Cross-session replay: an older note signed BEFORE spare_made is refused even with a different version.
        rollout.withdraw(self.data, ())
        self.serve_notes(self.note('9.3.0', {f'proxy-workbench-9.3.0-linux-x86_64.AppImage': self.PROGRAM}, made=NOW + 15, piece=4096),
                         self.note('', {}, withdrawn=(), places={}, made=NOW + 20))
        app2 = self.app()
        status = self.look(app2)
        self.assertEqual((status['version'], status['phase']), ('', 'current'))

    def test_oversized_and_gzip_pieces_are_refused_before_filling_disk(self):
        self.serve_notes(self.good)
        self.serve_pieces()
        # Content-Length larger than piece size -> bad_release, nothing written.
        self.raw.serve(self.pieces[0], b'x' * 5000)
        app = self.app()
        status = self.look(app)
        self.assertEqual((status['phase'], status['code']), ('available', 'bad_release'))
        self.assertFalse((app.folder / NAME).exists())
        # Gzip-encoded piece -> refused before decompressing.
        self.raw.serve(self.pieces[0], b'x' * 100, **{'Content-Encoding': 'gzip'})
        status = self.look(app)
        self.assertEqual((status['phase'], status['code']), ('available', 'bad_release'))
        # Chunked/streaming oversized response without Content-Length is stopped during read.
        source, folder = self.source(), self.home / 'dl-huge'
        folder.mkdir()
        huge = self.home / 'huge.bin'
        with self.assertRaises(release.Problem) as caught:
            source._receive(f'{self.raw.base}/{self.pieces[1]}', huge, None, lambda: None, lambda _: None,
                            mirror_host=self.raw.host, max_bytes=16)
        self.assertEqual(caught.exception.code, 'bad_release')

    def test_toctou_tamper_and_symlink_swap_are_refused_before_install_or_open(self):
        self.serve_notes(self.good)
        self.serve_pieces()
        app = self.app()
        self.assertEqual(self.look(app)['phase'], 'ready')
        # Tamper file between readiness and Exchange.apply (e.g., while copy_data runs).
        target_file = app.folder / NAME
        def tamper_during_backup(*_args, **_kwargs):
            target_file.write_bytes(b'evil-swapped-bytes')
            return ''
        with patch.object(install, 'copy_data', side_effect=tamper_during_backup):
            self.assertFalse(app._install(install.Exchange(app.place, NEW)))
        self.assertEqual(app.status()['code'], 'wrong_checksum')
        self.assertFalse(target_file.exists())

        # macOS by_hand open refuses tampered file.
        self.assertEqual(self.look(app)['phase'], 'ready')
        app._state['ready']['by_hand'] = True
        target_file.write_bytes(b'evil-dmg')
        with patch.object(self_update, 'open_file') as opener:
            app._finish_or_open()
            opener.assert_not_called()
        self.assertEqual(app.status()['code'], 'wrong_checksum')
        self.assertFalse(target_file.exists())

        # Symlink in .spare is refused.
        evil = self.home / 'evil.bin'
        evil.write_bytes(self.PROGRAM)
        dl = self.home / 'dl-sym'
        dl.mkdir()
        (dl / (NAME + '.spare')).symlink_to(evil)
        with self.assertRaises(release.Problem) as caught:
            self.source().fetch(NEW, NAME, sha(self.PROGRAM), dl)
        self.assertEqual(caught.exception.code, 'not_writable')

    def test_placeholder_keys_behave_honestly_as_offline_github_only(self):
        self.serve_notes(self.good)
        with patch.object(spare_note, 'KEYS', ('UNSET_SPARE_KEY_PRIMARY', 'UNSET_SPARE_KEY_BACKUP')):
            app = self.app()
            self.assertFalse(app.status()['spare_configured'])
            status = self.look(app)
            self.assertEqual((status['version'], status['code']), ('', 'offline'))
            self.assertEqual(self.raw.hits + self.cdn.hits, [])
            with self.assertRaises(release.Problem) as caught:
                self.source().digests(NEW)
            self.assertEqual(caught.exception.code, 'offline')
            self.assertEqual(self.raw.hits + self.cdn.hits, [])
            with self.assertRaises(release.Problem):
                self.source().fetch(NEW, NAME, sha(self.PROGRAM), self.home / 'dl-unset')
            self.assertEqual(self.raw.hits + self.cdn.hits, [])

    def test_partial_placeholder_and_builtin_mirror_non_spare_are_refused(self):
        valid_hex = self.key.public_key().public_bytes_raw().hex()
        with patch.object(spare_note, 'KEYS', ('UNSET_SPARE_KEY_PRIMARY', valid_hex)):
            self.assertFalse(spare_note.configured())
            self.refused(self.good, 'not_signed')
            self.assertEqual(pack._keys(None), ())
        # Built-in spare place serving non-spare JSON must never fall through to legacy catalog parsing.
        legacy = json.dumps(dict(version=NEW, entries={})).encode()
        self.serve_notes(legacy, legacy)
        src = self.source()
        src._public_key = self.key.public_key().public_bytes_raw().hex()
        with self.assertRaises(release.Problem) as caught:
            src.latest()
        self.assertEqual(caught.exception.code, 'not_signed')
        # fetch() must never request whole installers directly from built-in spare places.
        self.raw.hits.clear()
        self.cdn.hits.clear()
        self.raw.serve(f'{PROJECT}/spare/v{NEW}/{NAME}', self.PROGRAM)
        self.cdn.serve(f'/gh{PROJECT}@spare/v{NEW}/{NAME}', self.PROGRAM)
        self.serve_notes(b'{}', b'{}')
        dl = self.home / 'dl-no-whole'
        dl.mkdir()
        with self.assertRaises(release.Problem):
            self.source().fetch(NEW, NAME, sha(self.PROGRAM), dl)
        self.assertFalse(any(h.endswith(f'/v{NEW}/{NAME}') for h in self.raw.hits + self.cdn.hits))

    def test_digests_and_fetch_check_all_mirrors_for_withdrawal_and_replay(self):
        stale = self.note(NEW, {NAME: self.PROGRAM}, made=NOW + 10, piece=4096)
        withdrawal = self.note('', {}, withdrawn=(NEW,), places={}, made=NOW + 20)
        self.serve_notes(stale, withdrawal)
        self.serve_pieces()
        with self.assertRaises(release.Problem) as caught:
            self.source().digests(NEW)
        self.assertEqual(caught.exception.code, 'not_ready')
        self.assertTrue(rollout.stopped(self.data, NEW))
        self.assertGreaterEqual(rollout.spare_made(self.data), NOW + 20)

        # Fresh data dir: fetch() discovers withdrawal on second mirror and must NOT fall through to custom mirror.
        data2 = self.home / 'data2'
        data2.mkdir(mode=0o700)
        own = _MirrorServer()
        self.addCleanup(own.close)
        own.serve(f'/pwb/v{NEW}/{NAME}', self.PROGRAM)
        src2 = self.source(origins=(*self.origins, ('custom', own.base + '/pwb')))
        src2.data = data2
        dl = self.home / 'dl-withdrawn'
        dl.mkdir()
        with self.assertRaises(release.Problem) as caught:
            src2.fetch(NEW, NAME, sha(self.PROGRAM), dl)
        self.assertEqual(caught.exception.code, 'not_ready')
        self.assertTrue(rollout.stopped(data2, NEW))
        self.assertFalse(any(NAME in h for h in own.hits), own.hits)

    def test_rollout_observe_spare_made_accepts_str_path(self):
        rollout.observe_spare_made(str(self.data), NOW + 77)
        self.assertEqual(rollout.spare_made(self.data), NOW + 77)
        self.assertEqual(rollout.spare_made(str(self.data)), NOW + 77)

    def test_receive_rejects_huge_or_unicode_content_length_and_unsolicited_206(self):
        from types import SimpleNamespace
        from contextlib import contextmanager
        dl = self.home / 'dl-headers'
        dl.mkdir()
        target = dl / 'piece.bin'
        for status, headers in (
            (200, {'content-encoding': 'identity', 'content-length': '9' * 5000}),
            (200, {'content-encoding': 'identity', 'content-length': '\u0661\u0662'}),
            (206, {'content-encoding': 'identity', 'content-range': 'bytes 0-3/4', 'content-length': '4'}),
        ):
            with self.subTest(status=status, headers=headers):
                resp = SimpleNamespace(status_code=status, headers=headers, close=lambda: None, iter_raw=lambda: iter([b'1234']))
                @contextmanager
                def fake_client(_self, _proxy):
                    yield SimpleNamespace()
                with (patch.object(release.Release, '_client', fake_client),
                      patch.object(release.Release, '_open_mirror', return_value=resp)):
                    with self.assertRaises(release.Problem) as caught:
                        self.source()._receive(f'{self.raw.base}/x', target, None, lambda: None, lambda _: None,
                                               mirror_host=self.raw.host, max_bytes=1024)
                    self.assertEqual(caught.exception.code, 'bad_release')

    def test_file_digest_and_stage_verified_reject_symlinks_and_clean_up(self):
        real = self.home / 'real.bin'
        real.write_bytes(b'abc')
        link = self.home / 'link.bin'
        link.symlink_to(real)
        with self.assertRaises(release.Problem) as caught:
            release.file_digest(link)
        self.assertEqual(caught.exception.code, 'not_writable')
        ex = install.Exchange(install.Installation('appimage', self.home / 'app', 'linux-x86_64.AppImage'), NEW)
        staged = self.home / 'staged.bin'
        with self.assertRaises(release.Problem) as caught:
            ex._stage_verified(link, staged, sha(b'abc'))
        self.assertEqual(caught.exception.code, 'wrong_checksum')
        self.assertFalse(staged.exists())
        with self.assertRaises(release.Problem) as caught:
            ex._stage_verified(real, staged, sha(b'wrong'))
        self.assertEqual(caught.exception.code, 'wrong_checksum')
        self.assertFalse(staged.exists())

    def test_an_own_place_with_whole_files_works_as_before(self):
        own = _MirrorServer()
        self.addCleanup(own.close)
        own.serve('/pwb/updates.json', self.note(files={NAME: self.PROGRAM}, places={}))
        own.serve(f'/pwb/v{NEW}/{NAME}', self.PROGRAM)
        app = self.app(origins=(('custom', own.base + '/pwb'),))
        self.assertEqual(self.look(app)['phase'], 'ready')
        self.assertEqual(app.status()['source'], 'custom')


class Publisher(Signed):
    VERSION = '9.2.0'

    def setUp(self):
        super().setUp()
        self.tool = tool()
        self.enterContext(patch.object(spare_note, 'PIECE', 1000))
        self.release, self.out = self.home / 'release', self.home / 'files'
        self.release.mkdir()
        self.files = {name: (pe() if name.endswith('.exe') else dmg() if name.endswith('.dmg') else b'\x7fELF' + name.encode())
                      + bytes(1500) for name in self.tool.names(self.VERSION)}
        for name, raw in self.files.items():
            (self.release / name).write_bytes(raw)
        (self.release / 'SHA256SUMS').write_bytes(origin.checksum_bytes(dict({n: sha(r) for n, r in self.files.items()}, other='0' * 64)))

    def latest(self, version, body='', published='2026-12-30T00:00:00Z'):
        return dict(tag_name=f'v{version}', draft=False, prerelease=False, body=body, published_at=published,
                    html_url=f'https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v{version}')

    def test_the_files_are_those_of_an_update(self):
        names = self.tool.names('4.8.0')
        for suffix in ('windows-x64-setup.exe', 'windows-x64-portable.zip', 'macos-arm64.dmg', 'macos-x86_64.dmg',
                       'linux-x86_64.AppImage', 'linux-arm64.AppImage'):
            self.assertIn(f'proxy-workbench-4.8.0-{suffix}', names)
        self.assertEqual({name for name in names if name.endswith('.apk')},
                         {f'workbench-vpn-4.8.0-android-{kind}.apk' for kind in ('arm64', 'armv7', 'x86_64')})
        self.assertTrue(set(pack.platforms('4.8.0')) <= names)

    def test_decisions(self):
        stamp = 1_798_588_800           # 2026-12-30T00:00:00Z
        note = spare_note.read(self.note('4.8.0', {'proxy-workbench-4.8.0-x.dmg': b'x'}, withdrawn=('4.7.9',)))
        stop, some = '<!-- pwb-rollout-v1 v4.9.0 stop -->\n', '<!-- pwb-rollout-v1 v4.9.0 2 -->\n'
        for release_, given, now, action, version, gone in (
                (self.latest('4.8.0'), None, stamp, 'publish', '4.8.0', []),
                (self.latest('4.8.0'), note, stamp, 'keep', '4.8.0', ['4.7.9']),
                (self.latest('4.9.0'), note, stamp, 'publish', '4.9.0', ['4.7.9']),
                (self.latest('4.9.0', some), note, stamp + 60, 'wait', '4.8.0', ['4.7.9']),
                (self.latest('4.9.0', some), note, stamp + 49 * 3600, 'publish', '4.9.0', ['4.7.9']),
                (self.latest('4.9.0', stop), note, stamp, 'withdraw', '', ['4.7.9', '4.9.0']),
                (self.latest('4.7.0'), note, stamp, 'publish', '4.7.0', ['4.7.9', '4.8.0']),       # taken back on GitHub
                (self.latest('4.7.9'), note, stamp, 'keep', '4.8.0', ['4.7.9'])):
            with self.subTest(release_['tag_name'], now=now):
                self.assertEqual(self.tool.decide(release_, given, now), dict(action=action, version=version, withdrawn=gone))
        for wrong in ({}, dict(self.latest('4.9.0'), draft=True), dict(self.latest('4.9.0'), prerelease=True)):
            with self.assertRaises(self.tool.Stop):
                self.tool.decide(wrong, None, stamp)

    def branch(self, **changes):
        plan = self.tool.cut(self.release, self.VERSION, self.out)
        given = dict(decision=dict(action='publish', version=self.VERSION, withdrawn=['9.1.0']), plan=plan, commit=COMMIT, old=None,
                     fresh=None, out=self.home / 'spare', now=NOW, signer=self.key.sign)
        return self.tool.sign(*(dict(given, **changes)[name] for name in ('decision', 'plan', 'commit', 'old', 'fresh', 'out')),
                              now=NOW, signer=self.key.sign)

    def test_cut_sign_and_read_as_a_program_does(self):
        note = self.branch()
        self.assertEqual(note.files.keys(), self.files.keys())
        checked = self.tool.check(self.home / 'spare', self.out)
        self.assertEqual((checked.version, checked.withdrawn, checked.places), (self.VERSION, ('9.1.0',), {'github_raw': COMMIT}))
        for name, file in checked.files.items():
            self.assertEqual(len(file.pieces) == 1, name.endswith('.apk') or len(self.files[name]) <= 1000, name)
            self.assertEqual(b''.join((self.out / piece.path).read_bytes() for piece in file.pieces), self.files[name])
        piece = next(self.out.glob('v*/*.02'))
        piece.write_bytes(piece.read_bytes()[:-1] + b'\1')
        with self.assertRaises(self.tool.Stop):
            self.tool.check(self.home / 'spare', self.out)

    def test_nothing_is_cut_from_a_wrong_release(self):
        name = sorted(self.files)[0]
        (self.release / name).write_bytes(b'x')
        with self.assertRaises(self.tool.Stop):
            self.tool.cut(self.release, self.VERSION, self.home / 'a')
        (self.release / name).unlink()
        with self.assertRaises(self.tool.Stop):
            self.tool.cut(self.release, self.VERSION, self.home / 'b')

    def test_the_machine_with_the_key_asks_github_itself(self):
        plan = self.tool.cut(self.release, self.VERSION, self.out)
        good = {name: sha(raw) for name, raw in self.files.items()}
        with patch.object(origin, 'release_info', return_value=(COMMIT, good)):
            self.tool.confirm('v' + self.VERSION, plan)
        with patch.object(origin, 'release_info', return_value=(COMMIT, dict(good, **{sorted(good)[0]: '0' * 64}))):
            with self.assertRaises(self.tool.Stop):
                self.tool.confirm('v' + self.VERSION, plan)

    def test_the_head_and_the_installers_make_one_file(self):
        """The beginning is signed every day, the 500 MB of installers stay where they are."""
        from datetime import datetime, timezone
        date = datetime.fromtimestamp(NOW - 60, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        body = b'trojan://test@server.example:443\n'
        fresh = signed_list.head('fresh.txt', body, date, self.list_key.sign) + body
        self.enterContext(patch.object(pack, '_now', return_value=NOW))
        note = self.branch(fresh=fresh)
        self.tool.check(self.home / 'spare')
        whole = self.home / 'one.pwpack'
        inside = sorted(name for name in note.files if name in pack.platforms(self.VERSION))
        whole.write_bytes((self.home / 'spare/one/head').read_bytes() + fresh + b''.join(self.files[name] for name in inside))
        report = pack.receive(whole, data=self.home / 'profile')
        self.assertEqual((report['version'], report['servers'], sorted(report['files'])), (self.VERSION, 1, sorted([*inside, 'fresh.txt'])))
        # The next day the note stays as it is, and only the beginning is new.
        old = (self.home / 'spare/updates.json').read_bytes()
        self.tool.sign(dict(action='keep', version=self.VERSION, withdrawn=[]), None, None, old, fresh, self.home / 'next',
                       now=NOW + 9, signer=self.key.sign)
        self.assertEqual((self.home / 'next/updates.json').read_bytes(), old)
        self.tool.check(self.home / 'next')

    def test_reading_back_from_outside(self):
        self.branch()
        place, home = _MirrorServer(), '1' * 40
        self.addCleanup(place.close)
        place.serve(f'{PROJECT}/{home}/updates.json', (self.home / 'spare/updates.json').read_bytes())
        for path in self.out.rglob('v*/*'):
            place.serve(f'{PROJECT}/{COMMIT}/{path.relative_to(self.out).as_posix()}', path.read_bytes())
        base = f'{place.base}{PROJECT}/spare'
        self.assertEqual(self.tool.read(home, base).version, self.VERSION)
        place.serve(next(path for path in place.routes if path.endswith('.02')), b'x')
        with self.assertRaises(self.tool.Stop):
            self.tool.read(home, base)

    def test_a_withdrawal_needs_no_files(self):
        self.tool.sign(dict(action='withdraw', version='', withdrawn=['9.2.0']), None, None, self.note(), None, self.home / 'gone',
                       now=NOW, signer=self.key.sign)
        note = self.tool.check(self.home / 'gone')
        self.assertEqual((note.version, note.withdrawn, note.files), ('', ('9.2.0',), {}))
        self.assertEqual(sorted(path.name for path in (self.home / 'gone').iterdir()), ['README.md', 'updates.json'])

    def test_the_key_is_not_told_and_a_foreign_one_signs_nothing(self):
        plan = self.home / 'plan.json'
        plan.write_text(json.dumps(self.tool.cut(self.release, self.VERSION, self.out)))
        decision = self.home / 'decision.json'
        decision.write_text(json.dumps(dict(action='publish', version=self.VERSION, withdrawn=[])))
        for secret, status in ((self.key, 0), (Ed25519PrivateKey.generate(), 1), (None, 1)):
            text = secret.private_bytes_raw().hex() if secret else 'not a key'
            seen, out = io.StringIO(), self.home / f'out-{status}-{bool(secret)}'
            with patch.dict('os.environ', {self.tool.KEY: text}), redirect_stdout(seen), redirect_stderr(seen):
                self.assertEqual(self.tool.main(['sign', '--decision', str(decision), '--plan', str(plan), '--commit', COMMIT,
                                                 '--out', str(out)]), status, seen.getvalue())
            self.assertNotIn(text, seen.getvalue())
            self.assertEqual(out.exists(), not status)


if __name__ == '__main__':
    unittest.main()
