#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""OS-specific network lab, trust store, packet monitors, process helpers, and parsers.

Only ever alters a disposable GitHub-hosted runner. All pure parsers are unit-testable
offline without elevated privileges.
"""
from __future__ import annotations

from collections import Counter, deque
from contextlib import suppress
import ctypes
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

from .leak_peer import SERVER_IP, SITE_IP, SITE_IP6_LINUX, SITE_IP6_PUBLIC, ZONE

PLATFORMS = ('linux', 'darwin', 'win32')
NETNS = 'pwb-site'
LINUX_EXT_HOST, LINUX_EXT_PEER = 'pwb-ext0', 'pwb-ext1'
LINUX_NET2_HOST, LINUX_NET2_PEER = 'pwb-net2a', 'pwb-net2b'
LINUX_EXT_IP_HOST, LINUX_EXT_IP_PEER = '10.201.0.2', '10.201.0.1'
LINUX_EXT_IP6_HOST, LINUX_EXT_IP6_PEER = 'fd42:201::2', 'fd42:201::1'
LINUX_NET2_IP_HOST, LINUX_NET2_IP_PEER = '10.202.0.2', '10.202.0.1'
LINUX_NET2_IP6_HOST, LINUX_NET2_IP6_PEER = 'fd42:202::2', 'fd42:202::1'
NFT_TABLE = 'pwb_leak_watch'
MAC_ANCHOR = 'com.apple/proxy-workbench-device'
MAC_TRUST_RIGHT = 'com.apple.trust-settings.admin'
MAC_KEYCHAIN = '/Library/Keychains/System.keychain'
WATCH_IPV4 = (SITE_IP, '1.1.1.1', '8.8.8.8', '9.9.9.9')
WATCH_IPV6_LINUX = (SITE_IP6_LINUX,)
WATCH_IPV6_PUBLIC = (SITE_IP6_PUBLIC,)
WIN_EXCLUDE_NIC = ('loopback', 'wintun', 'pwbopen0', 'teredo', 'isatap', 'wan miniport', 'bluetooth')
MAX_SAMPLES = 200
_ROUTE_PROBE4 = '192.0.2.0/24'
_ROUTE_PROBE6 = '2001:db8::/32'
_PWB_DEV_FOLDER = 'proxy-workbench-device'


def require_disposable(environ=None, platform=None):
    """Refuse to alter any machine other than a disposable GitHub-hosted runner."""
    env = os.environ if environ is None else environ
    plat = sys.platform if platform is None else platform
    if env.get('GITHUB_ACTIONS') != 'true' or env.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        raise RuntimeError('disposable_machine_required')
    if plat not in PLATFORMS:
        raise RuntimeError(f'unsupported_platform: {plat}')


def run_cmd(argv, *, stdin=None, timeout=30, env=None, check=False, **identity):
    """Run a subprocess safely, returning (returncode, combined_output)."""
    try:
        proc = subprocess.run(
            argv,
            input=stdin.encode('utf-8') if isinstance(stdin, str) else stdin,
            stdin=subprocess.DEVNULL if stdin is None else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            env=env,
            **identity,
        )
        out = proc.stdout.decode('utf-8', 'replace')
        if check and proc.returncode != 0:
            raise RuntimeError(f'{argv} exited {proc.returncode}: {out[-600:]}')
        return proc.returncode, out
    except (OSError, subprocess.SubprocessError) as exc:
        if check:
            raise RuntimeError(f'{argv} failed: {exc}') from exc
        return -1, str(exc)


def powershell(script, *, timeout=30):
    """Run Windows PowerShell 5.1 without inheriting PowerShell 7's PSModulePath."""
    env = {k: v for k, v in os.environ.items() if k.upper() != 'PSMODULEPATH'}
    code, out = run_cmd(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
        timeout=timeout,
        env=env,
    )
    if code != 0:
        raise RuntimeError(f'powershell failed ({code}): {out[-600:]}')
    return out


def is_admin():
    if sys.platform == 'win32':
        with suppress(OSError):
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        return False
    return os.geteuid() == 0


# ---------------------------------------------------------------- pure parsers

_NFT_COUNTER_RE = re.compile(r'counter\s+packets\s+(\d+)\s+bytes\s+(\d+)(?:[^\n]*?comment\s+"([^"]+)")?')


def parse_nft_counters(text):
    """Parse `nft list table inet pwb_leak_watch` output -> {comment_or_idx: (packets, bytes)}."""
    found = {}
    idx = 0
    for line in text.splitlines():
        m = _NFT_COUNTER_RE.search(line)
        if not m:
            continue
        packets, nbytes = int(m.group(1)), int(m.group(2))
        key = m.group(3) or f'rule_{idx}'
        idx += 1
        found[key] = (packets, nbytes)
    return found


_PF_EVAL_RE = re.compile(r'\[[^\]]*Packets:\s*(\d+)\s+Bytes:\s*(\d+)')


def parse_pf_rules(text):
    """Parse `pfctl -a <anchor> -vs rules` -> {'rules': int, 'blocked_packets': int, 'passed_packets': int}."""
    rules = 0
    blocked = 0
    passed = 0
    last_action = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith('block '):
            rules += 1
            last_action = 'block'
        elif stripped.startswith('pass '):
            rules += 1
            last_action = 'pass'
        elif m := _PF_EVAL_RE.search(stripped):
            pkts = int(m.group(1))
            if last_action == 'block':
                blocked += pkts
            elif last_action == 'pass':
                passed += pkts
    return {'rules': rules, 'blocked_packets': blocked, 'passed_packets': passed}


_PKTMON_COMP_RE = re.compile(r'^\s*(\d+)\s+([0-9A-Fa-f]{2}(?:-[0-9A-Fa-f]{2}){5}|\S+)\s+(.+?)\s*$')


def parse_pktmon_components(text, *, exclude=WIN_EXCLUDE_NIC):
    """Parse `pktmon comp list` output -> list of (id: int, name: str) for real NICs."""
    comps = []
    in_nic_section = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        lower = stripped.lower()
        if 'network adapter' in lower or 'ethernet' in lower:
            if not re.match(r'^\d+\s', stripped):
                in_nic_section = True
                continue
        if stripped.startswith('---') or lower.startswith('id '):
            continue
        if lower.startswith('miniport') or lower.startswith('protocol') or lower.startswith('filter'):
            # Only collect physical/virtual NIC adapters, stop on non-adapter sections if present.
            if 'miniport' in lower:
                in_nic_section = True
            elif in_nic_section and not re.match(r'^\d+\s', stripped):
                in_nic_section = False
            continue
        m = _PKTMON_COMP_RE.match(line)
        if not m:
            continue
        cid = int(m.group(1))
        name = m.group(3).strip()
        # Accept MAC-like entries even if section header text varies by Windows locale.
        has_mac = bool(re.fullmatch(r'[0-9A-Fa-f]{2}(?:-[0-9A-Fa-f]{2}){5}', m.group(2)))
        if (in_nic_section or has_mac) and not any(bad in name.lower() for bad in exclude):
            comps.append((cid, name))
    return comps


