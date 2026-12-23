"""Export a minimal health summary of the active publication for home dashboards.

Offline and optional. It reads ``exports/current.json`` and the matching
generation through :class:`proxy_workbench.gateway.rotation.pool_alerts.Publication`, which
verifies the pointer, status, file sizes and checksums and counts unexpired
rows. Nothing is probed again and no network connection is made.

Integration interface
---------------------
``summary(data_dir, *, minimum=1, max_age=86400, now=None, publication=None)``
    Return the summary dict (``SUMMARY_KEYS``). Never raises for publication
    problems: they become ``state`` ``unpublished`` or ``corrupt``.
``render_json(summary)``, ``render_prometheus(summary)``, ``render_shields(summary, label=...)``
    Return the text of one output document (UTF-8, newline-terminated).
``write_outputs(out_dir, summary, *, label=...)``
    Atomically replace the three files named in ``OUTPUT_FILES``.

States: ``healthy``, ``stale``, ``corrupt``, ``unpublished``. Outputs contain
only states, counts, thresholds and Unix timestamps. They never contain
addresses, URLs, countries, devices, names, paths or error details.

The live gateway's authenticated ``/metrics`` (``proxy_workbench_gateway_*``)
covers traffic. This module covers the published list on disk and uses the
separate prefix ``proxy_workbench_publication_``. It opens no listener.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import time

from proxy_workbench.proxies.export import events
from .rotation import pool_alerts as alerts


SCHEMA_VERSION = 1
HEALTHY, STALE, CORRUPT, UNPUBLISHED = 'healthy', 'stale', 'corrupt', 'unpublished'
STATES = (HEALTHY, STALE, CORRUPT, UNPUBLISHED)
SUMMARY_KEYS = ('schema', 'state', 'available', 'minimum', 'published_at', 'age_seconds',
                'max_age_seconds', 'generated_at')
DEFAULT_MAX_AGE = 86400
# A publication stamped further in the future cannot vouch for its freshness.
CLOCK_SKEW = 300
OUTPUT_FILES = {'json': 'home-metrics.json',
                'prometheus': 'proxy_workbench_publication.prom',
                'shields': 'shields-endpoint.json'}
PREFIX = 'proxy_workbench_publication_'
SHIELDS_CACHE_SECONDS = 300
_COLORS = {HEALTHY: 'brightgreen', STALE: 'orange', CORRUPT: 'red', UNPUBLISHED: 'lightgrey'}
_LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9 ._-]{0,31}')


class _Reader(alerts.Publication):
    """Remember the pointer whose generation was just verified."""

    pointer = None

    def _deadlines(self, pointer):
        result = super()._deadlines(pointer)
        self.pointer = pointer
        return result


def _stamp(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 < value < 8.64e12


def summary(data_dir, *, minimum=1, max_age=DEFAULT_MAX_AGE, now=None, publication=None):
    """Read the active publication once and classify it. Fails closed."""
    now = time.time() if now is None else now
    result = dict(schema=SCHEMA_VERSION, state=CORRUPT, available=None, minimum=minimum,
                  published_at=None, age_seconds=None, max_age_seconds=max_age, generated_at=int(now))
    reader = publication or _Reader(Path(data_dir) / 'exports')
    reader.pointer = None
    try:
        if not Path(data_dir).is_dir():
            return dict(result, state=UNPUBLISHED)
        state, available = reader.check(now)
    except Exception:  # noqa: BLE001 - any failure of the check must not look healthy.
        return result
    if state == alerts.UNAVAILABLE:
        return dict(result, state=UNPUBLISHED)
    published = (reader.pointer or {}).get('published_at')
    if state == alerts.CORRUPT or reader.pointer is None or not _stamp(published) or available is None:
        return result
    age = now - published
    result.update(available=available, published_at=int(published),
                  age_seconds=None if age < -CLOCK_SKEW else max(0, int(age)))
    # Round only the displayed age. The threshold applies to elapsed time.
    fresh = -CLOCK_SKEW <= age <= max_age
    result['state'] = HEALTHY if fresh and available >= minimum else STALE
    return result


def render_json(data):
    return json.dumps({key: data[key] for key in SUMMARY_KEYS}, sort_keys=True) + '\n'


def render_prometheus(data):
    """Prometheus text format 0.0.4 for the node_exporter textfile collector."""
    lines = []

    def metric(name, help_text, samples):
        lines.extend((f'# HELP {PREFIX}{name} {help_text}', f'# TYPE {PREFIX}{name} gauge'))
        lines.extend(f'{PREFIX}{name}{labels} {value}' for labels, value in samples)

    metric('state', 'Health of the active publication, 1 for the current state.',
           [(f'{{state="{state}"}}', int(state == data['state'])) for state in STATES])
    metric('generated_timestamp_seconds', 'When this summary was written.', [('', data['generated_at'])])
    # Unknown values are omitted rather than reported as zero or NaN.
    if data['available'] is not None:
        metric('available', 'Unexpired addresses in the active publication.', [('', data['available'])])
    if data['published_at'] is not None:
        metric('published_timestamp_seconds', 'When the active publication was written.',
               [('', data['published_at'])])
    if data['age_seconds'] is not None:
        metric('age_seconds', 'Age of the active publication when this summary was written.',
               [('', data['age_seconds'])])
    return '\n'.join(lines) + '\n'


def _age(seconds):
    if seconds < 60:
        return 'just now'
    for unit, size in (('d', 86400), ('h', 3600), ('min', 60)):
        if seconds >= size:
            return f'{seconds // size} {unit} ago'


def render_shields(data, *, label='proxies'):
    """A shields.io endpoint document. Its age text is fixed when written."""
    state = data['state']
    if state == UNPUBLISHED:
        message = 'not published'
    elif state == CORRUPT:
        message = 'check failed'
    else:
        age = data['age_seconds']
        message = f"{data['available']} working · " + ('stale' if age is None else _age(age))
        if state == STALE and age is not None:
            message += ' · stale'
    body = dict(schemaVersion=1, label=label, message=message, color=_COLORS[state],
                cacheSeconds=SHIELDS_CACHE_SECONDS)
    if state in (CORRUPT, UNPUBLISHED):
        body['isError'] = True
    return json.dumps(body, sort_keys=True) + '\n'


def render_all(data, *, label='proxies'):
    return {'json': render_json(data), 'prometheus': render_prometheus(data),
            'shields': render_shields(data, label=label)}


def write_outputs(out_dir, data, *, label='proxies'):
    """Stage every file first, then replace each one atomically."""
    out_dir = Path(out_dir)
    staged = []
    try:
        for kind, text in render_all(data, label=label).items():
            # The temporary name never ends in .prom, so the collector skips it.
            handle, temporary = tempfile.mkstemp(prefix='.home-metrics-', suffix='.tmp', dir=out_dir)
            staged.append((temporary, out_dir / OUTPUT_FILES[kind]))
            with os.fdopen(handle, 'wb') as stream:
                stream.write(text.encode('utf-8'))
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temporary, 0o644)
        while staged:
            temporary, target = staged[0]
            os.replace(temporary, target)
            staged.pop(0)
    finally:
        for temporary, _ in staged:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _within(path, parent):
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _check_out_dir(out_dir, data_dir):
    """Return the dedicated output folder, creating one level if needed."""
    if out_dir.is_symlink():
        raise ValueError
    if not out_dir.exists():
        out_dir.mkdir(mode=0o755)
    if not out_dir.is_dir():
        raise ValueError
    real, data = out_dir.resolve(), data_dir.resolve()
    # Keep the summary out of the data folder and away from published files.
    if real == data or _within(real, data / 'exports') or _within(data, real):
        raise ValueError
    return out_dir


def _log(result, **fields):
    print(json.dumps(dict(result=result, **fields)), flush=True)


def _positive(low):
    def parse(value):
        number = int(value)
        if number < low:
            raise ValueError
        return number
    return parse


def _label(value):
    if not _LABEL.fullmatch(value):
        raise ValueError
    return value


def main(argv=None):
    parser = events._Parser(prog='python -m proxy_workbench.home_metrics', description=__doc__.split('\n\n')[0],
                            allow_abbrev=False)
    parser.add_argument('--data', type=Path, required=True, help='existing Workbench data directory')
    parser.add_argument('--min', type=_positive(1), default=1, dest='minimum',
                        help='healthy needs at least this many unexpired addresses (default 1)')
    parser.add_argument('--max-age', type=_positive(60), default=DEFAULT_MAX_AGE,
                        help=f'healthy needs a publication at most this many seconds old (default {DEFAULT_MAX_AGE})')
    parser.add_argument('--label', type=_label, default='proxies', help='badge label (default proxies)')
    output = parser.add_mutually_exclusive_group()
    # Apply the default after parsing so an explicit --format json always
    # conflicts with --write, even on Python 3.11.
    output.add_argument('--format', choices=tuple(OUTPUT_FILES),
                        help='print one document to stdout (default json)')
    output.add_argument('--write', type=Path, metavar='DIR',
                        help='atomically replace all three files in this dedicated folder')
    args = parser.parse_args(argv)
    try:
        data = summary(args.data, minimum=args.minimum, max_age=args.max_age)
        missing = not args.data.is_dir()
        if args.write is None:
            sys.stdout.write(render_all(data, label=args.label)[args.format or 'json'])
            sys.stdout.flush()
        else:
            try:
                out_dir = _check_out_dir(args.write, args.data)
            except (OSError, ValueError):
                _log('invalid_output')
                return 2
            try:
                write_outputs(out_dir, data, label=args.label)
            except OSError:
                _log('write_failed')
                return 1
            _log('written', state=data['state'], available=data['available'])
            if missing:
                _log('local_state_error')
        # A missing data folder is a setup error, reported after the
        # outputs were overwritten with the non-green ``unpublished`` state.
        return 2 if missing else 0
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())
