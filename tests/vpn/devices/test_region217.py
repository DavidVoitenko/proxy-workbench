"""Desktop DNS approval through a local subscription to an isolated sing-box."""
from http.server import BaseHTTPRequestHandler
import json
import os
import subprocess
import sys
import unittest

from proxy_workbench.vpn.devices import bundle_check as device_bundle_check
from proxy_workbench.network.dns import lab as dns_lab
from proxy_workbench.base import file_vault
from tests.vpn import test_signedprofile214 as local
from tests.network.dns.test_dns_lab import case, cases


class LocalResolver(BaseHTTPRequestHandler):
    """Support clients that open TLS connections without sending a request."""

    def __init__(self, request, address, server):
        request.settimeout(1)
        try:
            with server.context.wrap_socket(request, server_side=True) as peer:
                super().__init__(peer, address, server)
        except OSError:
            pass

    def handle(self):
        if self.server.doh:
            return super().handle()
        # sing-box can multiplex A and AAAA on one DoT connection.
        while size := self.rfile.read(2):
            answer = self.answer(int.from_bytes(size, 'big'))
            self.wfile.write(len(answer).to_bytes(2, 'big') + answer)

    def answer(self, size):
        query = self.rfile.read(size)
        self.server.received.append(dns_lab.parse_message(query))
        return self.server.zone.answer(query, 'tcp')

    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path != '/dns-query' or self.headers.get_content_type() != 'application/dns-message':
            return self.send_error(400)
        answer = self.answer(int(self.headers['Content-Length']))
        self.send_response(200)
        self.send_header('Content-Type', 'application/dns-message')
        self.send_header('Content-Length', str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file vault')
class RegionalSubscription(unittest.TestCase):
    free_port = staticmethod(local.SignedProfile.free_port)
    answers = staticmethod(local.SignedProfile.answers)
    post = local.SignedProfile.post
    prepare = local.SignedProfile.prepare
    approved = local.SignedProfile.approved
    owner = local.SignedProfile.owner
    apply = local.SignedProfile.apply
    pending = local.SignedProfile.pending

    def serve(self, **options):
        server = local.SignedProfile.serve(self, **options)
        server.RequestHandlerClass = LocalResolver
        return server

    def select_dns(self, transport):
        # Both measurement and the client get the same synthetic answer.
        self.zone = self.answers(A=['127.0.0.1'])
        self.questions.write_text(json.dumps(cases(case('private.invalid', addresses=['127.0.0.1']))))
        local.SignedProfile.select_dns(self, transport)

    def setUp(self):
        local.SignedProfile.setUp(self)
        self.clash = self.url
        self.version = os.environ.get('PROXY_WORKBENCH_TEST_SING_BOX_VERSION', '1.14.9')
        self.issue.update(format='sing-box')
        issued = self.owner(self.issue)
        self.url = issued['url']
        self.key_id = issued['grant']['id']

    def request(self, region):
        request = local.SignedProfile.request(self, region)
        request['approval'].update(client_version=self.version, ca_sha256=region['ca_sha256'])
        return request

    def test_explicit_client_and_ca_consent_preserves_private_grant_only(self):
        consent = self.apply()
        for change in (dict(client_version='1.11.0'), dict(client_version='99.0.0'), dict(client_version=None),
                       dict(ca_sha256='0' * 64), dict(embed=True), dict(revision=True)):
            self.owner(dict(consent, approval=dict(consent['approval'], **change)), 400)
        self.assertNotIn('dns', self.client.get(self.url).json())
        restricted = self.owner(dict(self.issue, destination_policy=dict(
            schema=1, rules=[dict(match='service.invalid', action='allow')])))
        self.owner(dict(consent, id=restricted['grant']['id']), 400)
        private = self.owner(dict(self.issue, include_credentials=True, confirm_credentials=True))
        self.owner(dict(consent, id=private['grant']['id']))
        profile = self.client.get(private['url']).json()
        self.assertEqual(profile['outbounds'][1]['password'], 'local-test-secret')
        self.assertEqual(profile['dns']['final'], 'dns-lab')
        self.assertNotIn('dns', self.client.get(self.url).json())
        self.owner(consent)
        reply = self.client.get(self.url)
        self.assertNotIn('password', reply.json()['outbounds'][1])
        (self.folder / 'lab-ca.pem').write_bytes(b'changed')
        self.pending(reply.headers['etag'])

    @unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'atomic refresh')
    def test_refresh_and_revoke_same_url(self):
        plain = self.client.get(self.url)
        first = self.apply()
        self.assertEqual(self.owner(first)['dns_revision'], 7)
        grants = self.owner(dict(action='status'))['devices']['served']
        grant, = [item['grant'] for item in grants if item['grant']['id'] == self.key_id]
        self.assertEqual((grant['dns_revision'], grant['dns_client_version']), (7, self.version))
        reply = self.check_delivery(plain, plain.headers['etag'], 'tls')
        tag = reply.headers['etag']
        self.assertEqual(self.client.get(self.url, headers={'If-None-Match': tag}).status_code, 304)
        self.prepare(8, 'doh', previous_revision=7,
                     previous_binding_sha256=first['approval']['binding_sha256'])
        self.pending(tag)
        second = self.apply()
        self.pending(tag)
        self.owner(first, 400)
        self.assertEqual(self.owner(second)['dns_revision'], 8)
        updated = self.check_delivery(plain, tag, 'https')
        self.assertEqual(updated.json()['dns']['servers'][0]['path'], '/dns-query')
        self.owner(dict(action='revoke', id=self.key_id, confirm=True))
        denied = self.client.get(self.url, headers={'If-None-Match': updated.headers['etag']})
        self.assertEqual((denied.status_code, denied.content), (404, b''))
        self.assertNotIn('dns', self.client.get(self.clash).json())

    def check_delivery(self, plain, tag, transport):
        reply = self.client.get(self.url, headers={'If-None-Match': tag})
        self.assertEqual(reply.status_code, 200)
        self.assertNotEqual(reply.headers['etag'], tag)
        profile = reply.json()
        dns = profile.pop('dns')
        server, = dns['servers']
        self.assertEqual((dns['final'], profile['route'].pop('default_domain_resolver')), (server['tag'],) * 2)
        self.assertEqual(profile, plain.json())
        self.assertEqual((server['type'], server['server'], server['server_port']),
                         (transport, '127.0.0.1', self.server.server_address[1]))
        self.assertEqual(server['tls']['certificate'], [self.ca_file.read_text()])
        self.assertIs(server['tls']['insecure'], False)
        self.assertEqual(len(self.server.received), 2)
        key = 'PROXY_WORKBENCH_TEST_SING_BOX'
        if os.environ.get(key):
            pin = device_bundle_check.Pin(os.environ[key], os.environ[key + '_SHA256'])
            check = device_bundle_check.check('sing-box', self.version, pin, reply.content, typed_dns=True)
            self.assertEqual(check['status'], 'passed')
            if sys.platform == 'darwin':
                self.live_query(pin, reply.content)
        return reply

    def live_query(self, pin, profile):
        """Use the unmodified GET body. Permit only our two local test ports."""
        from proxy_workbench.vpn.macos import app_routes as mac
        port = self.upstream.getsockname()[1]
        policy = mac._CLIENT_SANDBOX.format(port=self.server.server_address[1])
        policy += f'(allow network-outbound (remote ip "localhost:{port}"))\n'
        with device_bundle_check._versioned_binary('sing-box', pin) as (work, command, version):
            self.assertEqual(version, device_bundle_check.release(self.version))
            (work / 'device.json').write_bytes(profile)
            args = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(work.resolve()), '-p', policy,
                    command[-1], '-c', 'device.json', 'tools', 'fetch', 'http://127.0.0.1:12345/']
            with subprocess.Popen(args, cwd=work, env={'HOME': str(work)}, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
                try:
                    self.upstream.settimeout(8)
                    with self.upstream.accept()[0] as peer:
                        peer.settimeout(3)
                        with peer.makefile('rb') as lines:
                            self.assertEqual(lines.readline().strip(), b'CONNECT 127.0.0.1:12345 HTTP/1.1')
                            while lines.readline().strip():
                                pass
                            peer.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
                            self.assertEqual(lines.readline().strip(), b'GET / HTTP/1.1')
                            while lines.readline().strip():
                                pass
                            peer.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 6\r\nConnection: close\r\n\r\npassed')
                    output, _ = child.communicate(timeout=5)
                    self.assertEqual(child.returncode, 0)
                    self.assertIn(b'passed', output)
                finally:
                    if child.poll() is None:
                        child.kill()
            self.assertIn(('private.invalid', 1, 1), [m.question for m in self.server.received[2:]])
