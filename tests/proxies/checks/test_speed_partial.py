"""Offline speed transfer accounting, partial evidence and the scan estimate."""
import asyncio
import json
import shutil
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from proxy_workbench.proxies.checks import pipeline, probes, engine as p
from tests.support import web_support as ws


URL = 'https://speed.invalid/private-marker'
PROXY = 'http://192.0.2.77:8080'


class SpeedTransfer(unittest.IsolatedAsyncioTestCase):
    async def download(self, events, *, cap=5_000_000, length=None, budget=None):
        clock = [0.]

        async def chunks():
            for at, size in events:
                clock[0] = at
                if size is None:
                    await asyncio.Event().wait()
                elif isinstance(size, Exception):
                    raise size
                else:
                    yield b'x' * size

        calls = []

        def answer(request):
            calls.append(str(request.url))
            headers = {'Content-Length': str(length)} if length is not None else {}
            return httpx.Response(200, headers=headers, content=chunks())

        def client(*args, **kwargs):
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        config = dict(attempts=1, timeout=.3, connect_timeout=.1, targets=[dict(url=URL)],
                      speedtest=dict(url=URL, max_bytes=cap))
        token = pipeline.CURRENT_REQUEST_BUDGET.set(budget)
        try:
            with patch.object(p.Transport, '_client', client), patch.object(p, 'time', wraps=p.time) as timer:
                timer.perf_counter.side_effect = lambda: clock[0]
                speed = await p.measure_speed(PROXY, config, p.Rate(0))
        finally:
            pipeline.CURRENT_REQUEST_BUDGET.reset(token)
        self.assertEqual(calls, [URL])
        self.assertNotIn('private-marker', json.dumps(speed))
        return speed

    async def test_timeout_keeps_unaligned_tail_and_excludes_the_idle_interval(self):
        size = 1_250_053
        response = await self.download([(.1, 600_001), (.6, size - 600_001), (14, httpx.ReadTimeout('private-marker'))])
        self.assertEqual((response['state'], response['code'], response['bytes']), ('error', 'TIMEOUT', size))
        self.assertEqual((response['partial'], response['mbps']), (True, None))
        self.assertEqual(response['partial_mbps'], round(size * 8 / .5 / 1e6, 2))
        self.assertEqual(response['transfer_ms'], 500)
        row = dict(min_target_reliability=1, samples=[], speed=response)
        report = p._direct_result(PROXY, row, SimpleNamespace(min_success=1, max_latency=0))
        self.assertIsNone(report['mbps'])
        self.assertEqual(report['speed']['bytes'], size)
        self.assertNotIn('detail', report['speed'])

    async def test_whole_probe_deadline_charges_only_the_bytes_received(self):
        reservation = SimpleNamespace(bytes=100_000)
        budget = SimpleNamespace(reserve=AsyncMock(return_value=reservation), settle=AsyncMock())
        answer = await self.download([(.1, 12_345), (.2, None)], budget=budget)
        self.assertEqual((answer['code'], answer['bytes'], answer['max_bytes']),
                         (probes.WHOLE_PROBE_TIMEOUT, 12_345, 100_000))
        self.assertTrue(answer['partial'])
        self.assertIsNone(answer['mbps'])
        self.assertIsNone(answer['partial_mbps'])
        budget.settle.assert_awaited_once_with(reservation, 12_345)

    async def test_a_cap_or_unproven_eof_cannot_be_a_confirmed_speed(self):
        size = 1_200_001
        for length in (size, size + 1, None):
            with self.subTest(length=length):
                answer = await self.download([(.2, 600_000), (.7, 600_001)], cap=size, length=length)
                self.assertEqual(answer['bytes'], size)
                self.assertEqual(answer['partial'], length != size)
                self.assertEqual(answer['state'], 'ok' if length == size else 'insufficient')
                self.assertEqual(answer['mbps'], 19.2 if length == size else None)
                self.assertEqual(answer['partial_mbps'], None if length == size else 19.2)

    async def test_small_legacy_profile_and_disconnect_report_no_estimate(self):
        answer = await self.download([(.1, 9313), (2., httpx.RemoteProtocolError('private-marker'))],
                                     cap=50_000)
        self.assertEqual((answer['code'], answer['bytes'], answer['partial']), ('CONTENT_TRUNCATED', 9313, True))
        self.assertIsNone(answer['partial_mbps'])
        self.assertIsNone(answer['mbps'])


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class SpeedDisplay(unittest.TestCase):
    def test_collection_volume_unknown_queue_and_partial_result_labels(self):
        script = """
const assert = require('node:assert/strict');
let lang = 'en';
const fmt = String;
const collectionsState = {items:[{id:'one',kind:'public',members:24}]};
const fields = {'speedtest-budget':{},'speedtest-bytes':{value:'5000000'},
    'speedtest-url':{value:''}, 'use_sources':{checked:false},
    'collection-scope':{value:''},timeout:{value:'4'}};
const $ = id => fields[id];
"""
        script += ws.js_slice('const messages = {', 'const LANGS = [')
        script += ws.js_slice('function t(key, values={})', 'const maintenanceErrorKeys')
        script += ws.js_slice('function speedBudgetText(', 'function getSettings(')
        script += ws.js_slice('function speedReading(', 'function renderResults(')
        ws.node_ok(script + """
const budget = () => {updateSpeedBudget(); return $('speedtest-budget').textContent;};
assert.match(budget(), /off.*5000000 bytes.*24.*120 MB.*pass count is unknown.*4 s/);
$('speedtest-url').value='https://service.invalid/fixture';
$('use_sources').checked=true;
assert.match(budget(), /120 MB.*Queue size and pass count are unknown/);
assert.ok(!budget().includes('off.'));
$('collection-scope').value='unknown';
assert.match(budget(), /100 qualifying addresses.*500 MB/);
$('speedtest-bytes').value='50000';
assert.match(budget(), /5 MB.*1048576|5 MB.*1,048,576/);
const partial = {bytes:1234567,max_bytes:5000000,state:'error',partial:true,
                 partial_mbps:12.3,mbps:999,code:'WHOLE_PROBE_TIMEOUT'};
assert.match(speedReading(partial,true), /Partial.*≈12.3 Mbit.s.*1234567 bytes.*5000000 bytes.*Timed out/);
assert.ok(!speedReading(partial).includes('999'));
assert.equal(speedReading({mbps:42}), '42.0');
assert.equal(speedReading({state:'insufficient',bytes:1000,mbps:null}), 'Insufficient sample');
lang='ru';
assert.match(budget(), /5 МБ.*неизвестны/);
assert.match(speedReading(partial,true), /Частично.*1234567 байт/);
""")
