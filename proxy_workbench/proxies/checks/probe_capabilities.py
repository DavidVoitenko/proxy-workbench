"""Budgets, traces and measurements for WebSocket, duration and media checks."""
from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, replace
from urllib.parse import urljoin

from .probe_contract import (
    E_VALIDATION_SCHEMA, E_VALIDATION_FIELD, WHOLE_PROBE_TIMEOUT, BODY_TOO_LARGE,
    INSUFFICIENT_SAMPLE, WS_NOT_UPGRADED, WS_PONG_MISSING, WS_CLOSED, CONNECTION_SHORT,
    CONNECTION_CLOSED, MEDIA_NO_MANIFEST, MEDIA_SEGMENT_SHORT, ProbeError, ProbeRequest,
)
from .probe_targets import (
    DNS_MODES, SCOPES, Limit, _number, _choice, _reject_unknown, ProbeOptions, _validate_url,
)


# --------------------------------------------------------------------------
# bounded capabilities
# --------------------------------------------------------------------------
#
# Each of these has a controlled endpoint, an explicit budget, and its own
# outcome vocabulary, so "the endpoint answered" is never reported as "the
# service works".  None of them shares the HTTP-GET path: a WebSocket needs an
# upgrade and a pong, a long-lived check needs the socket to stay open, and a
# media check needs a manifest that actually names a segment.
#
#   kind        state vocabulary
#   websocket   ok | not_upgraded | no_pong | closed | error
#   duration    ok | short | error
#   media       ok | no_manifest | manifest_failed | segment_failed | error
#
# ``connection`` says whether the socket was opened for this measurement or
# reused; the two kinds are never averaged together.

WEBSOCKET_LIMITS = {
    'handshake_timeout_s': Limit('с', 0.1, 30.0),
    'ping_timeout_s': Limit('с', 0.1, 60.0),
    'max_pings': Limit('ping/pong', 0, 10, 'int'),
    'max_frame_bytes': Limit('байт', 1, 1_048_576, 'int'),
}
DURATION_LIMITS = {
    'hold_s': Limit('с', 0.1, 300.0),
    'min_sustained_s': Limit('с', 0.0, 300.0),
    'min_bytes': Limit('байт', 0, 64 * 1024 * 1024, 'int'),
}
MEDIA_LIMITS = {
    'manifest_max_bytes': Limit('байт', 64, 1_048_576, 'int'),
    'max_segments': Limit('сегментов', 1, 5, 'int'),
    'segment_max_bytes': Limit('байт', 1024, 8 * 1024 * 1024, 'int'),
    'min_segment_bytes': Limit('байт', 0, 8 * 1024 * 1024, 'int'),
}

CAPABILITY_KINDS = ('websocket', 'duration', 'media')
CAPABILITY_LIMITS = {'websocket': WEBSOCKET_LIMITS, 'duration': DURATION_LIMITS, 'media': MEDIA_LIMITS}
CAPABILITY_DEFAULTS = {
    'websocket': {'handshake_timeout_s': 6.0, 'ping_timeout_s': 8.0, 'max_pings': 1, 'max_frame_bytes': 4096},
    'duration': {'hold_s': 5.0, 'min_sustained_s': 4.0, 'min_bytes': 1},
    'media': {'manifest_max_bytes': 65_536, 'max_segments': 1, 'segment_max_bytes': 524_288, 'min_segment_bytes': 1},
}
CAPABILITY_STATES = {
    'websocket': ('ok', 'not_upgraded', 'no_pong', 'closed', 'error'),
    'duration': ('ok', 'short', 'error'),
    'media': ('ok', 'no_manifest', 'manifest_failed', 'segment_failed', 'error'),
}


@dataclass(frozen=True)
class CapabilitySpec:
    """One bounded capability check with its own budget."""

    kind: str
    id: str
    url: str
    budget: dict
    dns_mode: str = 'proxy'
    scope: str = 'public'
    reuse: bool = False

    def to_public(self) -> dict:
        return {'kind': self.kind, 'id': self.id, 'url': self.url, 'budget': dict(self.budget),
                'dns_mode': self.dns_mode, 'scope': self.scope, 'connection': self.connection,
                'limits': {name: CAPABILITY_LIMITS[self.kind][name].describe() for name in self.budget}}

    @property
    def connection(self) -> str:
        return 'reused' if self.reuse else 'cold'


