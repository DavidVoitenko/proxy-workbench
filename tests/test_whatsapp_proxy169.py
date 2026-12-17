"""The CLI and offline handoff under synthetic Docker responses. No service access."""
from base64 import b64encode
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__, whatsapp_proxy as wa
from tests import web_support as web
from tests.offline_guard import offline_network
from tests.test_telegram_profile139 import Page


HOST = '192.168.51.23'
ID = 'c' * 64


class PrivateChat(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'phone.html'
        self.enterContext(patch.object(wa, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(wa, '_arch', return_value='arm64'))
        self.plan = wa._plan(HOST, 'arm64')
        self.image = dict(Id=self.plan['image_id'], Architecture='arm64', Os='linux')
        self.current = {
            'Id': ID, 'Name': '/' + self.plan['name'], 'Image': self.image['Id'], 'Mounts': [],
            'Config': dict(Labels={wa._LABEL: self.plan['plan_id']}, User='haproxy',
                           Entrypoint=['docker-entrypoint.sh'], Cmd=['/usr/local/bin/start.sh']),
            'HostConfig': dict(Privileged=False, PublishAllPorts=False, NetworkMode='bridge',
                               RestartPolicy=dict(Name='no'), PortBindings=wa._ports(self.plan)),
            'NetworkSettings': {'Ports': dict(wa._ports(self.plan), **{'8199/tcp': None})},
            'State': dict(Status='created', Running=False, Health=dict(Status='starting')),
        }
        self.calls = []
        self.enterContext(patch.object(wa, '_docker', side_effect=self.engine))

    def engine(self, kind, cmd, *args):
        self.calls.append([kind, cmd, *args])
        if cmd == 'inspect':
            return json.dumps([self.image if kind == 'image' else self.current]).encode()
        self.assertEqual(kind, 'container')
        if cmd == 'create':
            return ID.encode()
        if cmd in ('start', 'stop', 'rm'):
            self.assertEqual(args[-1], ID)
            self.current['State'].update(Status='running' if cmd == 'start' else 'exited', Running=cmd == 'start')
            return ID.encode()
        self.fail(cmd)

    def cli(self, action, *options, host=HOST, error=None):
        with redirect_stdout(StringIO()) as out:
            code = __main__.main(['whatsapp-proxy', action, '--host', host, *map(str, options)])
        report = json.loads(out.getvalue())
        if error:
            self.assertEqual((code, report), (2, {'ok': False, 'error': error}))
        else:
            self.assertEqual(code, 0, report)
            self.assertTrue(report['ok'])
        return report

    def test_explicit_plan_private_publish_and_stop(self):
        plan = self.cli('plan')
        self.assertFalse(self.calls)
        self.cli('start', '--confirm', plan['plan_id'], host='10.1.1.2', error='plan_changed')
        self.assertFalse(self.calls)
        result = self.cli('start', '--confirm', plan['plan_id'])
        self.assertTrue(result['running'])
        self.assertFalse(result['ready'])
        create = self.calls[1]
        self.assertIn('--pull=never', create)
        self.assertEqual(create[create.index('--ulimit')+1], 'nofile=65536:65536')
        self.assertEqual(create[-1], plan['image_id'])
        self.assertEqual([create[n+1] for n,a in enumerate(create) if a == '--publish'],
                         [HOST + ':443:443/tcp', HOST + ':587:587/tcp'])
        self.assertNotIn('8199', ' '.join(create))
        self.cli('guide', '--container', ID, '--output', self.path, error='not_ready')
        self.assertFalse(self.path.exists())
        self.cli('stop', '--container', '0'*64, error='container_changed')
        self.assertTrue(self.cli('status')['running'])
        self.assertTrue(self.cli('stop', '--container', ID)['removed'])
        self.assertEqual(self.calls[-1], ['container', 'rm', ID])

    def test_no_docker_on_invalid_hosts_and_no_start_for_wrong_image(self):
        for host in ('10.0.0.02', '192.168.0.0', '127.0.0.1', '0.0.0.0', '172.32.0.1', 'site.invalid', '::1'):
            self.cli('plan', host=host, error='private_address_required')
        self.assertFalse(self.calls)
        self.image['Id'] = 'sha256:' + '0'*64
        self.cli('start', '--confirm', self.plan['plan_id'], error='image_mismatch')
        self.assertEqual(len(self.calls), 1)

    def test_wrong_labels_or_host_configuration_refuse_stop(self):
        for config in [dict(Privileged=True), dict(PublishAllPorts=True), dict(NetworkMode='host'),
                       dict(PortBindings={}), dict(RestartPolicy=dict(Name='always'))]:
            with patch.dict(self.current['HostConfig'], config):
                self.cli('stop', '--container', ID, error='container_changed')
        self.current['Config']['Labels'] = {}
        self.cli('stop', '--container', ID, error='container_changed')
        self.assertTrue(all(call[1]=='inspect' for call in self.calls))

    def test_cleanup_created_id_on_binding_mismatch(self):
        self.current['NetworkSettings']['Ports']['8199/tcp'] = [{'HostIp':HOST,'HostPort':'8199'}]
        self.cli('start', '--confirm', self.plan['plan_id'], error='bindings_changed')
        self.assertEqual(self.calls[-1], ['container', 'rm', '--force', ID])

    def test_offline_page_and_qr_match_exact_approved_settings(self):
        self.current['State'].update(Running=True, Status='running', Health={'Status':'healthy'})
        self.cli('guide', '--container', ID, '--output', self.path)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        page = Page(self.path)
        link = f'https://wa.me/proxy?host={HOST}&chatPort=443&mediaPort=587&chatTLS=true'
        self.assertEqual(page.links, [link])
        digest = b64encode(hashlib.sha256(page.script.encode()).digest()).decode()
        self.assertIn("script-src 'sha256-"+digest+"'", page.policy)
        self.assertNotIn(ID, self.path.read_text())
        self.cli('guide', '--container', ID, '--output', self.path, error='guide_not_written')
        if shutil.which('node'):
            js = 'const href='+json.dumps(link)+""";
            const fields={whatsapp:{getAttribute(name){ if(name==='href') return href; }}, qr:{}};
            const document={getElementById(k){return fields[k];}};
            """ + page.script + "\nprocess.stdout.write(fields.qr.innerHTML)"
            self.assertEqual(web.decode_qr(web.node_ok(js)), link)
