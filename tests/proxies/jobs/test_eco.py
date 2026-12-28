"""Desktop eco mode is a ceiling for new launches, never a settings rewrite."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.proxies.jobs import eco, schedule as scheduler
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as p
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


BATTERY = scheduler.PowerSignal(on_battery=True, battery_supported=True)
MAINS = scheduler.PowerSignal(on_battery=False, battery_supported=True)


class EcoTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(os.umask, os.umask(0o077))
        self.power = self.enterContext(patch.object(scheduler, 'read_system_signal', return_value=MAINS))
        self.cpu = self.enterContext(patch.object(os, 'process_cpu_count', create=True, return_value=4))
        self.resources = SimpleNamespace(RLIMIT_NOFILE=1, RLIM_INFINITY=-1,
                                         getrlimit=Mock(return_value=(4096, 4096)), setrlimit=Mock())
        self.enterContext(patch.dict(sys.modules, resource=self.resources))
        self.addCleanup(self.resources.setrlimit.assert_not_called)

    def test_device_advice_uses_process_cpus_soft_limit_and_only_confirmed_battery(self):
        self.assertEqual(eco.recommendation()['recommended_workers'], 16)
        self.cpu.return_value = 64
        self.assertEqual(eco.recommendation()['recommended_workers'], 32)
        self.resources.getrlimit.return_value = (p.RESERVED_FDS + 32 + 6 * p.FDS_PER_REQUEST, 99999)
        self.assertEqual(eco.recommendation()['recommended_workers'], 6)
        self.power.return_value = BATTERY
        self.assertEqual(eco.recommendation()['recommended_workers'], 3)
        self.power.return_value = scheduler.PowerSignal.unknown()
        self.assertEqual(eco.recommendation(), dict(recommended_workers=6, fd_slots=6, on_battery=None))
        self.resources.getrlimit.side_effect = OSError()
        self.cpu.return_value = None
        self.assertEqual(eco.recommendation(), dict(recommended_workers=4, fd_slots=None, on_battery=None))

    def test_tighter_user_limits_win_and_precheck_off_stays_off(self):
        command = dict(workers=1, prefilter=0, rate=.25)
        self.assertEqual(eco.limits(command), command)
        command = dict(workers=8, prefilter=2, rate=0)
        self.assertEqual(eco.limits(command), dict(workers=4, prefilter=2, rate=4))
        self.assertEqual(command, dict(workers=8, prefilter=2, rate=0))
        self.resources.getrlimit.return_value = (128, 99999)
        self.assertEqual(eco.limits(command), dict(workers=1, prefilter=0, rate=1))

    def server(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        server = ws.ServerFixture(home)
        self.addCleanup(server.close)
        return server

    def test_toggle_only_affects_next_launch_and_takes_fresh_power_sample(self):
        server = self.server()
        client = server.client
        page = client.get('/').text
        self.assertIn('id="eco-mode"', page)
        self.assertIn('src="/eco.js"', page)
        self.assertEqual(client.get('/eco.js').status_code, 200)
        self.assertEqual(client.post('/api/eco', headers={'X-Workbench-Token':''}, json={}).status_code, 403)
        for payload in ({'enabled': 1}, {'enabled':'false'}, {'enabled':True, 'scope':'all'}):
            self.assertEqual(client.post('/api/eco', json=payload).status_code, 400)
        self.assertFalse(client.post('/api/eco', json={}).json()['enabled'])
        settings = dict(gui.defaults(), workers=128, prefilter=512, rate=100, use_sources=False,
                        proxies='http://192.0.2.1:8080', targets=[dict(url='https://service.invalid/')])
        release = threading.Event()
        with patch.object(gui.subprocess, 'Popen') as launch:
            process = launch.return_value
            process.poll.side_effect = lambda: 0 if release.is_set() else None
            process.wait.side_effect = lambda timeout=5: 0 if release.wait(timeout) else 1

            def start(action):
                response = client.post('/api/start', json=dict(action=action, settings=settings))
                self.assertEqual(response.status_code, 200, response.text)
                cmd = launch.call_args.args[0]
                caps = {key: float(cmd[cmd.index('--' + key) + 1]) for key in ('workers', 'prefilter', 'rate')}
                return response.json(), caps

            try:
                current, full = start('scan')
                self.assertEqual(full, dict(workers=128, prefilter=512, rate=100))
                self.assertNotIn('eco', current)
                saved = (server.home / 'gui-settings.json').read_bytes()
                result = client.post('/api/eco', json={'enabled':True}).json()
                self.assertEqual((result['enabled'], result['recommended_workers']), (True, 16))
                self.assertTrue(server.app.running())
                self.assertNotIn('eco', server.app.job)
                self.assertFalse(server.app.stop_path.exists())
                self.assertEqual(launch.call_count, 1)
            finally:
                release.set()
                server.app._wait_thread.join(3)

            self.power.return_value = BATTERY
            for action in ('run', 'scan', 'recheck', 'recheck_passing'):
                job, caps = start(action)
                server.app._wait_thread.join(3)
                self.assertEqual(caps, dict(workers=8, prefilter=8, rate=8))
                self.assertEqual(job['eco'], caps)
            self.assertEqual((server.home / 'gui-settings.json').read_bytes(), saved)
            self.assertEqual(start('collect')[1], full)
            server.app._wait_thread.join(3)
            self.assertFalse(client.post('/api/eco', json={'enabled':False}).json()['enabled'])
            self.assertEqual(start('scan')[1], full)
            server.app._wait_thread.join(3)

    def test_worker_honors_the_reduced_cap_for_local_synthetic_checks(self):
        server = self.server()
        opts = dict(gui.defaults(), use_sources=False, attempts=1, prefilter=0, workers=4, rate=0,
                    targets=[dict(url='https://service.invalid/ok')],
                    proxies='\n'.join(f'http://192.0.2.{i}:8080' for i in range(1, 4)))
        server.client.post('/api/eco', json={'enabled':True}).raise_for_status()
        with patch.object(gui.subprocess, 'Popen') as launch:
            launch.return_value.poll.return_value = 0
            launch.return_value.wait.return_value = 0
            server.client.post('/api/start', json=dict(action='run', settings=opts)).raise_for_status()
            server.app._wait_thread.join(3)
            command = launch.call_args.args[0]

        def client(proxy, config):
            return httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200)), trust_env=False)

        output = io.StringIO()
        with patch.object(p, 'proxy_client', client), patch.object(p, 'normalize', p.normalize_custom), \
                patch.object(p, 'open_fd_budget', return_value=4096), \
                patch('proxy_workbench.base.memory_limits.available_memory_bytes', return_value=2**30), \
                redirect_stdout(output), redirect_stderr(output):
            code = __main__.main(command[command.index('run'):])
        self.assertEqual(code, 0, output.getvalue())
        report = json.loads(server.app.progress_path.read_bytes())
        self.assertEqual((report['workers'], report['rate'], report['checked'], report['passed']), (2, 2, 3, 3))

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_ui_read_is_not_consent_and_does_not_change_the_active_job(self):
        script = gui.UI_ASSETS['/eco.js'][0].read_text(encoding='utf-8')
        ws.node_ok(ws.words_js('eco.') + r"""