_PKTMON_COUNTER_ROW = re.compile(r'^\s*(\d+)\s+(.+?)\s{2,}(\d+)\s+(\d+)\s*$')
_PKTMON_DIR_LINE = re.compile(r'(Tx|Out|Outbound)\s*[:=]?\s*(\d+)\s*(?:pkts|packets)?', re.I)


def parse_pktmon_counters(text, component_ids=None):
    """Parse `pktmon counters` -> {'tx_packets': int, 'rx_packets': int, 'raw_components': dict}.

    Supports both tabular (`Id Name InCount OutCount`) and per-component block formats.
    """
    allowed = None if component_ids is None else {int(c) for c in component_ids}
    tx_total = 0
    rx_total = 0
    comps = {}
    current_id = None

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        m_tab = _PKTMON_COUNTER_ROW.match(line)
        if m_tab:
            cid = int(m_tab.group(1))
            if allowed is not None and cid not in allowed:
                continue
            c_in, c_out = int(m_tab.group(3)), int(m_tab.group(4))
            comps[cid] = {'rx': c_in, 'tx': c_out}
            rx_total += c_in
            tx_total += c_out
            continue
        m_id = re.match(r'^(?:NIC|Component)\s+(\d+)\b', stripped, re.I)
        if m_id:
            current_id = int(m_id.group(1))
            continue
        if current_id is not None and (allowed is None or current_id in allowed):
            m_tx = _PKTMON_DIR_LINE.search(stripped)
            if m_tx:
                val = int(m_tx.group(2))
                comps.setdefault(current_id, {'rx': 0, 'tx': 0})['tx'] += val
                tx_total += val
    return {'tx_packets': tx_total, 'rx_packets': rx_total, 'raw_components': comps}


_TCPDUMP_TS_RE = re.compile(r'^(?:\[[^\]]+\]\s+)?(\d+(?:\.\d+)?)\b')


def parse_tcpdump_timestamp(sample):
    """Extract float Unix epoch timestamp from a tcpdump -tt line (with optional [nic] prefix)."""
    m = _TCPDUMP_TS_RE.match(sample.strip())
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


def samples_before(samples, cutoff_epoch):
    """Return samples whose timestamp is <= cutoff_epoch (fail-closed if unparseable)."""
    out = []
    for sample in samples:
        ts = parse_tcpdump_timestamp(sample)
        if ts is None or ts <= cutoff_epoch:
            out.append(sample)
    return out


_PKTMON_COMP_DEF_RE = re.compile(r'Component(?: added: Id| removed: Id)?\s+(\d+),\s+Type\s+([^,]+),\s+Name\s+(.+)$')
_PKTMON_PKT_COMP_RE = re.compile(r'\bComponent\s+(\d+)\b')
_PKTMON_FLOW_RE = re.compile(r'Flow Counters: Component (\d+),')
_PKTMON_TS_RE = re.compile(r'::(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})(?:\.(\d+))?')


def read_pktmon_txt(path):
    """Read `pktmon etl2txt` output, handling UTF-16 BOM written by Windows pktmon."""
    with Path(path).open('rb') as stream:
        raw = stream.read(32 * 1024 * 1024 + 1)
    if not raw or len(raw) > 32 * 1024 * 1024:
        raise RuntimeError('empty or oversized pktmon report')
    enc = 'utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8'
    return raw.decode(enc, 'replace')


def check_pktmon_capture(report, control_ids, label):
    """Require loss-free ETW and final counters on the adapters proven by the control."""
    header = report.partition('\n')[0]
    if not all(re.search(rf'\b{field}: 0(?:,|\s|$)', header) for field in ('EventsLost', 'BuffersLost')):
        raise RuntimeError(f'pktmon missing header or lost events during {label}')
    # Component descriptions precede the final flow counters, never assume EOF.
    adapters = {m[1] for line in report.splitlines()
                if (m := _PKTMON_COMP_DEF_RE.search(line)) and m[2].strip() == 'Miniport'}
    recorded = adapters.intersection(_PKTMON_FLOW_RE.findall(report))
    if not control_ids or not control_ids.issubset(recorded):
        raise RuntimeError(f'pktmon missing control adapter or counters during {label}: '
                           f'control={sorted(control_ids)}, recorded={sorted(recorded)}')


