"""Ten-second trial voice call between two own UDP channels.

Measures packet loss, round-trip delay, RFC 3550 jitter, and unevenness (spread)
with a voice-sized stream (160 B every 20 ms, ~64 kbps one-way, hard 512 KB cap).
No repeated load is sent to foreign STUN servers: at most one Binding Request per
channel per echo server is used to discover the reflexive address.

When inbound UDP is blocked, reports that honestly and falls back to the short
20-packet STUN check (`service.loss.probe_loss`). Never claims a real call with
an account was tried.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import os
import socket
import struct
import threading
import time

from ..nodes.model import UnblockError
from ..ways import stun
from . import loss as service_loss
from .jobs import blocking, job


DEFAULT_DURATION = 10.0
MIN_DURATION = 0.5
MAX_DURATION = 15.0
PACKET_INTERVAL = 0.02          # 20 ms (50 packets/s, Opus-like framing)
VOICE_PAYLOAD_BYTES = 160       # ~64 kbps one-way voice stream (~160 KB both ways in 10 s)
MAX_TRAFFIC_BYTES = 512 * 1024  # Hard cap across both channels combined
HANDSHAKE_TIMEOUT = 1.5
TAIL_WAIT = 0.5

MAGIC = b'PWVC'
KIND_HELLO = 0
KIND_DATA = 1
KIND_ECHO = 2
_HEADER = struct.Struct('!4s8sIBQ')  # magic, token, seq, kind, sent_us (25 bytes)

DISCOVERY_ECHOES = (
    ('stun.cloudflare.com', 3478),
    ('stun.l.google.com', 19302),
)


def _pack(token, seq, kind, sent_us, payload_size=VOICE_PAYLOAD_BYTES):
    head = _HEADER.pack(MAGIC, token, seq & 0xFFFFFFFF, kind, sent_us & 0xFFFFFFFFFFFFFFFF)
    size = max(len(head), int(payload_size))
    return head + (b'\0' * (size - len(head)))


def _unpack(data):
    if len(data) < _HEADER.size:
        return None
    magic, token, seq, kind, sent_us = _HEADER.unpack_from(data, 0)
    if magic != MAGIC:
        return None
    return token, seq, kind, sent_us


def classify_trial(ok, loss_pct, delay_ms, jitter_ms, spread_ms=None):
    """Return one of three words: 'clean', 'rough', or 'broken'."""
    if not ok or loss_pct is None or delay_ms is None:
        return 'broken'
    if loss_pct > 5.0 or delay_ms > 350 or (jitter_ms is not None and jitter_ms > 80):
        return 'broken'
    if (loss_pct <= 1.0 and delay_ms <= 200
            and (jitter_ms is None or jitter_ms <= 30)
            and (spread_ms is None or spread_ms <= 60)):
        return 'clean'
    return 'rough'


def _percentile(ordered, pct):
    if not ordered:
        return 0.0
    if len(ordered) == 1:
        return float(ordered[0])
    idx = (len(ordered) - 1) * (pct / 100.0)
    lo = int(idx)
    hi = min(len(ordered) - 1, lo + 1)
    frac = idx - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def _send_to(sock, relay, addr, payload):
    from .truth import _udp_frame
    if relay is None:
        sock.sendto(payload, addr)
    else:
        sock.sendto(_udp_frame(addr[0], addr[1], payload), relay)


def _recv_from(sock, relay):
    from .truth import _payload
    raw, sender = sock.recvfrom(2048)
    if relay is None:
        return raw, sender, len(raw)
    try:
        return _payload(raw), None, len(raw)
    except ValueError:
        return b'', None, len(raw)


def discover_reflexive(sock, relay, echoes=DISCOVERY_ECHOES, *, timeout=HANDSHAKE_TIMEOUT):
    """Send at most one STUN Binding Request per echo server; stop on first reflexive address."""
    deadline = time.monotonic() + float(timeout)
    pending = {}
    for host, port in echoes:
        left = deadline - time.monotonic()
        if left <= 0:
            break
        tx = os.urandom(12)
        pending[tx] = (host, port)
        req = stun.encode(stun.BINDING, stun.REQUEST, transaction=tx)
        try:
            _send_to(sock, relay, (host, port), req)
        except OSError:
            continue
        wait_until = min(deadline, time.monotonic() + max(0.25, left / max(1, len(echoes))))
        while True:
            rem = wait_until - time.monotonic()
            if rem <= 0:
                break
            sock.settimeout(rem)
            try:
                data, _, _ = _recv_from(sock, relay)
            except (TimeoutError, BlockingIOError):
                break
            except ConnectionResetError:
                continue
            except OSError:
                return None
            if not data:
                continue
            with suppress(stun.StunError, ValueError, struct.error):
                msg = stun.decode(data)
                if msg.transaction in pending and (msg.method, msg.kind) == (stun.BINDING, stun.SUCCESS):
                    addr = stun.mapped_address(msg)
                    if addr is not None:
                        return addr
    return None


def _summarize_rtts(sent, samples_ms, jitter_ms, *, bytes_total, duration_s, inbound_blocked=False):
    got = len(samples_ms)
    if sent <= 0:
        return dict(
            ok=False, inbound_blocked=inbound_blocked,
            sent=0, got=0, loss_pct=100.0, delay_ms=None, jitter_ms=None, spread_ms=None,
            bytes_total=int(bytes_total), duration_s=round(duration_s, 2),
            verdict='broken',
        )
    if got == 0:
        return dict(
            ok=False, inbound_blocked=inbound_blocked,
            sent=sent, got=0, loss_pct=100.0, delay_ms=None, jitter_ms=None, spread_ms=None,
            bytes_total=int(bytes_total), duration_s=round(duration_s, 2),
            verdict='broken',
        )
    ordered = sorted(samples_ms)
    loss_pct = round(max(0.0, min(100.0, ((sent - got) * 100.0) / sent)), 1)
    delay_ms = round(_percentile(ordered, 50), 1)
    spread_ms = round(max(0.0, _percentile(ordered, 95) - _percentile(ordered, 5)), 1)
    jit = round(max(0.0, jitter_ms), 1)
    verdict = classify_trial(True, loss_pct, delay_ms, jit, spread_ms)
    return dict(
        ok=True, inbound_blocked=False,
        sent=sent, got=got, loss_pct=loss_pct, delay_ms=delay_ms,
        jitter_ms=jit, spread_ms=spread_ms,
        bytes_total=int(bytes_total), duration_s=round(duration_s, 2),
        verdict=verdict,
    )


def run_voice_stream(
    chan_a,
    chan_b,
    *,
    duration=DEFAULT_DURATION,
    interval=PACKET_INTERVAL,
    payload_size=VOICE_PAYLOAD_BYTES,
    max_bytes=MAX_TRAFFIC_BYTES,
    handshake_timeout=HANDSHAKE_TIMEOUT,
    tail=TAIL_WAIT,
    on_progress=None,
    stop_event=None,
):
    """Run a bidirectional voice-sized UDP stream between two own channels.

    Each channel is `(sock, relay, peer_addr)`. For direct loopback sockets in unit tests,
    `relay` is `None` and `peer_addr` is the other socket's address.
    """
    sock_a, relay_a, peer_for_a = chan_a
    sock_b, relay_b, peer_for_b = chan_b
    token = os.urandom(8)
    bytes_total = 0
    bytes_lock = threading.Lock()
    handshake_ok = threading.Event()
    b_done = threading.Event()
    hello_seen_a = threading.Event()
    hello_seen_b = threading.Event()
    samples_ms = []
    seen_seqs = set()
    jitter = 0.0
    prev_transit = None
    sent = 0
    cancelled = stop_event or threading.Event()

    def add_bytes(count):
        nonlocal bytes_total
        with bytes_lock:
            before = bytes_total
            if before + count > max_bytes:
                bytes_total = max_bytes
                return max_bytes + 1
            bytes_total = before + count
            return bytes_total

    def reserve_bytes(count):
        nonlocal bytes_total
        with bytes_lock:
            if bytes_total + count > max_bytes:
                return False
            bytes_total += count
            return True

    def echo_worker():
        while not b_done.is_set() and not cancelled.is_set():
            sock_b.settimeout(0.1)
            try:
                data, _, raw_len = _recv_from(sock_b, relay_b)
            except (TimeoutError, BlockingIOError):
                continue
            except ConnectionResetError:
                continue
            except OSError:
                break
            if not data:
                continue
            if add_bytes(raw_len) > max_bytes:
                break
            parsed = _unpack(data)
            if parsed is None or parsed[0] != token:
                continue
            _, seq, kind, sent_us = parsed
            if kind == KIND_HELLO:
                hello_seen_b.set()
                reply = _pack(token, seq, KIND_HELLO, sent_us, payload_size=32)
                if not reserve_bytes(len(reply)):
                    break
                with suppress(OSError):
                    _send_to(sock_b, relay_b, peer_for_b, reply)
            elif kind == KIND_DATA:
                reply = _pack(token, seq, KIND_ECHO, sent_us, payload_size=payload_size)
                if not reserve_bytes(len(reply)):
                    break
                with suppress(OSError):
                    _send_to(sock_b, relay_b, peer_for_b, reply)

    def drain_a(timeout_s):
        nonlocal jitter, prev_transit
        end = time.monotonic() + max(0.0, timeout_s)
        while not cancelled.is_set():
            with bytes_lock:
                if bytes_total >= max_bytes:
                    break
            rem = end - time.monotonic()
            if rem <= 0:
                break
            sock_a.settimeout(rem)
            try:
                data, _, raw_len = _recv_from(sock_a, relay_a)
            except (TimeoutError, BlockingIOError):
                break
            except ConnectionResetError:
                continue
            except OSError:
                break
            if not data:
                continue
            if add_bytes(raw_len) > max_bytes:
                break
            parsed = _unpack(data)
            if parsed is None or parsed[0] != token:
                continue
            _, seq, kind, sent_us = parsed
            if kind == KIND_HELLO:
                hello_seen_a.set()
                handshake_ok.set()
                continue
            if kind == KIND_ECHO and seq not in seen_seqs:
                seen_seqs.add(seq)
                now_us = time.monotonic_ns() // 1000
                rtt_ms = max(0.1, (now_us - sent_us) / 1000.0)
                samples_ms.append(rtt_ms)
                # RFC 3550 inter-arrival jitter estimator on RTT transit deltas.
                if prev_transit is not None:
                    diff = abs(rtt_ms - prev_transit)
                    jitter += (diff - jitter) / 16.0
                prev_transit = rtt_ms

    worker = threading.Thread(target=echo_worker, name='test-call-echo', daemon=True)
    worker.start()
    started = time.monotonic()
    try:
        # Phase 1: bounded handshake to detect whether inbound UDP passes through both ways.
        hs_end = started + float(handshake_timeout)
        hs_seq = 0
        while not cancelled.is_set() and time.monotonic() < hs_end and not (hello_seen_a.is_set() and hello_seen_b.is_set()):
            if not hello_seen_b.is_set():
                hello_a = _pack(token, hs_seq, KIND_HELLO, time.monotonic_ns() // 1000, payload_size=32)
                if not reserve_bytes(len(hello_a)):
                    break
                with suppress(OSError):
                    _send_to(sock_a, relay_a, peer_for_a, hello_a)
            if not hello_seen_a.is_set():
                hello_b = _pack(token, hs_seq, KIND_HELLO, time.monotonic_ns() // 1000, payload_size=32)
                if not reserve_bytes(len(hello_b)):
                    break
                with suppress(OSError):
                    _send_to(sock_b, relay_b, peer_for_b, hello_b)
            hs_seq += 1
            drain_a(min(0.25, max(0.05, hs_end - time.monotonic())))
        if cancelled.is_set():
            return dict(
                ok=False, cancelled=True, inbound_blocked=False,
                sent=0, got=0, loss_pct=100.0, delay_ms=None, jitter_ms=None, spread_ms=None,
                bytes_total=int(bytes_total), duration_s=round(time.monotonic() - started, 2),
                verdict='broken',
            )
        if not (hello_seen_a.is_set() and hello_seen_b.is_set()):
            return _summarize_rtts(
                0, [], 0.0,
                bytes_total=bytes_total,
                duration_s=time.monotonic() - started,
                inbound_blocked=True,
            )

        # Phase 2: voice-sized stream.
        stream_start = time.monotonic()
        stream_end = stream_start + float(duration)
        next_send = stream_start
        while not cancelled.is_set():
            now = time.monotonic()
            if now >= stream_end:
                break
            with bytes_lock:
                if bytes_total + payload_size > max_bytes:
                    break
            if now >= next_send:
                pkt = _pack(token, sent, KIND_DATA, time.monotonic_ns() // 1000, payload_size=payload_size)
                if not reserve_bytes(len(pkt)):
                    break
                try:
                    _send_to(sock_a, relay_a, peer_for_a, pkt)
                except OSError:
                    break
                sent += 1
                next_send += interval
                if on_progress is not None and (sent % 10 == 0 or now >= stream_end):
                    elapsed = max(0.0, time.monotonic() - stream_start)
                    on_progress(min(int(elapsed * 100), int(duration * 100)), int(duration * 100))
            remaining = stream_end - time.monotonic()
            if remaining <= 0:
                break
            wait_s = max(0.0, min(interval, max(0.0, next_send - time.monotonic()), remaining))
            if wait_s > 0:
                drain_a(wait_s)

        # Phase 3: short tail drain for in-flight echoes.
        if not cancelled.is_set() and tail > 0:
            drain_a(tail)
        return _summarize_rtts(
            sent,
            samples_ms,
            jitter,
            bytes_total=bytes_total,
            duration_s=time.monotonic() - stream_start,
            inbound_blocked=False,
        )
    finally:
        b_done.set()
        worker.join(timeout=1.0)


def _open_socks_udp(port, login=None, timeout=2.0):
    from .truth import _relay
    stream = socket.create_connection(('127.0.0.1', port), timeout=timeout)
    try:
        relay = _relay(stream, login=login)
        family = socket.AF_INET6 if ':' in relay[0] else socket.AF_INET
        udp = socket.socket(family, socket.SOCK_DGRAM)
        return stream, udp, relay
    except BaseException:
        stream.close()
        raise


def _fallback_short_check(port, echoes=None, *, login=None):
    use_echoes = DISCOVERY_ECHOES if echoes is None else echoes
    began = time.monotonic()
    stats = service_loss.probe_loss(port, echoes=use_echoes, login=login, drop_outlier=True)
    elapsed = round(max(0.0, time.monotonic() - began), 2)
    if not isinstance(stats, dict) or not stats.get('ok'):
        return dict(
            ok=False, verdict='broken', mode='fallback_short',
            inbound_blocked=True, fallback_used=True,
            loss_pct=100.0 if isinstance(stats, dict) else None,
            delay_ms=None, jitter_ms=None, spread_ms=None,
            sent=int((stats or {}).get('sent') or 0), got=int((stats or {}).get('got') or 0),
            bytes_total=0, duration_s=elapsed,
        )
    loss_pct = float(stats.get('loss_pct') or 0.0)
    delay_ms = float(stats.get('delay_ms') or 0.0)
    spread_ms = float(stats.get('spread_ms') or 0.0)
    verdict = classify_trial(True, loss_pct, delay_ms, None, spread_ms)
    return dict(
        ok=True, verdict=verdict, mode='fallback_short',
        inbound_blocked=True, fallback_used=True,
        loss_pct=loss_pct, delay_ms=delay_ms, jitter_ms=None, spread_ms=spread_ms,
        sent=int(stats.get('sent') or 0), got=int(stats.get('got') or 0),
        bytes_total=int(stats.get('sent') or 0) * 64, duration_s=elapsed,
    )


def run_trial_call(
    port_a,
    *,
    login_a=None,
    port_b=None,
    login_b=None,
    echoes=DISCOVERY_ECHOES,
    duration=DEFAULT_DURATION,
    interval=PACKET_INTERVAL,
    payload_size=VOICE_PAYLOAD_BYTES,
    max_bytes=MAX_TRAFFIC_BYTES,
    handshake_timeout=HANDSHAKE_TIMEOUT,
    tail=TAIL_WAIT,
    on_progress=None,
    stop_event=None,
    can_offer_other=False,
):
    """Run a trial call through one or two SOCKS5 UDP ports, with honest fallback."""
    two_servers = port_b is not None and (port_b != port_a or login_b != login_a)
    mode = 'two_servers' if two_servers else 'one_server'
    stream_a = udp_a = stream_b = udp_b = None
    try:
        stream_a, udp_a, relay_a = _open_socks_udp(port_a, login=login_a)
        stream_b, udp_b, relay_b = _open_socks_udp(port_b if two_servers else port_a, login=login_b if two_servers else login_a)
        addr_a = discover_reflexive(udp_a, relay_a, echoes=echoes, timeout=handshake_timeout)
        if stop_event is not None and stop_event.is_set():
            return dict(ok=False, cancelled=True, verdict='broken', mode=mode, fallback_used=False,
                        inbound_blocked=False, offer_other=False, real_call_tried=False, honest_note='no_real_call')
        addr_b = discover_reflexive(udp_b, relay_b, echoes=echoes, timeout=handshake_timeout) if addr_a is not None else None
        if stop_event is not None and stop_event.is_set():
            return dict(ok=False, cancelled=True, verdict='broken', mode=mode, fallback_used=False,
                        inbound_blocked=False, offer_other=False, real_call_tried=False, honest_note='no_real_call')
        if addr_a is None or addr_b is None:
            result = _fallback_short_check(port_a, echoes=echoes, login=login_a)
        else:
            raw = run_voice_stream(
                (udp_a, relay_a, addr_b),
                (udp_b, relay_b, addr_a),
                duration=duration,
                interval=interval,
                payload_size=payload_size,
                max_bytes=max_bytes,
                handshake_timeout=handshake_timeout,
                tail=tail,
                on_progress=on_progress,
                stop_event=stop_event,
            )
            if raw.get('cancelled'):
                return dict(raw, mode=mode, fallback_used=False, offer_other=False,
                            real_call_tried=False, honest_note='no_real_call')
            if raw.get('inbound_blocked'):
                result = _fallback_short_check(port_a, echoes=echoes, login=login_a)
                result['bytes_total'] = int(result.get('bytes_total') or 0) + int(raw.get('bytes_total') or 0)
            else:
                result = dict(raw, mode=mode, fallback_used=False)
    except OSError:
        if stop_event is not None and stop_event.is_set():
            return dict(ok=False, cancelled=True, verdict='broken', mode=mode, fallback_used=False,
                        inbound_blocked=False, offer_other=False, real_call_tried=False, honest_note='no_real_call')
        result = _fallback_short_check(port_a, echoes=echoes, login=login_a)
    finally:
        for sock in (udp_a, stream_a, udp_b, stream_b):
            if sock is not None:
                with suppress(OSError):
                    sock.close()

    verdict = result.get('verdict', 'broken')
    result['offer_other'] = bool(can_offer_other and verdict in ('rough', 'broken'))
    result['real_call_tried'] = False
    result['honest_note'] = 'no_real_call'
    return result


@job('calls.trial', key='calls', duration=(float, DEFAULT_DURATION), two_servers=(bool, True))
async def calls_trial(service, job, duration, two_servers):
    """Run the 10-second trial voice call through the current server (and a spare when possible)."""
    from ..nodes.profile import carries_udp, proven
    connection, truth = service.connection, service.truth
    session = connection.session
    if (session is None or connection.settings.get('chain') or connection.settings.get('without_server')
            or connection.settings.get('mode') == 'blocked'):
        raise UnblockError('not_running')
    state = session.state()
    current = state.get('current')
    if not current:
        raise UnblockError('not_running')
    dur = max(MIN_DURATION, min(MAX_DURATION, float(duration)))
    from . import purpose as service_purpose
    can_switch = (
        not connection.settings.get('pairs')
        and not service_purpose._shield_active(service)
        and not service.private.get('selected')
        and connection.settings.get('strategy') != 'manual'
    )
    login_a = session.credentials() if hasattr(session, 'credentials') else None
    second_node = None
    working = [row for row in state.get('nodes', ()) if row.get('code') is None and row['id'] != current['id']]
    can_offer_other = bool(can_switch and len(working) >= 1)
    if two_servers and can_switch and working:
        checked_only = bool(service.options().get('checked_only'))
        candidate_nodes = []
        for row in sorted(working, key=lambda item: item.get('delay') or 9999):
            with suppress(UnblockError):
                node = service.find(row['id'])
                if not carries_udp(node):
                    continue
                if checked_only and not proven(node):
                    continue
                if (hasattr(session, 'permitted') and hasattr(session, '_options')
                        and not session.permitted(node, session._options)):
                    continue
                candidate_nodes.append(node)
        if candidate_nodes:
            permitted_nodes = await blocking(service_purpose._filter_exits, service, candidate_nodes)
            if permitted_nodes:
                second_node = permitted_nodes[0]

    stop_event = threading.Event()
    job.progress(0, int(dur * 100))

    async def monitor_stop():
        while not stop_event.is_set():
            if job.stopped():
                stop_event.set()
                break
            await asyncio.sleep(0.1)

    watcher = asyncio.ensure_future(monitor_stop())
    try:
        if second_node is not None and hasattr(session, 'beside'):
            def ask_guest(rows):
                if not rows:
                    return run_trial_call(
                        session.port,
                        login_a=login_a,
                        duration=dur,
                        on_progress=job.progress,
                        stop_event=stop_event,
                        can_offer_other=can_offer_other,
                    )
                _, port_b, user_b, pass_b = rows[0]
                return run_trial_call(
                    session.port,
                    login_a=login_a,
                    port_b=port_b,
                    login_b=(user_b, pass_b),
                    duration=dur,
                    on_progress=job.progress,
                    stop_event=stop_event,
                    can_offer_other=can_offer_other,
                )
            result = await blocking(session.beside, [(second_node,)], ask_guest)
            if result is None:
                raise UnblockError('cancelled')
        else:
            result = await blocking(
                run_trial_call,
                session.port,
                login_a=login_a,
                duration=dur,
                on_progress=job.progress,
                stop_event=stop_event,
                can_offer_other=can_offer_other,
            )
    finally:
        stop_event.set()
        watcher.cancel()
        with suppress(asyncio.CancelledError):
            await watcher

    if result.get('cancelled') or job.stopped():
        raise UnblockError('cancelled')
    truth.record_trial((current['id'], service.network()), result)
    job.progress(int(dur * 100), int(dur * 100))
    return result