def validate_capability(data) -> CapabilitySpec:
    """Validate one capability check; unknown keys and unknown kinds are errors."""
    if not isinstance(data, dict):
        raise ProbeError(E_VALIDATION_SCHEMA, 'Проверка возможности: ожидается объект.')
    _reject_unknown(data, ('kind', 'id', 'url', 'dns_mode', 'scope', 'reuse', 'budget'),
                    'Проверка возможности')
    kind = _choice(data.get('kind'), 'Проверка возможности: kind', CAPABILITY_KINDS, required=True)
    url = _validate_url(data.get('url'), f'Проверка возможности ({kind}): url',
                        schemes=('http', 'https', 'ws', 'wss') if kind == 'websocket'
                        else ('http', 'https'))
    limits = CAPABILITY_LIMITS[kind]
    raw = data.get('budget') or {}
    if not isinstance(raw, dict):
        raise ProbeError(E_VALIDATION_FIELD, f'Проверка возможности ({kind}): budget должен быть объектом.')
    _reject_unknown(raw, limits, f'Проверка возможности ({kind}): budget')
    budget = {}
    for name, default in CAPABILITY_DEFAULTS[kind].items():
        budget[name] = _number(raw.get(name), f'{kind}.{name}', limits[name],
                                integer=limits[name].kind == 'int', default=default)
    if kind == 'duration' and budget['min_sustained_s'] > budget['hold_s']:
        raise ProbeError(E_VALIDATION_FIELD,
                         f'duration.min_sustained_s ({budget["min_sustained_s"]:g} с) больше duration.hold_s '
                         f'({budget["hold_s"]:g} с): замер всегда будет "short".')
    if kind == 'media' and budget['min_segment_bytes'] > budget['segment_max_bytes']:
        raise ProbeError(E_VALIDATION_FIELD,
                         'media.min_segment_bytes не может превышать media.segment_max_bytes.')
    dns_mode = _choice(data.get('dns_mode'), f'Проверка возможности ({kind}): dns_mode', DNS_MODES, default='proxy')
    scope = _choice(data.get('scope'), f'Проверка возможности ({kind}): scope', SCOPES, default='public')
    reuse = data.get('reuse', False)
    if type(reuse) is not bool:
        raise ProbeError(E_VALIDATION_FIELD, f'Проверка возможности ({kind}): reuse должен быть логическим.')
    name = data.get('id') or f'{kind}:{url}'
    if not isinstance(name, str) or len(name) > 160:
        raise ProbeError(E_VALIDATION_FIELD, f'Проверка возможности ({kind}): id — до 160 символов.')
    return CapabilitySpec(kind=kind, id=name, url=url, budget=budget, dns_mode=dns_mode,
                          scope=scope, reuse=reuse)


def validate_capabilities(data) -> tuple[CapabilitySpec, ...]:
    if data is None:
        return ()
    if not isinstance(data, (list, tuple)):
        raise ProbeError(E_VALIDATION_FIELD, 'Проверки возможностей: ожидается список.')
    if len(data) > 12:
        raise ProbeError(E_VALIDATION_FIELD, 'Проверки возможностей: максимум 12.')
    specs = []
    for item in data:
        spec = validate_capability(item)
        if spec.kind in [value.kind for value in specs]:
            raise ProbeError(E_VALIDATION_FIELD,
                             f'Проверки возможностей: вид {spec.kind} уже задан; '
                             'один вид — один контролируемый endpoint с одним бюджетом.')
        specs.append(spec)
    return tuple(specs)


def capabilities_manifest() -> dict:
    """Every kind with its units, defaults and distinct outcomes."""
    items = []
    for kind in CAPABILITY_KINDS:
        items.append({
            'kind': kind,
            'limits': {name: limit.describe() for name, limit in CAPABILITY_LIMITS[kind].items()},
            'defaults': dict(CAPABILITY_DEFAULTS[kind]),
            'states': list(CAPABILITY_STATES[kind]),
        })
    return {'kinds': items}


