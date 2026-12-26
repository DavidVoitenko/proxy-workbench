"""Exercise only simulated networksetup, scutil, GNOME and systemd."""
import json
import os
from pathlib import Path
from unittest.mock import patch

from proxy_workbench.repair import plan, unix
from proxy_workbench.unblock.nodes.model import UnblockError
from .test_plan import Fixture, _try_symlink


class Mac(Fixture):
    platform = 'darwin'

    def setUp(self):
        super().setUp()
        self.managed = False
        self.device_profiles = False
        self.enabled = dict(webproxy=True, securewebproxy=True, socksfirewallproxy=False, autoproxyurl=True)
        self.dns = ['127.0.0.1']

    def fake(self, tool, *args):
        if tool == 'netstat':
            if args[-1] == 'inet':
                return 'default 192.0.2.1 UGScg en0\n'
            return ''
        if tool == 'profiles':
            if args[0] == 'status':
                return 'Enrolled via DEP: No\nMDM enrollment: No'
            return '1 profile' if self.managed else 'There are no configuration profiles installed'
        if tool == 'system_profiler':
            return json.dumps({'SPConfigurationProfileDataType': [{'_name': 'MDM'}] if self.device_profiles else []})
        if tool == 'launchctl':
            return '125 0 com.tunnelblick.helper'
        if tool == 'ifconfig':
            return 'en0: flags=1<UP>\nutun2: flags=0<POINTOPOINT>'
        if tool == 'scutil':
            return 'nameserver[0] : 127.0.0.1' if args[0] == '--dns' else 'ProxyAutoConfigEnable : 1'
        self.assertEqual('networksetup', tool)
        if args[0] == '-listnetworkserviceorder':
            return '(1) Wi-Fi\n(Hardware Port: Wi-Fi, Device: en0)\n(2) Ethernet\n(Hardware Port: USB, Device: en2)'
        self.assertEqual('Wi-Fi', args[1])
        if args[0] == '-getdnsservers':
            return '\n'.join(self.dns) if self.dns else "There aren't any DNS Servers set on Wi-Fi."
        if args[0].startswith('-set'):
            self.changes.append(args)
            if args[0] == '-setdnsservers':
                self.dns = [] if args[2] == 'Empty' else list(args[2:])
            else:
                name = args[0][4:-5]
                self.enabled['autoproxyurl' if name == 'autoproxy' else name] = args[2] == 'on'
            return ''
        name = args[0][4:]
        props = ('URL: https://private.invalid/script' if name == 'autoproxyurl' else
                 'Server: 127.0.0.1\nPort: 8888\nAuthenticated Proxy Enabled: 0')
        return 'Enabled: ' + ('Yes' if self.enabled[name] else 'No') + '\n' + props

    def test_active_service_only_select_and_restore(self):
        initial = self.enabled.copy()
        result, _ = self.review()
        self.assertFalse(self.changes)
        self.assertNotIn('private', str(result))
        self.assertIn('Tunnelblick', [r['owner'] for r in result['rows']])
        self.apply('proxy', 'pac', 'dns')
        self.assertEqual(dict(initial, webproxy=False, autoproxyurl=False), self.enabled)
        self.assertEqual([], self.dns)
        self.apply('proxy', 'pac', 'dns', undo=True)
        self.assertEqual(initial, self.enabled)
        self.assertEqual(['127.0.0.1'], self.dns)

    def test_managed_profile_blocks_even_after_preview(self):
        preview, selected = self.choose('proxy')
        self.managed = True
        self.assertEqual('managed', self.review()[0]['blocked'])
        with self.assertRaises(UnblockError):
            plan.change(self.host(), preview, selected, undo=False, confirmed=True)
        self.assertFalse(self.changes)

    def _protect_during_read(self, kind, option):
        before, busy = self.fake, False
        preview, ids = self.choose(kind)

        def fake(tool, *args):
            nonlocal busy
            if tool == 'networksetup' and args[0] == option and (self.host().directory / 'undo.json').exists():
                busy = True
            return before(tool, *args)

        with patch.object(self, 'fake', fake), self.assertRaisesRegex(UnblockError, 'settings_changed'):
            plan.change(self.host(), preview, ids, undo=False, confirmed=True, busy=lambda: busy)
        self.assertTrue(busy)
        self.assertFalse(self.changes)
        self.apply(kind, undo=True)

    def test_protection_started_during_the_last_proxy_read(self):
        self._protect_during_read('proxy', '-getwebproxy')

    def test_protection_started_during_the_last_dns_read(self):
        self._protect_during_read('dns', '-getdnsservers')

    def test_wildcard_netstat_ports_and_launch_agent_writers(self):
        import plistlib
        agents = self.home / 'Library' / 'LaunchAgents'
        agents.mkdir(parents=True)
        (agents / 'com.example.writer.plist').write_bytes(plistlib.dumps(dict(
            Label='com.example.writer',
            ProgramArguments=['/usr/sbin/networksetup', '-setwebproxystate', 'Wi-Fi', 'on', 'secret-token'],
        )))
        (agents / 'com.example.vpn.plist').write_bytes(plistlib.dumps(dict(
            Label='com.example.hiddify',
            Program='/Applications/Hiddify.app/Contents/MacOS/Hiddify',
        )))
        (agents / 'com.example.off.plist').write_bytes(plistlib.dumps(dict(
            Label='com.example.disabled',
            Disabled=True,
            ProgramArguments=['/usr/sbin/networksetup', '-setwebproxystate', 'Wi-Fi', 'on'],
        )))
        target = self.home / 'secret.plist'
        target.write_bytes(plistlib.dumps(dict(Label='com.example.linked', Program='networksetup -setwebproxy')))
        linked_plist = _try_symlink(agents / 'com.example.link.plist', target)

        base_fake = self.fake
        self.wpad = '0'

        def fake(tool, *args):
            if tool == 'netstat' and '-p' in args:
                if args[-1] == 'tcp':
                    return 'tcp4 0 0 127.0.0.1.8888 *.* LISTEN\ntcp4 0 0 *.* *.* CLOSED'
                return 'udp4 0 0 *.* *.*'
            if tool == 'scutil' and args[0] != '--dns':
                return f'ProxyAutoConfigEnable : 1\nProxyAutoDiscoveryEnable : {self.wpad}'
            return base_fake(tool, *args)

        self.fake = fake
        result, _ = self.review()
        self.assertNotIn('secret-token', str(result))
        dns_rows = [r for r in result['rows'] if r['kind'] == 'dns' and r['detail'].startswith('Wi-Fi')]
        self.assertEqual(1, len(dns_rows))
        self.assertEqual('missing', dns_rows[0]['state'])
        self.assertEqual('apply', dns_rows[0].get('change'))
        proxy_rows = [r for r in result['rows'] if r['kind'] == 'proxy']
        self.assertEqual('local', proxy_rows[0]['state'])
        pac_rows = [r for r in result['rows'] if r['kind'] == 'pac']
        self.assertEqual(1, len(pac_rows))
        startups = {r['detail']: r for r in result['rows'] if r['kind'] == 'startup'}
        self.assertEqual('writer', startups['com.example.writer']['state'])
        self.assertEqual('suspect', startups['com.example.hiddify']['state'])
        self.assertNotIn('com.example.disabled', startups)
        if linked_plist:
            self.assertNotIn('com.example.linked', startups)
        self.wpad = '1'
        result_wpad, _ = self.review()
        self.assertEqual(2, len([r for r in result_wpad['rows'] if r['kind'] == 'pac']))

    def test_device_configuration_profile_blocks_changes(self):
        self.device_profiles = True
        result, (_, choices) = self.review()
        self.assertEqual('managed', result['blocked'])
        self.assertEqual({}, choices)

    def test_incomplete_launch_agent_does_not_break_the_whole_inspection(self):
        agents = self.home / 'Library' / 'LaunchAgents'
        agents.mkdir(parents=True)
        (agents / 'broken.plist').write_bytes(b'<?xml version="1.0"?><plist><dict>')
        result, _ = self.review()
        self.assertTrue(any(r['kind'] == 'proxy' and r['state'] == 'missing' for r in result['rows']))
        self.assertFalse(self.changes)

    def test_cancel_stops_reading_startup_files(self):
        agents = self.home / 'Library' / 'LaunchAgents'
        agents.mkdir(parents=True)
        for name in ('one.plist', 'two.plist'):
            (agents / name).touch()
        with patch.object(unix, '_read_startup_file', return_value=None) as read:
            with self.assertRaisesRegex(UnblockError, 'cancelled'):
                plan.review(self.host(stopped=lambda: read.called))
            self.assertEqual(read.call_count, 1)

    def test_cancel_during_directory_scan_does_not_collect_the_rest(self):
        from contextlib import nullcontext
        agents = self.home / 'Library' / 'LaunchAgents'
        agents.mkdir(parents=True)
        listed = []

        def entries():
            for i in range(200):
                listed.append(i)
                yield agents / f'{i}.plist'

        with patch.object(os, 'scandir', return_value=nullcontext(entries())):
            with self.assertRaisesRegex(UnblockError, 'cancelled'):
                plan.review(self.host(stopped=lambda: bool(listed)))
        self.assertEqual(listed, [0])

    def test_live_scutil_proxy_and_pac_shown_when_service_is_off(self):
        self.enabled = dict.fromkeys(self.enabled, False)
        base_fake = self.fake

        def fake(tool, *args):
            if tool == 'scutil' and args[0] == '--proxy':
                return 'HTTPEnable : 1\nHTTPProxy : 127.0.0.1\nHTTPPort : 9001\nProxyAutoConfigEnable : 1'
            return base_fake(tool, *args)

        self.fake = fake
        result, _ = self.review()
        self.assertTrue(any(r['kind'] == 'proxy' and r['detail'] == 'HTTP 127.0.0.1:9001' for r in result['rows']))
        self.assertTrue(any(r['kind'] == 'pac' and r['detail'] == 'WPAD / PAC' for r in result['rows']))

    def test_startup_read_refuses_symlink_swap(self):
        if not hasattr(os, 'O_NOFOLLOW'):
            self.skipTest('O_NOFOLLOW unavailable')
        agents = self.home / 'Library' / 'LaunchAgents'
        agents.mkdir(parents=True)
        entry = agents / 'com.example.vpn.plist'
        entry.write_bytes(b'original')
        secret = self.home / 'secret.plist'
        secret.write_bytes(b'secret')
        real_lstat = Path.lstat

        def swap(path, *args, **kwargs):
            info = real_lstat(path, *args, **kwargs)
            if path == entry:
                entry.unlink()
                entry.symlink_to(secret)
            return info

        with patch.object(Path, 'lstat', swap):
            with self.assertRaises(OSError):
                unix._read_startup_file(entry)


