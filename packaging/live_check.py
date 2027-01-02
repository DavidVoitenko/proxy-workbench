"""Nightly live checks against real public servers, phone engine, Docker VPN, and proxies.

    python packaging/live_check.py connect --executable proxy-workbench --out connect.json
    python packaging/live_check.py kill-switch --executable proxy-workbench --out kill_switch.json
    python packaging/live_check.py opens --engine /path/to/engine --out opens.json
    python packaging/live_check.py docker --image proxy-workbench:live --out docker.json
    python packaging/live_check.py proxies --executable proxy-workbench --out proxies.json
    python packaging/live_check.py summarize --parts-dir parts --out live.json --summary summary.md

Only the Python 3.11+ standard library is used so every CI job can run this script directly.
Every evaluation, parsing, retry, summary, and privacy decision lives in plain functions.
No server addresses, IPs, proxy links, or passwords are ever written to outputs or logs.
"""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import datetime
import http.client
import ipaddress
import json
import os
from pathlib import Path
import queue
import re
import secrets
import shutil
import signal
import socket
import ssl
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
import urllib.request

ROOT = Path(__file__).resolve().parents[1]

SCHEMA = 1
PART_NAMES = ('connect', 'kill_switch', 'opens', 'docker', 'proxies')
OPTIONAL_PART_NAMES = ('test_call',)
TEST_CALL_SAMPLE = 10
TEST_CALL_MIN_PASS = 1
CONNECT_PRESSES = 15
CONNECT_PARALLEL = 3
CONNECT_MIN_RATE = 0.60
OPENS_SERVICE_IDS = ('chatgpt', 'claude', 'gemini', 'copilot')
OPENS_MIN_NUMERATOR = 1
OPENS_MIN_DENOMINATOR = 3
PROXIES_SAMPLE_LINES = 60
PROXIES_MIN_PASSED = 1
ORDINARY_SITES = (
    'https://example.com/',
    'https://www.wikipedia.org/',
    'https://www.python.org/',
)
TRACE_URLS = (
    'https://1.1.1.1/cdn-cgi/trace',
    'https://www.cloudflare.com/cdn-cgi/trace',
)
FRESH_URLS = (
    'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt',
    'https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/fresh.txt',
    'https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.txt',
)
PROXIES_URLS = (
    'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.txt',
    'https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/proxies.txt',
    'https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt',
)

_IPV4_RE = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')
_IPV6_CANDIDATE_RE = re.compile(r'(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![0-9A-Fa-f:])')
_URI_SCHEME_RE = re.compile(
    r'\b(?:vless|vmess|trojan|ss|ssr|hysteria2|tuic|wireguard|anytls|socks4|socks5|http|https)://',
    re.IGNORECASE,
)
_SENSITIVE_MARKERS = ('proxy-authorization', 'proxy_workbench_vpn_password')
_SUMMARY_EN_RE = re.compile(r'Checked\s+(\d+)/(\d+);\s*matching\s+(\d+);\s*saved\s+(\d+)')
_SUMMARY_RU_RE = re.compile(r'Проверено\s+(\d+)/(\d+);\s*подходят\s+(\d+);\s*сохранено\s+(\d+)')
_STATUS_RE = re.compile(r'^HTTP/\d(?:\.\d)?\s+(\d{3})\b')
_FAILED_STEP_RE = re.compile(r'^  ([A-Za-z][A-Za-z ]{1,60}): did not work \((.{1,160})\)$')
_HOST_RE = re.compile(r'[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+')


@dataclass(frozen=True)
class ProxyReply:
    """Result of one HTTP/HTTPS request sent through a local proxy port."""

    ok: bool
    proxy_status: int | None
    http_status: int | None
    body: str = ''


@dataclass(frozen=True)
class ConnectPress:
    """Measured outcome of one fresh-folder `unblock up` press."""

    connected: bool
    seconds_to_first_page: float | None
    exit_differs: bool | None
    sites_opened: int


@dataclass(frozen=True)
class KillSwitchObservation:
    """Measured outcome of killing the core process while connected."""

    initial_connected: bool
    core_killed: bool
    leaked: bool
    blocked_probes: int
    reconnected: bool
    reconnect_seconds: float | None


@dataclass(frozen=True)
class DockerObservation:
    """Measured outcome of starting and probing `compose.vpn.yml`."""

    started: bool
    healthy: bool
    seconds_to_healthy: float | None
    with_password_opened: bool
    without_password_refused: bool
    without_password_status: int | None
    exit_differs: bool | None
    state: str | None = None
    restarts: int | None = None
    exit_code: int | None = None
    reason: str | None = None


@dataclass(frozen=True)
class ProxiesObservation:
    """Measured outcome of running `proxy-workbench run` on a sample of proxies.txt."""

    sampled: int
    checked: int
    passed: int
    returncode: int
    seconds: float | None


@dataclass(frozen=True)
class TestCallObservation:
    """Measured counts of running the trial voice call across free servers."""

    total: int
    clean: int
    rough: int
    broken: int
    fallback: int
    median_delay_ms: float | None = None
    median_loss_pct: float | None = None


def evaluate_test_call(obs: TestCallObservation, *, min_pass: int = TEST_CALL_MIN_PASS) -> dict:
    """Evaluate trial call counts without leaking any addresses or server names."""
    total = max(0, int(obs.total))
    clean = max(0, int(obs.clean))
    rough = max(0, int(obs.rough))
    broken = max(0, int(obs.broken))
    fallback = max(0, int(obs.fallback))
    passed = clean + rough
    rate = round(passed / total, 4) if total > 0 else 0.0
    if total == 0:
        defect = 'no_servers'
    elif passed < min_pass:
        defect = 'too_few_passed'
    else:
        defect = None
    return {
        'ok': defect is None,
        'defect': defect,
        'total': total,
        'passed': passed,
        'clean': clean,
        'rough': rough,
        'broken': broken,
        'fallback': fallback,
        'rate': rate,
        'median_delay_ms': round(float(obs.median_delay_ms), 1) if obs.median_delay_ms is not None else None,
        'median_loss_pct': round(float(obs.median_loss_pct), 1) if obs.median_loss_pct is not None else None,
    }


# Pure parsing and decision helpers ---------------------------------------------

def parse_trace_ip(text: str) -> str | None:
    """Extract and validate `ip=<addr>` from Cloudflare trace text (never log it)."""
    if not isinstance(text, str):
        return None
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith('ip='):
            continue
        candidate = line[3:].strip()
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            return None
    return None


def exit_address_differs(runner_ip: str | None, exit_ip: str | None) -> bool | None:
    """Compare direct runner IP with proxy exit IP; None when either is missing."""
    if not runner_ip or not exit_ip:
        return None
    try:
        return ipaddress.ip_address(exit_ip) != ipaddress.ip_address(runner_ip)
    except ValueError:
        return None