@dataclass(frozen=True)
class CapabilityOutcome:
    """The verdict of one capability check.  ``state`` is the outcome, not a number."""

    kind: str
    id: str
    state: str
    code: str | None = None
    detail: str | None = None
    connection: str = 'cold'
    metrics: dict = ()

    @property
    def ok(self) -> bool:
        return self.state == 'ok'

    def to_public(self) -> dict:
        return {'kind': self.kind, 'id': self.id, 'state': self.state, 'code': self.code,
                'detail': self.detail, 'connection': self.connection, 'metrics': dict(self.metrics)}


@dataclass
class WsTrace:
    """What the transport saw during a WebSocket check."""

    status: int | None = None
    upgrade: str | None = None
    subprotocol: str | None = None
    extensions: str | None = None
    pings_sent: int = 0
    pongs: int = 0
    frames: int = 0
    bytes_in: int = 0
    handshake_ms: float | None = None
    rtt_ms: float | None = None
    closed_by_peer: bool = False
    error: str | None = None
    detail: str | None = None
    connection: str = 'cold'

    def to_public(self) -> dict:
        return {'status': self.status, 'upgrade': self.upgrade, 'subprotocol': self.subprotocol,
                'extensions': self.extensions, 'pings_sent': self.pings_sent, 'pongs': self.pongs,
                'frames': self.frames, 'bytes_in': self.bytes_in, 'handshake_ms': self.handshake_ms,
                'rtt_ms': self.rtt_ms, 'closed_by_peer': self.closed_by_peer, 'error': self.error,
                'connection': self.connection}


@dataclass
class HoldTrace:
    """Chunk-level timing of a connection that is supposed to stay open."""

    status: int | None = None
    bytes: int = 0
    chunks: int = 0
    opened_at: float | None = None
    first_byte_at: float | None = None
    last_byte_at: float | None = None
    closed_at: float | None = None
    closed_by_peer: bool = False
    error: str | None = None
    detail: str | None = None
    connection: str = 'cold'

    @property
    def sustained_s(self) -> float | None:
        if self.opened_at is None or self.closed_at is None:
            return None
        return max(0.0, self.closed_at - self.opened_at)

    def to_public(self) -> dict:
        return {'status': self.status, 'bytes': self.bytes, 'chunks': self.chunks,
                'sustained_s': self.sustained_s, 'closed_by_peer': self.closed_by_peer,
                'error': self.error, 'connection': self.connection}


def summarize_websocket(spec: CapabilitySpec, trace: WsTrace | None) -> CapabilityOutcome:
    """Handshake alone is not a WebSocket; a pong is."""
    metrics = (trace.to_public() if trace else {})
    if trace is None or trace.error:
        code = (trace.error if trace and trace.error else 'NO_TRACE')
        return CapabilityOutcome(kind='websocket', id=spec.id, state='error', code=code,
                                 detail=f'соединение не установлено: {code}',
                                 connection=spec.connection, metrics=metrics)
    if trace.status != 101 or (trace.upgrade or '').lower() != 'websocket':
        return CapabilityOutcome(kind='websocket', id=spec.id, state='not_upgraded', code=WS_NOT_UPGRADED,
                                 detail=f'ответ {trace.status}, Upgrade={trace.upgrade!r}: это не WebSocket',
                                 connection=trace.connection or spec.connection, metrics=metrics)
    wanted = int(spec.budget['max_pings'])
    if wanted and trace.pongs < wanted:
        code = WS_CLOSED if trace.closed_by_peer else WS_PONG_MISSING
        return CapabilityOutcome(kind='websocket', id=spec.id, state=('closed' if trace.closed_by_peer else 'no_pong'),
                                 code=code, detail=f'ожидалось {wanted} pong, получено {trace.pongs}',
                                 connection=trace.connection or spec.connection, metrics=metrics)
    if trace.bytes_in > int(spec.budget['max_frame_bytes']):
        return CapabilityOutcome(kind='websocket', id=spec.id, state='error', code=BODY_TOO_LARGE,
                                 detail=f"кадр {trace.bytes_in} байт при лимите {spec.budget['max_frame_bytes']}",
                                 connection=trace.connection or spec.connection, metrics=metrics)
    return CapabilityOutcome(kind='websocket', id=spec.id, state='ok',
                             detail=f'101 Upgrade, pong {trace.pongs}/{wanted}',
                             connection=trace.connection or spec.connection, metrics=metrics)