def parse_pktmon_timestamp(line):
    """Extract UTC Unix epoch float from a pktmon etl2txt line, or None."""
    m = _PKTMON_TS_RE.search(line)
    if not m:
        return None
    try:
        dt = datetime.strptime(m.group(1), '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
        frac = float('0.' + m.group(2)) if m.group(2) else 0.0
        return dt.timestamp() + frac
    except ValueError:
        return None


def pktmon_hits_before(hits, cutoff_epoch):
    """Return pktmon hits whose timestamp is <= cutoff_epoch (fail-closed if unparseable)."""
    out = []
    for hit in hits:
        ts = parse_pktmon_timestamp(hit)
        if ts is None or ts <= cutoff_epoch:
            out.append(hit)
    return out


def parse_pktmon_txt(text, *, watch_ips=WATCH_IPV4, watch_ip6=WATCH_IPV6_PUBLIC, zone=ZONE):
    """Parse `pktmon etl2txt` output and return list of outgoing packets matching targets."""
    hits = []
    targets = tuple(watch_ips) + tuple(watch_ip6)
    lines = text.splitlines()
    bad_tokens = (*WIN_EXCLUDE_NIC, 'wfp')
    excluded_comps = set()
    for line in lines:
        m_def = _PKTMON_COMP_DEF_RE.search(line)
        if m_def:
            cid = int(m_def.group(1))
            desc = f'{m_def.group(2)} {m_def.group(3)}'.lower()
            if any(tok in desc for tok in bad_tokens):
                excluded_comps.add(cid)
    for i, line in enumerate(lines):
        if not any(tok in line for tok in ('Direction Tx', 'Direction Out', 'Tx,', 'Tx ')):
            # pktmon etl2txt often puts Direction on the header line and IP/DNS on the next line.
            continue
        m_cid = _PKTMON_PKT_COMP_RE.search(line)
        if m_cid and int(m_cid.group(1)) in excluded_comps:
            continue
        combined = line
        if i + 1 < len(lines) and not lines[i + 1].lstrip().startswith('['):
            combined += ' ' + lines[i + 1]
        if any(tok in combined for tok in ('DropReason', 'Drop ', 'Dropped')):
            continue
        matched_ip = any(f' > {ip}.' in combined or f' > {ip}:' in combined or f'-> {ip}' in combined
                         or f'dst {ip}' in combined for ip in targets)
        matched_zone = zone.casefold() in combined.casefold()
        if matched_ip or matched_zone:
            hits.append(combined.strip()[:420])
    return hits


def format_scene_table(rows):
    """Format aligned plain-text scene table for job logs."""
    header = f'{"Scene":<26} {"Status":<8} {"Ticks":>5} {"VPN":>5} {"Direct":>6} {"IPv6":>5} {"Ret(s)":>7}  Note'
    lines = [header, '-' * len(header)]
    for row in rows:
        ret = '-' if row.get('return_s') is None else f'{row["return_s"]:.2f}'
        lines.append(
            f'{row["scene"]:<26} {row["status"]:<8} {row.get("ticks", 0):>5} '
            f'{row.get("vpn", 0):>5} {row.get("direct", 0):>6} {row.get("ipv6", 0):>5} '
            f'{ret:>7}  {row.get("note", "")}'
        )
    return '\n'.join(lines)


# ---------------------------------------------------------------- trust store

class TrustedCA:
    """Temporarily trust our throwaway root CA in the OS trust store."""

    def __init__(self, root_path, cert_sha1):
        self.root_path = Path(root_path)
        self.cert_sha1 = cert_sha1
        self._linux_crt = Path('/usr/local/share/ca-certificates/pwb-leak-check.crt')
        self._mac_saved_auth = None
        self._installed = False

    def __enter__(self):
        try:
            self._install()
        except BaseException:
            self.cleanup()
            raise
        return self

    def _install(self):
        if sys.platform == 'linux':
            shutil.copyfile(self.root_path, self._linux_crt)
            self._installed = True
            os.chmod(self._linux_crt, 0o644)
            run_cmd(['update-ca-certificates'], check=True, timeout=60)
        elif sys.platform == 'darwin':
            clean_env = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'HOME': '/var/root'}
            add_cmd = ['/usr/bin/security', 'add-trusted-cert', '-d', '-r', 'trustRoot',
                       '-k', MAC_KEYCHAIN, str(self.root_path)]
            code, out = run_cmd(add_cmd, env=clean_env)
            if code != 0:
                print(f'WARN | direct macOS add-trusted-cert failed ({code}): {out.strip()[:240]}', flush=True)
                rc_r, saved_auth = run_cmd(
                    ['/usr/bin/security', 'authorizationdb', 'read', MAC_TRUST_RIGHT], env=clean_env)
                if rc_r or not saved_auth.strip():
                    raise RuntimeError('cannot save macOS trust policy')
                self._mac_saved_auth = saved_auth.partition('</plist>')[0] + (
                    '</plist>' if '</plist>' in saved_auth else '')
                write_cmd = ['/usr/bin/security', 'authorizationdb', 'write', MAC_TRUST_RIGHT, 'allow']
                rc_w, out_w = run_cmd(write_cmd, env=clean_env)
                if rc_w != 0:
                    print(f'WARN | authorizationdb write failed ({rc_w}): {out_w.strip()[:200]}', flush=True)
                    rc_w2, out_w2 = run_cmd(['/bin/launchctl', 'asuser', '0', *write_cmd], env=clean_env)
                    if rc_w2 != 0:
                        print(f'WARN | launchctl asuser 0 authorizationdb write failed ({rc_w2}): '
                              f'{out_w2.strip()[:200]}', flush=True)
                code2, out2 = run_cmd(add_cmd, env=clean_env)
                self._installed = code2 == 0
                self._restore_policy(clean_env)
                if code2 != 0:
                    raise RuntimeError(
                        f'macOS add-trusted-cert failed: direct=({code}) {out.strip()[:200]} | '
                        f'authdb_write=({rc_w}) {out_w.strip()[:160]} | '
                        f'retry=({code2}) {out2.strip()[:200]}'
                    )
            self._installed = True
        elif sys.platform == 'win32':
            run_cmd(['certutil.exe', '-addstore', '-f', 'Root', str(self.root_path)], check=True)
            self._installed = True

    def _restore_policy(self, env):
        if self._mac_saved_auth:
            run_cmd(['/usr/bin/security', 'authorizationdb', 'write', MAC_TRUST_RIGHT],
                    stdin=self._mac_saved_auth, env=env, check=True)
            self._mac_saved_auth = None

    def __exit__(self, *_):
        self.cleanup()

    def cleanup(self):
        if self._mac_saved_auth:
            self._restore_policy({'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'HOME': '/var/root'})
        if not self._installed:
            return
        self._installed = False
        if sys.platform == 'linux':
            with suppress(OSError):
                self._linux_crt.unlink(missing_ok=True)
            run_cmd(['update-ca-certificates', '--fresh'], timeout=60)
        elif sys.platform == 'darwin':
            clean_env = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'HOME': '/var/root'}
            run_cmd(['/usr/bin/security', 'remove-trusted-cert', '-d', str(self.root_path)], env=clean_env)
            run_cmd(['/usr/bin/security', 'delete-certificate', '-Z', self.cert_sha1, MAC_KEYCHAIN], env=clean_env)
        elif sys.platform == 'win32':
            run_cmd(['certutil.exe', '-delstore', 'Root', self.cert_sha1])


# ---------------------------------------------------------------- network lab

class NetworkLab:
    """Create a synthetic server endpoint and a 2nd interface that can be toggled off/on."""

    def __init__(self):
        self.mode = ''
        self.net2_created = False
        self.alias_added = False
        self.win_prev_conn = None
        self._linux_up = False
        self._mac_feth = False
        self.primary_nic = self._detect_primary_nic()
        self.has_ipv6 = self._detect_ipv6()

    @staticmethod
    def _detect_primary_nic():
        if sys.platform == 'linux':
            code, out = run_cmd(['ip', '-4', 'route', 'show', 'default'])
            m = re.search(r'\bdev\s+(\S+)', out)
            return m.group(1) if code == 0 and m else 'eth0'
        if sys.platform == 'darwin':
            code, out = run_cmd(['/sbin/route', '-n', 'get', '1.1.1.1'])
            m = re.search(r'^\s*interface:\s*(\S+)', out, re.M)
            return m.group(1) if code == 0 and m else 'en0'
        return None

    @staticmethod
    def _detect_ipv6():
        if sys.platform == 'linux':
            with suppress(OSError):
                return bool(Path('/proc/net/if_inet6').read_bytes().strip())
            return False
        with suppress(OSError), socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as s:
            s.bind(('::1', 0))
            return True
        return False

    def __enter__(self):
        try:
            if sys.platform == 'linux':
                self._setup_linux()
            elif sys.platform == 'darwin':
                self._setup_macos()
            else:
                self._setup_windows()
        except BaseException:
            self.cleanup()
            raise
        return self

    def __exit__(self, *_):
        self.cleanup()

    def _setup_linux(self):
        self.mode = 'linux-netns'
        run_cmd(['ip', 'netns', 'add', NETNS], check=True)
        self._linux_up = True
        run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', 'link', 'set', 'lo', 'up'], check=True)
        # Main veth pair carrying Trojan server + synthetic site.
        run_cmd(['ip', 'link', 'add', LINUX_EXT_HOST, 'type', 'veth', 'peer', 'name', LINUX_EXT_PEER,
                 'netns', NETNS], check=True)
        run_cmd(['ip', 'addr', 'add', f'{LINUX_EXT_IP_HOST}/24', 'dev', LINUX_EXT_HOST], check=True)
        run_cmd(['ip', 'link', 'set', LINUX_EXT_HOST, 'up'], check=True)
        run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', 'addr', 'add', f'{LINUX_EXT_IP_PEER}/24',
                 'dev', LINUX_EXT_PEER], check=True)
        run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', 'link', 'set', LINUX_EXT_PEER, 'up'], check=True)
        run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', 'addr', 'add', f'{SITE_IP}/32', 'dev', 'lo'], check=True)
        run_cmd(['ip', 'route', 'replace', f'{SITE_IP}/32', 'via', LINUX_EXT_IP_PEER,
                 'dev', LINUX_EXT_HOST], check=True)
        run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', 'route', 'replace', 'default',
                 'via', LINUX_EXT_IP_HOST, 'dev', LINUX_EXT_PEER], check=True)

        # 2nd interface veth pair for network-off/on toggle (route probe networks).
        run_cmd(['ip', 'link', 'add', LINUX_NET2_HOST, 'type', 'veth', 'peer', 'name', LINUX_NET2_PEER,
                 'netns', NETNS], check=True)
        run_cmd(['ip', 'addr', 'add', f'{LINUX_NET2_IP_HOST}/24', 'dev', LINUX_NET2_HOST], check=True)
        run_cmd(['ip', 'link', 'set', LINUX_NET2_HOST, 'up'], check=True)
        run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', 'addr', 'add', f'{LINUX_NET2_IP_PEER}/24',
                 'dev', LINUX_NET2_PEER], check=True)
        run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', 'link', 'set', LINUX_NET2_PEER, 'up'], check=True)
        run_cmd(['ip', 'route', 'replace', _ROUTE_PROBE4, 'via', LINUX_NET2_IP_PEER,
                 'dev', LINUX_NET2_HOST], check=True)

        if self.has_ipv6:
            c1, o1 = run_cmd(['ip', '-6', 'addr', 'add', f'{LINUX_EXT_IP6_HOST}/64', 'dev', LINUX_EXT_HOST, 'nodad'])
            c2, o2 = run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', '-6', 'addr', 'add', f'{LINUX_EXT_IP6_PEER}/64',
                              'dev', LINUX_EXT_PEER, 'nodad'])
            c3, o3 = run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', '-6', 'addr', 'add', f'{SITE_IP6_LINUX}/128',
                              'dev', 'lo', 'nodad'])
            c4, o4 = run_cmd(['ip', '-6', 'route', 'replace', f'{SITE_IP6_LINUX}/128', 'via', LINUX_EXT_IP6_PEER,
                              'dev', LINUX_EXT_HOST])
            c5, o5 = run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', '-6', 'route', 'replace', 'default',
                              'via', LINUX_EXT_IP6_HOST, 'dev', LINUX_EXT_PEER])
            c6, o6 = run_cmd(['ip', '-6', 'addr', 'add', f'{LINUX_NET2_IP6_HOST}/64', 'dev', LINUX_NET2_HOST, 'nodad'])
            c7, o7 = run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', '-6', 'addr', 'add', f'{LINUX_NET2_IP6_PEER}/64',
                              'dev', LINUX_NET2_PEER, 'nodad'])
            c8, o8 = run_cmd(['ip', '-6', 'route', 'replace', _ROUTE_PROBE6, 'via', LINUX_NET2_IP6_PEER,
                              'dev', LINUX_NET2_HOST])
            if any(c != 0 for c in (c1, c2, c3, c4, c5, c6, c7, c8)):
                raise RuntimeError(f'IPv6 lab incomplete: {(o1, o2, o3, o4, o5, o6, o7, o8)}')
        else:
            raise RuntimeError('Linux IPv6 is required for the direct control')

    def _cleanup_linux(self):
        run_cmd(['ip', 'route', 'del', _ROUTE_PROBE4])
        run_cmd(['ip', '-6', 'route', 'del', _ROUTE_PROBE6])
        run_cmd(['ip', 'route', 'del', f'{SITE_IP}/32'])
        run_cmd(['ip', '-6', 'route', 'del', f'{SITE_IP6_LINUX}/128'])
        run_cmd(['ip', 'link', 'del', LINUX_EXT_HOST])
        run_cmd(['ip', 'link', 'del', LINUX_NET2_HOST])
        run_cmd(['ip', 'netns', 'del', NETNS])
        self._linux_up = False

    def _setup_macos(self):
        self.mode = 'macos-lo-alias+feth'
        run_cmd(['/sbin/ifconfig', 'lo0', 'alias', SERVER_IP, '255.255.255.255'], check=True)
        self.alias_added = True
        run_cmd(['/sbin/ifconfig', 'feth0', 'create'], check=True)
        self._mac_feth = True
        run_cmd(['/sbin/ifconfig', 'feth1', 'create'], check=True)
        self.net2_created = True
        run_cmd(['/sbin/ifconfig', 'feth0', 'peer', 'feth1'], check=True)
        for nic, addr in (('feth0', '10.202.0.2'), ('feth1', '10.202.0.1')):
            run_cmd(['/sbin/ifconfig', nic, 'inet', addr, 'netmask', '255.255.255.0', 'up'], check=True)
        run_cmd(['/sbin/route', '-n', 'add', '-net', _ROUTE_PROBE4, '-interface', 'feth0'], check=True)

    def _setup_windows(self):
        self.mode = 'windows-loopback-alias+internal-vswitch'
        run_cmd(['netsh.exe', 'interface', 'ipv4', 'add', 'address', 'name=1',
                 f'address={SERVER_IP}', 'mask=255.255.255.255', 'store=active'], check=True)
        self.alias_added = True
        powershell("$ErrorActionPreference='Stop'; New-VMSwitch -Name pwbLeakLab -SwitchType Internal")
        self.net2_created = True
        powershell("$ErrorActionPreference='Stop'; "
                   "$nic = Get-NetAdapter -Name 'vEthernet (pwbLeakLab)'; "
                   "New-NetIPAddress -InterfaceIndex $nic.ifIndex -IPAddress 10.202.0.2 -PrefixLength 24; "
                   f"New-NetRoute -InterfaceIndex $nic.ifIndex -DestinationPrefix '{_ROUTE_PROBE4}' "
                   "-NextHop 10.202.0.1 -PolicyStore ActiveStore")

    @staticmethod
    def _windows_link(up):
        action, status = ('Enable', 'Up') if up else ('Disable', 'Disabled')
        powershell("$ErrorActionPreference='Stop'; $nic='vEthernet (pwbLeakLab)'; "
                   f"{action}-NetAdapter -Name $nic -Confirm:$false; "
                   "for ($i=0; $i -lt 100; $i++) { "
                   f"if ((Get-NetAdapter -Name $nic).Status -eq '{status}') {{ exit 0 }}; "
                   "Start-Sleep -Milliseconds 100 }; throw 'test adapter state did not change'")

    def ensure_windows_wininet(self):
        """Initialize WinINet LAN connection flags when a fresh CI profile has flags == 0."""
        if sys.platform != 'win32':
            return
        with suppress(Exception):
            sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'packaging' / 'native_checks'))
            import system_proxy_windows as spw
            flags = spw._flags()
            if flags == 0:
                self.win_prev_conn = flags
                spw._set_flags(spw._DIRECT | spw._DETECTING)

    def net_off(self):
        if sys.platform == 'linux':
            run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', 'link', 'set', LINUX_NET2_PEER, 'down'], check=True)
            # Keep the monitored veth alive. tcpdump exits on a local link-down.
            run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', 'link', 'set', LINUX_EXT_PEER, 'down'], check=True)
            run_cmd(['ip', 'route', 'replace', 'unreachable', _ROUTE_PROBE4])
            if self.has_ipv6:
                run_cmd(['ip', '-6', 'route', 'replace', 'unreachable', _ROUTE_PROBE6])
        elif sys.platform == 'darwin':
            run_cmd(['/sbin/route', '-n', 'delete', '-net', _ROUTE_PROBE4], check=True)
            run_cmd(['/sbin/ifconfig', 'feth1', 'down'], check=True)
        else:
            self._windows_link(False)

    def net_on(self):
        if sys.platform == 'linux':
            run_cmd(['ip', 'route', 'del', 'unreachable', _ROUTE_PROBE4])
            run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', 'link', 'set', LINUX_EXT_PEER, 'up'], check=True)
            run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', 'link', 'set', LINUX_NET2_PEER, 'up'], check=True)
            run_cmd(['ip', 'route', 'replace', f'{SITE_IP}/32', 'via', LINUX_EXT_IP_PEER, 'dev', LINUX_EXT_HOST])
            run_cmd(['ip', 'route', 'replace', _ROUTE_PROBE4, 'via', LINUX_NET2_IP_PEER, 'dev', LINUX_NET2_HOST])
            if self.has_ipv6:
                run_cmd(['ip', '-6', 'route', 'del', 'unreachable', _ROUTE_PROBE6])
                run_cmd(['ip', '-6', 'route', 'replace', f'{SITE_IP6_LINUX}/128',
                         'via', LINUX_EXT_IP6_PEER, 'dev', LINUX_EXT_HOST])
                run_cmd(['ip', '-6', 'route', 'replace', _ROUTE_PROBE6,
                         'via', LINUX_NET2_IP6_PEER, 'dev', LINUX_NET2_HOST])
        elif sys.platform == 'darwin':
            run_cmd(['/sbin/ifconfig', 'feth1', 'up'], check=True)
            run_cmd(['/sbin/route', '-n', 'add', '-net', _ROUTE_PROBE4, '-interface', 'feth0'], check=True)
        else:
            self._windows_link(True)

    def cleanup(self):
        if sys.platform == 'linux' and self._linux_up:
            self._cleanup_linux()
        elif sys.platform == 'darwin':
            if self._mac_feth:
                run_cmd(['/sbin/route', '-n', 'delete', '-net', _ROUTE_PROBE4])
                run_cmd(['/sbin/ifconfig', 'feth0', 'destroy'])
                if self.net2_created:
                    run_cmd(['/sbin/ifconfig', 'feth1', 'destroy'])
                self._mac_feth = False
            if self.alias_added:
                run_cmd(['/sbin/ifconfig', 'lo0', '-alias', SERVER_IP])
                self.alias_added = False
        elif sys.platform == 'win32':
            if self.net2_created:
                powershell("Remove-VMSwitch -Name pwbLeakLab -Force -ErrorAction Stop")
                self.net2_created = False
            if self.alias_added:
                run_cmd(['netsh.exe', 'interface', 'ipv4', 'delete', 'address', 'name=1', f'address={SERVER_IP}'])
                self.alias_added = False
            if self.win_prev_conn is not None:
                with suppress(Exception):
                    import system_proxy_windows as spw
                    spw._set_flags(self.win_prev_conn)
                self.win_prev_conn = None

    def real_nics(self):
        """Return list of real/non-TUN interfaces to monitor."""
        if sys.platform == 'linux':
            nics = [self.primary_nic, LINUX_EXT_HOST, LINUX_NET2_HOST]
            return [n for n in dict.fromkeys(nics) if n and (Path('/sys/class/net') / n).exists()]
        if sys.platform == 'darwin':
            nics = [self.primary_nic]
            if self._mac_feth:
                nics.append('feth0')
            return [n for n in dict.fromkeys(nics) if n]
        return []


