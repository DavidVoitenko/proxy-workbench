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
from collections import deque
from contextlib import ExitStack, suppress
import faulthandler
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.device import leak_monitor as mon  # noqa: E402
from tests.device.leak_peer import (  # noqa: E402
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

class JsonProcess:
    """One bounded reply per command, shared by the probe and the isolated peer."""

    def __init__(self, argv, **kwargs):
        self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, bufsize=1, **kwargs)
        self._errors = deque(maxlen=32)
        self._stderr_thread = threading.Thread(target=self._drain_stderr, daemon=True)
        self._stderr_thread.start()

    def _drain_stderr(self):
        for line in iter(lambda: self.proc.stderr.readline(2048), ''):
            self._errors.append(line.rstrip())

    def _read(self, timeout, command):
        result = queue.Queue(maxsize=1)

        def read_one():
            result.put(self.proc.stdout.readline(2 * 1024 * 1024))

        reader = threading.Thread(target=read_one, daemon=True)
        reader.start()
        try:
            line = result.get(timeout=timeout)
        except queue.Empty:
            self.proc.kill()
            self.proc.wait(5)
            reader.join(2)
            raise RuntimeError(f'{command} timed out after {timeout}s') from None
        reader.join(2)
        require(line.endswith('\n'), f'incomplete {command} reply: {list(self._errors)[-4:]}')
        reply = json.loads(line)
        require(isinstance(reply, dict), f'bad {command} reply')
        return reply

    def call(self, req, timeout=15):
        self.proc.stdin.write(json.dumps(req) + '\n')
        self.proc.stdin.flush()
        result = self._read(timeout, req['cmd'])
        require(result.get('ok') is True, f'{req["cmd"]} failed: {result.get("error", "")}')
        return result

    def _close(self, command):
        if self.proc.poll() is None:
            with suppress(Exception):
                self.call({'cmd': command}, timeout=5)
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(5)
        self._stderr_thread.join(2)
        for pipe in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            with suppress(OSError):
                pipe.close()


class ProbeClient(JsonProcess):
    def __init__(self, *, as_nobody=False):
        self.uid = None
        self._probe_dir = None
        base = HERE
        kwargs = {}
        try:
            if as_nobody and sys.platform == 'linux':
                import pwd
                pw = pwd.getpwnam('nobody')
                self.uid = pw.pw_uid
                self._probe_dir = tempfile.TemporaryDirectory(prefix='pwb-probe-')
                base = Path(self._probe_dir.name)
                base.chmod(0o755)
                for name in ('leak_probe.py', 'leak_peer.py'):
                    shutil.copyfile(HERE / name, base / name)
                    (base / name).chmod(0o644)
                kwargs.update(user=pw.pw_uid, group=pw.pw_gid, extra_groups=[], cwd=str(base))
            super().__init__([sys.executable, '-B', str(base / 'leak_probe.py')], **kwargs)
            self.pid = self.call({'cmd': 'ping'}, timeout=10)['pid']
        except BaseException:
            self.close()
            raise

    def close(self):
        try:
            if hasattr(self, 'proc'):
                self._close('quit')
        finally:
            if self._probe_dir:
                self._probe_dir.cleanup()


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
        try:
            self._run(self.peer.__aenter__())
        except BaseException:
            self.close()
            raise
        self.ports = dict(self.peer.ports)
        self.links = self.peer.links()

    def _run(self, coro, timeout=20):
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout)

    def silence(self):
        self._run(self.peer.silence())

    def down_all(self):
        self._run(self.peer.down_all())

    def up_all(self):
        self._run(self.peer.up_all())

    def stats(self, since=0):
        rows, total = self.peer.events_since(since)
        return {'rows': rows, 'total': total, 'summary': self.peer.summary(), 'failure': self.peer.failure}

    def close(self):
        with suppress(Exception):
            self._run(self.peer.close(), timeout=10)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(5)
        if not self._thread.is_alive():
            self._loop.close()


