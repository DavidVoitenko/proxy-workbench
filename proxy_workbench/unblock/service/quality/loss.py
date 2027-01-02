"""Bounded UDP packet loss probe using STUN Binding Requests through a local SOCKS5 port.

Nothing leaves past the server: operator hostnames are sent in SOCKS5 ATYP=3 domain framing
so name resolution happens behind the proxy.
"""
from __future__ import annotations

from contextlib import nullcontext, suppress
import os
import socket
import struct
import time

from ...ways import stun


ECHOES = (('stun.cloudflare.com', 3478), ('stun.l.google.com', 19302))
PROBES = 20
WINDOW = 2.0
INTERVAL = 0.07
TAIL = 0.5
MAX_BYTES = 20 * 2048

# Published voice and real-time game thresholds:
# 0-1%: good (ITU-T G.107, Cisco Enterprise VoIP QoS)
# 2-5%: fair (tolerable with FEC/PLC and game interpolation; 1 drop in 20 probes = 5%)
# >5%: poor (noticeable drops in voice calls and online games)
GOOD_MAX = 1
FAIR_MAX = 5
PENALTY_MS_PER_PCT = 15


def classify(loss_pct):
    """Plain level word key ('good', 'fair', 'poor'), or None when unknown."""
    if loss_pct is None or loss_pct < 0:
        return None
    if loss_pct <= GOOD_MAX:
        return 'good'
    if loss_pct <= FAIR_MAX:
        return 'fair'
    return 'poor'


def score(delay_ms, loss_pct):
    """Comparable score in ms-equivalent, preferring lossless servers when answers are alike."""
    base = delay_ms if delay_ms is not None and delay_ms > 0 else 9999
    penalty = max(0, min(100, int(loss_pct))) * PENALTY_MS_PER_PCT if loss_pct is not None and loss_pct > 0 else 0
    return base + penalty


def _frame(host, port, ident):
    name = host.encode('ascii')
    return (b'\0\0\0\3' + bytes([len(name)]) + name + struct.pack('!H', port)
            + stun.encode(stun.BINDING, stun.REQUEST, transaction=ident))


def _drain(line, pending, samples, op_got, payload_fn, read_bytes, max_bytes):
    """Read all currently available STUN replies without blocking."""
    while read_bytes < max_bytes:
        try:
            packet, _ = line.recvfrom(2048)
        except (BlockingIOError, TimeoutError):
            break
        except OSError:
            return read_bytes, True
        read_bytes += len(packet)
        with suppress(ValueError, IndexError, struct.error):
            found = stun.decode(payload_fn(packet))
            if (found.method, found.kind) == (stun.BINDING, stun.SUCCESS):
                info = pending.pop(found.transaction, None)
                if info is not None:
                    sent_at, op_idx = info
                    ms = max(1, int(round((time.perf_counter() - sent_at) * 1000)))
                    samples[op_idx].append(ms)
                    op_got[op_idx] += 1
    return read_bytes, False


def _send_burst(line, relay, ops, count, deadline, interval, tail, max_bytes, payload_fn,
                pending, samples, op_sent, op_got, read_bytes):
    closed = False
    for i in range(count):
        if time.monotonic() >= deadline or read_bytes >= max_bytes:
            break
        op_idx = ops[i % len(ops)]
        host, number = op_idx[1]
        slot = op_idx[0]
        ident = os.urandom(12)
        pending[ident] = (time.perf_counter(), slot)     # The other clock of Windows moves in steps of 16 ms.
        try:
            line.sendto(_frame(host, number, ident), relay)
        except OSError:
            pending.pop(ident, None)
            closed = True
            break
        op_sent[slot] += 1
        if i + 1 < count:
            wait_until = min(deadline, time.monotonic() + interval)
            while True:
                left = wait_until - time.monotonic()
                if left <= 0:
                    break
                line.settimeout(left)
                read_bytes, closed = _drain_one(line, pending, samples, op_got, payload_fn, read_bytes, max_bytes)
                if closed or read_bytes >= max_bytes:
                    break
                line.setblocking(False)
                read_bytes, closed = _drain(line, pending, samples, op_got, payload_fn, read_bytes, max_bytes)
                if closed or read_bytes >= max_bytes:
                    break
            if closed:
                break
    if not closed and pending and read_bytes < max_bytes:
        wait_until = min(deadline, time.monotonic() + tail)
        while pending and read_bytes < max_bytes:
            left = wait_until - time.monotonic()
            if left <= 0:
                break
            line.settimeout(left)
            read_bytes, closed = _drain_one(line, pending, samples, op_got, payload_fn, read_bytes, max_bytes)
            if closed:
                break
    return read_bytes, closed


def _drain_one(line, pending, samples, op_got, payload_fn, read_bytes, max_bytes):
    try:
        packet, _ = line.recvfrom(2048)
    except (BlockingIOError, TimeoutError):
        return read_bytes, False
    except OSError:
        return read_bytes, True
    read_bytes += len(packet)
    with suppress(ValueError, IndexError, struct.error):
        found = stun.decode(payload_fn(packet))
        if (found.method, found.kind) == (stun.BINDING, stun.SUCCESS):
            info = pending.pop(found.transaction, None)
            if info is not None:
                sent_at, op_idx = info
                ms = max(1, int(round((time.perf_counter() - sent_at) * 1000)))
                samples[op_idx].append(ms)
                op_got[op_idx] += 1
    return read_bytes, False


