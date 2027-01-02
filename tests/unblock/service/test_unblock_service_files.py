"""Files from the page, the core from a file, the hand-off page and what a field report may use."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest import mock
import zipfile

from proxy_workbench.unblock.diagnosis import diagnose
from proxy_workbench.unblock.sharing import handoff
from proxy_workbench.unblock.service import files as service_files, network as service_network, tools as service_tools
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.unblock.service import test_unblock_service as base


CORE = b'pinned core archive' * 100


class Case(base.Case):
    def upload(self, data, part=1 << 20):
        ident = self.ok('upload.begin', name='../../evil.pwopen', size=len(data))['upload']
        for offset in range(0, len(data), part):
            text = base64.b64encode(data[offset:offset + part]).decode()
            self.assertEqual(self.ok('upload.part', upload=ident, offset=offset, data=text)['received'],
                             min(len(data), offset + part))
        return ident

    def parts(self):
        folder = self.data / 'unblock' / 'uploads'
        return list(folder.iterdir()) if folder.exists() else []


class UploadTests(Case):
    def test_a_bundle_is_checked_and_then_kept_from_one_upload(self):
        self.ok('add', text=base.link('One'))
        made = self.ok('handoff.create', ids=[self.ident('One')])
        ident = self.upload(Path(made['path']).read_bytes(), 1000)
        path, = self.parts()
        self.assertTrue(path.name.startswith('part-'))
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(self.act('handoff.open', upload=ident)['code'], 'password_required')
        self.assertEqual(len(self.ok('handoff.open', upload=ident, password=made['password'])['nodes']), 1)
        self.ok('remove', ids=[self.ident('One')])
        self.assertEqual(self.ok('handoff.open', upload=ident, password=made['password'], keep=True)['added'], 1)
        self.assertEqual(self.parts(), [])
        self.assertEqual(self.act('handoff.open', upload=ident)['code'], 'upload_missing')

    def test_parts_are_exact(self):
        ident = self.ok('upload.begin', name='x', size=10)['upload']

        def part(offset, data, upload=ident):
            return self.act('upload.part', upload=upload, offset=offset, data=data).get('code')
        four = base64.b64encode(b'four').decode()
        self.assertEqual(part(1, four), 'upload_out_of_order')
        self.assertIsNone(part(0, four))
        self.assertEqual(part(0, four), 'upload_out_of_order')
        self.assertEqual(part(4, '%%%'), 'upload_damaged')
        self.assertEqual(part(4, base64.b64encode(b'sevenxx').decode()), 'file_too_large')
        self.assertEqual(part(4, four, 'other'), 'upload_missing')
        self.assertEqual(self.act('handoff.open', upload=ident)['code'], 'upload_incomplete')
        self.ok('upload.cancel', upload=ident)
        self.assertEqual((part(4, four), self.parts()), ('upload_missing', []))

    def test_limits(self):
        self.assertEqual(self.act('upload.begin', name='x', size=service_files.Uploads.LIMIT + 1)['code'], 'file_too_large')
        self.assertEqual(self.act('upload.begin', name='x', size=0)['code'], 'empty_file')
        with mock.patch.object(service_files.shutil, 'disk_usage', return_value=SimpleNamespace(free=1000)):
            self.assertEqual(self.act('upload.begin', name='x', size=10)['code'], 'disk_full')
        first = self.ok('upload.begin', name='x', size=10)['upload']
        self.ok('upload.begin', name='y', size=10)
        self.assertEqual(len(self.parts()), 1)
        self.assertEqual(self.act('upload.cancel', upload=first)['code'], 'upload_missing')

    def test_an_abandoned_upload_disappears(self):
        now = [0.0]
        uploads = service_files.Uploads(self.data, clock=lambda: now[0])
        uploads.begin(10)
        now[0] = uploads.IDLE - 1
        self.assertTrue(uploads.expire())
        now[0] = uploads.IDLE
        self.assertFalse(uploads.expire())
        self.assertEqual(list(uploads.folder.iterdir()), [])
        uploads.begin(10)                       # A crash leaves the file, the next start removes it.
        again = service_files.Uploads(self.data)
        again.sweep()
        self.assertEqual(list(again.folder.iterdir()), [])

    def test_closing_removes_the_file(self):
        self.ok('upload.begin', name='x', size=10)
        self.service.close()
        self.assertEqual(self.parts(), [])


class CoreTests(Case):
    def setUp(self):
        super().setUp()
        pin = SimpleNamespace(archive_size=len(CORE), archive_sha256=hashlib.sha256(CORE).hexdigest(), archive='core.gz')
        self.taken = []

        def install(data, *, guard, archive=None, cpu=None, download=False, progress=None, detours=()):
            self.taken.append((archive.read_bytes(), cpu))
            return dict(ok=True, version='v9')
        for patch in (mock.patch.object(service_files, '_pins', return_value={pin.archive_sha256: (pin, 'compatible')}),
                      mock.patch('proxy_workbench.vpn.distribution.install', install)):
            patch.start()
            self.addCleanup(patch.stop)

    def bundle(self, content):
        path = self.data / 'got.pwopen'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('manifest.json', '{}')
            archive.writestr('files/renamed.bin', content)
        return path

    def test_it_comes_from_an_archive_a_bundle_or_an_upload(self):
        path = self.data / 'some name.gz'
        path.write_bytes(CORE)
        bundle = self.bundle(CORE)
        for fields in (dict(archive=f'"{path}"'), dict(archive=str(bundle)), dict(upload=self.upload(bundle.read_bytes()))):
            self.assertEqual(self.job('core.install', confirm=True, **fields)['result'], dict(version='v9'), fields)
        self.assertEqual(self.taken, [(CORE, 'compatible')] * 3)
        self.assertEqual(self.parts(), [])

    def test_only_the_pinned_bytes_are_taken(self):
        changed = CORE[:-1] + b'!'
        path = self.data / 'core.gz'
        path.write_bytes(changed)
        for source, code in ((path, 'archive_mismatch'), (self.bundle(changed), 'component_not_in_file'),
                             (self.data / 'none', 'file_unreadable')):
            self.assertEqual(self.job('core.install', confirm=True, archive=str(source))['code'], code)
        self.assertEqual(self.job('core.install', archive=str(path))['code'], 'confirm_required')
        self.assertEqual(self.taken, [])


class HandoffTests(Case):
    def test_an_installer_with_the_component_inside_does_not_get_it_twice(self):
        for name, system in (('proxy-workbench-4.0.0-windows-x64-setup.exe', 'windows-amd64'),
                             ('proxy-workbench-4.1.12-windows-x64-portable.zip', 'windows-amd64'),
                             ('proxy-workbench-4.0.0-windows-x64-portable-kit.zip', 'windows-amd64'),
                             ('proxy-workbench-4.8.0-windows-arm64-setup.exe', 'windows-arm64'),
                             ('proxy-workbench-4.8.0-windows-arm64-portable.zip', 'windows-arm64'),
                             ('proxy-workbench-4.0.0-macos-arm64.dmg', 'darwin-arm64'),
                             ('proxy-workbench-10.0.0-macos-x86_64.zip', 'darwin-amd64'),
                             ('proxy-workbench-4.0.0-linux-x86_64.AppImage', 'linux-amd64'),
                             ('proxy-workbench-4.0.0-linux-arm64.AppImage', 'linux-arm64'),
                             ('proxy-workbench-3.3.3-windows-x64-setup.exe', None),
                             ('proxy_workbench-4.0.0-py3-none-any.whl', None), ('proxy-workbench-cli.exe', None),
                             ('proxy-workbench-4.0.0-macos-arm64.manifest.json', None)):
            self.assertEqual(handoff.brings(name), system, name)
        path = self.data / 'proxy-workbench-4.0.0-macos-arm64.dmg'
        path.write_bytes(b'installer')
        with mock.patch.object(service_files, '_components', return_value=[]) as components:
            self.ok('handoff.create', files=[str(path)], components=['darwin-arm64', 'linux-amd64'])
        self.assertEqual(components.call_args.args[1], ['linux-amd64'])

    def test_the_packed_component_is_given_without_a_download(self):
        from proxy_workbench.vpn import distribution as vpn_distribution
        packed, other = self.data / 'packed.gz', self.data / 'other'
        packed.write_bytes(CORE)
        other.mkdir()
        pin = SimpleNamespace(archive_sha256=hashlib.sha256(CORE).hexdigest(), archive='core.gz')
        fetch = mock.Mock(return_value=SimpleNamespace(getvalue=lambda: CORE))
        with mock.patch.object(vpn_distribution, '_pins', return_value={'v9': pin}), \
                mock.patch.object(vpn_distribution, '_download', fetch), \
                mock.patch.object(vpn_distribution, 'packed', return_value=packed) as found:
            self.assertEqual(service_files._components(other, ['linux-amd64']), [packed])
            fetch.assert_not_called()
            packed.write_bytes(b'damaged')
            self.assertEqual(service_files._components(other, ['linux-amd64']), [other / 'core.gz'])
            found.return_value = None
            self.assertEqual(service_files._components(other, ['linux-amd64']), [other / 'core.gz'])
            fetch.assert_called_once()

    def test_paths_as_people_paste_them(self):
        plain = Path('/tmp/a b.pwopen')
        for text in ('/tmp/a b.pwopen', '"/tmp/a b.pwopen"', " '/tmp/a b.pwopen' ", '«/tmp/a b.pwopen»',
                     '“/tmp/a b.pwopen”'):
            self.assertEqual(service_tools.local_path(text), plain)
        if os.name == 'posix':
            self.assertEqual(service_tools.local_path('file:///tmp/a%20b.pwopen'), plain)
        self.assertEqual(service_tools.local_path('~/x'), Path.home() / 'x')
        for text in ('', '""', 'a\0b'):
            with self.assertRaisesRegex(UnblockError, 'invalid_path'):
                service_tools.local_path(text)

    def test_only_own_files_are_shown_in_the_file_manager(self):
        self.ok('add', text=base.link('One'))
        path = Path(self.ok('handoff.create', ids=[self.ident('One')])['path'])
        other = self.data / 'keys.txt'
        other.write_text('x')
        link = path.with_name('link.pwopen')
        with mock.patch.object(service_files, '_reveal') as reveal:
            self.ok('handoff.reveal', path=str(path))
            reveal.assert_called_once_with(path.resolve())
            self.assertEqual(self.act('handoff.reveal', path=str(other))['code'], 'not_allowed')
            self.assertEqual(self.act('handoff.reveal', path=str(path.parent))['code'], 'not_allowed')
            self.assertEqual(self.act('handoff.reveal', path=str(path) + 'x')['code'], 'not_found')
            if os.name == 'posix':
                link.symlink_to(other)
                self.assertEqual(self.act('handoff.reveal', path=str(link))['code'], 'not_allowed')
            self.assertEqual(reveal.call_count, 1)

    def test_the_file_manager_gets_a_list_of_arguments(self):
        done = SimpleNamespace(returncode=0)
        path = self.data / "it's & $(x).pwopen"
        path.write_bytes(b'x')
        with mock.patch.object(service_files.subprocess, 'run', return_value=done) as run:
            with mock.patch.object(service_files.sys, 'platform', 'darwin'):
                service_files._reveal(path)
            self.assertEqual(run.call_args.args[0], ['/usr/bin/open', '-R', str(path)])
            with mock.patch.object(service_files.sys, 'platform', 'linux'), \
                    mock.patch.object(service_files.shutil, 'which', return_value='/usr/bin/gdbus'):
                service_files._reveal(path)
            self.assertNotIn("'s", run.call_args.args[0][-2])       # Percent-encoded, so it cannot end the string.
            self.assertFalse(run.call_args.kwargs.get('shell'))
            done.returncode = 1
            with mock.patch.object(service_files.sys, 'platform', 'darwin'), \
                    self.assertRaisesRegex(UnblockError, 'file_manager_failed'):
                service_files._reveal(path)

    def test_a_public_network_is_explained(self):
        page = SimpleNamespace(warnings=['public_network'], network=dict(kind='public', reasons=['open_wifi', 'public_address']))
        with mock.patch('proxy_workbench.unblock.sharing.handoff_page.HandoffPage', return_value=page) as made:
            self.ok('add', text=base.link('One'))
            reply = self.act('handoff.page', ids=[self.ident('One')], files=['~/setup.exe'])
        self.assertEqual(reply, dict(ok=False, code='public_network', reason='open_wifi, public_address'))
        paths = made.call_args.args[0]
        self.assertEqual((paths[0], paths[1].name), (Path.home() / 'setup.exe', handoff.KEYS))
        self.assertNotIn(base.PASSWORD.encode(), paths[1].content)


class NetworkTests(Case):
    def test_the_wizard_answers_with_closed_codes(self):
        class Wizard:
            async def act(self, step, **values):
                return dict(state='install_entry', problem='ssh_auth_failed' if step == 'install' else 'words of a server')
        self.service.wizard = Wizard()
        shown = self.job('entry.act', step='install')['result']
        self.assertEqual((shown['problem'], shown['reason']), ('ssh_auth_failed', None))
        shown = self.job('entry.act', step='review')['result']
        self.assertEqual(shown['problem'], 'unavailable')

    def test_a_report_knows_only_this_network_and_week(self):
        now = ['home']
        self.service.network = lambda: now[0]
        self.service.found(diagnose.WhitelistReport(True, 'high'))
        self.service.tried('desync:split', True, target='example.org')
        self.assertTrue(self.service.limits())
        self.assertEqual(len(self.service.tries()), 1)
        now[0] = 'cafe'
        self.assertIsNone(self.service.limits())
        self.assertEqual(self.service.tries(), [])
        now[0] = 'home'
        with mock.patch('proxy_workbench.unblock.diagnosis.field_report.week_of', return_value='2030-W01'):
            self.assertEqual(self.service.tries(), [])
        for report, code in ((diagnose.Report('example.org', 443, 'offline', 'high'), 'offline'),
                             (diagnose.Report('example.org', 443, 'ok', 'high', via_tunnel=True), 'vpn_is_on')):
            self.service.found(report)
            self.assertEqual(self.act('report.preview', operator='ru-mts', network='mobile')['code'], code)

    def test_a_hidden_name_is_not_shown_without_a_yes(self):
        from proxy_workbench.unblock.ways import cdn
        self.ok('add', text='vless://11111111-2222-3333-4444-555555555555@cdn.example.org:443'
                            '?security=tls&type=ws&host=cdn.example.org&path=%2Fx#Mine')
        with mock.patch.object(cdn, 'reveals_name', return_value=True), \
                mock.patch.object(cdn, 'scan', mock.AsyncMock(return_value=[])) as scan:
            self.assertEqual(self.job('cdn.scan', id=self.ident('Mine'), count=5)['code'], 'cdn_reveals_name')
            scan.assert_not_called()
            self.assertEqual(self.job('cdn.scan', id=self.ident('Mine'), count=5, reveal_name=True)['state'], 'done')

    def test_the_entry_is_watched_while_its_chain_carries_the_traffic(self):
        self.ok('add', text=base.link('One') + '\n' + base.link('Two', 444))
        nodes = [entry.node for entry, _ in self.service.entries()]

        class Wizard:
            def connection(self):
                return nodes, None

            async def watch(self):
                for code in ('ready', 'entry_down', 'ready'):
                    yield dict(found=code)
        self.service.wizard = Wizard()
        chain = [node.key[:16] for node in nodes]
        self.ok('start', chain=chain, system_proxy=False)
        self.phase('connected')
        self.assertNotIn('entry_down', self.codes())
        self.ok('stop')
        self.phase('stopped')
        (self.data / 'unblock' / 'entry.json').write_text('{}')
        self.ok('start', chain=chain, system_proxy=False)
        base.until(lambda: self.codes().count('ready') == 1 and 'entry_down' in self.codes())
        self.ok('stop')
        base.until(lambda: 'entry' not in self.ok('state')['tools'])

    def test_an_interrupted_change_of_the_dns_is_shown(self):
        self.service.dns_switch = lambda: SimpleNamespace(status=lambda: dict(state='recovery'))
        self.assertTrue(service_network.dns_left(self.service))
        self.service.dns_switch = lambda: SimpleNamespace(status=lambda: dict(state='off'))
        self.assertFalse(service_network.dns_left(self.service))

    def test_tor_is_approved_once(self):
        from proxy_workbench.unblock.ways import tor
        program = self.data / 'tor'
        program.write_bytes(b'one')
        saved = tor.Installation(str(program), '0.4.8', hashlib.sha256(b'one').hexdigest())
        with mock.patch.object(tor, 'find', return_value=[str(program)]), \
                mock.patch.object(tor, 'connect', return_value=saved) as connect, \
                mock.patch.object(tor, 'Tor', side_effect=UnblockError('tor_failed')):
            def start(code, **fields):
                self.service._events.clear()
                self.ok('tor.start', **fields)
                base.until(lambda: code in self.codes())
                base.until(lambda: not self.ok('state')['tools']['tor']['running'])
            start('tor_failed')
            start('tor_failed')
            self.assertEqual(connect.call_count, 1)
            program.write_bytes(b'two')
            start('tor_changed')
            self.assertEqual(connect.call_count, 1)
            start('tor_failed', approve=True)
            self.assertEqual(connect.call_count, 2)

    def test_bridges_come_through_the_front_when_the_address_is_blocked(self):
        from proxy_workbench.unblock.ways import tor, tor_bridges, tor_way
        installation = mock.Mock(transports=('obfs4', 'meek_lite'))
        installation.plugin.return_value = SimpleNamespace(path='/lyrebird', sha256='0' * 64)
        installation.to_dict.return_value = dict(path='/nowhere')
        line = f"obfs4 192.0.2.1:443 {'A' * 40} cert={'A' * 70} iat-mode=0"
        advice = SimpleNamespace(bridges=[SimpleNamespace(line=line, transport='obfs4')])
        with mock.patch.object(tor, 'find', return_value=['/tor']), \
                mock.patch.object(tor, 'connect', return_value=installation), \
                mock.patch.object(tor_bridges, 'Front') as front, \
                mock.patch.object(tor_bridges, 'recommend',
                                  side_effect=[UnblockError('moat_unavailable'), advice]) as recommend:
            row = self.job('tor.bridges', country='RU')
        self.assertEqual(row['result'], dict(count=1, transports=['obfs4']))
        self.assertEqual(front.call_args.args, ('/lyrebird', '0' * 64))
        self.assertEqual(recommend.call_args.args[1:], ('RU', ('obfs4', 'meek_lite', 'vanilla')))     # Only what this Tor can use.
        self.assertNotIn('192.0.2.1', json.dumps(self.ok('state')))
        # Tor gets only bridges that answer a knock, and this address belongs to nobody.
        with mock.patch.object(tor, 'find', return_value=['/tor']), mock.patch.object(tor_way.socket, 'create_connection'), \
                mock.patch.object(tor, 'connect', return_value=installation), \
                mock.patch.dict(tor_way.Climb.__init__.__kwdefaults__, knock=lambda bridges: bridges), \
                mock.patch.object(tor, 'Tor', side_effect=UnblockError('tor_failed')) as made:
            self.ok('tor.start', bridges='saved', approve=True)
            base.until(lambda: 'tor_failed' in self.codes())
        self.assertEqual([bridge.line for bridge in made.call_args.args[2]], [line])


if __name__ == '__main__':
    unittest.main()
