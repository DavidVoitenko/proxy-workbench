# SPDX-License-Identifier: GPL-3.0-only
"""Rules of the VPN service on the phone that no test on the JVM can reach, because its class needs Android."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

PHONE = Path(__file__).resolve().parents[1] / 'native/android-vpn'
NS = '{http://schemas.android.com/apk/res/android}'


class Service(unittest.TestCase):
    def setUp(self):
        self.source = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')

    def method(self, head):
        """The text of one method, up to the brace in its own column."""
        start = self.source.index(head)
        return self.source[start:self.source.index('\n    }\n', start)]

    def test_only_an_open_session_comes_back_after_android_stopped_the_app(self):
        # The private pool needs a review for every start, so Android must not start it again.
        self.assertEqual(self.source.count('START_STICKY'), 1)
        self.assertRegex(self.source, r'connection\.request\.open \? START_STICKY : START_NOT_STICKY')
        again = self.method('private VpnRequest again()')
        self.assertIn('VpnRequest.open(', again)
        self.assertIn('confirmOpen(', again)

    def test_a_restart_never_takes_the_place_of_another_vpn(self):
        again = self.method('private VpnRequest again()')
        self.assertRegex(again, r'"vpn"\.equals\(Look\.link\(this\)\)\) return null;')
        self.assertNotRegex(re.sub(r'//.*', '', again), r'(?<!\w)prepare\(')

    def test_the_end_of_the_vpn_is_told_when_nobody_looks(self):
        self.assertRegex(self.method('public void onDestroy()'), r'if \(changed == null && !stopped\[0\]\.equals\(IDLE\)\) warn\(\);')

    def test_nothing_lets_an_app_leave_the_tunnel_by_itself(self):
        self.assertNotIn('allowBypass', self.source)
        self.assertNotIn('allowFamily', self.source)
        for route in ('addRoute("0.0.0.0", 0)', 'addRoute("::", 0)'):
            self.assertIn(route, self.source)

    def test_another_app_cannot_enter_the_task(self):
        activity = ET.parse(PHONE / 'AndroidManifest.xml').getroot().find('application').find('activity')
        self.assertEqual(activity.get(NS + 'taskAffinity'), '')


if __name__ == '__main__':
    unittest.main()
