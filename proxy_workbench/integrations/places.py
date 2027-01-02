"""Fetch OpenStreetMap places inside a bounded area via Overpass API.

Every exported CSV or JSON includes the OpenStreetMap source, attribution and
ODbL-1.0 license. Strict area, payload and request limits keep queries polite.
"""
from __future__ import annotations

import argparse
from collections import deque
import csv
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
import io
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit

import httpx

from proxy_workbench.base import branding, i18n, paths
from proxy_workbench.base.i18n import tr

OVERPASS_ENDPOINT = 'https://overpass-api.de/api/interpreter'
OSM_SOURCE = 'OpenStreetMap (Overpass API)'
OSM_ATTRIBUTION = 'Data \u00a9 OpenStreetMap contributors (https://www.openstreetmap.org/copyright)'
OSM_LICENSE = 'ODbL-1.0'
OSM_LICENSE_URL = 'https://opendatacommons.org/licenses/odbl/'
OSM_LICENSE_TEXT = 'ODbL-1.0 (https://opendatacommons.org/licenses/odbl/)'

MAX_AREA_KM2 = 25.0
DEFAULT_MAX_AREA_KM2 = 25.0
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_ELEMENTS = 5000
DEFAULT_TIMEOUT_S = 20
MIN_TIMEOUT_S = 5
MAX_TIMEOUT_S = 30
DEFAULT_MIN_INTERVAL_S = 5.0
DEFAULT_WINDOW_S = 3600.0
DEFAULT_MAX_REQUESTS = 10
MAX_RETRY_AFTER_S = 86400.0
_EARTH_RADIUS_KM = 6371.0088

CSV_COLUMNS = (
    'osm_type',
    'osm_id',
    'name',
    'category',
    'address',
    'phone',
    'website',
    'opening_hours',
    'lat',
    'lon',
    'source',
    'attribution',
    'license',
)

CATEGORY_TAGS: dict[str, tuple[tuple[str, str | None], ...]] = {
    'all': (('amenity', None), ('shop', None), ('tourism', None)),
    'cafe': (('amenity', 'cafe'),),
    'restaurant': (('amenity', 'restaurant'),),
    'pharmacy': (('amenity', 'pharmacy'),),
    'shop': (('shop', None),),
    'hotel': (('tourism', 'hotel'),),
    'bank': (('amenity', 'bank'),),
    'fuel': (('amenity', 'fuel'),),
    'hospital': (('amenity', 'hospital'),),
    'bar': (('amenity', 'bar'),),
    'bakery': (('shop', 'bakery'),),
    'supermarket': (('shop', 'supermarket'),),
}

_ALLOWED_TAG_KEYS = frozenset(('amenity', 'shop', 'tourism', 'leisure', 'healthcare', 'office', 'craft'))
_TAG_VALUE_RE = re.compile(r'^[a-z0-9_]{1,48}$')
_CTRL_RE = re.compile(r'[\x00-\x1f\x7f]+')
_ALLOWED_PROXY_SCHEMES = frozenset(('http', 'https', 'socks5', 'socks5h'))


