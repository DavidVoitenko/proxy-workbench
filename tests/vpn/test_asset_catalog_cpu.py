"""Approved signed core updates use one exact CPU build. No core is run."""
import gzip
import io
import json
import os
import sys
import unittest
import zipfile
from unittest.mock import patch

from proxy_workbench.vpn import distribution as dist
from tests.delivery.catalog import test_resumeproxy213 as desktop
from tests.vpn import test_signedmirror212 as cli
from tests.delivery.catalog.test_asset_catalog149 import Response
from tests.vpn.test_vpn_distribution import sha


def release(fx, version, previous=None):
    """Every OS, version and CPU variant has distinct inert archive and program bytes."""
    doc = dict(version=version, targets={}, compatible={})
    if previous:
        doc['previous'] = previous
    for target in dist.COMPATIBLE_TARGETS:
        for section, key in [('compatible', target), ('targets', target.removesuffix('-compatible'))]:
            body = f'{key} {version}'.encode()
            name = f'mihomo-{key}-{version}'
            member = None
            if key.startswith('windows-'):
                member = f'mihomo-{key}.exe'
                stream = io.BytesIO()
                with zipfile.ZipFile(stream, 'w') as archive:
                    archive.writestr(member, body)
                raw = stream.getvalue()
                name += '.zip'
            else:
                raw = gzip.compress(body)
                name += '.gz'
            (fx.manifest.parent / name).write_bytes(raw)
            doc[section][key] = dict(archive=name, member=member, archive_size=len(raw), archive_sha256=sha(raw),
                                     size=len(body), sha256=sha(body))
    fx.manifest.write_text(json.dumps(doc))
    return doc


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class SignedCpu(unittest.TestCase):
    def setUp(self):
        self.fx = cli.SignedCore()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.app = self.fx.app
        self.active = self.fx.live / 'active.json'
        self.app.http.side_effect = self.reply
        self.requests = []

    def reply(self, host, path, deadline, **options):
        if '/mihomo/' not in path:
            return self.fx.reply(host, path, deadline, **options)
        self.requests.append(path)
        return Response((self.app.home / path.split('/')[-1]).read_bytes())

    def select(self, cpu):
        section, target = ('compatible', self.target) if cpu == 'compatible' else ('targets', self.base)
        archive = self.app.home / self.fx.config[section][target]['archive']
        code, text = self.app.invoke('vpn', '--data', self.app.data, '--cpu', cpu, '--archive', archive)
        self.assertEqual(code, 0, text)

    def start(self, base='linux-amd64'):
        self.fx.target.return_value = self.base = base
        self.target = base + '-compatible'
        self.fx.config = release(self.fx, 'v1.0.0')
        self.select('compatible')
        self.fx.config = release(self.fx, 'v2.0.0', self.fx.config)
        self.row = self.fx.config['compatible'][self.target]

    def prepare(self, *args):
        code, text = self.app.invoke('asset-catalog', 'prepare', '--data', self.app.data, '--core', *args)
        result = json.loads(text)
        self.assertEqual(code, 0 if result['ok'] else 1)
        return result

    def mirror_plan(self):
        doc = dict(version=7, catalog_sha256=self.app.pins[7], mirrors=['gcs:first-bucket'])
        (self.app.data / 'asset-mirrors.json').write_text(json.dumps(doc))

    def test_prepare_and_update_preserve_compatible_and_rollback(self):
        self.start()
        self.fx.publish()
        self.mirror_plan()
        plan = self.prepare()
        self.assertEqual(plan['plan']['core']['target'], self.target)
        self.app.http.assert_not_called()
        ready = self.prepare('--download', plan['download_sha256'])
        self.assertEqual(ready['code'], 'updates_cached')
        self.assertEqual(self.requests, ['/first-bucket/mihomo/v2.0.0/' + self.row['archive']])
        self.app.http.reset_mock()
        self.assertEqual(self.prepare('--verify-cache'), ready)
        preview = self.fx.update('--preview')
        self.assertEqual(preview['preview']['mihomo']['compatible'], sorted(dist.COMPATIBLE_TARGETS))
        self.assertEqual(preview['core'], dict(self.row, target=self.target, version='v2.0.0'))
        self.assertEqual(preview['current']['cpu'], 'compatible')
        approval = ready['verified']['core']['install_sha256']
        self.assertEqual(preview['install_sha256'], approval)
        done = self.fx.update('--install-core', approval)
        self.assertEqual(done['code'], 'core_installed')
        self.assertEqual(done['current'], dict(ok=True, code='ok', platform=self.base, cpu='compatible',
                                               version='v2.0.0', previous='v1.0.0', rollback_available=True))
        self.assertEqual(dist.resolve(self.app.data).read_bytes(), b'linux-amd64-compatible v2.0.0')
        self.assertEqual(self.app.invoke('vpn', '--data', self.app.data, '--rollback')[0], 0)
        self.assertEqual(dist.resolve(self.app.data).read_bytes(), b'linux-amd64-compatible v1.0.0')
        self.app.http.assert_not_called()

    def test_missing_or_different_signed_build_never_requests_an_archive(self):
        self.start('darwin-amd64')
        current = self.active.read_bytes()
        doc = self.fx.config
        other = 'linux-amd64-compatible'
        for number, (rows, code) in enumerate([
            (None, 'platform_mismatch'),
            ({other: doc['compatible'][other]}, 'platform_mismatch'),
            ({self.target: dict(self.row, sha256='1' * 64)}, 'core_pin_mismatch'),
            ({self.target: dict(self.row, archive_sha256='1' * 64)}, 'core_pin_mismatch'),
        ], 7):
            config = dict(version=doc['version'], targets=doc['targets'])
            if rows:
                config['compatible'] = rows
            self.fx.publish(number, config)
            self.assertEqual(self.fx.update(*cli._FETCH, version=number)['code'], code)
        self.assertEqual(self.requests, [])
        self.assertEqual(self.active.read_bytes(), current)

    def test_standard_archive_cannot_repair_missing_compatible_binary(self):
        self.start()
        self.fx.publish()
        dist.resolve(self.app.data).rename(self.app.home / 'retired')
        standard = self.app.home / self.fx.config['targets'][self.base]['archive']

        def wrong(host, path, deadline, **options):
            if '/mihomo/' in path:
                self.assertTrue(path.endswith('/' + self.row['archive']))
                return Response(standard.read_bytes())
            return self.fx.reply(host, path, deadline, **options)

        self.app.http.side_effect = wrong
        self.assertEqual(self.fx.update(*cli._FETCH)['code'], 'archive_mismatch')
        self.assertFalse(list(self.fx.cache.glob('*.archive')))
        self.assertEqual(json.loads(self.active.read_text())['platform'], self.target)

    def test_two_cached_archives_do_not_share_approval(self):
        self.start('windows-amd64')
        self.fx.publish()
        self.mirror_plan()
        plan = self.prepare()
        first = self.fx.update(*cli._FETCH)
        self.assertEqual(first['core']['member'], 'mihomo-windows-amd64-compatible.exe')
        self.select('standard')
        self.app.http.reset_mock()
        self.assertEqual(self.prepare('--download', plan['download_sha256'])['code'], 'download_plan_mismatch')
        self.app.http.assert_not_called()
        second = self.fx.update(*cli._FETCH)
        self.assertEqual(second['core']['target'], self.base)
        self.assertNotIn('cpu', second['current'])
        self.assertEqual(len(list(self.fx.cache.glob('*.archive'))), 2)
        self.assertEqual(self.fx.update('--install-core', first['install_sha256'])['code'], 'install_plan_mismatch')
        self.assertEqual(dist.resolve(self.app.data).read_bytes(), b'windows-amd64 v2.0.0')

    def test_selection_changed_during_transfer(self):
        self.start()
        self.fx.publish()

        def switch(host, path, deadline, **options):
            if '/mihomo/' in path:
                self.select('standard')
            return self.reply(host, path, deadline, **options)

        self.app.http.side_effect = switch
        self.assertEqual(self.fx.update(*cli._FETCH)['code'], 'changed_file')
        self.assertEqual(len(self.requests), 1)
        self.assertFalse(list(self.fx.cache.glob('*.archive')))

    def test_changed_selection_at_installer_entry_blocks_same_cpu_write(self):
        self.start()
        self.fx.publish()
        approval = self.fx.update(*cli._FETCH)['install_sha256']
        install = dist.install

        def replace(data, **options):
            self.active.write_bytes(self.active.read_bytes() + b' ')
            return install(data, **options)

        with patch.object(dist, 'install', replace):
            self.assertEqual(self.fx.update('--install-core', approval)['code'], 'changed_file')
        self.assertFalse((self.fx.live / self.row['archive'][:-3]).exists())
        self.assertEqual(dist.resolve(self.app.data).read_bytes(), b'linux-amd64-compatible v1.0.0')

    def test_changed_approval_under_writer_prevents_activation(self):
        self.start()
        self.fx.publish()
        approval = self.fx.update(*cli._FETCH)['install_sha256']
        original = self.active.read_bytes()
        binary = dist._binary

        def after_staging(root, pin):
            result = binary(root, pin)
            if pin.version == 'v2.0.0':
                (self.app.cache / 'v7' / 'mihomo.json').write_bytes(b'{}')
            return result

        with patch.object(dist, '_binary', after_staging):
            self.assertEqual(self.fx.update('--install-core', approval)['code'], 'changed_file')
        self.assertEqual(self.active.read_bytes(), original)

    def test_reject_cross_platform_selection_and_malformed_variant_table(self):
        self.start()
        self.fx.publish()
        self.fx.target.return_value = 'darwin-amd64'
        self.assertEqual(self.fx.update(*cli._FETCH)['code'], 'platform_mismatch')
        self.app.http.assert_not_called()
        metadata = self.app.home / 'malformed'
        for rows in (None, {}, {'linux-arm64-compatible': self.row}, {self.base: self.row},
                     {self.target: dict(self.row, archive=self.fx.config['targets'][self.base]['archive'])}):
            metadata.write_text(json.dumps(dict(self.fx.config, compatible=rows)))
            report = self.app.asset('create', 8, '--output', self.app.home / 'v8',
                                    '--key-stdin', '--asset', 'mihomo', metadata)
            self.assertEqual(report['code'], 'invalid_asset')


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DesktopCpu(unittest.TestCase):
    def test_owner_tickets_bind_the_selected_build(self):
        app = desktop.DesktopCore()
        self.addCleanup(app.doCleanups)
        target = 'windows-amd64-compatible'

        def metadata():
            app.target.return_value = 'windows-amd64'
            old = release(app, 'v1.0.0')
            dist.install(app.home, cpu='compatible', archive=app.home / old['compatible'][target]['archive'])
            return release(app, 'v2.0.0', old)

        app.release = metadata
        app.setUp()
        doc = json.loads(app.files['mihomo.json'])
        archive = doc['compatible'][target]['archive']

        def reply(host, path, deadline, **options):
            if '/mihomo/' not in path:
                return app.reply(host, path, deadline, **options)
            self.assertEqual(path, '/first-bucket/mihomo/v2.0.0/' + archive)
            return Response((app.home / archive).read_bytes())

        app.http.side_effect = reply
        preview = app.post(app.download(), 'core_planned')
        self.assertEqual(preview['core']['target'], target)
        self.assertEqual(preview['current']['cpu'], 'compatible')
        app.http.reset_mock()
        done = app.post(app.install(), 'core_installed')
        self.assertEqual(done['current']['cpu'], 'compatible')
        self.assertEqual(dist.resolve(app.home).read_bytes(), b'windows-amd64-compatible v2.0.0')
        app.http.assert_not_called()
        stale = app.download()
        dist.install(app.home, cpu='standard', archive=app.home / doc['targets']['windows-amd64']['archive'])
        app.post(stale, 'install_plan_mismatch')
        app.http.assert_not_called()
