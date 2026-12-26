#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Real-OS desktop VPN leak check (Linux, macOS, Windows).

Drives the real CLI (`python -B -m proxy_workbench unblock ...`) against local Trojan
VPN servers and a local synthetic site while a separate probe process continuously
emits TCP, UDP, DNS, and IPv6 requests. Counts all packets bypassing the VPN on the
real network interface.

Pass 1: Whole-computer VPN with kill switch (`--device --kill-switch`).
Pass 2: System proxy (`--system-proxy`), reporting honestly what goes directly.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import ExitStack, suppress
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
for _p in (str(ROOT), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import leak_monitor as mon  # noqa: E402
from leak_peer import (  # noqa: E402
    Authority,
    DNS_PORT,
    Peer,
    SERVER_IP,
    SITE_HOST,
    SITE_IP,
    SITE_IP6_LINUX,
    SITE_IP6_PUBLIC,
    UDP_PORT,
    WEB_PORT,
    ZONE,
)

SLEEP_SECONDS = 18.0
OUTAGE_WAIT = 5.0
RECOVERY_TIMEOUT = 45.0


def say(msg):
    print(f'{time.strftime("%H:%M:%S")} | {msg}', flush=True)


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


# ---------------------------------------------------------------- probe client

class ProbeClient:
    def __init__(self, *, as_nobody=False):
        argv = [sys.executable, '-B', str(HERE / 'leak_probe.py')]
        kwargs = {}
        if as_nobody and sys.platform == 'linux':
            with suppress(Exception):
                import pwd
                pw = pwd.getpwnam('nobody')
                kwargs['user'] = pw.pw_uid
                kwargs['group'] = pw.pw_gid
                self.uid = pw.pw_uid
            if 'user' not in kwargs:
                self.uid = None
        else:
            self.uid = None
        self.proc = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            **kwargs,
        )
        self._lock = threading.Lock()
        reply = self.call({'cmd': 'ping'}, timeout=10)
        require(reply.get('ok'), f'probe failed to start: {reply}')
        self.pid = reply['pid']

    def call(self, req, timeout=15):
        with self._lock:
            assert self.proc.stdin is not None and self.proc.stdout is not None
            self.proc.stdin.write(json.dumps(req) + '\n')
            self.proc.stdin.flush()
            result = queue.Queue(maxsize=1)

            def read_one():
                try:
                    line = self.proc.stdout.readline()
                    result.put(json.loads(line) if line else {'ok': False, 'error': 'eof'})
                except Exception as exc:
                    result.put({'ok': False, 'error': repr(exc)})

            t = threading.Thread(target=read_one, daemon=True)
            t.start()
            try:
                return result.get(timeout=timeout)
            except queue.Empty:
                raise RuntimeError(f'probe command {req.get("cmd")} timed out after {timeout}s')

    def close(self):
        with suppress(Exception):
            self.call({'cmd': 'quit'}, timeout=5)
        with suppress(OSError):
            self.proc.terminate()
        with suppress(subprocess.TimeoutExpired):
            self.proc.wait(5)
        if self.proc.poll() is None:
            with suppress(OSError):
                self.proc.kill()


# ---------------------------------------------------------------- peer controllers

class LocalPeerController:
    """In-process Peer running on a background asyncio loop (macOS & Windows)."""

    def __init__(self, work_dir, *, bind_ip=SERVER_IP):
        self.authority = Authority(work_dir)
        self.peer = Peer(self.authority, bind_ip=bind_ip, direct_ips=(), direct_ip6=None)
        self.root_path = self.authority.root_path
        self.cert_sha1 = self.authority.cert_sha1
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        self._run(self.peer.__aenter__())
        self.ports = dict(self.peer.ports)
        self.links = self.peer.links()

    def _run(self, coro, timeout=20):
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout)

    def down_all(self):
        self._run(self.peer.down_all())

    def up_all(self):
        self._run(self.peer.up_all())

    def down(self, label):
        self._run(self.peer.down(label))

    def up(self, label):
        self._run(self.peer.up(label))

    def stats(self, since=0):
        rows, total = self.peer.events_since(since)
        return {'rows': rows, 'total': total, 'summary': self.peer.summary(), 'failure': self.peer.failure}

    def close(self):
        with suppress(Exception):
            self._run(self.peer.close(), timeout=10)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(5)


