"""JSON sidecars, measurement decoding and result identities."""
from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import math
import threading
from contextlib import suppress
from pathlib import Path

from proxy_workbench.base.held import patiently
from proxy_workbench.proxies.checks import engine as core


def dataclass_as_dict(value):
    """Any frozen dataclass of another module, as the JSON a page can read."""
    if value is None:
        return None
    for name in ('as_dict', 'to_dict'):
        method = getattr(value, name, None)
        if callable(method):
            with suppress(TypeError):
                return method()
    if dataclasses.is_dataclass(value):
        return dataclasses.asdict(value)
    return {key: item for key, item in vars(value).items() if not key.startswith('_')}


def read_json(path, fallback):
    """The document, or `fallback` when the file is missing, damaged or holds another kind of value."""
    try:
        found = json.loads(patiently(lambda: path.read_text(encoding='utf-8')))
    except (OSError, ValueError, RecursionError):
        return fallback
    return found if type(found) is type(fallback) else fallback


class Sidecar:
    """One small JSON document the interface owns: tags, views, undo history.

    These are user documents, not worker state, so they never join the runtime
    files of the scanner and are never rewritten by a check.
    """

    def __init__(self, path, fallback=None):
        self.path = Path(path)
        self.fallback = {} if fallback is None else fallback
        self.lock = threading.RLock()

    def read(self):
        with self.lock:
            return read_json(self.path, copy.deepcopy(self.fallback))

    def write(self, payload):
        with self.lock:
            core.atomic(self.path, json.dumps(payload, ensure_ascii=False))
        return payload


def digest_of(*parts):
    """Stable identity of a result scope, used to refuse a stale selection."""
    raw = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:20]


def _measurement_float(text):
    # A valid JSON exponent can exceed the range of a double. As with other
    # missing metrics, keep the measurement and leave this field unavailable.
    number = float(text)
    return number if math.isfinite(number) else None


def _measurement_int(text):
    # A browser cannot represent a number beyond the finite double range.
    # Limit the conversion even when Python's decimal digit limit is disabled.
    if len(text) > 308 and (len(text.lstrip('-')) > 309 or not math.isfinite(float(text))):
        return None
    return int(text)


def _invalid_constant(text):
    # NaN and Infinity are not JSON. Match SQLite even on Python-only reads.
    raise ValueError('Invalid numeric constant in measurement')


_MEASUREMENT_JSON = json.JSONDecoder(parse_float=_measurement_float, parse_int=_measurement_int,
                                    parse_constant=_invalid_constant)


def _decode_measurement(raw):
    return _MEASUREMENT_JSON.decode(raw.decode('utf-8') if isinstance(raw, bytes) else raw)