def parse_session_event(line: str) -> dict | None:
    """Parse one JSON line from `unblock up --json`, ignoring plain text or noise."""
    if not isinstance(line, str):
        return None
    stripped = line.strip()
    if not stripped.startswith('{'):
        return None
    try:
        data = json.loads(stripped)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    session = data.get('session')
    if isinstance(session, dict):
        return session
    if data.get('ok') is False:
        return {'phase': 'failed', 'code': str(data.get('code') or 'failed')}
    return None


def unblock_up_command(executable: str, data_dir: Path, *, archive: Path | None = None) -> list[str]:
    """Build the command line for one headless `unblock up` press with free servers."""
    cmd = [
        str(executable),
        'unblock',
        '--data',
        str(data_dir),
        'up',
        '--auto',
        '--agree',
        '--hide-address',
        '--no-system-proxy',
        '--kill-switch',
        '--json',
    ]
    if archive is not None:
        cmd.extend(['--archive', str(archive)])
    else:
        cmd.append('--install')
    return cmd


def select_proxy_lines(text: str, limit: int = PROXIES_SAMPLE_LINES) -> list[str]:
    """Return up to `limit` non-empty, non-comment lines from `proxies.txt`."""
    if not isinstance(text, str) or limit <= 0:
        return []
    chosen: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        chosen.append(line)
        if len(chosen) >= limit:
            break
    return chosen


def parse_proxies_summary(
    progress_path: Path | None,
    stdout: str,
    ranked_path: Path | None = None,
) -> tuple[int, int]:
    """Extract `(checked, passed)` counts without returning any proxy addresses."""
    checked = 0
    passed = 0
    found_progress = False
    if progress_path is not None and progress_path.is_file():
        try:
            data = json.loads(progress_path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError):
            data = None
        if isinstance(data, dict):
            raw_checked = data.get('checked')
            raw_passed = data.get('passed')
            if type(raw_passed) is not int:
                raw_passed = data.get('exported')
            if type(raw_checked) is int and raw_checked >= 0:
                checked = raw_checked
                found_progress = True
            if type(raw_passed) is int and raw_passed >= 0:
                passed = raw_passed
                found_progress = True
    if not found_progress and isinstance(stdout, str):
        match = _SUMMARY_EN_RE.search(stdout) or _SUMMARY_RU_RE.search(stdout)
        if match:
            checked = int(match.group(1))
            passed = int(match.group(3))
    if passed == 0 and ranked_path is not None and ranked_path.is_file():
        try:
            rows = json.loads(ranked_path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError):
            rows = None
        if isinstance(rows, list):
            passed = len(rows)
    return checked, passed


def find_listener_pid(
    port: int,
    *,
    exclude_pids: set[int] | None = None,
    proc_root: Path = Path('/proc'),
) -> int | None:
    """Find the Linux PID holding a loopback TCP listener on `port` via `/proc`."""
    if not 0 < port < 65536:
        return None
    excluded = exclude_pids or set()
    targets = {
        ('tcp', f'0100007F:{port:04X}'),
        ('tcp6', f'0000000000000000FFFF00000100007F:{port:04X}'),
    }
    inodes: set[str] = set()
    for table_name, addr_tag in targets:
        table_path = proc_root / 'net' / table_name
        try:
            lines = table_path.read_text(encoding='ascii').splitlines()
        except (OSError, UnicodeError):
            continue
        for row in lines[1:]:
            parts = row.split()
            if len(parts) >= 10 and parts[3] == '0A' and parts[1].upper() == addr_tag:
                inodes.add(f'socket:[{parts[9]}]')
    if not inodes:
        return None
    try:
        entries = list(proc_root.iterdir())
    except OSError:
        return None
    for entry in sorted(entries, key=lambda item: int(item.name) if item.name.isdigit() else 0):
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid in excluded:
            continue
        fd_dir = entry / 'fd'
        try:
            fds = list(fd_dir.iterdir())
        except OSError:
            continue
        for fd in fds:
            try:
                if os.readlink(fd) in inodes:
                    return pid
            except OSError:
                continue
    return None


def run_with_retry(
    action,
    *,
    retries: int = 1,
    pause_seconds: float = 5.0,
    sleep=time.sleep,
) -> dict:
    """Run one check part and retry a failed attempt once, never forgiving a leak."""
    total_attempts = max(1, 1 + max(0, retries))
    last: dict = {}
    for attempt in range(1, total_attempts + 1):
        result = dict(action())
        result['attempts'] = attempt
        last = result
        if result.get('ok'):
            return result
        if result.get('leaked'):
            return result
        if attempt < total_attempts and pause_seconds > 0:
            sleep(pause_seconds)
    return last


def evaluate_connect(presses: list[ConnectPress], *, min_rate: float = CONNECT_MIN_RATE) -> dict:
    """Aggregate and judge the `unblock up` presses."""
    total = len(presses)
    connected = sum(1 for item in presses if item.connected)
    opened_any = sum(
        1 for item in presses
        if item.connected and item.sites_opened > 0 and item.exit_differs is not False
    )
    opened_all_three = sum(
        1 for item in presses
        if item.connected and item.sites_opened >= 3 and item.exit_differs is not False
    )
    differs = sum(1 for item in presses if item.exit_differs is True)
    leaks = sum(1 for item in presses if item.exit_differs is False)
    timings = sorted(
        item.seconds_to_first_page
        for item in presses
        if item.seconds_to_first_page is not None and item.seconds_to_first_page >= 0
    )
    rate = round(opened_any / total, 4) if total else 0.0
    if leaks > 0:
        ok, defect, leaked = False, 'exit_leak', True
    elif total == 0 or (opened_any + 1e-12 < total * min_rate):
        ok, defect, leaked = False, 'low_success_rate', False
    else:
        ok, defect, leaked = True, None, False
    return {
        'ok': ok,
        'defect': defect,
        'leaked': leaked,
        'total': total,
        'connected': connected,
        'opened_any': opened_any,
        'opened_all_three': opened_all_three,
        'exit_differs': differs,
        'leaks': leaks,
        'rate': rate,
        'min_seconds': round(timings[0], 2) if timings else None,
        'median_seconds': round(float(statistics.median(timings)), 2) if timings else None,
        'max_seconds': round(timings[-1], 2) if timings else None,
    }


def evaluate_kill_switch(obs: KillSwitchObservation) -> dict:
    """Judge whether killing the core leaks traffic or recovers automatically."""
    if obs.leaked:
        ok, defect = False, 'kill_switch_leak'
    elif not obs.initial_connected:
        ok, defect = False, 'initial_connect_failed'
    elif not obs.core_killed:
        ok, defect = False, 'core_pid_not_found'
    elif not obs.reconnected:
        ok, defect = False, 'no_reconnect'
    else:
        ok, defect = True, None
    return {
        'ok': ok,
        'defect': defect,
        'leaked': bool(obs.leaked),
        'initial_connected': bool(obs.initial_connected),
        'core_killed': bool(obs.core_killed),
        'blocked_probes': max(0, int(obs.blocked_probes)),
        'reconnected': bool(obs.reconnected),
        'reconnect_seconds': round(obs.reconnect_seconds, 2) if obs.reconnect_seconds is not None else None,
    }