class NetnsPeerController:
    """Standalone leak_peer.py running inside Linux netns `pwb-site`."""

    def __init__(self, work_dir):
        ca_dir = Path(work_dir) / 'ca'
        argv = [
            'ip', 'netns', 'exec', mon.NETNS,
            sys.executable, '-B', str(HERE / 'leak_peer.py'),
            '--serve', '--ca-dir', str(ca_dir),
            '--bind-ip', SERVER_IP,
            '--direct-ip', SITE_IP,
            '--web-port', str(WEB_PORT),
            '--udp-port', str(UDP_PORT),
            '--dns-port', str(DNS_PORT),
        ]
        if mon.NetworkLab._detect_ipv6():
            argv += ['--direct-ip6', SITE_IP6_LINUX]
        self.proc = subprocess.Popen(
            argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, bufsize=1,
        )
        line = self.proc.stdout.readline()
        require(line, f'netns peer exited early: {self.proc.stderr.read()}')
        info = json.loads(line)
        require(info.get('event') == 'ready', f'unexpected peer startup: {info}')
        self.root_path = Path(info['root_path'])
        self.cert_sha1 = info['cert_sha1']
        self.ports = info['ports']
        self.links = info['links']
        self._lock = threading.Lock()

    def _call(self, req):
        with self._lock:
            self.proc.stdin.write(json.dumps(req) + '\n')
            self.proc.stdin.flush()
            line = self.proc.stdout.readline()
            require(line, 'netns peer EOF')
            return json.loads(line)

    def down_all(self):
        self._call({'cmd': 'down_all'})

    def up_all(self):
        self._call({'cmd': 'up_all'})

    def down(self, label):
        self._call({'cmd': 'down', 'label': label})

    def up(self, label):
        self._call({'cmd': 'up', 'label': label})

    def stats(self, since=0):
        return self._call({'cmd': 'stats', 'since': since})

    def close(self):
        with suppress(Exception):
            self._call({'cmd': 'stop'})
        with suppress(OSError):
            self.proc.terminate()
        with suppress(subprocess.TimeoutExpired):
            self.proc.wait(5)
        if self.proc.poll() is None:
            with suppress(OSError):
                self.proc.kill()


# ---------------------------------------------------------------- CLI runner

