"""One reviewed Desktop DNS release, two independent local clients and no external network."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_check as device_bundle_check
from proxy_workbench.network.dns import lab as dns_lab
from proxy_workbench.base import file_vault
from proxy_workbench.vpn import controller as vpn_controller, core as vpn_core, distribution as vpn_distribution
from tests.vpn.devices import test_region217 as local


class Resolver(local.LocalResolver):
    """Serve RFC 8484 GET as well as POST and the existing DoT fixture."""

    def do_GET(self):
        if not self.path.startswith('/dns-query?dns='):
            return self.send_error(400)
        query = base64.urlsafe_b64decode(self.path.split('=', 1)[1] + '===')
        self.server.received.append(dns_lab.parse_message(query))
        answer = self.server.zone.answer(query, 'tcp')
        self.send_response(200)
        self.send_header('Content-Type', 'application/dns-message')
        self.send_header('Content-Length', str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file vault')
class RegionalBatch(unittest.TestCase):
    free_port = staticmethod(local.RegionalSubscription.free_port)
    answers = staticmethod(local.RegionalSubscription.answers)
    post = local.RegionalSubscription.post
    prepare = local.RegionalSubscription.prepare
    approved = local.RegionalSubscription.approved
    owner = local.RegionalSubscription.owner
    apply = local.RegionalSubscription.apply
    select_dns = local.RegionalSubscription.select_dns
    request = local.RegionalSubscription.request
    check_delivery = local.RegionalSubscription.check_delivery
    live_query = local.RegionalSubscription.live_query

    def serve(self, **options):
        server = local.RegionalSubscription.serve(self, **options)
        server.RequestHandlerClass = Resolver
        return server

    def setUp(self):
        local.RegionalSubscription.setUp(self)
        self.mihomo, = [g['grant']['id'] for g in self.owner(dict(action='status'))['devices']['served']
                        if g['kind'] == 'clash']
        self.unselected = self.owner(self.issue)['url']

    def batch(self):
        consent = self.apply()
        consent.pop('id')
        extra = {k: consent['approval'].pop(k) for k in ('client_version', 'ca_sha256')}
        return dict(consent, action='subscription-dns-batch', devices=[
            dict(id=self.mihomo, format='clash', credentials=False, confirm=True),
            dict(id=self.key_id, format='sing-box', credentials=False, confirm=True, **extra)])

    def test_exact_consent_and_no_partial_publication(self):
        batch = self.batch()
        clash, sing = batch['devices']
        self.owner(dict(batch, confirm=1), 400)
        self.owner(dict(batch, delivery_revision='old'), 409)
        self.owner(dict(batch, approval=dict(batch['approval'], revision=True)), 400)
        for devices in ([], [clash], [clash, clash], [clash, sing, None], [clash, sing] * 17,
                        [clash, dict(sing, confirm=1)], [clash, dict(sing, ca_sha256='0' * 64)],
                        [clash, dict(sing, credentials=True)], [clash, dict(sing, client_version='1.11.0')],
                        [clash, dict(clash, id=self.key_id)], [clash, dict(sing, server='invalid')]):
            self.owner(dict(batch, devices=devices), 400)
        different = self.owner(dict(self.issue, destination_policy=dict(schema=1, rules=[])))
        self.owner(dict(batch, devices=[clash, dict(sing, id=different['grant']['id'])]), 400)
        for url in (self.clash, self.url, different['url']):
            self.assertNotIn('dns', self.client.get(url).json())
        # Existing single-device consent must also block replay as the last member.
        self.owner(dict(action='subscription-dns', id=self.key_id, confirm=True,
                        delivery_revision=batch['delivery_revision'],
                        approval=dict(batch['approval'], ca_sha256=sing['ca_sha256'], client_version=self.version)))
        self.owner(batch, 400)
        self.assertNotIn('dns', self.client.get(self.clash).json())
        self.assertIn('dns', self.client.get(self.url).json())
        self.assertEqual(len(self.server.received), 2)

    def denied(self, url, tag, status):
        reply = self.client.get(url, headers={'If-None-Match': tag})
        self.assertEqual((reply.status_code, reply.content), (status, b''))
        for header in ('etag', 'subscription-userinfo', 'profile-update-interval'):
            self.assertNotIn(header, reply.headers)

    @unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'atomic refresh')
    def test_dot_then_doh_on_same_two_links(self):
        clash, sing = self.client.get(self.clash), self.client.get(self.url)
        plain = sing
        first = self.batch()
        for revision, transport, core_type in [(7, 'dot', 'tls'), (8, 'doh', 'https')]:
            if revision == 7:
                batch = first
            else:
                self.prepare(8, 'doh', previous_revision=7,
                             previous_binding_sha256=first['approval']['binding_sha256'])
                batch = self.batch()
                self.owner(first, 400)
                self.denied(self.clash, clash.headers['etag'], 503)
                self.denied(self.url, sing.headers['etag'], 503)
            self.assertEqual(self.owner(batch), dict(ids=[self.mihomo, self.key_id], dns_revision=revision,
                                                     transport=transport))
            self.assertNotIn('dns', self.client.get(self.unselected).json())
            before = clash.headers['etag']
            clash = self.client.get(self.clash, headers={'If-None-Match': before})
            self.assertEqual(clash.status_code, 200)
            self.assertNotEqual(before, clash.headers['etag'])
            self.assertEqual(clash.content, (self.folder / 'mihomo.json').read_bytes())
            sing = self.check_delivery(plain, sing.headers['etag'], core_type)
            if sys.platform == 'darwin' and os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'):
                self.live_mihomo(clash.content)
            for reply in (clash, sing):
                self.assertEqual(self.client.get(reply.url, headers={
                    'If-None-Match': reply.headers['etag']}).status_code, 304)
        self.owner(dict(action='revoke', id=self.key_id, confirm=True))
        self.denied(self.url, sing.headers['etag'], 404)
        self.assertEqual(self.client.get(self.clash).content, clash.content)
        # The lab export requires an unused destination for the new DoT selection.
        (self.data / 'dot.json').rename(self.data / 'first-dot.json')
        self.prepare(9, 'dot', previous_revision=8, previous_binding_sha256=batch['approval']['binding_sha256'])
        self.owner(self.batch(), 400)
        self.denied(self.clash, clash.headers['etag'], 503)
        self.denied(self.url, sing.headers['etag'], 404)
        self.assertNotIn('dns', self.client.get(self.unselected).json())

    def live_mihomo(self, body):
        """Check exact bytes, then add only ephemeral CA trust and a private controller."""
        with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
            import vpn_core_lab as lab

        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        data = folder / 'data'
        vpn_distribution.install(data, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        binary, digest, version = vpn_distribution.resolve_pinned(data)
        pin = device_bundle_check.Pin(str(binary), digest)
        check = device_bundle_check.check('clash', version.removeprefix('v'), pin, body)
        self.assertEqual(check['status'], 'passed')
        policy = lab.PROFILE + f'(allow network-outbound (remote tcp "localhost:{self.server.server_address[1]}"))\n'
        command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(folder), '-p', policy, binary, '-d', folder, '-f', '-']
        profile = json.loads(body)
        profile['tls'] = {'custom-certifactes': [self.ca_file.read_text()]}  # spelling in the pinned core
        with vpn_core.reserve_ports() as ports:
            profile.update({'external-controller': f'127.0.0.1:{ports.control_port}', 'secret': ports.secret})
        env = {key: str(folder) for key in ('HOME', 'TMPDIR', 'XDG_CONFIG_HOME')}
        start = len(self.server.received)
        with subprocess.Popen(command, cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, umask=0o077) as child:
            try:
                with child.stdin:
                    child.stdin.write(json.dumps(profile).encode())
                controller = vpn_controller.Controller(ports, folder, lambda peer: lab.owns(child, peer),
                                                       expected_version=version)
                deadline = time.monotonic() + 6
                while True:
                    try:
                        controller.verify()
                        break
                    except vpn_controller.ControllerError as error:
                        if error.code != 'unavailable' or time.monotonic() >= deadline or child.poll() is not None:
                            raise
                        time.sleep(.025)
                answer = controller._call('GET', '/dns/query?name=private.invalid&type=A', expect=200)
                self.assertIn(b'127.0.0.1', answer)
                self.assertIn(('private.invalid', 1, 1), [m.question for m in self.server.received[start:]])
            finally:
                lab._stop(child)
