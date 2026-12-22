"""A phone check that opens on a spare port and reports through any working one."""
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler
from ipaddress import IPv4Network
import json
import os
from pathlib import Path
import shutil
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import vpn_reach as reach, vpn_reach_page, vpn_reach_receipts, vpn_share
from proxy_workbench.vpn_exits import VpnError
from tests import test_invite_flow135 as invitations, test_reach_variants169 as variants, web_support


PORTS = (8443, 8444, 8445)
PHONE = '10.20.30.40'
INTEGRATED = hasattr(vpn_share.DeviceShare, 'check_ports')
DESKTOP = INTEGRATED and 'portLinks' in web_support.APP_JS.with_name('reachability.js').read_text(encoding='utf-8')


class Ledger(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.ledger = reach.Reach(lambda: self.now, lambda: self.now)

    def denied(self, call, *args, **kwargs):
        with self.assertRaisesRegex(VpnError, '^denied$'):
            call(*args, **kwargs)

    def begin(self, port, **options):
        self.link = self.ledger.issue(ports=PORTS, **options)
        return self.ledger.begin(self.link['ticket'], peer=PHONE, variants=True, port=port)

    def test_spare_entry_needs_a_proof_from_the_main_port(self):
        challenge = self.begin(8444)
        self.denied(self.ledger.proof, self.link['id'], 8444, PHONE)
        last = self.ledger.proof(self.link['id'], 8445, PHONE)
        self.denied(self.ledger.finish, challenge, peer=PHONE, proofs=[last, None], port=8444)
        self.denied(self.ledger.finish, challenge, peer=PHONE, proofs=[None, last], port=9999)
        self.now = .125
        self.ledger.finish(challenge, peer=PHONE, proofs=[None, last], recover=True, port=8444)
        status = self.ledger.status(desktop=True, history=True)
        self.assertEqual(status['state'], 'partial')
        self.assertEqual(status['entries'], [dict(port=8443, state='failed', request_received=False),
                                             dict(port=8444, state='confirmed'), dict(port=8445, state='confirmed')])
        self.assertEqual(status['session']['attempts'],
                         [dict(rtt_ms=125, results=['no_request', 'confirmed', 'confirmed'])])
        # The saved receipt keeps its format: the same projection, in link order.
        ports = [dict(port=8443, confirmed=0, no_return=0, no_request=1),
                 *(dict(port=p, confirmed=1, no_return=0, no_request=0) for p in PORTS[1:])]
        history = dict(family=4, state='partial', started=1, reports=1, missing=0, ports=ports,
                       attempts=status['session']['attempts'])
        self.assertEqual(vpn_reach_receipts._history_digest(status),
                         hashlib.sha256(json.dumps(history, separators=(',', ':')).encode()).hexdigest())

    def test_the_main_port_stays_the_default_without_a_port(self):
        self.link = self.ledger.issue(ports=PORTS)
        challenge = self.ledger.begin(self.link['ticket'], peer=PHONE, variants=True)
        self.denied(self.ledger.proof, self.link['id'], 8443, PHONE)
        proofs = [self.ledger.proof(self.link['id'], port, PHONE) for port in PORTS[1:]]
        self.ledger.finish(challenge, peer=PHONE, proofs=proofs)
        self.assertEqual(self.ledger.status()['state'], 'confirmed')

    def test_a_report_through_another_port_keeps_its_listeners_until_the_receipt(self):
        for answered, needed in ((8443, False), (8445, True)):
            challenge = self.begin(8443)
            proofs = [self.ledger.proof(self.link['id'], port, PHONE) for port in PORTS[1:]]
            self.assertFalse(self.ledger.fallback_in_use())
            body = dict(challenge=challenge, peer=PHONE, proofs=proofs)
            self.ledger.finish(**body, recover=True, port=answered)
            self.assertIs(self.ledger.fallback_in_use(), needed)
            self.assertEqual(self.ledger.status()['state'], 'confirmed')
            # A lost reply is repeated through the last port.
            self.ledger.finish(**body, recover=True, port=8445)
            self.assertTrue(self.ledger.fallback_in_use())
            self.ledger.received(**body)
            self.assertFalse(self.ledger.fallback_in_use())

    def test_a_series_that_returned_to_the_main_port_keeps_the_spare_page_reachable(self):
        challenge = self.begin(8444)
        turn = self.ledger.finish(challenge, peer=PHONE, proofs=[None, None], next_round=True, port=8443)
        body = dict(challenge=turn['challenge'], peer=PHONE, proofs=[None, None])
        self.ledger.finish(**body, recover=True, port=8443)
        self.assertTrue(self.ledger.fallback_in_use())
        self.now = 20
        self.assertFalse(self.ledger.fallback_in_use())
        self.assertEqual(self.ledger.status()['state'], 'partial')

    def test_next_round_through_a_spare_port_checks_the_lost_one_again(self):
        challenge = self.begin(8443)
        proofs = [self.ledger.proof(self.link['id'], port, PHONE) for port in PORTS[1:]]
        turn = self.ledger.finish(challenge, peer=PHONE, proofs=proofs, next_round=True, port=8445)
        self.denied(self.ledger.proof, turn['id'], 8445, PHONE)
        spare = self.ledger.proof(turn['id'], 8444, PHONE)
        self.ledger.proof(turn['id'], 8443, PHONE)
        self.ledger.finish(turn['challenge'], peer=PHONE, proofs=[None, spare], port=8445)
        attempts = self.ledger.status(desktop=True, history=True)['session']['attempts']
        self.assertEqual([row['results'] for row in attempts],
                         [['confirmed'] * 3, ['no_return', 'confirmed', 'confirmed']])

    def test_reload_scope_starts_with_the_port_that_answered(self):
        challenge = self.begin(8444)
        digest = '1' * 64
        key = hashlib.sha256(b'pwb-reach-v1\0reload-auth\0' + challenge.encode()).digest()

        def tag(*ports):
            scope = f'{self.link["id"]}:{",".join(map(str, ports))}:{digest}'
            return hmac.digest(key, scope.encode(), 'sha256').hex()

        self.denied(self.ledger.resume, digest, tag(*PORTS), peer=PHONE)
        reply = self.ledger.resume(digest, tag(8444, 8443, 8445), peer=PHONE)
        self.assertEqual((reply['remaining_ms'], reply['committed']), (12000, False))


class Networks(unittest.TestCase):
    def test_only_a_short_explicit_canonical_list(self):
        self.assertEqual(reach.client_networks(None), ())
        self.assertEqual(reach.client_networks(''), ())
        for value in ('10.0.0.0/8', '10.20.0.0/16,100.64.0.0/10', '192.168.0.0/16,172.16.0.0/12', '8.8.0.0/16'):
            self.assertEqual(','.join(map(str, reach.client_networks(value))), value)
        for value in ('0.0.0.0/0', '10.0.0.1/8', '10.0.0.0/7', '10.20.0.0/16, 100.64.0.0/10',
                      '10.0.0.0/8,10.1.0.0/16', '8.0.0.0/8', '224.0.0.0/16', '240.0.0.0/16', '127.0.0.0/8',
                      '169.254.0.0/16', 'fd00::/8',
                      'phone.invalid', '10.0.0.0', ',', '10.0.0.0/255.0.0.0', 8,
                      ','.join(f'10.{i}.0.0/16' for i in range(9))):
            with self.subTest(value=value), self.assertRaisesRegex(VpnError, '^invalid_share_settings$'):
                reach.client_networks(value)

    def test_consent_repeats_the_exact_list(self):
        configured = reach.client_networks('10.20.0.0/16,100.64.0.0/10')
        shown = ['10.20.0.0/16', '100.64.0.0/10']
        self.assertIs(reach.approved_networks(configured, shown), configured)
        for confirmed in (True, None, [], shown[:1], shown[::-1], [*shown, '10.0.0.0/8'], tuple(shown),
                          ','.join(shown)):
            with self.assertRaisesRegex(VpnError, '^confirmation_required$'):
                reach.approved_networks(configured, confirmed)
        with self.assertRaises(VpnError):
            reach.approved_networks((), [])

    def test_networks_live_with_one_link_and_one_phone(self):
        now = 0
        ledger = reach.Reach(lambda: now, lambda: now)
        networks = (IPv4Network('10.20.0.0/16'),)
        self.assertFalse(ledger.admits(PHONE))
        ledger.issue(ports=PORTS)
        self.assertFalse(ledger.admits(PHONE))
        for end in ('expire', 'revoke', 'issue', 'clear', 'received', 'bad clock'):
            now = 0
            ledger.clear()
            link = ledger.issue(ports=PORTS, networks=networks)
            self.assertTrue(ledger.admits(PHONE))
            for other in ('10.21.0.1', '192.168.1.2', '::1', '', None, 'phone'):
                self.assertFalse(ledger.admits(other))
            challenge = ledger.begin(link['ticket'], peer=PHONE, variants=True, port=8444)
            self.assertTrue(ledger.admits(PHONE))
            self.assertFalse(ledger.admits('10.20.30.41'))
            if end == 'expire':
                now = 21
            elif end == 'revoke':
                ledger.revoke(link['id'])
            elif end == 'received':
                ledger.finish(challenge, peer=PHONE, proofs=[None, None], recover=True, port=8444)
                self.assertTrue(ledger.admits(PHONE))
                self.assertFalse(ledger.admits('10.20.30.41'))
                self.assertNotIn(PHONE, repr(vars(ledger)))
                ledger.received(challenge, peer=PHONE, proofs=[None, None])
            elif end == 'bad clock':
                now = float('nan')
            else:
                getattr(ledger, end)()
            self.assertFalse(ledger.admits(PHONE), end)


class Handler(reach.CheckRoutes, BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if not self.check_request():
            self._send_check(403)

    do_POST = do_PUT = do_OPTIONS = do_GET


class Desk:
    """The contract an owner of listeners gives to CheckRoutes. Loopback TLS only."""

    def __init__(self, folder):
        self.settings = invitations.LoopbackSettings(folder)
        with socket.socket() as a, socket.socket() as b:
            for sock in (a, b):
                sock.bind((self.settings.host, 0))
            self.settings.check_ports = tuple(sock.getsockname()[1] for sock in (a, b))
        self.ports = (self.settings.port, *self.settings.check_ports)
        self.check_host = self.settings.host
        self.check_lock = threading.RLock()
        self.reach = reach.Reach()
        self.seen = []
        self.servers = {}
        handler = type('DeskHandler', (Handler,), dict(desk=self))
        for port in self.ports:
            extra = {} if port == self.ports[0] else dict(check_port=port)
            server = vpn_share._Server(self.settings, handler, **extra)
            threading.Thread(target=server.serve_forever, kwargs=dict(poll_interval=.02), daemon=True).start()
            self.servers[port] = server

    def check_ports(self, server, peer):
        return self.ports if self.servers.get(server.server_port) is server else ()

    def check_exchange(self, server, path, body, peer):
        with self.check_lock:
            self.seen.append((server.server_port, path))
            return reach.dispatch(self.reach, path, body, port=server.server_port, peer=peer)

    def stop(self, port):
        server = self.servers.pop(port, None)
        if server:
            server.shutdown()
            server.server_close()

    def close(self):
        for port in tuple(self.servers):
            self.stop(port)

    def issue(self):
        self.link = self.reach.issue(ports=self.ports)
        return reach.links(self.check_host, self.ports, self.link['ticket'])


class Listeners(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = Desk(folder)
        self.addCleanup(self.desk.close)
        self.main, self.spare, self.last = self.desk.ports
        self.client = self.enterContext(httpx.Client(verify=self.desk.settings.client, trust_env=False, timeout=5))

    def origin(self, port):
        return f'https://127.0.0.1:{port}'

    def send(self, step, body, *, page, port, expected=200, method='POST', **headers):
        headers = {'Origin': self.origin(page)} | {k.replace('_', '-'): v for k, v in headers.items()}
        reply = self.client.request(method, f'{self.origin(port)}/check/{step}', headers=headers, json=body)
        self.assertEqual(reply.status_code, expected)
        self.assertEqual(reply.headers['cache-control'], 'no-store')
        readable = self.origin(page) if page != port and expected != 403 else None
        self.assertEqual(reply.headers.get('Access-Control-Allow-Origin'), readable)
        if expected != 200:
            self.assertFalse(reply.content)
            return None
        return reply.json()

    def test_links_name_every_port_in_order_and_open_the_same_page(self):
        links = self.desk.issue()
        ticket = self.desk.link['ticket']
        order = list(map(str, self.desk.ports))
        self.assertEqual(links, [dict(port=p, url='.'.join([f'{self.origin(p)}/check#{ticket}', *order]))
                                 for p in self.desk.ports])
        self.desk.stop(self.main)
        with self.assertRaises(httpx.ConnectError):
            self.client.get(links[0]['url'])
        page = self.client.get(links[1]['url'], headers={'Sec-Fetch-Site': 'none', 'Sec-Fetch-Mode': 'navigate'})
        self.assertEqual(page.status_code, 200)
        self.assertNotIn(ticket, page.text)
        self.assertIn(f'data-ports="{self.main},{self.last}" data-order="{",".join(order)}"', page.text)
        policy = page.headers['content-security-policy']
        for port in self.desk.ports:
            for step in ('begin', 'proof', 'finish', 'received'):
                self.assertEqual(f'{self.origin(port)}/check/{step}' in policy, port != self.spare)
                self.assertEqual(f'{self.origin(port)}/check/{step}' in page.text, port != self.spare)
        for path, content in (('/check.js', vpn_reach_page.script()), ('/check.css', vpn_reach_page.stylesheet())):
            self.assertEqual(self.client.get(self.origin(self.spare) + path).content, content)
        for path in ('/', '/check?extra', '/check/', '/invite', '/sub/' + 'a' * 43, '/phone', '/api/state'):
            self.assertEqual(self.client.get(self.origin(self.spare) + path).status_code, 403)

    def test_a_single_check_keeps_one_port_and_no_fallback(self):
        desk = self.desk
        with patch.object(desk, 'ports', desk.ports[:1]):
            link = desk.reach.issue()
            page = self.client.get(self.origin(self.main) + '/check')
            self.assertIn('data-ports="" data-order=""', page.text)
            self.assertIn("connect-src 'self'; base-uri", page.headers['content-security-policy'])
            self.assertEqual(self.client.get(self.origin(self.spare) + '/check').status_code, 403)
            self.send('begin', dict(ticket=link['ticket']), page=self.main, port=self.spare, expected=403)
            turn = self.send('begin', dict(ticket=link['ticket']), page=self.main, port=self.main)
            self.send('finish', dict(turn, proofs=None), page=self.main, port=self.main, expected=404)
            self.assertEqual(self.send('finish', turn, page=self.main, port=self.main), dict(confirmed=True))
        self.assertEqual(desk.reach.status(desktop=True)['state'], 'confirmed')

    def test_result_arrives_after_the_entry_port_dies(self):
        self.desk.issue()
        body = dict(ticket=self.desk.link['ticket'], confirm_variants=True)
        turn = self.send('begin', body, page=self.main, port=self.main)
        proofs = [self.send('proof', dict(id=turn['id']), page=self.main, port=port)['proof']
                  for port in (self.spare, self.last)]
        self.desk.stop(self.main)
        report = dict(challenge=turn['challenge'], proofs=proofs)
        for _ in range(2):  # A lost reply is repeated without another check.
            self.assertEqual(self.send('finish', dict(report, recover=True), page=self.main, port=self.last),
                             dict(confirmed=True))
        self.send('received', report, page=self.main, port=self.last, method='PUT')
        self.send('received', report, page=self.main, port=self.spare, method='PUT', expected=404)
        status = self.desk.reach.status(desktop=True)
        self.assertEqual([row['state'] for row in status['entries']], ['confirmed'] * 3)

    def test_page_on_a_dead_main_port_starts_through_the_spare_one(self):
        self.desk.issue()
        body = dict(ticket=self.desk.link['ticket'], confirm_variants=True)
        turn = self.send('begin', body, page=self.main, port=self.spare)
        self.send('begin', body, page=self.main, port=self.last, expected=404)
        # The page's own port is probed from its own origin like any other.
        own = self.send('proof', dict(id=turn['id']), page=self.main, port=self.main)['proof']
        self.send('proof', dict(id=turn['id']), page=self.main, port=self.spare, expected=404)
        self.send('proof', dict(id=turn['id']), page=self.main, port=self.main, expected=404)
        self.send('finish', dict(challenge=turn['challenge'], proofs=[own, None], recover=True),
                  page=self.main, port=self.spare)
        status = self.desk.reach.status(desktop=True)
        self.assertEqual([row['state'] for row in status['entries']], ['confirmed', 'confirmed', 'failed'])

    def test_other_sites_and_unlisted_origins_reach_nothing(self):
        self.desk.issue()
        body = dict(ticket=self.desk.link['ticket'], confirm_variants=True)
        for headers in (dict(Origin='https://127.0.0.1:1'), dict(Origin='https://evil.invalid'), dict(Origin='null'),
                        dict(Sec_Fetch_Site='cross-site'), dict(Sec_Fetch_Mode='no-cors'), dict(Cookie='a=1'),
                        dict(Authorization='x'), dict(Host=f'127.0.0.1:{self.main}'), dict(Expect='100-continue'),
                        dict(Content_Type='text/plain')):
            with self.subTest(headers=headers):
                self.send('begin', body, page=self.main, port=self.spare, expected=403, **headers)
        # The page's own origin obeys the same rules on its own port.
        for headers, expected in ((dict(Sec_Fetch_Site='cross-site'), 403), (dict(Sec_Fetch_Site='same-site'), 403),
                                  (dict(Cookie='a=1'), 404), (dict(Authorization='x'), 404)):
            with self.subTest(own=headers):
                self.send('begin', body, page=self.spare, port=self.spare, expected=expected, **headers)
        reply = self.client.get(self.origin(self.spare) + '/check', headers={'Origin': self.origin(self.spare)})
        self.assertEqual((reply.status_code, reply.content), (403, b''))
        # Reload recovery never leaves the port that served the page.
        self.send('resume', dict(digest='1' * 64, tag='1' * 64), page=self.main, port=self.spare, expected=403)
        self.send('received', dict(challenge='', proofs=[]), page=self.main, port=self.spare, expected=403)
        self.send('begin', body, page=self.main, port=self.spare, method='PUT', expected=403)
        self.assertEqual(self.desk.seen, [])
        for change in (dict(url='https://evil.invalid'), dict(confirm_variants=False), dict(confirm_variants=1)):
            self.send('begin', dict(body, **change), page=self.main, port=self.spare, expected=404)
        self.assertNotIn('checking', self.desk.reach.status(desktop=True))
        report = dict(self.send('begin', body, page=self.main, port=self.spare), proofs=[None, None])
        del report['id']
        for change in (dict(next_round=False), dict(next_round=1), dict(recover=1), dict(recover=True, port=1)):
            self.send('finish', dict(report, **change), page=self.main, port=self.spare, expected=404)
        self.assertTrue(self.desk.reach.status(desktop=True)['checking'])

    def test_preflight_names_one_known_origin_and_one_method(self):
        def ask(step, method, page=self.main, port=self.spare, **change):
            headers = {'Origin': self.origin(page), 'Access-Control-Request-Method': method,
                       'Access-Control-Request-Headers': 'content-type'} | change
            return self.client.options(f'{self.origin(port)}/check/{step}', headers=headers)

        for step, method in (('begin', 'POST'), ('proof', 'POST'), ('finish', 'POST'), ('received', 'PUT')):
            reply = ask(step, method)
            self.assertEqual(reply.status_code, 204)
            self.assertEqual(reply.headers['Access-Control-Allow-Origin'], self.origin(self.main))
            self.assertEqual(reply.headers['Access-Control-Allow-Methods'], method)
            self.assertNotIn('Access-Control-Allow-Credentials', reply.headers)
            self.assertEqual(ask(step, 'DELETE').status_code, 403)
        for refused in (ask('resume', 'POST'), ask('begin', 'POST', page=1), ask('begin', 'POST', page=self.spare),
                        ask('begin', 'POST', Cookie='a=1'),
                        ask('begin', 'POST', **{'Access-Control-Request-Headers': 'authorization'})):
            self.assertEqual(refused.status_code, 403)
            self.assertNotIn('Access-Control-Allow-Origin', refused.headers)

    def test_a_link_tapped_in_a_message_opens_or_explains_on_the_spare_port(self):
        headers = {'Sec-Fetch-Site': 'cross-site', 'Sec-Fetch-Mode': 'navigate', 'Sec-Fetch-Dest': 'document'}
        url = self.origin(self.spare) + '/check'
        self.assertEqual(self.client.get(url, headers=headers | {'Sec-Fetch-User': '?1'}).status_code, 200)
        reply = self.client.get(url, headers=headers)
        self.assertEqual((reply.status_code, reply.text), (403, vpn_reach_page.RETRY))
        for change in ({'Cookie': 'a=1'}, {'Sec-Fetch-Dest': 'iframe'}, {'Sec-Fetch-User': '?0'}, {'Origin': 'null'}):
            reply = self.client.get(url, headers=headers | change)
            self.assertEqual((reply.status_code, reply.content), (403, b''))
        self.assertEqual(self.client.get(url + '.js', headers=headers | {'Sec-Fetch-User': '?1'}).status_code, 403)


HARNESS = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const ticket = 'x_-' + 'A'.repeat(40);
const key = letter => letter.repeat(43);
const id = 'a'.repeat(32), nextId = 'b'.repeat(32);
const settle = async () => { for (let i = 0; i < 40; i++) await new Promise(r => setImmediate(r)); };
function phone({own = 8443, order = [8443, 8444, 8445], hash = '#' + ticket, legacy = false, rounds = 1, reply}) {
  const elements = {}, calls = [], timers = new Map();
  let clock = 1000, serial = 0;
  const element = () => ({events:{}, dataset:{}, addEventListener(name, fn) { this.events[name] = fn; },
    append() {}, replaceChildren(...rows) { this.rows = rows; }});
  for (const name of ['check','status','language','intro','title','scope','delivery','results','series','rounds',
                      'roundLabel'])
    elements[name] = element();
  elements.scope.dataset = {ports:order.filter(p => p !== own).join(), order:legacy ? '' : order.join()};
  const window = element();
  const document = Object.assign(element(), {hidden:false, documentElement:{}, getElementById:name => elements[name],
                                             createElement:() => ({})});
  const location = {hash, origin:'https://10.0.0.5:' + own, port:String(own), protocol:'https:', pathname:'/check',
                    search:''};
  const context = {URL, AbortController, TypeError, window, document, location, Date:{now:() => clock},
    navigator:{language:'en', userActivation:{isActive:true}}, history:{replaceState() { location.hash = ''; }},
    setTimeout(fn, delay) { timers.set(++serial, {fn, at:clock + delay}); return serial; },
    clearTimeout(handle) { timers.delete(handle); },
    fetch(url, request) {
      const port = Number(url.port), step = url.pathname.replace('/check/', ''), body = JSON.parse(request.body);
      const call = {port, step, body, at:clock, signal:request.signal};
      calls.push(call);
      return new Promise((resolve, reject) => {
        request.signal.addEventListener('abort', () => reject(Object.assign(new Error(), {name:'AbortError'})));
        const answer = (value, status = 200) =>
          resolve({status, redirected:false, url:url.href, json:async () => value});
        const result = reply(call, answer, calls);
        if (result === 'dead') reject(new TypeError('failed'));
        else if (result === 'refused') answer(null, 404);
        else if (result !== 'silent') answer(result);
      });
    }};
  vm.runInNewContext(script, context);
  document.events.DOMContentLoaded();
  elements.rounds.value = String(rounds);
  return {calls, elements, timers, document,
    status:() => elements.status.textContent,
    rows:() => (elements.results.rows ?? []).map(row => row.textContent),
    log:() => calls.map(({port, step}) => step + '@' + port),
    async tap() { elements.check.events.click({isTrusted:true}); await settle(); },
    async advance(ms) {
      const end = clock + ms;
      for (;;) {
        const due = [...timers].filter(([, job]) => job.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
        if (!due) break;
        timers.delete(due[0]);
        clock = Math.max(clock, due[1].at);
        due[1].fn();
        await settle();
      }
      clock = end;
    }};
}
// A server that accepts each step once, from any port that is alive.
function server(alive) {
  let challenge = null, turn = 0;
  return ({port, step, body}) => {
    if (!alive(port, step)) return 'dead';
    if (step === 'begin') {
      if (challenge) return 'refused';
      challenge = key('C');
      return {challenge, id};
    }
    if (step === 'proof') return {proof:key(String(port % 10))};
    if (step === 'received') return {received:true};
    if (body.challenge !== challenge) return 'refused';
    if (!body.next_round) return {confirmed:true};
    challenge = key(String.fromCharCode(68 + turn++));
    return {challenge, id:nextId};
  };
}
"""


@unittest.skipUnless(shutil.which('node'), 'node required for browser logic')
class Page(unittest.TestCase):
    def check_js(self, checks):
        web_support.node_ok('const script=' + json.dumps(vpn_reach_page.script().decode()) + ';\n' + HARNESS +
                            '\n(async()=>{\n' + checks + '\n})().catch(e=>{console.error(e);process.exitCode=1;});')

    def test_spare_page_probes_the_dead_main_port_and_still_reports(self):
        self.check_js(r"""
        const p = phone({own:8444, hash:'#' + ticket + '.8443.8444.8445', reply:server(port => port !== 8443)});
        assert.match(p.elements.scope.textContent, /8443, 8444, 8445\. The main port is 8443\..*spare port 8444\./);
        assert.equal(p.calls.length, 0);
        await p.tap();
        assert.deepEqual(p.log(), ['begin@8444', 'proof@8443', 'proof@8445', 'finish@8444', 'received@8444']);
        assert.deepEqual(p.calls[3].body, {challenge:key('C'), proofs:[null, key('5')], recover:true});
        assert.equal(p.status(), 'HTTPS works through a spare port. The main port could not be confirmed.');
        assert.deepEqual(p.rows().map(row => /No confirmation/.test(row)), [true, false, false]);
        assert.match(p.rows()[0], /8443/);
        assert.equal(p.timers.size, 0);
        """)

    def test_begin_moves_at_once_from_a_dead_port_and_after_a_second_from_a_silent_one(self):
        self.check_js(r"""
        const dead = phone({reply:server(port => port !== 8443)});
        await dead.tap();
        assert.deepEqual(dead.log(), ['begin@8443', 'begin@8444', 'proof@8443', 'proof@8445',
                                      'finish@8444', 'received@8444']);
        assert.equal(dead.calls[1].at, dead.calls[0].at);
        assert.deepEqual(dead.calls[4].body.proofs, [null, key('5')]);

        const live = server(() => true);
        const silent = phone({reply:call => call.port === 8443 ? 'silent' : live(call)});
        await silent.tap();
        await silent.advance(999);
        assert.deepEqual(silent.log(), ['begin@8443']);
        await silent.advance(1);
        assert.deepEqual(silent.log().slice(0, 4), ['begin@8443', 'begin@8444', 'proof@8443', 'proof@8445']);
        // The answered step gives up its silent request, the live check goes on.
        assert.deepEqual(silent.calls.slice(0, 3).map(call => call.signal.aborted), [true, true, false]);
        await silent.advance(5000);
        assert.deepEqual(silent.log().slice(4), ['finish@8444', 'received@8444']);
        assert.deepEqual(silent.calls.filter(call => call.port === 8443 && !call.signal.aborted), []);
        assert.match(silent.rows()[0], /No reply within 5 seconds/);

        // The slow port did spend the ticket. Another port refuses it, and the
        // page keeps waiting for the only valid reply.
        let release;
        const slow = phone({reply:(call, answer) => {
          if (call.step !== 'begin' || call.port !== 8443) return server(() => true)(call) &&
            (call.step === 'begin' ? 'refused' : call.step === 'proof' ? {proof:key('P')} :
              call.step === 'finish' ? {confirmed:true} : {received:true});
          release = () => answer({challenge:key('C'), id});
          return 'silent';
        }});
        await slow.tap();
        await slow.advance(1500);
        assert.deepEqual(slow.log(), ['begin@8443', 'begin@8444']);
        release();
        await settle();
        assert.deepEqual(slow.log().slice(2), ['proof@8444', 'proof@8445', 'finish@8443', 'received@8443']);
        assert.equal(slow.status(), 'Two-way HTTPS access confirmed.');
        """)

    def test_report_leaves_through_a_proven_port_when_the_entry_dies(self):
        self.check_js(r"""
        const p = phone({reply:server((port, step) =>
          port === 8443 ? step === 'begin' : port === 8445 || step !== 'proof')});
        await p.tap();
        assert.deepEqual(p.log(), ['begin@8443', 'proof@8444', 'proof@8445',
                                   'finish@8443', 'finish@8445', 'received@8445']);
        assert.deepEqual(p.calls[3].body, p.calls[4].body);
        assert.equal(p.status(), 'The main port responded. Some additional ports could not be confirmed.');

        const live = server(() => true);
        const stalled = phone({reply:call => call.port === 8443 && call.step === 'finish' ? 'silent' : live(call)});
        await stalled.tap();
        assert.equal(stalled.calls.at(-1).step, 'finish');
        await stalled.advance(1000);
        assert.deepEqual(stalled.log().slice(3), ['finish@8443', 'finish@8444', 'received@8444']);
        assert.equal(stalled.status(), 'Two-way HTTPS access confirmed.');
        """)

    def test_refusal_is_final_and_a_retry_repeats_the_same_report_on_every_port(self):
        self.check_js(r"""
        const live = server(() => true);
        const refused = phone({reply:call => call.step === 'finish' ? 'refused' : live(call)});
        await refused.tap();
        await refused.advance(3000);
        assert.deepEqual(refused.log().slice(3), ['finish@8443']);
        assert.match(refused.status(), /delivery is unknown/);
        assert.equal(refused.elements.check.disabled, true);

        let up = false;
        const again = server((port, step) => step === 'finish' || step === 'received' ? up && port === 8445 :
          port !== 8445 || step !== 'proof');
        const p = phone({reply:again});
        await p.tap();
        assert.deepEqual(p.log().slice(3), ['finish@8443', 'finish@8444']);
        assert.equal(p.elements.check.textContent, 'Send report again');
        up = true;
        await p.tap();
        assert.deepEqual(p.log().slice(5), ['finish@8443', 'finish@8444', 'finish@8445', 'received@8445']);
        for (const {step, body} of p.calls.slice(3, -1))
          assert.deepEqual({step, body}, {step:'finish', body:p.calls[3].body});
        assert.equal(p.status(), 'The main port responded. Some additional ports could not be confirmed.');
        """)

    def test_series_continues_on_another_port_and_checks_the_lost_one(self):
        self.check_js(r"""
        const p = phone({rounds:2, reply:server((port, step) => port !== 8443 || step === 'begin')});
        await p.tap();
        assert.deepEqual(p.log(), ['begin@8443', 'proof@8444', 'proof@8445', 'finish@8443', 'finish@8444',
                                   'proof@8443', 'proof@8445', 'finish@8444', 'received@8444']);
        assert.deepEqual([p.calls[4].body.next_round, p.calls[5].body.id], [true, nextId]);
        assert.deepEqual(p.calls[7].body, {challenge:key('D'), proofs:[null, key('5')], recover:true});
        assert.match(p.status(), /spare port/);
        """)

    def test_a_link_for_other_ports_or_a_broken_list_never_starts(self):
        self.check_js(r"""
        for (const setup of [{hash:'#' + ticket + '.8443.8444'}, {hash:'#' + ticket + '.8444.8443.8445'},
            {hash:'#' + ticket + '.'}, {hash:'#' + ticket + '.8443.8444.8445.8446'}, {hash:'#.8443.8444.8445'},
            {hash:'#' + ticket + '.8443.8444.8445', legacy:true}, {own:9000}, {order:[8443, 8444, 8444]},
            {order:[8443, 80]}, {hash:'#' + ticket + '.8443', order:[8443]}]) {
          const p = phone({...setup, reply:() => 'dead'});
          await p.tap();
          assert.equal(p.elements.check.disabled, true, JSON.stringify(setup));
          assert.match(p.status(), /complete one-time link/);
          assert.deepEqual(p.calls, []);
        }
        """)

    def test_a_page_from_an_older_listener_sends_only_proofs_elsewhere(self):
        self.check_js(r"""
        const p = phone({legacy:true, reply:server((port, step) => step !== 'finish')});
        await p.tap();
        assert.deepEqual(p.log(), ['begin@8443', 'proof@8444', 'proof@8445', 'finish@8443']);
        await p.tap();
        assert.deepEqual(p.log().slice(4), ['finish@8443']);
        assert.equal(p.elements.check.textContent, 'Send report again');
        """)

    def test_leaving_the_page_stops_every_pending_port(self):
        self.check_js(r"""
        const p = phone({reply:() => 'silent'});
        await p.tap();
        await p.advance(1000);
        assert.deepEqual(p.log(), ['begin@8443', 'begin@8444']);
        await p.advance(11000);
        assert.deepEqual(p.log(), ['begin@8443', 'begin@8444', 'begin@8445']);
        assert.ok(p.calls.every(call => call.signal.aborted));
        assert.equal(p.elements.check.disabled, true);
        assert.equal(p.timers.size, 0);
        """)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
class Browser(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import expect, sync_playwright

        self.expect = expect
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = Desk(folder)
        self.addCleanup(self.desk.close)
        self.main, self.spare, self.last = self.desk.ports
        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.desk.settings.pin])
        self.addCleanup(chrome.close)
        mobile = chrome.new_context(locale='en-US', is_mobile=True, has_touch=True, service_workers='block',
                                    viewport=dict(width=390, height=844))
        self.addCleanup(mobile.close)
        self.phone = mobile.new_page()
        self.phone.set_default_timeout(9000)
        self.button, self.rows = self.phone.locator('#check'), self.phone.locator('#results li')

    def test_dead_main_port_opens_from_the_second_link(self):
        links = self.desk.issue()
        self.desk.stop(self.main)
        # Chrome replaces a failed page later. Keep that apart from the real tab.
        failed = self.phone.context.new_page()
        with self.assertRaisesRegex(Exception, 'ERR_CONNECTION_REFUSED'):
            failed.goto(links[0]['url'])
        self.phone.goto(links[1]['url'])
        self.assertEqual(self.phone.url, f'https://127.0.0.1:{self.spare}/check')
        self.expect(self.phone.locator('#scope')).to_contain_text(f'opened through spare port {self.spare}')
        self.button.tap()
        self.expect(self.rows).to_have_count(3)
        self.expect(self.phone.locator('#status')).to_contain_text('HTTPS works through a spare port')
        status = self.desk.reach.status(desktop=True)
        self.assertEqual([row['state'] for row in status['entries']], ['failed', 'confirmed', 'confirmed'])

    def finished(self, *states):
        self.expect(self.rows).to_have_count(3)
        status = self.desk.reach.status(desktop=True)
        self.assertEqual([row['state'] for row in status['entries']], list(states))

    def test_main_port_dies_after_the_page_or_after_the_first_step(self):
        self.phone.goto(self.desk.issue()[0]['url'])
        self.expect(self.button).to_be_enabled()
        self.desk.stop(self.main)
        self.button.tap()
        self.finished('failed', 'confirmed', 'confirmed')
        self.assertEqual(self.desk.seen[0], (self.spare, '/check/begin'))

    def test_main_port_falls_silent_after_the_page(self):
        self.phone.goto(self.desk.issue()[0]['url'])
        self.expect(self.button).to_be_enabled()
        self.desk.stop(self.main)
        # The connection opens, the TLS greeting is never answered.
        silent = self.enterContext(socket.socket())
        silent.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        silent.bind((self.desk.settings.host, self.main))
        silent.listen()
        self.button.tap()
        self.expect(self.phone.locator('#status')).to_contain_text('through a spare port', timeout=11000)
        self.finished('failed', 'confirmed', 'confirmed')
        self.assertEqual(self.desk.seen[0], (self.spare, '/check/begin'))
        self.expect(self.rows.first).to_contain_text('No reply within 5 seconds')

    def test_report_crosses_ports_after_a_confirmed_first_step(self):
        self.phone.goto(self.desk.issue()[0]['url'])

        def proof(route):
            self.desk.stop(self.main)
            route.continue_()

        self.phone.route('**/check/proof', proof)
        with self.phone.expect_response('**/check/received') as receipt:
            self.button.tap()
        self.assertEqual(receipt.value.status, 200)
        self.assertNotIn(f':{self.main}/', receipt.value.url)
        self.finished('confirmed', 'confirmed', 'confirmed')

    def test_reload_on_the_spare_port_repeats_the_same_report(self):
        links = self.desk.issue()
        self.desk.stop(self.main)
        self.phone.goto(links[1]['url'])
        reports = []

        def lost(route):
            reports.append(route.request.post_data)
            route.abort()

        self.phone.route('**/check/finish', lost)
        self.button.tap()
        self.expect(self.button).to_have_text('Send report again')
        self.phone.reload()
        self.expect(self.phone.locator('#status')).to_contain_text('Report restored')
        self.phone.unroute('**/check/finish', lost)
        with self.phone.expect_request('**/check/finish') as sent:
            self.button.tap()
        self.assertEqual(sent.value.post_data, reports[0])
        self.finished('failed', 'confirmed', 'confirmed')


@unittest.skipUnless(INTEGRATED, 'vpn_share.py does not use the shared check routes yet')
class DeviceShare(unittest.TestCase):
    """The same rules behind the real Desktop route and its subscription listener."""
    setUp = variants.Variants.setUp
    start = variants.Variants.start
    post = variants.Variants.post
    wait_closed = variants.Variants.wait_closed

    def reply(self, port, step, body=None, method='POST', **headers):
        url = f'https://{self.tls.host}:{port}/check{step}'
        if body is None:
            return self.remote.get(url, headers=headers)
        return self.remote.request(method, url, headers={'Origin': f'https://{self.tls.host}:{port}'}, json=body)

    def refused_without_cost(self, port, path):
        # Enough refusals would answer 429 to every subscription of the owner.
        for method in ('HEAD', 'DELETE', 'PATCH', 'PUT', 'OPTIONS', 'TRACE'):
            reply = self.remote.request(method, f'https://{self.tls.host}:{port}{path}')
            self.assertEqual((reply.status_code, reply.content), (403, b''), method)
        self.assertFalse(self.preview.subscriptions._failures)

    def test_spare_port_completes_a_check_and_releases_every_listener(self):
        issued = self.post('reach-issue', confirm=True, confirm_variants=True)
        self.assertEqual([row['port'] for row in issued['links']], self.ports)
        share, spare = self.preview.share, self.ports[1]
        ticket = issued['url'].partition('#')[2]
        self.assertTrue(issued['links'][1]['url'].startswith(f'https://{self.tls.host}:{spare}/check#{ticket}.'))
        share._server.shutdown()
        share._server.server_close()
        self.assertIn(f'data-ports="{self.ports[0]},{self.ports[2]}"', self.reply(spare, '').text)
        self.assertEqual(self.remote.get(f'https://{self.tls.host}:{spare}/invite').status_code, 403)
        self.refused_without_cost(spare, '/check')
        turn = self.reply(spare, '/begin', dict(ticket=ticket, confirm_variants=True)).json()
        report = dict(challenge=turn['challenge'], proofs=[None, None])
        self.assertEqual(self.reply(spare, '/finish', dict(report, recover=True)).status_code, 200)
        with self.preview.subscriptions._lock:
            share._close_if_idle()
        self.assertIn(spare, share._checks)
        status = self.post('reach-status')
        self.assertEqual(status['state'], 'partial')
        self.assertEqual([row['state'] for row in status['entries']], ['failed', 'confirmed', 'failed'])
        self.assertEqual(self.reply(spare, '/received', report, 'PUT').status_code, 200)
        self.wait_closed()
        self.assertFalse(share._checks)

    def test_another_network_needs_consent_for_each_link_and_sees_only_the_check(self):
        share = self.preview.share
        share._networks = (IPv4Network('127.0.0.1/32'),)
        shown = self.post('reach-status')['configured_networks']
        self.assertEqual(shown, ['127.0.0.1/32'])
        for refused in (True, None, [], ['127.0.0.0/8']):
            self.post('reach-issue', 400, confirm=True, confirm_networks=refused)
        self.assertIsNone(share._server)
        with patch.object(self.tls, 'allows', return_value=False):
            self.post('reach-issue', confirm=True)
            with self.assertRaises(httpx.TransportError):
                self.reply(self.ports[0], '')
            issued = self.post('reach-issue', confirm=True, confirm_networks=shown)
            self.assertEqual(self.reply(self.ports[0], '').status_code, 200)
            for path in ('/invite', '/invite.js', '/phone', '/sub/' + 'a' * 43):
                self.assertEqual(self.remote.get(path).status_code, 403)
            claim = self.remote.post('/claim', headers=self.origin, json=dict(ticket='a' * 43))
            self.assertEqual(claim.status_code, 403)
            self.refused_without_cost(self.ports[0], '/sub/' + 'a' * 43)
            turn = self.reply(self.ports[0], '/begin', dict(ticket=issued['url'].partition('#')[2])).json()
            self.assertEqual(self.reply(self.ports[0], '/finish', turn).json(), dict(confirmed=True))
            self.wait_closed()
        self.assertEqual(self.post('reach-status')['state'], 'confirmed')

    @unittest.skipUnless(DESKTOP and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
    def test_owner_switches_the_qr_and_reads_a_report_without_the_main_port(self):
        from playwright.sync_api import expect, sync_playwright

        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(chrome.close)
        share = self.preview.share
        share._networks = (IPv4Network('10.20.0.0/16'), IPv4Network('100.64.0.0/10'))
        desk = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(desk.close)
        page = desk.new_page()
        page.set_default_timeout(10000)
        page.goto(str(self.owner.base_url).rstrip('/') + '/#sources')
        page.locator('#vpn-preview').get_by_role('button', name='VPN setup', exact=True).click()
        allow = page.locator('#reach-networks')
        expect(allow).to_contain_text('10.20.0.0/16, 100.64.0.0/10')
        allow.locator('input').check()
        questions = []
        page.on('dialog', lambda dialog: (questions.append(dialog.message), dialog.accept()))
        with page.expect_response(lambda r: 'reach-issue' in (r.request.post_data or '')) as issued:
            page.locator('#reach-variants').click()
        self.assertEqual(issued.value.request.post_data_json['confirm_networks'], ['10.20.0.0/16', '100.64.0.0/10'])
        self.assertIn('10.20.0.0/16, 100.64.0.0/10', questions[0])
        expect(allow.locator('input')).not_to_be_checked()
        self.assertTrue(share._reach.admits(PHONE))
        qr = page.locator('#reach-qr')
        for row in reversed(issued.value.json()['links']):
            qr.get_by_role('button', name=f'HTTPS {row["port"]}').click()
            expect(qr.locator('[aria-pressed=true]')).to_have_text(f'HTTPS {row["port"]}')
            self.assertEqual(web_support.decode_qr(qr.locator('svg').evaluate('svg => svg.outerHTML')), row['url'])

        share._server.shutdown()
        share._server.server_close()
        phone = chrome.new_context(locale='ru-RU', is_mobile=True, has_touch=True, service_workers='block').new_page()
        phone.goto(issued.value.json()['links'][2]['url'])
        phone.locator('#check').tap()
        expect(phone.locator('#status')).to_contain_text('через запасной порт')
        page.bring_to_front()
        expect(page.locator('#reach-status')).to_have_attribute('data-state', 'partial', timeout=8000)
        expect(page.locator('#reach-status')).to_contain_text('spare port')
        expect(page.locator('#reach-entries li').first).to_contain_text('No valid request received before the report.')
        expect(page.locator('#reach-history')).to_contain_text(f'HTTPS {self.ports[0]}')


if __name__ == '__main__':
    unittest.main()
