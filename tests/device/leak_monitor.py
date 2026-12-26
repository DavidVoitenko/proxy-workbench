#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""OS-specific network lab, trust store, packet monitors, process helpers, and parsers.

Only ever alters a disposable GitHub-hosted runner. All pure parsers are unit-testable
offline without elevated privileges.
"""
from __future__ import annotations

from collections import deque
from contextlib import suppress
import ctypes
import ipaddress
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from leak_peer import SERVER_IP, SITE_IP, SITE_IP6_LINUX, SITE_IP6_PUBLIC, ZONE  # noqa: E402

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


def run_cmd(argv, *, stdin=None, timeout=30, env=None, check=False):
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


def parse_pktmon_txt(text, *, watch_ips=WATCH_IPV4, watch_ip6=WATCH_IPV6_PUBLIC, zone=ZONE):
    """Parse `pktmon etl2txt` output and return list of outgoing packets matching targets."""
    hits = []
    targets = tuple(watch_ips) + tuple(watch_ip6)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if not any(tok in line for tok in ('Direction Tx', 'Direction Out', 'Tx,', 'Tx ')):
            # pktmon etl2txt often puts Direction on the header line and IP/DNS on the next line.
            continue
        combined = line
        if i + 1 < len(lines) and not lines[i + 1].lstrip().startswith('['):
            combined += ' ' + lines[i + 1]
        matched_ip = any(f' > {ip}.' in combined or f' > {ip}:' in combined or f'-> {ip}' in combined
                         or f'dst {ip}' in combined for ip in targets)
        matched_zone = zone in combined
        if matched_ip or matched_zone:
            hits.append(combined.strip()[:240])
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
        if sys.platform == 'linux':
            shutil.copyfile(self.root_path, self._linux_crt)
            os.chmod(self._linux_crt, 0o644)
            run_cmd(['update-ca-certificates'], check=True, timeout=60)
            self._installed = True
        elif sys.platform == 'darwin':
            _, self._mac_saved_auth = run_cmd(
                ['/usr/bin/security', 'authorizationdb', 'read', MAC_TRUST_RIGHT], check=True)
            run_cmd(['/usr/bin/security', 'authorizationdb', 'write', MAC_TRUST_RIGHT, 'allow'], check=True)
            run_cmd(['/usr/bin/security', 'add-trusted-cert', '-d', '-r', 'trustRoot',
                     '-k', MAC_KEYCHAIN, str(self.root_path)], check=True)
            self._installed = True
        elif sys.platform == 'win32':
            run_cmd(['certutil.exe', '-addstore', '-f', 'Root', str(self.root_path)], check=True)
            self._installed = True
        return self

    def __exit__(self, *_):
        self.cleanup()

    def cleanup(self):
        if not self._installed:
            return
        self._installed = False
        if sys.platform == 'linux':
            with suppress(OSError):
                self._linux_crt.unlink(missing_ok=True)
            run_cmd(['update-ca-certificates', '--fresh'], timeout=60)
        elif sys.platform == 'darwin':
            run_cmd(['/usr/bin/security', 'remove-trusted-cert', '-d', str(self.root_path)])
            run_cmd(['/usr/bin/security', 'delete-certificate', '-Z', self.cert_sha1, MAC_KEYCHAIN])
            if self._mac_saved_auth:
                run_cmd(['/usr/bin/security', 'authorizationdb', 'write', MAC_TRUST_RIGHT],
                        stdin=self._mac_saved_auth)
        elif sys.platform == 'win32':
            run_cmd(['certutil.exe', '-delstore', 'Root', self.cert_sha1])


# ---------------------------------------------------------------- network lab

class NetworkLab:
    """Create a synthetic server endpoint and a 2nd interface that can be toggled off/on."""

    def __init__(self):
        self.mode = ''
        self.net2_name = None
        self.net2_created = False
        self.alias_added = False
        self.win_prev_conn = None
        self._linux_up = False
        self._mac_feth = False
        self._net_is_off = False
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
        if sys.platform == 'linux':
            self._setup_linux()
        elif sys.platform == 'darwin':
            self._setup_macos()
        else:
            self._setup_windows()
        return self

    def __exit__(self, *_):
        self.cleanup()

    def _setup_linux(self):
        self.mode = 'linux-netns'
        self._cleanup_linux()
        run_cmd(['ip', 'netns', 'add', NETNS], check=True)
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
            run_cmd(['ip', '-6', 'addr', 'add', f'{LINUX_EXT_IP6_HOST}/64', 'dev', LINUX_EXT_HOST, 'nodad'])
            run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', '-6', 'addr', 'add', f'{LINUX_EXT_IP6_PEER}/64',
                     'dev', LINUX_EXT_PEER, 'nodad'])
            run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', '-6', 'addr', 'add', f'{SITE_IP6_LINUX}/128',
                     'dev', 'lo', 'nodad'])
            run_cmd(['ip', '-6', 'route', 'replace', f'{SITE_IP6_LINUX}/128', 'via', LINUX_EXT_IP6_PEER,
                     'dev', LINUX_EXT_HOST])
            run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', '-6', 'route', 'replace', 'default',
                     'via', LINUX_EXT_IP6_HOST, 'dev', LINUX_EXT_PEER])
            run_cmd(['ip', '-6', 'addr', 'add', f'{LINUX_NET2_IP6_HOST}/64', 'dev', LINUX_NET2_HOST, 'nodad'])
            run_cmd(['ip', 'netns', 'exec', NETNS, 'ip', '-6', 'addr', 'add', f'{LINUX_NET2_IP6_PEER}/64',
                     'dev', LINUX_NET2_PEER, 'nodad'])
            run_cmd(['ip', '-6', 'route', 'replace', _ROUTE_PROBE6, 'via', LINUX_NET2_IP6_PEER,
                     'dev', LINUX_NET2_HOST])
        self._linux_up = True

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
        code, _ = run_cmd(['/sbin/ifconfig', 'feth0', 'create'])
        if code == 0:
            code2, _ = run_cmd(['/sbin/ifconfig', 'feth1', 'create'])
            if code2 == 0:
                run_cmd(['/sbin/ifconfig', 'feth0', 'peer', 'feth1'], check=True)
                run_cmd(['/sbin/ifconfig', 'feth0', 'inet', '10.202.0.2', 'netmask', '255.255.255.0', 'up'], check=True)
                run_cmd(['/sbin/ifconfig', 'feth1', 'inet', '10.202.0.1', 'netmask', '255.255.255.0', 'up'], check=True)
                run_cmd(['/sbin/route', '-n', 'add', '-net', _ROUTE_PROBE4, '-interface', 'feth0'])
                self._mac_feth = True
                self.net2_name = 'feth0'
            else:
                run_cmd(['/sbin/ifconfig', 'feth0', 'destroy'])
                self.mode = 'macos-lo-alias-only'
        else:
            self.mode = 'macos-lo-alias-only'

    def _setup_windows(self):
        self.mode = 'windows-loopback-alias'
        run_cmd(['netsh.exe', 'interface', 'ipv4', 'add', 'address', 'name=1',
                 f'address={SERVER_IP}', 'mask=255.255.255.255', 'store=active'], check=True)
        self.alias_added = True
        # Add a second address on loopback with a route for ROUTE_PROBES to trigger network_changed on toggle.
        code, _ = run_cmd(['netsh.exe', 'interface', 'ipv4', 'add', 'address', 'name=1',
                           'address=10.202.0.2', 'mask=255.255.255.0', 'store=active'])
        if code == 0:
            run_cmd(['netsh.exe', 'interface', 'ipv4', 'add', 'route', _ROUTE_PROBE4,
                     'interface=1', 'nexthop=10.202.0.1', 'store=active'])
            self.net2_created = True
            self.mode = 'windows-loopback-alias+probe-route'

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
        self._net_is_off = True
        if sys.platform == 'linux':
            run_cmd(['ip', 'link', 'set', LINUX_NET2_HOST, 'down'])
            run_cmd(['ip', 'link', 'set', LINUX_EXT_HOST, 'down'])
            run_cmd(['ip', 'route', 'replace', 'unreachable', _ROUTE_PROBE4])
            if self.has_ipv6:
                run_cmd(['ip', '-6', 'route', 'replace', 'unreachable', _ROUTE_PROBE6])
        elif sys.platform == 'darwin' and self._mac_feth:
            run_cmd(['/sbin/route', '-n', 'delete', '-net', _ROUTE_PROBE4])
            run_cmd(['/sbin/ifconfig', 'feth0', 'down'])
            run_cmd(['/sbin/route', '-n', 'add', '-net', _ROUTE_PROBE4, '127.0.0.1', '-blackhole'])
        elif sys.platform == 'win32' and self.net2_created:
            run_cmd(['netsh.exe', 'interface', 'ipv4', 'delete', 'route', _ROUTE_PROBE4, 'interface=1'])
            run_cmd(['netsh.exe', 'interface', 'ipv4', 'delete', 'address', 'name=1', 'address=10.202.0.2'])

    def net_on(self):
        self._net_is_off = False
        if sys.platform == 'linux':
            run_cmd(['ip', 'route', 'del', 'unreachable', _ROUTE_PROBE4])
            run_cmd(['ip', 'link', 'set', LINUX_EXT_HOST, 'up'])
            run_cmd(['ip', 'link', 'set', LINUX_NET2_HOST, 'up'])
            run_cmd(['ip', 'route', 'replace', f'{SITE_IP}/32', 'via', LINUX_EXT_IP_PEER, 'dev', LINUX_EXT_HOST])
            run_cmd(['ip', 'route', 'replace', _ROUTE_PROBE4, 'via', LINUX_NET2_IP_PEER, 'dev', LINUX_NET2_HOST])
            if self.has_ipv6:
                run_cmd(['ip', '-6', 'route', 'del', 'unreachable', _ROUTE_PROBE6])
                run_cmd(['ip', '-6', 'route', 'replace', f'{SITE_IP6_LINUX}/128',
                         'via', LINUX_EXT_IP6_PEER, 'dev', LINUX_EXT_HOST])
                run_cmd(['ip', '-6', 'route', 'replace', _ROUTE_PROBE6,
                         'via', LINUX_NET2_IP6_PEER, 'dev', LINUX_NET2_HOST])
        elif sys.platform == 'darwin' and self._mac_feth:
            run_cmd(['/sbin/route', '-n', 'delete', '-net', _ROUTE_PROBE4])
            run_cmd(['/sbin/ifconfig', 'feth0', 'up'])
            run_cmd(['/sbin/route', '-n', 'add', '-net', _ROUTE_PROBE4, '-interface', 'feth0'])
        elif sys.platform == 'win32' and self.net2_created:
            run_cmd(['netsh.exe', 'interface', 'ipv4', 'add', 'address', 'name=1',
                     'address=10.202.0.2', 'mask=255.255.255.0', 'store=active'])
            run_cmd(['netsh.exe', 'interface', 'ipv4', 'add', 'route', _ROUTE_PROBE4,
                     'interface=1', 'nexthop=10.202.0.1', 'store=active'])

    def cleanup(self):
        if sys.platform == 'linux' and self._linux_up:
            self._cleanup_linux()
        elif sys.platform == 'darwin':
            if self._mac_feth:
                run_cmd(['/sbin/route', '-n', 'delete', '-net', _ROUTE_PROBE4])
                run_cmd(['/sbin/ifconfig', 'feth0', 'destroy'])
                run_cmd(['/sbin/ifconfig', 'feth1', 'destroy'])
                self._mac_feth = False
            if self.alias_added:
                run_cmd(['/sbin/ifconfig', 'lo0', '-alias', SERVER_IP])
                self.alias_added = False
        elif sys.platform == 'win32':
            if self.net2_created:
                run_cmd(['netsh.exe', 'interface', 'ipv4', 'delete', 'route', _ROUTE_PROBE4, 'interface=1'])
                run_cmd(['netsh.exe', 'interface', 'ipv4', 'delete', 'address', 'name=1', 'address=10.202.0.2'])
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
    if any(ip in line for ip in watch_ips):
        return True
    if zone in line:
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

    def start(self):
        tool = '/usr/sbin/tcpdump' if sys.platform == 'darwin' else (shutil.which('tcpdump') or '/usr/bin/tcpdump')
        argv = [tool, '-n', '-l', '--immediate-mode', *self.outgoing_flag, '-i', self.nic, '-s', '0', self.bpf]
        self.proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.thread = threading.Thread(target=self._read, name=f'tcpdump-{self.nic}', daemon=True)
        self.thread.start()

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
        self._pktmon_etl = None
        self._pktmon_running = False
        self._capture_index = 0

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *_):
        self.stop()

    def start(self):
        if sys.platform == 'linux':
            self._start_linux()
        elif sys.platform == 'darwin':
            self._start_macos()
        else:
            self._start_windows('pass1')

    def _start_linux(self):
        self._load_nft()
        bpf = (f'host {SITE_IP} or host {SITE_IP6_LINUX} or host 1.1.1.1 or host 8.8.8.8 '
               f'or host 9.9.9.9 or port 53')
        for nic in self.lab.real_nics():
            watcher = _TcpdumpWatcher(nic, self._watch_ips, bpf, outgoing_flag=('-Q', 'out'))
            watcher.start()
            self._watchers.append(watcher)
        time.sleep(0.8)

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
        if code == 0:
            self._nft_loaded = True
        else:
            print(f'WARN | nft monitor unavailable: {out.strip()[:200]}', flush=True)

    def _start_macos(self):
        bpf = (f'host {SITE_IP} or host {SITE_IP6_PUBLIC} or host 1.1.1.1 or host 8.8.8.8 '
               f'or host 9.9.9.9 or port 53')
        for nic in self.lab.real_nics():
            watcher = _TcpdumpWatcher(nic, self._watch_ips, bpf, outgoing_flag=('-Q', 'out'))
            watcher.start()
            self._watchers.append(watcher)
        time.sleep(1.0)

    def _start_windows(self, label):
        self._capture_index += 1
        code, out = run_cmd(['pktmon', 'comp', 'list'])
        if code == 0:
            self._pktmon_comps = parse_pktmon_components(out)
        else:
            print(f'WARN | pktmon comp list failed: {out.strip()[:200]}', flush=True)
            self._pktmon_comps = []
        run_cmd(['pktmon', 'filter', 'remove'])
        for ip in (*WATCH_IPV4, *WATCH_IPV6_PUBLIC):
            run_cmd(['pktmon', 'filter', 'add', '-i', ip])
        run_cmd(['pktmon', 'filter', 'add', '-p', '53'])
        base = self.report_dir or Path(tempfile.gettempdir())
        base.mkdir(parents=True, exist_ok=True)
        self._pktmon_etl = base / f'pktmon-{label}-{self._capture_index}.etl'
        argv = ['pktmon', 'start', '--capture', '--pkt-size', '128',
                '--file-name', str(self._pktmon_etl), '--log-mode', 'circular', '--file-size', '64']
        if self._pktmon_comps:
            for cid, _name in self._pktmon_comps:
                argv += ['--comp', str(cid)]
        code, out = run_cmd(argv)
        if code != 0:
            # Some Windows builds take a single --comp or drop --comp without NIC match.
            code2, out2 = run_cmd(['pktmon', 'start', '--capture', '--pkt-size', '128',
                                   '--file-name', str(self._pktmon_etl), '--log-mode', 'circular', '--file-size', '64'])
            if code2 != 0:
                raise RuntimeError(f'pktmon start failed: {out.strip()[:200]} / {out2.strip()[:200]}')
        self._pktmon_running = True

    def finalize_windows_capture(self, label):
        """Stop current pktmon ETL capture, convert to text, parse outgoing leak hits, and return hits."""
        if sys.platform != 'win32' or not self._pktmon_running:
            return []
        run_cmd(['pktmon', 'stop'])
        self._pktmon_running = False
        etl = self._pktmon_etl
        if etl is None or not etl.exists():
            return []
        txt = etl.with_suffix('.txt')
        code, out = run_cmd(['pktmon', 'etl2txt', str(etl), '--out', str(txt)], timeout=60)
        if code != 0 or not txt.exists():
            code, out = run_cmd(['pktmon', 'format', str(etl), '-o', str(txt)], timeout=60)
        if not txt.exists():
            print(f'WARN | pktmon etl2txt failed: {out.strip()[:200]}', flush=True)
            return []
        hits = parse_pktmon_txt(txt.read_text('utf-8', 'replace'),
                                watch_ips=WATCH_IPV4, watch_ip6=WATCH_IPV6_PUBLIC)
        print(f'pktmon ETL [{label}] | comps={len(self._pktmon_comps)} outgoing_hits={len(hits)}', flush=True)
        return hits

    def restart_windows_capture(self, label):
        if sys.platform == 'win32':
            if self._pktmon_running:
                run_cmd(['pktmon', 'stop'])
                self._pktmon_running = False
            self._start_windows(label)

    def snapshot(self):
        snap = {'total': 0, 'nft_total': 0, 'nft_by_rule': {}, 'tcpdump_count': 0,
                'pktmon_tx': 0, 'samples': []}
        if sys.platform == 'linux':
            if self._nft_loaded:
                code, out = run_cmd(['nft', 'list', 'table', 'inet', NFT_TABLE])
                if code == 0:
                    by_rule = parse_nft_counters(out)
                    snap['nft_by_rule'] = {k: v[0] for k, v in by_rule.items()}
                    # Only sum target rules for protected-leak check (exclude generic pwb_dns unless flagged).
                    snap['nft_total'] = sum(
                        v[0] for k, v in by_rule.items() if k in ('pwb_v4', 'pwb_v6', 'pwb_probe')
                    )
            for w in self._watchers:
                cnt, samples = w.snapshot()
                snap['tcpdump_count'] += cnt
                snap['samples'].extend(samples)
            snap['total'] = snap['tcpdump_count']
        elif sys.platform == 'darwin':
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
        prev_samples = set(before.get('samples', ()))
        new_samples = [s for s in after.get('samples', ()) if s not in prev_samples]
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
                text = tmp_path.read_text('utf-8', 'replace')
                found = ('Proxy Workbench kill switch' in text
                         or '9fe5f78b-891c-4384-ad56-8ae654465d71' in text.lower())
                return found, f'xml_bytes={len(text)}'
            finally:
                with suppress(OSError):
                    tmp_path.unlink(missing_ok=True)
        return False, 'unknown'

    def stop(self):
        for w in self._watchers:
            w.stop()
        self._watchers.clear()
        if sys.platform == 'linux' and self._nft_loaded:
            run_cmd(['nft', 'delete', 'table', 'inet', NFT_TABLE])
            self._nft_loaded = False
        if sys.platform == 'win32':
            if self._pktmon_running:
                run_cmd(['pktmon', 'stop'])
                self._pktmon_running = False
            run_cmd(['pktmon', 'filter', 'remove'])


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


def kill_hard(pid):
    if sys.platform == 'win32':
        handle = ctypes.windll.kernel32.OpenProcess(1, False, int(pid))  # PROCESS_TERMINATE
        if handle:
            try:
                ctypes.windll.kernel32.TerminateProcess(handle, 9)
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
        return
    try:
        fn = ntdll.NtSuspendProcess if suspend else ntdll.NtResumeProcess
        fn(handle)
    finally:
        k32.CloseHandle(handle)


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
        state['os_proxy'] = powershell(
            'Get-ItemProperty -Path "HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings" '
            '-Name ProxyEnable,ProxyServer,ProxyOverride -ErrorAction SilentlyContinue | Out-String'
        ).strip()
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
