"""Backend Service and frontend JS unit tests for remote home computer access (idea 218)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import unittest

from proxy_workbench.unblock.service.service import Service
from proxy_workbench.vpn import peer_tunnel, peers
from proxy_workbench.vpn.wireguard import profile as wg_profile


ROOT = Path(__file__).resolve().parents[3]


class HomePcServiceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.data = Path(self._tmp.name)
        self.service = Service(self.data)
        self.addCleanup(self.service.close)

    def act(self, action: str, **fields):
        return self.service.act({'action': action, **fields})

    def ok(self, action: str, **fields):
        reply = self.act(action, **fields)
        self.assertTrue(reply.get('ok'), reply)
        return reply

    def _start_tcp_echo(self):
        stop = threading.Event()
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(('127.0.0.1', 0))
        srv.listen(4)
        srv.settimeout(0.2)
        port = srv.getsockname()[1]

        def serve():
            while not stop.is_set():
                try:
                    conn, _ = srv.accept()
                except TimeoutError:
                    continue
                except OSError:
                    break
                conn.settimeout(3.0)
                try:
                    while not stop.is_set():
                        chunk = conn.recv(4096)
                        if not chunk:
                            break
                        conn.sendall(chunk)
                except OSError:
                    pass
                finally:
                    conn.close()
            srv.close()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        self.addCleanup(lambda: (stop.set(), thread.join(3.0)))
        return port

    def test_default_closed_and_no_storage_created_on_read(self):
        store_path = self.data / 'vpn-peers' / 'peers.json'
        status = self.ok('homepc.status')
        self.assertFalse(status['enabled'])
        self.assertFalse(status['running'])
        self.assertEqual(status['peers'], [])
        self.assertEqual(status['counts']['connected'], 0)
        self.assertFalse(store_path.exists())

        state = self.ok('state')
        homepc_state = state['tools']['homepc']
        self.assertFalse(homepc_state['enabled'])
        self.assertFalse(homepc_state['running'])
        self.assertEqual(homepc_state['peers'], [])
        self.assertFalse(store_path.exists())

    def test_mandatory_expiry_and_scope_resolution(self):
        for bad_ttl in (None, 0, 59, peers.MAX_TTL + 1):
            reply = self.act('homepc.preview', scope=['desktop'], ttl_seconds=bad_ttl)
            self.assertFalse(reply['ok'], bad_ttl)
            self.assertEqual(reply['code'], 'invalid_ttl')

        bad_scope = self.act('homepc.preview', scope=[], ttl_seconds=3600)
        self.assertFalse(bad_scope['ok'])
        self.assertEqual(bad_scope['code'], 'invalid_ports')

        cases = (
            (['desktop'], {}, [{'protocol': 'tcp', 'port': 3389}]),
            (['files'], {}, [{'protocol': 'tcp', 'port': 22}]),
            (['desktop', 'files'], {}, [{'protocol': 'tcp', 'port': 3389}, {'protocol': 'tcp', 'port': 22}]),
            (['desktop_vnc', 'files_smb'], {}, [{'protocol': 'tcp', 'port': 5900}, {'protocol': 'tcp', 'port': 445}]),
            (['steam_link'], {}, [{'protocol': 'tcp', 'port': 27036}, {'protocol': 'udp', 'port': 27031}, {'protocol': 'udp', 'port': 27036}]),
            (['custom'], {'port': 8443, 'protocol': 'both'}, [{'protocol': 'tcp', 'port': 8443}, {'protocol': 'udp', 'port': 8443}]),
        )
        for scope, extra, expected in cases:
            with self.subTest(scope=scope):
                preview = self.ok('homepc.preview', scope=scope, ttl_seconds=3600, label='Laptop', **extra)
                self.assertEqual(preview['ports'], expected)
                self.assertEqual(preview['ttl_seconds'], 3600)
                self.assertEqual(preview['closed_scope'], ['other_ports', 'home_network', 'internet'])
                self.assertFalse(self.ok('homepc.status')['running'])

    def test_lifecycle_live_connection_visibility_revoke_and_stop(self):
        echo_port = self._start_tcp_echo()

        preview = self.ok('homepc.preview', scope=['custom'], port=echo_port, protocol='tcp',
                          ttl_seconds=3600, label='My Laptop')
        enabled = self.ok('homepc.enable', confirm=preview['confirm'])
        ticket = enabled['ticket']
        peer_id = enabled['peer_id']
        self.assertTrue(enabled['status']['running'])
        self.assertEqual(enabled['status']['counts']['pending'], 1)
        self.assertNotIn(ticket, json.dumps(self.ok('homepc.status')))

        claimed = self.ok('homepc.claim', ticket=ticket)
        self.assertNotIn('gate_token', claimed)
        self.assertTrue(wg_profile.audit(claimed['client_wg'])['importable'])
        self.assertTrue(claimed['qr_svg'] is None or claimed['qr_svg'].startswith('<svg '))
        self.assertEqual(claimed['status']['counts']['active'], 1)

        replay = self.act('homepc.claim', ticket=ticket)
        self.assertFalse(replay['ok'])
        self.assertEqual(replay['code'], 'invite_already_used')

        host = self.ok('homepc.wg_host')
        self.assertEqual(host['config'].count('[Peer]'), 1)

        # Grab gate token directly from private store ONLY to drive loopback PeerClientBridge in test.
        tool = self.service.tools['homepc']
        gate_token = tool.session.store._peers[peer_id].gate_token
        gate_port = tool.session.state()['tcp_port']
        with peer_tunnel.PeerClientBridge('127.0.0.1', gate_port, peer_id, gate_token, echo_port, protocol='tcp') as bridge:
            with socket.create_connection(('127.0.0.1', bridge.local_port), timeout=5.0) as sock:
                sock.settimeout(5.0)
                sock.sendall(b'ping-home')
                self.assertEqual(sock.recv(32), b'ping-home')

                live = self.ok('homepc.status')
                row = next(p for p in live['peers'] if p['peer_id'] == peer_id)
                self.assertTrue(row['connected'])
                self.assertGreaterEqual(row['live_connections'], 1)
                self.assertEqual(live['counts']['connected'], 1)

                rev = self.ok('homepc.revoke', peer_id=peer_id)
                self.assertTrue(rev['revoked'])
                self.assertFalse(rev['status']['enabled'])
                self.assertFalse(rev['status']['running'])
                self.assertEqual(sock.recv(32), b'')

        # Stop all revokes multiple pending/active peers cleanly.
        p1 = self.ok('homepc.preview', scope=['desktop'], ttl_seconds=3600, label='Desk 1')
        self.ok('homepc.enable', confirm=p1['confirm'])
        p2 = self.ok('homepc.preview', scope=['files'], ttl_seconds=7200, label='Files 2')
        self.ok('homepc.enable', confirm=p2['confirm'])
        stopped = self.ok('homepc.stop')
        self.assertEqual(stopped['revoked_count'], 2)
        self.assertFalse(stopped['status']['enabled'])
        self.assertFalse(stopped['status']['running'])
        self.assertEqual(self.ok('homepc.wg_host')['config'].count('[Peer]'), 0)

    def test_protection_blocks_enable_and_stops_running_session(self):
        from unittest import mock

        store_path = self.data / 'vpn-peers' / 'peers.json'
        self.ok('save_options', kill_switch=True)
        preview = self.ok('homepc.preview', scope=['desktop'], ttl_seconds=3600, label='Desk')
        self.assertIn('kill_switch', preview['protection_conflicts'])
        self.assertFalse(store_path.exists())
        blocked = self.act('homepc.enable', confirm=preview['confirm'])
        self.assertFalse(blocked['ok'])
        self.assertEqual(blocked['code'], 'blocked_by_protection')
        self.assertFalse(store_path.exists())

        # Sealed and Tor shield levels must also block enable.
        self.ok('save_options', kill_switch=False, shield='sealed')
        p_sealed = self.ok('homepc.preview', scope=['desktop'], ttl_seconds=3600, label='Desk')
        self.assertIn('double_protection', p_sealed['protection_conflicts'])
        self.assertEqual(self.act('homepc.enable', confirm=p_sealed['confirm'])['code'], 'blocked_by_protection')

        self.ok('save_options', shield='tor')
        p_tor = self.ok('homepc.preview', scope=['desktop'], ttl_seconds=3600, label='Desk')
        self.assertIn('tor', p_tor['protection_conflicts'])
        self.assertEqual(self.act('homepc.enable', confirm=p_tor['confirm'])['code'], 'blocked_by_protection')

        # One-time promise wishes must also block enable.
        self.ok('save_options', shield='one')
        self.service.promise.press({'kill_switch': True}, once=True)
        p_once = self.ok('homepc.preview', scope=['desktop'], ttl_seconds=3600, label='Desk')
        self.assertIn('kill_switch', p_once['protection_conflicts'])
        self.assertEqual(self.act('homepc.enable', confirm=p_once['confirm'])['code'], 'blocked_by_protection')
        self.service.promise.disconnect()

        # Preview alone never creates peers.json.
        preview2 = self.ok('homepc.preview', scope=['desktop'], ttl_seconds=3600, label='Desk')
        self.assertFalse(store_path.exists())
        enabled = self.ok('homepc.enable', confirm=preview2['confirm'])
        self.assertTrue(enabled['status']['running'])
        self.assertTrue(store_path.exists())

        # Enabling kill_switch immediately stops running homepc session.
        self.ok('save_options', kill_switch=True)
        after = self.ok('homepc.status')
        self.assertFalse(after['running'])
        self.assertTrue(after['stopped_by_protection'])

        # Rollback when _ensure_session fails during enable leaves no NEW pending peer.
        self.ok('save_options', kill_switch=False)
        before_pending = self.ok('homepc.status')['counts']['pending']
        from proxy_workbench.unblock.sharing import homepc as service_homepc
        p_fail = self.ok('homepc.preview', scope=['files'], ttl_seconds=3600, label='Rollback')
        with mock.patch.object(service_homepc, '_ensure_session', side_effect=RuntimeError('boom')):
            failed = self.act('homepc.enable', confirm=p_fail['confirm'])
        self.assertFalse(failed['ok'])
        after_fail = self.ok('homepc.status')
        self.assertEqual(after_fail['counts']['pending'], before_pending)

    def test_cli_sync_pending_expiry_and_corrupted_state(self):
        from proxy_workbench.unblock.sharing import homepc as service_homepc

        # Start a running session from the window.
        p1 = self.ok('homepc.preview', scope=['desktop'], ttl_seconds=3600, label='Win Desk')
        en1 = self.ok('homepc.enable', confirm=p1['confirm'])
        self.assertTrue(en1['status']['running'])

        # Issue an invite externally (simulating CLI while window session is running).
        cli_store = peers.PeerStore(self.data)
        cli_prev = cli_store.preview('files', label='CLI Files', ttl_seconds=3600)
        cli_inv = cli_store.create_invite(cli_prev['confirm'])
        cli_ticket = cli_inv.take()

        # Window claims the CLI invite without losing the window peer.
        claimed = self.ok('homepc.claim', ticket=cli_ticket)
        self.assertEqual(claimed['peer_id'], cli_inv.peer_id)
        st = self.ok('homepc.status')
        ids = {row['peer_id'] for row in st['peers']}
        self.assertIn(en1['peer_id'], ids)
        self.assertIn(cli_inv.peer_id, ids)

        # Clean up and test expired pending invite stops the running tool via refresh().
        self.ok('homepc.stop')
        p_short = self.ok('homepc.preview', scope=['desktop'], ttl_seconds=3600, invite_ttl_seconds=60, label='Short')
        self.ok('homepc.enable', confirm=p_short['confirm'])
        tool = self.service.tools['homepc']
        peer_id = next(iter(tool.session.store._peers))
        digest = next(iter(tool.session.store._pending))
        past = tool.session.store._high_water - 10.0
        old_pending = tool.session.store._pending[digest]
        tool.session.store._pending[digest] = peers._PendingInvite(
            lookup_hex=old_pending.lookup_hex,
            peer_id=old_pending.peer_id,
            preset=old_pending.preset,
            invite_expires_at=past,
            access_expires_at=old_pending.access_expires_at,
            nonce_hex=old_pending.nonce_hex,
            ciphertext_hex=old_pending.ciphertext_hex,
        )
        tool.session.store._peers[peer_id].invite_expires_at = past
        tool.refresh()
        self.assertFalse(tool.session.running)
        self.assertFalse(self.ok('homepc.status')['enabled'])

        # Corrupted peers.json must not crash Service.state(), while homepc.status reports storage_failed.
        self.ok('homepc.stop')
        store_path = self.data / 'vpn-peers' / 'peers.json'
        store_path.write_text('{not valid json', encoding='utf-8')
        state = self.ok('state')
        self.assertTrue(state['tools']['homepc'].get('storage_error'))
        bad_status = self.act('homepc.status')
        self.assertFalse(bad_status['ok'])
        self.assertEqual(bad_status['code'], 'storage_failed')


@unittest.skipUnless(shutil.which('node'), 'Node is required for JS unit test')
class HomePcFrontendScriptTests(unittest.TestCase):
    def test_create_homepc_page_lifecycle_and_secret_wiping(self):
        source = (ROOT / 'frontend' / 'app' / 'homepc.js').read_text(encoding='utf-8')
        script = r"""