def summarize_duration(spec: CapabilitySpec, trace: HoldTrace | None) -> CapabilityOutcome:
    """A connection that closes early is its own outcome, not a pass."""
    metrics = (trace.to_public() if trace else {})
    if trace is None or trace.error:
        code = (trace.error if trace and trace.error else 'NO_TRACE')
        return CapabilityOutcome(kind='duration', id=spec.id, state='error', code=code,
                                 detail=f'соединение не установлено: {code}',
                                 connection=spec.connection, metrics=metrics)
    held = trace.sustained_s
    want = float(spec.budget['min_sustained_s'])
    if held is None:
        return CapabilityOutcome(kind='duration', id=spec.id, state='error', code=CONNECTION_CLOSED,
                                 detail='соединение не зафиксировало ни открытия, ни закрытия',
                                 connection=trace.connection or spec.connection, metrics=metrics)
    if trace.closed_by_peer and held < want:
        return CapabilityOutcome(kind='duration', id=spec.id, state='short', code=CONNECTION_CLOSED,
                                 detail=f'удалённая сторона закрыла соединение через {held:.2f} с '
                                        f'при требуемых {want:g} с',
                                 connection=trace.connection or spec.connection, metrics=metrics)
    if held < want:
        return CapabilityOutcome(kind='duration', id=spec.id, state='short', code=CONNECTION_SHORT,
                                 detail=f'длительность {held:.2f} с короче требуемых {want:g} с',
                                 connection=trace.connection or spec.connection, metrics=metrics)
    if trace.bytes < int(spec.budget['min_bytes']):
        return CapabilityOutcome(kind='duration', id=spec.id, state='short', code=INSUFFICIENT_SAMPLE,
                                 detail=f'{trace.bytes} байт при минимуме {spec.budget["min_bytes"]}',
                                 connection=trace.connection or spec.connection, metrics=metrics)
    return CapabilityOutcome(kind='duration', id=spec.id, state='ok',
                             detail=f'соединение держалось {held:.2f} с, {trace.bytes} байт',
                             connection=trace.connection or spec.connection, metrics=metrics)


_HLS_SEGMENT = re.compile(r'^(?!#)(?!$)\S+', re.M)


def parse_media_manifest(body, *, max_segments=1) -> tuple[str, ...]:
    """Segment URLs named by an HLS/DASH-style manifest, bounded.

    Only the first ``max_segments`` non-comment lines are considered, so a huge
    playlist cannot turn one probe into a crawl.  A JSON manifest may name them
    under ``segments`` as a list of strings or of ``{'url': …}`` objects.
    """
    try:
        text = body.decode('utf-8', 'replace')
    except AttributeError:
        text = str(body)
    text = text.lstrip()
    if text.startswith('{'):
        try:
            document = json.loads(text)
        except (json.JSONDecodeError, RecursionError):
            return ()
        items = document.get('segments') if isinstance(document, dict) else None
        if not isinstance(items, (list, tuple)):
            return ()
        found = []
        for item in items:
            value = item.get('url') if isinstance(item, dict) else item
            if isinstance(value, str) and value.strip():
                found.append(value.strip())
        return tuple(found[:max_segments])
    return tuple(_HLS_SEGMENT.findall(text)[:max_segments])