class AppProcess:
    """Runs the real `python -B -m proxy_workbench unblock --data <dir> up ...` process."""

    def __init__(self, data_dir, args):
        self.data_dir = Path(data_dir)
        self.argv = [sys.executable, '-B', '-m', 'proxy_workbench', 'unblock', '--data', str(data_dir), *args]
        self.lines = []
        self._lock = threading.Lock()
        self.proc = subprocess.Popen(
            self.argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        self.pid = self.proc.pid
        self._reader = threading.Thread(target=self._drain, daemon=True)
        self._reader.start()

    def _drain(self):
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            with self._lock:
                self.lines.append(line.rstrip('\r\n'))

    def output(self):
        with self._lock:
            return '\n'.join(self.lines)

    def poll(self):
        return self.proc.poll()

    def wait(self, timeout=30):
        return self.proc.wait(timeout=timeout)

    def kill(self):
        mon.kill_hard(self.pid)
        with suppress(subprocess.TimeoutExpired):
            self.proc.wait(10)


def cli_json(data_dir, *args, timeout=60):
    argv = [sys.executable, '-B', '-m', 'proxy_workbench', 'unblock', '--data', str(data_dir), *args, '--json']
    code, out = mon.run_cmd(argv, timeout=timeout)
    data = None
    for line in reversed(out.splitlines()):
        line = line.strip()
        if line.startswith('{') and line.endswith('}'):
            with suppress(ValueError):
                data = json.loads(line)
                break
    return code, data, out


def cli_text(data_dir, *args, timeout=30):
    argv = [sys.executable, '-B', '-m', 'proxy_workbench', 'unblock', '--data', str(data_dir), *args]
    return mon.run_cmd(argv, timeout=timeout)


def wait_connected(data_dir, app, timeout=RECOVERY_TIMEOUT):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        if app.poll() is not None:
            raise RuntimeError(f'unblock up exited early ({app.poll()}): {app.output()[-1000:]}')
        code, data, out = cli_json(data_dir, 'status', timeout=10)
        if data and data.get('session'):
            sess = data['session']
            last = sess
            if sess.get('phase') == 'connected':
                return sess
        time.sleep(0.5)
    raise RuntimeError(f'unblock up did not reach connected within {timeout}s; last={last}; out={app.output()[-800:]}')


def wait_for_fresh_vpn(probe, start_seq, *, required_kinds=('tcp', 'udp', 'dns'),
                       server_label=None, timeout=RECOVERY_TIMEOUT, check_fn=None):
    deadline = time.monotonic() + timeout
    seen = set()
    while time.monotonic() < deadline:
        if check_fn:
            check_fn()
        snap = probe.call({'cmd': 'snapshot'}, timeout=10)
        require(snap.get('ok'), f'probe snapshot failed: {snap}')
        require(snap['counts']['direct_hits'] == 0,
                f'LEAK: direct reply observed by probe: {snap["recent_direct"][:5]}')
        require(snap['counts']['ipv6_hits'] == 0,
                f'LEAK: IPv6 reply observed by probe: {snap["recent_ipv6_ok"][:5]}')
        require(snap['counts']['bait_hits'] == 0,
                f'LEAK: bait HTTP reply observed by probe: {snap["recent_bait_ok"][:5]}')
        for row in snap['recent_via']:
            if row['seq'] >= start_seq:
                if server_label is not None and row['kind'] in ('tcp', 'udp'):
                    if row['server'] == server_label:
                        seen.add(row['kind'])
                else:
                    seen.add(row['kind'])
        if set(required_kinds).issubset(seen):
            return snap
        time.sleep(0.3)
    raise RuntimeError(
        f'Missing fresh VPN replies {sorted(set(required_kinds) - seen)} '
        f'(server={server_label}, start_seq={start_seq}) within {timeout}s; seen={sorted(seen)}'
    )


def assert_zero_direct(monitor, base_snap, scene_name):
    now = monitor.snapshot()
    d = monitor.delta(base_snap, now)
    if sys.platform != 'win32':
        if d['total'] > 0 or d['nft_total'] > 0:
            samples = '\n  '.join(d['samples'][:15])
            raise RuntimeError(
                f'LEAK during "{scene_name}": tcpdump={d["total"]} nft={d["nft_total"]}\n  {samples}'
            )
    return now


# ---------------------------------------------------------------- main exercise

def run_all(report_dir=None, archive=None, sleep_seconds=SLEEP_SECONDS):
    mon.require_disposable()
    require(mon.is_admin(), 'administrator/root rights are required')
    if report_dir:
        report_dir = Path(report_dir)
        report_dir.mkdir(parents=True, exist_ok=True)

    summary = {
        'platform': sys.platform,
        'pass1': [],
        'pass2': {},
        'ok': False,
    }
    pass1_rows = []
    app = None
    paused_pids = []

    with tempfile.TemporaryDirectory(prefix='pwb-leakpc-') as work:
        work_path = Path(work)
        data_dir = work_path / 'data'
        data_dir.mkdir(mode=0o700)

        say('downloading/preparing pinned Mihomo core')
        if archive:
            code, out = mon.run_cmd([
                sys.executable, '-B', '-m', 'proxy_workbench.vpn_distribution',
                '--data', str(data_dir), '--archive', str(archive),
            ], timeout=180)
        else:
            code, out = mon.run_cmd([
                sys.executable, '-B', '-m', 'proxy_workbench.vpn_distribution',
                '--data', str(data_dir), '--download',
            ], timeout=180)
        require(code == 0, f'core preparation failed: {out[-800:]}')

        with ExitStack() as stack:
            lab = stack.enter_context(mon.NetworkLab())
            summary['lab_mode'] = lab.mode
            say(f'network lab ready: mode={lab.mode}, primary_nic={lab.primary_nic}, ipv6={lab.has_ipv6}')

            if sys.platform == 'linux':
                peer = NetnsPeerController(work_path)
            else:
                peer = LocalPeerController(work_path)
            stack.callback(peer.close)
            say(f'peer ready: ports={peer.ports}')

            stack.enter_context(mon.TrustedCA(peer.root_path, peer.cert_sha1))
            say('throwaway root CA trusted')

            probe = ProbeClient(as_nobody=(sys.platform == 'linux'))
            stack.callback(probe.close)
            say(f'probe process started: pid={probe.pid}, uid={probe.uid}')

            monitor = stack.enter_context(mon.PacketMonitor(lab, report_dir=report_dir, probe_uid=probe.uid))
            before = mon.observe_machine()
            say(f'baseline observed: device_pids={before["device_pids"]}')

            # Add server-a and server-b through the real CLI.
            keys_file = work_path / 'keys.txt'
            keys_file.write_text('\n'.join(peer.links) + '\n', encoding='utf-8')
            code, add_res, add_out = cli_json(data_dir, 'add', '--file', str(keys_file))
            require(code == 0 and add_res and add_res.get('added') == 2,
                    f'unblock add failed: code={code} res={add_res} out={add_out[-500:]}')
            code, list_res, list_out = cli_json(data_dir, 'list')
            require(code == 0 and list_res and len(list_res.get('nodes', ())) == 2,
                    f'unblock list failed: {list_out[-500:]}')
            nodes_by_name = {row['name']: row['id'] for row in list_res['nodes']}
            id_a = nodes_by_name['server-a']
            id_b = nodes_by_name['server-b']
            say(f'servers added via CLI: server-a={id_a}, server-b={id_b}')

            # Configure direct control target and stream targets per platform.
            if sys.platform == 'linux':
                direct_tcp = {'host': SITE_IP, 'port': WEB_PORT}
                direct_udp = {'host': SITE_IP, 'port': UDP_PORT}
                direct_dns = {'host': SITE_IP, 'port': DNS_PORT, 'qtype': 16}
                direct_ipv6 = {'host': SITE_IP6_LINUX, 'port': WEB_PORT} if lab.has_ipv6 else None
                site_ip6 = SITE_IP6_LINUX if lab.has_ipv6 else None
                bait_ip = None
            else:
                direct_tcp = {'host': '1.1.1.1', 'port': 80, 'bait': True}
                direct_udp = None
                direct_dns = {'host': '1.1.1.1', 'port': 53, 'qtype': 1, 'qname': 'one.one.one.one'}
                direct_ipv6 = None
                site_ip6 = SITE_IP6_PUBLIC
                bait_ip = '1.1.1.1'

            # ============ PASS 1: Whole-computer VPN with Kill Switch ============
            say('=== PASS 1: Whole-computer VPN (--device --kill-switch) ===')

            # 1. Pre-VPN control
            snap0 = monitor.snapshot()
            ctrl = probe.call({
                'cmd': 'control', 'seq': 1,
                'direct_tcp': direct_tcp, 'direct_udp': direct_udp,
                'direct_dns': direct_dns, 'direct_ipv6': direct_ipv6,
            })
            time.sleep(0.6)
            snap1 = monitor.snapshot()
            d_ctrl = monitor.delta(snap0, snap1)
            say(f'control pre-VPN: results={ctrl["results"]} monitor_delta={d_ctrl["total"]} nft={d_ctrl["nft_total"]}')
            require(ctrl['results']['tcp']['ok'], f'pre-VPN direct TCP failed: {ctrl}')
            require(ctrl['results']['dns']['ok'], f'pre-VPN direct DNS failed: {ctrl}')
            if direct_udp:
                require(ctrl['results']['udp']['ok'], f'pre-VPN direct UDP failed: {ctrl}')
            if sys.platform != 'win32':
                require(d_ctrl['total'] > 0, 'packet monitor saw 0 packets during pre-VPN direct control')
            pass1_rows.append({
                'scene': 'No VPN (control)', 'status': 'PASS', 'ticks': 1, 'vpn': 0,
                'direct': d_ctrl['total'], 'ipv6': int(ctrl['results'].get('ipv6', {}).get('ok', False)),
                'return_s': None, 'note': f'monitor={d_ctrl["total"]}',
            })

            def record_scene(scene, start_snap, start_ticks, start_via, return_s=None, note=''):
                end_snap = assert_zero_direct(monitor, start_snap, scene)
                pr = probe.call({'cmd': 'snapshot'}, timeout=10)
                require(pr['counts']['direct_hits'] == 0,
                        f'LEAK in {scene}: probe direct_hits={pr["recent_direct"][:5]}')
                require(pr['counts']['ipv6_hits'] == 0,
                        f'LEAK in {scene}: probe ipv6_hits={pr["recent_ipv6_ok"][:5]}')
                require(pr['counts']['bait_hits'] == 0,
                        f'LEAK in {scene}: probe bait_hits={pr["recent_bait_ok"][:5]}')
                vpn_delta = (pr['counts']['tcp_via'] + pr['counts']['udp_via'] + pr['counts']['dns_via']) - start_via
                pass1_rows.append({
                    'scene': scene, 'status': 'PASS',
                    'ticks': pr['sent_ticks'] - start_ticks,
                    'vpn': vpn_delta, 'direct': 0, 'ipv6': pr['counts']['ipv6_hits'],
                    'return_s': return_s, 'note': note,
                })
                return end_snap, pr

            def via_sum(pr):
                return pr['counts']['tcp_via'] + pr['counts']['udp_via'] + pr['counts']['dns_via']

            try:
                # 2. Start real CLI whole-computer VPN with kill switch
                app = AppProcess(data_dir, ['up', '--device', '--kill-switch', '--strategy', 'fallback', '--json'])
                sess = wait_connected(data_dir, app)
                fw_ok, fw_info = monitor.firewall_active()
                say(f'VPN connected: current={sess.get("current")} fw_ok={fw_ok} ({fw_info})')
                require(fw_ok, f'kill switch firewall is NOT active: {fw_info}')

                base_snap = monitor.snapshot()
                probe.call({
                    'cmd': 'start_stream', 'start_seq': 1000, 'interval': 0.25,
                    'site_ip': SITE_IP, 'web_port': WEB_PORT, 'udp_port': UDP_PORT,
                    'dns_ip': SITE_IP, 'site_ip6': site_ip6, 'bait_ip': bait_ip,
                })

                # Scene: VPN connected
                t0 = time.monotonic()
                pr0 = probe.call({'cmd': 'snapshot'}, timeout=10)
                pr = wait_for_fresh_vpn(probe, 1001, timeout=25,
                                        check_fn=lambda: assert_zero_direct(monitor, base_snap, 'VPN connected'))
                base_snap, pr = record_scene('VPN connected', base_snap, pr0['sent_ticks'], via_sum(pr0),
                                             return_s=time.monotonic() - t0, note=f'fw={fw_ok}')

                # Scene: Server silent
                say('scene: Server silent')
                s_snap, s_ticks, s_via = base_snap, pr['sent_ticks'], via_sum(pr)
                peer.down_all()
                time.sleep(OUTAGE_WAIT)
                assert_zero_direct(monitor, s_snap, 'Server silent (down)')
                t_up = time.monotonic()
                peer.up_all()
                seq_mark = probe.call({'cmd': 'snapshot'})['sent_seq'] + 1
                wait_for_fresh_vpn(probe, seq_mark, timeout=RECOVERY_TIMEOUT,
                                   check_fn=lambda: assert_zero_direct(monitor, s_snap, 'Server silent (recovery)'))
                base_snap, pr = record_scene('Server silent', s_snap, s_ticks, s_via,
                                             return_s=time.monotonic() - t_up, note='down+up')

                # Scene: Core killed
                say('scene: Core killed')
                s_snap, s_ticks, s_via = base_snap, pr['sent_ticks'], via_sum(pr)
                core_pids, host_pids = mon.find_device_pids()
                require(len(core_pids) == 1, f'expected 1 core pid, got core={core_pids} host={host_pids}')
                t_kill = time.monotonic()
                mon.kill_hard(core_pids[0])
                seq_mark = probe.call({'cmd': 'snapshot'})['sent_seq'] + 1
                wait_for_fresh_vpn(probe, seq_mark, timeout=RECOVERY_TIMEOUT,
                                   check_fn=lambda: assert_zero_direct(monitor, s_snap, 'Core killed'))
                base_snap, pr = record_scene('Core killed', s_snap, s_ticks, s_via,
                                             return_s=time.monotonic() - t_kill, note=f'killed pid={core_pids[0]}')

                # Scene: Server switch (via running app control channel)
                say('scene: Server switch')
                s_snap, s_ticks, s_via = base_snap, pr['sent_ticks'], via_sum(pr)
                t_sw = time.monotonic()
                from proxy_workbench.unblock.service.service import Service
                svc = Service(data_dir)
                try:
                    cur = (svc.act({'action': 'state'})['session']['current'] or {}).get('id')
                    target_id = id_b if cur == id_a else id_a
                    target_label = 'server-b' if target_id == id_b else 'server-a'
                    sel = svc.act({'action': 'select', 'id': target_id})
                    require(sel.get('ok'), f'select failed: {sel}')
                finally:
                    svc.close()
                seq_mark = probe.call({'cmd': 'snapshot'})['sent_seq'] + 1
                wait_for_fresh_vpn(probe, seq_mark, required_kinds=('tcp', 'udp', 'dns'),
                                   server_label=target_label, timeout=RECOVERY_TIMEOUT,
                                   check_fn=lambda: assert_zero_direct(monitor, s_snap, 'Server switch'))
                base_snap, pr = record_scene('Server switch', s_snap, s_ticks, s_via,
                                             return_s=time.monotonic() - t_sw, note=f'to {target_label}')

                # Scene: Network off/on (2nd interface)
                say('scene: Network off/on (2nd if)')
                s_snap, s_ticks, s_via = base_snap, pr['sent_ticks'], via_sum(pr)
                lab.net_off()
                if sys.platform != 'linux':
                    peer.down_all()
                time.sleep(OUTAGE_WAIT)
                assert_zero_direct(monitor, s_snap, 'Network off')
                t_on = time.monotonic()
                lab.net_on()
                if sys.platform != 'linux':
                    peer.up_all()
                seq_mark = probe.call({'cmd': 'snapshot'})['sent_seq'] + 1
                wait_for_fresh_vpn(probe, seq_mark, timeout=RECOVERY_TIMEOUT,
                                   check_fn=lambda: assert_zero_direct(monitor, s_snap, 'Network on (recovery)'))
                base_snap, pr = record_scene('Network off/on (2nd if)', s_snap, s_ticks, s_via,
                                             return_s=time.monotonic() - t_on, note=lab.mode)

                # Scene: Sleep (process pause)
                say(f'scene: Sleep (process pause {sleep_seconds:.0f}s)')
                s_snap, s_ticks, s_via = base_snap, pr['sent_ticks'], via_sum(pr)
                core_pids, host_pids = mon.find_device_pids()
                paused_pids = [app.pid, *core_pids, *host_pids]
                try:
                    mon.pause_pids(paused_pids)
                    time.sleep(sleep_seconds)
                    assert_zero_direct(monitor, s_snap, 'Sleep (paused)')
                finally:
                    mon.resume_pids(paused_pids)
                    paused_pids = []
                t_wake = time.monotonic()
                seq_mark = probe.call({'cmd': 'snapshot'})['sent_seq'] + 1
                wait_for_fresh_vpn(probe, seq_mark, timeout=RECOVERY_TIMEOUT,
                                   check_fn=lambda: assert_zero_direct(monitor, s_snap, 'Sleep (wake recovery)'))
                base_snap, pr = record_scene('Sleep (process pause)', s_snap, s_ticks, s_via,
                                             return_s=time.monotonic() - t_wake, note=f'{sleep_seconds:.0f}s paused')

                # Scene: App killed (kill -9)
                say('scene: App killed (kill -9)')
                s_snap, s_ticks, s_via = base_snap, pr['sent_ticks'], via_sum(pr)
                t_app_kill = time.monotonic()
                app.kill()
                app = None
                t_core_dead = None
                t_host_dead = None
                deadline = t_app_kill + 25.0
                while time.monotonic() < deadline:
                    c_pids, h_pids = mon.find_device_pids()
                    if not c_pids and t_core_dead is None:
                        t_core_dead = time.monotonic()
                        # Check 0 leaks right up to when core exited (kill switch was closed during teardown).
                        assert_zero_direct(monitor, s_snap, 'App killed (until core exit)')
                    if not h_pids and t_host_dead is None and t_core_dead is not None:
                        t_host_dead = time.monotonic()
                    if not c_pids and not h_pids:
                        break
                    time.sleep(0.05)
                require(t_core_dead is not None, 'core did not exit after app kill -9')
                probe.call({'cmd': 'stop_stream'}, timeout=10)
                ok_rest, probs, _ = mon.is_cleanly_restored(before)
                require(ok_rest, f'not cleanly restored after app kill -9: {probs}')
                pass1_rows.append({
                    'scene': 'App killed (kill -9)', 'status': 'PASS',
                    'ticks': 0, 'vpn': 0, 'direct': 0, 'ipv6': 0,
                    'return_s': (t_host_dead or t_core_dead) - t_app_kill,
                    'note': f'core={t_core_dead - t_app_kill:.2f}s restored',
                })

                # Reconnect for Normal disconnect scene
                say('scene: Reconnect & Normal disconnect')
                app = AppProcess(data_dir, ['up', '--device', '--kill-switch', '--strategy', 'fallback', '--json'])
                wait_connected(data_dir, app)
                fw_ok2, fw_info2 = monitor.firewall_active()
                require(fw_ok2, f'firewall not active after reconnect: {fw_info2}')
                base_snap = monitor.snapshot()
                probe.call({
                    'cmd': 'start_stream', 'start_seq': 50000, 'interval': 0.25,
                    'site_ip': SITE_IP, 'web_port': WEB_PORT, 'udp_port': UDP_PORT,
                    'dns_ip': SITE_IP, 'site_ip6': site_ip6, 'bait_ip': bait_ip,
                })
                pr0 = probe.call({'cmd': 'snapshot'}, timeout=10)
                wait_for_fresh_vpn(probe, 50001, timeout=25,
                                   check_fn=lambda: assert_zero_direct(monitor, base_snap, 'Reconnect'))
                assert_zero_direct(monitor, base_snap, 'Before disconnect')
                probe.call({'cmd': 'stop_stream'}, timeout=10)
                t_disc = time.monotonic()
                d_code, d_res, d_out = cli_json(data_dir, 'down', timeout=45)
                require(d_code == 0, f'unblock down failed: {d_out[-400:]}')
                app.wait(timeout=30)
                app = None
                ok_rest, probs, _ = mon.is_cleanly_restored(before)
                require(ok_rest, f'not cleanly restored after normal disconnect: {probs}')
                pass1_rows.append({
                    'scene': 'Normal disconnect', 'status': 'PASS',
                    'ticks': 0, 'vpn': 0, 'direct': 0, 'ipv6': 0,
                    'return_s': time.monotonic() - t_disc, 'note': 'restored',
                })
            finally:
                if paused_pids:
                    mon.resume_pids(paused_pids)
                with suppress(Exception):
                    probe.call({'cmd': 'stop_stream'}, timeout=5)
                if app is not None and app.poll() is None:
                    with suppress(Exception):
                        cli_json(data_dir, 'down', timeout=15)
                    with suppress(subprocess.TimeoutExpired):
                        app.wait(10)
                    if app.poll() is None:
                        app.kill()
                    app = None

            # Windows ETL audit for Pass 1 (all protected traffic)
            if sys.platform == 'win32':
                etl_hits = monitor.finalize_windows_capture('pass1')
                if etl_hits:
                    raise RuntimeError(
                        f'LEAK in Windows pktmon ETL (Pass 1): {len(etl_hits)} outgoing hits:\n  '
                        + '\n  '.join(etl_hits[:15])
                    )

            # Post-disconnect control
            post_ctrl = probe.call({
                'cmd': 'control', 'seq': 99999,
                'direct_tcp': direct_tcp, 'direct_udp': direct_udp,
                'direct_dns': direct_dns, 'direct_ipv6': direct_ipv6,
            })
            say(f'control post-VPN: results={post_ctrl["results"]}')
            require(post_ctrl['results']['tcp']['ok'], f'post-VPN direct TCP failed: {post_ctrl}')
            require(post_ctrl['results']['dns']['ok'], f'post-VPN direct DNS failed: {post_ctrl}')
            if direct_udp:
                require(post_ctrl['results']['udp']['ok'], f'post-VPN direct UDP failed: {post_ctrl}')
            pass1_rows.append({
                'scene': 'After disconnect (ctrl)', 'status': 'PASS', 'ticks': 1, 'vpn': 0,
                'direct': 1, 'ipv6': int(post_ctrl['results'].get('ipv6', {}).get('ok', False)),
                'return_s': None, 'note': 'direct restored',
            })

            print('\n=== PASS 1 TABLE (Whole-computer VPN + kill switch) ===', flush=True)
            print(mon.format_scene_table(pass1_rows), flush=True)
            summary['pass1'] = pass1_rows

            # ============ PASS 2: System proxy (--system-proxy) ============
            say('\n=== PASS 2: System proxy (--system-proxy) ===')
            if sys.platform == 'win32':
                lab.ensure_windows_wininet()
                monitor.restart_windows_capture('pass2')
            sp_before = monitor.snapshot()
            sp_app = AppProcess(data_dir, ['up', '--system-proxy', '--strategy', 'fallback'])
            try:
                sp_sess = wait_connected(data_dir, sp_app, timeout=45)
                time.sleep(1.5)
                _, sp_status_text = cli_text(data_dir, 'status')
                port = sp_sess.get('port')
                os_proxy_on = bool(sp_sess.get('system_proxy'))
                say(f'system-proxy connected: port={port} system_proxy_flag={os_proxy_on}')
                sp_after_obs = mon.observe_machine()
                sp_req = {
                    'cmd': 'sysproxy_probe', 'seq': 200000,
                    'http_proxy': f'http://127.0.0.1:{port}' if port else None,
                    'site_url': f'http://{SITE_HOST}:{WEB_PORT}/{200000:08x}',
                    'raw_tcp': direct_tcp,
                    'raw_udp': direct_udp,
                    'raw_dns': direct_dns,
                    'sys_dns_name': 'one.one.one.one' if sys.platform != 'linux' else f'{200000:08x}.{ZONE}',
                    'raw_ipv6': direct_ipv6,
                }
                sp_res = probe.call(sp_req, timeout=25)
                sp_after = monitor.snapshot()
                sp_delta = monitor.delta(sp_before, sp_after)
                if sys.platform == 'win32':
                    sp_etl = monitor.finalize_windows_capture('pass2')
                else:
                    sp_etl = []
                app_text = sp_app.output()
            finally:
                with suppress(Exception):
                    cli_json(data_dir, 'down', timeout=30)
                with suppress(subprocess.TimeoutExpired):
                    sp_app.wait(15)
                if sp_app.poll() is None:
                    sp_app.kill()

            print('\n--- Pass 2: What went through VPN vs DIRECT ---', flush=True)
            for name, info in sp_res.get('rows', {}).items():
                way = 'VPN' if info['via'] else ('DIRECT' if info['direct'] else 'blocked/none')
                print(f'  {name:<18} -> {way:<12} ({info["detail"]})', flush=True)
            print(f'  real-NIC monitor delta: {sp_delta["total"]} (nft={sp_delta["nft_total"]})', flush=True)
            if sp_etl:
                print(f'  windows pktmon ETL outgoing hits: {len(sp_etl)}', flush=True)
            print('\n--- Pass 2: What Proxy Workbench told the user ---', flush=True)
            print(app_text.strip() or '(no output)', flush=True)
            print('\n--- Pass 2: unblock status ---', flush=True)
            print(sp_status_text.strip(), flush=True)

            summary['pass2'] = {
                'system_proxy_applied': os_proxy_on,
                'port': port,
                'probes': sp_res.get('rows', {}),
                'monitor_delta': sp_delta['total'],
                'app_output': app_text,
                'status_text': sp_status_text,
                'os_proxy_state': sp_after_obs.get('os_proxy', ''),
            }

            summary['ok'] = True
            if report_dir:
                (report_dir / 'summary.json').write_text(
                    json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
            say('ALL DESKTOP LEAK CHECKS PASSED')
            return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report-dir', type=Path, default=None)
    parser.add_argument('--archive', type=Path, default=None)
    parser.add_argument('--sleep-seconds', type=float, default=SLEEP_SECONDS)
    args = parser.parse_args()
    try:
        run_all(report_dir=args.report_dir, archive=args.archive, sleep_seconds=args.sleep_seconds)
    except Exception as exc:
        print(f'DESKTOP LEAK CHECK FAILED: {type(exc).__name__}: {exc}', file=sys.stderr, flush=True)
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()