const assert = require('node:assert/strict');
let lang = 'en';
const elements = new Map();
function makeEl(id) {
  const listeners = new Map();
  const node = {
    id, value: '', textContent: '', placeholder: '', hidden: false, open: false, disabled: false, checked: false,
    dataset: {}, children: [],
    addEventListener(type, fn) { listeners.set(type, [...(listeners.get(type) || []), fn]); },
    dispatch(type, extra = {}) {
      const event = {preventDefault() {}, ...extra};
      for (const fn of listeners.get(type) || []) fn(event);
    },
    replaceChildren(...items) { this.children = items; },
    append(...items) { this.children.push(...items); },
    prepend(...items) { this.children.unshift(...items); },
    after() {}, before() {}, scrollIntoView() {},
    matches(sel) { return sel === ':empty' ? this.children.length === 0 && !this.textContent : false; },
    querySelector(sel) { return sel === '[data-ob-open="nearby"]' ? makeEl('nearby') : makeEl('sub-' + id); },
    querySelectorAll() { return []; },
    setAttribute() {}
  };
  return node;
}
const el = id => { if (!elements.has(id)) elements.set(id, makeEl(id)); return elements.get(id); };
const node = (tag, cls, text) => { const n = makeEl(tag); n.tag = tag; n.cls = cls; n.textContent = text || ''; return n; };
const button = (key, run, cls) => { const n = node('button', cls, key); n.onClick = run; return n; };
const calls = [], notices = [], copies = [], saved = [], openedSections = [];
let statusState = {enabled: false, running: false, stopped_by_protection: false,
  counts: {pending: 0, active: 0, revoked: 0, expired: 0, connected: 0}, peers: [], protection_conflicts: []};
