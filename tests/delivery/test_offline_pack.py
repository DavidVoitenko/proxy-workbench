"""One signed file, independent list signatures and offline transports only."""
import asyncio
from contextlib import redirect_stdout
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import ssl
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.delivery import offline_pack as pack, release_provenance as origin, update_preflight as check
from proxy_workbench.unblock.nodes import public_nodes, signed_list
from proxy_workbench.vpn.exits import VpnError
from tests.delivery.test_sign_update import VERSION, dmg, pe, signer
from tests.support.offline_guard import offline_network


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


NOW = 1_800_000_000
ORIGIN = 'https://mirror.example'
SECOND = 'https://second.example'
BODY = b'trojan://test@server.example:443\ntrojan://test@other.example:443\n'


class Pack(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data, self.out, self.file = self.home / 'profile', self.home / 'out', self.home / 'one.pwpack'
        self.release = self.home / 'release'
        self.release.mkdir()
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes_raw()
        self.pub = self.home / 'trusted.pub'
        self.pub.write_text(self.public.hex(), encoding='ascii')
        self.list_key = Ed25519PrivateKey.generate()
        self.enterContext(patch.object(signed_list, 'KEYS', (self.list_key.public_key().public_bytes_raw().hex(),)))
        self.clock = self.enterContext(patch.object(pack, '_now', return_value=NOW))
        self.apps = {
            f'proxy-workbench-{VERSION}-windows-x64-setup.exe': pe(),
            f'proxy-workbench-{VERSION}-macos-arm64.dmg': dmg(),
            origin.appimage_name(VERSION, 'x86_64'): b'\x7fELF' + bytes(60),
            f'workbench-vpn-{VERSION}-android-arm64.apk': b'PK\x03\x04' + bytes(60),
        }
        for name, raw in self.apps.items():
            (self.release / name).write_bytes(raw)
        self.sums = origin.checksum_bytes({name: sha(raw) for name, raw in self.apps.items()})
        (self.release / origin.INDEX).write_bytes(self.sums)
        self.servers = self.release / 'fresh.txt'
        self.servers.write_bytes(self.fresh())
        self.args = ['--data', str(self.data), '--public-key-file', str(self.pub)]
        spec = importlib.util.spec_from_file_location('build_offline', Path(__file__).resolve().parents[2]
                                                     / 'packaging/offline_pack.py')
        self.builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.builder)

    def fresh(self, stamp=NOW - 30, body=BODY, path='fresh.txt'):
        date = datetime.fromtimestamp(stamp, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        return signed_list.head(path, body, date, self.list_key.sign) + body

    def cli(self, *args, main=None, ok=True):
        stream = io.StringIO()
        with redirect_stdout(stream):
            status = (main or pack.main)(list(map(str, args)))
        self.assertEqual(status, 0 if ok else 1, stream.getvalue())
        self.assertNotIn('server.example', stream.getvalue())
        result = json.loads(stream.getvalue())
        self.assertIs(result['ok'], ok)
        return result

    def build(self, *, dry=False, ok=True):
        args = ['--release', self.release, '--version', VERSION, '--sums-sha256', sha(self.sums)]
        if not dry:
            args += ['--output', self.file, '--public-key-file', self.pub, '--key-stdin']
        with patch('sys.stdin', io.TextIOWrapper(io.BytesIO(self.key.private_bytes_raw().hex().encode()))) as stdin:
            try:
                result = self.cli(*args, main=self.builder.main, ok=ok)
                if dry:
                    self.assertEqual(stdin.tell(), 0)
                return result
            finally:
                stdin.close()

    def test_exact_size_before_writing_and_offline_receive(self):
        plan = self.build(dry=True)
        self.assertFalse(self.file.exists())
        self.build()
        self.assertEqual(plan['bytes'], self.file.stat().st_size)
        self.assertEqual(plan['expires'], NOW - 30 + signed_list.FRESH)
        with patch('proxy_workbench.unblock.connection.controller.check') as probe:
            info = self.cli('verify', self.file, *self.args)
            self.assertEqual(info['bytes'], plan['bytes'])
            self.cli('unpack', self.file, *self.args, '--output', self.out)
            probe.assert_not_called()
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, self.apps)
        self.assertFalse((self.data / 'unblock/reserve.json').exists())
        self.cli('unpack', self.file, *self.args, '--output', self.out, ok=False)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, self.apps)

    def test_missing_platform_changed_file_wrong_pin_and_link(self):
        path = self.release / next(iter(self.apps))
        path.rename(self.home / 'original')
        self.build(ok=False)
        path.symlink_to(self.home / 'original')
        self.build(ok=False)
        path.unlink()
        path.write_bytes(pe() + b'x')
        self.build(ok=False)
        (self.release / origin.INDEX).write_bytes(self.sums.replace(sha(pe()).encode(), sha(path.read_bytes()).encode()))
        self.build(ok=False)
        self.assertFalse(self.file.exists())

    def test_fresh_must_be_whole_current_signed_for_this_path_and_public(self):
        many = self.fresh(body=BODY * 40)
        for raw in (BODY, self.fresh(path='servers/DE.txt'), many[:many.rfind(b'\n') - 7],
                    self.fresh(NOW + 1), self.fresh(NOW - signed_list.FRESH),
                    self.fresh(body=b'trojan://test@127.0.0.1:443\n')):
            with self.subTest(length=len(raw)):
                self.servers.write_bytes(raw)
                self.build(ok=False)
                self.assertFalse(self.file.exists())

    def test_no_publication_on_tamper_truncation_wrong_signer_or_expiry(self):
        self.build()
        clean = self.file.read_bytes()
        for bad in (clean[:-1], clean + b'x', clean.replace(b'server.example', b'forged.example'),
                    clean.replace(b'arm64', b'../..', 1), clean.replace(pe(), bytes(len(pe()))),
                    b'x' * (check.MAX_MANIFEST + 1)):
            self.file.write_bytes(bad)
            self.cli('unpack', self.file, *self.args, '--output', self.out, ok=False)
            self.assertFalse(self.out.exists())
            self.assertFalse(list(self.home.glob('.pwb-kit-*')))
        self.file.write_bytes(clean)
        with patch.object(check, '_BUILTIN_PUBLISHER', bytes(32)):
            self.cli('verify', self.file, *self.args, ok=False)
        self.clock.return_value += signed_list.FRESH
        self.cli('unpack', self.file, *self.args, '--output', self.out, ok=False)
        self.assertFalse(self.out.exists())

    def test_probe_only_with_consent_and_keep_only_successful_public_servers(self):
        self.build()

        def probe(data, nodes, **kwargs):
            self.assertEqual(data, self.data)
            self.assertTrue(all(node.source == 'public' for node in nodes))
            return [SimpleNamespace(node=n, ok=i == 0) for i, n in enumerate(nodes)]

        with patch('proxy_workbench.unblock.connection.controller.check', side_effect=probe) as test:
            self.cli('check-servers', self.file, *self.args, ok=False)
            test.assert_not_called()
            result = self.cli('check-servers', self.file, *self.args, '--allow-network')
            self.assertEqual(result['added'], 1)
            self.assertEqual(self.cli('check-servers', self.file, *self.args, '--allow-network')['added'], 0)
        rows = json.loads((self.data / 'unblock/reserve.json').read_bytes())['nodes']
        self.assertEqual([row['options']['server'] for row in rows], ['server.example'])

    def test_protection_prevents_probes_and_downloads(self):
        self.build()
        folder = self.data / 'unblock'
        folder.mkdir(parents=True)
        with patch('proxy_workbench.unblock.connection.controller.check') as test, patch.object(httpx, 'AsyncClient') as client:
            for options in (dict(kill_switch=True), dict(hide_address=True), dict(shield='double'), dict(shield='tor'),
                            dict(device=True), dict(use_tor=True)):
                (folder / 'service.json').write_text(json.dumps(dict(options=options)))
                self.cli('check-servers', self.file, *self.args, '--allow-network', ok=False)
                self.cli('fetch-list', '--data', self.data, '--output', self.out, '--allow-network', ok=False)
            test.assert_not_called()
            client.assert_not_called()

    def transport(self, reply):
        self.urls = []
        client = httpx.AsyncClient

        async def handler(request):
            self.urls.append(str(request.url))
            answer = reply(self.urls[-1])
            if isinstance(answer, bytes):
                return httpx.Response(200, stream=httpx.ByteStream(answer))
            return answer

        self.enterContext(patch.object(public_nodes, 'BACKUP_ROOTS', (ORIGIN, SECOND)))
        self.enterContext(patch.object(httpx, 'AsyncClient', side_effect=lambda **kw: client(
            transport=httpx.MockTransport(handler), **kw)))

    def request_list(self, filename, *, backup=True, ok=True, consent=True):
        return self.cli('fetch-list', '--output', self.home / filename, '--data', self.data,
                        *(['--allow-backup'] if backup else []), *(['--allow-network'] if consent else []), ok=ok)

    def test_order_single_switch_per_hour_and_disabled_returns_to_github(self):
        raw = self.fresh()
        github = public_nodes.FRESH_URL
        first, second = [root + '/gh' + public_nodes.BACKUP_PATH + 'fresh.txt' for root in (ORIGIN, SECOND)]
        available = {second: raw}
        self.transport(lambda url: available.get(url, httpx.Response(503)))
        self.request_list('refused', consent=False, ok=False)
        self.assertEqual(self.urls, [])
        self.request_list('off', backup=False, ok=False)
        self.assertEqual(self.urls, [github])
        self.urls.clear()
        report = self.request_list('start')
        self.assertEqual(report['source'], SECOND + '/gh')
        self.assertEqual(self.urls, [github, first, second])
        self.assertEqual((self.home / 'start').read_bytes(), raw)
        self.urls.clear()
        available[github] = raw
        self.clock.return_value += 3599
        self.request_list('within')
        self.assertEqual(self.urls, [second])
        self.urls.clear()
        del available[second]
        self.request_list('error', ok=False)
        self.assertEqual(self.urls, [second])
        self.urls.clear()
        self.request_list('disabled', backup=False)
        self.assertEqual(self.urls, [github])
        self.urls.clear()
        self.clock.return_value += 1
        self.request_list('after')
        del available[github]
        available[first] = raw
        self.request_list('no-second-switch', ok=False)
        self.assertEqual(self.urls, [github, github])
        self.assertFalse((self.home / 'no-second-switch').exists())

    def test_empty_roots_no_implicit_third_party_or_redirect(self):
        self.transport(lambda url: httpx.Response(302, headers={'location': 'http://127.0.0.1/'}))
        with patch.object(public_nodes, 'BACKUP_ROOTS', ()):
            self.request_list('empty', ok=False)
        self.assertEqual(self.urls, [public_nodes.FRESH_URL])
        with patch.object(public_nodes, 'BACKUP_ROOTS', ('https://127.0.0.1',)):
            self.request_list('bad-root', ok=False)
        self.assertEqual(self.urls, [public_nodes.FRESH_URL])

    def test_detects_rollback_and_equivocation_between_download_and_physical_pack(self):
        self.build()
        reply = [self.fresh(NOW)]
        self.transport(lambda url: reply[0])
        self.request_list('new')
        for raw in (self.fresh(NOW - 1), self.fresh(NOW, BODY + BODY), BODY, self.fresh(NOW + 1)):
            reply[0] = raw
            self.request_list('old', ok=False)
            self.assertFalse((self.home / 'old').exists())
        self.cli('unpack', self.file, *self.args, '--output', self.out, ok=False)
        self.assertFalse(self.out.exists())
        self.assertTrue(all(url == public_nodes.FRESH_URL for url in self.urls))
        (self.data / 'offline-pack/history.json').write_bytes(b'{}')
        reply[0] = self.fresh(NOW)
        self.request_list('bad-history', ok=False)

    def test_backup_cannot_supply_a_partial_forged_or_unbounded_list(self):
        raw = self.fresh(body=BODY * 40)
        answers = [raw[:-12], BODY, self.fresh(path='servers/GB.txt'), self.fresh(NOW - signed_list.FRESH),
                   httpx.Response(200, headers={'content-length': str(public_nodes.MAX_BYTES + 1)}),
                   httpx.Response(200, headers={'content-encoding': 'gzip'}),
                   httpx.Response(302, headers={'location': SECOND + '/gh'})]

        def reply(url):
            if url == public_nodes.FRESH_URL:
                raise httpx.ReadTimeout('unavailable')
            return answers.pop(0)

        self.transport(reply)
        while answers:
            self.request_list('rejected', ok=False)
            self.assertFalse((self.home / 'rejected').exists())
        self.assertFalse(any(url.startswith(SECOND) for url in self.urls))

    def test_the_file_is_put_together_from_its_signed_beginning_and_the_release(self):
        """What the spare places hold is the beginning only. The installers come from GitHub and have to be the right ones."""
        self.key, self.public = self.list_key, self.list_key.public_key().public_bytes_raw()
        self.pub.write_text(self.public.hex(), encoding='ascii')
        size = self.build()['bytes']
        raw = self.file.read_bytes()
        at = raw.index(b'\n') + 65
        release = f'https://github.com/DavidVoitenko/proxy-workbench/releases/download/v{VERSION}/'
        spare = pack.fallback_sources.GITHUB_RAW_UPDATES + '/one/'
        pages = {spare + 'head': raw[:at], spare + 'fresh.txt': self.servers.read_bytes(), **{release + name: app for name, app in self.apps.items()}}
        self.transport(lambda url: pages.get(url, httpx.Response(404)))

        def make(name, ok, *consent):
            target = self.home / name
            report = self.cli('make', '--output', target, '--data', self.data, *consent, ok=ok)
            self.assertEqual(target.exists(), ok)
            self.assertEqual([item.name for item in self.home.iterdir() if item.name.startswith('.pwb-')], [])
            return report
        self.assertEqual(make('asked', False)['code'], 'network_consent_required')
        self.assertEqual(self.urls, [])
        self.assertEqual(make('made', True, '--allow-network')['bytes'], size)
        self.assertEqual((self.home / 'made').read_bytes(), raw)
        self.cli('verify', self.home / 'made', '--data', self.data)
        name = release + next(iter(self.apps))
        for change, code in (({name: pe()[:-1] + b'x'}, 'file_mismatch'), ({name: httpx.Response(503)}, 'download_failed'),
                             ({spare + 'head': raw[:at - 1] + b'x'}, 'invalid_pack_signature'), ({spare + 'fresh.txt': self.fresh(NOW - 90)}, 'file_mismatch'),
                             ({spare + 'head': httpx.Response(404)}, 'pack_not_published')):
            before, pages = dict(pages), {**pages, **change}
            self.assertEqual(make('wrong', False, '--allow-network')['code'], code)
            pages = before

    def catalog(self, version=VERSION):
        name = f'proxy-workbench-{version}-macos-arm64.dmg'
        path = self.release / name
        path.write_bytes(dmg())
        fields, _ = signer.describe(path, min_data_schema=1, max_data_schema=db.SCHEMA_VERSION,
                                    target_data_schema=db.SCHEMA_VERSION, public_key=self.public.hex())
        def sign(obj):
            return signer.sign(obj, self.key.private_bytes_raw().hex(), self.public.hex())
        catalog = sign(dict(format=check.CATALOG, version=version, entries={name: sign(fields)}, key_id=sha(self.public)))
        return name, signer.encode(catalog, self.public.hex(), catalog=True)

    def update(self, catalog, *, version=VERSION, ok=True, output='packages'):
        return self.cli('fetch-update', *self.args, '--allow-network', '--allow-backup',
                        '--target', 'macos-arm64', '--version', version, '--catalog-sha256', sha(catalog),
                        '--output', self.home / output, ok=ok)

    def test_update_restarts_at_same_pinned_catalog_when_primary_installer_is_unavailable(self):
        name, raw = self.catalog()
        primary = f'{pack.PROJECT_URL}/releases/download/v{VERSION}/'
        mirror = f'{ORIGIN}/gh/proxy-workbench/desktop/v{VERSION}/'
        answers = {primary + 'updates.json': raw, mirror + 'updates.json': raw, mirror + name: dmg()}
        self.transport(lambda url: answers.get(url, httpx.Response(404)))
        report = self.update(raw)
        self.assertFalse(report['applied'])
        self.assertEqual(self.urls, [primary + 'updates.json', primary + name, mirror + 'updates.json', mirror + name])
        self.assertEqual((self.home / 'packages' / name).read_bytes(), dmg())
        self.assertEqual((self.home / 'packages/updates.json').read_bytes(), raw)
        self.assertFalse(list(self.home.glob('.pwb-kit-*')))
        self.urls.clear()
        answers[ORIGIN + '/gh' + public_nodes.BACKUP_PATH + 'fresh.txt'] = self.fresh()
        self.request_list('after-update')
        self.assertEqual(self.urls, [ORIGIN + '/gh' + public_nodes.BACKUP_PATH + 'fresh.txt'])

    def test_update_verifies_pin_signature_and_bytes_no_broken_stage(self):
        name, raw = self.catalog()
        current = [raw, dmg()]
        self.transport(lambda url: httpx.Response(503) if url.startswith(pack.PROJECT_URL) else
                       current[0] if url.endswith('updates.json') else current[1])
        self.update(b'forged-pin', ok=False)
        current[0] = raw.replace(b'arm64', b'x86_64')
        self.update(current[0], ok=False)
        self.assertTrue(all(url.endswith('updates.json') for url in self.urls))
        current[:] = [raw, b'x' * len(dmg())]
        self.update(raw, ok=False)
        self.assertFalse((self.home / 'packages').exists())
        self.assertFalse(list(self.home.glob('.pwb-kit-*')))
        self.assertFalse(any(url.startswith(SECOND) for url in self.urls))

    def test_previously_accepted_update_prevents_older_updates_and_packs(self):
        self.build()
        version = f"{int(VERSION.split('.')[0]) + 1}.0.0"
        name, newer = self.catalog(version)
        self.transport(lambda url: dmg() if url.endswith(name) else newer)
        self.update(newer, version=version)
        self.urls.clear()
        _, old = self.catalog()
        self.update(old, ok=False, output='other')
        self.update(newer + b' ', version=version, ok=False, output='other')
        self.assertEqual(self.urls, [])
        self.cli('verify', self.file, *self.args, ok=False)

    def test_cancellation_cleans_staging_and_keeps_history_usable(self):
        name, raw = self.catalog()

        def reply(url):
            if url.endswith(name):
                raise asyncio.CancelledError
            return raw

        self.transport(reply)
        with self.assertRaises(asyncio.CancelledError):
            self.update(raw)
        self.assertFalse((self.home / 'packages').exists())
        self.assertFalse(list(self.home.glob('.pwb-kit-*')))
        self.build()
        self.cli('verify', self.file, *self.args)

    def test_check_servers_refused_by_protection_leaves_history_untouched(self):
        self.build()
        folder = self.data / 'unblock'
        folder.mkdir(parents=True)
        history = self.data / 'offline-pack/history.json'
        with patch('proxy_workbench.unblock.connection.controller.check') as test:
            (folder / 'service.json').write_text(json.dumps(dict(options=dict(kill_switch=True))))
            refused = self.cli('check-servers', self.file, *self.args, '--allow-network', ok=False)
            self.assertEqual(refused['code'], 'protection_active')
            self.assertFalse(history.exists())
            (folder / 'service.json').write_text(json.dumps(dict(options={})))
            (folder / 'running.json').write_text(json.dumps(dict(system_proxy=1234)))
            busy = self.cli('check-servers', self.file, *self.args, '--allow-network', ok=False)
            self.assertEqual(busy['code'], 'connection_active')
            self.assertFalse(history.exists())
            test.assert_not_called()

    def test_clock_backward_does_not_pin_dead_backup_and_tampered_source_rejected(self):
        raw = self.fresh()
        github = public_nodes.FRESH_URL
        first = ORIGIN + '/gh' + public_nodes.BACKUP_PATH + 'fresh.txt'
        available = {first: raw}
        self.transport(lambda url: available.get(url, httpx.Response(503)))
        report = self.request_list('switched')
        self.assertEqual(report['source'], ORIGIN + '/gh')
        self.urls.clear()
        del available[first]
        available[github] = raw
        self.clock.return_value = NOW - 10
        after = self.request_list('clock-back')
        self.assertEqual(after['source'], 'github')
        self.assertEqual(self.urls, [github])
        history = self.data / 'offline-pack/history.json'
        state = json.loads(history.read_bytes())
        state.update(source=ORIGIN + '/gh', switched=0)
        history.write_text(json.dumps(state), encoding='utf-8')
        self.urls.clear()
        bad = self.request_list('tampered-source', ok=False)
        self.assertEqual(bad['code'], 'invalid_history')
        self.assertEqual(self.urls, [])

    def test_tls_error_does_not_fail_over_to_backup(self):
        error = httpx.ConnectError('tls')
        error.__cause__ = ssl.SSLError('bad cert')

        def reply(url):
            if url == public_nodes.FRESH_URL:
                raise error
            return self.fresh()

        self.transport(reply)
        result = self.request_list('tls-fail', ok=False)
        self.assertEqual(result['code'], 'tls_error')
        self.assertEqual(self.urls, [public_nodes.FRESH_URL])
        self.assertFalse((self.home / 'tls-fail').exists())

    def test_update_follows_safe_github_redirect_and_refuses_unsafe_redirect(self):
        name, raw = self.catalog()
        primary = f'{pack.PROJECT_URL}/releases/download/v{VERSION}/'
        safe_url = f'https://release-assets.githubusercontent.com/github-production-release-asset/{name}'
        evil_url = f'https://evil.example/{name}'
        target = [safe_url]

        def reply(url):
            if url == primary + 'updates.json':
                return raw
            if url == primary + name:
                return httpx.Response(302, headers={'location': target[0]})
            if url == safe_url:
                return dmg()
            return httpx.Response(503)

        self.transport(reply)
        report = self.update(raw, output='safe-redir')
        self.assertTrue(report['ok'])
        self.assertEqual(report['source'], 'github')
        self.assertEqual(self.urls, [primary + 'updates.json', primary + name, safe_url])
        self.assertEqual((self.home / 'safe-redir' / name).read_bytes(), dmg())

        self.urls.clear()
        target[0] = evil_url
        refused = self.update(raw, ok=False, output='bad-redir')
        self.assertEqual(refused['code'], 'unsafe_redirect')
        self.assertEqual(self.urls, [primary + 'updates.json', primary + name])
        self.assertFalse((self.home / 'bad-redir').exists())

    def test_multi_arch_four_platform_pack_and_truncated_signature(self):
        extra = {
            f'proxy-workbench-{VERSION}-macos-x86_64.dmg': dmg(),
            origin.appimage_name(VERSION, 'arm64'): b'\x7fELF' + bytes(60),
            f'workbench-vpn-{VERSION}-android-armv7.apk': b'PK\x03\x04' + bytes(60),
        }
        all_apps = {**self.apps, **extra}
        for name, raw in extra.items():
            (self.release / name).write_bytes(raw)
        self.sums = origin.checksum_bytes({name: sha(raw) for name, raw in all_apps.items()})
        (self.release / origin.INDEX).write_bytes(self.sums)
        plan = self.build(dry=True)
        self.build()
        self.assertEqual(plan['bytes'], self.file.stat().st_size)
        info = self.cli('verify', self.file, *self.args)
        self.assertEqual(info['bytes'], plan['bytes'])
        self.cli('unpack', self.file, *self.args, '--output', self.out)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, all_apps)
        line = self.file.read_bytes().splitlines(keepends=True)[0]
        self.file.write_bytes(line + b'\x00' * 10)
        short = self.cli('verify', self.file, *self.args, ok=False)
        self.assertEqual(short['code'], 'invalid_pack_signature')
