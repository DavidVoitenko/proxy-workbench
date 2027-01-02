"""Loopback-only checks of the streamed GUI state and browser fallback."""
import asyncio
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.web import live as gui_live
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.workbench_support import add_candidate
from tests.support import web_support as ws


ROUTE = '/api/state/stream'


class ProgressFileTests(unittest.TestCase):
    def run_scan(self, gui):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with proxytool.Workbench(home) as wb:
            for n in (1, 2):
                add_candidate(wb.conn, f'http://192.0.2.{n}:8080')
            wb.conn.commit()
        path = home / ('gui-progress.json' if gui else 'cli-progress.json')
        blocked, release = asyncio.Event(), asyncio.Event()
        calls, intervals, samples = [], [], []

        def client(proxy, config):
            async def answer(request):
                calls.append(proxy)
                if len(calls) == 2:
                    blocked.set()
                    await asyncio.wait_for(release.wait(), 3)
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        # Advance one reporting window while a request waits, independently
        # of machine speed. The final sleep is cancelled when the scan ends.
        async def tick(seconds):
            if seconds not in (.5, 2):
                return await asyncio.sleep(seconds)
            await asyncio.wait_for(blocked.wait(), 3)
            intervals.append(seconds)
            if sum(intervals) >= 2:
                release.set()
                await asyncio.Future()

        atomic = proxytool.atomic

        def record(target, text):
            if target == path and blocked.is_set() and not release.is_set():
                samples.append(json.loads(text))
            atomic(target, text)

        runtime = SimpleNamespace(**vars(asyncio))
        runtime.sleep = tick
        output = io.StringIO()
        with patch.object(proxytool, 'proxy_client', client), patch.object(proxytool, 'asyncio', runtime), \
                patch.object(proxytool, 'atomic', record), redirect_stdout(output), redirect_stderr(output):
            code = __main__.main(['scan', '--data', str(home), '--workers', '1', '--rate', '0',
                                  '--prefilter', '0', '--attempts', '1', '--url', 'https://fixture.invalid/',
                                  '--progress-file', str(path), '--stop-file', str(home / 'gui-stop')])
        self.assertEqual(code, 0, output.getvalue())
        self.assertEqual(len(calls), 2)
        return intervals, samples

    def test_only_gui_sees_changed_intermediate_counts_and_stalled_requests_do_not_rewrite(self):
        self.addCleanup(os.umask, os.umask(0o077))
        intervals, samples = self.run_scan(True)
        self.assertEqual(intervals, [.5] * 4)
        self.assertEqual([(item['checked'], item['requests']) for item in samples], [(1, 2)])
        self.assertEqual(self.run_scan(False), ([2], []))


class LiveStateTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.app, self.client = self.server.app, self.server.client
        self.live = self.app.live_state
        self.enterContext(patch.multiple(gui_live, ACTIVE_INTERVAL=.025, IDLE_INTERVAL=.05, HEARTBEAT=.2))

    def event(self, lines):
        fields = {}
        for line in lines:
            if line.startswith(':'):
                continue
            if line:
                key, value = line.split(': ', 1)
                fields[key] = value
            elif fields:
                self.assertEqual(fields['event'], 'state')
                self.assertNotIn(self.app.token, fields['data'])
                return fields['id'], json.loads(fields['data'])
        self.fail('unexpected end of stream')

    def test_authentication_headers_and_full_first_frame_match_the_polling_api(self):
        self.assertEqual(self.client.get(ROUTE, headers={'X-Workbench-Token':''}).status_code, 403)
        self.assertEqual(self.client.get(ROUTE, headers={'Origin':'https://other.invalid'}).status_code, 403)
        origin = str(self.client.base_url).rstrip('/')
        headers = {'Origin':origin, 'Sec-Fetch-Site':'same-origin', 'Sec-Fetch-Mode':'same-origin',
                   'Sec-Fetch-Dest':'empty', 'X-Workbench-Request':'gui'}
        session = self.client.post('/api/session', headers=headers).json()['session']
        request = self.client.build_request('GET', ROUTE, headers={**headers, 'X-Workbench-Session':session})
        del request.headers['X-Workbench-Token']
        with closing(self.client.send(request, stream=True)) as response:
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.headers['Content-Type'].startswith('text/event-stream'))
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
            tag, data = self.event(response.iter_lines())
            reference = self.client.get('/api/state')
            self.assertEqual(data, reference.json())
            self.assertEqual('"' + tag + '"', reference.headers['ETag'])
            self.assertNotIn(session, json.dumps(data))

    def test_tabs_share_snapshot_progress_and_gateway_counts_without_idle_reads(self):
        pool = SimpleNamespace(lock=threading.Lock(), stats={'connections':0}, active={}, generation=None)
        pool.snapshot = lambda top: dict(pool.stats, available=2)
        gateway = SimpleNamespace(pool=pool)
        self.app.gateway = SimpleNamespace(server=SimpleNamespace(gateway=gateway), gateway=gateway, port=8899)
        read = self.enterContext(patch.object(self.app, 'state', wraps=self.app.state))
        with self.client.stream('GET', ROUTE) as one, self.client.stream('GET', ROUTE) as two:
            a, b = one.iter_lines(), two.iter_lines()
            self.assertEqual(self.event(a), self.event(b))
            self.assertEqual(next(a), ': keepalive')
            self.assertEqual(read.call_count, 1)
            with pool.lock:
                pool.stats['connections'] = 1
            first = self.event(a)
            self.assertEqual(first, self.event(b))
            self.assertEqual(first[1]['gateway']['connections'], 1)
            self.assertEqual(read.call_count, 2)
            self.app.progress_path.write_text(json.dumps({'checked':42}), encoding='utf-8')
            first = self.event(a)
            self.assertEqual(first, self.event(b))
            self.assertEqual(first[1]['progress']['checked'], 42)
            self.assertEqual(read.call_count, 3)
        deadline = time.monotonic() + 2
        while self.live._readers and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertEqual(self.live._readers, 0)
        self.assertIsNone(self.live._latest)
        self.app.progress_path.write_text(json.dumps({'checked':89}), encoding='utf-8')
        time.sleep(.12)
        self.assertEqual(read.call_count, 3)
        with self.client.stream('GET', ROUTE) as again:
            _, snapshot = self.event(again.iter_lines())
            self.assertEqual(snapshot['progress']['checked'], 89)

    def test_saturated_streams_allow_polling_and_close_without_waiting_for_heartbeat(self):
        with patch.object(gui_live, 'MAX_STREAMS', 1), self.client.stream('GET', ROUTE) as response:
            events = response.iter_lines()
            self.event(events)
            self.assertEqual(self.client.get(ROUTE).status_code, 503)
            self.assertEqual(self.client.get('/api/state').status_code, 200)
            self.live.close()
            self.assertFalse(any(line.startswith('event:') for line in events))
            self.assertEqual(self.client.get(ROUTE).status_code, 503)