def evaluate_opens(
    doc: dict | None,
    *,
    service_ids: tuple[str, ...] = OPENS_SERVICE_IDS,
    min_numerator: int = OPENS_MIN_NUMERATOR,
    min_denominator: int = OPENS_MIN_DENOMINATOR,
) -> dict:
    """Judge `opens.json`: every AI service must open in at least 1/3 of asked countries."""
    if not isinstance(doc, dict):
        return {'ok': False, 'defect': 'opens_probe_failed', 'countries': 0, 'services': {}}
    countries = doc.get('countries')
    if not isinstance(countries, dict) or not countries:
        return {'ok': False, 'defect': 'opens_probe_failed', 'countries': 0, 'services': {}}
    services_out: dict[str, dict] = {}
    opened_nowhere = False
    below_third = False
    for sid in service_ids:
        asked = 0
        opened = 0
        for stats in countries.values():
            if not isinstance(stats, dict):
                continue
            cell = stats.get(sid)
            if not isinstance(cell, dict):
                continue
            cell_asked = cell.get('asked')
            cell_opened = cell.get('opened')
            if type(cell_asked) is int and cell_asked > 0:
                asked += 1
                if type(cell_opened) is int and cell_opened > 0:
                    opened += 1
        service_ok = asked > 0 and opened * min_denominator >= asked * min_numerator
        if opened == 0:
            opened_nowhere = True
        elif not service_ok:
            below_third = True
        services_out[sid] = {
            'countries_asked': asked,
            'countries_opened': opened,
            'ratio': round(opened / asked, 4) if asked else 0.0,
            'ok': service_ok,
        }
    if opened_nowhere:
        ok, defect = False, 'service_opens_nowhere'
    elif below_third:
        ok, defect = False, 'service_below_third'
    else:
        ok, defect = True, None
    return {
        'ok': ok,
        'defect': defect,
        'countries': len(countries),
        'services': services_out,
    }


def evaluate_docker(obs: DockerObservation) -> dict:
    """Judge whether `compose.vpn.yml` started healthy, opened with password, and refused without."""
    if obs.exit_differs is False:
        ok, defect, leaked = False, 'exit_leak', True
    elif not obs.started or not obs.healthy:
        ok, defect, leaked = False, 'container_not_healthy', False
    elif not obs.without_password_refused:
        ok, defect, leaked = False, 'auth_not_enforced', False
    elif not obs.with_password_opened:
        ok, defect, leaked = False, 'proxy_request_failed', False
    else:
        ok, defect, leaked = True, None, False
    return {
        'ok': ok,
        'defect': defect,
        'leaked': leaked,
        'started': bool(obs.started),
        'healthy': bool(obs.healthy),
        'seconds_to_healthy': round(obs.seconds_to_healthy, 2) if obs.seconds_to_healthy is not None else None,
        'with_password_opened': bool(obs.with_password_opened),
        'without_password_refused': bool(obs.without_password_refused),
        'without_password_status': obs.without_password_status,
        'exit_differs': obs.exit_differs,
        'state': obs.state,
        'restarts': obs.restarts,
        'exit_code': obs.exit_code,
        'reason': obs.reason,
    }


def container_reason(output: str, errors: str) -> str | None:
    """Why the container does not connect, from its own log: the last failed step and the last error.

    The log also names servers. Only these two kinds of sentences are taken, and one that could hold an address is not.
    """
    found = []
    steps = [match for line in (output or '').splitlines() if (match := _FAILED_STEP_RE.match(line))]
    if steps:
        found.append(f'{steps[-1][1]}: {steps[-1][2]}')
    lines = [line.strip() for line in (errors or '').splitlines() if line.strip()]
    if lines:
        found.append(lines[-1][:200])
    shown = [text for text in found if text.isascii() and text.isprintable()
             and not contains_sensitive_data(text) and not _HOST_RE.search(text)]
    return '; '.join(dict.fromkeys(shown)) or None


def evaluate_proxies(obs: ProxiesObservation, *, min_passed: int = PROXIES_MIN_PASSED) -> dict:
    """Judge `proxy-workbench run` on the sampled lines of `proxies.txt`."""
    if obs.sampled <= 0:
        ok, defect = False, 'empty_proxy_list'
    elif obs.returncode not in (0, 1):
        ok, defect = False, 'proxy_run_failed'
    elif obs.passed < min_passed:
        ok, defect = False, 'no_proxies_passed'
    elif obs.returncode != 0:
        ok, defect = False, 'proxy_run_failed'
    else:
        ok, defect = True, None
    return {
        'ok': ok,
        'defect': defect,
        'sampled': max(0, int(obs.sampled)),
        'checked': max(0, int(obs.checked)),
        'passed': max(0, int(obs.passed)),
        'seconds': round(obs.seconds, 2) if obs.seconds is not None else None,
    }


def contains_sensitive_data(text: str) -> bool:
    """Return True if output text appears to contain an IP address, URI, or credential."""
    if not isinstance(text, str):
        return False
    low = text.lower()
    if any(marker in low for marker in _SENSITIVE_MARKERS):
        return True
    if _URI_SCHEME_RE.search(text):
        return True
    if _IPV4_RE.search(text):
        return True
    for match in _IPV6_CANDIDATE_RE.finditer(text):
        candidate = match.group(0)
        try:
            ipaddress.IPv6Address(candidate)
            return True
        except ValueError:
            continue
    return False


def _guard_output(text: str) -> str:
    if contains_sensitive_data(text):
        raise ValueError('Refusing to write sensitive data into live check output')
    return text


def summarize_parts(parts: dict[str, dict | None], *, checked_at: str | None = None) -> dict:
    """Combine all five part results into the `live.json` document."""
    timestamp = checked_at or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    normalized: dict[str, dict] = {}
    defects: list[str] = []
    for name in PART_NAMES:
        raw = parts.get(name)
        if not isinstance(raw, dict):
            entry = {'ok': False, 'defect': 'missing_part', 'attempts': 0}
        else:
            entry = dict(raw)
        normalized[name] = entry
        if entry.get('ok') is not True:
            defects.append(f"{name}:{entry.get('defect') or 'failed'}")
    for name in OPTIONAL_PART_NAMES:
        raw = parts.get(name)
        if isinstance(raw, dict):
            normalized[name] = dict(raw)
    return {
        'schema': SCHEMA,
        'checked_at': timestamp,
        'ok': not defects,
        'defects': defects,
        'parts': normalized,
    }