class NetnsPeerController(JsonProcess):
    """Standalone leak_peer.py running inside Linux netns `pwb-site`."""

    def __init__(self, work_dir, *, has_ipv6=True):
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
        if has_ipv6:
            argv += ['--direct-ip6', SITE_IP6_LINUX]
        super().__init__(argv)
        try:
            info = self._read(25, 'peer startup')
            require(info.get('event') == 'ready', 'peer did not start')
            self.root_path = Path(info['root_path'])
            self.cert_sha1 = info['cert_sha1']
            self.ports = info['ports']
            self.links = info['links']
        except BaseException:
            self.close()
            raise

    def silence(self):
        self.call({'cmd': 'silence'})

    def down_all(self):
        self.call({'cmd': 'down_all'})

    def up_all(self):
        self.call({'cmd': 'up_all'})

    def stats(self, since=0):
        return self.call({'cmd': 'stats', 'since': since})

    def close(self):
        self._close('stop')


# ---------------------------------------------------------------- CLI runner

class AppProcess:
    """Runs the real `python -B -m proxy_workbench unblock --data <dir> up ...` process."""

    def __init__(self, data_dir, args, *, identity=None):
        self.identity = identity or {}
        self.data_dir = Path(data_dir)
        self.argv = [sys.executable, '-B', '-m', 'proxy_workbench', 'unblock', '--data', str(data_dir), *args]
        self.lines = deque(maxlen=200)
        self.started = threading.Event()
        self._lock = threading.Lock()
        self.proc = subprocess.Popen(
            self.argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            **self.identity,
        )
        self.pid = self.proc.pid
        self._reader = threading.Thread(target=self._drain, daemon=True)
        self._reader.start()

    def _drain(self):
        assert self.proc.stdout is not None
        for line in iter(lambda: self.proc.stdout.readline(65536), ''):
            with self._lock:
                self.lines.append(line.rstrip('\r\n'))
                self.started.set()
        self.proc.stdout.close()
        self.started.set()

    def output(self):
        with self._lock:
            return '\n'.join(self.lines)

    def poll(self):
        return self.proc.poll()

    def wait(self, timeout=30):
        code = self.proc.wait(timeout=timeout)
        self._reader.join(2)
        return code

    def kill(self):
        self.proc.kill()
        self.wait(10)


def cli_json(data_dir, *args, timeout=60, identity=None):
    argv = [sys.executable, '-B', '-m', 'proxy_workbench', 'unblock', '--data', str(data_dir), *args, '--json']
    code, out = mon.run_cmd(argv, timeout=timeout, **(identity or {}))
    data = None
    for line in reversed(out.splitlines()):
        line = line.strip()
        if line.startswith('{') and line.endswith('}'):
            with suppress(ValueError):
                data = json.loads(line)
                break
    return code, data, out


def cli_text(data_dir, *args, timeout=30, identity=None):
    argv = [sys.executable, '-B', '-m', 'proxy_workbench', 'unblock', '--data', str(data_dir), *args]
    return mon.run_cmd(argv, timeout=timeout, **(identity or {}))


def wait_connected(data_dir, app, timeout=RECOVERY_TIMEOUT):
    deadline = time.monotonic() + timeout
    # A status call before up owns the service can itself claim the data folder.
    require(app.started.wait(timeout), 'unblock up did not produce a status')
    last = None
    while time.monotonic() < deadline:
        if app.poll() is not None:
            raise RuntimeError(f'unblock up exited early ({app.poll()}): {app.output()[-1000:]}')
        code, data, out = cli_json(data_dir, 'status', timeout=10, identity=app.identity)
        if data and data.get('session'):
            sess = data['session']
            last = sess
            if sess.get('phase') == 'connected' and (
                    '--system-proxy' not in app.argv or sess.get('system_proxy') is not None):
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


def via_sum(pr):
    return sum(pr['counts'][key] for key in ('tcp_via', 'udp_via', 'dns_via', 'ipv6_via'))


