"""Resolve local TCP loopback client application names safely on demand."""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import islice
import ipaddress
import math
import os
import re
import selectors
import struct
import subprocess
import sys
import time
import threading

# Multiple GUI refreshes must not start competing OS queries.
_LOOKUP = threading.Lock()
MAX_PAIRS = 256
DEFAULT_TIMEOUT_SECONDS = 1.5
MAX_TIMEOUT_SECONDS = 10.0
MAX_OUTPUT_BYTES = 256 * 1024
MAX_OUTPUT_BYTES_CAP = 1024 * 1024
LSOF_PATH = '/usr/sbin/lsof'
LSOF_MAX_INET_SPECS = 100
MAX_APP_NAME_LENGTH = 48
LINUX_PROC_MAX_BYTES = 2 * 1024 * 1024
LINUX_MAX_PIDS = 8192
LINUX_MAX_FDS_PER_PID = 4096

_SAFE_NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 ._+-]{0,47}$')
_SECRET_KEYWORD_RE = re.compile(
    r'(?:secret|token|apikey|api[_-]?key|passwd|password|credential|'
    r'private[_-]?key|access[_-]?key|auth[_-]?key|session[_-]?key|bearer)',
    re.IGNORECASE,
)
_AWS_KEY_RE = re.compile(r'(?:AKIA|ASIA)[A-Z0-9]{12,}')
_HEX_TOKEN_RE = re.compile(r'^[0-9a-fA-F]{16,}$')
_SENSITIVE_PREFIXES_CI = (
    'sk-', 'sk_live_', 'sk_test_', 'pk_live_', 'pk_test_', 'rk_live_', 'rk_test_',
    'ghp_', 'gho_', 'ghu_', 'ghs_', 'ghr_', 'github_pat_', 'glpat-',
    'xoxb-', 'xoxp-', 'xoxa_', 'xoxa-', 'xoxr-', 'xoxs-',
    'hf_', 'npm_', 'pypi-',
)
_IPV4_RE = re.compile(r'^([0-9.]+):([0-9]{1,5})$')
_IPV6_BRACKET_RE = re.compile(r'^\[([^\]]+)\]:([0-9]{1,5})$')


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _looks_like_secret(text: str) -> bool:
    if _SECRET_KEYWORD_RE.search(text):
        return True

    tokens = [text]
    for word in text.split(' '):
        if word:
            tokens.append(word)
            for sub in re.split(r'[._+-]+', word):
                if sub:
                    tokens.append(sub)

    for tok in tokens:
        if tok.startswith('eyJ') and len(tok) >= 9:
            return True
        if tok.startswith('AIza') and len(tok) >= 12:
            return True
        if tok.startswith('ya29.'):
            return True
        if _AWS_KEY_RE.search(tok):
            return True
        low = tok.lower()
        if any(low.startswith(prefix) for prefix in _SENSITIVE_PREFIXES_CI):
            return True

    for word in text.split(' '):
        if not word:
            continue
        if _HEX_TOKEN_RE.match(word):
            return True
        if (
            len(word) >= 20
            and '.' not in word
            and any('A' <= ch <= 'Z' for ch in word)
            and any('a' <= ch <= 'z' for ch in word)
            and any('0' <= ch <= '9' for ch in word)
        ):
            return True

    return False


def sanitize_app_name(text: str) -> str | None:
    """Validate and return a short, safe application name without paths, args, PIDs, or secrets."""
    if not isinstance(text, str):
        return None
    if not (1 <= len(text) <= MAX_APP_NAME_LENGTH):
        return None
    if text != text.strip():
        return None
    if '  ' in text or '..' in text or text.startswith('.') or text.endswith('.'):
        return None
    if not _SAFE_NAME_RE.match(text):
        return None
    if not any('A' <= ch <= 'Z' or 'a' <= ch <= 'z' for ch in text):
        return None

    words = text.split(' ')
    if len(words) > 4:
        return None
    if any(word.startswith(('-', '+')) for word in words):
        return None
    if any(word.isdigit() and len(word) >= 2 for word in words[1:]):
        return None
    if len(words) >= 2 and any(word.lower() == 'pid' for word in words):
        return None
    if _looks_like_secret(text):
        return None
    return text


def _unescape_lsof_command(raw_bytes: bytes) -> str | None:
    if not isinstance(raw_bytes, (bytes, bytearray)) or b'\x00' in raw_bytes:
        return None
    try:
        text = bytes(raw_bytes).decode('ascii')
    except UnicodeDecodeError:
        return None
    text = text.replace(r'\x20', ' ')
    if '\\' in text:
        return None
    return sanitize_app_name(text)