# ---------------------------------------------------------------- packet monitors

def _is_relevant_tcpdump_line(line, watch_ips, zone=ZONE):
    """Filter out unrelated runner DNS traffic (e.g. github.com) while catching all probe leaks."""
    if any(f' > {ip}.' in line or f' > {ip}:' in line for ip in watch_ips):
        return True
    if zone.casefold() in line.casefold():
        return True
    return False


class _TcpdumpWatcher:
    def __init__(self, nic, watch_ips, bpf, *, outgoing_flag=('-Q', 'out')):
        self.nic = nic
        self.watch_ips = tuple(watch_ips)
        self.bpf = bpf
        self.outgoing_flag = outgoing_flag
        self.proc = None
        self.thread = None
        self.count = 0
        self.samples = deque(maxlen=MAX_SAMPLES)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._errors = deque(maxlen=8)

    def start(self):
        tool = '/usr/sbin/tcpdump' if sys.platform == 'darwin' else (shutil.which('tcpdump') or '/usr/bin/tcpdump')
        argv = [tool, '-n', '-tt', '-l', '--immediate-mode', *self.outgoing_flag, '-i', self.nic, '-s', '0', self.bpf]
        self.proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.errors = threading.Thread(target=self._read_errors, daemon=True)
        self.errors.start()
        self.thread = threading.Thread(target=self._read, name=f'tcpdump-{self.nic}', daemon=True)
        self.thread.start()
        if not self._ready.wait(8) or self.proc.poll() is not None:
            self.stop()
            raise RuntimeError(f'tcpdump not ready on {self.nic}: {list(self._errors)}')

    def _read_errors(self):
        for raw in self.proc.stderr:
            self._errors.append(raw[:240].decode('utf-8', 'replace').strip())
            if b'listening on' in raw:
                self._ready.set()

    def _read(self):
        assert self.proc is not None and self.proc.stdout is not None
        for raw in self.proc.stdout:
            if self._stop.is_set():
                break
            line = raw.decode('utf-8', 'replace').strip()
            if not line:
                continue
            if _is_relevant_tcpdump_line(line, self.watch_ips):
                with self._lock:
                    self.count += 1
                    self.samples.append(f'[{self.nic}] {line[:220]}')

    def snapshot(self):
        if self.proc is None or self.proc.poll() is not None or not self.thread.is_alive():
            raise RuntimeError(f'tcpdump stopped on {self.nic}')
        with self._lock:
            return self.count, list(self.samples)

    def stop(self):
        self._stop.set()
        if self.proc is not None:
            with suppress(OSError):
                self.proc.terminate()
            with suppress(subprocess.TimeoutExpired):
                self.proc.wait(3)
            if self.proc.poll() is None:
                with suppress(OSError):
                    self.proc.kill()
                with suppress(subprocess.TimeoutExpired):
                    self.proc.wait(2)
        if self.thread is not None:
            self.thread.join(2)
            self.errors.join(2)
            self.proc.stdout.close()
            self.proc.stderr.close()
            if any(re.search(r'\b[1-9]\d* packets dropped by kernel', s) for s in self._errors):
                raise RuntimeError(f'tcpdump dropped packets on {self.nic}')