def _part_metrics(name: str, part: dict) -> str:
    if name == 'connect':
        total = part.get('total', 0)
        opened = part.get('opened_any', 0)
        pct = round(part.get('rate', 0.0) * 100, 1)
        med = part.get('median_seconds')
        timing = f', median {med}s' if med is not None else ''
        return f'{opened}/{total} opened ({pct}%), {part.get("connected", 0)} connected{timing}'
    if name == 'kill_switch':
        rec = part.get('reconnect_seconds')
        rec_text = f', reconnected {rec}s' if rec is not None else ''
        return f'blocked {part.get("blocked_probes", 0)}, leaked={part.get("leaked", False)}{rec_text}'
    if name == 'opens':
        services = part.get('services') or {}
        pieces = []
        for sid in OPENS_SERVICE_IDS:
            row = services.get(sid)
            if isinstance(row, dict):
                pieces.append(f"{sid} {row.get('countries_opened', 0)}/{row.get('countries_asked', 0)}")
        return ', '.join(pieces) if pieces else f"countries {part.get('countries', 0)}"
    if name == 'docker':
        healthy = part.get('healthy', False)
        secs = part.get('seconds_to_healthy')
        status = part.get('without_password_status')
        timing = f' ({secs}s)' if secs is not None else ''
        text = f'healthy={healthy}{timing}, auth_refused_status={status}, opened={part.get("with_password_opened", False)}'
        if not part.get('ok') and part.get('state'):
            text += f", state={part['state']}, restarts={part.get('restarts')}, exit_code={part.get('exit_code')}"
        return text + (f", {part['reason'].replace('|', '/')}" if part.get('reason') else '')
    if name == 'proxies':
        return f"passed {part.get('passed', 0)}/{part.get('sampled', 0)} (checked {part.get('checked', 0)})"
    if name == 'test_call':
        total = part.get('total', 0)
        passed = part.get('passed', 0)
        clean = part.get('clean', 0)
        rough = part.get('rough', 0)
        broken = part.get('broken', 0)
        fb = part.get('fallback', 0)
        return f'passed {passed}/{total} (clean {clean}, rough {rough}, broken {broken}, fallback {fb})'
    return '-'


def render_summary(doc: dict) -> str:
    """Render a readable Markdown table with numbers only for `$GITHUB_STEP_SUMMARY`."""
    overall = 'PASS' if doc.get('ok') else 'FAIL'
    lines = [
        f"## Live check: {overall}",
        '',
        f"Checked at: `{doc.get('checked_at', '')}`",
        '',
        '| Part | Status | Attempts | Key numbers | Defect |',
        '| --- | --- | ---: | --- | --- |',
    ]
    parts = doc.get('parts') or {}
    for name in PART_NAMES:
        part = parts.get(name) if isinstance(parts.get(name), dict) else {}
        status = 'PASS' if part.get('ok') else 'FAIL'
        attempts = part.get('attempts', 0)
        defect = part.get('defect') or '-'
        metrics = _part_metrics(name, part)
        lines.append(f'| {name} | {status} | {attempts} | {metrics} | {defect} |')
    for name in OPTIONAL_PART_NAMES:
        part = parts.get(name)
        if isinstance(part, dict):
            status = 'PASS' if part.get('ok') else 'FAIL'
            attempts = part.get('attempts', 0)
            defect = part.get('defect') or '-'
            metrics = _part_metrics(name, part)
            lines.append(f'| {name} | {status} | {attempts} | {metrics} | {defect} |')
    defects = doc.get('defects') or []
    if defects:
        lines.extend(['', f"Defects: {', '.join(defects)}"])
    return '\n'.join(lines) + '\n'


def _write_json(path: Path, payload: dict) -> None:
    text = _guard_output(json.dumps(payload, ensure_ascii=False, indent=2) + '\n')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def _append_summary(path: Path, text: str) -> None:
    safe = _guard_output(text)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as handle:
        handle.write(safe)


# Runtime I/O helpers -----------------------------------------------------------

def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return int(sock.getsockname()[1])


def _read_http_head(sock: socket.socket, limit: int = 16384) -> bytes:
    buf = bytearray()
    while b'\r\n\r\n' not in buf and len(buf) < limit:
        chunk = sock.recv(4096)
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)


def probe_via_proxy(
    port: int,
    url: str,
    *,
    username: str | None = None,
    secret: str | None = None,
    timeout: float = 12.0,
) -> ProxyReply:
    """Perform one HTTPS GET through an HTTP CONNECT proxy on 127.0.0.1:`port`."""
    parts = urlsplit(url)
    host = parts.hostname
    if not host:
        return ProxyReply(ok=False, proxy_status=None, http_status=None)
    target_port = parts.port or (443 if parts.scheme == 'https' else 80)
    path = parts.path or '/'
    if parts.query:
        path = f'{path}?{parts.query}'
    auth_line = ''
    if username is not None and secret is not None:
        token = base64.b64encode(f'{username}:{secret}'.encode('utf-8')).decode('ascii')
        auth_line = f'Proxy-Authorization: Basic {token}\r\n'
    connect_req = (
        f'CONNECT {host}:{target_port} HTTP/1.1\r\n'
        f'Host: {host}:{target_port}\r\n'
        f'{auth_line}\r\n'
    ).encode('ascii')
    raw_sock = None
    tls_sock = None
    try:
        raw_sock = socket.create_connection(('127.0.0.1', port), timeout=timeout)
        raw_sock.settimeout(timeout)
        raw_sock.sendall(connect_req)
        head = _read_http_head(raw_sock)
        first_line = head.split(b'\r\n', 1)[0].decode('latin-1', errors='replace')
        match = _STATUS_RE.match(first_line)
        proxy_status = int(match.group(1)) if match else None
        if proxy_status != 200:
            return ProxyReply(ok=False, proxy_status=proxy_status, http_status=None)
        if parts.scheme == 'https':
            context = ssl.create_default_context()
            tls_sock = context.wrap_socket(raw_sock, server_hostname=host)
            tls_sock.settimeout(timeout)
            conn = tls_sock
        else:
            conn = raw_sock
        get_req = (
            f'GET {path} HTTP/1.1\r\n'
            f'Host: {host}\r\n'
            'User-Agent: proxy-workbench-live-check\r\n'
            'Connection: close\r\n\r\n'
        ).encode('ascii')
        conn.sendall(get_req)
        chunks = bytearray()
        while len(chunks) < 65536:
            piece = conn.recv(8192)
            if not piece:
                break
            chunks.extend(piece)
        raw = bytes(chunks)
        sep = raw.find(b'\r\n\r\n')
        header_bytes = raw[:sep] if sep != -1 else raw
        body_bytes = raw[sep + 4:] if sep != -1 else b''
        status_line = header_bytes.split(b'\r\n', 1)[0].decode('latin-1', errors='replace')
        status_match = _STATUS_RE.match(status_line)
        http_status = int(status_match.group(1)) if status_match else None
        ok = http_status is not None and 200 <= http_status < 400
        return ProxyReply(
            ok=ok,
            proxy_status=proxy_status,
            http_status=http_status,
            body=body_bytes.decode('utf-8', errors='replace'),
        )
    except (OSError, ssl.SSLError, ValueError):
        return ProxyReply(ok=False, proxy_status=None, http_status=None)
    finally:
        for sock in (tls_sock, raw_sock):
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass


def fetch_runner_ip(*, timeout: float = 10.0) -> str | None:
    """Ask Cloudflare trace directly for the runner's current public address."""
    context = ssl.create_default_context()
    for url in TRACE_URLS:
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'proxy-workbench-live-check'})
            with urllib.request.urlopen(req, timeout=timeout, context=context) as resp:
                text = resp.read(4096).decode('utf-8', errors='replace')
            found = parse_trace_ip(text)
            if found:
                return found
        except (OSError, http.client.HTTPException, ValueError):
            continue
    return None


def download_first(urls: tuple[str, ...], *, timeout: float = 30.0, max_bytes: int = 8 * 1024 * 1024) -> str:
    """Download the first reachable published list from `urls`."""
    context = ssl.create_default_context()
    last_error: Exception | None = None
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'proxy-workbench-live-check'})
            with urllib.request.urlopen(req, timeout=timeout, context=context) as resp:
                data = resp.read(max_bytes)
            text = data.decode('utf-8', errors='replace')
            if text.strip():
                return text
        except (OSError, http.client.HTTPException, ValueError) as exc:     # a cut or damaged answer is no OSError
            last_error = exc
    raise RuntimeError(f'Could not download list ({type(last_error).__name__ if last_error else "empty"})')


def _start_stdout_reader(proc) -> queue.Queue[str | None]:
    events: queue.Queue[str | None] = queue.Queue()

    def _reader():
        try:
            if proc.stdout is not None:
                for line in proc.stdout:
                    events.put(line)
        except (OSError, ValueError):
            pass
        finally:
            events.put(None)

    threading.Thread(target=_reader, daemon=True).start()
    return events


def _wait_connected(proc, events: queue.Queue[str | None], *, timeout: float, clock) -> int | None:
    deadline, begun = clock() + timeout, False
    while True:
        remaining = deadline - clock()
        if remaining <= 0:
            return None
        if proc.poll() is not None and events.empty():
            return None
        try:
            line = events.get(timeout=min(1.0, remaining))
        except queue.Empty:
            continue
        if line is None:
            return None
        event = parse_session_event(line)
        if not event:
            continue
        phase = event.get('phase')
        if phase == 'connected':
            port = event.get('port')
            if type(port) is int and 0 < port < 65536:
                return port
        elif phase == 'failed' or phase == 'stopped' and begun:
            return None
        # The first line can still tell the state before the start: `stopped`, and nothing runs yet.
        begun = begun or phase not in (None, 'stopped')


def _stop_process(proc) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
    except OSError:
        return
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except OSError:
            return
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


def _probe_trace(port: int, prober, *, username: str | None = None, secret: str | None = None) -> str | None:
    for url in TRACE_URLS:
        reply = prober(port, url, username=username, secret=secret)
        if reply.ok:
            found = parse_trace_ip(reply.body)
            if found:
                return found
    return None


def _default_kill(pid: int) -> None:
    os.kill(pid, signal.SIGKILL)


# Check runners -----------------------------------------------------------------

def _run_one_press(
    executable: str,
    runner_ip: str | None,
    *,
    archive: Path | None,
    connect_timeout: float,
    popen,
    clock,
    prober,
) -> ConnectPress:
    tmp_dir = Path(tempfile.mkdtemp(prefix='pwb-live-press-'))
    proc = None
    started = clock()
    try:
        cmd = unblock_up_command(executable, tmp_dir, archive=archive)
        proc = popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        events = _start_stdout_reader(proc)
        port = _wait_connected(proc, events, timeout=connect_timeout, clock=clock)
        if port is None:
            return ConnectPress(connected=False, seconds_to_first_page=None, exit_differs=None, sites_opened=0)
        first_page_seconds: float | None = None
        sites_opened = 0
        for site in ORDINARY_SITES:
            reply = prober(port, site)
            if reply.ok:
                sites_opened += 1
                if first_page_seconds is None:
                    first_page_seconds = max(0.0, clock() - started)
        exit_ip = _probe_trace(port, prober)
        differs = exit_address_differs(runner_ip, exit_ip)
        return ConnectPress(
            connected=True,
            seconds_to_first_page=first_page_seconds,
            exit_differs=differs,
            sites_opened=sites_opened,
        )
    except OSError:
        return ConnectPress(connected=False, seconds_to_first_page=None, exit_differs=None, sites_opened=0)
    finally:
        _stop_process(proc)
        shutil.rmtree(tmp_dir, ignore_errors=True)


def run_connect(
    executable: str,
    *,
    presses: int = CONNECT_PRESSES,
    parallel: int = CONNECT_PARALLEL,
    archive: Path | None = None,
    connect_timeout: float = 120.0,
    min_rate: float = CONNECT_MIN_RATE,
    retries: int = 1,
    pause_seconds: float = 5.0,
    popen=subprocess.Popen,
    clock=time.monotonic,
    sleep=time.sleep,
    prober=probe_via_proxy,
    direct_ip=fetch_runner_ip,
) -> dict:
    """Part 1: press `unblock up` `presses` times with fresh data folders."""
    def attempt() -> dict:
        runner_ip = direct_ip()
        workers = max(1, min(parallel, presses))
        results: list[ConnectPress] = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                pool.submit(
                    _run_one_press,
                    executable,
                    runner_ip,
                    archive=archive,
                    connect_timeout=connect_timeout,
                    popen=popen,
                    clock=clock,
                    prober=prober,
                )
                for _ in range(presses)
            ]
            for fut in futures:
                results.append(fut.result())
        return evaluate_connect(results, min_rate=min_rate)

    return run_with_retry(attempt, retries=retries, pause_seconds=pause_seconds, sleep=sleep)