class Linux(Fixture):
    platform = 'linux'

    def setUp(self):
        super().setUp()
        self.mode = 'manual'
        self.locked = False

    def fake(self, tool, *args):
        if tool == 'gsettings':
            if args[0] == 'writable':
                return 'false' if self.locked else 'true'
            if args[0] == 'set':
                self.changes.append(args)
                self.mode = args[-1]
                return ''
            return {('proxy', 'mode'): self.mode, ('http', 'host'): "'127.0.0.1'", ('http', 'port'): '8123',
                    ('proxy', 'autoconfig-url'): "'http://private.invalid/'"}.get(
                        (args[1].rsplit('.', 1)[-1], args[2]), "''")
        if tool == 'nmcli':
            raise FileNotFoundError
        if tool == 'ip':
            if 'link' in args:
                return '1: wg0: <UP,POINTOPOINT>\n2: lo: <UP,LOOPBACK>'
            return 'default via 192.0.2.1 dev wg0'
        if tool == 'systemctl':
            return 'tailscaled.service loaded active running Tailscale'
        if tool == 'ss':
            return 'udp UNCONN 0 0 127.0.0.53:53 0.0.0.0:*\ntcp LISTEN 0 1 127.0.0.1:8123 0.0.0.0:*'
        if tool == 'resolvectl':
            raise FileNotFoundError
        self.assertEqual((tool, args), ('cat', ('/etc/resolv.conf',)))
        return 'nameserver 127.0.0.53'

    def test_dns_stub_is_not_a_fault_and_manual_proxy_restores(self):
        result, _ = self.review()
        self.assertNotIn('private', str(result))
        rows = {r['kind']: r for r in result['rows']}
        self.assertEqual(('local', 'local'), (rows['dns']['state'], rows['proxy']['state']))
        self.assertNotIn('change', rows['dns'])
        self.assertEqual('VPN', rows['route']['owner'])
        self.assertEqual('Tailscale', rows['service']['owner'])
        self.apply('proxy')
        self.assertEqual('none', self.mode)
        self.apply('proxy', undo=True)
        self.assertEqual('manual', self.mode)

    def test_pac_mode_and_locked_desktop(self):
        self.mode = 'auto'
        self.apply('pac')
        self.assertEqual('none', self.mode)
        self.locked = True
        self.assertFalse(self.review()[1][1])
        self.locked = False
        self.apply('pac', undo=True)
        self.assertEqual('auto', self.mode)

    def test_protection_started_during_the_last_writability_check(self):
        before, busy = self.fake, False
        preview, ids = self.choose('proxy')

        def fake(tool, *args):
            nonlocal busy
            if tool == 'gsettings' and args[0] == 'writable' and (self.host().directory / 'undo.json').exists():
                busy = True
            return before(tool, *args)

        with patch.object(self, 'fake', fake), self.assertRaisesRegex(UnblockError, 'settings_changed'):
            plan.change(self.host(), preview, ids, undo=False, confirmed=True, busy=lambda: busy)
        self.assertTrue(busy)
        self.assertFalse(self.changes)

    def test_proxy_moved_to_another_protocol_invalidates_preview_and_undo(self):
        before = self.fake
        scheme = 'http'

        def fake(tool, *args):
            if tool == 'gsettings' and args[0] == 'get' and args[-1] in ('host', 'port'):
                if args[1].endswith('.' + scheme):
                    return "'127.0.0.1'" if args[-1] == 'host' else '8123'
                return "''"
            return before(tool, *args)

        self.fake = fake
        preview, ids = self.choose('proxy')
        scheme = 'https'
        with self.assertRaisesRegex(UnblockError, 'settings_changed'):
            plan.change(self.host(), preview, ids, undo=False, confirmed=True)
        self.assertFalse(self.changes)
        self.apply('proxy')
        scheme = 'socks'
        result, (_, choices) = self.review()
        self.assertEqual(result['conflicts'], 1)
        self.assertFalse(choices)
        self.assertEqual(self.mode, 'none')

    def test_unavailable_tools(self):
        def missing(*args, **kwargs):
            raise FileNotFoundError
        self.reply = missing
        result, (_, choices) = self.review()
        self.assertFalse(choices)
        self.assertTrue(all(r['state'] == 'unknown' for r in result['rows'] if r['kind'] not in ('env', 'docker')))

    def test_nmcli_user_dns_apply_undo_and_autostart_writers(self):
        autostart = self.home / '.config' / 'autostart'
        autostart.mkdir(parents=True)
        (autostart / 'writer.desktop').write_text(
            '[Desktop Entry]\nName=ProxyFixer\nExec=gsettings set org.gnome.system.proxy mode manual secret-val\n',
            encoding='utf-8')
        (autostart / 'vpn.desktop').write_text(
            '[Desktop Entry]\nName=Amnezia\nExec=/usr/bin/amnezia\n', encoding='utf-8')
        (autostart / 'hidden.desktop').write_text(
            '[Desktop Entry]\nName=HiddenWriter\nHidden=true\nExec=gsettings set org.gnome.system.proxy mode manual\n',
            encoding='utf-8')
        linked = self.home / 'linked.desktop'
        linked.write_text('[Desktop Entry]\nName=Linked\nExec=gsettings set org.gnome.system.proxy mode manual\n',
                          encoding='utf-8')
        linked_desktop = _try_symlink(autostart / 'linked.desktop', linked)

        user_uuid = '11111111-1111-1111-1111-111111111111'
        shared_uuid = '22222222-2222-2222-2222-222222222222'
        state = {user_uuid: ('yes', '127.0.0.1'), shared_uuid: ('yes', '127.0.0.2')}
        base_fake = self.fake

        def fake(tool, *args):
            if tool == 'ss':
                return 'udp UNCONN 0 0 *:* 0.0.0.0:*\ntcp LISTEN 0 1 127.0.0.1:8123 0.0.0.0:*'
            if tool == 'id':
                return 'alice'
            if tool == 'nmcli':
                if 'show' in args and '--active' in args:
                    return (f'{user_uuid}:802-11-wireless:wlan0\n'
                            f'{shared_uuid}:802-3-ethernet:eth0')
                if 'show' in args and 'uuid' in args:
                    uid = args[args.index('uuid') + 1]
                    owner = 'user:alice' if uid == user_uuid else ''
                    ignore, dns = state[uid]
                    return f'{owner}\nauto\n{ignore}\n{dns}\n'
                if 'modify' in args:
                    uid = args[args.index('uuid') + 1]
                    idx = args.index('ipv4.ignore-auto-dns')
                    dns_idx = args.index('ipv4.dns')
                    state[uid] = (args[idx + 1], args[dns_idx + 1])
                    self.changes.append(args)
                    return ''
                if 'reapply' in args:
                    return ''
            return base_fake(tool, *args)

        self.fake = fake
        result, _ = self.review()
        self.assertNotIn('secret-val', str(result))
        startups = {r['detail']: r for r in result['rows'] if r['kind'] == 'startup'}
        self.assertEqual('writer', startups['ProxyFixer']['state'])
        self.assertEqual('suspect', startups['Amnezia']['state'])
        self.assertNotIn('HiddenWriter', startups)
        if linked_desktop:
            self.assertNotIn('Linked', startups)
        wlan_dns = next(r for r in result['rows'] if r['kind'] == 'dns' and r['detail'].startswith('wlan0'))
        eth_dns = next(r for r in result['rows'] if r['kind'] == 'dns' and r['detail'].startswith('eth0'))
        self.assertEqual('missing', wlan_dns['state'])
        self.assertEqual('apply', wlan_dns.get('change'))
        self.assertNotIn('change', eth_dns)
        self.apply('dns')
        self.assertEqual(('no', ''), state[user_uuid])
        self.apply('dns', undo=True)
        self.assertEqual(('yes', '127.0.0.1'), state[user_uuid])

    def test_failed_linux_service_with_plain_flag(self):
        base_fake = self.fake

        def fake(tool, *args):
            if tool == 'systemctl':
                return ('openvpn.service loaded failed failed OpenVPN\n' if '--plain' in args else
                        '● openvpn.service loaded failed failed OpenVPN\n')
            return base_fake(tool, *args)

        self.fake = fake
        result, _ = self.review()
        self.assertTrue(any(r['kind'] == 'service' and r['owner'] == 'OpenVPN' and r['state'] == 'off'
                            for r in result['rows']))