class PlacesError(ValueError):
    """Structured error with a stable code and user-facing message."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class BBox:
    """Geographic bounding box in WGS84 degrees."""

    south: float
    west: float
    north: float
    east: float

    def as_list(self) -> list[float]:
        return [self.south, self.west, self.north, self.east]

    def overpass_str(self) -> str:
        return f'{self.south:.6f},{self.west:.6f},{self.north:.6f},{self.east:.6f}'


def _as_coord(value: object, *, low: float, high: float) -> float:
    if isinstance(value, bool):
        raise PlacesError('invalid_bbox', tr('Координаты должны быть числами.', 'Coordinates must be numbers.'))
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise PlacesError('invalid_bbox', tr('Пустая координата.', 'Empty coordinate.'))
        try:
            num = float(text)
        except ValueError:
            raise PlacesError('invalid_bbox', tr('Координата должна быть числом.', 'Coordinate must be a number.')) from None
    elif isinstance(value, (int, float)):
        num = float(value)
    else:
        raise PlacesError('invalid_bbox', tr('Координаты должны быть числами.', 'Coordinates must be numbers.'))
    if not math.isfinite(num) or not low <= num <= high:
        raise PlacesError('invalid_bbox', tr('Координата вне допустимых границ.', 'Coordinate is out of range.'))
    return num


def parse_bbox(raw: object) -> BBox:
    """Parse ``south,west,north,east`` string or 4-item sequence into a :class:`BBox`."""
    if isinstance(raw, BBox):
        parts = (raw.south, raw.west, raw.north, raw.east)
    elif isinstance(raw, str):
        text = raw.strip()
        if len(text) > 128 or _CTRL_RE.search(text):
            raise PlacesError('invalid_bbox', tr('Некорректный формат границ района.', 'Invalid bounding box format.'))
        parts = tuple(text.split(','))
    elif isinstance(raw, (tuple, list)):
        parts = tuple(raw)
    else:
        raise PlacesError('invalid_bbox', tr('Укажите границы как south,west,north,east.', 'Provide bbox as south,west,north,east.'))
    if len(parts) != 4:
        raise PlacesError('invalid_bbox', tr('Нужны четыре числа: south,west,north,east.', 'Need four numbers: south,west,north,east.'))
    south = _as_coord(parts[0], low=-90.0, high=90.0)
    west = _as_coord(parts[1], low=-180.0, high=180.0)
    north = _as_coord(parts[2], low=-90.0, high=90.0)
    east = _as_coord(parts[3], low=-180.0, high=180.0)
    if south >= north:
        raise PlacesError('invalid_bbox', tr('Южная граница должна быть меньше северной.', 'South must be less than north.'))
    if west >= east:
        raise PlacesError('invalid_bbox', tr('Западная граница должна быть меньше восточной.', 'West must be less than east.'))
    return BBox(south=south, west=west, north=north, east=east)


def bbox_area_km2(bbox: BBox) -> float:
    """Compute spherical rectangle area in square kilometers."""
    lat_span = abs(math.sin(math.radians(bbox.north)) - math.sin(math.radians(bbox.south)))
    lon_span = math.radians(bbox.east - bbox.west)
    return (_EARTH_RADIUS_KM ** 2) * lat_span * lon_span


def validate_bbox(bbox: BBox | str | tuple | list, *, max_area_km2: float = DEFAULT_MAX_AREA_KM2) -> tuple[BBox, float]:
    """Validate bounding box and enforce the configured maximum area."""
    if isinstance(max_area_km2, bool) or not isinstance(max_area_km2, (int, float)):
        raise PlacesError('invalid_bbox', tr('Предел площади должен быть числом.', 'Area limit must be a number.'))
    limit = float(max_area_km2)
    if not math.isfinite(limit) or limit <= 0 or limit > MAX_AREA_KM2:
        raise PlacesError(
            'invalid_bbox',
            tr(f'Предел площади должен быть от 0 до {MAX_AREA_KM2:g} км².',
               f'Area limit must be between 0 and {MAX_AREA_KM2:g} km2.'),
        )
    parsed = parse_bbox(bbox)
    area = bbox_area_km2(parsed)
    if area > limit:
        raise PlacesError(
            'area_too_large',
            tr(f'Выбранный район слишком большой ({area:.2f} км², предел {limit:g} км²). Уменьшите границы.',
               f'Selected area is too large ({area:.2f} km2, limit {limit:g} km2). Reduce the bounding box.'),
        )
    return parsed, area


def _resolve_category(category: str) -> tuple[str, tuple[tuple[str, str | None], ...]]:
    if not isinstance(category, str):
        raise PlacesError('invalid_category', tr('Категория должна быть строкой.', 'Category must be a string.'))
    norm = category.strip().lower()
    if not norm or _CTRL_RE.search(norm) or len(norm) > 64:
        raise PlacesError('invalid_category', tr('Некорректная категория заведений.', 'Invalid place category.'))
    if norm in CATEGORY_TAGS:
        return norm, CATEGORY_TAGS[norm]
    key, sep, val = norm.partition('=')
    if not sep or key not in _ALLOWED_TAG_KEYS or not _TAG_VALUE_RE.fullmatch(val):
        raise PlacesError(
            'invalid_category',
            tr('Неизвестная категория. Используйте готовое имя или key=value (amenity, shop, tourism и др.).',
               'Unknown category. Use a preset name or key=value (amenity, shop, tourism, etc.).'),
        )
    return norm, ((key, val),)


def _validate_timeout(timeout_s: int) -> int:
    if isinstance(timeout_s, bool) or not isinstance(timeout_s, int) or not MIN_TIMEOUT_S <= timeout_s <= MAX_TIMEOUT_S:
        raise PlacesError(
            'invalid_bbox',
            tr(f'Таймаут должен быть целым числом от {MIN_TIMEOUT_S} до {MAX_TIMEOUT_S} с.',
               f'Timeout must be an integer from {MIN_TIMEOUT_S} to {MAX_TIMEOUT_S} s.'),
        )
    return timeout_s


def _validate_max_bytes(max_bytes: int) -> int:
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or not 1024 <= max_bytes <= MAX_RESPONSE_BYTES:
        raise PlacesError(
            'invalid_bbox',
            tr('Предел размера ответа вне допустимых границ.', 'Response size limit is out of range.'),
        )
    return max_bytes


def build_overpass_query(
    bbox: BBox,
    category: str = 'all',
    *,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    max_bytes: int = MAX_RESPONSE_BYTES,
) -> str:
    """Build a bounded, injection-safe Overpass QL query for ``bbox``."""
    parsed = parse_bbox(bbox)
    _, tags = _resolve_category(category)
    timeout = _validate_timeout(timeout_s)
    limit = _validate_max_bytes(max_bytes)
    box = parsed.overpass_str()
    clauses = []
    for key, val in tags:
        selector = f'["{key}"]' if val is None else f'["{key}"="{val}"]'
        clauses.append(f'  nwr{selector}({box});')
    body = '\n'.join(clauses)
    # One place more than is shown tells a full list from a cut one.
    return f'[out:json][timeout:{timeout}][maxsize:{limit}];\n(\n{body}\n);\nout center qt {MAX_ELEMENTS + 1};\n'


def _validate_endpoint(endpoint: str, *, allow_local_endpoint: bool = False) -> str:
    if not isinstance(endpoint, str) or not endpoint.strip() or len(endpoint) > 2048 or _CTRL_RE.search(endpoint):
        raise PlacesError('invalid_endpoint', tr('Некорректный адрес Overpass API.', 'Invalid Overpass API endpoint.'))
    url = endpoint.strip()
    try:
        parsed = urlsplit(url)
        _ = parsed.port
    except ValueError:
        raise PlacesError('invalid_endpoint', tr('Некорректный адрес Overpass API.', 'Invalid Overpass API endpoint.')) from None
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or '').lower()
    if not host or parsed.username is not None or parsed.password is not None:
        raise PlacesError('invalid_endpoint', tr('Некорректный адрес Overpass API.', 'Invalid Overpass API endpoint.'))
    if scheme == 'https':
        return url
    if allow_local_endpoint and scheme == 'http' and host in ('127.0.0.1', '::1', 'localhost'):
        return url
    raise PlacesError('invalid_endpoint', tr('Разрешён только адрес HTTPS для Overpass API.', 'Only HTTPS endpoints are allowed for Overpass API.'))


def _validate_proxy(proxy: str | None) -> str | None:
    if proxy is None or proxy == '':
        return None
    if not isinstance(proxy, str) or len(proxy) > 2048 or _CTRL_RE.search(proxy):
        raise PlacesError('invalid_proxy', tr('Некорректный адрес прокси.', 'Invalid proxy address.'))
    text = proxy.strip()
    try:
        parsed = urlsplit(text)
        _ = parsed.port
    except ValueError:
        raise PlacesError('invalid_proxy', tr('Некорректный адрес прокси.', 'Invalid proxy address.')) from None
    if parsed.scheme.lower() not in _ALLOWED_PROXY_SCHEMES or not parsed.hostname:
        raise PlacesError('invalid_proxy', tr('Прокси должен быть http, https, socks5 или socks5h.', 'Proxy must use http, https, socks5 or socks5h.'))
    return text


def _parse_retry_after(value: str | None, *, now_wall: float) -> float | None:
    if not value or not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw or len(raw) > 128:
        return None
    if raw.isascii() and raw.isdecimal():
        return min(MAX_RETRY_AFTER_S, float(int(raw)))
    try:
        dt = parsedate_to_datetime(raw)
    except (TypeError, ValueError, IndexError):
        return None
    if dt is None:
        return None
    wait_s = dt.timestamp() - now_wall
    if not math.isfinite(wait_s) or wait_s <= 0:
        return None
    return min(MAX_RETRY_AFTER_S, wait_s)


class RequestLimiter:
    """Bounded per-endpoint spacing, sliding-window cap and Retry-After cooldown."""

    def __init__(
        self,
        *,
        min_interval_s: float = DEFAULT_MIN_INTERVAL_S,
        max_requests: int = DEFAULT_MAX_REQUESTS,
        window_s: float = DEFAULT_WINDOW_S,
        clock=time.monotonic,
        wall=time.time,
        sleep=time.sleep,
    ):
        if isinstance(min_interval_s, bool) or not math.isfinite(float(min_interval_s)) or min_interval_s < 0:
            raise ValueError('min_interval_s must be >= 0')
        if isinstance(max_requests, bool) or not isinstance(max_requests, int) or max_requests < 1:
            raise ValueError('max_requests must be an integer >= 1')
        if isinstance(window_s, bool) or not math.isfinite(float(window_s)) or window_s <= 0:
            raise ValueError('window_s must be > 0')
        self.min_interval_s = float(min_interval_s)
        self.max_requests = max_requests
        self.window_s = float(window_s)
        self._clock = clock
        self._wall = wall
        self._sleep = sleep
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = {}
        self._last_at: dict[str, float] = {}
        self._cooldown_until: dict[str, float] = {}

    def _key(self, endpoint: str) -> str:
        parsed = urlsplit(endpoint)
        host = (parsed.hostname or '').lower()
        return f'{parsed.scheme.lower()}://{host}:{parsed.port or ""}'

    def acquire(self, endpoint: str) -> None:
        """Reserve one request slot or raise :class:`PlacesError` on cap/cooldown."""
        key = self._key(endpoint)
        with self._lock:
            now = self._clock()
            cooldown = self._cooldown_until.get(key, 0.0)
            if cooldown > now:
                wait_s = math.ceil(cooldown - now)
                raise PlacesError(
                    'rate_limited',
                    tr(f'Сервер попросил подождать {wait_s} с перед следующим запросом.',
                       f'The server asked to wait {wait_s} s before the next request.'),
                )
            events = self._events.setdefault(key, deque())
            cutoff = now - self.window_s
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= self.max_requests:
                raise PlacesError(
                    'request_limit_reached',
                    tr(f'Достигнут предел запросов ({self.max_requests} за {int(self.window_s)} с). Повторите позже.',
                       f'Request limit reached ({self.max_requests} per {int(self.window_s)} s). Try again later.'),
                )
            last = self._last_at.get(key)
            wait = 0.0
            if last is not None and self.min_interval_s > 0:
                gap = now - last
                if gap < self.min_interval_s:
                    wait = self.min_interval_s - gap
            if wait > 0:
                self._sleep(wait)
                now = self._clock()
                cutoff = now - self.window_s
                while events and events[0] <= cutoff:
                    events.popleft()
                if self._cooldown_until.get(key, 0.0) > now:
                    raise PlacesError('rate_limited', tr('Сервер ограничил запросы.', 'The server rate-limited requests.'))
                if len(events) >= self.max_requests:
                    raise PlacesError('request_limit_reached', tr('Достигнут предел запросов.', 'Request limit reached.'))
            events.append(now)
            self._last_at[key] = now

    def observe_response(self, endpoint: str, status_code: int, headers) -> float | None:
        """Record a Retry-After pause on 429, 503 or 504."""
        if status_code not in (429, 503, 504):
            return None
        key = self._key(endpoint)
        retry_raw = headers.get('retry-after') if headers is not None else None
        wait_s = _parse_retry_after(retry_raw, now_wall=self._wall())
        if wait_s is None:
            wait_s = max(self.min_interval_s, 60.0)
        with self._lock:
            until = self._clock() + wait_s
            prev = self._cooldown_until.get(key, 0.0)
            self._cooldown_until[key] = max(prev, until)
            return self._cooldown_until[key]


_DEFAULT_LIMITER = RequestLimiter()


def _clean_text(value: object, *, limit: int = 256) -> str:
    if value is None:
        return ''
    text = str(value)
    text = _CTRL_RE.sub(' ', text).strip()
    return text[:limit]


def _assemble_address(tags: dict) -> str:
    explicit = _clean_text(tags.get('addr:full'))
    if explicit:
        return explicit
    street = _clean_text(tags.get('addr:street'))
    house = _clean_text(tags.get('addr:housenumber'))
    city = _clean_text(tags.get('addr:city'))
    postcode = _clean_text(tags.get('addr:postcode'))
    line = ' '.join(part for part in (street, house) if part)
    parts = [part for part in (line, city, postcode) if part]
    return ', '.join(parts)


def _extract_category(tags: dict) -> str:
    for key in ('amenity', 'shop', 'tourism', 'leisure', 'healthcare', 'office', 'craft'):
        val = _clean_text(tags.get(key), limit=64)
        if val:
            return f'{key}={val}'
    return ''


def _extract_coords(element: dict) -> tuple[float | None, float | None]:
    lat = element.get('lat')
    lon = element.get('lon')
    if lat is None or lon is None:
        center = element.get('center')
        if isinstance(center, dict):
            lat = center.get('lat')
            lon = center.get('lon')
    if isinstance(lat, bool) or isinstance(lon, bool):
        return None, None
    try:
        lat_f = float(lat) if lat is not None else None
        lon_f = float(lon) if lon is not None else None
    except (TypeError, ValueError):
        return None, None
    if lat_f is None or lon_f is None or not (math.isfinite(lat_f) and math.isfinite(lon_f)):
        return None, None
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
        return None, None
    return lat_f, lon_f


def normalize_elements(payload: object) -> list[dict[str, object]]:
    """Normalize Overpass JSON payload into deduplicated table rows with ODbL license."""
    if not isinstance(payload, dict):
        raise PlacesError('invalid_response', tr('Некорректный ответ Overpass API.', 'Invalid Overpass API response.'))
    elements = payload.get('elements')
    if not isinstance(elements, list):
        raise PlacesError('invalid_response', tr('В ответе Overpass API нет списка elements.', 'Overpass API response is missing elements list.'))
    seen: set[tuple[str, int]] = set()
    rows: list[dict[str, object]] = []
    for item in elements:
        if len(rows) >= MAX_ELEMENTS:
            break
        if not isinstance(item, dict):
            continue
        osm_type = item.get('type')
        osm_id = item.get('id')
        if osm_type not in ('node', 'way', 'relation') or isinstance(osm_id, bool) or not isinstance(osm_id, int):
            continue
        key = (osm_type, osm_id)
        if key in seen:
            continue
        seen.add(key)
        tags = item.get('tags') if isinstance(item.get('tags'), dict) else {}
        lat, lon = _extract_coords(item)
        name = _clean_text(tags.get('name') or tags.get('name:en') or tags.get('name:ru'))
        phone = _clean_text(tags.get('phone') or tags.get('contact:phone'), limit=128)
        website = _clean_text(tags.get('website') or tags.get('contact:website'), limit=512)
        opening_hours = _clean_text(tags.get('opening_hours'), limit=256)
        rows.append({
            'osm_type': osm_type,
            'osm_id': osm_id,
            'name': name,
            'category': _extract_category(tags),
            'address': _assemble_address(tags),
            'phone': phone,
            'website': website,
            'opening_hours': opening_hours,
            'lat': lat if lat is not None else '',
            'lon': lon if lon is not None else '',
            'source': OSM_SOURCE,
            'attribution': OSM_ATTRIBUTION,
            'license': OSM_LICENSE_TEXT,
        })
    return rows


def fetch_places(
    bbox: BBox | str | tuple | list,
    *,
    category: str = 'all',
    endpoint: str = OVERPASS_ENDPOINT,
    proxy: str | None = None,
    max_area_km2: float = DEFAULT_MAX_AREA_KM2,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    max_bytes: int = MAX_RESPONSE_BYTES,
    limiter: RequestLimiter | None = None,
    client: httpx.Client | None = None,
    allow_local_endpoint: bool = False,
) -> dict[str, object]:
    """Query Overpass API inside ``bbox`` and return normalized rows with license metadata."""
    parsed_bbox, area_km2 = validate_bbox(bbox, max_area_km2=max_area_km2)
    norm_category, _ = _resolve_category(category)
    timeout = _validate_timeout(timeout_s)
    limit = _validate_max_bytes(max_bytes)
    target_url = _validate_endpoint(endpoint, allow_local_endpoint=allow_local_endpoint)
    proxy_url = _validate_proxy(proxy)
    query = build_overpass_query(parsed_bbox, norm_category, timeout_s=timeout, max_bytes=limit)
    active_limiter = limiter if limiter is not None else _DEFAULT_LIMITER
    active_limiter.acquire(target_url)

    headers = {
        'User-Agent': f'{branding.PRODUCT_ID}/{branding.PRODUCT_VERSION} (+https://github.com/DavidVoitenko/proxy-workbench)',
        'Accept': 'application/json',
        'Content-Type': 'application/x-www-form-urlencoded; charset=utf-8',
    }
    owns_client = client is None
    http_client = client if client is not None else httpx.Client(
        proxy=proxy_url,
        trust_env=(proxy_url is None),
        follow_redirects=False,
        timeout=httpx.Timeout(timeout + 5.0),
    )
    try:
        try:
            with http_client.stream('POST', target_url, data={'data': query}, headers=headers) as response:
                status = response.status_code
                active_limiter.observe_response(target_url, status, response.headers)
                if status in (429, 503, 504):
                    raise PlacesError(
                        'rate_limited',
                        tr(f'Сервер Overpass API занят или ограничил запросы (HTTP {status}). Повторите позже.',
                           f'Overpass API is busy or rate-limited (HTTP {status}). Try again later.'),
                    )
                if status != 200:
                    raise PlacesError(
                        'http_error',
                        tr(f'Ошибка Overpass API: HTTP {status}.',
                           f'Overpass API returned HTTP {status}.'),
                    )
                body = bytearray()
                for chunk in response.iter_bytes():
                    if len(body) + len(chunk) > limit:
                        raise PlacesError(
                            'response_too_large',
                            tr('Ответ Overpass API превысил допустимый размер. Уменьшите район.',
                               'Overpass API response exceeded the size limit. Reduce the area.'),
                        )
                    body.extend(chunk)
        except PlacesError:
            raise
        except (httpx.HTTPError, OSError):
            raise PlacesError(
                'http_error',
                tr('Не удалось связаться с Overpass API.', 'Failed to contact Overpass API.'),
            ) from None
    finally:
        if owns_client:
            http_client.close()

    try:
        payload = json.loads(body.decode('utf-8'))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise PlacesError('invalid_response', tr('Не удалось разобрать JSON от Overpass API.', 'Failed to parse JSON from Overpass API.')) from None

    places = normalize_elements(payload)
    raw_count = len(payload.get('elements') or ())
    # Out of time or memory the server still answers 200, with what it found so far and a remark.
    unfinished = str(payload.get('remark') or '').startswith('runtime error')
    if unfinished and not places:
        raise PlacesError('http_error', tr('Сервер Overpass API не успел собрать данные. Уменьшите район.',
                                           'Overpass API did not finish in time. Reduce the area.'))
    return {
        'source': OSM_SOURCE,
        'attribution': OSM_ATTRIBUTION,
        'license': OSM_LICENSE,
        'license_url': OSM_LICENSE_URL,
        'bbox': parsed_bbox.as_list(),
        'area_km2': round(area_km2, 4),
        'category': norm_category,
        'count': len(places),
        'truncated': unfinished or raw_count > MAX_ELEMENTS,
        'places': places,
    }


def format_csv(result: dict[str, object]) -> str:
    """Serialize normalized places result as UTF-8 CSV with license columns."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, extrasaction='ignore', lineterminator='\n')
    writer.writeheader()
    places = result.get('places') or ()
    for row in places:
        item = dict(row) if isinstance(row, dict) else {}
        item['source'] = OSM_SOURCE
        item['attribution'] = OSM_ATTRIBUTION
        item['license'] = OSM_LICENSE_TEXT
        writer.writerow(item)
    return buf.getvalue()