class PacketMonitor:
    """Unified real-NIC packet monitor: nftables+tcpdump (Linux), tcpdump+pf (macOS), pktmon+WFP (Windows)."""

    def __init__(self, lab, report_dir=None, probe_uid=None):
        self.lab = lab
        self.report_dir = Path(report_dir) if report_dir else None
        self.probe_uid = probe_uid
        self._watchers = []
        self._watch_ips = WATCH_IPV4 + (WATCH_IPV6_LINUX if sys.platform == 'linux' else WATCH_IPV6_PUBLIC)
        self._nft_loaded = False
        self._pktmon_comps = []
        self._pktmon_control_ids = set()
        self._pktmon_etl = None
        self._pktmon_running = False
        self._capture_index = 0
        self.last_pktmon_diag = ''

    def __enter__(self):
        try:
            self.start()
        except BaseException:
            self.stop()
            raise
        return self

    def __exit__(self, *_):
        self.stop()

    def start(self):
        if sys.platform == 'linux':
            self._start_linux()
        elif sys.platform == 'darwin':
            self._start_macos()
        else:
            self._start_windows('control-pre')

    def _start_linux(self):
        self._load_nft()
        bpf = (f'host {SITE_IP} or host {SITE_IP6_LINUX} or host 1.1.1.1 or host 8.8.8.8 '
               f'or host 9.9.9.9 or port 53')
        for nic in self.lab.real_nics():
            watcher = _TcpdumpWatcher(nic, self._watch_ips, bpf, outgoing_flag=('-Q', 'out'))
            watcher.start()
            self._watchers.append(watcher)

    def _load_nft(self):
        rules = [
            f'add table inet {NFT_TABLE}',
            f'flush table inet {NFT_TABLE}',
            f'add chain inet {NFT_TABLE} out {{ type filter hook postrouting priority 300; policy accept; }}',
            f'add rule inet {NFT_TABLE} out oifname != "lo" oifname != "pwbopen0" '
            f'ip daddr {{ {", ".join(WATCH_IPV4)} }} counter comment "pwb_v4"',
            f'add rule inet {NFT_TABLE} out oifname != "lo" oifname != "pwbopen0" '
            f'ip6 daddr {{ {", ".join(WATCH_IPV6_LINUX)} }} counter comment "pwb_v6"',
            f'add rule inet {NFT_TABLE} out oifname != "lo" oifname != "pwbopen0" '
            f'meta l4proto {{ udp, tcp }} th dport 53 counter comment "pwb_dns"',
        ]
        if self.probe_uid is not None:
            rules.append(
                f'add rule inet {NFT_TABLE} out oifname != "lo" oifname != "pwbopen0" '
                f'meta skuid {int(self.probe_uid)} counter comment "pwb_probe"'
            )
        code, out = run_cmd(['nft', '-f', '-'], stdin='\n'.join(rules) + '\n')
        if code:
            raise RuntimeError(f'nft monitor unavailable: {out.strip()[:200]}')
        self._nft_loaded = True

    def _start_macos(self):
        bpf = (f'host {SITE_IP} or host {SITE_IP6_PUBLIC} or host 1.1.1.1 or host 8.8.8.8 '
               f'or host 9.9.9.9 or port 53')
        for nic in self.lab.real_nics():
            watcher = _TcpdumpWatcher(nic, self._watch_ips, bpf, outgoing_flag=('-Q', 'out'))
            watcher.start()
            self._watchers.append(watcher)

    def _start_windows(self, label):
        self._capture_index += 1
        diag_parts = [f'capture={label}-{self._capture_index}']
        code, out = run_cmd(['pktmon', 'comp', 'list'])
        if code == 0:
            self._pktmon_comps = parse_pktmon_components(out)
            print(f'pktmon [{label}] comps ({len(self._pktmon_comps)}): {self._pktmon_comps}', flush=True)
            diag_parts.append(f'comps={self._pktmon_comps}')
        else:
            print(f'WARN | pktmon comp list failed ({code}): {out.strip()[:300]}', flush=True)
            self._pktmon_comps = []
            diag_parts.append(f'comp_list_err={code}:{out.strip()[:300]}')
        run_cmd(['pktmon', 'filter', 'remove'])
        filter_notes = []
        for ip in (*WATCH_IPV4, *WATCH_IPV6_PUBLIC):
            fc, fout = run_cmd(['pktmon', 'filter', 'add', '-i', ip])
            filter_notes.append(f'{ip}:{fc}')
            if fc != 0:
                raise RuntimeError(f'pktmon filter {ip} failed ({fc}): {fout.strip()[:160]}')
        fc, fout = run_cmd(['pktmon', 'filter', 'add', '-p', '53'])
        filter_notes.append(f'p53:{fc}')
        if fc != 0:
            raise RuntimeError(f'pktmon DNS filter failed ({fc}): {fout.strip()[:160]}')
        diag_parts.append('filters=' + ','.join(filter_notes))
        base = self.report_dir or Path(tempfile.gettempdir())
        base.mkdir(parents=True, exist_ok=True)
        self._pktmon_etl = base / f'pktmon-{label}-{self._capture_index}.etl'
        # Capture every NIC, including adapters added after a core restart.
        run_cmd(['pktmon', 'start', '--capture', '--comp', 'nics', '--pkt-size', '512',
                 '--file-name', str(self._pktmon_etl), '--log-mode', 'circular', '--file-size', '64'],
                check=True)
        self.last_pktmon_diag = ' | '.join(diag_parts)
        self._pktmon_running = True

    def finalize_windows_capture(self, label):
        """Stop current pktmon ETL capture, convert to text, parse outgoing leak hits, and return hits."""
        if sys.platform != 'win32' or not self._pktmon_running:
            raise RuntimeError(f'pktmon was not recording {label}')
        run_cmd(['pktmon', 'stop'], check=True)
        self._pktmon_running = False
        etl = self._pktmon_etl
        if etl is None or not etl.is_file() or not 0 < etl.stat().st_size < 64 * 1024 * 1024:
            raise RuntimeError(f'pktmon capture missing, empty or full during {label}')
        txt = etl.with_suffix('.txt')
        code, out = run_cmd(['pktmon', 'etl2txt', str(etl), '--out', str(txt)], timeout=60)
        if code != 0 or not txt.exists():
            code, out = run_cmd(['pktmon', 'format', str(etl), '-o', str(txt)], timeout=60)
        if code or not txt.is_file():
            raise RuntimeError(f'pktmon etl2txt failed: {out.strip()[:200]}')
        report = read_pktmon_txt(txt)
        hits = parse_pktmon_txt(report)
        if label == 'control-pre':
            self._pktmon_control_ids = {m[1] for hit in hits if (m := _PKTMON_PKT_COMP_RE.search(hit))}
        check_pktmon_capture(report, self._pktmon_control_ids, label)
        print(f'pktmon ETL [{label}] | comps={len(self._pktmon_comps)} outgoing_hits={len(hits)}', flush=True)
        return hits

    def restart_windows_capture(self, label):
        if sys.platform == 'win32':
            if self._pktmon_running:
                raise RuntimeError('a pktmon recording has not been checked')
            self._start_windows(label)

    def snapshot(self):
        snap = {'total': 0, 'nft_total': 0, 'nft_by_rule': {}, 'tcpdump_count': 0,
                'pktmon_tx': 0, 'samples': []}
        if sys.platform == 'linux':
            if self._nft_loaded:
                code, out = run_cmd(['nft', 'list', 'table', 'inet', NFT_TABLE])
                by_rule = parse_nft_counters(out)
                required = {'pwb_v4', 'pwb_v6', 'pwb_dns'}
                if self.probe_uid is not None:
                    required.add('pwb_probe')
                if code or not required.issubset(by_rule):
                    raise RuntimeError(f'nft monitor lost counters: {required - by_rule.keys()}')
                snap['nft_by_rule'] = {k: v[0] for k, v in by_rule.items()}
                # Count the dedicated UID and target addresses. tcpdump checks system DNS by name.
                snap['nft_total'] = sum(v[0] for k, v in by_rule.items() if k != 'pwb_dns')
        if sys.platform in ('linux', 'darwin'):
            for w in self._watchers:
                cnt, samples = w.snapshot()
                snap['tcpdump_count'] += cnt
                snap['samples'].extend(samples)
            snap['total'] = snap['tcpdump_count']
        elif sys.platform == 'win32' and self._pktmon_running:
            code, out = run_cmd(['pktmon', 'counters'])
            if code == 0:
                ids = [c for c, _ in self._pktmon_comps] or None
                parsed = parse_pktmon_counters(out, component_ids=ids)
                snap['pktmon_tx'] = parsed['tx_packets']
                snap['total'] = parsed['tx_packets']
        return snap

    def delta(self, before, after):
        """Return count delta and new sample lines between two snapshots."""
        diff_total = max(0, after['total'] - before['total'])
        diff_nft = max(0, after.get('nft_total', 0) - before.get('nft_total', 0))
        if sys.platform != 'win32' and (after['total'] < before['total']
                                        or after.get('nft_total', 0) < before.get('nft_total', 0)):
            raise RuntimeError('packet counters reset during capture')
        previous = Counter(before.get('samples', ()))
        new_samples = []
        for sample in after.get('samples', ()):
            if previous[sample]:
                previous[sample] -= 1
            else:
                new_samples.append(sample)
        if sys.platform != 'win32' and diff_total != len(new_samples):
            raise RuntimeError(f'incomplete packet history ({len(new_samples)} of {diff_total})')
        return {'total': diff_total, 'nft_total': diff_nft, 'samples': new_samples}

    def firewall_active(self):
        if sys.platform == 'linux':
            code, out = run_cmd(['nft', 'list', 'tables'])
            return code == 0 and 'proxy-workbench-device' in out, out.strip()[:200]
        if sys.platform == 'darwin':
            code, out = run_cmd(['/sbin/pfctl', '-a', MAC_ANCHOR, '-vs', 'rules'])
            parsed = parse_pf_rules(out)
            return code == 0 and parsed['rules'] > 0, str(parsed)
        if sys.platform == 'win32':
            with tempfile.NamedTemporaryFile(suffix='.xml', delete=False) as tmp:
                tmp_path = Path(tmp.name)
            try:
                code, out = run_cmd(['netsh.exe', 'wfp', 'show', 'filters', f'file={tmp_path}'], timeout=25)
                if code != 0 or not tmp_path.exists():
                    return False, out.strip()[:200]
                if tmp_path.stat().st_size > 64 * 1024 * 1024:
                    raise RuntimeError('oversized WFP filter report')
                text = tmp_path.read_text('utf-8', 'replace')
                found = ('Proxy Workbench kill switch' in text
                         or '9fe5f78b-891c-4384-ad56-8ae654465d71' in text.lower())
                return found, f'xml_bytes={len(text)}'
            finally:
                with suppress(OSError):
                    tmp_path.unlink(missing_ok=True)
        return False, 'unknown'

    def stop(self):
        errors = []
        for watcher in self._watchers:
            try:
                watcher.stop()
            except RuntimeError as exc:
                errors.append(str(exc))
        self._watchers.clear()
        if sys.platform == 'linux' and self._nft_loaded:
            run_cmd(['nft', 'delete', 'table', 'inet', NFT_TABLE])
            self._nft_loaded = False
        if sys.platform == 'win32':
            if self._pktmon_running:
                run_cmd(['pktmon', 'stop'])
                self._pktmon_running = False
            run_cmd(['pktmon', 'filter', 'remove'])
        if errors:
            raise RuntimeError(', '.join(errors))


