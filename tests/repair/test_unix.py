"""Exercise only simulated networksetup, scutil, GNOME and systemd."""
from proxy_workbench.repair import plan
from proxy_workbench.unblock.nodes.model import UnblockError
from .test_plan import Fixture


class Mac(Fixture):
    platform = 'darwin'

    def setUp(self):
        super().setUp()
        self.managed = False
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

    def test_unavailable_tools(self):
        def missing(*args, **kwargs):
            raise FileNotFoundError
        self.reply = missing
        result, (_, choices) = self.review()
        self.assertFalse(choices)
        self.assertTrue(all(r['state'] == 'unknown' for r in result['rows'] if r['kind'] not in ('env', 'docker')))