const assert = require('node:assert/strict');
const calls = [], events = {}, nodes = [];
const state = {running:true,job:{eco:{workers:3,prefilter:2,rate:1}}};
let lang = 'ru', currentTab = 'scan';
const api = async (path, body) => {
  calls.push([path,body]);
  return {enabled:body.enabled===true,recommended_workers:8,on_battery:true};
};
const t = (key, values) => wordsIn(lang)(key, values);
const document = {
  getElementById:id=>id==='eco-mode'?{append(){}}:null,
  addEventListener(name,fn){events[name]=fn;},
  createElement(tag){
    const node={tag,append(){}, setAttribute(){},addEventListener(name,fn){this[name]=fn;}};
    nodes.push(node);return node;
  },
};
""" + script + r"""
(async()=>{
  await new Promise(setImmediate);
  const toggle = nodes.find(n=>n.tag==='input');
  const hint = nodes.find(n=>n.tag==='p');
  assert.equal(toggle.checked,false);
  assert.match(hint.textContent,/до 8 параллельных/);
  assert.match(hint.textContent,/desk.onBattery/);
  assert.deepEqual(calls,[['/api/eco',{}]]);
  toggle.checked=true;
  await toggle.change();
  assert.equal(toggle.checked,true);
  lang='en';
  events['pwb:language']();
  events['pwb:state']();
  assert.match(hint.textContent,/check.workers ≤ 3/);
  assert.deepEqual(calls,[['/api/eco',{}],['/api/eco',{enabled:true}]]);
  assert.equal(state.job.eco.workers,3);
})().catch(err=>{console.error(err);process.exitCode=1;});
""")