def _unwrap_loopback_ip(ip_obj):
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped
    if not ip_obj.is_loopback:
        return None
    return ip_obj


def _parse_endpoint(ep):
    if not isinstance(ep, tuple) or len(ep) not in (2, 4):
        return None
    ip_raw, port = ep[0], ep[1]
    if not isinstance(ip_raw, str) or not ip_raw:
        return None
    if '%' in ip_raw or any(ch.isspace() for ch in ip_raw):
        return None
    if not _is_int(port) or not (1 <= port <= 65535):
        return None
    try:
        ip_obj = ipaddress.ip_address(ip_raw)
    except ValueError:
        return None

    if len(ep) == 4:
        flowinfo, scope_id = ep[2], ep[3]
        if not isinstance(ip_obj, ipaddress.IPv6Address):
            return None
        if not _is_int(flowinfo) or not (0 <= flowinfo <= 0xFFFFF):
            return None
        if not _is_int(scope_id) or scope_id != 0:
            return None

    ip_obj = _unwrap_loopback_ip(ip_obj)
    if ip_obj is None:
        return None
    return (ip_obj, port)


def _normalize_pairs(pairs) -> dict[tuple, list[tuple]]:
    if pairs is None or isinstance(pairs, (str, bytes, bytearray, dict)):
        return {}
    try:
        iterator = iter(pairs)
    except TypeError:
        return {}

    targets: dict[tuple, list[tuple]] = defaultdict(list)
    seen_originals: set[tuple] = set()
    for item in islice(iterator, MAX_PAIRS):
        if not isinstance(item, tuple) or len(item) != 2:
            continue
        peer, local = item
        peer_ep = _parse_endpoint(peer)
        local_ep = _parse_endpoint(local)
        if peer_ep is None or local_ep is None:
            continue
        if peer_ep[0].version != local_ep[0].version or peer_ep == local_ep:
            continue
        if item not in seen_originals:
            seen_originals.add(item)
            targets[(peer_ep, local_ep)].append(item)
    return dict(targets)


def _compress_ports(ports) -> list[str]:
    sorted_ports = sorted(set(ports))
    if not sorted_ports:
        return []
    tokens: list[str] = []
    start = prev = sorted_ports[0]
    for port in sorted_ports[1:]:
        if port == prev + 1:
            prev = port
        else:
            tokens.append(f'{start}-{prev}' if prev > start else str(start))
            start = prev = port
    tokens.append(f'{start}-{prev}' if prev > start else str(start))
    return tokens


def _group_endpoint_specs(endpoints) -> tuple[list[tuple[int, str, list[str]]], int]:
    grouped: dict[tuple[int, str], set[int]] = defaultdict(set)
    for ip_obj, port in endpoints:
        grouped[(ip_obj.version, str(ip_obj))].add(port)
    groups: list[tuple[int, str, list[str]]] = []
    total_specs = 0
    for (version, ip_str) in sorted(grouped):
        tokens = _compress_ports(grouped[(version, ip_str)])
        total_specs += len(tokens)
        groups.append((version, ip_str, tokens))
    return groups, total_specs


def _format_lsof_groups(groups: list[tuple[int, str, list[str]]]) -> list[str]:
    filters: list[str] = []
    for version, ip_str, tokens in groups:
        port_spec = ','.join(tokens)
        if version == 4:
            filters.append(f'-i4TCP@{ip_str}:{port_spec}')
        else:
            filters.append(f'-i6TCP@[{ip_str}]:{port_spec}')
    return filters


def _build_lsof_inet_filters(targets: dict[tuple, list[tuple]], max_specs: int = LSOF_MAX_INET_SPECS) -> list[str]:
    peer_groups, peer_count = _group_endpoint_specs(peer_ep for peer_ep, _ in targets)
    local_groups, local_count = _group_endpoint_specs(local_ep for _, local_ep in targets)

    if peer_count <= max_specs and peer_count <= local_count:
        return _format_lsof_groups(peer_groups)
    if local_count <= max_specs:
        return _format_lsof_groups(local_groups)
    if peer_count <= max_specs:
        return _format_lsof_groups(peer_groups)

    coverage = Counter(local_ep for _, local_ep in targets)
    ranked = sorted(
        coverage.items(),
        key=lambda kv: (-kv[1], kv[0][0].version, str(kv[0][0]), kv[0][1]),
    )
    selected: list[tuple] = []
    chosen_groups: list[tuple[int, str, list[str]]] = []
    for endpoint, _ in ranked:
        candidate = selected + [endpoint]
        groups, count = _group_endpoint_specs(candidate)
        if count <= max_specs:
            selected = candidate
            chosen_groups = groups
    return _format_lsof_groups(chosen_groups)


