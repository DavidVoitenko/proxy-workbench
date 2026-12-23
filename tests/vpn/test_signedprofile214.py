"""Authenticated Desktop publication to a local Mihomo GET, synthetic TLS only."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.vpn.devices import bundle_check as device_bundle_check
from proxy_workbench.base import file_vault
from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.vpn import distribution as vpn_distribution
from tests.network.dns import test_desktopdns204 as desktop

OWNER = '/api/personal/vpn-preview'


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file vault')
class SignedProfile(unittest.TestCase):
    free_port = staticmethod(desktop.DesktopRegionalDNS.free_port)
    serve = desktop.DesktopRegionalDNS.serve
    answers = staticmethod(desktop.DesktopRegionalDNS.answers)
    select_dns = desktop.DesktopRegionalDNS.select_dns
    post = desktop.DesktopRegionalDNS.post
    prepare = desktop.DesktopRegionalDNS.prepare
    approved = desktop.DesktopRegionalDNS.approved

    def setUp(self):
        with patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1'):
            desktop.DesktopRegionalDNS.setUp(self)  # includes the offline guard and a private Desktop
        self.client = self.enterContext(httpx.Client(trust_env=False, timeout=5))
        status = self.owner(dict(action='status'))
        item, = status['candidates']
        self.issue = dict(action='issue', confirm=True, minutes=15, format='clash',
                          delivery_revision=status['delivery']['revision'],
                          selection=[{k: item[k] for k in ('id', 'revision', 'storage')}],
                          include_credentials=False, confirm_credentials=False)
        issued = self.owner(self.issue)
        self.url = issued['url']
        self.key_id = issued['grant']['id']

    def owner(self, body, status=200):
        return self.post(body, status, route='vpn-preview')

    def request(self, region):
        fields = ('country', 'revision', 'publisher_sha256', 'binding_sha256', 'release_sha256')
        return dict(action='subscription-dns', id=self.key_id, confirm=True,
                    delivery_revision=self.issue['delivery_revision'], approval={k: region[k] for k in fields})

    def apply(self):
        result = self.post(self.approved())
        self.assertIn(result['report']['profile']['status'], ('updated', 'written'))
        return self.request(result['region'])

    def pending(self, tag):
        reply = self.client.get(self.url, headers={'If-None-Match': tag})
        self.assertEqual((reply.status_code, reply.content), (503, b''))
        self.assertNotIn('etag', reply.headers)

    @unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'atomic refresh')
    def test_same_url_after_new_release_requires_new_measurement_and_consent(self):
        original = self.client.get(self.url)
        self.assertNotIn('dns', original.json())
        first = self.apply()
        self.assertEqual(self.owner(first)['dns_revision'], 7)
        reply = self.client.get(self.url, headers={'If-None-Match': original.headers['etag']})
        self.assertEqual(reply.content, (self.folder / 'mihomo.json').read_bytes())
        self.assertEqual(reply.json()['dns']['nameserver'], ['tls://' + self.server.address])
        tag = reply.headers['etag']
        self.assertEqual(self.client.get(self.url, headers={'If-None-Match': tag}).status_code, 304)
        self.assertEqual(len(self.server.received), 2)
        self.prepare(8, 'doh', previous_revision=7,
                     previous_binding_sha256=first['approval']['binding_sha256'])
        self.pending(tag)
        with patch.object(self.server, 'zone', self.answers(A=[])):
            self.assertEqual(self.post(self.approved())['report']['profile']['status'], 'refused')
        self.pending(tag)
        second = self.apply()
        self.pending(tag)
        self.owner(first, 400)
        self.assertEqual(self.owner(second)['dns_revision'], 8)
        updated = self.client.get(self.url, headers={'If-None-Match': tag})
        self.assertEqual(updated.status_code, 200)
        self.assertNotEqual(updated.headers['etag'], tag)
        self.assertEqual(updated.content, (self.folder / 'mihomo.json').read_bytes())
        dns = updated.json()['dns']
        for field in ('nameserver', 'proxy-server-nameserver', 'default-nameserver'):
            self.assertEqual(dns[field], ['https://' + self.server.address + '/dns-query'])
        self.assertEqual(dns['fallback'], [])
        self.assertEqual(len(self.server.received), 4)
        archive = os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE')
        if archive and sys.platform == 'darwin':
            vpn_distribution.install(self.data, archive=Path(archive))
            path, digest, version = vpn_distribution.resolve_pinned(self.data)
            pin = device_bundle_check.Pin(str(path), digest)
            for profile in (reply.content, updated.content):
                check = device_bundle_check.check('clash', version.lstrip('v'), pin, profile)
                self.assertEqual(check['status'], 'passed')

    def test_no_injection_or_cross_grant_or_cache_fallback(self):
        consent = self.request(self.post(self.preview)['region'])
        self.owner(consent, 400)
        self.assertEqual(self.web.client.post(OWNER, json=consent, headers={'X-Workbench-Token': ''}).status_code, 403)
        consent = self.apply()
        self.owner(dict(consent, delivery_revision='old'), 409)
        for change in (dict(confirm=1), dict(server='127.0.0.1:1234')):
            self.owner(dict(consent, **change), 400)
        for key in consent['approval']:
            self.owner(dict(consent, approval=dict(consent['approval'], **{key: '0' * 64})), 400)
        other = self.owner(dict(self.issue, format='sing-box'))
        self.owner(dict(consent, id=other['grant']['id']), 400)
        other = self.owner(dict(self.issue, destination_policy=dict(
            schema=1, rules=[dict(match='service.invalid', action='allow')])))
        self.owner(dict(consent, id=other['grant']['id']), 400)
        self.owner(consent)
        self.owner(consent, 400)
        tag = self.client.get(self.url).headers['etag']
        with patch.object(region_presets, '_clock', return_value=self.now + 601):
            self.pending(tag)
        path, = (self.data / 'region-presets').glob('*.json')
        raw = path.read_bytes()
        path.write_bytes(raw + b' ')
        self.pending(tag)
        path.write_bytes(raw)
        output = self.folder / 'mihomo.json'
        content = json.loads(output.read_bytes())
        content['dns']['nameserver'] = ['tls://127.0.0.1:1']
        output.write_text(json.dumps(content))
        self.pending(tag)
        self.assertNotIn('dns', self.client.get(other['url']).json())

    def test_private_grant_only_adds_approved_credentials(self):
        other = self.owner(dict(self.issue, include_credentials=True, confirm_credentials=True))
        self.owner(dict(self.apply(), id=other['grant']['id']))
        profile = self.client.get(other['url']).json()
        row, = profile['proxies']
        self.assertEqual(row.pop('password'), 'local-test-secret')
        self.assertEqual(row.pop('username'), 'test')
        self.assertEqual(profile, json.loads((self.folder / 'mihomo.json').read_bytes()))
        self.assertNotIn('dns', self.client.get(self.url).json())
        self.post({}, route='vault-lock')
        self.assertFalse(self.owner(dict(action='status'))['devices']['served'])