async def run_websocket(spec: CapabilitySpec, options: ProbeOptions, transport) -> CapabilityOutcome:
    """Handshake + ping/pong over a real upgrade, inside the spec's budget."""
    request = ProbeRequest(url=spec.url, stage='cap_ws', dns_mode=spec.dns_mode, reuse=spec.reuse,
                           max_bytes=int(spec.budget['max_frame_bytes']),
                           connect_timeout_s=options.connect_timeout_s,
                           handshake_timeout_s=float(spec.budget['handshake_timeout_s']),
                           read_timeout_s=float(spec.budget['ping_timeout_s']))
    try:
        async with asyncio.timeout(options.whole_probe_timeout_s):
            trace = await transport.websocket(request, options=options, spec=spec)
    except (TimeoutError, asyncio.TimeoutError):
        return CapabilityOutcome(kind='websocket', id=spec.id, state='error', code=WHOLE_PROBE_TIMEOUT,
                                 detail=f'весь срок {options.whole_probe_timeout_s:g} с исчерпан',
                                 connection=spec.connection)
    except asyncio.CancelledError:
        raise
    except AttributeError:
        return CapabilityOutcome(kind='websocket', id=spec.id, state='error', code='TRANSPORT_MISSING',
                                 detail='транспорт не реализует websocket()',
                                 connection=spec.connection)
    except Exception as exc:
        return CapabilityOutcome(kind='websocket', id=spec.id, state='error', code=type(exc).__name__,
                                 detail=f'транспорт бросил {type(exc).__name__}', connection=spec.connection)
    return summarize_websocket(spec, trace)


async def run_duration(spec: CapabilitySpec, options: ProbeOptions, transport) -> CapabilityOutcome:
    """Hold one connection open for the configured time and report how long it lasted."""
    hold = float(spec.budget['hold_s'])
    if hold > options.whole_probe_timeout_s:
        raise ProbeError(E_VALIDATION_FIELD,
                         f'duration.hold_s ({hold:g} с) больше общего срока пробы '
                         f'({options.whole_probe_timeout_s:g} с): замер не успеет завершиться.')
    request = ProbeRequest(url=spec.url, stage='cap_hold', dns_mode=spec.dns_mode, reuse=spec.reuse,
                           max_bytes=0, connect_timeout_s=options.connect_timeout_s,
                           handshake_timeout_s=options.handshake_timeout_s,
                           read_timeout_s=options.read_timeout_s)
    try:
        async with asyncio.timeout(options.whole_probe_timeout_s):
            trace = await transport.hold(request, options=options, spec=spec)
    except (TimeoutError, asyncio.TimeoutError):
        return CapabilityOutcome(kind='duration', id=spec.id, state='error', code=WHOLE_PROBE_TIMEOUT,
                                 detail=f'весь срок {options.whole_probe_timeout_s:g} с исчерпан',
                                 connection=spec.connection)
    except asyncio.CancelledError:
        raise
    except AttributeError:
        return CapabilityOutcome(kind='duration', id=spec.id, state='error', code='TRANSPORT_MISSING',
                                 detail='транспорт не реализует hold()', connection=spec.connection)
    except Exception as exc:
        return CapabilityOutcome(kind='duration', id=spec.id, state='error', code=type(exc).__name__,
                                 detail=f'транспорт бросил {type(exc).__name__}', connection=spec.connection)
    return summarize_duration(spec, trace)


