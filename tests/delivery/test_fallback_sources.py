"""Tests for Idea 27: opt-in fallback download places, strict verification, and source diagnostics."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.delivery import fallback_sources, offline_pack as pack, update_preflight as check
from proxy_workbench.desktop.updates import self_install as install, self_release as release, self_update
from proxy_workbench.unblock.nodes import public_nodes, signed_list
from tests.delivery.test_sign_update import dmg, signer
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[2]
OLD_VERSION = '9.0.0'
NEW_VERSION = '9.2.0'
BODY = b'trojan://pw@node1.example:443\ntrojan://pw@node2.example:443\n'


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class _MirrorServer:
    """Loopback HTTP server imitating one update mirror or GitHub endpoint."""

    def __init__(self):
        self.routes: dict[str, tuple[int, bytes, dict[str, str]]] = {}
        self.hits: list[str] = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_GET(self):
                owner.hits.append(self.path)
                entry = owner.routes.get(self.path)
                if entry is None:
                    self.send_response(404)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                status, body, extra = entry
                self.send_response(status)
                headers = {'Content-Length': str(len(body)), **extra}
                for key, value in headers.items():
                    self.send_header(key, value)
                self.end_headers()
                if body:
                    self.wfile.write(body)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.base = f'http://127.0.0.1:{self.server.server_port}'
        self.host = f'127.0.0.1:{self.server.server_port}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def serve(self, path: str, body: bytes, status: int = 200, **headers):
        self.routes[path] = (status, body, headers)

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class FallbackSettingsAndValidation(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_defaults_off_and_validation_rejects_unsafe_urls(self):
        self.assertEqual(fallback_sources.load_settings(self.home), {'enabled': False, 'custom_mirror': ''})
        self.assertEqual(fallback_sources.list_backup_roots(self.home), ())
        self.assertEqual(fallback_sources.update_fallback_origins(self.home), ())

        for bad in (
            'http://mirror.example/pwb',
            'https://127.0.0.1/pwb',
            'https://user:pass@mirror.example/pwb',
            'https://mirror.example/pwb?token=1',
            'https://mirror.example/pwb#frag',
            'https://mirror.example/../other',
            'https://mirror.example:8443/pwb',
            'https://mirror.alt/pwb',
            'ftp://mirror.example/pwb',
            'not-a-url',
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                fallback_sources.validate_custom_mirror(bad)

        self.assertEqual(fallback_sources.validate_custom_mirror('https://files.example.org/pwb/'),
                         'https://files.example.org/pwb')
        self.assertEqual(fallback_sources.validate_custom_mirror('HTTPS://FILES.EXAMPLE.ORG:443/pwb/'),
                         'https://files.example.org/pwb')
        saved = fallback_sources.save_settings(self.home, enabled=True,
                                               custom_mirror='HTTPS://FILES.EXAMPLE.ORG:443/pwb/')
        self.assertEqual(saved, {'enabled': True, 'custom_mirror': 'https://files.example.org/pwb'})
        self.assertEqual(fallback_sources.list_backup_roots(self.home), (
            fallback_sources.PROXYWORKBENCH_GH,
            'https://files.example.org/pwb',
        ))
        origins = fallback_sources.update_fallback_origins(self.home)
        self.assertEqual([k for k, _ in origins], ['github_raw', 'jsdelivr', 'proxyworkbench', 'custom'])

    def test_tampered_disk_mirror_and_private_hosts_never_leak(self):
        # Tampered local/non-HTTPS custom_mirror on disk is ignored on load.
        (self.home / fallback_sources.SETTINGS_FILE).write_text(json.dumps({
            'schema': 1,
            'enabled': True,
            'custom_mirror': 'https://127.0.0.1/evil',
            'lists': {'source': 'mirror', 'host': 'secret-internal.example.org', 'verified': 'ed25519', 'at': 100, 'list_id': 'x'},
            'updates': {'source': 'github', 'host': 'weird-host.example.org', 'verified': 'tls', 'at': 100, 'version': '1.0.0'},
        }), encoding='utf-8')
        self.assertEqual(fallback_sources.load_settings(self.home), {'enabled': True, 'custom_mirror': ''})
        snap = fallback_sources.diagnostic_snapshot(self.home)
        self.assertNotIn('secret-internal.example.org', json.dumps(snap))
        self.assertNotIn('weird-host.example.org', json.dumps(snap))
        self.assertEqual(snap['lists']['host'], 'mirror')
        self.assertEqual(snap['updates']['host'], 'mirror')

        # Unknown host via CLI --mirror or cleared custom_mirror is redacted to 'mirror'.
        self.assertEqual(fallback_sources.classify_source('https://hidden-team.example.org/pwb/fresh.txt'), ('mirror', 'mirror'))
        self.assertEqual(fallback_sources.classify_source('HTTPS://HIDDEN-TEAM.EXAMPLE.ORG/pwb/fresh.txt', 'https://hidden-team.example.org/pwb'),
                         ('custom', 'custom'))
        self.assertEqual(fallback_sources.classify_source('https://evil.jsdelivr.net/foo'), ('mirror', 'mirror'))
        self.assertEqual(fallback_sources.classify_source('https://fastly.jsdelivr.net/gh/x/y'), ('jsdelivr', 'fastly.jsdelivr.net'))

    def test_concurrent_updates_and_transient_read_error_preserve_settings(self):
        fallback_sources.save_settings(self.home, enabled=True, custom_mirror='https://files.example.org/pwb')
        errors = []

        def worker(i):
            try:
                for j in range(5):
                    fallback_sources.record_list_source(self.home, fallback_sources.PROXYWORKBENCH_GH + '/fresh.txt',
                                                        verified='ed25519', list_id=f'id-{i}-{j}', at=1_800_000_000 + j)
                    fallback_sources.record_update_source(self.home, 'jsdelivr', verified='ed25519+sha256',
                                                          version='9.2.0', at=1_800_000_100 + j)
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(fallback_sources.load_settings(self.home),
                         {'enabled': True, 'custom_mirror': 'https://files.example.org/pwb'})

        # Persistent PermissionError on read during telemetry update must NOT wipe settings.
        with patch.object(fallback_sources, 'patiently', side_effect=PermissionError('locked')):
            fallback_sources.record_list_source(self.home, 'github', verified='tls', list_id='x')
        self.assertEqual(fallback_sources.load_settings(self.home),
                         {'enabled': True, 'custom_mirror': 'https://files.example.org/pwb'})

    def test_a_folder_that_is_a_disk_of_its_own_keeps_the_choice(self):
        """Windows shows a disk that is mounted in a folder as a link. The switch went on there and was off after the next start."""
        with tempfile.TemporaryDirectory() as tmp:
            disk, data = Path(tmp).resolve() / 'disk', Path(tmp).resolve() / 'data'
            disk.mkdir()
            try:
                data.symlink_to(disk, target_is_directory=True)
            except OSError:
                self.skipTest('links need a right here')
            fallback_sources.save_settings(data, enabled=True)
            self.assertTrue(fallback_sources.load_settings(data)['enabled'])
            (disk / 'elsewhere.json').write_bytes((disk / fallback_sources.SETTINGS_FILE).read_bytes())
            (disk / fallback_sources.SETTINGS_FILE).unlink()
            (disk / fallback_sources.SETTINGS_FILE).symlink_to(disk / 'elsewhere.json')
            self.assertFalse(fallback_sources.load_settings(data)['enabled'])       # The file itself is no link.

    def test_diagnostic_snapshot_never_leaks_custom_mirror_url(self):
        secret_url = 'https://private-mirror.example.org/hidden-team-path'
        fallback_sources.save_settings(self.home, enabled=True, custom_mirror=secret_url)
        fallback_sources.record_list_source(self.home, secret_url + '/fresh.txt',
                                            verified='ed25519', list_id='proxy-workbench-fresh', at=1_800_000_000)
        fallback_sources.record_update_source(self.home, secret_url + '/updates.json',
                                              verified='ed25519+sha256', version='9.2.0', at=1_800_000_010)
        snap = fallback_sources.diagnostic_snapshot(self.home)
        dumped = json.dumps(snap)
        self.assertNotIn('private-mirror.example.org', dumped)
        self.assertNotIn('hidden-team-path', dumped)
        self.assertTrue(snap['enabled'])
        self.assertTrue(snap['custom_mirror_set'])
        self.assertEqual(snap['lists']['source'], 'custom')
        self.assertEqual(snap['lists']['host'], 'custom')
        self.assertEqual(snap['lists']['verified'], 'ed25519')
        self.assertEqual(snap['updates']['source'], 'custom')
        self.assertEqual(snap['updates']['verified'], 'ed25519+sha256')
        self.assertEqual(snap['updates']['version'], '9.2.0')


class ListFallbackVerification(unittest.TestCase):
    def setUp(self):
        public_nodes.reset_http_state()
        self.addCleanup(public_nodes.reset_http_state)
        self.enterContext(patch.object(public_nodes, 'NEXT_MIRROR', 0))
        self.key = Ed25519PrivateKey.generate()
        self.pub_hex = self.key.public_key().public_bytes_raw().hex()
        self.enterContext(patch.object(signed_list.proved, '__defaults__', ((self.pub_hex,),)))
        self.stamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        self.signed = signed_list.head('fresh.txt', BODY, self.stamp, self.key.sign) + BODY

    def test_custom_and_proxyworkbench_fallback_require_signature(self):
        custom = 'https://files.example.org/pwb'
        pw_url = fallback_sources.PROXYWORKBENCH_GH + public_nodes.BACKUP_PATH + 'fresh.txt'
        custom_url = custom + public_nodes.BACKUP_PATH + 'fresh.txt'
        self.assertEqual(signed_list.path_of(pw_url), 'fresh.txt')
        self.assertEqual(signed_list.path_of(custom_url), 'fresh.txt')

        # Disabled by default: neither proxyworkbench nor custom appears in expanded mirrors.
        default_urls = public_nodes._expanded_mirrors((public_nodes.FRESH.url, *public_nodes.FRESH.mirrors))
        self.assertFalse(any(u.startswith(fallback_sources.PROXYWORKBENCH_GH) for u in default_urls))
        self.assertFalse(any(u.startswith(custom) for u in default_urls))

        # Enabled via contextvar: forged proxyworkbench copy is rejected, valid signed custom wins.
        seen = []

        async def fetch(url):
            seen.append(url)
            if url == pw_url:
                return b'trojan://pw@evil.example:443\n'
            if url == custom_url:
                return self.signed
            raise public_nodes.UnblockError('source_timeout')

        with public_nodes.with_fallback((fallback_sources.PROXYWORKBENCH_GH, custom)):
            result = asyncio.run(public_nodes.collect(fetch, consent=True, sources=(public_nodes.FRESH,)))
        self.assertIn(pw_url, seen)
        self.assertIn(custom_url, seen)
        self.assertEqual(result.reports[0].source_url, custom_url)
        self.assertNotIn('evil.example', {n.options['server'] for n in result.nodes})
        self.assertEqual({n.options['server'] for n in result.nodes}, {'node1.example', 'node2.example'})

    def test_tampered_signed_github_raw_is_rejected(self):
        # Single-block tamper drops the whole block (never accepts tampered nodes).
        tampered_single = self.signed.replace(b'node1.example', b'evil.example')
        self.assertEqual(public_nodes._ours(public_nodes.FRESH_URL, tampered_single), b'')
        # Multi-block tamper in an earlier block is refused outright.
        long_body = BODY * 30  # 60 lines -> 2 signed blocks of 50 lines
        long_signed = signed_list.head('fresh.txt', long_body, self.stamp, self.key.sign) + long_body
        tampered_multi = long_signed.replace(b'node1.example', b'evil.example', 1)
        with self.assertRaises(public_nodes.UnblockError):
            public_nodes._ours(public_nodes.FRESH_URL, tampered_multi)
        # Valid signed GitHub raw passes.
        sure = public_nodes._ours(public_nodes.FRESH_URL, self.signed)
        self.assertEqual(sure, BODY)

    def test_uppercase_scheme_and_host_still_require_signature(self):
        upper_pw = 'HTTPS://PROXYWORKBENCH.COM/gh' + public_nodes.BACKUP_PATH + 'fresh.txt'
        upper_gh = 'HTTPS://RAW.GITHUBUSERCONTENT.COM/DavidVoitenko/proxy-workbench/servers/fresh.txt'
        self.assertEqual(signed_list.path_of(upper_pw), 'fresh.txt')
        self.assertIsNone(signed_list.path_of(upper_gh))
        self.assertEqual(signed_list.github_path_of(upper_gh), 'fresh.txt')
        forged = b'trojan://pw@evil.example:443\n'
        with self.assertRaises(public_nodes.UnblockError):
            public_nodes._ours(upper_pw, forged)
        tampered = self.signed.replace(b'node1.example', b'evil.example')
        self.assertEqual(public_nodes._ours(upper_gh, tampered), b'')

    def test_a_copy_on_github_of_somebody_else_needs_the_signature(self):
        own = 'https://raw.githubusercontent.com/somebody/copy/main'
        self.assertEqual(fallback_sources.validate_custom_mirror(own), own)
        url = own + public_nodes.BACKUP_PATH + 'fresh.txt'
        self.assertEqual(signed_list.path_of(url), 'fresh.txt')
        self.assertIsNone(signed_list.path_of(public_nodes.FRESH_URL))       # GitHub itself speaks for our own folder.
        with self.assertRaises(public_nodes.UnblockError):
            public_nodes._ours(url, b'trojan://pw@evil.example:443\n')
        self.assertEqual(public_nodes._ours(url, self.signed), BODY)

    def test_fallback_order_and_verified_report_and_preferred_project_list(self):
        custom = 'https://files.example.org/pwb'
        pw_url = fallback_sources.PROXYWORKBENCH_GH + public_nodes.BACKUP_PATH + 'fresh.txt'
        custom_url = custom + public_nodes.BACKUP_PATH + 'fresh.txt'
        with public_nodes.with_fallback((fallback_sources.PROXYWORKBENCH_GH, custom)):
            expanded = public_nodes._expanded_mirrors((public_nodes.FRESH.url, *public_nodes.FRESH.mirrors))
        self.assertLess(expanded.index(public_nodes.FRESH.url), expanded.index(pw_url))
        self.assertTrue(any('cdn.jsdelivr.net' in u for u in expanded))
        jsd_idx = next(i for i, u in enumerate(expanded) if 'cdn.jsdelivr.net' in u)
        self.assertLess(jsd_idx, expanded.index(pw_url))
        self.assertLess(expanded.index(pw_url), expanded.index(custom_url))

        async def fetch(url):
            if url == custom_url:
                return self.signed
            raise public_nodes.UnblockError('source_timeout')

        with public_nodes.with_fallback((fallback_sources.PROXYWORKBENCH_GH, custom)):
            result = asyncio.run(public_nodes.collect(fetch, consent=True, sources=(public_nodes.FRESH,)))
        self.assertEqual(result.reports[0].verified, 'ed25519')

        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        fallback_sources.save_settings(home, enabled=True, custom_mirror=custom)
        other_report = public_nodes.Report('third-party-list', 'ok', None, 5, {}, 0, 'https://other.example/list.txt', 'tls')
        project_report = public_nodes.Report('proxy-workbench-fresh', 'ok', None, 2, {}, 3, custom_url, 'ed25519')
        fallback_sources.record_collected_lists(home, (other_report, project_report))
        snap = fallback_sources.diagnostic_snapshot(home)
        self.assertEqual(snap['lists']['source'], 'custom')
        self.assertEqual(snap['lists']['verified'], 'ed25519')
        self.assertEqual(snap['lists']['list_id'], 'proxy-workbench-fresh')


class UpdateFallbackVerification(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'data'
        self.cache = self.home / 'cache'
        self.data.mkdir(mode=0o700)
        self.key = Ed25519PrivateKey.generate()
        self.pub_hex = self.key.public_key().public_bytes_raw().hex()
        self.dead = _MirrorServer()
        self.mirror = _MirrorServer()
        self.addCleanup(self.dead.close)
        self.addCleanup(self.mirror.close)
        self.name = f'proxy-workbench-{NEW_VERSION}-macos-arm64.dmg'
        self.payload = dmg()
        self.artifact = self.home / self.name
        self.artifact.write_bytes(self.payload)
        self.catalog_bytes = self._sign_catalog(NEW_VERSION, self.artifact)

    def _sign_catalog(self, version: str, path: Path) -> bytes:
        entry, _ = signer.describe(path, min_data_schema=1, max_data_schema=db.SCHEMA_VERSION,
                                   target_data_schema=db.SCHEMA_VERSION, public_key=self.pub_hex)
        signed_entry = signer.sign(entry, self.key.private_bytes_raw().hex(), self.pub_hex)
        catalog = signer.sign(dict(format=check.CATALOG, version=version,
                                   entries={path.name: signed_entry}, key_id=sha(bytes.fromhex(self.pub_hex))),
                              self.key.private_bytes_raw().hex(), self.pub_hex)
        return signer.encode(catalog, self.pub_hex, catalog=True)

    def _release(self, *, fallback=True, public_key=None):
        origins = (('jsdelivr', self.mirror.base + '/gh/repo'),) if fallback else ()
        rel = release.Release(
            api=self.dead.base + '/api',
            site=self.dead.base + '/site',
            hosts={self.dead.host, self.mirror.host},
            scheme='http',
            fallback_origins=origins,
            public_key=self.pub_hex if public_key is None else public_key,
        )
        rel.data = self.data
        rel.current = OLD_VERSION
        return rel

    def test_update_fails_when_fallback_is_disabled(self):
        self.dead.serve('/api', b'', status=503)
        self.dead.serve('/site/releases/latest', b'', status=503)
        rel = self._release(fallback=False)
        with self.assertRaises(release.Problem) as ctx:
            rel.latest()
        self.assertEqual(ctx.exception.code, 'offline')
        self.assertEqual(self.mirror.hits, [])

    def test_update_refuses_unsigned_or_bad_signature_or_wrong_sha_on_fallback(self):
        self.dead.serve('/api', b'', status=503)
        self.dead.serve('/site/releases/latest', b'', status=503)
        self.dead.serve(f'/site/releases/download/v{NEW_VERSION}/SHA256SUMS', b'', status=503)
        self.dead.serve(f'/site/releases/download/v{NEW_VERSION}/{self.name}', b'', status=503)

        # An ordinary installation knows no publisher of such a catalog, only the note of the project (test_spare_places).
        # So it counts for nothing, and the page may not say that a downloaded file was wrong and has been deleted.
        self.mirror.serve('/gh/repo/updates.json', self.catalog_bytes)
        with self.assertRaises(release.Problem) as ctx:
            self._release(public_key='').latest()
        self.assertEqual(ctx.exception.code, 'offline')
        self.assertEqual(self.mirror.hits, ['/gh/repo/updates.json'])

        # Tampered catalog -> refused strictly.
        self.mirror.serve('/gh/repo/updates.json', self.catalog_bytes.replace(b'macos', b'linux'))
        with self.assertRaises(release.Problem) as ctx:
            self._release().latest()
        self.assertEqual(ctx.exception.code, 'not_signed')

        # Valid catalog, contradicting SHA256SUMS -> refused strictly.
        self.mirror.serve('/gh/repo/updates.json', self.catalog_bytes)
        wrong_sums = f"{'0' * 64}  {self.name}\n".encode('ascii')
        self.mirror.serve('/gh/repo/SHA256SUMS', wrong_sums)
        rel = self._release()
        self.assertEqual(rel.latest(), (NEW_VERSION, ''))
        with self.assertRaises(release.Problem) as ctx:
            rel.digests(NEW_VERSION)
        self.assertEqual(ctx.exception.code, 'wrong_checksum')

        # Valid catalog, corrupted installer bytes -> refused and .part deleted.
        self.mirror.serve('/gh/repo/SHA256SUMS', f'{sha(self.payload)}  {self.name}\n'.encode('ascii'))
        self.mirror.serve(f'/gh/repo/v{NEW_VERSION}/{self.name}', b'corrupted-bytes')
        digests = rel.digests(NEW_VERSION)
        out = self.cache / 'dl'
        with self.assertRaises(release.Problem) as ctx:
            rel.fetch(NEW_VERSION, self.name, digests[self.name], out)
        self.assertEqual(ctx.exception.code, 'wrong_checksum')
        self.assertFalse((out / self.name).exists())
        self.assertFalse((out / (self.name + '.part')).exists())

    def test_signed_fallback_succeeds_and_records_source(self):
        self.dead.serve('/api', b'', status=503)
        self.dead.serve('/site/releases/latest', b'', status=503)
        self.dead.serve(f'/site/releases/download/v{NEW_VERSION}/SHA256SUMS', b'', status=503)
        self.dead.serve(f'/site/releases/download/v{NEW_VERSION}/{self.name}', b'', status=503)
        self.mirror.serve('/gh/repo/updates.json', self.catalog_bytes)
        self.mirror.serve('/gh/repo/SHA256SUMS', f'{sha(self.payload)}  {self.name}\n'.encode('ascii'))
        self.mirror.serve(f'/gh/repo/v{NEW_VERSION}/{self.name}', self.payload)

        rel = self._release()
        version, notes = rel.latest()
        self.assertEqual((version, notes), (NEW_VERSION, ''))
        self.assertEqual(rel.last_source[0], 'jsdelivr')
        self.assertEqual(rel.last_verified, 'ed25519')

        digests = rel.digests(NEW_VERSION)
        rel.signed(NEW_VERSION, self.name, digests[self.name])
        saved = rel.fetch(NEW_VERSION, self.name, digests[self.name], self.cache / 'ok')
        self.assertEqual(saved.read_bytes(), self.payload)
        self.assertEqual(rel.last_source[0], 'jsdelivr')
        self.assertEqual(rel.last_verified, 'ed25519+sha256')

    def test_self_update_action_and_status(self):
        updater = self_update.SelfUpdate(self.data, self.cache,
                                         place=install.Installation('other'),
                                         source=self._release(fallback=False),
                                         current=OLD_VERSION)
        st = updater.status()
        self.assertFalse(st['fallback_enabled'])
        self.assertEqual(st['custom_mirror'], '')
        with self.assertRaises(ValueError):
            updater.action({'action': 'self-fallback', 'enabled': True, 'mirror': 'http://bad.example'})
        updater.action({'action': 'self-fallback', 'enabled': True, 'mirror': 'https://files.example.org/pwb/'})
        st = updater.status()
        self.assertTrue(st['fallback_enabled'])
        self.assertEqual(st['custom_mirror'], 'https://files.example.org/pwb')

    def test_release_signed_falls_back_on_http_503_and_latest_handles_bad_json(self):
        # Malformed JSON from primary raises bad_release when fallback is off.
        self.dead.serve('/api', b'{not-json', status=200)
        self.dead.serve('/site/releases/latest', b'{not-json', status=200)
        with self.assertRaises(release.Problem) as ctx:
            self._release(fallback=False).latest()
        self.assertEqual(ctx.exception.code, 'bad_release')

        # With fallback enabled, bad JSON on primary falls back to signed mirror catalog.
        self.mirror.serve('/gh/repo/updates.json', self.catalog_bytes)
        version, _ = self._release(fallback=True).latest()
        self.assertEqual(version, NEW_VERSION)

        # signed() falls back when GitHub returns HTTP 503 for updates.json.
        self.dead.serve(f'/site/releases/download/v{NEW_VERSION}/updates.json', b'', status=503)
        rel = self._release(fallback=True)
        with patch.object(check, '_BUILTIN_PUBLISHER', bytes.fromhex(self.pub_hex)):
            rel.signed(NEW_VERSION, self.name, sha(self.payload))
        self.assertIsNotNone(rel._mirror_catalog)
        self.assertEqual(rel._mirror_catalog[0], NEW_VERSION)

    def _silent_github(self, version=NEW_VERSION):
        for path in ('/api', '/site/releases/latest', f'/site/releases/download/v{version}/SHA256SUMS',
                     f'/site/releases/download/v{version}/{self.name}'):
            self.dead.serve(path, b'', status=503)

    def _older(self, version):
        artifact = self.home / f'proxy-workbench-{version}-macos-arm64.dmg'
        artifact.write_bytes(self.payload)
        return self._sign_catalog(version, artifact)

    def test_the_newest_signed_catalog_wins_and_not_the_first_place(self):
        self._silent_github()
        behind = _MirrorServer()
        self.addCleanup(behind.close)
        self.mirror.serve('/gh/repo/updates.json', self.catalog_bytes)
        for version in (OLD_VERSION, '9.1.0'):
            behind.serve('/updates.json', self._older(version))
            rel = self._release()
            rel._fallback_origins = (('github_raw', behind.base), *rel._fallback_origins)
            self.assertEqual(rel.latest(), (NEW_VERSION, ''), version)
            self.assertEqual(rel.last_source[0], 'jsdelivr')
        # The file of the newest one is fetched, and the place that is behind does not spoil its checksums.
        self.mirror.serve(f'/gh/repo/v{NEW_VERSION}/{self.name}', self.payload)
        rel._mirror_catalog = None
        self.assertEqual(rel.digests(NEW_VERSION), {self.name: sha(self.payload)})

    def test_a_place_that_is_behind_takes_no_known_version_back(self):
        self._silent_github()
        fallback_sources.save_settings(self.data, enabled=True)
        for version in (OLD_VERSION, '9.1.0'):
            with self.subTest(version=version):
                self.mirror.serve('/gh/repo/updates.json', self._older(version))
                app = self_update.SelfUpdate(self.data, self.cache, source=self._release(), current=OLD_VERSION,
                                             place=install.Installation('macos-app', self.home / 'app', 'macos-arm64.dmg'))
                app.folder.mkdir(parents=True, exist_ok=True)
                (app.folder / self.name).write_bytes(self.payload)
                ready = dict(version=NEW_VERSION, file=self.name, digest=sha(self.payload), by_hand=False)
                app._save(version=NEW_VERSION, notes='Notes', ready=ready)
                with patch.object(app, '_sync_fallback'):
                    app.look()
                self.assertEqual((app._state['ready'], app.status()['version'], app.status()['phase']),
                                 (ready, NEW_VERSION, 'ready'))
                self.assertTrue((app.folder / self.name).is_file())

    def test_a_silent_spare_place_keeps_what_github_has_sent(self):
        self._silent_github()
        folder = self.cache / 'dl'
        folder.mkdir(parents=True)
        part = folder / (self.name + '.part')
        part.write_bytes(self.payload[:40])
        with self.assertRaises(release.Problem) as ctx:
            self._release().fetch(NEW_VERSION, self.name, sha(self.payload), folder)
        self.assertEqual(ctx.exception.code, 'offline')
        self.assertEqual(part.read_bytes(), self.payload[:40])
        self.assertEqual([item.name for item in folder.iterdir()], [part.name])
        # And a spare place that has the file leaves nothing behind.
        self.mirror.serve(f'/gh/repo/v{NEW_VERSION}/{self.name}', self.payload)
        self._release().fetch(NEW_VERSION, self.name, sha(self.payload), folder)
        self.assertEqual([item.name for item in folder.iterdir()], [self.name])

    def test_only_a_checked_signature_is_called_one(self):
        # A build without a key of its own asks for no signature on GitHub, also when a key lies in the data folder.
        self.dead.serve(f'/site/releases/download/v{NEW_VERSION}/{self.name}', self.payload)
        rel = self._release(fallback=False)
        rel.signed(NEW_VERSION, self.name, sha(self.payload))
        rel.fetch(NEW_VERSION, self.name, sha(self.payload), self.cache / 'plain')
        self.assertEqual(rel.last_verified, 'sha256')
        self.dead.serve(f'/site/releases/download/v{NEW_VERSION}/updates.json', self.catalog_bytes)
        # The catalogue holds a file for a Mac, and the application asks for the file of its own system.
        with patch.object(check, '_BUILTIN_PUBLISHER', bytes.fromhex(self.pub_hex)), \
                patch.object(check, '_target', lambda version: self.name):
            rel.signed(NEW_VERSION, self.name, sha(self.payload))
        rel.fetch(NEW_VERSION, self.name, sha(self.payload), self.cache / 'signed')
        self.assertEqual(rel.last_verified, 'ed25519+sha256')

    def test_a_spare_place_does_not_lift_the_limit_of_a_rollout(self):
        from proxy_workbench.delivery import rollout
        self._silent_github()
        self.mirror.serve('/gh/repo/updates.json', self.catalog_bytes)
        for seen in (False, True):                  # Before and after GitHub has answered once about another version.
            with self.subTest(seen=seen):
                rollout._remember(self.data, restricted=NEW_VERSION)
                app = rollout._packaged(self_update)(self.data, self.cache, current=OLD_VERSION,
                                                     place=install.Installation('other'))
                for name, value in vars(self._release()).items():
                    if name not in ('data', 'port'):
                        setattr(app.source, name, value)
                if seen:
                    app.source.unrestricted = True
                with patch.object(app, '_sync_fallback'):
                    app.look()
                self.assertEqual((app.status()['version'], app.status()['code']), (NEW_VERSION, ''))
                self.assertEqual((app.source.restricted, rollout._saved(self.data)[0]), (NEW_VERSION,) * 2)

    def test_desktop_updates_supports_fallback_without_own_updater(self):
        from proxy_workbench.desktop.updates import desktop as desktop_updates
        service = desktop_updates.DesktopUpdates(self.data, current_version=OLD_VERSION)
        self.addCleanup(service.close)
        self.assertIsNone(service.own)
        st = service.status()
        self.assertFalse(st['fallback']['enabled'])
        st = service.action({'action': 'self-fallback', 'enabled': True, 'mirror': 'https://files.example.org/pwb/'})
        self.assertTrue(st['fallback']['enabled'])
        self.assertEqual(st['fallback']['custom_mirror'], 'https://files.example.org/pwb')
        with self.assertRaises(ValueError):
            service.action({'action': 'self-fallback', 'enabled': True, 'mirror': 'http://bad.example'})


class OfflinePackFallbackFlag(unittest.TestCase):
    def test_sources_opt_in_and_mirror_flag(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        state = dict(version='', sums={}, stamp=0, digest='', source='github', switched=0)
        with patch.object(public_nodes, 'BACKUP_ROOTS', ()):
            self.assertEqual(pack._sources(state, True, data=home), ('github',))
            fallback_sources.save_settings(home, enabled=True, custom_mirror='https://files.example.org/pwb')
            self.assertEqual(
                pack._sources(state, True, data=home),
                ('github', fallback_sources.PROXYWORKBENCH_GH, 'https://files.example.org/pwb'),
            )
            self.assertEqual(
                pack._sources(state, False, data=home, extra_mirrors=('https://extra.example.org/r',)),
                ('github', 'https://extra.example.org/r'),
            )

    def test_history_accepts_long_custom_mirror_up_to_max_len(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        long_mirror = 'https://files.example.org/' + ('a' * 340)
        self.assertGreater(len(long_mirror), 300)
        self.assertLessEqual(len(long_mirror), fallback_sources.MAX_MIRROR_LEN)
        self.assertEqual(fallback_sources.validate_custom_mirror(long_mirror), long_mirror)
        with pack._history(home) as (history, state):
            next_state = dict(state, source=long_mirror, switched=1_800_000_000)
            pack._remember(history, next_state, long_mirror, True)
        with pack._history(home) as (_, reloaded):
            self.assertEqual(reloaded['source'], long_mirror)


class DiagnosticsDownloadSources(unittest.TestCase):
    def test_diagnostics_view_and_bundle_include_redacted_sources(self):
        from proxy_workbench.base import diagnostics as diag
        from proxy_workbench.web.diagnostics import DiagnosticsMixin

        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        secret = 'https://secret-mirror.example.org/team'
        fallback_sources.save_settings(home, enabled=True, custom_mirror=secret)
        fallback_sources.record_list_source(home, fallback_sources.PROXYWORKBENCH_GH + '/fresh.txt',
                                            verified='ed25519', list_id='proxy-workbench-fresh', at=1_800_000_000)
        fallback_sources.record_update_source(home, secret + '/updates.json',
                                              verified='ed25519+sha256', version='9.2.0', at=1_800_000_010)

        class Dummy(DiagnosticsMixin):
            data = home
            token = 'tok-secret-123'

            def export_status(self):
                return {}

            def read_connection(self):
                return None

            def schema_version(self):
                return db.SCHEMA_VERSION

            def snapshot_scope(self, status):
                return SimpleNamespace(collection_id='', profile_id='', profile_revision='')

            def gateway_passwords(self):
                return []

        dummy = Dummy()
        view = dummy.diagnostics_view({'lang': ['en']})
        self.assertEqual(view['download_sources']['lists']['source'], 'proxyworkbench')
        self.assertEqual(view['download_sources']['updates']['source'], 'custom')
        self.assertNotIn('secret-mirror.example.org', json.dumps(view))

        bundle = dummy.diagnostics_bundle({'action': 'preview'})
        self.assertNotIn('secret-mirror.example.org', bundle['text'])
        parsed = json.loads(bundle['text'])
        self.assertEqual(parsed['download_sources']['lists']['source'], 'proxyworkbench')
        self.assertEqual(parsed['download_sources']['updates']['source'], 'custom')
        self.assertTrue(parsed['download_sources']['custom_mirror_set'])


if __name__ == '__main__':
    unittest.main()