def run_kill_switch(
    executable: str,
    *,
    archive: Path | None = None,
    connect_timeout: float = 120.0,
    reconnect_timeout: float = 90.0,
    poll_interval: float = 0.5,
    retries: int = 1,
    pause_seconds: float = 5.0,
    popen=subprocess.Popen,
    clock=time.monotonic,
    sleep=time.sleep,
    prober=probe_via_proxy,
    direct_ip=fetch_runner_ip,
    find_pid=find_listener_pid,
    killer=_default_kill,
) -> dict:
    """Part 2: kill the core while connected, verify no direct leak, and wait for reconnect."""
    def attempt() -> dict:
        runner_ip = direct_ip()
        tmp_dir = Path(tempfile.mkdtemp(prefix='pwb-live-ks-'))
        proc = None
        try:
            cmd = unblock_up_command(executable, tmp_dir, archive=archive)
            proc = popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
            events = _start_stdout_reader(proc)
            port = _wait_connected(proc, events, timeout=connect_timeout, clock=clock)
            if port is None:
                return evaluate_kill_switch(KillSwitchObservation(
                    initial_connected=False,
                    core_killed=False,
                    leaked=False,
                    blocked_probes=0,
                    reconnected=False,
                    reconnect_seconds=None,
                ))
            initial_ip = _probe_trace(port, prober)
            if exit_address_differs(runner_ip, initial_ip) is False:
                return evaluate_kill_switch(KillSwitchObservation(
                    initial_connected=True,
                    core_killed=False,
                    leaked=True,
                    blocked_probes=0,
                    reconnected=False,
                    reconnect_seconds=None,
                ))
            excluded = {os.getpid(), getattr(proc, 'pid', -1)}
            core_pid = find_pid(port, exclude_pids=excluded)
            if core_pid is None:
                return evaluate_kill_switch(KillSwitchObservation(
                    initial_connected=True,
                    core_killed=False,
                    leaked=False,
                    blocked_probes=0,
                    reconnected=False,
                    reconnect_seconds=None,
                ))
            killed_at = clock()
            try:
                killer(core_pid)
            except OSError:
                return evaluate_kill_switch(KillSwitchObservation(
                    initial_connected=True,
                    core_killed=False,
                    leaked=False,
                    blocked_probes=0,
                    reconnected=False,
                    reconnect_seconds=None,
                ))
            blocked_probes = 0
            leaked = False
            reconnected = False
            reconnect_seconds: float | None = None
            deadline = killed_at + reconnect_timeout
            while clock() < deadline:
                reply = prober(port, TRACE_URLS[0])
                if reply.ok:
                    exit_ip = parse_trace_ip(reply.body)
                    differs = exit_address_differs(runner_ip, exit_ip)
                    if differs is False:
                        leaked = True
                        break
                    new_pid = find_pid(port, exclude_pids=excluded)
                    if differs is True and new_pid is not None and new_pid != core_pid:
                        site_reply = prober(port, ORDINARY_SITES[0])
                        if site_reply.ok:
                            reconnected = True
                            reconnect_seconds = max(0.0, clock() - killed_at)
                            break
                else:
                    blocked_probes += 1
                if poll_interval > 0:
                    sleep(poll_interval)
            return evaluate_kill_switch(KillSwitchObservation(
                initial_connected=True,
                core_killed=True,
                leaked=leaked,
                blocked_probes=blocked_probes,
                reconnected=reconnected,
                reconnect_seconds=reconnect_seconds,
            ))
        finally:
            _stop_process(proc)
            shutil.rmtree(tmp_dir, ignore_errors=True)

    return run_with_retry(attempt, retries=retries, pause_seconds=pause_seconds, sleep=sleep)


def run_opens(
    engine: Path,
    *,
    list_path: Path | None = None,
    budget: int = 240,
    retries: int = 1,
    pause_seconds: float = 5.0,
    runner=subprocess.run,
    sleep=time.sleep,
    fetcher=download_first,
) -> dict:
    """Part 3: run `packaging/fresh_opens.py` with the built phone engine on `fresh.txt`."""
    def attempt() -> dict:
        tmp_dir = Path(tempfile.mkdtemp(prefix='pwb-live-opens-'))
        try:
            source_list = list_path
            if source_list is None:
                text = fetcher(FRESH_URLS)
                source_list = tmp_dir / 'fresh.txt'
                source_list.write_text(text, encoding='utf-8')
            out_dir = tmp_dir / 'out'
            out_dir.mkdir(parents=True, exist_ok=True)
            cmd = [
                sys.executable,
                str(ROOT / 'packaging' / 'fresh_opens.py'),
                '--engine',
                str(engine),
                '--list',
                str(source_list),
                '--out-dir',
                str(out_dir),
                '--budget',
                str(budget),
            ]
            try:
                runner(cmd, capture_output=True, text=True, timeout=max(60, budget + 120), check=False)
            except (OSError, subprocess.SubprocessError):
                return evaluate_opens(None)
            opens_path = out_dir / 'opens.json'
            doc = None
            if opens_path.is_file():
                try:
                    doc = json.loads(opens_path.read_text(encoding='utf-8'))
                except (OSError, UnicodeError, ValueError):
                    doc = None
            return evaluate_opens(doc)
        except RuntimeError:
            return evaluate_opens(None)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    return run_with_retry(attempt, retries=retries, pause_seconds=pause_seconds, sleep=sleep)


def run_docker(
    image: str,
    *,
    compose_file: Path = ROOT / 'compose.vpn.yml',
    port: int | None = None,
    healthy_timeout: float = 240.0,
    poll_interval: float = 2.0,
    retries: int = 1,
    pause_seconds: float = 5.0,
    runner=subprocess.run,
    clock=time.monotonic,
    sleep=time.sleep,
    prober=probe_via_proxy,
    direct_ip=fetch_runner_ip,
    key: str | None = None,
) -> dict:
    """Part 4: start `compose.vpn.yml` with `PW_VPN_STRANGERS=yes` and random password. With a key of one's own instead of
    the strangers it is the check of packaging/release_start.py."""
    def attempt() -> dict:
        runner_ip = direct_ip()
        password = secrets.token_urlsafe(18)
        project = f'pwb-live-{secrets.token_hex(4)}'
        host_port = port or _free_port()
        env = dict(os.environ)
        env.update({
            'PW_IMAGE': image,
            'PROXY_WORKBENCH_VPN_PASSWORD': password,
            'PW_VPN_KEY': key or '',
            'PW_VPN_STRANGERS': '' if key else 'yes',
            'PW_BIND': '127.0.0.1',
            'PW_VPN_PORT': str(host_port),
        })
        base_cmd = ['docker', 'compose', '-p', project, '-f', str(compose_file)]
        started_at = clock()
        started = False
        healthy = False
        seconds_to_healthy: float | None = None
        with_password_opened = False
        without_password_refused = False
        without_password_status: int | None = None
        exit_differs: bool | None = None
        state, restarts, exit_code, reason, cid = None, None, None, None, ''
        try:
            up = runner([*base_cmd, 'up', '-d'], env=env, capture_output=True, text=True, timeout=120, check=False)
            started = up.returncode == 0
            if started:
                deadline = started_at + healthy_timeout
                while clock() < deadline:
                    ps = runner([*base_cmd, 'ps', '-q', 'vpn'], env=env, capture_output=True, text=True, timeout=30, check=False)
                    cid = (ps.stdout or '').strip().splitlines()[0] if ps.returncode == 0 and (ps.stdout or '').strip() else ''
                    if cid:
                        insp = runner(
                            ['docker', 'inspect', '--format', '{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}', cid],
                            env=env,
                            capture_output=True,
                            text=True,
                            timeout=30,
                            check=False,
                        )
                        raw_state = (insp.stdout or '').strip()
                        state, _, health = raw_state.partition('|')
                        state = state or None
                        if health == 'healthy':
                            healthy = True
                            seconds_to_healthy = max(0.0, clock() - started_at)
                            break
                        if state in ('exited', 'dead'):
                            break
                    if poll_interval > 0:
                        sleep(poll_interval)
            if not healthy and cid:         # The container is deleted below, and its log with it.
                more = runner(['docker', 'inspect', '--format', '{{.RestartCount}}|{{.State.ExitCode}}', cid],
                              env=env, capture_output=True, text=True, timeout=30, check=False)
                numbers = (more.stdout or '').strip().split('|')
                if len(numbers) == 2 and all(item.isdigit() for item in numbers):
                    restarts, exit_code = map(int, numbers)
                log = runner(['docker', 'logs', '--tail', '200', cid], env=env, capture_output=True, text=True,
                             encoding='utf-8', errors='replace', timeout=30, check=False)
                reason = container_reason(log.stdout, (log.stderr or '').replace(password, ''))
            if healthy:
                auth_reply = prober(host_port, ORDINARY_SITES[0], username='workbench', secret=password)
                with_password_opened = auth_reply.ok
                exit_ip = _probe_trace(host_port, prober, username='workbench', secret=password)
                exit_differs = exit_address_differs(runner_ip, exit_ip)
                no_auth = prober(host_port, ORDINARY_SITES[0])
                without_password_status = no_auth.proxy_status
                without_password_refused = (not no_auth.ok and no_auth.proxy_status == 407)
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            # Pass the same env because compose.vpn.yml requires PROXY_WORKBENCH_VPN_PASSWORD during config parsing.
            try:
                runner(
                    [*base_cmd, 'down', '-v', '--remove-orphans'],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=90,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError):
                pass
        return evaluate_docker(DockerObservation(
            started=started,
            healthy=healthy,
            seconds_to_healthy=seconds_to_healthy,
            with_password_opened=with_password_opened,
            without_password_refused=without_password_refused,
            without_password_status=without_password_status,
            exit_differs=exit_differs,
            state=state,
            restarts=restarts,
            exit_code=exit_code,
            reason=reason,
        ))

    return run_with_retry(attempt, retries=retries, pause_seconds=pause_seconds, sleep=sleep)