def _summarize(sent, all_samples):
    if sent <= 0:
        return None
    if not all_samples:
        return dict(ok=False, delay_ms=None, spread_ms=None, loss_pct=100, sent=sent, got=0, level='poor')
    ordered = sorted(all_samples)
    got = len(ordered)
    median = ordered[got // 2]
    spread = ordered[-1] - ordered[0]
    loss_pct = min(100, max(0, ((sent - got) * 100 + sent // 2) // sent))
    return dict(ok=True, delay_ms=median, spread_ms=spread, loss_pct=loss_pct, sent=sent, got=got,
                level=classify(loss_pct))


def summarize_loss(sent, samples):
    """Summarize samples matching Android engine/loss.go (drops single worst outlier when got >= 8)."""
    if sent <= 0:
        return dict(ok=False, delay_ms=None, spread_ms=-1, loss_pct=-1, sent=0, got=0, level=None)
    if not samples:
        return dict(ok=False, delay_ms=None, spread_ms=-1, loss_pct=100, sent=sent, got=0, level='poor')
    ordered = sorted(samples)
    got = len(ordered)
    median = ordered[got // 2]
    last = got - 2 if got >= 8 else got - 1
    spread = max(0, ordered[last] - ordered[0])
    loss_pct = min(100, max(0, ((sent - got) * 100 + sent // 2) // sent))
    return dict(ok=True, delay_ms=median, spread_ms=spread, loss_pct=loss_pct, sent=sent, got=got,
                level=classify(loss_pct))


def _greet(line, relay, ops, limit, payload_fn):
    """Whether anybody answers, asked up to three times. A server over TCP opens its own line first, and everything sent
    before the end of that would look late. These answers are not counted, as in `engine/loss.go` of the Android app.
    Returns (answered, sent)."""
    asked, sent = set(), 0
    for _ in range(3):
        for _, (host, number) in ops:
            ident = os.urandom(12)
            asked.add(ident)
            line.sendto(_frame(host, number, ident), relay)
            sent += 1
        end = time.monotonic() + limit / 3
        while (left := end - time.monotonic()) > 0:
            line.settimeout(left)
            with suppress(TimeoutError, BlockingIOError, ConnectionResetError, ValueError, IndexError, struct.error):
                found = stun.decode(payload_fn(line.recvfrom(2048)[0]))
                if found.transaction in asked and (found.method, found.kind) == (stun.BINDING, stun.SUCCESS):
                    return True, sent
    return False, sent


def probe_loss(port, echoes=ECHOES, *, probes=PROBES, window=WINDOW, interval=INTERVAL, tail=TAIL,
               max_bytes=MAX_BYTES, login=None, line=None, warm=0.0, drop_outlier=False):
    """Send a bounded burst of STUN Binding Requests through the local SOCKS5 port.

    Returns None when the local port itself cannot relay UDP; otherwise returns a dict with
    ok, delay_ms, spread_ms, loss_pct, sent, got, level. When `drop_outlier=True`, summarizes
    samples with `summarize_loss()` to match Android `engine/loss.go`.

    `line` is a socket of the caller, for a server beside the connection: the core knows its datagrams by their port,
    see `runtime_guests`. It stays open. `warm` are seconds for the greeting before the questions that count.
    """
    from ..truth import _payload, _relay

    ops = list(enumerate(list(echoes)[:2]))
    if not ops or probes <= 0:
        return None
    summarize = summarize_loss if drop_outlier else _summarize
    given = line
    try:
        conn_timeout = max(0.2, min(window, 1.5))
        with socket.create_connection(('127.0.0.1', port), timeout=conn_timeout) as stream:
            relay = _relay(stream, login=login)
            family = socket.AF_INET6 if ':' in relay[0] else socket.AF_INET
            with nullcontext(given) if given is not None else socket.socket(family, socket.SOCK_DGRAM) as line:
                if warm:
                    answered, tries = _greet(line, relay, ops, warm, _payload)
                    if not answered:
                        return summarize(tries, [])
                deadline = time.monotonic() + window
                pending = {}
                samples = [[] for _ in ops]
                op_sent = [0] * len(ops)
                op_got = [0] * len(ops)
                read_bytes, closed = _send_burst(
                    line, relay, ops, probes, deadline, interval, tail, max_bytes,
                    _payload, pending, samples, op_sent, op_got, 0,
                )
                working = [idx for idx, count in enumerate(op_got) if count > 0]
                if len(ops) == 2 and len(working) == 1:
                    only = working[0]
                    remaining = probes - op_sent[only]
                    if warm:                    # A short window ends with the first half. The other half needs one of its own.
                        deadline = time.monotonic() + window
                    if not closed and remaining > 0 and time.monotonic() < deadline and read_bytes < max_bytes:
                        # Discard pending entries from the silent operator before topping up the working one.
                        pending = {tx: info for tx, info in pending.items() if info[1] == only}
                        _send_burst(
                            line, relay, [ops[only]], remaining, deadline, interval, tail, max_bytes,
                            _payload, pending, samples, op_sent, op_got, read_bytes,
                        )
                    return summarize(op_sent[only], samples[only])
                total_sent = sum(op_sent)
                all_samples = [item for group in samples for item in group]
                return summarize(total_sent, all_samples)
    except OSError:
        return None