# ---------------------------------------------------------------- processes & state

def list_processes():
    """Return list of (pid: int, cmdline: str)."""
    rows = []
    if sys.platform == 'win32':
        out = powershell(
            'Get-CimInstance Win32_Process | ForEach-Object { "$($_.ProcessId)`t$($_.CommandLine)" }'
        )
        for line in out.splitlines():
            pid_s, sep, cmd = line.partition('\t')
            if sep and pid_s.strip().isdigit():
                rows.append((int(pid_s.strip()), cmd.strip()))
    else:
        _, out = run_cmd(['ps', '-axww', '-o', 'pid=,command='])
        for line in out.splitlines():
            parts = line.strip().split(None, 1)
            if parts and parts[0].isdigit():
                rows.append((int(parts[0]), parts[1] if len(parts) > 1 else ''))
    return rows


def find_device_pids():
    """Return (core_pids, host_pids) belonging to proxy-workbench whole-computer mode."""
    core, host = [], []
    for pid, cmd in list_processes():
        if 'Get-CimInstance' in cmd or 'leaktest.py' in cmd:
            continue
        if 'elevated_host' in cmd:
            host.append(pid)
        elif _PWB_DEV_FOLDER in cmd:
            core.append(pid)
    return core, host


def pid_alive(pid):
    """Return True if process `pid` is still running."""
    pid = int(pid)
    if sys.platform == 'win32':
        SYNCHRONIZE = 0x00100000
        WAIT_TIMEOUT = 0x00000102
        k32 = ctypes.windll.kernel32
        handle = k32.OpenProcess(SYNCHRONIZE, False, pid)
        if not handle:
            return False
        try:
            return k32.WaitForSingleObject(handle, 0) == WAIT_TIMEOUT
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def kill_hard(pid):
    if sys.platform == 'win32':
        handle = ctypes.windll.kernel32.OpenProcess(1, False, int(pid))  # PROCESS_TERMINATE
        if handle:
            try:
                if not ctypes.windll.kernel32.TerminateProcess(handle, 9):
                    raise ctypes.WinError()
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)
        else:
            os.kill(int(pid), signal.SIGTERM)
    else:
        os.kill(int(pid), signal.SIGKILL)