def format_json(result: dict[str, object]) -> str:
    """Serialize normalized places result as UTF-8 JSON with license metadata."""
    data = dict(result)
    data.setdefault('source', OSM_SOURCE)
    data.setdefault('attribution', OSM_ATTRIBUTION)
    data.setdefault('license', OSM_LICENSE)
    data.setdefault('license_url', OSM_LICENSE_URL)
    return json.dumps(data, ensure_ascii=False, indent=2) + '\n'


def write_table(result: dict[str, object], path: str | Path, *, fmt: str = 'csv') -> Path:
    """Write CSV or JSON table atomically while refusing symlinks."""
    if fmt not in ('csv', 'json'):
        raise PlacesError('unsafe_output', tr('Поддерживаются только форматы csv и json.', 'Only csv and json formats are supported.'))
    target = Path(path)
    if not str(target):
        raise PlacesError('unsafe_output', tr('Некорректный путь файла.', 'Invalid output path.'))
    parent = target.parent
    try:
        parent_info = parent.lstat()
    except OSError:
        raise PlacesError('unsafe_output', tr('Папка назначения не существует или недоступна.', 'Output directory does not exist or is unavailable.')) from None
    if stat.S_ISLNK(parent_info.st_mode) or not stat.S_ISDIR(parent_info.st_mode):
        raise PlacesError('unsafe_output', tr('Путь назначения не должен проходить через ссылку.', 'Output path must not be a symlink.'))
    if target.is_symlink():
        raise PlacesError('unsafe_output', tr('Файл назначения не должен быть символьной ссылкой.', 'Output file must not be a symlink.'))
    try:
        existing = target.lstat()
    except FileNotFoundError:
        existing = None
    except OSError:
        raise PlacesError('unsafe_output', tr('Не удалось проверить файл назначения.', 'Failed to inspect output path.')) from None
    if existing is not None and not paths.regular_file(existing):
        raise PlacesError('unsafe_output', tr('Путь назначения должен быть обычным файлом.', 'Output path must be a regular file.'))

    content = (format_csv(result) if fmt == 'csv' else format_json(result)).encode('utf-8')
    fd, tmp_name = tempfile.mkstemp(prefix='.places-', suffix='.tmp', dir=parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if target.is_symlink():
            raise PlacesError('unsafe_output', tr('Файл назначения не должен быть символьной ссылкой.', 'Output file must not be a symlink.'))
        os.replace(tmp_path, target)
    except PlacesError:
        with _suppress_os():
            tmp_path.unlink(missing_ok=True)
        raise
    except OSError:
        with _suppress_os():
            tmp_path.unlink(missing_ok=True)
        raise PlacesError('unsafe_output', tr('Не удалось сохранить файл.', 'Failed to write output file.')) from None
    return target


class _suppress_os:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return exc_type is not None and issubclass(exc_type, OSError)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='proxy-workbench places',
        description=tr(
            'Выгружает заведения выбранного района из OpenStreetMap (Overpass API) в таблицу CSV или JSON с указанием источника и лицензии ODbL-1.0.',
            'Export places in a selected area from OpenStreetMap (Overpass API) to CSV or JSON with source attribution and ODbL-1.0 license.',
        ),
        allow_abbrev=False,
    )
    parser.add_argument('--bbox', required=True, help=tr('Границы района: south,west,north,east', 'Area bounding box: south,west,north,east'))
    parser.add_argument('--category', default='all', help=tr('Категория (cafe, shop, all или key=value)', 'Category (cafe, shop, all or key=value)'))
    parser.add_argument('--format', dest='fmt', choices=('csv', 'json'), default='csv', help=tr('Формат вывода: csv или json', 'Output format: csv or json'))
    parser.add_argument('--output', help=tr('Путь к файлу для сохранения таблицы', 'File path to save the exported table'))
    parser.add_argument('--proxy', help=tr('Необязательный локальный прокси', 'Optional local proxy URL'))
    parser.add_argument('--max-area', dest='max_area', type=float, default=DEFAULT_MAX_AREA_KM2, help=tr('Предел площади в км² (до 25)', 'Maximum area in km2 (up to 25)'))
    parser.add_argument('--timeout', type=int, default=DEFAULT_TIMEOUT_S, help=tr('Таймаут запроса в секундах (5..30)', 'Request timeout in seconds (5..30)'))
    parser.add_argument('--endpoint', default=OVERPASS_ENDPOINT, help=tr('Адрес Overpass API', 'Overpass API endpoint URL'))
    parser.add_argument('--dry-run', action='store_true', help=tr('Только проверить границы и показать запрос без выхода в сеть', 'Validate bounds and print query without contacting the network'))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.dry_run:
            parsed_bbox, area_km2 = validate_bbox(args.bbox, max_area_km2=args.max_area)
            category, _ = _resolve_category(args.category)
            timeout = _validate_timeout(args.timeout)
            query = build_overpass_query(parsed_bbox, category, timeout_s=timeout)
            summary = {
                'source': OSM_SOURCE,
                'attribution': OSM_ATTRIBUTION,
                'license': OSM_LICENSE,
                'license_url': OSM_LICENSE_URL,
                'bbox': parsed_bbox.as_list(),
                'area_km2': round(area_km2, 4),
                'max_area_km2': float(args.max_area),
                'category': category,
                'query': query,
            }
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 0
        result = fetch_places(
            args.bbox,
            category=args.category,
            endpoint=args.endpoint,
            proxy=args.proxy,
            max_area_km2=args.max_area,
            timeout_s=args.timeout,
        )
        if result['truncated']:
            print(tr('Это не все места района: список неполный. Уменьшите район.',
                     'These are not all places of the area: the list is incomplete. Reduce the area.'), file=sys.stderr)
        if args.output:
            saved = write_table(result, args.output, fmt=args.fmt)
            print(json.dumps({
                'ok': True,
                'output': str(saved),
                'count': result['count'],
                'truncated': result['truncated'],
                'source': OSM_SOURCE,
                'license': OSM_LICENSE,
            }, ensure_ascii=False))
        else:
            text = format_csv(result) if args.fmt == 'csv' else format_json(result)
            sys.stdout.write(text)
        return 0
    except PlacesError as exc:
        print(json.dumps({'ok': False, 'code': exc.code, 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2 if exc.code in ('invalid_bbox', 'area_too_large', 'invalid_category', 'invalid_endpoint', 'invalid_proxy', 'unsafe_output') else 1


if __name__ == '__main__':
    raise SystemExit(main())