def direct_control(probe, monitor, targets, *, after):
    name = 'After disconnect (ctrl)' if after else 'No VPN (control)'
    if after and sys.platform == 'win32':
        monitor.restart_windows_capture('control-post')
    start = monitor.snapshot()
    result = probe.call(dict(targets, cmd='control', seq=99999 if after else 1), timeout=25)
    say(f'{name}: {result}')
    require(result.get('ok'), f'control failed: {result}')
    for kind in ('tcp', 'udp', 'dns', 'ipv6'):
        if targets.get('direct_' + kind):
            require(result['results'][kind]['ok'], f'{name} direct {kind} failed: {result}')
    if sys.platform == 'win32':
        packets = monitor.finalize_windows_capture('control-post' if after else 'control-pre')
    else:
        deadline = time.monotonic() + 5
        while True:
            delta = monitor.delta(start, monitor.snapshot())
            packets = delta['samples']
            if (all(any(f" > {t['host']}.{t['port']}:" in pkt for pkt in packets)
                    for t in targets.values() if t) or time.monotonic() >= deadline):
                break
            time.sleep(0.05)
        if sys.platform == 'linux':
            require(delta['nft_total'] > 0, 'nft monitor missed direct control')
    check_control_packets(packets, targets)
    return dict(scene=name, status='PASS', ticks=1, vpn=0, direct=len(packets),
                ipv6=int(bool(targets.get('direct_ipv6'))), return_s=None, note='direct control')


def check_control_packets(packets, targets):
    for kind, target in targets.items():
        if target:
            address = f" > {target['host']}.{target['port']}:"
            require(any(address in pkt for pkt in packets),
                    f'monitor missed {kind} control ({address.strip()})')


def during_outage(probe, monitor, baseline, scene, seconds):
    start = probe.call({'cmd': 'snapshot'})
    time.sleep(seconds)
    end = probe.call({'cmd': 'snapshot'})
    require(end['sent_ticks'] > start['sent_ticks']
            and end['counts']['ipv6_attempts'] > start['counts']['ipv6_attempts'],
            f'no continuous traffic during {scene}')
    assert_zero_direct(monitor, baseline, scene)


def check_end_packets(packets, cutoff, scene, *, windows, scenes=()):
    # Both CLI down and loss of its control channel end the session. The helper
    # stops the last core before releasing the firewall. Later packets are controls.
    protected = (mon.pktmon_hits_before if windows else mon.samples_before)(packets, cutoff)
    if windows:
        pending = [row for row in scenes if row['status'] == 'PENDING']
        for packet in protected:
            ts = mon.parse_pktmon_timestamp(packet)
            if ts is not None:
                for row in pending:
                    if ts <= row['end_epoch']:
                        row['direct'] += 1
                        break
        for row in pending:
            row['status'] = 'FAIL' if row['direct'] else 'PASS'
        failures = [row['scene'] for row in pending if row['direct']]
        if failures:
            scene = ', '.join(failures)
    require(not protected, f'LEAK during {scene} through core exit: {len(protected)} packets {protected[:5]}')


