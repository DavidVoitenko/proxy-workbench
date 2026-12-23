"""One approval, optional independently updated file, and a loopback TLS observer."""
import json
import os
import socket
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import (
    host_vpn_panel, leaks as vpn_leaks, observe as vpn_observe, observe_pair as vpn_observe_pair,
)
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_observe_server as tls
from tests.vpn import test_vpn_observe_pair as pair


def snapshot(identity, phase, stamp, address):
    return json.dumps(dict(identity, phase=phase, captured_at=stamp, channels={'webrtc': [address]}))


class FileConsent(unittest.TestCase):
    setUp = pair.ObservationPair.setUp
    post = pair.ObservationPair.post
    connected = pair.ObservationPair.connected

    def begin(self):
        self.manager.active.return_value = ({}, 0)
        self.saved.return_value = None
        model = json.loads(self.policy)
        model['expected'] = {'ipv4': [tls.PEER], 'webrtc': [tls.OTHER]}
        self.policy = json.dumps(model)
        self.identity = {k: model[k] for k in vpn_leaks._COMMON}
        self.https.return_value = (tls.PEER, [])
        self.ticket = self.post('pair-review', uuid=pair.UUID, external_file=True)['ticket']
        self.params = dict(confirm_pair=True, uuid=pair.UUID, origin=pair.ORIGIN,
                           external=snapshot(self.identity, 'before', self.now, tls.PEER))

    def test_requires_opt_in_at_review_and_at_start(self):
        self.begin()
        for value in (False, 1, None):
            self.assertFalse(self.post('pair-before', **self.params, confirm_external=value)['ok'])
        self.assertFalse(self.post('pair-before', **self.params)['ok'])
        self.assertFalse(self.post('review', external_file=True)['ok'])
        self.assertFalse(self.post('pair-review', uuid=pair.UUID, external_file=1)['ok'])
        self.ticket = self.post('pair-review', uuid=pair.UUID)['ticket']
        self.assertFalse(self.post('pair-before', **self.params, confirm_external=True)['ok'])
        self.resolve.assert_not_called()

    def test_unavailable_stale_or_unrelated_snapshot_never_replaces_observation(self):
        for case in ('unreadable', 'wrong-run', 'baseline', 'before-ready', 'future', 'private',
                     'example', 'duplicate', 'blocked', 'unexpected'):
            with self.subTest(case=case):
                self.begin()
                result = self.post('pair-before', **self.params, confirm_external=True)
                self.assertIn('webrtc', result['measured'])
                self.now += 3
                self.connected()
                self.assertTrue(self.post('pair-ready')['ok'])
                self.now += 1
                sample = snapshot(self.identity, 'after', self.now, tls.OTHER)
                files = {
                    'unreadable': None,
                    'wrong-run': snapshot(dict(self.identity, run_id='other'), 'after', self.now, tls.OTHER),
                    'baseline': self.params['external'],
                    'before-ready': snapshot(self.identity, 'after', self.now - 1, tls.OTHER),
                    'future': snapshot(self.identity, 'after', self.now + 1, tls.OTHER),
                    'private': sample.replace(tls.OTHER, '127.0.0.1'),
                    'example': sample.replace(tls.OTHER, '192.0.2.1'),
                    'duplicate': '{"version": 1,' + sample[1:],
                    'blocked': sample.replace(json.dumps([tls.OTHER]), '"blocked"'),
                    'unexpected': sample.replace(tls.OTHER, tls.PEER),
                }
                report = self.post('pair-after', external=files[case])['report']
                verified = case == 'unexpected'
                self.assertEqual(report['external_webrtc'], dict(before=True, after=verified))
                self.assertEqual(report['checks']['webrtc']['after_state'], 'addresses' if verified else 'unknown')
                self.assertEqual(report['verdict'], 'leak_signal' if verified else 'incomplete')
                self.assertFalse(self.post('pair-after', external=sample)['ok'])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1'
                     and sys.platform in ('linux', 'darwin'), 'opt-in local Chrome')