let claimReply = null, nextClaimDeferred = null;
const task = async (action, args = {}) => {
  calls.push([action, args]);
  if (action === 'homepc.status') return statusState;
  if (action === 'homepc.preview') {
    return {confirm: 'pconf_test', ports: [{protocol: 'tcp', port: 3389}, {protocol: 'tcp', port: 22}],
      ttl_seconds: 3600, nat: {mode: 'relay_needed'}, protection_conflicts: []};
  }
  if (action === 'homepc.enable') {
    statusState = {enabled: true, running: true, stopped_by_protection: false,
      counts: {pending: 1, active: 0, revoked: 0, expired: 0, connected: 0},
      peers: [{peer_id: 'pr_1111111111111111', label: 'Laptop', state: 'pending', ports: [{protocol: 'tcp', port: 3389}],
        peer_ip: '10.66.0.2', expires_at: 1900000000, connected: false, live_connections: 0}],
      protection_conflicts: []};
    return {ticket: 'pinv_synthetic_ticket', status: statusState};
  }
  if (action === 'homepc.claim') {
    if (args.ticket === 'pinv_revoked') {
      const err = new Error('revoked');
      err.code = 'revoked';
      throw err;
    }
    if (nextClaimDeferred) {
      const d = nextClaimDeferred;
      nextClaimDeferred = null;
      return d.promise;
    }
    statusState = {...statusState, counts: {pending: 0, active: 1, revoked: 0, expired: 0, connected: 1},
      peers: [{...statusState.peers[0], state: 'active', connected: true, live_connections: 2}]};
    return claimReply || {client_wg: '[Interface]\nPrivateKey = synthetic\n', qr_svg: '<svg></svg>', status: statusState};
  }
  if (action === 'homepc.wg_host') {
    return {config: '[Interface]\nPrivateKey = host_synthetic\n'};
  }
  if (action === 'homepc.revoke') {
    statusState = {enabled: false, running: false, stopped_by_protection: false,
      counts: {pending: 0, active: 0, revoked: 1, expired: 0, connected: 0}, peers: [], protection_conflicts: []};
    return {peer_id: args.peer_id, revoked: true, status: statusState};
  }
  if (action === 'homepc.stop') {
    statusState = {enabled: false, running: false, stopped_by_protection: false,
      counts: {pending: 0, active: 0, revoked: 0, expired: 0, connected: 0}, peers: [], protection_conflicts: []};
    return {revoked_count: 0, status: statusState};
  }
  return {};
};
const createHomeDoor = () => ({render() {}, clear() {}});     // It has a test in Chrome of its own.
const wordsNow = () => 'en';
""" + source + r"""
el('homepc-s-desktop').value = 'desktop';
el('homepc-s-files').value = 'files';
el('homepc-s-vnc').value = 'desktop_vnc';
el('homepc-s-smb').value = 'files_smb';
el('homepc-s-moonlight').value = 'moonlight';
el('homepc-s-steam').value = 'steam_link';
el('homepc-s-custom').value = 'custom';
el('homepc-hours').value = '1';
const page = createHomePcPage({
  el, label: (k, v) => v ? k + ':' + JSON.stringify(v) : k, node, button,
  picture: (svg, alt) => node('img', '', alt),
  tools: () => ({}), task, work: async (_a, fn) => fn(),
  notice: (_a, p) => notices.push(p), copy: (_a, t) => copies.push(t),
  saveFile: f => saved.push(f), openSection: id => openedSections.push(id), day: () => '2027-01-01'
});
const flush = () => new Promise(resolve => setImmediate(resolve));