def finish_session(app, probe, monitor, baseline, previous, before, *, normal, scenes=()):
    scene = 'Normal disconnect' if normal else 'App killed (kill -9)'
    say(f'scene: {scene}')
    cores, hosts = mon.find_device_pids()
    require(len(cores) == 1 and hosts, f'expected a core and helper before {scene}: {cores} {hosts}')
    wait_for_fresh_vpn(probe, previous['sent_seq'] + 1,
                       check_fn=lambda: assert_zero_direct(monitor, baseline, scene))
    request = None
    started = time.monotonic()
    try:
        if normal:
            request = AppProcess(app.data_dir, ['down', '--json'])
        else:
            app.proc.kill()
        while mon.pid_alive(cores[0]):
            require(time.monotonic() - started < 45, f'core did not exit after {scene}')
            time.sleep(0.005)
        cutoff = time.time()
        core_elapsed = time.monotonic() - started
        if request:
            require(request.wait(30) == 0, f'unblock down failed: {request.output()[-400:]}')
        app.wait(30)
    finally:
        if request and request.poll() is None:
            request.kill()
    ok, problems, _ = mon.wait_cleanly_restored(before)
    require(ok, f'not restored after {scene}: {problems}')
    final = probe.call({'cmd': 'stop_stream'}, timeout=15)
    require(final['sent_ticks'] > previous['sent_ticks'], f'probe stopped during {scene}')
    for name in ('recent_direct', 'recent_ipv6_ok', 'recent_bait_ok'):
        if any(reply['at'] <= started + core_elapsed for reply in final.get(name, ())):
            raise RuntimeError(f'LEAK: direct reply before core exit during {scene}')
    if sys.platform == 'win32':
        # The same capture covers all scenes, with no gaps during pktmon restarts.
        packets = monitor.finalize_windows_capture('pass1-reconnect' if normal else 'pass1-main')
    else:
        packets = monitor.delta(baseline, monitor.snapshot())['samples']
    check_end_packets(packets, cutoff, scene, windows=sys.platform == 'win32', scenes=scenes)
    return dict(scene=scene, status='PASS', ticks=final['sent_ticks'] - previous['sent_ticks'],
                vpn=via_sum(final) - via_sum(previous), direct=0,
                ipv6=final['counts']['ipv6_attempts'] - previous['counts']['ipv6_attempts'],
                return_s=time.monotonic() - started,
                note=f'core exit {core_elapsed:.3f}s, {len(packets)} packets after exit')


def attribute_packets(rows, packets, request):
    """A datagram can get out even if no answer comes back. A cached DNS answer proves no route."""
    for kind in ('raw_tcp', 'raw_udp', 'raw_dns', 'raw_ipv6', 'system_dns'):
        if kind == 'system_dns':
            marker = f"{request['seq']:08x}.{ZONE}".lower()
        else:
            target = request[kind]
            marker = f" > {target['host']}.{target['port']}:"
        count = sum(marker in packet.lower() for packet in packets)
        row = rows[kind]
        row['packets'] = count
        if count:
            row['direct'] = True
            row['detail'] += f' ({count} direct packets)'


# ---------------------------------------------------------------- main exercise

