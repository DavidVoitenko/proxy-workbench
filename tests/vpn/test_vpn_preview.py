"""Opt-in desktop integration. No system vault, external process or network."""
import base64
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn import core as vpn_core
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


URL = '/api/personal/vpn-preview'
HOST = 'approved.invalid'
USER = 'secret-user'
SECRET = 'secret-password'


class DesktopPreview(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual,guard,[])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        if os.name == 'nt':
            from proxy_workbench.base.storage.private_windows import _Windows
            self.home = self.home.resolve() / 'profile'
            _Windows(self.home)._mkdir(self.home)

    def start(self, enabled=True):
        with patch.dict(os.environ,PROXY_WORKBENCH_VPN_PREVIEW='1' if enabled else '0'):
            self.server = ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None
        return self.server.client

    def grant(self, *, scheme='http'):
        ticket = self.desk.handle('preview',dict(text=f'{scheme}://{USER}:{SECRET}@{HOST}:8080'))['ticket']
        items = self.desk.handle('import',dict(ticket=ticket,storage='session',provider='QA'))['items']
        item, = (row for row in items if row['proxy'] == f'{scheme}://{HOST}:8080')
        conn = self.desk._db['session']
        now = time.time()
        self.assertTrue(personal_history.record(conn,item['id'],item['revision'],
                                                'https://owner.invalid/status','passed',25.,now))
        conn.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=25 WHERE id=?",(now,item['id']))
        return [{k:item[k] for k in ('id','storage','revision')}]

    def test_feature_is_off_until_user_enables_it(self):
        client = self.start(False)
        self.assertNotIn('vpn-preview.js',client.get('/').text)
        self.assertEqual(client.post(URL,json={'action':'status'}).status_code,404)
        self.assertFalse((self.home/'vpn-core').exists())

    def test_status_redacts_and_endpoint_accepts_no_control_or_install_commands(self):
        client = self.start()
        self.assertIn('vpn-preview.js',client.get('/').text)
        self.assertEqual(client.get('/vpn-preview.js').status_code,200)
        selected = self.grant()
        body = dict(action='status')
        reply = client.post(URL,json=body)
        self.assertEqual(reply.status_code,200,reply.text[:100])
        self.assertIn('no-store',reply.headers['Cache-Control'])
        status = reply.json()
        self.assertFalse(status['running'] or status['tunnel'] or status['core']['ok'])
        self.assertEqual(status['candidates'][0]['id'], selected[0]['id'])
        for marker in (SECRET,USER,HOST,'owner.invalid',str(self.home)):
            self.assertNotIn(marker,reply.text)
        self.assertEqual(client.post(URL,json=body,headers={'X-Workbench-Token':''}).status_code,403)
        for action in ('start','download','install','stop','reload','exec','check'):
            result = client.post(URL,json=dict(action=action,confirm=True,selection=selected,path='/fake'))
            self.assertEqual(result.status_code,400,action)
        self.assertFalse((self.home/'vpn-core').exists())

    def test_one_shot_check_requires_a_new_grant_and_verifies_version(self):
        client = self.start()
        selected = self.grant()
        body = dict(action='check',selection=selected,confirm=True)
        with patch('proxy_workbench.vpn.distribution.resolve_pinned',return_value=('local','a'*64,'v1.19.35')), \
             patch('proxy_workbench.vpn.preview.Mihomo') as engine:
            engine.return_value.check.return_value = vpn_core.CheckStatus.OK
            self.assertEqual(client.post(URL,json=dict(body,confirm=False)).status_code,400)
            engine.assert_not_called()
            status = client.post(URL,json=body).json()
            self.assertEqual(status, vpn_core.CheckStatus.OK.public())
            engine.assert_called_once_with('local','a'*64,expected_version='v1.19.35')
            self.assertEqual(len(engine.return_value.check.call_args.args[0]), 1)
            self.desk.handle('rotate',dict(ids=[selected[0]['id']],password='other-credential'))
            self.assertEqual(client.post(URL,json=body).status_code,400)
            self.assertEqual(engine.return_value.check.call_count,1)

    def test_desktop_grant_lifecycle_with_two_isolated_clients(self):
        client = self.start()
        selected = self.grant()
        body = dict(action='issue',selection=selected,confirm=True,format='links',minutes=15,
                    include_credentials=True,confirm_credentials=False)
        self.assertEqual(client.post(URL,json=body).status_code,400)
        self.assertFalse(client.post(URL,json={'action':'status'}).json()['devices']['listening'])
        first = client.post(URL,json=dict(body,confirm_credentials=True))
        second = client.post(URL,json=dict(body,include_credentials=False))
        for reply in (first,second):
            self.assertEqual(reply.status_code,200)
            self.assertEqual(reply.headers['cache-control'],'no-store')
        one,two = first.json(),second.json()
        self.assertNotEqual(one['url'],two['url'])
        with httpx.Client(timeout=3,trust_env=False) as reader:
            served = reader.get(one['url'])
            self.assertEqual(served.status_code,200)
            self.assertIn(SECRET,served.text)
            second_response = reader.get(two['url'])
            self.assertEqual(second_response.status_code, 200)
            self.assertNotIn(SECRET, second_response.text)
            state = client.post(URL,json={'action':'status'})
            self.assertEqual(len(state.json()['devices']['served']),2)
            for marker in (SECRET,USER,HOST,one['url'],two['url'],'pwg_'):
                self.assertNotIn(marker,state.text)
            revoke = dict(action='revoke',id=one['grant']['id'],confirm=True)
            self.assertEqual(len(client.post(URL,json=revoke).json()['served']),1)
            self.assertEqual(reader.get(one['url']).status_code,404)
            self.assertEqual(reader.get(two['url']).status_code,200)
            reply = client.post(URL,json=dict(action='revoke-all',confirm=True))
            self.assertFalse(reply.json()['listening'])
            with self.assertRaises(httpx.ConnectError):
                reader.get(two['url'])
            activity = client.post(URL, json={'action': 'activity'})
            self.assertEqual(activity.status_code, 200)
            self.assertIn('no-store', activity.headers['cache-control'])
            entries = activity.json()['entries']
            self.assertEqual(sorted(row['sent'] for row in entries), [1, 2])
            self.assertTrue(all(row['state'] == 'revoked' for row in entries))
            for marker in (SECRET, USER, HOST, one['url'], two['url'], 'pwg_', 'grt_', selected[0]['id']):
                self.assertNotIn(marker, activity.text)

    def test_activity_is_read_only_without_a_subscription(self):
        client = self.start()
        self.assertFalse((self.home / 'vpn-grants').exists())
        self.assertEqual(client.post(URL, json={'action': 'activity'}).json()['entries'], [])
        self.assertFalse((self.home / 'vpn-grants').exists())
        self.assertEqual(client.post(URL, json={'action': 'activity', 'data': '/tmp'}).status_code, 400)

    def test_device_format_preview_never_includes_the_rendered_profile(self):
        client = self.start()
        selection = self.grant()
        body = dict(action='formats', selection=selection, confirm=True, include_credentials=True,
                    confirm_credentials=False)
        self.assertEqual(client.post(URL, json=body).status_code, 400)
        for enabled in (True, False):
            reply = client.post(URL, json=dict(body, include_credentials=enabled, confirm_credentials=enabled))
            self.assertEqual(reply.status_code, 200)
            self.assertFalse(reply.json()['device_tested'])
            self.assertEqual(len(reply.json()['formats']), 4)
            for marker in (SECRET, USER, HOST, selection[0]['id'], 'pwg_'):
                self.assertNotIn(marker, reply.text)

    def test_platform_review_only_accepts_original_bounded_evidence(self):
        from tests.vpn.test_vpn_platform_evidence import document, run
        client = self.start()
        def encoded(data):
            return base64.b64encode(json.dumps(data).encode()).decode('ascii')
        value = document([run('macos', 'route_conflicts')])
        request = {'action': 'platform-evidence', 'document': encoded(value)}
        with patch.object(self.desk, '_items', side_effect=AssertionError('unexpected personal access')):
            result = client.post(URL, json=request)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['verdict'], 'gaps')
        self.assertFalse(result.json()['can_enable_tunnel'])
        self.assertFalse(result.json()['protection_confirmed'])
        self.assertEqual(set(result.json()['baseline']), {'windows', 'linux', 'macos'})
        for marker in ('iface-private', 'build-private', '12.1.', value['subject']['app_revision']):
            self.assertNotIn(marker, result.text)
        bad = client.post(URL, json=dict(request, document=encoded(result.json())))
        self.assertEqual(bad.json()['verdict'], 'invalid_input')
        for params in (dict(path='/tmp'), dict(document=None), dict(document='a' * 1_400_000)):
            self.assertEqual(client.post(URL, json=dict(request, **params)).status_code, 400)

    def test_approval_is_not_system_tunnel_authorization(self):
        client = self.start()
        selected = self.grant()
        request = dict(action='readiness',selection=selected,confirm=True)
        report = client.post(URL,json=request)
        self.assertEqual(report.status_code,200)
        self.assertFalse(report.json()['can_enable_tunnel'])
        self.assertEqual(report.json()['checks']['exits']['state'],'passed')
        self.assertFalse(report.json()['can_check_config'])
        for marker in (SECRET,USER,HOST,selected[0]['id']):
            self.assertNotIn(marker,report.text)
        self.assertEqual(client.post(URL,json=dict(request,can_enable_tunnel=True)).status_code,400)

    def test_saved_evidence_never_opens_vault_or_returns_inputs(self):
        from tests.vpn.test_vpn_leaks import paired
        from tests.vpn.test_vpn_conflicts import LINUX_CONFLICT
        client = self.start()
        def encoded(data):
            return base64.b64encode(data).decode('ascii')
        observed = paired()
        request = dict(action='evidence',leaks=encoded(json.dumps(observed).encode()),
                       conflicts=encoded(LINUX_CONFLICT.encode()))
        with patch.object(self.desk, '_items', side_effect=AssertionError('unexpected credential read')), \
                patch('proxy_workbench.vpn.distribution.status', side_effect=AssertionError('unexpected core read')):
            result = client.post(URL,json=request)
        self.assertEqual(result.status_code,200)
        self.assertIn('no-store',result.headers['cache-control'])
        self.assertFalse(result.json()['can_enable_tunnel'])
        self.assertEqual(result.json()['checks']['leaks']['address_kind'],'documentation_only')
        self.assertEqual(result.json()['checks']['conflicts']['code'],'conflict_signal')
        for marker in ('192.0.2.','203.0.113.','private',request['leaks'],request['conflicts']):
            self.assertNotIn(marker,result.text)
        observed['after']['ipv4']=observed['before']['ipv4']
        leaked = client.post(URL,json=dict(request,leaks=encoded(json.dumps(observed).encode())))
        self.assertEqual(leaked.json()['checks']['leaks']['code'],'leak_signal')
        for inputs in (dict(leaks='file:///not-an-input'),dict(leaks='A' * 90000),
                       dict(leaks=None,conflicts=None),dict(file='/local-path'),dict(conflicts=['x'])):
            self.assertEqual(client.post(URL,json=dict(request,**inputs)).status_code,400)

    def test_device_export_never_reuses_previous_consent(self):
        client = self.start()
        selected = self.grant()
        for kind in ('links','sing-box'):
            body = dict(action='export',selection=selected,confirm=True,format=kind,
                        include_credentials=True,confirm_credentials=False)
            self.assertEqual(client.post(URL,json=body).status_code,400)
            reply = client.post(URL,json=dict(body,confirm_credentials=True))
            self.assertEqual(reply.status_code,200)
            self.assertIn(SECRET,reply.json()['content'])
            self.assertIn('no-store',reply.headers['Cache-Control'])
            reply = client.post(URL,json=dict(body,include_credentials=False))
            self.assertEqual(reply.status_code,200)
            self.assertNotIn(SECRET,reply.text)
            self.assertNotIn(USER,reply.text)
            if kind=='sing-box':
                self.assertIn('outbounds',json.loads(reply.json()['content']))
            self.assertEqual(client.post(URL,json=dict(body,confirm=False,confirm_credentials=True)).status_code,400)
        self.assertFalse(self.desk.path.exists())