@unittest.skipUnless(shutil.which('node'), 'node is required')
class LiveBrowserTests(unittest.TestCase):
    def js(self, scenario):
        ws.node_ok("""
const assert = require('node:assert/strict');
const listeners = {}, timers = new Map(), requests = [], painted = [];
const document = {hidden:false, addEventListener(name,fn){listeners[name]=fn;},querySelector(){return null;}};
const window = document, $ = () => null;
const setTimeout = (fn, delay) => { timers.set(fn,delay); return fn; };
const clearTimeout = fn => timers.delete(fn);
const tick = () => new Promise(resolve => setImmediate(resolve));
const UNCHANGED = Symbol();
let state = {}, polling = false;
function renderState(value) { state=value; painted.push(value.checked); }
let api = async path => {requests.push(path);return UNCHANGED;};
const frame = n => 'event: state\\nid: ' + String(n).padStart(24,'0') +
  '\\ndata: ' + JSON.stringify({checked:n, label:'Сканирование'}) + '\\n\\n';
let guiFetch;
""" + ws.js_slice('let stateTag = null;', 'const selectedProxies') + """
(async()=>{""" + scenario + """
})().catch(err=>{console.error(err);process.exitCode=1;});
""")

    def test_utf8_split_multiple_frames_and_a_late_poll(self):
        self.js("""
let finish;
api = () => new Promise(resolve => finish=resolve);
const pending = poll();
guiFetch = async (path,options) => {
  assert.equal(path,'/api/state/stream');
  assert.equal(options.headers.Accept,'text/event-stream');
  const bytes = new TextEncoder().encode(frame(1)+': keepalive\\n\\n'+frame(2));
  return new Response(new ReadableStream({start(c){
    for (const byte of bytes) c.enqueue(Uint8Array.of(byte));
    c.close();
  }}), {headers:{'Content-Type':'text/event-stream'}});
};
await readStateStream(new AbortController(),receiveState);
finish({value:{checked:0},etag:'obsolete'});
await pending;
assert.deepEqual(painted,[1,2]);
assert.equal(state.label,'Сканирование');
assert.equal(timers.size,0);
""")

    def test_a_file_that_was_put_aside_is_told_once(self):
        self.js("""
const told = [];
globalThis.t = (key, values) => key + ' ' + values.names;
globalThis.toast = (text, error) => told.push([text, error]);
receiveState({checked:1});
receiveState({checked:2, damaged_files:['gui-settings.json','proxies.sqlite3']});
receiveState({checked:3, damaged_files:['gui-settings.json','proxies.sqlite3']});
assert.deepEqual(told, [['toast.damagedFiles gui-settings.json, proxies.sqlite3', true]]);
assert.deepEqual(painted, [1,2,3]);
""")

    def test_disconnect_polls_then_reconnects_and_hidden_tabs_unsubscribe(self):
        self.js("""
let attempts = 0, last;
guiFetch = async (path,{signal}) => {
  if (!attempts++) return new Response(null,{status:503});
  last = signal;
  return new Response(new ReadableStream({start(c) {
    c.enqueue(new TextEncoder().encode(frame(attempts)));
    signal.addEventListener('abort',()=>c.close());
  }}), {headers:{'Content-Type':'text/event-stream'}});
};
startStateUpdates();
assert.equal(listeners.input,noticeTyping);
await tick();
assert.deepEqual(requests,['/api/state']);
assert.equal(timers.size,1);
const [retry] = timers.keys(); timers.delete(retry);
Date.now = () => 1e15;
retry(); await tick();
assert.deepEqual(painted,[2]);
document.hidden=true; listeners.visibilitychange(); await tick();
assert.ok(last.aborted);
assert.equal(timers.size,0);
document.hidden=false; listeners.visibilitychange(); await tick();
assert.deepEqual(painted,[2,3]);
listeners.pagehide(); await tick();
assert.ok(last.aborted);
assert.equal(timers.size,0);
assert.deepEqual(requests,['/api/state']);
""")

    def test_a_page_from_before_a_restart_opens_itself_anew_once(self):
        self.js("""
const kept = new Map();
let reloads = 0, now = 1e12, dialog = null;
Date.now = () => now;
globalThis.sessionStorage = {getItem: key => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value)};
globalThis.location = {reload() { reloads++; }};
globalThis.collectPollFailed = () => {};
document.querySelector = path => path === 'dialog[open]' ? dialog : null;
const fails = code => { api = async () => { throw Object.assign(new Error(code), {code}); }; };
fails(undefined); await poll();                         // It is still being replaced.
assert.equal(reloads, 0);
fails('session_required');
dialog = {}; await poll();                              // Somebody reads a question or a QR code.
assert.equal(reloads, 0);
dialog = null;
const typed = (matches, isTrusted = true) => noticeTyping({isTrusted, target: {matches: () => matches}});
typed(true); now += 599000; await poll();               // Somebody is writing.
assert.equal(reloads, 0);
now += 2000; typed(false); typed(true, false); await poll();
assert.equal(reloads, 1);
now += 30000; await poll();                             // A reload did not help: no endless circle.
assert.equal(reloads, 1);
now += 31000; await poll();
assert.equal(reloads, 2);
globalThis.sessionStorage = {getItem() { throw new Error('no storage'); }};
now += 61000; await poll();
assert.equal(reloads, 2);
""")

    def test_without_stream_support_fallback_backs_off_while_idle(self):
        self.js("""
globalThis.ReadableStream = undefined;
startStateUpdates();
await tick();
const [retry] = timers.keys();
assert.ok(timers.get(retry)>2000);
timers.delete(retry);
state.running=true;
retry(); await tick();
assert.deepEqual(requests,['/api/state','/api/state']);
assert.deepEqual([...timers.values()],[2000]);
listeners.pagehide();
assert.equal(timers.size,0);
""")