async def run_media(spec: CapabilitySpec, options: ProbeOptions, transport) -> CapabilityOutcome:
    """Fetch a manifest, take the first bounded segment, and read part of it.

    Two ordinary requests, not a player: a manifest that names nothing playable
    and a segment that cannot be read are separate outcomes.
    """
    limit = int(spec.budget['manifest_max_bytes'])
    request = ProbeRequest(url=spec.url, stage='cap_manifest', dns_mode=spec.dns_mode, reuse=spec.reuse,
                           max_bytes=limit, connect_timeout_s=options.connect_timeout_s,
                           handshake_timeout_s=options.handshake_timeout_s,
                           read_timeout_s=options.read_timeout_s)
    try:
        async with asyncio.timeout(options.whole_probe_timeout_s):
            response = await transport.send(request, options=options)
    except (TimeoutError, asyncio.TimeoutError):
        return CapabilityOutcome(kind='media', id=spec.id, state='error', code=WHOLE_PROBE_TIMEOUT,
                                 detail=f'весь срок {options.whole_probe_timeout_s:g} с исчерпан',
                                 connection=spec.connection)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        return CapabilityOutcome(kind='media', id=spec.id, state='error', code=type(exc).__name__,
                                 detail=f'транспорт бросил {type(exc).__name__}', connection=spec.connection)
    metrics = {'manifest_status': response.status, 'manifest_bytes': len(response.body or b'')}
    if response.code:
        return CapabilityOutcome(kind='media', id=spec.id, state='manifest_failed', code=response.code,
                                 detail=f'манифест недоступен: {response.code}',
                                 connection=request.connection, metrics=metrics)
    if response.status != 200:
        metrics['manifest_code'] = f'HTTP_{response.status}'
        return CapabilityOutcome(kind='media', id=spec.id, state='manifest_failed', code=response.code
                                 or f'HTTP_{response.status}', detail=f'манифест ответил {response.status}',
                                 connection=request.connection, metrics=metrics)
    if len(response.body or b'') > limit:
        return CapabilityOutcome(kind='media', id=spec.id, state='manifest_failed', code=BODY_TOO_LARGE,
                                 detail=f'манифест больше {limit} байт', connection=request.connection,
                                 metrics=metrics)
    segments = parse_media_manifest(response.body, max_segments=int(spec.budget['max_segments']))
    if not segments:
        return CapabilityOutcome(kind='media', id=spec.id, state='no_manifest', code=MEDIA_NO_MANIFEST,
                                 detail='манифест получен, но не называет ни одного сегмента',
                                 connection=request.connection, metrics=metrics)
    segment_url = urljoin(request.url, segments[0])
    metrics['segment_url'] = segment_url
    metrics['segments_seen'] = len(segments)
    budget = int(spec.budget['segment_max_bytes'])
    segment_request = replace(request, url=segment_url, stage='cap_segment', max_bytes=budget,
                              hop=request.hop + 1)
    try:
        async with asyncio.timeout(options.whole_probe_timeout_s):
            segment = await transport.send(segment_request, options=options)
    except (TimeoutError, asyncio.TimeoutError):
        return CapabilityOutcome(kind='media', id=spec.id, state='segment_failed', code=WHOLE_PROBE_TIMEOUT,
                                 detail='чтение сегмента исчерпало общий срок', connection=spec.connection,
                                 metrics=metrics)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        return CapabilityOutcome(kind='media', id=spec.id, state='segment_failed', code=type(exc).__name__,
                                 detail=f'транспорт бросил {type(exc).__name__}', connection=spec.connection,
                                 metrics=metrics)
    metrics['segment_status'] = segment.status
    metrics['segment_bytes'] = len(segment.body or b'')
    if segment.code:
        return CapabilityOutcome(kind='media', id=spec.id, state='segment_failed', code=segment.code,
                                 detail=f'сегмент недоступен: {segment.code}', connection=spec.connection,
                                 metrics=metrics)
    if segment.status not in (200, 206):
        metrics['segment_code'] = f'HTTP_{segment.status}'
        return CapabilityOutcome(kind='media', id=spec.id, state='segment_failed', code=f'HTTP_{segment.status}',
                                 detail=f'сегмент ответил {segment.status}', connection=spec.connection,
                                 metrics=metrics)
    if len(segment.body or b'') < int(spec.budget['min_segment_bytes']):
        return CapabilityOutcome(kind='media', id=spec.id, state='segment_failed', code=MEDIA_SEGMENT_SHORT,
                                 detail=f'{len(segment.body or b"")} байт сегмента при минимуме '
                                        f'{spec.budget["min_segment_bytes"]}',
                                 connection=spec.connection, metrics=metrics)
    return CapabilityOutcome(kind='media', id=spec.id, state='ok',
                             detail=f'манифест {metrics["manifest_bytes"]} байт, сегмент '
                                    f'{metrics["segment_bytes"]}/{budget} байт',
                             connection=spec.connection, metrics=metrics)


# --------------------------------------------------------------------------
# capability matrix
# --------------------------------------------------------------------------