def _build_lsof_command(targets: dict[tuple, list[tuple]], *, expected_uid: int) -> list[str]:
    inet_filters = _build_lsof_inet_filters(targets)
    if not inet_filters:
        return []
    return [
        LSOF_PATH,
        '-nP',
        '-w',
        '-l',
        '-b',
        '-a',
        '-u', str(expected_uid),
        *inet_filters,
        '-sTCP:ESTABLISHED',
        '-F', 'pcuPtTn0',
    ]


def _reap_process(proc) -> None:
    try:
        if proc.poll() is None:
            proc.kill()
    except OSError:
        pass
    try:
        proc.wait(timeout=1.0)
    except (OSError, subprocess.SubprocessError):
        pass


def _run_lsof_bounded(cmd: list[str], *, timeout: float, max_output_bytes: int) -> bytes | None:
    if not cmd or cmd[0] != LSOF_PATH:
        return None
    if not (os.path.isfile(LSOF_PATH) and os.access(LSOF_PATH, os.X_OK)):
        return None

    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            shell=False,
            env={'LC_ALL': 'C', 'PATH': '/usr/sbin:/usr/bin:/bin'},
        )
    except OSError:
        return None

    stdout = proc.stdout
    if stdout is None:
        _reap_process(proc)
        return None

    deadline = time.monotonic() + timeout
    buf = bytearray()
    selector = selectors.DefaultSelector()
    try:
        selector.register(stdout, selectors.EVENT_READ)
        fd = stdout.fileno()
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                _reap_process(proc)
                return None
            events = selector.select(timeout=remaining)
            if not events:
                _reap_process(proc)
                return None
            to_read = min(8192, max_output_bytes - len(buf) + 1)
            chunk = os.read(fd, to_read)
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > max_output_bytes:
                _reap_process(proc)
                return None

        wait_timeout = max(0.05, deadline - time.monotonic())
        try:
            proc.wait(timeout=wait_timeout)
        except subprocess.TimeoutExpired:
            _reap_process(proc)
            return None

        if proc.returncode not in (0, 1):
            return None
        return bytes(buf)
    except (OSError, ValueError, subprocess.SubprocessError):
        _reap_process(proc)
        return None
    finally:
        try:
            selector.close()
        except OSError:
            pass
        try:
            stdout.close()
        except OSError:
            pass
        if proc.poll() is None:
            _reap_process(proc)


def _parse_lsof_endpoint(raw_ep: bytes):
    try:
        text = raw_ep.decode('ascii')
    except UnicodeDecodeError:
        return None
    if '%' in text or any(ch.isspace() for ch in text):
        return None

    match = _IPV6_BRACKET_RE.match(text)
    if match:
        ip_str, port_str = match.groups()
    else:
        match = _IPV4_RE.match(text)
        if not match:
            return None
        ip_str, port_str = match.groups()

    try:
        port = int(port_str)
    except ValueError:
        return None
    if not (1 <= port <= 65535):
        return None

    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return None

    ip_obj = _unwrap_loopback_ip(ip_obj)
    if ip_obj is None:
        return None
    return (ip_obj, port)


def _finalize_candidates(candidates: dict[tuple, list[tuple[int | None, str | None]]], targets: dict[tuple, list[tuple]]) -> dict[tuple, str]:
    resolved: dict[tuple, str] = {}
    for key, entries in candidates.items():
        if not entries:
            continue
        if any(pid is None or name is None for pid, name in entries):
            continue
        pids = {pid for pid, _ in entries}
        names = {name for _, name in entries}
        if len(pids) != 1 or len(names) != 1:
            continue
        app_name = next(iter(names))
        for original_pair in targets.get(key, ()):
            resolved[original_pair] = app_name
    return resolved


