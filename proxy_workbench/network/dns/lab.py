"""Active, reproducible DNS check of an owner's own authoritative loopback stand.

The client only talks to ``127.0.0.1:PORT`` given explicitly, only asks for
names under ``.test`` or ``.invalid`` (RFC 6761), never sets RD, runs queries
one at a time under fixed load and size limits, and reports codes, counts and
latencies only: no query names and no addresses.

CLI::

    python -m proxy_workbench.dns_lab run --server 127.0.0.1:PORT --cases cases.json
        [--transport auto|udp|tcp] [--rounds N] [--timeout SECONDS] [--qps N]
    python -m proxy_workbench dns-lab compare --server 127.0.0.1:PORT --dot 127.0.0.1:PORT
        --doh 127.0.0.1:PORT --ca-file ca.pem --cases cases.json
        [--recommend] [--baseline baseline.json] [--output report.json]
    python -m proxy_workbench.dns_lab servers --server 127.0.0.1:PORT1 --server 127.0.0.1:PORT2
        --cases cases.json [--transport auto|udp|tcp|dot|doh] [--ca-file ca.pem]
        [--rounds N] [--timeout SECONDS] [--qps N] [--output report.json]
        [--apply-to-clash INPUT COPY --confirm-owner [--confirm-credentials]
         [--confirm-mihomo-ca-sha256 HEX]]
        [--save-lab-profile INPUT SELECTION --confirm-owner]
    python -m proxy_workbench dns-lab run-profile --profile INPUT SELECTION
        --ca-file ca.pem --cases cases.json --confirm-owner
    python -m proxy_workbench dns-lab export-sing-box --profile INPUT SELECTION --ca-file FILE
        --binding-sha256 HEX --client-version X.Y.Z --output FILE --confirm-owner
        [--check-client sing-box@X.Y.Z PATH SHA256 --confirm-client-check] [--confirm-export HEX]
    python -m proxy_workbench.dns_lab self-test [--rounds N] [--transport auto|udp|tcp]

Integration interface (v1, stable):

    parse_server(text) -> ('127.0.0.1', port)          raises LabInputError(code)
    load_cases(document) -> tuple[Case, ...]          decoded v1 JSON, raises LabInputError
    load_cases_json(raw: bytes) -> tuple[Case, ...]   bounded, rejects duplicate keys
    run_lab(server, cases, *, transport='auto', rounds=1, timeout=1.0, qps=20.0) -> dict
    compare_lab(server, cases, *, dot, doh, ca_file, rounds=1, timeout=1.0, qps=20.0,
                recommend=False, baseline=None, include_conditions=False) -> dict
    compare_servers(servers, cases, *, transport='auto', ca_file=None,
                    rounds=1, timeout=1.0, qps=20.0) -> dict
    load_baseline_file(path) -> dict                  bounded v1 compare report loader
    load_baseline_json(raw: bytes) -> dict            strict schema/consistency check
    compare_with_baseline(baseline, current) -> dict  anonymous regression comparison
    self_test(rounds=1, transport='auto') -> dict     in-process fixture, no other I/O
    loopback_pair() -> (udp, tcp)                     one free 127.0.0.1 port for both protocols
    LoopbackZone(records, *, zones=..., faults=None, delay=0.0, tcp=True)
        context manager; ``.port``; authoritative UDP+TCP fixture on 127.0.0.1 only
    Report: {'version': 1, 'verdict': 'pass' | 'fail' | 'invalid_input', ...}
    EXIT_CODES: pass 0, fail 1, invalid_input 2.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from functools import partial
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import statistics
import struct
import sys
import threading
import time


VERSION = 1
HOST = '127.0.0.1'
TYPES = {'A': 1, 'AAAA': 28}
TYPE_NAMES = {value: key for key, value in TYPES.items()}
CLASS_IN = 1
RCODES = {'NOERROR': 0, 'FORMERR': 1, 'SERVFAIL': 2, 'NXDOMAIN': 3, 'NOTIMP': 4, 'REFUSED': 5}
RCODE_NAMES = {value: key for key, value in RCODES.items()}
EXPECTED_RCODES = ('NOERROR', 'NXDOMAIN')
TRANSPORTS = ('auto', 'udp', 'tcp')
COMPARISON = ('udp', 'tcp', 'dot', 'doh')
SERVER_TRANSPORTS = ('auto', *COMPARISON)
HTTP_HEAD_LIMIT = 8192
ZONE_SUFFIXES = ('test', 'invalid')

UDP_LIMIT = 512            # no EDNS: classic UDP payload limit
TCP_LIMIT = 4096           # largest TCP response the client accepts
MAX_INPUT_BYTES = 64 * 1024
MAX_CASES = 32
MAX_ADDRESSES = 64
MAX_ROUNDS = 20
MAX_QUERIES = 200          # cases x rounds; a TCP fallback is one extra send
MAX_RECORDS = 128          # answer records parsed per message
MAX_POINTERS = 16
TIMEOUT_RANGE = (0.05, 5.0)
QPS_RANGE = (1.0, 50.0)
RUN_BUDGET_S = 60.0
SYSTEM_PORT_CHOICES = 8    # free port pairs offered by the system before the spread
PORT_SPREAD = range(20_000, 49_152)  # below the dynamic range of Windows and macOS
PORT_SPREAD_CHOICES = 48
EXIT_CODES = {'pass': 0, 'fail': 1, 'invalid_input': 2}

_QR, _AA, _TC, _RD, _RA = 0x8000, 0x0400, 0x0200, 0x0100, 0x0080
_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z')


class LabInputError(ValueError):
    def __init__(self, code, index=None):
        super().__init__(code)
        self.code, self.index = code, index


class Malformed(ValueError):
    """A DNS message that cannot be decoded within the limits."""


class _DohError(Exception):
    pass


class _Oversized(Exception):
    pass


@dataclass(frozen=True)
class Case:
    name: str
    qtype: str
    rcode: str
    addresses: frozenset


@dataclass(frozen=True)
class Message:
    id: int
    flags: int
    qdcount: int
    question: tuple | None
    answers: tuple


# Input validation ---------------------------------------------------------

def normalize_name(name):
    """Lower-case LDH name under .test or .invalid, without the root dot."""
    if type(name) is not str or not name.isascii() or not 3 < len(name) <= 254:
        raise LabInputError('invalid_name')
    name = name.lower().removesuffix('.')
    labels = name.split('.')
    if (len(labels) < 2 or labels[-1] not in ZONE_SUFFIXES or len(name) > 253
            or not all(_LABEL.match(label) for label in labels)):
        raise LabInputError('invalid_name')
    return name


def parse_server(text):
    """Accept exactly ``127.0.0.1:PORT``. No names, no other loopback forms."""
    if type(text) is not str or len(text) > 15:
        raise LabInputError('invalid_server')
    host, sep, port = text.partition(':')
    if host != HOST or not sep or not port.isascii() or not port.isdigit() or port.startswith('0'):
        raise LabInputError('invalid_server')
    port = int(port)
    if not 0 < port < 65536:
        raise LabInputError('invalid_server')
    return HOST, port


def _address(literal, qtype):
    if type(literal) is not str or len(literal) > 45 or '%' in literal:
        raise ValueError
    address = ipaddress.ip_address(literal)
    if address.version != (4 if qtype == 'A' else 6) or address.is_multicast or address.is_unspecified:
        raise ValueError
    return address


def _case(entry, index):
    if type(entry) is not dict or entry.keys() - {'name', 'type', 'rcode', 'addresses'}:
        raise LabInputError('invalid_case', index)
    try:
        name = normalize_name(entry.get('name'))
    except LabInputError:
        raise LabInputError('invalid_case_name', index) from None
    qtype, rcode = entry.get('type'), entry.get('rcode', 'NOERROR')
    if type(qtype) is not str or qtype not in TYPES:
        raise LabInputError('invalid_case_type', index)
    if type(rcode) is not str or rcode not in EXPECTED_RCODES:
        raise LabInputError('invalid_case_rcode', index)
    addresses = entry.get('addresses')
    # NOERROR needs an explicit list; [] means "name exists, no data".
    if rcode == 'NOERROR' and type(addresses) is not list:
        raise LabInputError('invalid_case_addresses', index)
    if rcode == 'NXDOMAIN' and addresses not in (None, []):
        raise LabInputError('invalid_case_addresses', index)
    addresses = addresses or []
    if len(addresses) > MAX_ADDRESSES:
        raise LabInputError('invalid_case_addresses', index)
    try:
        found = frozenset(_address(item, qtype) for item in addresses)
    except ValueError:
        raise LabInputError('invalid_case_addresses', index) from None
    return Case(name, qtype, rcode, found)


def load_cases(document):
    if (type(document) is not dict or document.keys() - {'version', 'cases'}
            or type(document.get('version')) is not int or document['version'] != VERSION):
        raise LabInputError('invalid_document')
    entries = document.get('cases')
    if type(entries) is not list or not entries:
        raise LabInputError('invalid_cases')
    if len(entries) > MAX_CASES:
        raise LabInputError('too_many_cases')
    return tuple(_case(entry, index) for index, entry in enumerate(entries))


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def load_cases_json(raw):
    if type(raw) is not bytes or len(raw) > MAX_INPUT_BYTES:
        raise LabInputError('invalid_size')
    try:
        document = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise LabInputError('invalid_json') from None
    return load_cases(document)


# Wire format --------------------------------------------------------------

def encode_name(name):
    out = bytearray()
    for label in name.split('.'):
        out += bytes((len(label),)) + label.encode('ascii')
    return bytes(out + b'\0')


def build_query(name, qtype, qid):
    """Standard query, opcode 0, RD clear: the stand must answer authoritatively."""
    return (struct.pack('!6H', qid, 0, 1, 0, 0, 0) + encode_name(name)
            + struct.pack('!HH', TYPES[qtype], CLASS_IN))


def _read_name(data, offset):
    labels, end, length, jumps = [], None, 1, 0
    while True:
        if offset >= len(data):
            raise Malformed('name')
        size = data[offset]
        if size & 0xC0 == 0xC0:
            if offset + 1 >= len(data):
                raise Malformed('pointer')
            target = ((size & 0x3F) << 8) | data[offset + 1]
            # Only strictly backward pointers: guarantees termination.
            if target >= offset or jumps >= MAX_POINTERS:
                raise Malformed('pointer')
            if end is None:
                end = offset + 2
            jumps += 1
            offset = target
            continue
        if size & 0xC0:
            raise Malformed('label')
        offset += 1
        if size == 0:
            break
        label = data[offset:offset + size]
        length += size + 1
        if len(label) != size or length > 255:
            raise Malformed('label')
        labels.append(label.lower().decode('latin-1'))
        offset += size
    return '.'.join(labels), offset if end is None else end


def parse_message(data):
    if len(data) < 12:
        raise Malformed('header')
    qid, flags, qdcount, ancount, _, _ = struct.unpack_from('!6H', data)
    if qdcount > 1 or ancount > MAX_RECORDS:
        raise Malformed('counts')
    offset, question = 12, None
    if qdcount:
        name, offset = _read_name(data, offset)
        if offset + 4 > len(data):
            raise Malformed('question')
        question = (name, *struct.unpack_from('!HH', data, offset))
        offset += 4
    answers = []
    for _ in range(ancount):
        name, offset = _read_name(data, offset)
        if offset + 10 > len(data):
            raise Malformed('record')
        rtype, rclass, _, size = struct.unpack_from('!HHIH', data, offset)
        offset += 10
        rdata = data[offset:offset + size]
        if len(rdata) != size:
            raise Malformed('rdata')
        offset += size
        answers.append((name, rtype, rclass, bytes(rdata)))
    return Message(qid, flags, qdcount, question, tuple(answers))


# Client -------------------------------------------------------------------

def _remaining(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError
    return remaining


def _recv_exact(sock, size, deadline):
    chunks, missing = [], size
    while missing:
        sock.settimeout(_remaining(deadline))
        chunk = sock.recv(missing)
        if not chunk:
            raise Malformed('short_read')
        chunks.append(chunk)
        missing -= len(chunk)
    return b''.join(chunks)


def _exchange_udp(port, payload, deadline):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(_remaining(deadline))
        sock.connect((HOST, port))   # connected: only this peer's datagrams arrive
        sock.settimeout(_remaining(deadline))
        sock.send(payload)
        sock.settimeout(_remaining(deadline))
        try:
            data = sock.recv(UDP_LIMIT + 1)
        except OSError as error:
            # Winsock reports WSAEMSGSIZE instead of a truncated datagram.
            if getattr(error, 'winerror', None) == 10040:
                raise _Oversized from None
            raise
    if len(data) > UDP_LIMIT:
        raise _Oversized
    return data


def _framed(sock, payload, deadline):
    sock.settimeout(_remaining(deadline))
    sock.sendall(struct.pack('!H', len(payload)) + payload)
    size, = struct.unpack('!H', _recv_exact(sock, 2, deadline))
    if size > TCP_LIMIT:
        raise _Oversized
    return _recv_exact(sock, size, deadline)


def _exchange_tcp(port, payload, deadline):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(_remaining(deadline))
        sock.connect((HOST, port))
        return _framed(sock, payload, deadline)


@dataclass(frozen=True)
class _PinnedCA:
    path: Path
    sha256: str


def _local_path(value):
    from proxy_workbench.base import local_files as corporate_bundle
    if os.name == 'nt':
        from .lab_windows import fixed_path
        value = fixed_path(value)
    path = corporate_bundle.local_path(value)
    if os.name == 'nt':
        import stat
        try:
            info = path.lstat()
        except FileNotFoundError:
            return path
        if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError
    return path


def _lab_context(ca_file):
    from ..corporate import ca as corporate_ca
    try:
        # Validate a bounded, certificate-only file. Load that same snapshot
        # into a dedicated store without system roots or client credentials.
        if isinstance(ca_file, _PinnedCA):
            _, pem = corporate_ca._inspect(ca_file.path, ca_file.sha256)
        else:
            _, pem = corporate_ca._inspect(_local_path(ca_file))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.verify_mode = ssl.CERT_REQUIRED
        context.check_hostname = True
        context.hostname_checks_common_name = False
        context.load_verify_locations(cadata=pem)
        return context
    except (ValueError, OSError, TypeError):
        raise LabInputError('invalid_ca') from None


def _doh(sock, port, payload, deadline):
    # A single bounded HTTP/1.x POST with explicit framing. No URL parser,
    # redirect, environment proxy, credentials, cookies or decompression.
    request = (f'POST /dns-query HTTP/1.1\r\nHost: {HOST}:{port}\r\n'
               'Content-Type: application/dns-message\r\nAccept: application/dns-message\r\n'
               f'Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n')
    sock.settimeout(_remaining(deadline))
    sock.sendall(request.encode('ascii') + payload)
    reply = bytearray()
    while b'\r\n\r\n' not in reply:
        remaining = HTTP_HEAD_LIMIT - len(reply)
        if not remaining:
            raise _Oversized
        sock.settimeout(_remaining(deadline))
        chunk = sock.recv(min(remaining, 1024))
        if not chunk:
            raise Malformed('short_http_response')
        reply.extend(chunk)
    head, _, body = bytes(reply).partition(b'\r\n\r\n')
    status, *lines = head.split(b'\r\n')
    if not re.fullmatch(rb'HTTP/1\.[01] 200(?: [^\r\n]*)?', status):
        raise _DohError('http_status')
    fields = {}
    for line in lines:
        key, sep, value = line.partition(b':')
        key = key.lower()
        if not sep or not re.fullmatch(rb'[a-z0-9-]+', key) or key in (b'transfer-encoding', b'content-encoding'):
            raise _DohError('http_framing')
        if key in (b'content-type', b'content-length'):
            if key in fields:
                raise _DohError('http_framing')
            fields[key] = value.strip(b' \t')
    if fields.get(b'content-type', b'').lower() != b'application/dns-message':
        raise _DohError('http_media_type')
    length = fields.get(b'content-length', b'')
    if not re.fullmatch(rb'[0-9]{1,10}', length) or len(body) > int(length):
        raise _DohError('http_framing')
    size = int(length)
    if size > TCP_LIMIT:
        raise _Oversized
    return body + _recv_exact(sock, size - len(body), deadline)


def _encrypted(port, payload, deadline, *, context, doh):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(_remaining(deadline))
        sock.connect((HOST, port))
        sock.settimeout(_remaining(deadline))
        with context.wrap_socket(sock, server_hostname=HOST) as secure:
            if doh:
                return _doh(secure, port, payload, deadline)
            return _framed(secure, payload, deadline)


def judge(case, qid, data):
    """Return (outcome, flags or None) for one raw response to ``case``."""
    if len(data) < 12:
        return 'malformed', None
    rid, flags = struct.unpack_from('!HH', data)
    if rid != qid:
        return 'id_mismatch', None
    if not flags & _QR:
        return 'not_response', None
    if (flags >> 11) & 0xF:
        return 'opcode_mismatch', flags
    if flags & _TC:
        return 'truncated', flags
    try:
        message = parse_message(data)
    except Malformed:
        return 'malformed', flags
    if message.question != (case.name, TYPES[case.qtype], CLASS_IN):
        return 'question_mismatch', flags
    if flags & 0xF != RCODES[case.rcode]:
        return 'rcode_mismatch', flags
    qtype, found = TYPES[case.qtype], set()
    for name, rtype, rclass, rdata in message.answers:
        if name != case.name or rclass != CLASS_IN or rtype != qtype:
            continue
        if len(rdata) != (4 if qtype == 1 else 16):
            return 'malformed', flags
        found.add(ipaddress.ip_address(rdata))
    return ('match' if found == case.addresses else 'answer_mismatch'), flags


class _Pacer:
    def __init__(self, qps, deadline=None):
        self.interval, self.next = 1.0 / qps, 0.0
        self.deadline = time.monotonic() + RUN_BUDGET_S if deadline is None else deadline
        self._lock = threading.Lock()

    def __call__(self):
        # Serialize admission only. A late wake-up must not release a backlog
        # of reserved slots at once. Socket I/O runs outside this lock.
        with self._lock:
            if self.next >= self.deadline:
                return False
            now = time.monotonic()
            while now < self.next:
                time.sleep(self.next - now)
                now = time.monotonic()
            if now >= self.deadline:
                return False
            self.next = now + self.interval
            return True


def _exchange(exchange, port, case, timeout, pace, counters):
    qid = secrets.randbits(16)
    payload = build_query(case.name, case.qtype, qid)
    if not pace():
        return 'budget_exhausted', None, None
    counters['sent'] += 1
    deadline = min(time.monotonic() + timeout, pace.deadline)
    start = time.perf_counter()
    try:
        data = exchange(port, payload, deadline)
    except (TimeoutError, socket.timeout):
        outcome = 'budget_exhausted' if deadline == pace.deadline else 'timeout'
        if outcome == 'budget_exhausted':
            pace.next = pace.deadline           # A timer may ring a moment early. The time of the run is over all the same.
        return outcome, None, None
    except _Oversized:
        return 'oversized', None, time.perf_counter() - start
    except Malformed:
        # EOF before the promised TCP length is not a timed DNS reply.
        return 'malformed', None, None
    except _DohError as exc:
        return exc.args[0], None, None
    except ssl.SSLCertVerificationError:
        return 'certificate_error', None, None
    except ssl.SSLError:
        return 'tls_error', None, None
    except ConnectionRefusedError:
        return 'unreachable', None, None
    except OSError:
        return 'network_error', None, None
    # A completed read can return after its deadline (e.g. a delayed wake-up).
    # Never use a late answer as a successful reference or latency sample.
    finished = time.monotonic()
    if finished >= pace.deadline:
        return 'budget_exhausted', None, None
    if finished >= deadline:
        return 'timeout', None, None
    elapsed = time.perf_counter() - start
    outcome, flags = judge(case, qid, data)
    return outcome, flags, elapsed


def _attempt(port, case, transport, timeout, pace, counters, fallback_outcomes, exchange):
    """One logical query; ``auto`` retries over TCP only after a valid TC reply."""
    outcome, flags, elapsed = _exchange(exchange, port, case, timeout, pace, counters)
    if outcome == 'truncated' and transport == 'auto':
        sent = counters['sent']
        outcome, flags, more = _exchange(_exchange_tcp, port, case, timeout, pace, counters)
        if counters['sent'] > sent:
            counters['tcp_fallbacks'] += 1
            _bump(fallback_outcomes, outcome)
        elapsed = None if more is None else elapsed + more
    return outcome, flags, elapsed


def _latency(samples):
    if not samples:
        return dict(samples=0, median=None, p95=None, min=None, max=None)
    ordered = sorted(samples)
    p95 = ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]
    return dict(samples=len(ordered), median=round(statistics.median(ordered), 3), p95=round(p95, 3),
                min=round(ordered[0], 3), max=round(ordered[-1], 3))


def _invalid(code, index=None):
    report = dict(version=VERSION, verdict='invalid_input', reason=code)
    if index is not None:
        report['case_index'] = index
    return report


def _bump(table, key):
    table[key] = table.get(key, 0) + 1


def _validate(cases, rounds, timeout, qps, width):
    if type(cases) is tuple:
        # The public dataclass constructor is not a trusted parser.
        if not 1 <= len(cases) <= MAX_CASES:
            raise LabInputError('invalid_cases')
        entries = []
        for index, case in enumerate(cases):
            if (type(case) is not Case or type(case.addresses) is not frozenset
                    or len(case.addresses) > MAX_ADDRESSES):
                raise LabInputError('invalid_case', index)
            entries.append(dict(name=case.name, type=case.qtype, rcode=case.rcode,
                                addresses=[str(value) for value in case.addresses]))
        cases = dict(version=VERSION, cases=entries)
    cases = load_cases(cases)
    if type(rounds) is not int or not 1 <= rounds <= MAX_ROUNDS:
        raise LabInputError('invalid_rounds')
    if type(timeout) not in (int, float) or not TIMEOUT_RANGE[0] <= timeout <= TIMEOUT_RANGE[1]:
        raise LabInputError('invalid_timeout')
    if type(qps) not in (int, float) or not QPS_RANGE[0] <= qps <= QPS_RANGE[1]:
        raise LabInputError('invalid_qps')
    if len(cases) * rounds * width > MAX_QUERIES:
        raise LabInputError('too_many_queries')
    return cases


def _new_report(cases):
    rows = [dict(index=index, type=case.qtype, expected_rcode=case.rcode,
                 expected_count=len(case.addresses), attempts=0, matched=0,
                 outcomes={}, tcp_fallback_outcomes={}, observed_rcodes={}, samples=[])
            for index, case in enumerate(cases)]
    return dict(cases=rows, summary=dict(sent=0, tcp_fallbacks=0, outcomes={},
                                        warnings=dict(recursion_available=0, not_authoritative=0)))


def _measure(services, cases, rounds, timeout, pace, *, _trace=None, _round_outcomes=None):
    # Interleave the transports under ONE budget instead of giving each a
    # fresh 60-second allowance and a separate rate limiter.
    reports = {name: _new_report(cases) for name in services}
    paired = {name: [] for name in services}
    for round_idx in range(rounds):
        for index, case in enumerate(cases):
            matches = {}
            if _round_outcomes is not None:
                _round_outcomes[index].append({})
            for name, (port, exchange) in services.items():
                summary, row = reports[name]['summary'], reports[name]['cases'][index]
                outcome, flags, elapsed = _attempt(port, case, name, timeout, pace, summary,
                                                   row['tcp_fallback_outcomes'], exchange)
                if _round_outcomes is not None:
                    _round_outcomes[index][-1][name] = outcome
                row['attempts'] += 1
                row['matched'] += outcome == 'match'
                _bump(row['outcomes'], outcome)
                _bump(summary['outcomes'], outcome)
                if flags is not None:
                    _bump(row['observed_rcodes'], RCODE_NAMES.get(flags & 0xF, f'RCODE{flags & 0xF}'))
                    summary['warnings']['recursion_available'] += bool(flags & _RA)
                    summary['warnings']['not_authoritative'] += not flags & _AA
                if elapsed is not None:
                    row['samples'].append(elapsed * 1000)
                    if outcome == 'match':
                        matches[name] = elapsed * 1000
            if _trace is not None:
                _trace.append((round_idx, index, dict(matches)))
            # A quick failure must not make one transport look faster.
            if len(matches) == len(services):
                for name, ms in matches.items():
                    paired[name].append(ms)
    total = rounds * len(cases)
    for name, report in reports.items():
        summary, rows = report['summary'], report['cases']
        samples = [value for row in rows for value in row['samples']]
        for row in rows:
            row['latency_ms'] = _latency(row.pop('samples'))
        outcomes = summary['outcomes']
        matched = outcomes.get('match', 0)
        summary.update(queries=total, matched=matched, failed=total - matched,
                       timeouts=outcomes.get('timeout', 0), latency_ms=_latency(samples))
        if len(services) > 1:
            summary['paired_latency_ms'] = _latency(paired[name])
    return reports


def run_lab(server, cases, *, transport='auto', rounds=1, timeout=1.0, qps=20.0):
    """Run sequential passes against the original UDP/TCP stand."""
    try:
        _, port = parse_server(server)
        if transport not in TRANSPORTS:
            raise LabInputError('invalid_transport')
        cases = _validate(cases, rounds, timeout, qps, 1)
    except LabInputError as error:
        return _invalid(error.code, error.index)
    exchange = _exchange_tcp if transport == 'tcp' else _exchange_udp
    return _run_single(port, exchange, transport, cases, rounds, timeout, qps)


def _run_single(port, exchange, transport, cases, rounds, timeout, qps):
    report = _measure({transport: (port, exchange)}, cases, rounds, timeout, _Pacer(qps))[transport]
    return dict(version=VERSION, verdict='fail' if report['summary']['failed'] else 'pass',
                transport=transport, rounds=rounds, **report)


def _encrypted_reference(rounds):
    """Compare only like-for-like rounds backed by both encrypted answers."""
    confirmed = [row['dot'] == row['doh'] == 'match' for row in rounds]
    count = sum(confirmed)
    result = dict(confirmed_rounds=count, unconfirmed_rounds=len(rounds) - count)
    for name in ('udp', 'tcp'):
        matched = mismatched = timeouts = streak = longest = 0
        for row, usable in zip(rounds, confirmed):
            if not usable:
                streak = 0
                continue
            outcome = row[name]
            matched += outcome == 'match'
            mismatched += outcome in MISMATCH_OUTCOMES
            timeouts += outcome == 'timeout'
            streak = streak + 1 if outcome == 'timeout' else 0
            longest = max(longest, streak)
        result[name] = dict(matched=matched, mismatched=mismatched,
                            missing=count - matched - mismatched, timeouts=timeouts,
                            longest_timeout_streak=longest)
    return result


def compare_lab(server, cases, *, dot, doh, ca_file, rounds=1, timeout=1.0, qps=20.0,
                recommend=False, baseline=None, include_conditions=False):
    """Compare four transports on one case set, with no automatic fallback."""
    try:
        if type(recommend) is not bool or type(include_conditions) is not bool:
            raise LabInputError('invalid_option')
        _, plain = parse_server(server)
        _, dot_port = parse_server(dot)
        _, doh_port = parse_server(doh)
        cases = _validate(cases, rounds, timeout, qps, len(COMPARISON))
        context = _lab_context(ca_file)
        baseline_doc = None
        if baseline is not None:
            if type(baseline) is dict:
                baseline_doc = validate_baseline_report(baseline)
            elif isinstance(baseline, (str, os.PathLike)):
                baseline_doc = load_baseline_file(baseline)
            else:
                raise LabInputError('invalid_baseline')
    except LabInputError as error:
        return _invalid(error.code, error.index)
    services = dict(udp=(plain, _exchange_udp), tcp=(plain, _exchange_tcp),
                    dot=(dot_port, partial(_encrypted, context=context, doh=False)),
                    doh=(doh_port, partial(_encrypted, context=context, doh=True)))
    trace = [] if recommend else None
    round_outcomes = [[] for _ in cases] if recommend else None
    reports = _measure(services, cases, rounds, timeout, _Pacer(qps), _trace=trace,
                       _round_outcomes=round_outcomes)
    for report in reports.values():
        summary = report['summary']
        mismatch = sum(summary['outcomes'].get(code, 0) for code in MISMATCH_OUTCOMES)
        summary.update(mismatched=mismatch, missing=summary['failed'] - mismatch)
    totals = {key: sum(item['summary'][key] for item in reports.values())
              for key in ('queries', 'sent', 'matched', 'failed', 'mismatched', 'missing')}
    report = dict(version=VERSION, mode='compare', rounds=rounds, transports=reports, summary=totals,
                  verdict='fail' if totals['failed'] else 'pass')
    if recommend or baseline_doc is not None or include_conditions:
        report['run_conditions'] = build_run_conditions(cases, rounds, timeout, qps)
    if recommend:
        report['recommendation'] = recommend_transport(reports, cases, rounds, trace=trace)
        report['case_conditions'] = build_case_conditions(reports, cases, rounds, trace=trace)
        for condition, outcomes in zip(report['case_conditions'], round_outcomes, strict=True):
            condition['encrypted_reference'] = _encrypted_reference(outcomes)
    if baseline_doc is not None:
        report['baseline_comparison'] = compare_with_baseline(baseline_doc, report)
    return report


# In-process authoritative fixture ----------------------------------------

FAULTS = frozenset({'drop', 'drop_udp', 'drop_tcp', 'wrong_id', 'wrong_question', 'servfail', 'refuse_tcp',
                    'no_aa', 'ra', 'tc_udp', 'tc_tcp', 'oversize_udp', 'delay', 'stall_tcp', 'short_tcp'})


def _pair_ports():
    """Candidate ports: a few chosen by the system, then a spread outside its blocks.

    Windows reserves whole blocks of ports for one protocol only and hands out
    neighbouring ports in turn, so choices of the system can all fail alike.
    """
    yield from (0,) * SYSTEM_PORT_CHOICES
    yield from secrets.SystemRandom().sample(PORT_SPREAD, PORT_SPREAD_CHOICES)


def loopback_pair():
    """Bind one free 127.0.0.1 port for both protocols and return (udp, tcp).

    Neither socket listens yet. The caller owns and closes both.
    """
    kinds = socket.SOCK_DGRAM, socket.SOCK_STREAM
    opened, failure = [], None
    try:
        for port in _pair_ports():
            # Hold a refused port until the end so that the system offers
            # another one, and let the other protocol choose next time.
            for kind in kinds:
                opened.append(socket.socket(socket.AF_INET, kind))
            pair = opened[-2:]
            try:
                pair[0].bind((HOST, port))
                pair[1].bind(pair[0].getsockname())
            except OSError as exc:
                failure = exc
                kinds = kinds[::-1]
                continue
            del opened[-2:]
            return tuple(pair if kinds[0] == socket.SOCK_DGRAM else pair[::-1])
    finally:
        for sock in opened:
            sock.close()
    raise OSError('no free loopback port for the DNS fixture') from failure


class LoopbackZone:
    """Authoritative-only UDP+TCP responder on 127.0.0.1 for tests and self-test.

    ``records``: ``{name: {'A': [...], 'AAAA': [...]}}`` inside ``zones``.
    Unknown names in a zone get NXDOMAIN, names outside every zone REFUSED.
    It never recurses and never forwards. ``faults`` maps a name to a set of
    ``FAULTS`` tokens to simulate misbehaving servers in tests. With ``tcp=False``
    the TCP port stays reserved but does not listen.
    """

    def __init__(self, records, *, zones=('lab.test', 'lab.invalid'), faults=None, delay=0.0, tcp=True):
        self.zones = tuple(normalize_name(zone) for zone in zones)
        self.records = {}
        for name, rrsets in records.items():
            name = normalize_name(name)
            if not self._in_zone(name) or rrsets.keys() - TYPES.keys():
                raise LabInputError('invalid_fixture')
            self.records[name] = {qtype: tuple(_address(item, qtype).packed for item in rrsets.get(qtype, ()))
                                  for qtype in TYPES}
        self.faults = {normalize_name(name): frozenset(tokens) for name, tokens in (faults or {}).items()}
        if any(tokens - FAULTS for tokens in self.faults.values()):
            raise LabInputError('invalid_fixture')
        self.delay = float(delay)
        self._listen_tcp = tcp
        self.queries = dict(udp=0, tcp=0)
        self.port = None
        self._stop = threading.Event()
        self._threads = []

    def _in_zone(self, name):
        return any(name == zone or name.endswith('.' + zone) for zone in self.zones)

    def answer(self, data, transport):
        """Build the reply for one raw query, or None to stay silent."""
        try:
            query = parse_message(data)
        except Malformed:
            if len(data) < 12:
                return None
            qid, flags = struct.unpack_from('!HH', data)
            if flags & _QR:
                return None
            return struct.pack('!6H', qid, _QR | (flags & _RD) | RCODES['FORMERR'], 0, 0, 0, 0)
        if query.flags & _QR:
            return None
        flags = _QR | _AA | (query.flags & _RD)
        opcode = (query.flags >> 11) & 0xF
        if opcode:
            return struct.pack('!6H', query.id, flags | opcode << 11 | RCODES['NOTIMP'], 0, 0, 0, 0)
        if query.question is None or query.answers:
            return struct.pack('!6H', query.id, flags | RCODES['FORMERR'], 0, 0, 0, 0)
        name, qtype, qclass = query.question
        faults = self.faults.get(name, frozenset())
        if 'drop' in faults or f'drop_{transport}' in faults:
            return None
        if 'delay' in faults and self._stop.wait(self.delay):
            return None
        answers, records = (), self.records.get(name)
        if qclass != CLASS_IN or not self._in_zone(name) or ('refuse_tcp' in faults and transport == 'tcp'):
            rcode, flags = RCODES['REFUSED'], flags & ~_AA
        elif records is None:
            rcode = RCODES['NXDOMAIN']
        else:
            rcode = RCODES['NOERROR']
            answers = records.get(TYPE_NAMES.get(qtype), ())
        if 'servfail' in faults:
            rcode, answers = RCODES['SERVFAIL'], ()
        if 'no_aa' in faults:
            flags &= ~_AA
        if 'ra' in faults:
            flags |= _RA
        qid = query.id ^ 0x5A5A if 'wrong_id' in faults else query.id
        if 'wrong_question' in faults:
            qtype = TYPES['AAAA'] if qtype == TYPES['A'] else TYPES['A']
        question = encode_name(name) + struct.pack('!HH', qtype, qclass)
        body = b''.join(struct.pack('!HHHIH', 0xC00C, qtype, CLASS_IN, 60, len(rdata)) + rdata
                        for rdata in answers)
        reply = struct.pack('!6H', qid, flags | rcode, 1, len(answers), 0, 0) + question + body
        too_big = transport == 'udp' and len(reply) > UDP_LIMIT and 'oversize_udp' not in faults
        if too_big or f'tc_{transport}' in faults:
            reply = struct.pack('!6H', qid, flags | _TC | rcode, 1, 0, 0, 0) + question
        return reply

    def __enter__(self):
        self._udp, self._tcp = udp, tcp = loopback_pair()
        try:
            if self._listen_tcp:
                tcp.listen(8)
            udp.settimeout(0.05)
            tcp.settimeout(0.05)
            self.port = udp.getsockname()[1]
            self._threads = []
            for serve in (self._serve_udp, self._serve_tcp) if self._listen_tcp else (self._serve_udp,):
                thread = threading.Thread(target=serve, daemon=True)
                thread.start()
                self._threads.append(thread)
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *exc):
        self._stop.set()
        for thread in self._threads:
            thread.join(5)
        self._udp.close()
        self._tcp.close()

    def _serve_udp(self):
        while not self._stop.is_set():
            try:
                data, peer = self._udp.recvfrom(UDP_LIMIT + 1)
            except (TimeoutError, socket.timeout):
                continue
            except OSError:
                return
            if len(data) > UDP_LIMIT:
                continue
            self.queries['udp'] += 1
            reply = self.answer(data, 'udp')
            if reply is not None:
                try:
                    self._udp.sendto(reply, peer)
                except OSError:
                    pass

    def _stay_silent(self, conn):
        # A silent peer must not turn a client timeout into an early EOF.
        deadline = time.monotonic() + TIMEOUT_RANGE[1]
        conn.settimeout(0.05)
        while not self._stop.is_set() and time.monotonic() < deadline:
            try:
                conn.recv(1)
                return
            except (TimeoutError, socket.timeout):
                continue

    def _send_tcp_reply(self, conn, data):
        reply = self.answer(data, 'tcp')
        if reply is None:
            self._stay_silent(conn)
            return False
        prefix = struct.pack('!H', len(reply))
        if self.faults:
            try:
                question = parse_message(data).question
            except Malformed:
                question = None
            faults = self.faults.get(question[0], ()) if question else ()
            if 'stall_tcp' in faults or 'short_tcp' in faults:
                # Promise the entire response, but deliver only its DNS header.
                conn.sendall(prefix + reply[:12])
                if 'stall_tcp' in faults:
                    self._stay_silent(conn)
                return False
        conn.sendall(prefix + reply)
        return True

    def _serve_tcp(self):
        while not self._stop.is_set():
            try:
                conn, _ = self._tcp.accept()
            except (TimeoutError, socket.timeout):
                continue
            except OSError:
                return
            with conn:
                try:
                    while not self._stop.is_set():
                        size, = struct.unpack('!H', _recv_exact(conn, 2, time.monotonic() + 1.0))
                        if not 12 <= size <= UDP_LIMIT:
                            break
                        data = _recv_exact(conn, size, time.monotonic() + 1.0)
                        self.queries['tcp'] += 1
                        if not self._send_tcp_reply(conn, data):
                            break
                except (OSError, Malformed):
                    pass


SELF_TEST_RECORDS = {
    'a.lab.test': {'A': ['192.0.2.10']},
    'v6.lab.test': {'AAAA': ['2001:db8::10']},
    'dual.lab.invalid': {'A': ['198.51.100.7'], 'AAAA': ['2001:db8::7']},
    # 40 AAAA records exceed 512 bytes: forces TC over UDP and a TCP retry.
    'wide.lab.test': {'AAAA': [f'2001:db8::1:{index:x}' for index in range(1, 41)]},
}
SELF_TEST_CASES = {'version': 1, 'cases': [
    {'name': 'a.lab.test', 'type': 'A', 'addresses': ['192.0.2.10']},
    {'name': 'v6.lab.test', 'type': 'AAAA', 'addresses': ['2001:db8::10']},
    {'name': 'dual.lab.invalid', 'type': 'A', 'addresses': ['198.51.100.7']},
    {'name': 'dual.lab.invalid', 'type': 'AAAA', 'addresses': ['2001:db8::7']},
    {'name': 'a.lab.test', 'type': 'AAAA', 'addresses': []},
    {'name': 'missing.lab.test', 'type': 'A', 'rcode': 'NXDOMAIN'},
    {'name': 'gone.lab.invalid', 'type': 'AAAA', 'rcode': 'NXDOMAIN'},
    {'name': 'wide.lab.test', 'type': 'AAAA', 'addresses': SELF_TEST_RECORDS['wide.lab.test']['AAAA']},
]}


def self_test(rounds=1, transport='auto'):
    """Short readiness check of this client against the in-process fixture."""
    with LoopbackZone(SELF_TEST_RECORDS) as zone:
        report = run_lab(f'{HOST}:{zone.port}', SELF_TEST_CASES, transport=transport,
                         rounds=rounds, timeout=1.0, qps=QPS_RANGE[1])
    report['mode'] = 'self_test'
    if report['verdict'] == 'pass':
        report['fixture_queries'] = dict(zone.queries)
        if transport == 'auto' and report['summary']['tcp_fallbacks'] != rounds:
            report.update(verdict='fail', reason='fallback_not_exercised')
    return report


# CLI ----------------------------------------------------------------------

def _parser():
    parser = argparse.ArgumentParser(
        prog='python -m proxy_workbench.dns_lab',
        description='Authoritative DNS checks against your own 127.0.0.1 stand. See docs/vpn/dns-lab.md.')
    commands = parser.add_subparsers(dest='command', required=True)
    run = commands.add_parser('run', help='query a stand at 127.0.0.1:PORT')
    compare = commands.add_parser('compare', allow_abbrev=False,
                                  help='compare UDP, TCP, DoT and DoH on one local test set')
    servers = commands.add_parser('servers', allow_abbrev=False,
                                  help='compare 2 to 8 local servers using the same transport in parallel')
    profile = commands.add_parser('run-profile', allow_abbrev=False,
                                  help='run cases using a saved local DoT or DoH selection')
    profile.add_argument('--profile', nargs=2, required=True, metavar=('INPUT', 'SELECTION'),
                         help='original reviewed Workbench Clash export and private DNS Lab selection')
    export = commands.add_parser('export-sing-box', allow_abbrev=False,
                                 help='preview or save a sing-box copy with an approved local DoT or DoH selection')
    export.add_argument('--profile', nargs=2, action='append', required=True, metavar=('INPUT', 'SELECTION'),
                        help='original Workbench Clash selector and private DNS Lab selection')
    export.add_argument('--binding-sha256', action='append', metavar='HEX',
                        help='required independently approved binding_sha256 from selection')
    signed = commands.add_parser('export-region-sing-box', allow_abbrev=False,
                                 help='preview, save or refresh a sing-box profile from a signed DNS reference')
    signed.add_argument('--refresh-from', action='append', nargs=4,
                        metavar=('PREVIOUS_REVISION', 'PREVIOUS_PROFILE', 'PREVIOUS_SELECTION', 'PREVIOUS_BINDING'),
                        help='replace only an exact export of this previously approved selection')
    for command in (export, signed):
        command.add_argument('--ca-file', action='append', required=True, metavar='FILE',
                            help='same local PEM file used during selection')
        command.add_argument('--client-version', action='append', required=True, metavar='X.Y.Z',
                            help='exact sing-box release with typed DNS servers')
        command.add_argument('--check-client', nargs=3, action='append', metavar=('TARGET', 'PATH', 'SHA256'),
                            help='check with sing-box@X.Y.Z, absolute executable path and approved file digest')
        command.add_argument('--confirm-client-check', action='store_true',
                            help='allow this pinned client to read the private candidate offline, even in preview')
        command.add_argument('--output', action='append', required=True, metavar='FILE',
                            help='private sing-box JSON file')
        command.add_argument('--confirm-export', action='append', metavar='HEX',
                            help='write the exact plan from profile.preview_sha256 (default: preview only)')
    region = commands.add_parser('run-region', allow_abbrev=False,
                                 help='use a signed country reference to an approved local DoT or DoH selection')
    for command in (region, signed):
        command.add_argument('--data', required=True, help='local Workbench data directory')
        command.add_argument('--region-preset', required=True, metavar='COUNTRY')
        command.add_argument('--region-key', required=True, metavar='HEX', help='trusted Ed25519 public key')
        command.add_argument('--region-revision', required=True, type=int, help='reviewed installed revision')
        command.add_argument('--region-sha256', metavar='HEX', required=command is signed,
                             help='require the exact reviewed signed release file')
        command.add_argument('--confirm-region', action='store_true', help='approve the regional DNS reference for this run')
        command.add_argument('--local-profile', nargs=4, action='append', required=True,
                            metavar=('ID', 'INPUT', 'SELECTION', 'BINDING_SHA256'),
                            help='approved name, export, saved selection and independently retained binding (repeatable)')
    region.add_argument('--refresh-desktop-pair', nargs=2, action='append',
                        metavar=('PREVIOUS_REVISION', 'DESKTOP_BINDING'),
                        help='replace only the previously approved Desktop and Mihomo pair in DATA '
                             'after checking a newer signed revision and the old gateway binding')
    for command in (profile, region):
        command.add_argument('--ca-file', required=True, help='same local PEM file used during selection')
    for command in (run, compare):
        command.add_argument('--server', required=True, help='UDP/TCP server, exactly 127.0.0.1:PORT')
    servers.add_argument('--server', action='append', required=True, metavar='127.0.0.1:PORT',
                         help='repeat for 2 to 8 distinct loopback ports')
    for command in (run, compare, servers, profile, region):
        command.add_argument('--cases', required=True, help='v1 JSON cases file, or - for stdin')
        command.add_argument('--rounds', type=int, default=1)
        command.add_argument('--timeout', type=float, default=1.0)
        command.add_argument('--qps', type=float, default=20.0)
    run.add_argument('--transport', choices=TRANSPORTS, default='auto')
    compare.add_argument('--dot', required=True, help='TLS server, exactly 127.0.0.1:PORT')
    compare.add_argument('--doh', required=True, help='HTTPS server, exactly 127.0.0.1:PORT at /dns-query')
    compare.add_argument('--ca-file', required=True, help='Local PEM trust anchors for this comparison only')
    compare.add_argument('--recommend', action='store_true',
                         help='select the most reliable transport and summarize per-case conditions')
    compare.add_argument('--baseline', metavar='FILE',
                         help='earlier compare JSON report for anonymous regression comparison')
    servers.add_argument('--transport', choices=SERVER_TRANSPORTS, default='auto')
    servers.add_argument('--ca-file', help='Local PEM trust anchors, required for dot and doh')
    servers.add_argument('--apply-to-clash', nargs=2, action='append', metavar=('INPUT', 'COPY'),
                         help='write a new Workbench Mihomo profile with the measured local winner')
    servers.add_argument('--save-client-pair', nargs=2, action='append', metavar=('INPUT', 'DIRECTORY'),
                         help='save one measured DoT/DoH selection for both Mihomo and a personal gateway')
    for command in (servers, region):
        command.add_argument('--confirm-mihomo-ca-sha256', action='append', metavar='HEX',
                             help='DoT/DoH export only: my Mihomo client already trusts this PEM file '
                                  '(SHA-256 of its exact bytes) and verifies the loopback IP')
        command.add_argument('--save-desktop-pair', nargs=2, action='append', metavar=('INPUT', 'DATA'),
                             help='prepare a new dns-lab folder in existing Desktop data with the gateway '
                                  'selection, redacted source, public CA and a separate Mihomo profile')
    servers.add_argument('--save-lab-profile', nargs=2, action='append', metavar=('INPUT', 'SELECTION'),
                         help='save a private DoT or DoH choice for DNS Lab only, bound to a reviewed export')
    for command in (servers, profile, region, export, signed):
        command.add_argument('--confirm-owner', action='store_true',
                             help='I own and approve the input exits, local DNS servers and any supplied CA')
        command.add_argument('--confirm-credentials', action='store_true',
                             help='I approve a credentialed input and copying any login in plaintext to client exports')
    for command in (compare, servers, profile, region):
        command.add_argument('--output', metavar='FILE',
                             help='write the JSON report to a new local file instead of stdout')
    check = commands.add_parser('self-test', help='run against the built-in loopback fixture')
    check.add_argument('--rounds', type=int, default=1)
    check.add_argument('--transport', choices=TRANSPORTS, default='auto')
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    output_path = None
    if args.command in ('export-sing-box', 'export-region-sing-box'):
        from .lab_sing_box import export
        try:
            report = export(args)
        except LabInputError as error:
            report = _invalid(error.code)
    elif args.command == 'self-test':
        report = self_test(args.rounds, args.transport) if 1 <= args.rounds <= MAX_ROUNDS \
            else _invalid('invalid_rounds')
    else:
        try:
            if args.command == 'servers':
                validate_servers(args.server)
            elif args.command in ('compare', 'run'):
                parse_server(args.server)
            if args.command == 'compare':
                parse_server(args.dot)
                parse_server(args.doh)
            if args.command in ('compare', 'servers', 'run-profile', 'run-region'):
                if args.cases.startswith(('//', '\\\\')):
                    raise LabInputError('cases_unreadable')
                if args.output is not None:
                    output_path = validate_output_path(
                        args.output,
                        disallow=(args.ca_file, getattr(args, 'baseline', None), args.cases),
                    )
            if args.cases == '-':
                raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
            else:
                from proxy_workbench.vpn import distribution as vpn_distribution
                with vpn_distribution._read(_local_path(args.cases), private=False) as (stream, _):
                    raw = stream.read(MAX_INPUT_BYTES + 1)
        except LabInputError as error:
            report = _invalid(error.code)
        except (OSError, ValueError):
            report = _invalid('cases_unreadable')
        else:
            try:
                cases = load_cases_json(raw)
                options = dict(rounds=args.rounds, timeout=args.timeout, qps=args.qps)
                if args.command == 'compare':
                    report = compare_lab(
                        args.server, cases, dot=args.dot, doh=args.doh, ca_file=args.ca_file,
                        recommend=args.recommend, baseline=args.baseline,
                        include_conditions=args.output is not None, **options,
                    )
                elif args.command in ('run-profile', 'run-region'):
                    from .lab_profile import run_profile
                    report = run_profile(args, cases, **options)
                elif args.command == 'servers' and (
                        args.apply_to_clash or args.save_lab_profile or args.save_client_pair
                        or args.save_desktop_pair or args.confirm_mihomo_ca_sha256
                        or args.confirm_owner or args.confirm_credentials):
                    from .lab_profile import compare_for_profile
                    report = compare_for_profile(args, cases, **options)
                elif args.command == 'servers':
                    report = compare_servers(
                        args.server, cases, transport=args.transport,
                        ca_file=args.ca_file, **options,
                    )
                else:
                    report = run_lab(args.server, cases, transport=args.transport, **options)
            except LabInputError as error:
                report = _invalid(error.code, error.index)
    if output_path is not None and report['verdict'] != 'invalid_input':
        try:
            write_report_file(output_path, report)
        except OSError as error:
            # The private copy may already exist even if the separate report failed.
            failure = _invalid('output_exists' if isinstance(error, FileExistsError) else 'output_unwritable')
            if 'profile' in report:
                failure['profile'] = report['profile']
            report = failure
    if output_path is None or report['verdict'] == 'invalid_input':
        print(json.dumps(report, sort_keys=True, allow_nan=False))
    if report.get('profile', {}).get('status') == 'refused':
        return 1
    return EXIT_CODES[report['verdict']]


if __name__ == '__main__':
    # Keep one Case and LabInputError identity for helpers that import dns_lab.
    sys.modules.setdefault(__spec__.name, sys.modules[__name__])

from .lab_baseline import (  # noqa: E402
    MAX_BASELINE_BYTES as MAX_BASELINE_BYTES,
    MISMATCH_OUTCOMES,
    build_case_conditions,
    build_run_conditions,
    compare_with_baseline,
    load_baseline_file,
    load_baseline_json as load_baseline_json,
    recommend_transport,
    unexpected_failure_count as unexpected_failure_count,
    validate_baseline_report,
    validate_output_path,
    write_report_file,
)
from .servers import (  # noqa: E402
    MAX_SERVERS as MAX_SERVERS,
    MIN_SERVERS as MIN_SERVERS,
    SERVER_PRIORITY_ORDER as SERVER_PRIORITY_ORDER,
    compare_servers,
    validate_servers,
)


if __name__ == '__main__':
    raise SystemExit(main())