def run_proxies(
    executable: str,
    *,
    list_path: Path | None = None,
    lines: int = PROXIES_SAMPLE_LINES,
    min_passed: int = PROXIES_MIN_PASSED,
    retries: int = 1,
    pause_seconds: float = 5.0,
    runner=subprocess.run,
    clock=time.monotonic,
    sleep=time.sleep,
    fetcher=download_first,
) -> dict:
    """Part 5: run `proxy-workbench run` on `lines` entries of the published `proxies.txt`."""
    def attempt() -> dict:
        tmp_dir = Path(tempfile.mkdtemp(prefix='pwb-live-proxies-'))
        try:
            text = list_path.read_text(encoding='utf-8') if list_path is not None else fetcher(PROXIES_URLS)
            sample = select_proxy_lines(text, limit=lines)
            if not sample:
                return evaluate_proxies(ProxiesObservation(sampled=0, checked=0, passed=0, returncode=0, seconds=0.0), min_passed=min_passed)
            sample_path = tmp_dir / 'sample.txt'
            sample_path.write_text('\n'.join(sample) + '\n', encoding='utf-8')
            data_dir = tmp_dir / 'data'
            progress_path = tmp_dir / 'progress.json'
            env = dict(os.environ)
            env['PROXY_WORKBENCH_LANG'] = 'en'
            cmd = [
                str(executable),
                'run',
                '--data',
                str(data_dir),
                '--no-sources',
                '--input',
                str(sample_path),
                '--progress-file',
                str(progress_path),
            ]
            started = clock()
            try:
                completed = runner(cmd, env=env, capture_output=True, text=True, timeout=300, check=False)
                rc = completed.returncode
                stdout = completed.stdout or ''
            except (OSError, subprocess.SubprocessError):
                return evaluate_proxies(ProxiesObservation(
                    sampled=len(sample),
                    checked=0,
                    passed=0,
                    returncode=-1,
                    seconds=max(0.0, clock() - started),
                ), min_passed=min_passed)
            elapsed = max(0.0, clock() - started)
            checked, passed = parse_proxies_summary(progress_path, stdout, data_dir / 'exports' / 'ranked.json')
            return evaluate_proxies(ProxiesObservation(
                sampled=len(sample),
                checked=checked,
                passed=passed,
                returncode=rc,
                seconds=elapsed,
            ), min_passed=min_passed)
        except (OSError, RuntimeError, UnicodeError):
            return evaluate_proxies(ProxiesObservation(sampled=0, checked=0, passed=0, returncode=-1, seconds=0.0), min_passed=min_passed)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    return run_with_retry(attempt, retries=retries, pause_seconds=pause_seconds, sleep=sleep)


def _default_unblock_ask(folder: Path, payload: dict, *, timeout: float = 90.0) -> dict:
    from proxy_workbench.unblock.service.service import ask
    return ask(folder, payload, timeout=timeout)


def run_test_call(
    executable: str,
    *,
    sample: int = TEST_CALL_SAMPLE,
    duration: float = 10.0,
    min_pass: int = TEST_CALL_MIN_PASS,
    archive: Path | None = None,
    connect_timeout: float = 90.0,
    retries: int = 1,
    pause_seconds: float = 5.0,
    popen=subprocess.Popen,
    asker=_default_unblock_ask,
    clock=time.monotonic,
    sleep=time.sleep,
) -> dict:
    """Count how many free servers pass the trial call via `unblock up` + owner IPC.

    Outputs counts and medians only (no addresses, server names, paths, or keys).
    """
    count = max(1, min(30, int(sample)))
    job_timeout = max(30.0, float(duration) * 4.0)

    def attempt() -> dict:
        clean = rough = broken = fallback = 0
        delays: list[float] = []
        losses: list[float] = []
        for _ in range(count):
            tmp_dir = Path(tempfile.mkdtemp(prefix='pwb-live-testcall-'))
            proc = None
            try:
                cmd = unblock_up_command(executable, tmp_dir, archive=archive)
                proc = popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    bufsize=1,
                )
                events = _start_stdout_reader(proc)
                port = _wait_connected(proc, events, timeout=connect_timeout, clock=clock)
                if port is None:
                    broken += 1
                    continue
                folder = tmp_dir / 'unblock'
                reply = asker(folder, {
                    'action': 'calls.trial',
                    'duration': float(duration),
                    'two_servers': False,
                }, timeout=30.0)
                res = None
                if isinstance(reply, dict) and reply.get('ok'):
                    job_id = reply.get('job')
                    if isinstance(reply.get('result'), dict):
                        res = reply['result']
                    elif job_id:
                        deadline = clock() + job_timeout
                        while clock() < deadline:
                            state = asker(folder, {'action': 'state'}, timeout=15.0)
                            jobs = state.get('jobs') if isinstance(state, dict) else None
                            item = next((j for j in (jobs or ()) if isinstance(j, dict) and j.get('id') == job_id), None)
                            if item is not None and item.get('state') != 'running':
                                if item.get('state') == 'done' and isinstance(item.get('result'), dict):
                                    res = item['result']
                                break
                            sleep(0.5)
                if not isinstance(res, dict):
                    broken += 1
                    continue
                verdict = str(res.get('verdict') or 'broken')
                if res.get('fallback_used') or res.get('inbound_blocked'):
                    fallback += 1
                if verdict == 'clean':
                    clean += 1
                elif verdict == 'rough':
                    rough += 1
                else:
                    broken += 1
                if isinstance(res.get('delay_ms'), (int, float)) and not isinstance(res.get('delay_ms'), bool):
                    delays.append(float(res['delay_ms']))
                if isinstance(res.get('loss_pct'), (int, float)) and not isinstance(res.get('loss_pct'), bool):
                    losses.append(float(res['loss_pct']))
            except Exception:
                broken += 1
            finally:
                _stop_process(proc)
                shutil.rmtree(tmp_dir, ignore_errors=True)
        return evaluate_test_call(TestCallObservation(
            total=count,
            clean=clean,
            rough=rough,
            broken=broken,
            fallback=fallback,
            median_delay_ms=statistics.median(delays) if delays else None,
            median_loss_pct=statistics.median(losses) if losses else None,
        ), min_pass=min_pass)

    return run_with_retry(attempt, retries=retries, pause_seconds=pause_seconds, sleep=sleep)