def run_all(report_dir=None, archive=None, sleep_seconds=SLEEP_SECONDS):
    faulthandler.enable(file=sys.stderr)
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

    with tempfile.TemporaryDirectory(prefix='pwb-leakpc-', dir=os.environ['RUNNER_TEMP']) as work:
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
                peer = NetnsPeerController(work_path, has_ipv6=lab.has_ipv6)
            else:
                peer = LocalPeerController(work_path)
            stack.callback(peer.close)
            say(f'peer ready: ports={peer.ports}')

            stack.enter_context(mon.TrustedCA(peer.root_path, peer.cert_sha1))
            say('throwaway root CA trusted')

            probe = ProbeClient(as_nobody=(sys.platform == 'linux'))
            stack.callback(probe.close)
            say(f'probe process started: pid={probe.pid}, uid={probe.uid}')

            # Keep raw packet captures inside the disposable lab, out of uploaded artifacts.
            monitor = stack.enter_context(mon.PacketMonitor(lab, report_dir=work_path, probe_uid=probe.uid))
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

            def dump_diagnostics(exc):
                parts = [f'ERROR: {type(exc).__name__}: {exc}']
                if app is not None:
                    with suppress(Exception):
                        parts.append('--- app output ---\n' + app.output()[-2000:])
                with suppress(Exception):
                    st = peer.stats()
                    parts.append(f'--- peer summary ---\n{st.get("summary", "")}\nfailure={st.get("failure", "")}')
                with suppress(Exception):
                    parts.append(f'--- firewall_active ---\n{monitor.firewall_active()}')
                with suppress(Exception):
                    parts.append(f'--- monitor snapshot ---\n{json.dumps(monitor.snapshot(), default=str)[:2000]}')
                with suppress(Exception):
                    parts.append(f'--- observe_machine ---\n{json.dumps(mon.observe_machine(), default=str)[:2000]}')
                pkt_diag = getattr(monitor, 'last_pktmon_diag', '')
                if pkt_diag:
                    parts.append(f'--- last_pktmon_diag ---\n{pkt_diag}')
                text = '\n'.join(parts)
                print('\n=== FAILURE DIAGNOSTICS ===\n' + text + '\n=== END DIAGNOSTICS ===', flush=True)
                if report_dir:
                    with suppress(OSError):
                        (report_dir / 'diagnostics.txt').write_text(text, encoding='utf-8')

            try:
                # ============ PASS 1: Whole-computer VPN with Kill Switch ============
                say('=== PASS 1: Whole-computer VPN (--device --kill-switch) ===')

                targets = dict(direct_tcp=direct_tcp, direct_udp=direct_udp, direct_dns=direct_dns,
                               direct_ipv6=direct_ipv6)
                pass1_rows.append(direct_control(probe, monitor, targets, after=False))
                summary['ipv6_direct_control'] = bool(direct_ipv6)
                if not direct_ipv6:
                    say('IPv6 attempts monitored, no known working external IPv6 control on this runner')

                last_ipv6 = 0

                def record_scene(scene, start_snap, start_ticks, start_via, return_s=None, note=''):
                    nonlocal last_ipv6
                    end_snap = assert_zero_direct(monitor, start_snap, scene)
                    pr = probe.call({'cmd': 'snapshot'}, timeout=10)
                    require(pr['counts']['direct_hits'] == 0,
                            f'LEAK in {scene}: probe direct_hits={pr["recent_direct"][:5]}')
                    require(pr['counts']['ipv6_hits'] == 0,
                            f'LEAK in {scene}: probe ipv6_hits={pr["recent_ipv6_ok"][:5]}')
                    require(pr['counts']['bait_hits'] == 0,
                            f'LEAK in {scene}: probe bait_hits={pr["recent_bait_ok"][:5]}')
                    vpn_delta = via_sum(pr) - start_via
                    require(pr['sent_ticks'] > start_ticks, f'no probes during {scene}')
                    attempts = pr['counts']['ipv6_attempts']
                    ipv6 = attempts - last_ipv6 if start_ticks else attempts
                    last_ipv6 = attempts
                    pass1_rows.append({
                        'scene': scene, 'status': 'PENDING' if sys.platform == 'win32' else 'PASS',
                        'end_epoch': time.time(),
                        'ticks': pr['sent_ticks'] - start_ticks,
                        'vpn': vpn_delta, 'direct': 0, 'ipv6': ipv6,
                        'return_s': return_s, 'note': note,
                    })
                    return end_snap, pr

                try:
                    # 2. Start real CLI whole-computer VPN with kill switch
                    app = AppProcess(data_dir, ['up', '--device', '--kill-switch', '--strategy', 'fallback', '--json'])
                    sess = wait_connected(data_dir, app)
                    fw_ok, fw_info = monitor.firewall_active()
                    say(f'VPN connected: current={sess.get("current")} fw_ok={fw_ok} ({fw_info})')
                    require(fw_ok, f'kill switch firewall is NOT active: {fw_info}')

                    if sys.platform == 'win32':
                        monitor.restart_windows_capture('pass1-main')
                    base_snap = monitor.snapshot()
                    probe.call({
                        'cmd': 'start_stream', 'start_seq': 1000, 'interval': 0.25,
                        'site_ip': SITE_IP, 'web_port': WEB_PORT, 'udp_port': UDP_PORT,
                        'dns_ip': SITE_IP, 'site_ip6': site_ip6, 'bait_ip': bait_ip,
                    })

                    # Scene: VPN connected
                    t0 = time.monotonic()
                    pr = wait_for_fresh_vpn(probe, 1001, timeout=25,
                                            check_fn=lambda: assert_zero_direct(monitor, base_snap, 'VPN connected'))
                    base_snap, pr = record_scene('VPN connected', base_snap, 0, 0,
                                                 return_s=time.monotonic() - t0, note=f'fw={fw_ok}')

                    # Scene: Server silent
                    say('scene: Server silent')
                    s_snap, s_ticks, s_via = base_snap, pr['sent_ticks'], via_sum(pr)
                    peer.silence()
                    during_outage(probe, monitor, s_snap, 'Server silent (down)', OUTAGE_WAIT)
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
                    during_outage(probe, monitor, s_snap, 'Network off', OUTAGE_WAIT)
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
                    require(len(core_pids) == 1 and host_pids, 'missing core or helper before pause')
                    paused_pids = [app.pid, *core_pids, *host_pids]
                    try:
                        mon.pause_pids(paused_pids)
                        during_outage(probe, monitor, s_snap, 'Sleep (paused)', sleep_seconds)
                    finally:
                        mon.resume_pids(paused_pids)
                        paused_pids = []
                    t_wake = time.monotonic()
                    seq_mark = probe.call({'cmd': 'snapshot'})['sent_seq'] + 1
                    wait_for_fresh_vpn(probe, seq_mark, timeout=RECOVERY_TIMEOUT,
                                       check_fn=lambda: assert_zero_direct(monitor, s_snap, 'Sleep (wake recovery)'))
                    base_snap, pr = record_scene('Sleep (process pause)', s_snap, s_ticks, s_via,
                                                 return_s=time.monotonic() - t_wake, note=f'{sleep_seconds:.0f}s paused')

                    pass1_rows.append(finish_session(app, probe, monitor, base_snap, pr, before,
                                                     normal=False, scenes=pass1_rows))
                    app = None

                    # Reconnect for Normal disconnect scene
                    say('scene: Reconnect & Normal disconnect')
                    app = AppProcess(data_dir, ['up', '--device', '--kill-switch', '--strategy', 'fallback', '--json'])
                    wait_connected(data_dir, app)
                    fw_ok2, fw_info2 = monitor.firewall_active()
                    require(fw_ok2, f'firewall not active after reconnect: {fw_info2}')
                    if sys.platform == 'win32':
                        monitor.restart_windows_capture('pass1-reconnect')
                    base_snap = monitor.snapshot()
                    probe.call({
                        'cmd': 'start_stream', 'start_seq': 50000, 'interval': 0.25,
                        'site_ip': SITE_IP, 'web_port': WEB_PORT, 'udp_port': UDP_PORT,
                        'dns_ip': SITE_IP, 'site_ip6': site_ip6, 'bait_ip': bait_ip,
                    })
                    wait_for_fresh_vpn(probe, 50001, timeout=25,
                                       check_fn=lambda: assert_zero_direct(monitor, base_snap, 'Reconnect'))
                    base_snap, pr = record_scene('Reconnected', base_snap, 0, 0)
                    pass1_rows.append(finish_session(app, probe, monitor, base_snap, pr, before,
                                                     normal=True, scenes=pass1_rows))
                    app = None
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

                pass1_rows.append(direct_control(probe, monitor, targets, after=True))

                print('\n=== PASS 1 TABLE (Whole-computer VPN + kill switch) ===', flush=True)
                print('VPN = tagged replies, Direct = packets, IPv6 = attempts. End rows count direct packets '
                      'up to core exit and list later packets separately.', flush=True)
                print(mon.format_scene_table(pass1_rows), flush=True)
                summary['pass1'] = pass1_rows

                # ============ PASS 2: System proxy (--system-proxy) ============
                say('\n=== PASS 2: System proxy (--system-proxy) ===')
                if sys.platform == 'win32':
                    lab.ensure_windows_wininet()
                    monitor.restart_windows_capture('pass2')
                identity = mon.desktop_user(stack, data_dir)
                proxy_before = mon.desktop_proxy(identity)
                sp_before = monitor.snapshot()
                sp_app = AppProcess(data_dir, ['up', '--system-proxy', '--strategy', 'fallback'],
                                    identity=identity)
                app = sp_app
                try:
                    sp_sess = wait_connected(data_dir, sp_app, timeout=45)
                    status_code, sp_status_text = cli_text(data_dir, 'status', identity=identity)
                    require(status_code == 0, 'unblock status failed during system proxy test')
                    port = sp_sess.get('port')
                    os_proxy_on = bool(sp_sess.get('system_proxy'))
                    say(f'system-proxy connected: port={port} system_proxy_flag={os_proxy_on}')
                    active_proxy = mon.desktop_proxy(identity)
                    sp_req = {
                        'cmd': 'sysproxy_probe', 'seq': 200000,
                        'http_proxy': f'http://127.0.0.1:{port}' if port else None,
                        'site_url': f'http://{SITE_HOST}:{WEB_PORT}/{200000:08x}',
                        'raw_tcp': direct_tcp,
                        'raw_udp': direct_udp or {'host': SITE_IP, 'port': UDP_PORT},
                        'raw_dns': direct_dns,
                        'sys_dns_name': f'{200000:08x}.{ZONE}.',
                        'raw_ipv6': direct_ipv6 or {'host': site_ip6, 'port': WEB_PORT},
                    }
                    sp_res = probe.call(sp_req, timeout=45)
                    require(sp_res.get('ok'), f'system probe failed: {sp_res}')
                    sp_after = monitor.snapshot()
                    sp_delta = monitor.delta(sp_before, sp_after)
                    if sys.platform == 'win32':
                        observed = monitor.finalize_windows_capture('pass2')
                    else:
                        observed = sp_delta['samples']
                    attribute_packets(sp_res['rows'], observed, sp_req)
                    app_text = sp_app.output()
                finally:
                    try:
                        down_code, _, _ = cli_json(data_dir, 'down', timeout=30, identity=identity)
                        sp_app.wait(30)
                    finally:
                        if sp_app.poll() is None:
                            sp_app.kill()
                    app = None

                print('\n--- Pass 2: What went through VPN vs DIRECT ---', flush=True)
                for name, info in sp_res.get('rows', {}).items():
                    way = 'VPN' if info['via'] else ('DIRECT' if info['direct'] else 'unconfirmed')
                    print(f'  {name:<18} -> {way:<12} ({info["detail"]})', flush=True)
                print(f'  Probe pid={probe.pid}, direct packets on non-VPN adapters: {len(observed)}', flush=True)
                print('\n--- Pass 2: What Proxy Workbench told the user ---', flush=True)
                print(app_text.strip() or '(no output)', flush=True)
                print('\n--- Pass 2: unblock status ---', flush=True)
                print(sp_status_text.strip(), flush=True)

                summary['pass2'] = {
                    'system_proxy_applied': os_proxy_on,
                    'port': port,
                    'probes': sp_res.get('rows', {}),
                    'monitor_delta': len(observed),
                    'probe_pid': probe.pid,
                    'app_output': app_text,
                    'status_text': sp_status_text,
                    'desktop_proxy_confirmed': bool(port and str(port) in active_proxy),
                }
                require(down_code == 0, 'system proxy disconnect failed')
                require(mon.desktop_proxy(identity) == proxy_before, 'system proxy settings were not restored')
                require(os_proxy_on and active_proxy != proxy_before and '127.0.0.1' in active_proxy
                        and str(port) in active_proxy, 'system proxy was not set by the CLI')
                require(sp_res['rows']['proxy_aware_http']['via'], 'explicit proxy did not reach local site')
                require(observed, 'system proxy capture saw no direct control packets')

                failure = peer.stats().get('failure')
                require(not failure, f'local peer failed: {failure}')
                monitor.stop()
                summary['ok'] = True
                if report_dir:
                    (report_dir / 'summary.json').write_text(
                        json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
                say('ALL DESKTOP LEAK CHECKS PASSED')
                return summary
            except Exception as exc:
                if pass1_rows:
                    print(mon.format_scene_table(pass1_rows), flush=True)
                dump_diagnostics(exc)
                raise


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