class DesktopTLS(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def test_paired_consent_one_handle_and_two_actual_ice_offers(self):
        from playwright.sync_api import BrowserType, expect

        tls.ObserverServer.setUp(self)
        tls.ObserverServer.start(self, seconds=60)
        self.enterContext(patch.dict(os.environ, SSL_CERT_FILE=str(self.ca), PROXY_WORKBENCH_HOST_VPN='1'))
        changes = []

        def system(app, payload):
            action = payload['action']
            changes.append(action)
            if action == 'list':
                return dict(ok=True, ownership='ok', active_profiles=0, other_tunnels=0,
                            profiles=[dict(uuid=pair.UUID, type='vpn', state='inactive')])
            return dict(ok=True, uuid=pair.UUID, type='vpn', operation='connect',
                        state='activated' if action == 'apply' else 'inactive',
                        managed_by_workbench=action == 'apply', confirmation='mock', expires_in=60)

        def profile(connected):
            self.assertEqual(connected, 'apply' in changes)
            return 'revision', 'owned' if connected else None

        self.enterContext(patch.object(host_vpn_panel, 'handler', system))
        for method in ('_mac', '_linux'):
            self.enterContext(patch.object(vpn_observe_pair.ProfileWatch, method, side_effect=profile))
        # The independent CLI receives a real TLS connection on loopback.
        # Only the public peer metadata and the authority's export are fixtures.
        names = []

        def authority(name, *args):
            self.assertRegex(name, r'^pwb-[0-9a-f]{32}\.observer\.example\.org\.$')
            names.append(name)
            tls.ObserverServer.record(self, name[4:36], sources=[tls.DNS if len(names) == 1 else tls.OTHER])
            return []

        self.enterContext(patch.object(vpn_observe, '_resolve', return_value={'ipv4': '127.0.0.1'}))
        original_launch = BrowserType.launch

        def local_launch(instance, **kwargs):
            kwargs['args'].append('--force-webrtc-ip-handling-policy=disable_non_proxied_udp')
            return original_launch(instance, **kwargs)

        with patch.object(BrowserType, 'launch', local_launch):
            browser.PersonalBrowser.setUp(self)
        self.enterContext(patch.object(vpn_observe, 'socket', SimpleNamespace(**{
            **vars(socket), 'getaddrinfo': authority})))
        now = int(time.time())
        identity = dict(version=1, revision=3, device_id='device', run_id='trial')
        policy = dict(identity, valid_from=now - 15, valid_until=now + 180,
                      expected={'ipv4': [tls.PEER], 'dns': [tls.OTHER], 'webrtc': [tls.OTHER]})
        # Replace the OS picker with a real, disposable browser filesystem
        # handle. No host files, STUN/TURN servers or local ICE candidates.
        self.page.evaluate("""async raw => {
            const dir = await navigator.storage.getDirectory();
            const file = await dir.getFileHandle('input.json', {create:true});
            window.writeSample = async text => {
              const writer = await file.createWritable();
              await writer.write(text);
              await writer.close();
            };
            await writeSample(raw);
            window.showOpenFilePicker = async () => [file];
            window.offers = 0;
            const native = window.RTCPeerConnection;
            window.RTCPeerConnection = class extends native {
              constructor(opts) {
                if (opts.iceServers.length) throw Error();
                super({...opts, iceTransportPolicy:'relay'});
              }
              async createOffer() {
                const offer = await super.createOffer();
                window.offers++;
                return offer;
              }
            };
        }""", snapshot(identity, 'before', now, tls.DNS))
        panel = self.page.locator('#observe-panel')
        panel.locator('summary').first.click()
        panel.get_by_label('Your HTTPS origin without a path').fill(self.origin)
        panel.get_by_label('Independent policy JSON').set_input_files(
            dict(name='local.json', mimeType='application/json', buffer=json.dumps(policy).encode()))
        panel.get_by_label('Measure twice with one approval').check()
        host = panel.locator('#host-vpn')
        self.button(host, 'Load VPN profiles').click()
        host.locator('select').select_option('0')
        self.button(panel, 'Select an updating WebRTC file').click()
        expect(self.button(panel, 'Use no WebRTC file')).to_be_visible()
        self.button(panel, 'Review policy locally').click()
        expect(panel).to_contain_text('Policy accepted')
        panel.get_by_label('I control this HTTPS service', exact=False).check()
        prompts = []
        self.page.once('dialog', lambda d: (prompts.append(d.message), d.accept()))
        self.button(panel, 'Start both measurements').click()
        expect(panel).to_contain_text('Baseline recorded', timeout=10000)
        self.assertIn('Read the selected file once per measurement', prompts[0])
        self.assertEqual(len(names), 1)
        self.button(host, 'Review connection').click()
        with self.page.expect_response(lambda r: r.url.endswith('/api/observe-panel') and
                                       r.request.post_data_json['action'] == 'pair-ready'):
            self.button(self.page, 'Connect VPN').click()
        # The independent writer must observe the next whole second.
        time.sleep(1.01)
        self.page.evaluate("raw => writeSample(raw)", snapshot(identity, 'after', int(time.time()), tls.OTHER))
        with self.page.expect_download() as downloaded:
            self.button(panel, 'Save report without addresses').click()
        expect(panel).to_contain_text('No confirmed observation → No confirmed observation')
        raw = downloaded.value.path().read_text()
        report = json.loads(raw)
        self.assertEqual(changes, ['list', 'preview', 'apply'])
        self.assertEqual(len(set(names)), 2)
        self.assertEqual(self.page.evaluate('window.offers'), 2)
        self.assertEqual(report['tab_webrtc']['status'], 'inconclusive')
        self.assertEqual(report['verdict'], 'incomplete')
        self.assertEqual(report['external_webrtc'], dict(before=True, after=True))
        for channel in ('dns', 'webrtc'):
            self.assertEqual(report['checks'][channel]['verdict'], 'no_leak_observed')
        for marker in (tls.HOST, tls.PEER, tls.DNS, tls.OTHER, *names, pair.UUID, 'input.json'):
            self.assertNotIn(marker, raw)
