"""Verify Firefox and Chromium route through Proxy Workbench and restore settings on stop/kill/power-cut."""
from __future__ import annotations

import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.network import system_proxy as sp
from proxy_workbench.network import system_proxy_runtime as runtime
from proxy_workbench.network import system_proxy_watch as watch


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def _start_target_server() -> tuple[HTTPServer, int]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'DIRECT_TARGET_OK\n'
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = HTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_port


def _start_proxy_server(hits: list[str]) -> tuple[HTTPServer, int]:
    class ProxyHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            body = b'VIA_PROXY_OK\n'
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = HTTPServer(('127.0.0.1', 0), ProxyHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_port


def _probe_chromium(url: str) -> str:
    binary = shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome')
    if not binary:
        raise RuntimeError('chromium not installed')
    proc = subprocess.run(
        [binary, '--headless=new', '--no-sandbox', '--disable-gpu',
         '--host-resolver-rules=MAP pwb-target.invalid ~NOTFOUND', '--dump-dom', url],
        capture_output=True, text=True, timeout=30,
    )
    if proc.returncode != 0:
        raise RuntimeError(f'chromium exited {proc.returncode}: {proc.stderr[:400]}')
    return proc.stdout


def _probe_firefox(url: str, profile: Path, hits: list[str]) -> None:
    binary = shutil.which('firefox') or shutil.which('firefox-esr')
    if not binary:
        raise RuntimeError('firefox not installed')
    shot = profile / 'shot.png'
    try:
        subprocess.run(
            [binary, '--headless', '--no-remote', '--profile', str(profile), '--screenshot', str(shot), url],
            capture_output=True, text=True, timeout=30,
        )
    except subprocess.TimeoutExpired:
        if not any('pwb-target.invalid' in h for h in hits):
            raise


def _check_browsers(target_url: str, hits: list[str], desktop: str) -> None:
    hits.clear()
    chrome_out = _probe_chromium(target_url)
    if 'VIA_PROXY_OK' not in chrome_out or not any('pwb-target.invalid' in h for h in hits):
        raise RuntimeError(f'{desktop}: chromium did not route through proxy (hits={hits!r})')
    if desktop != 'KDE':
        # Debian firefox-esr reads GSettings (org.gnome.system.proxy), not KDE kioslaverc.
        hits.clear()
        with tempfile.TemporaryDirectory() as prof:
            _probe_firefox(target_url, Path(prof), hits)
        if not any('pwb-target.invalid' in h for h in hits):
            raise RuntimeError(f'{desktop}: firefox did not route through proxy (hits={hits!r})')


def _check_proxy_bypassed(target_url: str, hits: list[str], desktop: str, stage: str) -> None:
    hits.clear()
    try:
        chrome_out = _probe_chromium(target_url)
    except RuntimeError:
        # With proxy restored to off, pwb-target.invalid is mapped to ~NOTFOUND so Chromium fails resolution.
        chrome_out = ''
    if 'VIA_PROXY_OK' in chrome_out or any('pwb-target.invalid' in h for h in hits):
        raise RuntimeError(f'{desktop}: chromium still routed through proxy after {stage} (hits={hits!r})')


def _set_desktop_env(desktop: str) -> None:
    os.environ['XDG_CURRENT_DESKTOP'] = desktop
    os.environ.pop('PROXY_WORKBENCH_SYSTEM_PROXY', None)
    if desktop == 'KDE':
        os.environ['KDE_FULL_SESSION'] = 'true'
        os.environ['KDE_SESSION_VERSION'] = '5'
    else:
        os.environ.pop('KDE_FULL_SESSION', None)
        os.environ.pop('KDE_SESSION_VERSION', None)


def _run_session(desktop: str, target_url: str, proxy_port: int, hits: list[str], *, crash: bool) -> None:
    _set_desktop_env(desktop)
    adapter, ops = runtime.native()
    if not ops.write_supported:
        raise RuntimeError(f'{desktop}: operations not supported')
    stop = threading.Event()
    switch = sp.Switch(runtime.default_dir(), adapter, ops)

    def on_active():
        if not crash:
            _check_browsers(target_url, hits, desktop)
        else:
            os.kill(os.getpid(), signal.SIGKILL)
        stop.set()

    switch.run(
        proxy_port,
        probe=lambda p: sp.Gateway('fixture', '127.0.0.1', p, 1, True, False),
        stop=stop, confirmed=True, on_active=on_active, watch=watch.watch,
    )


def _check_desktop(desktop: str, target_url: str, proxy_port: int, hits: list[str]) -> None:
    _set_desktop_env(desktop)
    adapter, ops = runtime.native()
    if not ops.write_supported:
        raise RuntimeError(f'{desktop}: operations not supported')
    original_fields = dict(ops.read().fields)
    kde_file = Path.home() / '.config' / 'kioslaverc'
    kde_before = kde_file.read_bytes() if desktop == 'KDE' and kde_file.exists() else None

    # Normal disconnect
    _run_session(desktop, target_url, proxy_port, hits, crash=False)
    if (runtime.default_dir() / 'system-proxy-recovery.json').exists():
        raise RuntimeError(f'{desktop}: recovery journal left after clean stop')
    entry = runtime.linux_recovery_entry_path(create=False)
    if entry is not None and entry.exists():
        raise RuntimeError(f'{desktop}: autostart entry left after clean stop')
    if ops.read().fields != original_fields:
        raise RuntimeError(f'{desktop}: proxy settings did not return after clean stop')
    if kde_before is not None and kde_file.read_bytes() != kde_before:
        raise RuntimeError('KDE: kioslaverc changed after clean stop')
    _check_proxy_bypassed(target_url, hits, desktop, 'clean stop')

    # SIGKILL crash -> watcher restores (child runs only _run_session(crash=True), never recurses)
    child = subprocess.Popen([sys.executable, __file__, '--child-crash', desktop, target_url, str(proxy_port)])
    rc = child.wait(timeout=45)
    if rc != -signal.SIGKILL:
        raise RuntimeError(f'{desktop}: crash child did not die from SIGKILL (rc={rc})')
    deadline = time.monotonic() + 30
    while (runtime.default_dir() / 'system-proxy-recovery.json').exists():
        if time.monotonic() > deadline:
            raise RuntimeError(f'{desktop}: watcher did not restore after SIGKILL')
        time.sleep(0.1)
    if entry is not None and entry.exists():
        raise RuntimeError(f'{desktop}: autostart entry left after SIGKILL recovery')
    if ops.read().fields != original_fields:
        raise RuntimeError(f'{desktop}: proxy settings did not return after SIGKILL recovery')
    if kde_before is not None and kde_file.read_bytes() != kde_before:
        raise RuntimeError('KDE: kioslaverc changed after SIGKILL recovery')
    _check_proxy_bypassed(target_url, hits, desktop, 'SIGKILL recovery')

    # Simulated power cut -> one-time autostart entry restores and removes itself
    switch = sp.Switch(runtime.default_dir(), adapter, ops)
    with switch._guard():
        initial = ops.read()
        record = switch._record(initial, proxy_port, watch=hashlib.sha256(b'p').hexdigest())
        switch._save(record)
        if not ops.compare_exchange(initial, adapter.target(proxy_port)):
            raise RuntimeError(f'{desktop}: could not activate proxy for power-cut check')
    entry = runtime.linux_recovery_entry_path(create=False)
    if entry is None or not entry.is_file():
        raise RuntimeError(f'{desktop}: one-time recovery autostart entry was not created')
    if runtime.restore_after_power_loss(runtime.default_dir()) != 0:
        raise RuntimeError(f'{desktop}: power-cut restore failed')
    if (runtime.default_dir() / 'system-proxy-recovery.json').exists():
        raise RuntimeError(f'{desktop}: journal left after power-cut restore')
    if entry.exists():
        raise RuntimeError(f'{desktop}: autostart entry left after power-cut restore')
    if ops.read().fields != original_fields:
        raise RuntimeError(f'{desktop}: proxy settings did not return after power-cut recovery')
    if kde_before is not None and kde_file.read_bytes() != kde_before:
        raise RuntimeError('KDE: kioslaverc changed after power-cut recovery')
    _check_proxy_bypassed(target_url, hits, desktop, 'power-cut recovery')


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ['--child-crash']:
        desktop, target_url, port = args[1], args[2], int(args[3])
        _run_session(desktop, target_url, port, [], crash=True)
        return 0
    if not Path('/.dockerenv').exists():
        raise SystemExit('Run verify_browsers.py only inside an isolated desktop CI container.')
    target_server, target_port = _start_target_server()
    hits: list[str] = []
    proxy_server, proxy_port = _start_proxy_server(hits)
    # Non-loopback hostname forces browsers through the system proxy instead of bypassing 127.0.0.1.
    target_url = f'http://pwb-target.invalid:{target_port}/'
    try:
        for desktop in ('GNOME', 'X-Cinnamon', 'MATE', 'Pantheon', 'Unity', 'Budgie', 'KDE'):
            _check_desktop(desktop, target_url, proxy_port, hits)
            print(f'{desktop}: browsers, disconnect, SIGKILL, and power-cut verified', flush=True)
    finally:
        target_server.shutdown()
        proxy_server.shutdown()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
