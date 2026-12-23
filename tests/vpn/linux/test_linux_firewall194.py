"""Generated private pair, simulated local kernel and manager. Never run nft."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.linux import guard as vpn_linux_guard
from proxy_workbench.vpn.linux import firewall
from proxy_workbench.vpn.linux import status
from proxy_workbench.vpn.exits import Source, parse_exit


_TABLE = 'pwb_e4885602dc6d6015a5b5'
_DUMP = """table inet pwb_e4885602dc6d6015a5b5 {
    chain output {
        type filter hook output priority 0; policy drop;
        oifname "lo" counter packets 0 bytes 0 accept
        oifname "pwbtun0" counter packets 1 bytes 48 accept
        meta skuid 1000 ip daddr 93.184.216.34 tcp dport 8443 counter packets 0 bytes 0 accept
        counter packets 1 bytes 96 drop
    }
}
"""


@unittest.skipUnless(os.name == 'posix', 'Guard plans require POSIX permissions')
class Firewall(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        profile = folder / 'profile'
        exit_ = parse_exit('https://user:secret-marker@93.184.216.34:8443', source=Source.OWNER_APPROVED)
        profile.write_bytes(vpn_core.default_route_document([exit_], '93.184.216.35').to_bytes())
        profile.chmod(0o600)
        target = folder / 'guard'
        plan = vpn_linux_guard.plan(profile, target, 1000, confirm_owner=True, systemd='arm64')
        vpn_linux_guard.plan(profile, target, 1000, confirm_owner=True, systemd='arm64', confirm=plan['confirmation'])
        self.files = {firewall._BASE / name: (target / name).read_text()
                      for name in ('guard.sha256', 'enable.nft', 'remove.nft')}
        self.enterContext(patch.object(firewall, '_read', side_effect=self.files.__getitem__))
        self.enterContext(patch.object(firewall, 'sys', SimpleNamespace(platform='linux', argv=['check'])))
        self.enterContext(patch.object(status.sys, 'platform', 'linux'))
        self.enterContext(patch.object(status, 'os', SimpleNamespace(getuid=lambda: 1200, geteuid=lambda: 1200,
                                                                     getgid=lambda: 1200, getegid=lambda: 1200)))
        self.net = SimpleNamespace(st_dev=1, st_ino=2)
        self.stamp = SimpleNamespace(st_dev=11, st_ino=12, st_ctime_ns=13, st_size=14)
        self.enterContext(patch.object(firewall, '_trusted', return_value=self.stamp))
        self.enterContext(patch.object(firewall, 'os', SimpleNamespace(getuid=lambda: 0, geteuid=lambda: 0,
                                                                       stat=lambda path: self.net)))
        self.enterContext(patch.object(Path, 'read_text', return_value='boot'))
        self.now = self.enterContext(patch.object(firewall, '_now', return_value=123456789))
        self.routes = dict(ready=True, core='running', guard_unit='active', interface='present',
                           ipv4='tun', ipv6='tun', firewall_verified=False)
        self.enterContext(patch.object(status, '_snapshot', side_effect=lambda **_: self.routes.copy()))
        self.dump = _DUMP
        self.invocation = 'b' * 32
        self.run = self.enterContext(patch.object(subprocess, 'run', side_effect=self.respond))

    def respond(self, command, **options):
        self.assertEqual(options, dict(env={'LC_ALL': 'C', 'PATH': '/usr/sbin:/usr/bin:/sbin:/bin'},
                                       stdin=subprocess.DEVNULL, capture_output=True, timeout=3, check=True))
        if command == ('/usr/sbin/nft', '-n', 'list', 'table', 'inet', _TABLE):
            data = self.dump
        else:
            self.assertEqual(command, ('/usr/bin/systemctl', '--system', '--no-pager', '--no-ask-password',
                                       'show', '--property=InvocationID', '--value', 'proxy-workbench-guard.service'))
            data = self.invocation
        return subprocess.CompletedProcess(command, 0, data.encode(), b'')

    def capture(self, code=0):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            self.assertEqual(firewall._capture(), code)
        self.assertEqual(err.getvalue(), '')
        raw = out.getvalue()
        self.assertNotRegex(raw, '93[.]184|secret-marker|pwb_|/etc/')
        if code == 2:
            self.assertEqual(raw, '')
        self.files[firewall._RECEIPT] = raw

    def check(self, code, result, *extra):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            self.assertEqual(__main__.main(['vpn-policy', 'linux-status', '--verify-firewall', *extra]), code)
        self.assertNotRegex(out.getvalue() + err.getvalue(), '93[.]184|secret-marker|pwb_|/etc/')
        if extra:
            self.assertEqual(json.loads(err.getvalue()), {'error': 'invalid_arguments'})
            return
        self.assertEqual(err.getvalue(), '')
        data = json.loads(out.getvalue())
        self.assertEqual(data['firewall_source'], 'admin_snapshot')
        self.assertEqual(data['firewall_result'], result)
        self.assertIs(data['firewall_verified'], result == 'matched')
        self.assertIs(data['ready'], code == 0)
        return data

    def test_snapshot_is_separate_from_routes(self):
        self.capture()
        self.now.return_value += 27_000_000_000
        self.assertEqual(self.check(0, 'matched')['firewall_age_ms'], 27000)
        self.routes.update(ipv6='other', ready=False)
        self.check(1, 'matched')
        self.routes.update(ipv6='unknown')
        self.check(2, 'matched')
        self.check(2, None, '/tmp/forged')

    def test_extra_or_changed_rules_never_verified(self):
        for old, new in [(_TABLE, _TABLE + 'a'), ('inet', 'ip'), ('inet', 'ip6'),
                         ('chain output', 'flags dormant\nchain output'), ('hook output', 'hook input'),
                         ('priority 0', 'priority -10'), ('policy drop', 'policy accept'),
                         ('pwbtun0', 'pwbtun*'), ('skuid 1000', 'skuid 1001'), ('93.184.216.34', '93.184.216.35'),
                         ('8443', '443'), ('tcp', 'udp'), ('counter packets 1 bytes 96 drop', 'accept'),
                         ('chain output {', 'chain output {\n accept'), ('meta skuid 1000 ', ''),
                         ('counter packets 1 bytes 96 drop', '')]:
            with self.subTest(change=new):
                self.dump = _DUMP.replace(old, new)
                self.capture(1)
                self.check(1, 'mismatch')

    def test_no_nft_on_untrusted_pair_or_extra_arguments(self):
        for path, data in list(self.files.items()):
            self.files[path] = data + '\n'
            self.capture(2)
            self.files[path] = data
        firewall.sys.argv.append('list')
        self.capture(2)
        self.assertTrue(all(call.args[0][0] != '/usr/sbin/nft' for call in self.run.call_args_list))

    def test_matching_hashes_do_not_authorize_arbitrary_commands_or_table_names(self):
        enable = firewall._BASE / 'enable.nft'
        remove = firewall._BASE / 'remove.nft'
        original = self.files.copy()
        for old, new in [(_TABLE, 'pwb_' + 20 * '0'), ('1000', '2000'),
                         ('policy drop', 'policy accept'), ('93.184.216.34', '93.184.216.35'),
                         ('tcp dport 8443', 'tcp dport 443'), ('counter drop', 'counter drop\nflush ruleset')]:
            with self.subTest(change=new):
                for path in (enable, remove):
                    self.files[path] = original[path].replace(old, new)
                self.files[firewall._BASE / 'guard.sha256'] = ''.join(
                    f'{hashlib.sha256(self.files[path].encode()).hexdigest()}  {path}\n' for path in (enable, remove))
                self.capture(2)
        self.assertTrue(all(call.args[0][0] != '/usr/sbin/nft' for call in self.run.call_args_list))

    def test_stale_restarted_reinstalled_or_other_namespace(self):
        self.capture()
        for obj, key, value in [(firewall, '_now', lambda: 123456788), (firewall, '_now', lambda: 30123456790),
                                (self.net, 'st_ino', 42), (self.stamp, 'st_ctime_ns', 44),
                                (Path, 'read_text', lambda *_: 'new boot'), (self, 'invocation', 'f' * 32)]:
            with self.subTest(change=key), patch.object(obj, key, value):
                self.check(2, 'stale')

    def test_malformed_snapshot_or_system_error(self):
        self.capture()
        raw = self.files[firewall._RECEIPT]
        for data in ('', '{}', raw.replace('true', '1'), raw.replace('true', 'false, "verified": true')):
            self.files[firewall._RECEIPT] = data
            self.check(2, 'unknown')
        self.files[firewall._RECEIPT] = raw
        self.run.side_effect = subprocess.TimeoutExpired('secret-marker', 3)
        self.check(2, 'unknown')
        self.capture(2)


class TrustedFile(unittest.TestCase):
    def test_unsafe_receipt_or_parent(self):
        folder = SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=0)
        for key, value in [('st_uid', 1000), ('st_mode', stat.S_IFREG | 0o664), ('st_mode', stat.S_IFLNK),
                           ('st_mode', stat.S_IFIFO), ('st_nlink', 2), ('st_size', 4097)]:
            file = SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_uid=0, st_nlink=1, st_size=512)
            setattr(file, key, value)
            with self.subTest(change=value), patch.object(Path, 'lstat', side_effect=[folder, folder, file]):
                with self.assertRaises(ValueError):
                    firewall._trusted(firewall._RECEIPT)
        folder.st_mode |= 0o002
        with patch.object(Path, 'lstat', return_value=folder), self.assertRaises(ValueError):
            firewall._trusted(firewall._RECEIPT)
