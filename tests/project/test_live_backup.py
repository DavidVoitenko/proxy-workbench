"""Disposable signatures, a silent primary and in-memory backup transports."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.base.storage import db
from proxy_workbench.delivery import update_preflight as check, update_preflight_mirrors as delivery
from proxy_workbench.desktop.updates import desktop
from proxy_workbench.unblock.nodes import opens, public_nodes as nodes, signed_list
from tests.delivery.test_sign_update import VERSION, dmg
from tests.delivery.test_update_mirrors170 import Reply
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'packaging'))
try:
    import backup
    import fresh_sign
    import rotate_update as rotate
    import sign_update
finally:
    sys.path.remove(str(ROOT / 'packaging'))

ORIGIN = 'https://mirror.example'
ROOT_URL = ORIGIN + '/gh'
BASE = ROOT_URL + nodes.BACKUP_PATH


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class SignedBackup(unittest.TestCase):
    def setUp(self):
        nodes.reset_http_state()
        self.addCleanup(nodes.reset_http_state)
        self.enterContext(patch.object(nodes, 'BACKUP_ROOTS', (ORIGIN,)))
        self.enterContext(patch.object(nodes, 'NEXT_MIRROR', 0))
        self.key = Ed25519PrivateKey.generate()
        self.keys = (self.key.public_key().public_bytes_raw().hex(),)
        self.enterContext(patch.object(signed_list.proved, '__defaults__', (self.keys,)))
        self.folder = folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        (folder / 'fresh.txt').write_bytes(b'trojan://pw@server.example:443\n')
        (folder / 'report.json').write_bytes(b'{"schema":1,"rows":[]}')
        self.doc = dict(schema=1, checked_at=self.stamp, services=[dict(id='reddit', name='Reddit')],
                        countries={'NL': {'reddit': dict(asked=1, opened=1, refused=0)}})
        (folder / 'opens.json').write_bytes(json.dumps(self.doc).encode())
        fresh_sign.sign_lists(folder, self.key)
        manifest = fresh_sign.build_manifest(folder)
        self.files = {BASE + name: (folder / name).read_bytes() for name in ('fresh.txt', 'opens.json', 'report.json')}
        self.files[BASE + 'manifest.txt'] = manifest
        self.files[BASE + 'manifest.sig'] = fresh_sign.sign_bytes(self.key, manifest).encode()

    def test_silent_primary_is_cancelled_and_only_signed_copy_wins(self):
        async def exercise():
            cancelled = asyncio.Event()

            async def fetch(url):
                if url.startswith(BASE):
                    return self.files[url]
                try:
                    await asyncio.Event().wait()
                finally:
                    cancelled.set()

            async with asyncio.timeout(5):
                result = await nodes.collect(fetch, consent=True, sources=(nodes.FRESH,))
                self.assertTrue(cancelled.is_set())
                self.assertEqual([node.server for node in result.nodes], ['server.example'])
                self.assertEqual(result.reports[0].mirror, 1)
                self.assertEqual(await opens.fetch_opens(fetch, consent=True, keys=self.keys), self.doc)
                with self.assertRaises(nodes.UnblockError):
                    await nodes.collect(fetch, consent=False, sources=(nodes.FRESH,))
        asyncio.run(exercise())

    def test_path_binding_and_disabled_roots(self):
        country = 'servers/NL.txt'
        urls = (nodes.FRESH_URL, *nodes.FRESH.mirrors)
        self.assertIn(BASE + country, nodes._expanded_mirrors((nodes.fresh_country('NL').url,)))
        self.assertEqual(signed_list.path_of(BASE + country), country)
        with self.assertRaises(nodes.UnblockError):
            nodes._ours(BASE + country, self.files[BASE + 'fresh.txt'])
        with self.assertRaises(nodes.UnblockError):
            nodes._ours(BASE + 'fresh.txt', b'trojan://pw@forged.example:443\n')
        with patch.object(nodes, 'BACKUP_ROOTS', ()), patch.object(backup, 'get_bytes', AsyncMock()) as request:
            self.assertEqual(nodes._expanded_mirrors(urls)[:3], urls)
            self.assertFalse(any(url.startswith(ROOT_URL) for url in opens._urls_for('opens.json')))
            self.assertEqual(backup.main(['--nightly']), 0)
            self.assertEqual(backup.main(['--nightly', '--version', '', '--sha256', '']), 0)
            plan_out = self.folder / 'empty-plan.json'
            self.assertEqual(backup.main(['--plan', str(plan_out), '--version', VERSION, '--sha256', sha(b'cat')]), 1)
            self.assertFalse(plan_out.exists())
            request.assert_not_awaited()
        for bad in ('http://mirror.example', 'https://127.0.0.1', 'https://raw.githubusercontent.com',
                    'https://github.com', 'https://mirror.alt',
                    ROOT_URL + '/../other', ROOT_URL + '?q', 'https://user@mirror.example/files', 1):
            with patch.object(nodes, 'BACKUP_ROOTS', (bad,)), self.assertRaises(nodes.UnblockError):
                nodes.backup_roots()

    def test_second_backup_key_is_accepted_and_unknown_key_rejected(self):
        primary_key = Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex()
        unknown_key = Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex()
        rotated = (primary_key, self.keys[0])
        rejected = (primary_key, unknown_key)

        async def fetch_node(url):
            if url.startswith(BASE):
                return self.files[url]
            raise nodes.UnblockError('source_timeout')

        async def fetch_backup(url, *, limit):
            return self.files.get(url)

        async def exercise():
            with patch.object(signed_list.proved, '__defaults__', (rotated,)):
                result = await nodes.collect(fetch_node, consent=True, sources=(nodes.FRESH,))
                self.assertEqual([node.server for node in result.nodes], ['server.example'])
                self.assertEqual(await opens.fetch_opens(fetch_node, consent=True, keys=rotated), self.doc)
            with patch.object(signed_list.proved, '__defaults__', (rejected,)):
                with self.assertRaises(nodes.UnblockError):
                    await nodes.collect(fetch_node, consent=True, sources=(nodes.FRESH,))
                self.assertIsNone(await opens.fetch_opens(fetch_node, consent=True, keys=rejected))

        asyncio.run(exercise())
        with patch.object(backup, 'get_bytes', fetch_backup):
            self.assertTrue(asyncio.run(backup.check_root(ROOT_URL, keys=rotated)))
            self.assertFalse(asyncio.run(backup.check_root(ROOT_URL, keys=rejected)))

    def test_nightly_rejects_missing_or_corrupt_files(self):
        async def fetch(url, *, limit):
            self.assertTrue(url.startswith(ROOT_URL + '/'))
            return self.files.get(url)
        with patch.object(backup, 'get_bytes', fetch):
            def checked():
                return asyncio.run(backup.check_root(ROOT_URL, keys=self.keys))
            self.assertTrue(checked())
            for url in list(self.files):
                original = self.files.pop(url)
                self.assertFalse(checked())
                self.files[url] = b'!' + original
                self.assertFalse(checked())
                self.files[url] = original
            catalog = ROOT_URL + f'/proxy-workbench/desktop/v{VERSION}/updates.json'
            self.files[catalog] = b'catalog'
            for pin, expected in ((sha(b'catalog'), True), (sha(b'changed'), False)):
                self.assertEqual(asyncio.run(backup.check_root(ROOT_URL, keys=self.keys, version=VERSION, pin=pin)),
                                 expected)
        workflow = (ROOT / '.github/workflows/backup-check.yml').read_text('utf-8')
        self.assertIn('backup.py --nightly', workflow)
        self.assertIn('17 3 * * *', workflow)


class UpdateTrust(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.old, self.new = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
        self.current, self.successor = (key.public_key().public_bytes_raw() for key in (self.old, self.new))
        self.enterContext(patch.object(check, '_target', return_value=f'proxy-workbench-{VERSION}-macos-arm64.dmg'))
        self.artifact = self.home / check._target(VERSION)
        self.artifact.write_bytes(dmg())
        entry, _ = sign_update.describe(self.artifact, min_data_schema=1, max_data_schema=db.SCHEMA_VERSION,
                                        target_data_schema=db.SCHEMA_VERSION, public_key=self.successor.hex())
        fields = dict(format=check.CATALOG, version=VERSION, entries={self.artifact.name: entry},
                      key_id=sha(self.successor))
        self.signed = sign_update.sign(fields, self.new.private_bytes_raw().hex(), self.successor.hex())
        self.catalog = sign_update.encode(self.signed, self.successor.hex(), catalog=True)

    def test_transition_cli_exports_only_after_both_proofs(self):
        old, new, exported = (self.home / name for name in ('known.pub', 'next.pub', 'update-publisher.pub'))
        old.write_text(self.current.hex(), encoding='ascii')
        new.write_text(self.successor.hex(), encoding='ascii')
        cert, catalog = self.home / 'change.json', self.home / 'updates.json'
        common = ['--current', str(old), '--current-sha256', sha(self.current)]
        issue = [*common, '--issue', str(new), '--new-sha256', sha(self.successor), '--output', str(cert), '--key-stdin']
        verify = [*common, '--verify', str(cert), '--catalog', str(catalog), '--output', str(exported)]
        logs = io.StringIO()
        secret = self.old.private_bytes_raw().hex()
        with redirect_stdout(logs), redirect_stderr(logs), patch.object(sys, 'stdin', io.StringIO(secret + '\n')):
            self.assertEqual(rotate.main(issue), 0)
            catalog.write_bytes(self.catalog.replace(b'macos', b'other'))
            self.assertEqual(rotate.main(verify), 1)
            self.assertFalse(exported.exists())
            catalog.write_bytes(self.catalog)
            self.assertEqual(rotate.main(verify), 0)
            self.assertEqual(rotate.main(verify), 1)
        self.assertNotIn(secret, logs.getvalue() + cert.read_text('ascii'))
        self.assertEqual(old.read_text('ascii'), self.current.hex())
        _, public = desktop._read_key(exported)
        self.assertIn(self.artifact.name, check._verify_catalog(self.signed, public, require_newer=True))

    def test_rejects_forgery_rollback_wrong_seed_and_builtin_override(self):
        seed = self.old.private_bytes_raw().hex()
        cert = rotate.issue(self.current, self.successor, seed)
        for forged in (dict(cert, successor=self.current.hex()), dict(cert, format='other'), dict(cert, extra=1),
                       dict(cert, signature='00' * 64), dict(cert, successor=sha(b'forged')), None):
            with self.assertRaises((ValueError, InvalidSignature)):
                rotate.verify(self.current, forged, self.signed)
        with self.assertRaises(InvalidSignature):
            rotate.verify(Ed25519PrivateKey.generate().public_key().public_bytes_raw(), cert, self.signed)
        with self.assertRaises(sign_update.Refusal):
            rotate.issue(self.current, self.successor, self.new.private_bytes_raw().hex())
        with patch.object(check, '_BUILTIN_PUBLISHER', self.current), self.assertRaises(check.Refusal):
            rotate.verify(self.current, cert, self.signed)
        with patch.object(check, 'PRODUCT_VERSION', VERSION), self.assertRaises(check.Refusal):
            rotate.verify(self.current, cert, self.signed)
        old_entry, _ = sign_update.describe(self.artifact, min_data_schema=1, max_data_schema=db.SCHEMA_VERSION,
                                            target_data_schema=db.SCHEMA_VERSION, public_key=self.current.hex())
        old_fields = dict(format=check.CATALOG, version=VERSION, entries={self.artifact.name: old_entry},
                          key_id=sha(self.current))
        old_signed = sign_update.sign(old_fields, seed, self.current.hex())
        with self.assertRaises(check.Refusal):
            rotate.verify(self.current, cert, old_signed)
        for bad_pair in ((b'short', self.successor), (self.current, b'short'), (self.current.hex(), self.successor)):
            with self.assertRaises(ValueError):
                rotate.message(*bad_pair)

    def test_desktop_plan_download_without_github_and_refusal_on_changed_installer(self):
        data = self.home / 'data'
        data.mkdir(mode=0o700)
        (data / desktop.PUBLIC_KEY).write_text(self.successor.hex(), encoding='ascii')
        path = data / 'update-mirrors.json'
        with patch.object(nodes, 'BACKUP_ROOTS', (ORIGIN,)):
            self.assertEqual(backup.main(['--plan', str(path), '--version', VERSION, '--sha256', sha(self.catalog)]), 0)
        self.assertEqual(
            json.loads(path.read_text(encoding='ascii')),
            dict(version=VERSION, catalog_sha256=sha(self.catalog), mirrors=[ROOT_URL]),
        )
        self.enterContext(patch.object(delivery, '_desktop_cache', return_value=self.home / 'cache'))
        if os.name == 'nt' and sys.version_info < (3, 13):
            with self.assertRaisesRegex(check.Refusal, '^private_storage_unavailable$'):
                delivery._desktop_plan(data)
            self.assertEqual(delivery.desktop_download(data, None, lambda: None),
                             dict(code='private_storage_unavailable'))
            return
        with patch.object(delivery, 'os', SimpleNamespace(name='nt')), \
                patch.object(delivery, 'sys', SimpleNamespace(version_info=(3, 12, 0))):
            with self.assertRaisesRegex(check.Refusal, '^private_storage_unavailable$'):
                delivery._request(VERSION, sha(self.catalog))
        plan, public = delivery._desktop_plan(data)
        self.assertEqual(plan['mirrors'], (ROOT_URL,))
        expected = self.artifact.read_bytes()
        assets = {'updates.json': self.catalog, self.artifact.name: b'x' * len(expected)}

        def respond(source, resource, until, **kwargs):
            self.assertEqual(source, ROOT_URL)
            self.assertTrue(resource.startswith(f'/proxy-workbench/desktop/v{VERSION}/'))
            raw = assets[resource.split('/')[-1]]
            return Reply(raw, **{'Content-Length': str(len(raw))})

        with patch.object(delivery.mirrors, 'response', side_effect=respond):
            args = SimpleNamespace(fetch_version=plan['version'], confirm_sha256=plan['catalog_sha256'],
                                   mirror=plan['mirrors'], publisher_key=public, fetch_target=None,
                                   cache=self.home / 'bad')
            with self.assertRaises((check.Refusal, delivery.VpnError)):
                delivery._fetch(args)
            self.assertFalse((args.cache / ('v' + VERSION)).exists())
            args.cache = self.home / 'good'
            assets[self.artifact.name] = expected
            report = delivery._fetch(args)
            self.assertTrue(report['publisher_verified'] and report['package_verified'])
            self.assertFalse(report['applied'])
