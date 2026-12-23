"""The regular CLI and Desktop must agree on one measured local resolver."""
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn import exits as vpn_exits
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.base import test_personal_dns182 as desktop


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class DesktopPair(unittest.TestCase):
    free_port = staticmethod(desktop.DesktopDNS.free_port)
    serve = desktop.DesktopDNS.serve
    answers = staticmethod(desktop.DesktopDNS.answers)
    post = desktop.DesktopDNS.post

    def setUp(self):
        desktop.DesktopDNS.setUp(self)
        self.folder.rmdir()

    def command(self, transport):
        self.winner = self.serve(doh=transport == 'doh')
        self.other = self.serve(doh=transport == 'doh', zone=self.answers(A=[]))
        node = vpn_exits.Exit(self.entry, vpn_exits.Source.OWNER_APPROVED)
        self.source.write_bytes(vpn_devices.render_clash([node], include_credentials=True, confirm=True).to_bytes())
        self.source.chmod(0o600)
        return ['dns-lab', 'servers', '--server', self.other.address, '--server', self.winner.address,
                '--transport', transport, '--ca-file', str(self.ca_file), '--rounds', '2',
                '--cases', str(self.questions), '--confirm-owner', '--confirm-mihomo-ca-sha256',
                hashlib.sha256(self.ca_file.read_bytes()).hexdigest(),
                '--save-desktop-pair', str(self.source), str(self.data), '--confirm-credentials']

    def run_cli(self, command, expected):
        with redirect_stdout(StringIO()) as output:
            code = __main__.main(command)
        self.assertEqual(code, expected, output.getvalue())
        for marker in ('local-test-secret', str(self.data), 'BEGIN CERTIFICATE', self.winner.address):
            self.assertNotIn(marker, output.getvalue())
        return json.loads(output.getvalue())

    def check_transport(self, transport):
        command = self.command(transport)
        # One failed reference intentionally makes the overall exit code 1.
        report = self.run_cli(command, 1)
        self.assertEqual(report['profile']['target'], 'mihomo_and_desktop')
        self.assertEqual(report['profile']['server'], 'server_2')
        self.assertEqual({p.name for p in self.folder.iterdir()},
                         {'device.yaml', 'gateway.json', 'mihomo.json', 'lab-ca.pem'})
        for path in self.folder.iterdir():
            if path.name != 'mihomo.json':
                self.assertNotIn(b'local-test-secret', path.read_bytes())
            if os.name == 'posix':
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.folder / 'lab-ca.pem').read_bytes(), self.ca_file.read_bytes())
        client = json.loads((self.folder / 'mihomo.json').read_bytes())
        self.assertEqual(client['proxies'][0]['password'], 'local-test-secret')
        endpoint = ('tls://' + self.winner.address if transport == 'dot'
                    else 'https://' + self.winner.address + '/dns-query')
        self.assertEqual(client['dns']['proxy-server-nameserver'], [endpoint])
        selection = json.loads((self.folder / 'gateway.json').read_bytes())
        account, = self.post(dict(action='status'))['accounts']
        review = dict(action='preview', ids=[account['id']], expected_accesses=[['file', account['revision']]],
                      binding_sha256=selection['binding_sha256'])
        reply = self.post(review)
        self.assertEqual(reply['candidate']['server'], self.winner.address)
        active = self.post(dict(review, action='start', review=reply['review'], confirm=True, confirm_dns=True))['active']
        self.assertEqual(active['transport'], transport)
        self.post(dict(action='stop', listener=active['listener'], confirm=True))
        self.assertEqual(self.run_cli(command, 2)['reason'], 'output_exists')
        self.assertEqual((len(self.winner.received), len(self.other.received)), (2, 2))

    def test_dot(self):
        self.check_transport('dot')

    def test_doh(self):
        self.check_transport('doh')

    def test_approval_and_interrupted_publication(self):
        command = self.command('dot')
        self.assertEqual(self.run_cli(command[:-1], 2)['reason'], 'credentials_confirmation_required')
        self.assertEqual(self.run_cli(command + ['--save-client-pair', str(self.source), str(self.folder)],
                                      2)['reason'], 'profile_confirmation_required')
        self.assertEqual(self.winner.received, [])
        write = workspace_transfer._write_exclusive

        def interrupted(fd, stage, name, content, created):
            if name == 'lab-ca.pem':
                raise OSError('synthetic write failure')
            write(fd, stage, name, content, created)

        with patch.object(workspace_transfer, '_write_exclusive', side_effect=interrupted):
            self.assertEqual(self.run_cli(command, 2)['reason'], 'output_unwritable')
        self.assertFalse(self.folder.exists())
        self.assertFalse(list(self.data.glob('.pwb-device-*')))