def _parse_lsof_output(raw: bytes, *, expected_uid: int, targets: dict[tuple, list[tuple]]) -> dict[tuple, str]:
    if not raw:
        return {}
    if not raw.endswith(b'\n'):
        return {}

    lines = raw[:-1].split(b'\n')
    current_proc: tuple[int | None, str | None] | None = None
    candidates: dict[tuple, list[tuple[int | None, str | None]]] = defaultdict(list)

    for line in lines:
        if not line or not line.endswith(b'\x00'):
            return {}
        fields = line[:-1].split(b'\x00')
        if not fields or not fields[0]:
            return {}

        tag = fields[0][:1]
        if tag == b'p':
            pid: int | None = None
            uid: int | None = None
            cmd_bytes: bytes | None = None
            for field in fields:
                if not field:
                    return {}
                key, val = field[:1], field[1:]
                if key == b'p':
                    if pid is not None or not val.isdigit():
                        return {}
                    pid = int(val)
                    if pid <= 0:
                        return {}
                elif key == b'u':
                    if uid is not None or not val.isdigit():
                        return {}
                    uid = int(val)
                elif key == b'c':
                    if cmd_bytes is not None:
                        return {}
                    cmd_bytes = val
            if pid is None:
                return {}
            app_name = None
            if uid == expected_uid and cmd_bytes is not None:
                app_name = _unescape_lsof_command(cmd_bytes)
            current_proc = (pid, app_name)
        elif tag == b'f':
            if current_proc is None:
                return {}
            ftype: bytes | None = None
            proto: bytes | None = None
            name_val: bytes | None = None
            tcp_state: bytes | None = None
            for field in fields:
                if not field:
                    return {}
                key, val = field[:1], field[1:]
                if key == b't':
                    ftype = val
                elif key == b'P':
                    proto = val
                elif key == b'n':
                    name_val = val
                elif key == b'T' and val.startswith(b'ST='):
                    tcp_state = val[3:]
            if ftype not in (b'IPv4', b'IPv6') or proto != b'TCP' or tcp_state != b'ESTABLISHED':
                continue
            if name_val is None:
                continue
            src_raw, sep, dst_raw = name_val.partition(b'->')
            if not sep or b'->' in dst_raw:
                continue
            src_ep = _parse_lsof_endpoint(src_raw)
            dst_ep = _parse_lsof_endpoint(dst_raw)
            if src_ep is None or dst_ep is None:
                continue
            if src_ep[0].version != dst_ep[0].version:
                continue
            pair_key = (src_ep, dst_ep)
            if pair_key in targets:
                candidates[pair_key].append(current_proc)
        else:
            return {}

    return _finalize_candidates(candidates, targets)


def _resolve_macos_lsof(
    targets: dict[tuple, list[tuple]],
    *,
    expected_uid: int,
    timeout: float,
    max_output_bytes: int,
) -> dict[tuple, str]:
    cmd = _build_lsof_command(targets, expected_uid=expected_uid)
    if not cmd:
        return {}
    raw = _run_lsof_bounded(cmd, timeout=timeout, max_output_bytes=max_output_bytes)
    if raw is None:
        return {}
    return _parse_lsof_output(raw, expected_uid=expected_uid, targets=targets)


def _decode_linux_proc_endpoint(raw: str, is_v6: bool):
    addr_hex, sep, port_hex = raw.partition(':')
    if not sep or not port_hex:
        return None
    try:
        port = int(port_hex, 16)
    except ValueError:
        return None
    if not (1 <= port <= 65535):
        return None

    try:
        if is_v6:
            if len(addr_hex) != 32:
                return None
            packed = b''.join(
                struct.pack('=I', int(addr_hex[idx:idx + 8], 16))
                for idx in range(0, 32, 8)
            )
            ip_obj = ipaddress.IPv6Address(packed)
        else:
            if len(addr_hex) != 8:
                return None
            packed = struct.pack('=I', int(addr_hex, 16))
            ip_obj = ipaddress.IPv4Address(packed)
    except (ValueError, struct.error):
        return None

    ip_obj = _unwrap_loopback_ip(ip_obj)
    if ip_obj is None:
        return None
    return (ip_obj, port)


def _read_bounded_proc_file(path: str, max_bytes: int) -> bytes | None:
    try:
        with open(path, 'rb') as handle:
            data = handle.read(max_bytes + 1)
    except OSError:
        return None
    if len(data) > max_bytes:
        return None
    return data


