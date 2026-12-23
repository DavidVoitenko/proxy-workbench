"""Authenticated desktop requests against live, loopback-only ports."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.desktop.updates import version_notice
from tests.gateway import test_group_network_lab as lab, test_group_ports as ports
from tests.support.gateway_support import export_row
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


LAB = '/api/group-network-lab'
BROWSER = '/api/browser-groups'


class DesktopGroupTests(unittest.TestCase):
    _start_upstream = lab.GroupNetworkLabTests._start_upstream
    _publish = lab.GroupNetworkLabTests._publish
    _http_get = lab.GroupNetworkLabTests._http_get

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.exports = self.home / 'exports'
        self.exports.mkdir()
        self._publish([export_row(self._start_upstream(b'verified'), country='DE')])
        self.server = self.enterContext(closing(ServerFixture(self.home)))
        self.client = self.server.client
        self.group = self.submit('/api/group-ports', dict(
            action='save', name='Never put in file', port=ports.free_port(), country='DE'))['groups'][0]

    def submit(self, route, payload, expected=200):
        response = self.client.post(route, json=payload)
        self.assertEqual(response.status_code, expected, response.text[:200])
        self.assertEqual(response.headers['cache-control'], 'no-store')
        return response.json()

    def power(self, action):
        self.submit('/api/group-ports', dict(action=action, id=self.group['id']))

    def test_browser_selection_is_revision_bound(self):
        first, = self.submit(BROWSER, {'action':'list'})['groups']
        self.assertEqual(first.pop('label'), self.group['name'])
        body = dict(action='export', selection=[first])
        result = self.submit(BROWSER, body)
        self.assertEqual(result['groups'][0]['port'], self.group['port'])
        self.assertEqual(result['groups'][0]['country'], 'DE')
        self.assertNotIn(self.group['name'], json.dumps(result))
        self.assertIsNone(result['groups'][0]['exit_ip'])
        self.submit('/api/group-ports', dict(action='save', id=self.group['id'], name='Changed',
                                             port=self.group['port'], country='FR'))
        self.submit(BROWSER, body, 400)
        self.submit(BROWSER, dict(body, token='bad'), 400)

    def test_optional_exit_comes_from_saved_measurement_only(self):
        from tests.gateway.test_group_target_filter import measured, publish
        row = measured(self._start_upstream(b'verified'))
        row.update(exit_ip='11.0.1.9', anonymity=dict(level='elite', signals=[],
                                                       exit_ip='11.0.1.9', checked_at=row['checked_at'] + 5))
        publish(self.home, [row])
        self.power('start')
        first, = self.submit(BROWSER, {'action':'list'})['groups']
        first.pop('label')
        body = dict(action='export', selection=[first])
        self.assertIsNone(self.submit(BROWSER, body)['groups'][0]['exit_ip'])
        self.submit(BROWSER, dict(body, include_exit=1), 400)
        document = self.submit(BROWSER, dict(body, include_exit=True))
        fact = document['groups'][0]['exit_ip']
        self.assertIsNotNone(fact)
        self.assertEqual(fact['address'], '11.0.1.9')
        self.assertTrue(fact['confirmed'])
        self.assertNotIn(row['proxy'], json.dumps(document))
        self.power('stop')
        self.submit(BROWSER, dict(body, include_exit=True), 400)

    def test_lab_requires_a_live_binding_and_stale_tabs_cannot_stop_a_new_session(self):
        self.power('start')
        state = self.submit(LAB, {'action':'status'})
        row, = state['groups']
        start = dict(action='start', profile='3g', group_id=row['id'],
                     expected_port=row['port'], expected_binding=row['binding'])
        self.assertEqual(len(row['binding']), 32)
        for override in ({'expected_port':False}, {'start_group':True}, {'listen_port':1234},
                         {'expected_binding':'x'*32}, {'expected_binding':None}, {'profile':'unavailable'}):
            self.submit(LAB, dict(start, **override), 400)
        first = self.submit(LAB, start)['session']
        self.assertNotEqual(first['listen_port'], row['port'])
        self.assertTrue(self._http_get(first['listen_port']).endswith(b'verified'))
        self.assertTrue(self._http_get(row['port']).endswith(b'verified'))
        swap = dict(start, action='switch', expected_session=first['binding'], profile='poor-wifi')
        second = self.submit(LAB, swap)['session']
        self.assertNotEqual(first['binding'], second['binding'])
        stop = dict(action='stop', expected_session=first['binding'], expected_port=second['listen_port'])
        self.submit(LAB, stop, 400)
        self.submit(LAB, swap, 400)
        self.assertTrue(self.submit(LAB, {'action':'status'})['running'])
        stopped = self.submit(LAB, dict(stop, expected_session=second['binding']))
        self.assertFalse(stopped['running'])
        self.assertTrue(self._http_get(row['port']).endswith(b'verified'))
        self.submit(LAB, start)
        self.power('stop')
        self.assertFalse(self.submit(LAB, {'action':'status'})['running'])
        self.power('start')
        self.submit(LAB, start, 400)
        self.assertFalse(self.submit(LAB, {'action':'status'})['running'])

    def test_deny_other_origins_and_extra_fields(self):
        for route in (LAB, BROWSER):
            self.assertEqual(self.client.post(route, json={}, headers={'Origin':'https://else.invalid'}).status_code, 403)
            self.assertEqual(self.client.post(route, content='{"action":"list","action":"status"}').status_code, 400)
            self.submit(route, {}, 400)