# Every measurement kind gets a row, whether or not this module implements it.
# F20 forbids advertising a capability that a plain HTTP GET does not prove, so
# anything without a controllable endpoint and a budget stays "not supported"
# until an adapter with its own tests exists.
CAPABILITIES = (
    {'id': 'http_transfer', 'supported': True, 'kind': 'target',
     'endpoint': 'any validated target profile', 'budget': 'max_body_bytes, whole_probe_timeout_s',
     'outcome': 'TargetOutcome'},
    {'id': 'https_via_connect', 'supported': True, 'kind': 'target',
     'endpoint': 'an https:// target, TLS verified', 'budget': 'handshake_timeout_s, read_timeout_s',
     'outcome': 'TargetOutcome'},
    {'id': 'bandwidth', 'supported': True, 'kind': 'speed',
     'endpoint': 'SpeedTarget', 'budget': 'max_bytes, SpeedLimits.min_bytes/min_seconds/min_chunks',
     'outcome': 'SpeedMeasurement (ok | insufficient | error)'},
    {'id': 'anonymity_judge', 'supported': True, 'kind': 'judge',
     'endpoint': 'JudgeSpec, validated echo required', 'budget': 'max_bytes, attempts',
     'outcome': 'AnonymityOutcome (elite only after a confirmed echo)'},
    {'id': 'dns_reputation', 'supported': True, 'kind': 'dnsbl',
     'endpoint': 'DnsblZone list', 'budget': 'max 12 zones, max_queries',
     'outcome': 'DnsblReport (listed | clear | unknown + code)'},
    {'id': 'tcp_and_handshake', 'supported': True, 'kind': 'stage',
     'endpoint': 'the proxy address itself', 'budget': 'connect_timeout_s, attempts',
     'outcome': 'TargetOutcome with stage tcp/handshake, never a transfer claim'},
    {'id': 'http_api_assertions', 'supported': True, 'kind': 'target',
     'capability': 'http_api',
     'endpoint': 'a target with json_assertions (self-hosted reference probe /api/status)',
     'budget': 'max_body_bytes, whole_probe_timeout_s',
     'outcome': "TargetOutcome ok or JSON_ASSERT with the failing path"},
    {'id': 'websocket_handshake', 'supported': True, 'kind': 'target',
     'capability': 'websocket',
     'endpoint': 'a ws:// or wss:// endpoint that answers 101 and a ping (reference probe /ws)',
     'budget': 'handshake_timeout_s, ping_timeout_s, max_pings, max_frame_bytes',
     'outcome': 'CapabilityOutcome ok | not_upgraded | no_pong | closed | error'},
    {'id': 'long_lived_connection', 'supported': True, 'kind': 'target',
     'capability': 'duration',
     'endpoint': 'an endpoint that holds the socket (reference probe /hold)',
     'budget': 'hold_s, min_sustained_s, min_bytes',
     'outcome': 'CapabilityOutcome ok | short | error'},
    {'id': 'media_manifest_segment', 'supported': True, 'kind': 'target',
     'capability': 'media',
     'endpoint': 'a manifest that names a segment (reference probe /manifest.m3u8 + /segment/1)',
     'budget': 'manifest_max_bytes, max_segments, segment_max_bytes, min_segment_bytes',
     'outcome': 'CapabilityOutcome ok | no_manifest | manifest_failed | segment_failed | error'},
    {'id': 'udp_transport', 'supported': False, 'kind': 'stage', 'capability': 'udp',
     'endpoint': '—', 'budget': '—', 'outcome': 'нет: HTTP GET не доказывает поддержку UDP'},
    {'id': 'http2_or_http3', 'supported': False, 'kind': 'stage', 'capability': 'http_version',
     'endpoint': '—', 'budget': '—',
     'outcome': 'нет: версия протокола не измеряется этим модулем'},
    {'id': 'calls_video_any_service', 'supported': False, 'kind': 'target',
     'capability': 'claim',
     'endpoint': '—', 'budget': '—',
     'outcome': 'нет: измерения выше — отдельные bounded-проверки; общее обещание запрещено'},
)


def capability_matrix():
    """Honest list of what is measured; F20 forbids promising more than this."""
    return tuple(dict(item) for item in CAPABILITIES)