def _resolve_linux_proc(
    targets: dict[tuple, list[tuple]],
    *,
    expected_uid: int,
    timeout: float,
    proc_root: str = '/proc',
    max_net_bytes: int = LINUX_PROC_MAX_BYTES,
) -> dict[tuple, str]:
    deadline = time.monotonic() + timeout
    has_v4 = any(peer_ep[0].version == 4 for peer_ep, _ in targets)
    has_v6 = any(peer_ep[0].version == 6 for peer_ep, _ in targets)

    tables: list[tuple[str, bool]] = []
    if has_v4:
        tables.append((os.path.join(proc_root, 'net', 'tcp'), False))
    if has_v4 or has_v6:
        tables.append((os.path.join(proc_root, 'net', 'tcp6'), True))

    key_inodes: dict[tuple, set[int]] = defaultdict(set)
    for table_path, is_v6 in tables:
        if time.monotonic() >= deadline:
            return {}
        data = _read_bounded_proc_file(table_path, max_net_bytes)
        if not data:
            continue
        lines = data.splitlines()
        for line in lines[1:]:
            if time.monotonic() >= deadline:
                return {}
            cols = line.split()
            if len(cols) < 10:
                continue
            if cols[3] != b'01':
                continue
            try:
                uid = int(cols[7])
                inode = int(cols[9])
            except ValueError:
                continue
            if uid != expected_uid or inode <= 0:
                continue
            try:
                local_raw = cols[1].decode('ascii')
                rem_raw = cols[2].decode('ascii')
            except UnicodeDecodeError:
                continue
            local_ep = _decode_linux_proc_endpoint(local_raw, is_v6)
            rem_ep = _decode_linux_proc_endpoint(rem_raw, is_v6)
            if local_ep is None or rem_ep is None or local_ep[0].version != rem_ep[0].version:
                continue
            pair_key = (local_ep, rem_ep)
            if pair_key in targets:
                key_inodes[pair_key].add(inode)

    inode_to_keys: dict[int, list[tuple]] = defaultdict(list)
    for key, inodes in key_inodes.items():
        if len(inodes) == 1:
            inode = next(iter(inodes))
            inode_to_keys[inode].append(key)

    if not inode_to_keys:
        return {}

    target_links = {f'socket:[{inode}]': inode for inode in inode_to_keys}
    candidates: dict[tuple, list[tuple[int | None, str | None]]] = defaultdict(list)

    try:
        proc_entries = os.scandir(proc_root)
    except OSError:
        return {}

    scanned_pids = 0
    with proc_entries:
        for entry in proc_entries:
            if time.monotonic() >= deadline or scanned_pids >= LINUX_MAX_PIDS:
                return {}
            if not entry.name.isdigit():
                continue
            scanned_pids += 1
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if st.st_uid != expected_uid:
                continue
            pid = int(entry.name)
            if pid <= 0:
                continue

            fd_dir = os.path.join(entry.path, 'fd')
            matched_inodes: list[int] = []
            try:
                fd_entries = os.scandir(fd_dir)
            except OSError:
                continue

            scanned_fds = 0
            with fd_entries:
                for fd_entry in fd_entries:
                    if time.monotonic() >= deadline or scanned_fds >= LINUX_MAX_FDS_PER_PID:
                        return {}
                    scanned_fds += 1
                    try:
                        link_target = os.readlink(fd_entry.path)
                    except OSError:
                        continue
                    inode = target_links.get(link_target)
                    if inode is not None:
                        matched_inodes.append(inode)

            if not matched_inodes:
                continue

            comm_bytes = _read_bounded_proc_file(os.path.join(entry.path, 'comm'), 65)
            app_name: str | None = None
            if comm_bytes is not None:
                try:
                    app_name = sanitize_app_name(comm_bytes.decode('ascii').rstrip('\r\n'))
                except UnicodeDecodeError:
                    app_name = None

            for inode in matched_inodes:
                for key in inode_to_keys[inode]:
                    candidates[key].append((pid, app_name))

    return _finalize_candidates(candidates, targets)


def resolve_clients(
    pairs,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_output_bytes: int = MAX_OUTPUT_BYTES,
) -> dict[tuple, str]:
    """Resolve client application names for TCP loopback `(peer, local)` endpoint pairs.

    Returns `{ (peer, local): safe_short_app_name }` and omits ambiguous,
    unavailable, non-loopback, or unsafe entries.
    """
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool):
        return {}
    if not math.isfinite(timeout) or timeout <= 0:
        return {}
    bounded_timeout = min(float(timeout), MAX_TIMEOUT_SECONDS)

    if not _is_int(max_output_bytes) or max_output_bytes <= 0:
        return {}
    bounded_bytes = min(max_output_bytes, MAX_OUTPUT_BYTES_CAP)

    targets = _normalize_pairs(pairs)
    if not targets:
        return {}

    if not _LOOKUP.acquire(blocking=False):
        return {}
    try:
        if sys.platform == 'darwin':
            return _resolve_macos_lsof(
                targets,
                expected_uid=os.getuid(),
                timeout=bounded_timeout,
                max_output_bytes=bounded_bytes,
            )
        if sys.platform.startswith('linux'):
            return _resolve_linux_proc(
                targets,
                expected_uid=os.getuid(),
                timeout=bounded_timeout,
            )
        return {}
    finally:
        _LOOKUP.release()