(async () => {
  el('homepc').open = true;
  el('homepc').dispatch('toggle');
  await flush();
  assert.equal(el('homepc-status').textContent, 'homepc.statusClosed');
  assert.equal(el('homepc-active').hidden, true);
  assert.equal(el('homepc-port').disabled, true);
  assert.equal(el('homepc-protocol').disabled, true);

  // Toggling custom enables/disables hidden port and protocol inputs.
  el('homepc-s-custom').checked = true;
  el('homepc-s-custom').dispatch('change');
  assert.equal(el('homepc-port').disabled, false);
  assert.equal(el('homepc-protocol').disabled, false);
  el('homepc-s-custom').checked = false;
  el('homepc-s-custom').dispatch('change');
  assert.equal(el('homepc-port').disabled, true);
  assert.equal(el('homepc-protocol').disabled, true);

  // Submitting without scope fails locally without calling backend.
  el('homepc-form').dispatch('submit');
  assert.equal(notices.at(-1).key, 'homepc.err.ports');
  assert.equal(calls.some(([a]) => a === 'homepc.preview'), false);

  // Choose Desktop + Files, preview, enable, claim, hide secrets.
  el('homepc-s-desktop').checked = true;
  el('homepc-s-files').checked = true;
  el('homepc-label').value = 'Trip Laptop';
  el('homepc-form').dispatch('submit');
  await flush();
  const prevCall = calls.find(([a]) => a === 'homepc.preview');
  assert.deepEqual(prevCall[1].scope, ['desktop', 'files']);
  assert.equal(prevCall[1].ttl_seconds, 3600);
  assert.equal(el('homepc-review').hidden, false);

  const enableBtn = el('homepc-review').children.at(-1).children[0];
  enableBtn.onClick();
  await flush();
  assert.equal(el('homepc-invite').hidden, false);
  assert.equal(el('homepc-ticket-code').textContent, 'pinv_synthetic_ticket');

  // Claim with qr_svg: null reveals dedicated no-qr hint.
  claimReply = {client_wg: '[Interface]\nPrivateKey = synthetic_noqr\n', qr_svg: null, status: {
    enabled: true, running: true, stopped_by_protection: false,
    counts: {pending: 0, active: 1, revoked: 0, expired: 0, connected: 1},
    peers: [{peer_id: 'pr_1111111111111111', label: 'Laptop', state: 'active', ports: [{protocol: 'tcp', port: 3389}],
      peer_ip: '10.66.0.2', expires_at: 1900000000, connected: true, live_connections: 2}],
    protection_conflicts: [],
  }};
  el('homepc-claim-now').dispatch('click');
  await flush();
  assert.equal(el('homepc-ticket-code').textContent, '');
  assert.equal(el('homepc-client').hidden, false);
  assert.equal(el('homepc-no-qr').hidden, false);
  assert.ok(el('homepc-status').textContent.includes('connected":1'));

  el('homepc-client-hide').dispatch('click');
  assert.equal(el('homepc-client-code').textContent, '');
  assert.equal(el('homepc-client').hidden, true);
  assert.equal(el('homepc-no-qr').hidden, true);

  // Load host profile then revoke: host profile must be wiped.
  el('homepc-host-btn').dispatch('click');
  await flush();
  assert.equal(el('homepc-host-box').hidden, false);
  const revokeBtn = el('homepc-list').children[0].children[2];
  revokeBtn.onClick();
  await flush();
  assert.equal(el('homepc-host-code').textContent, '');
  assert.equal(el('homepc-host-box').hidden, true);

  // Revoked error code maps cleanly to homepc.err.badCode.
  el('homepc-claim-input').value = 'pinv_revoked';
  el('homepc-claim-form').dispatch('submit');
  await flush();
  assert.equal(notices.at(-1).key, 'homepc.err.badCode');

  // Closing panel before async claim finishes must NOT leak client_wg into DOM.
  let resolveDeferred;
  nextClaimDeferred = {promise: new Promise(resolve => { resolveDeferred = resolve; })};
  el('homepc-claim-input').value = 'pinv_delayed';
  el('homepc-claim-form').dispatch('submit');
  el('homepc').open = false;
  el('homepc').dispatch('toggle');
  resolveDeferred({client_wg: '[Interface]\nPrivateKey = leaked\n', qr_svg: '<svg></svg>', status: statusState});
  await flush();
  assert.equal(el('homepc-client-code').textContent, '');
  assert.equal(el('homepc-client').hidden, true);

  // Protection-blocked state does not show statusOpen, and guard button opens guard section.
  el('homepc').open = true;
  statusState = {enabled: true, running: false, stopped_by_protection: true,
    counts: {pending: 0, active: 1, revoked: 0, expired: 0, connected: 0},
    peers: [{peer_id: 'pr_1111111111111111', label: 'Laptop', state: 'active', ports: [{protocol: 'tcp', port: 3389}],
      peer_ip: '10.66.0.2', expires_at: 1900000000, connected: false, live_connections: 0}],
    protection_conflicts: ['kill_switch']};
  el('homepc').dispatch('toggle');
  await flush();
  assert.equal(el('homepc-status').hidden, true);
  assert.equal(el('homepc-protected-text').textContent, 'homepc.stoppedByProtection');
  el('homepc-guard-btn').dispatch('click');
  assert.deepEqual(openedSections, ['guard']);

  el('homepc-stop').dispatch('click');
  await flush();
  assert.equal(el('homepc-active').hidden, true);
  assert.equal(notices.at(-1).key, 'homepc.stopped');
})().catch(err => { console.error(err); process.exit(1); });
"""
        proc = subprocess.run(['node', '-e', script], capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)


if __name__ == '__main__':
    unittest.main()