# CLI entry point ---------------------------------------------------------------

def _load_parts_dir(parts_dir: Path) -> dict[str, dict | None]:
    parts: dict[str, dict | None] = {}
    for name in (*PART_NAMES, *OPTIONAL_PART_NAMES):
        path = parts_dir / f'{name}.json'
        if not path.is_file():
            if name in PART_NAMES:
                parts[name] = None
            continue
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError):
            data = None
        if name in PART_NAMES or isinstance(data, dict):
            parts[name] = data if isinstance(data, dict) else None
    return parts


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)

    p_connect = sub.add_parser('connect', help='press unblock up multiple times with fresh data folders')
    p_connect.add_argument('--executable', required=True)
    p_connect.add_argument('--presses', type=int, default=CONNECT_PRESSES)
    p_connect.add_argument('--parallel', type=int, default=CONNECT_PARALLEL)
    p_connect.add_argument('--archive', type=Path, default=None)
    p_connect.add_argument('--timeout', type=float, default=120.0)
    p_connect.add_argument('--out', type=Path, required=True)
    p_connect.add_argument('--summary', type=Path, default=None)

    p_ks = sub.add_parser('kill-switch', help='kill the core process while connected and verify no leak')
    p_ks.add_argument('--executable', required=True)
    p_ks.add_argument('--archive', type=Path, default=None)
    p_ks.add_argument('--connect-timeout', type=float, default=120.0)
    p_ks.add_argument('--reconnect-timeout', type=float, default=90.0)
    p_ks.add_argument('--out', type=Path, required=True)
    p_ks.add_argument('--summary', type=Path, default=None)

    p_opens = sub.add_parser('opens', help='run fresh_opens.py with the phone engine on fresh.txt')
    p_opens.add_argument('--engine', type=Path, required=True)
    p_opens.add_argument('--list', dest='list_path', type=Path, default=None)
    p_opens.add_argument('--budget', type=int, default=240)
    p_opens.add_argument('--out', type=Path, required=True)
    p_opens.add_argument('--summary', type=Path, default=None)

    p_docker = sub.add_parser('docker', help='start compose.vpn.yml and check auth and proxy forwarding')
    p_docker.add_argument('--image', required=True)
    p_docker.add_argument('--compose', type=Path, default=ROOT / 'compose.vpn.yml')
    p_docker.add_argument('--port', type=int, default=None)
    p_docker.add_argument('--healthy-timeout', type=float, default=240.0)
    p_docker.add_argument('--out', type=Path, required=True)
    p_docker.add_argument('--summary', type=Path, default=None)

    p_proxies = sub.add_parser('proxies', help='run proxy-workbench run on a sample of proxies.txt')
    p_proxies.add_argument('--executable', required=True)
    p_proxies.add_argument('--list', dest='list_path', type=Path, default=None)
    p_proxies.add_argument('--lines', type=int, default=PROXIES_SAMPLE_LINES)
    p_proxies.add_argument('--out', type=Path, required=True)
    p_proxies.add_argument('--summary', type=Path, default=None)

    p_tc = sub.add_parser('test-call', help='count how many free servers pass the trial voice call')
    p_tc.add_argument('--executable', required=True)
    p_tc.add_argument('--sample', type=int, default=TEST_CALL_SAMPLE)
    p_tc.add_argument('--duration', type=float, default=10.0)
    p_tc.add_argument('--min-pass', type=int, default=TEST_CALL_MIN_PASS)
    p_tc.add_argument('--archive', type=Path, default=None)
    p_tc.add_argument('--out', type=Path, required=True)
    p_tc.add_argument('--summary', type=Path, default=None)

    p_sum = sub.add_parser('summarize', help='combine part JSON files into live.json and Markdown summary')
    p_sum.add_argument('--parts-dir', type=Path, required=True)
    p_sum.add_argument('--out', type=Path, required=True)
    p_sum.add_argument('--summary', type=Path, default=None)

    args = parser.parse_args(argv)
    if args.command == 'summarize':
        doc = summarize_parts(_load_parts_dir(args.parts_dir))
        _write_json(args.out, doc)
        text = render_summary(doc)
        if args.summary is not None:
            _append_summary(args.summary, text)
        print(_guard_output(text), flush=True)
        return 0 if doc['ok'] else 1

    if args.command == 'connect':
        result = run_connect(
            args.executable,
            presses=args.presses,
            parallel=args.parallel,
            archive=args.archive,
            connect_timeout=args.timeout,
        )
    elif args.command == 'kill-switch':
        result = run_kill_switch(
            args.executable,
            archive=args.archive,
            connect_timeout=args.connect_timeout,
            reconnect_timeout=args.reconnect_timeout,
        )
    elif args.command == 'opens':
        result = run_opens(args.engine, list_path=args.list_path, budget=args.budget)
    elif args.command == 'docker':
        result = run_docker(
            args.image,
            compose_file=args.compose,
            port=args.port,
            healthy_timeout=args.healthy_timeout,
        )
    elif args.command == 'test-call':
        result = run_test_call(
            args.executable,
            sample=args.sample,
            duration=args.duration,
            min_pass=args.min_pass,
            archive=args.archive,
        )
    else:
        result = run_proxies(args.executable, list_path=args.list_path, lines=args.lines)

    _write_json(args.out, result)
    # The log of the job names the defect, so nobody has to download the result to learn it.
    print(_guard_output(json.dumps(result, ensure_ascii=False)), flush=True)
    if args.summary is not None:
        _append_summary(args.summary, f"{args.command}: {'PASS' if result.get('ok') else 'FAIL'} ({result.get('defect') or '-'})\n")
    return 0 if result.get('ok') else 1


if __name__ == '__main__':
    raise SystemExit(main())
