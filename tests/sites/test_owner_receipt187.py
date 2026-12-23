"""One optional, short-lived exit tag for the exact response reported by the caller."""
import os
import unittest
from unittest.mock import patch

from proxy_workbench.sites import owner_fetch, web_bot_auth
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.sites import test_owner_fetch_integrated as live
from tests.project import test_owner_fetch_ip149 as ip
from tests.sites import test_owner_fetch_pause131 as pause
from tests.sites import test_web_bot_https as wire
from tests.sites.test_owner_fetch_gui import ROUTE


class _Origin(ip._Origin):
    def end_headers(self):
        if self.server.status == 503:
            self.send_header('Retry-After', '1260')
        super().end_headers()


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class ExitReceipt(unittest.TestCase):
    post = live.LiveGroupFetch.post

    def start(self, setting='1'):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_FEEDBACK='1',
                                     PROXY_WORKBENCH_FETCH_EXIT_IP='0', PROXY_WORKBENCH_FETCH_EXIT_TAG=setting))
        self.enterContext(patch.object(tls, '_EchoHandler', _Origin))
        live.LiveGroupFetch.setUp(self)
        self.clock = self.enterContext(patch.object(owner_fetch, 'time', pause._Clock()))
        self.server.status = 200
        self.server.addresses = ['2001:DB8:0::2']
        self.owner = self.desktop.app.owner_fetch

    def sample(self):
        result = self.post(request_receipt=True)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.headers['cache-control'], 'no-store')
        item = result.json()
        self.assertRegex(item['exit_tag'], '^[0-9a-f]{32}$')
        self.assertEqual(item['exit_tag_source'], 'response_header:x-workbench-client-ip')
        self.assertNotIn('exit_ip', item)
        self.assertNotIn('exit_ip_source', item)
        return item

    def report(self, item, wait=300):
        body = dict(receipt=item['receipt'], feedback='incomplete', diagnostics=True)
        forged = dict(body, exit_tag='0' * 32)
        self.assertEqual(self.desktop.client.post(ROUTE, json=forged).status_code, 400)
        reply = self.desktop.client.post(ROUTE, json=body)
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.headers.get_list('Retry-After'), [str(wait)])
        self.assertEqual(self.desktop.client.post(ROUTE, json=body).status_code, 403)
        diagnostics = reply.json()['diagnostics']
        self.assertEqual(diagnostics['scope'], 'group_listener')
        for field in ('exit_tag', 'exit_tag_source'):
            self.assertEqual(diagnostics.get(field), item.get(field))
        return reply.json()

    def test_exact_response_even_after_another_exit_and_listener_restart(self):
        self.start()
        self.assertEqual(self.post(include_exit_ip=True, request_receipt=True).status_code, 403)
        self.assertEqual(self.post().json(), ip._BASE)
        first = self.sample()
        self.server.addresses = ['2001:db8::2']
        self.assertEqual(first['exit_tag'], self.sample()['exit_tag'])
        self.server.addresses = ['192.0.2.77']
        other = self.sample()
        self.assertNotEqual(first['exit_tag'], other['exit_tag'])
        groups = self.desktop.app.groups()
        binding = groups.route_binding(self.body['group'])
        for action in ('stop', 'start'):
            groups.action(dict(action=action, id=self.body['group']))
        self.assertNotEqual(self.sample()['exit_tag'], other['exit_tag'])
        pending = repr(self.owner._receipts)
        feedback = self.report(first)
        self.assertEqual(self.post().status_code, 429)
        self.assertEqual(len(self.server.requests), 5)
        self.assertEqual(len(self.server.tunnels), 5)
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        for path, fields in self.server.requests:
            self.assertEqual(path, '/ready')
            self.assertEqual(verifier.verify('GET', self.target, list(fields.items())), self.directory['keys'][0]['kid'])
        for marker in ('2001:DB8:0::2', '2001:db8::2', '192.0.2.77', self.capability, self.target, binding,
                       self.body['group'], self.owner._tag_key.hex()):
            self.assertNotIn(marker, pending + repr((first, other, feedback, self.owner._reports)))
        self.assertNotIn(first['exit_tag'], repr((self.server.requests, self.server.tunnels, self.owner._reports)))
        for path in (self.home / 'desktop').rglob('*'):
            if path.is_file():
                data = path.read_bytes()
                for marker in (first['exit_tag'].encode(), b'192.0.2.77', b'2001:db8::2', self.owner._tag_key):
                    self.assertNotIn(marker, data, path.name)

    def test_rotation_and_late_report_preserve_longer_service_deadline(self):
        self.start()
        early = self.sample()
        self.clock.now += 119
        late = self.sample()
        self.assertEqual(early['exit_tag'], late['exit_tag'])
        self.clock.now += 1
        self.assertNotEqual(late['exit_tag'], self.sample()['exit_tag'])
        expired = dict(receipt=early['receipt'], feedback='incomplete', diagnostics=True)
        self.assertEqual(self.desktop.client.post(ROUTE, json=expired).status_code, 403)
        self.server.status = 503
        refusal = self.post(request_receipt=True)
        self.assertEqual(refusal.json(), dict(status=503, headers={}, body_base64='', bytes=0))
        self.assertEqual(refusal.headers['Retry-After'], '1260')
        self.report(late, wait=1260)
        self.assertEqual(self.post().headers['Retry-After'], '1260')
        self.assertEqual(len(self.server.tunnels), 4)

    def test_no_inference_from_a_missing_ambiguous_or_refused_response(self):
        self.start()
        self.sample()
        for values in ([], ['192.0.2.1:80'], ['192.0.2.1'] * 2, ['private-marker']):
            self.server.addresses = values
            item = self.post(request_receipt=True).json()
            self.assertEqual(item, dict(ip._BASE, receipt=item['receipt']))
        self.server.status = 403
        self.server.addresses = ['192.0.2.1']
        refused = self.post(request_receipt=True).json()
        self.assertEqual(refused, dict(status=403, headers={}, body_base64='', bytes=0, receipt=refused['receipt']))
        self.report(refused)
        self.assertEqual(len(self.server.tunnels), 6)

    def test_disabled_at_startup(self):
        self.start('0')
        os.environ['PROXY_WORKBENCH_FETCH_EXIT_TAG'] = '1'
        result = self.post(request_receipt=True).json()
        self.assertEqual(result, dict(ip._BASE, receipt=result['receipt']))
        self.report(result)
        self.assertIsNone(self.owner._tag_key)
        self.assertEqual(len(self.server.tunnels), 1)
