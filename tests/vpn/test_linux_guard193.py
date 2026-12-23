"""Generate private Linux firewall commands offline. No privileges or nft calls."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

from proxy_workbench import __main__
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.support.offline_guard import offline_network


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class Guard(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.input = self.home / 'personal-default-tun.yaml'
        self.target = self.home / 'guard'
        entry = parse_exit('https://user:private-marker@93.184.216.34:8443', source=Source.OWNER_APPROVED)
        self.raw = vpn_core.default_route_document([entry], '93.184.216.35').to_bytes()
        self.input.write_bytes(self.raw)
        self.input.chmod(0o600)

    def cli(self, *args, uid=1234, success=True):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['vpn-policy','linux-guard','--profile',str(self.input),
                                  '--output',str(self.target),'--core-uid',str(uid),'--confirm-owner',*args])
        for private in ['93.184.', 'private-marker', str(self.home)]:
            self.assertNotIn(private, out.getvalue() + err.getvalue())
        self.assertEqual(code, 0 if success else 2, err.getvalue())
        return json.loads(out.getvalue() if success else err.getvalue())

    def test_exact_review_and_atomic_pair(self):
        preview = self.cli()
        self.assertFalse(preview['written'] or preview['applied'] or self.target.exists())
        self.assertEqual(self.cli('--confirm',preview['confirmation'],uid=5678,success=False)['error'], 'plan_changed')
        self.assertFalse(self.target.exists())
        saved = self.cli('--confirm',preview['confirmation'])
        self.assertTrue(saved['written'])
        self.assertFalse(saved['applied'])
        self.assertEqual(saved['sha256'], preview['sha256'])
        self.assertEqual(set(os.listdir(self.target)), {'enable.nft','remove.nft'})
        enable = (self.target/'enable.nft').read_text()
        self.assertIn('policy drop', enable)
        self.assertIn('meta skuid 1234 ip daddr 93.184.216.34 tcp dport 8443 counter accept', enable)
        self.assertEqual(enable.count('accept'), 3)
        self.assertIn('oifname "pwbtun0"', enable)
        for marker in ('private-marker','93.184.216.35','flush','include ','established'):
            self.assertNotIn(marker, enable)
        self.assertEqual((self.target/'remove.nft').read_text(), 'delete table inet '+preview['table']+'\n')
        self.cli('--confirm',preview['confirmation'],success=False)
        self.assertEqual((self.target/'enable.nft').read_text(), enable)

    def test_reject_unsafe_and_changed_inputs(self):
        for uid in (-1, 0, 65534, 4294967295):
            self.cli(uid=uid,success=False)
        digest = self.cli()['confirmation']
        self.input.write_bytes(self.raw.replace(b'private-marker', b'changed-marker'))
        self.assertEqual(self.cli('--confirm', digest, success=False)['error'],'plan_changed')
        for change in (self.raw.replace(b'pwbtun0', b'other'), self.raw.replace(b'8443', b'8443;flush ruleset'),
                       self.raw.replace(b'"strict-route":true',b'"strict-route":false'),
                       self.raw.replace(b'"mode":"rule"',b'"mode":"rule","mode":"rule"'),
                       self.raw.replace(b'"tls":true',b'"tls":false'), b'{"proxies":[null]}'):
            self.input.write_bytes(change)
            self.cli(success=False)
        self.input.write_bytes(self.raw)
        self.input.chmod(0o644)
        self.cli(success=False)
        self.assertFalse(self.target.exists())

    def test_service_files_bind_architecture_and_both_hashes_without_copying_credentials(self):
        import hashlib
        from proxy_workbench.vpn import distribution as vpn_distribution
        option = ('--systemd','arm64')
        preview = self.cli(*option)
        ordinary = self.cli()['confirmation']
        self.cli(*option,'--confirm',ordinary,success=False)
        self.cli('--systemd','amd64','--confirm',preview['confirmation'],success=False)
        self.cli(*option,'--confirm',preview['confirmation'])
        pins = next(iter(vpn_distribution._pins('linux-arm64').values()))
        self.assertEqual(len(preview['sha256']), 7)
        for name,digest in preview['sha256'].items():
            data = (self.target / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(),digest)
            self.assertNotIn(b'private-marker', data)
        service = (self.target/'proxy-workbench-tun.service').read_text()
        guard = (self.target/'proxy-workbench-guard.service').read_text()
        self.assertIn('Requires=proxy-workbench-guard.service', service)
        self.assertIn('User=1234\nGroup=1234', service)
        self.assertIn('StartLimitBurst=5', service)
        self.assertNotIn('ExecStop=', service)
        self.assertIn('RemainAfterExit=yes', guard)
        self.assertNotIn('93.184.', guard+service)
        self.assertIn(pins.sha256,(self.target/'core.sha256').read_text())
        self.assertIn(hashlib.sha256(self.raw).hexdigest(),(self.target/'core.sha256').read_text())
        self.assertIn(preview['sha256']['enable.nft'], (self.target/'guard.sha256').read_text())
        self.assertIn(preview['sha256']['remove.nft'], (self.target/'guard.sha256').read_text())

    def test_status_command_and_completion(self):
        help_text = io.StringIO()
        with redirect_stdout(help_text):
            self.assertEqual(__main__.main(['vpn-policy','linux-status','--help']), 0)
        self.assertIn('linux-status',help_text.getvalue())