def pause_pids(pids):
    for pid in pids:
        if sys.platform == 'win32':
            _win_nt_suspend(pid, suspend=True)
        else:
            with suppress(ProcessLookupError):
                os.kill(int(pid), signal.SIGSTOP)


def resume_pids(pids):
    for pid in pids:
        if sys.platform == 'win32':
            _win_nt_suspend(pid, suspend=False)
        else:
            with suppress(ProcessLookupError):
                os.kill(int(pid), signal.SIGCONT)


def _win_nt_suspend(pid, *, suspend):
    PROCESS_SUSPEND_RESUME = 0x0800
    k32 = ctypes.windll.kernel32
    ntdll = ctypes.windll.ntdll
    handle = k32.OpenProcess(PROCESS_SUSPEND_RESUME, False, int(pid))
    if not handle:
        raise ctypes.WinError()
    try:
        fn = ntdll.NtSuspendProcess if suspend else ntdll.NtResumeProcess
        if fn(handle) != 0:
            raise RuntimeError(f'could not change suspension of pid {pid}')
    finally:
        k32.CloseHandle(handle)


def _stop_bus(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def desktop_user(stack, data_dir):
    """Run the system switch as the runner login. A privileged CLI cannot own its desktop."""
    require_disposable()
    if sys.platform == 'win32':
        return {}
    import pwd
    uid = int(os.environ['SUDO_UID'])
    if uid <= 0:
        raise RuntimeError('system proxy needs the runner desktop login')
    login = pwd.getpwuid(uid)
    gid = login.pw_gid
    # Give the login only this disposable CLI profile, after the elevated session ended.
    data_dir.parent.chmod(0o711)
    for path in data_dir.rglob('*'):
        os.chown(path, uid, gid, follow_symlinks=False)
    os.chown(data_dir, uid, gid)
    env = dict(os.environ, HOME=login.pw_dir, USER=login.pw_name, LOGNAME=login.pw_name)
    identity = dict(user=uid, group=gid, extra_groups=os.getgrouplist(login.pw_name, gid), env=env)
    if sys.platform == 'linux':
        runtime = Path(f'/run/user/{uid}')
        if not runtime.exists():
            runtime.mkdir(mode=0o700, parents=True)
            os.chown(runtime, uid, gid)
        if runtime.is_symlink() or runtime.stat().st_uid != uid:
            raise RuntimeError('unsafe runtime directory')
        bus = runtime / 'bus'
        address = f'unix:path={bus}'
        env.update(XDG_RUNTIME_DIR=str(runtime), XDG_CURRENT_DESKTOP='GNOME',
                   DBUS_SESSION_BUS_ADDRESS=address)
        if not bus.exists():
            proc = subprocess.Popen(['dbus-daemon', '--session', '--nofork', '--address=' + address],
                                    stdin=subprocess.DEVNULL, **identity)
            stack.callback(_stop_bus, proc)
            deadline = time.monotonic() + 10
            while not bus.is_socket():
                if proc.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError('GNOME settings bus did not start')
                time.sleep(0.05)
    return identity


def desktop_proxy(identity):
    if sys.platform == 'linux':
        values = []
        for child, key in [('', 'mode'), ('.http', 'host'), ('.http', 'port'),
                           ('.https', 'host'), ('.https', 'port')]:
            _, value = run_cmd(['gsettings', 'get', 'org.gnome.system.proxy' + child, key],
                               check=True, timeout=5, **identity)
            values.append(f'{child}.{key}={value.strip()}')
        return ' '.join(values)
    if sys.platform == 'darwin':
        return run_cmd(['/usr/sbin/scutil', '--proxy'], check=True, **identity)[1].strip()
    return _read_windows_proxy()


def _read_windows_proxy():
    """Read Windows HKCU Internet Settings proxy values safely without PowerShell failures."""
    import winreg
    path = r'Software\Microsoft\Windows\CurrentVersion\Internet Settings'
    vals = {}
    with suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
        for name in ('ProxyEnable', 'ProxyServer', 'ProxyOverride'):
            try:
                value, _kind = winreg.QueryValueEx(key, name)
            except FileNotFoundError:
                value = ''
            except OSError:
                value = ''
            vals[name] = value
    return (
        f'ProxyEnable={vals.get("ProxyEnable", "")} '
        f'ProxyServer={vals.get("ProxyServer", "")} '
        f'ProxyOverride={vals.get("ProxyOverride", "")}'
    )


def observe_machine():
    """Snapshot links, firewall tables, and system proxy settings for restoration checks."""
    state = {'platform': sys.platform}
    core_pids, host_pids = find_device_pids()
    state['device_pids'] = sorted(core_pids + host_pids)
    if sys.platform == 'linux':
        state['links'] = sorted(os.listdir('/sys/class/net'))
        _, tables = run_cmd(['nft', 'list', 'tables'])
        state['pwb_nft'] = 'proxy-workbench-device' in tables
        _, r4 = run_cmd(['ip', '-4', 'rule'])
        state['pwb_rules4'] = [ln.strip() for ln in r4.splitlines()
                               if ln.partition(':')[0].isdigit() and 8700 <= int(ln.partition(':')[0]) <= 9010]
    elif sys.platform == 'darwin':
        _, links = run_cmd(['/sbin/ifconfig', '-l'])
        state['links'] = links.split()
        _, pf = run_cmd(['/sbin/pfctl', '-a', MAC_ANCHOR, '-s', 'rules'])
        state['pf_rules'] = [ln for ln in pf.splitlines() if ln.startswith(('pass', 'block'))]
        _, proxy = run_cmd(['/usr/sbin/scutil', '--proxy'])
        state['os_proxy'] = proxy.strip()
    else:
        state['links'] = powershell('(Get-NetAdapter -IncludeHidden | Sort-Object Name).Name -join ","').strip()
        state['os_proxy'] = _read_windows_proxy()
    return state


def is_cleanly_restored(before):
    now = observe_machine()
    problems = []
    if now['device_pids']:
        problems.append(f'leftover device pids: {now["device_pids"]}')
    if sys.platform == 'linux':
        if now.get('pwb_nft'):
            problems.append('leftover nft table proxy-workbench-device')
        if now.get('pwb_rules4'):
            problems.append(f'leftover ip rules: {now["pwb_rules4"]}')
        if 'pwbopen0' in now.get('links', ()):
            problems.append('leftover pwbopen0 link')
    elif sys.platform == 'darwin':
        if now.get('pf_rules'):
            problems.append(f'leftover pf rules: {now["pf_rules"]}')
    else:
        if 'pwbopen0' in now.get('links', ''):
            problems.append('leftover pwbopen0 adapter')
    return not problems, problems, now


def wait_cleanly_restored(before, timeout=20.0, interval=0.3):
    """Poll `is_cleanly_restored(before)` until clean or `timeout` seconds elapse."""
    deadline = time.monotonic() + timeout
    while True:
        ok, probs, now = is_cleanly_restored(before)
        if ok or time.monotonic() >= deadline:
            return ok, probs, now
        time.sleep(interval)
