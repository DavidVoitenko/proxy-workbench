"""The optional speed download has its own clock but shares the job budget."""
import asyncio
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import pipeline, probes, engine as p
from tests.support import web_support as ws


URL = 'https://speed.invalid/file'
TARGET = 'https://service.invalid/'
SPEED = dict(url=URL, max_bytes=5_000_000)
PROXY = 'http://192.0.2.7:8080'


class SpeedDeadlineSettings(unittest.TestCase):
    def test_legacy_plan_digest_and_cli_override_of_a_configured_download(self):
        config = dict(mode='services', targets=[dict(url=TARGET)], speed=SPEED)
        plan = probes.build_plan(config)
        self.assertEqual(probes.plan_digest(plan), 'b9afad51ec5d0713ee5b')  # before timeout_s
        self.assertNotIn('timeout_s', plan.identity()['speed'])
        changed = probes.build_plan(dict(config, speed=dict(SPEED, timeout_s=2.5)))
        self.assertNotEqual(probes.plan_digest(changed), probes.plan_digest(plan))
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = directory / 'profile.json'
        path.write_text(json.dumps(dict(targets=config['targets'], speedtest=SPEED)))
        args = p.parser().parse_args(['scan', '--config', str(path)])
        self.assertEqual(p.target_config(args)['speedtest'], SPEED)
        args.speedtest_timeout = 2.5
        self.assertEqual(p.target_config(args)['speedtest'], dict(SPEED, timeout_s=2.5))
        args.config = None
        with self.assertRaises(ValueError):
            p.target_config(args)

    def test_inputs_reject_nonfinite_or_out_of_range_timeouts(self):
        for value in (True, '1', 0, -.1, .099, 601, float('inf'), float('nan')):
            with self.subTest(value=value):
                settings = dict(SPEED, timeout_s=value)
                for validate in (probes.validate_speed_target, p.validate_speedtest):
                    with self.assertRaises(ValueError):
                        validate(settings)
                with self.assertRaises(ValueError):
                    gui.validate(dict(gui.defaults(), speedtest=settings))

    def test_settings_preview_round_trip_and_legacy_import_restore_auto(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        client = self.enterContext(closing(ws.ServerFixture(home))).client
        initial = client.get('/api/settings').json()
        self.assertNotIn('timeout_s', initial['speedtest'])
        for expected, before, after in ((dict(SPEED, timeout_s=2.5), None, 2.5), (SPEED, 2.5, None)):
            body = {'settings': {'speedtest': expected}}
            preview = client.post('/api/settings/import-preview', json=body)
            self.assertEqual(preview.status_code, 200, preview.text[:100])
            data = preview.json()
            change, = [c for c in data['changes'] if c['field'] == 'speedtest.timeout_s']
            self.assertEqual((change['kind'], change['before'], change['after']), ('value', before, after))
            self.assertNotIn(URL, preview.text)
            response = client.post('/api/settings/import', json=dict(body, preview_token=data['preview_token']))
            self.assertEqual(response.status_code, 200, response.text[:100])
            self.assertEqual(client.get('/api/settings').json()['speedtest'], expected)

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_form_round_trip_shows_both_time_limits_and_omits_blank_setting(self):
        ws.node_ok(r"""
const assert = require('node:assert/strict');
let lang = 'en', settings, savedSettingsForm = null, currentTab = 'scan';
const fmt = String, numeric = [], zones = () => [];
const collectionsState = {items:[]};
const fields = {'speedtest-budget':{}, 'speedtest-url':{}, 'speedtest-bytes':{},
                'speedtest-timeout':{}, timeout:{value:8}};
const $ = id => fields[id];
const noop = () => {}, renderCollectionScope = noop, updateIdentity = noop, syncResultControls = noop,
      updateSourceCount = noop, updateLineCounts = noop, updateSegmentedGlider = noop, syncAllPresetChips = noop,
      countriesComboboxInstance = null, resultCountryComboboxInstance = null;
""" + ws.js_slice('const messages = {', 'const LANGS = [') +
                   ws.js_slice('function t(key, values={})', 'const maintenanceErrorKeys') +
                   ws.js_slice('function speedBudgetText(', 'function formTargets(') +
                   ws.js_slice('function fill(value, saved = true)', 'function syncResultControls(') + r"""
const speedtest = {url:'https://speed.invalid/file', max_bytes:5000000, timeout_s:2.5};
fill({speedtest}, false);
assert.deepEqual(getSettings().speedtest, speedtest);
assert.match($('speedtest-budget').textContent, /8 s.*2\.5 s/);
$('speedtest-timeout').value = '';
assert(!('timeout_s' in getSettings().speedtest));
fill({speedtest:{url:'', max_bytes:10000}}, false);
assert.equal($('speedtest-timeout').value, '');
""")

    def test_cli_partial_estimate_keeps_the_exact_prefix_and_the_basic_verdict(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        times = [0.]

        async def chunks():
            times[0] = .01
            yield b'x' * 600_001
            times[0] = .31
            yield b'y' * 611_017
            times[0] = .49
            await asyncio.Future()

        def client(*args, **kwargs):
            def respond(request):
                return httpx.Response(200, content=chunks() if str(request.url) == URL else b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        out, err = io.StringIO(), io.StringIO()
        with patch.object(p, 'proxy_client', client), patch.object(p.Transport, '_client', client), \
                patch.object(p, 'time', wraps=p.time) as timer, redirect_stdout(out), redirect_stderr(err):
            timer.perf_counter.side_effect = lambda: times[0]
            code = __main__.main(['test', PROXY, '--allow-private-endpoints', '--data', home, '--json',
                                  '--url', TARGET, '--attempts', '1', '--rate', '0', '--timeout', '8', '--deadline', '4',
                                  '--speedtest-url', URL, '--speedtest-timeout', '.5'])
        self.assertEqual(code, 0, err.getvalue())
        result = json.loads(out.getvalue())
        self.assertEqual((result['passed'], result['requests'], result['bytes']), (1, 2, 1_211_020))
        sample = result['items'][0]['speed']
        self.assertEqual((sample['code'], sample['partial'], sample['bytes']),
                         (probes.WHOLE_PROBE_TIMEOUT, True, 1_211_018))
        self.assertEqual(sample['partial_mbps'], round(1_211_018 * 8 / .3 / 1e6, 2))
        self.assertIsNone(sample['mbps'])
        self.assertNotIn('speed.invalid', out.getvalue())


class SpeedDeadlineBudget(unittest.IsolatedAsyncioTestCase):
    async def test_explicit_probe_ceiling_still_bounds_a_longer_download(self):
        async def download(target, *, options, trace):
            trace.begin(0).add(101, .01)
            await asyncio.Future()

        target = probes.validate_speed_target(dict(SPEED, timeout_s=10))
        options = probes.validate_options(dict(connect_timeout_s=.1, handshake_timeout_s=.1,
                                               read_timeout_s=.1, whole_probe_timeout_s=.5))
        speed = await asyncio.wait_for(probes.run_speed_test(target, options, SimpleNamespace(download=download)), 2)
        self.assertEqual((speed.code, speed.partial, speed.bytes), (probes.WHOLE_PROBE_TIMEOUT, True, 101))
        self.assertIsNone(speed.mbps)

    async def test_shorter_outer_deadline_cancels_the_download_and_charges_received_bytes(self):
        reservation = SimpleNamespace(bytes=12345)
        budget = SimpleNamespace(reserve=AsyncMock(return_value=reservation), settle=AsyncMock())
        config = dict(attempts=1, timeout=.4, connect_timeout=.1, targets=[dict(url=TARGET)],
                      speedtest=dict(SPEED, timeout_s=2))
        limiter = p._CheckRun(0, config)
        original = limiter.plan_for(config)[1]
        seen = []

        async def download(self, target, *, options, trace):
            seen.append((target.max_bytes, options.read_timeout_s, options.whole_probe_timeout_s))
            trace.begin(0).add(4321, .01)
            await asyncio.Future()

        token = pipeline.CURRENT_REQUEST_BUDGET.set(budget)
        try:
            with patch.object(p.Transport, 'download', download):
                with self.assertRaises(TimeoutError):
                    async with asyncio.timeout(.1):
                        await p.measure_speed(PROXY, config, limiter)
        finally:
            pipeline.CURRENT_REQUEST_BUDGET.reset(token)
        self.assertEqual(seen, [(12345, .4, 2)])
        self.assertIs(limiter.plan_for(config)[1], original)
        self.assertLess(original.whole_probe_timeout_s, 2)
        budget.settle.assert_awaited_once_with(reservation, 4321)
