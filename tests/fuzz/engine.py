"""A small fuzzer from the standard library: it changes good examples and keeps the changes that reach new lines.

The same seed gives the same inputs, so a failure can be repeated. A finding is an exception that the reader does not
promise, a broken promise about the result, or an input that takes too long. It is shortened before it is shown.
"""
from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
import base64
import itertools
import json
import os
from pathlib import Path
import random
import re
import sys
import threading
import time
import traceback
from urllib.parse import quote

PACKAGE = str(Path(__file__).resolve().parents[2] / 'proxy_workbench') + os.sep
LARGEST = 1 << 16                       # Larger inputs are only made by the targets themselves.
STUCK = 60                              # Seconds in one input after which the process gives up and shows it.
HUNGRY = 1536                           # MiB. A small input must never need so much memory.
TEXTS = ('', ' ', '0', '-1', '1', '255', '65535', '65536', '9' * 30, '1e999', '-0', '0x7f', '1.5', 'NaN', 'null', 'true', '\0',
         '\x7f', '\n', '\r', '\t', '\u2028', '\ufeff', '\u202e', '\ud800', '²', '٣', 'é', '😀', '%', '%00', '%zz', '%25', '%ff', '%0a',
         '..', '../', '\\', '/', '//', '?', '#', '&', '=', ':', '::', '@', ',', ';', '|', '"', "'", '`', '$', '<', '>', '{', '}', '[', ']',
         '(', ')', '- ', ': ', '&a', '*a', '!!', '<<', '{{', '127.0.0.1', '127.1', '0.0.0.0', '[::1]', '::', 'fe80::1%lo0', '::ffff:7f00:1',
         '1.2.3.4', 'localhost', 'xn--', 'a' * 64, 'a.' * 130, '[' * 2000, '{"a":' * 1500, 'A' * 3000)
VALUES = (None, True, False, 0, -1, 1, 65536, 2 ** 64, 10 ** 400, 1.5, float('inf'), float('nan'), '', '0', 'a', '\ud800', '\0', 'x' * 5000,
          [], {}, [None], [[]], [{}], {'a': None}, {'': ''}, ['a'] * 300, [1, 'a', {}])


@dataclass(frozen=True)
class Target:
    """One reader. `call` gets an input of the type of its seeds and may raise only `allowed`."""

    name: str
    call: Callable
    seeds: tuple
    allowed: tuple = ()
    words: tuple = ()
    seconds: float = 1.0                # Of one input up to `LARGEST`.


@dataclass
class Finding:
    target: str
    what: str
    place: str
    data: object = field(repr=False)
    trace: str = field(default='', repr=False)

    def __str__(self):
        shown = ascii(self.data)
        return f'{self.target}: {self.what} at {self.place}\n    {shown[:600]}{"…" if len(shown) > 600 else ""}'


# Changes ----------------------------------------------------------------------

def _value(rng, value, depth=0):
    """One change somewhere inside of a JSON value."""
    if type(value) in (dict, list) and value and rng.random() < .85 and depth < 40:
        copy = dict(value) if type(value) is dict else list(value)
        key = rng.choice(list(copy) if type(copy) is dict else range(len(copy)))
        deed = rng.random()
        if deed < .1:
            del copy[key]
        elif deed < .2 and type(copy) is dict:
            copy[rng.choice(('', 'a', str(key).upper(), str(key) + '-', *map(str, copy)))] = copy[key]
        elif deed < .25 and type(copy) is list:
            copy *= rng.choice((2, 50))
        else:
            copy[key] = _value(rng, copy[key], depth + 1)
        return copy
    if type(value) is str and rng.random() < .5:
        return _text(rng, value, ())
    return rng.choice(VALUES)


def _text(rng, text, words):
    """Up to four changes of a text or of bytes."""
    raw = isinstance(text, bytes)
    for _ in range(rng.choice((1, 1, 1, 2, 4))):
        at = rng.randint(0, len(text))
        end = min(len(text), at + rng.choice((0, 1, 1, 2, 4, 16, 200)))
        deed = rng.randrange(8)
        if deed == 0:
            new = text[:0]                                              # Left out.
        elif deed == 1:
            new = text[at:end] * rng.choice((2, 3, 100))                # Repeated.
        elif deed == 2 and raw:
            new = rng.randbytes(end - at or 1)
        elif deed == 3 and raw and at < len(text):
            new, end = bytes([text[at] ^ 1 << rng.randrange(8)]), at + 1
        elif deed == 4 and raw:
            new, end = rng.choice((0, 1, 0x7f, 0xff, 0xffff, 0xffffffff, len(text))).to_bytes(8)[-rng.choice((1, 2, 4, 8)):], at
        elif deed == 5:
            other = rng.randint(0, len(text))                           # Copied from another place.
            new = text[other:other + rng.choice((1, 8, 64))]
        elif deed == 6 and at < len(text):
            return text[:at]                                            # Cut off, as by a lost connection.
        else:
            new = rng.choice(words or TEXTS) if rng.random() < .5 else rng.choice(TEXTS)
            if raw and isinstance(new, str):
                new = new.encode('utf-8', 'surrogatepass')
        text = text[:at] + new + text[end:]
    return text


def _query(rng, text):
    """Another value, name or order of one `name=value`."""
    head, mark, query = text.partition('?')
    query, sharp, tail = query.partition('#')
    rows = query.split('&')
    at = rng.randrange(len(rows))
    name, _, value = rows[at].partition('=')
    new = rng.choice(TEXTS).encode('utf-8', 'surrogatepass')
    rows[at] = rng.choice((f'{name}={quote(new)}', name, f'{quote(new)}={value}', f'{rows[at]}&{name}={quote(new)}'))
    return head + mark + '&'.join(rows) + sharp + tail


def change(rng, data, others, words):
    """Another input made of this one."""
    luck = rng.random()
    text = data if isinstance(data, str) else None
    if luck < .1 and others:
        other = rng.choice(others)
        if type(other) is type(data):
            return data[:rng.randint(0, len(data))] + other[rng.randint(0, len(other)):]
    if luck < .6:
        start = data[:64].lstrip()
        if start[:1] in (('{', '[') if text is not None else (b'{', b'[')):
            try:
                made = json.dumps(_value(rng, json.loads(data)), ensure_ascii=rng.random() < .8)
                return made if text is not None else made.encode('utf-8', 'surrogatepass')
            except (ValueError, RecursionError):
                pass
        if text is not None and '?' in text and '=' in text:
            return _query(rng, text)
    if .6 <= luck < .7 and text is not None and '://' in text:
        # Some links are one base64 text. Change what is inside.
        scheme, _, body = text.partition('://')
        try:
            inside = base64.b64decode(body + '=' * (-len(body) % 4), validate=True).decode()
            return scheme + '://' + base64.b64encode(change(rng, inside, (), words).encode('utf-8', 'surrogatepass')).decode()
        except ValueError:
            pass
    return _text(rng, data, words)


#: Python gives up on such a text with a RecursionError, which no `except ValueError` catches. Newer versions go deeper, and
#: some readers take only short texts.
DEEP = ('[' * 250_000, '[' * 60_000, '{"a":' * 20_000)
MARK = '"\ue000mark\ue000"'


def _leaves(value, limit=25):
    """The JSON of this value with one of its values marked, for each of them."""
    places = []

    def walk(node):
        for key in (list(node) if isinstance(node, dict) else range(len(node)) if isinstance(node, list) else ()):
            places.append((node, key))
            walk(node[key])
    walk(value)
    for node, key in places[:limit]:
        kept, node[key] = node[key], MARK[1:-1]
        yield json.dumps(value, ensure_ascii=False)
        node[key] = kept


def deep(data):
    """A nesting without end instead of the whole input, of each value in it, and behind each sign that begins a value."""
    text = data if isinstance(data, str) else data.decode('latin-1')
    yield from (nest if isinstance(data, str) else nest.encode() for nest in DEEP)
    frames = []
    with suppress(ValueError, RecursionError):
        frames += _leaves(json.loads(text))
    scheme, mark, body = text.partition('://')
    with suppress(ValueError):
        inside = base64.b64decode((body if mark else text).strip() + '=' * (-len((body if mark else text).strip()) % 4), validate=True).decode()
        for frame in (MARK, *(_leaves(json.loads(inside)) if inside.startswith('{') else ())):
            for nest in DEEP:
                made = scheme * bool(mark) + mark + base64.b64encode(frame.replace(MARK, nest).encode()).decode()
                yield made if isinstance(data, str) else made.encode('latin-1')
    frames += [text[:found.end()] + MARK + text[found.end():] for found in itertools.islice(re.finditer(r'[=:,\n] *', text), 10)]
    for frame in frames:
        for nest in DEEP:
            made = frame.replace(MARK, nest)
            yield made if isinstance(data, str) else made.encode('utf-8', 'surrogatepass')


# Running ----------------------------------------------------------------------

class NewLines:
    """Whether the last call reached a line of the program for the first time. Needs Python 3.12, otherwise never."""

    def __enter__(self):
        self.seen = 0
        self.on = hasattr(sys, 'monitoring') and sys.monitoring.get_tool(4) is None
        if self.on:
            tool = sys.monitoring
            tool.use_tool_id(4, 'pwb-fuzz')
            tool.register_callback(4, tool.events.LINE, self._line)
            tool.set_events(4, tool.events.LINE)
            tool.restart_events()
        return self

    def _line(self, code, _number):
        self.seen += code.co_filename.startswith(PACKAGE)
        return sys.monitoring.DISABLE

    def __exit__(self, *_):
        if self.on:
            sys.monitoring.free_tool_id(4)


def peak():
    """The most memory of this process so far in MiB, or 0 where Python cannot tell."""
    try:
        import resource
    except ImportError:
        return 0
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss >> (20 if sys.platform == 'darwin' else 10)


class Watch(threading.Thread):
    """An endless loop or an endless list in a reader cannot be stopped. Show its input and end the process."""

    def __init__(self, target):
        super().__init__(daemon=True)
        self.target, self.now, self.stop = target, None, threading.Event()

    def run(self):
        while not self.stop.wait(.5):
            now = self.now
            slow = now is not None and time.monotonic() - now[0] > STUCK
            if slow or now is not None and peak() > HUNGRY:
                what = f'no end after {STUCK} seconds' if slow else f'more than {HUNGRY} MiB of memory'
                print(Finding(self.target, what, '?', now[1]), file=sys.stderr, flush=True)
                os._exit(70)


def problem(target, data):
    """The finding of one input, or None."""
    began = time.perf_counter()
    try:
        target.call(data)
    except target.allowed:
        pass
    except Exception as exc:                # noqa: BLE001 - every other exception is what we look for.
        frames = [row for row in traceback.extract_tb(exc.__traceback__) if row.filename.startswith(PACKAGE)]
        place = f'{frames[-1].filename.removeprefix(PACKAGE)}:{frames[-1].lineno}' if frames else 'the promise of the reader'
        return Finding(target.name, f'{type(exc).__name__}: {ascii(str(exc))[:200]}', place, data,
                       ''.join(traceback.format_exception(exc)[-6:]))
    took = time.perf_counter() - began
    if took > target.seconds and min(took, *(_took(target, data) for _ in range(2))) > target.seconds:
        return Finding(target.name, f'takes {took:.1f} seconds for {len(data)} characters', 'time', data)
    return None


def _took(target, data):
    began = time.perf_counter()
    try:
        target.call(data)
    except Exception:                       # noqa: BLE001
        pass
    return time.perf_counter() - began


def shorten(target, finding, seconds=3):
    """A shorter input with the same finding."""
    end, data, size = time.monotonic() + seconds, finding.data, max(1, len(finding.data) // 2)
    while time.monotonic() < end:
        at, less = 0, False
        while at < len(data) and time.monotonic() < end:
            shorter = data[:at] + data[at + size:]
            found = problem(target, shorter)
            if found and found.place == finding.place and found.what.partition(':')[0] == finding.what.partition(':')[0]:
                data, finding, less = shorter, found, True
            else:
                at += size
        if size == 1 and not less:
            break
        size = max(1, size // 2)
    return finding


def fuzz(target, seconds, seed=0, most=5, least=0):
    """Findings with different places, and how many inputs were tried: at least so many, however busy the machine is."""
    rng, found, tried = random.Random(f'{seed} {target.name}'), {}, 0
    watch = Watch(target.name)
    watch.start()

    def look(data, how=problem, *more):
        watch.now = (time.monotonic(), data)
        result = how(target, *more or (data,))
        watch.now = None
        return result
    try:
        with NewLines() as lines:
            for data in target.seeds:
                look(data)
            end = time.monotonic() + seconds / 2            # Time for the whole inputs in a short run, for all of them in a long one.
            for data in itertools.chain.from_iterable(map(deep, target.seeds)):
                if time.monotonic() > end:
                    break
                if finding := look(data):
                    found.setdefault((finding.place, finding.what.partition(':')[0]), finding)
            corpus, end = list(target.seeds), time.monotonic() + seconds
            while (time.monotonic() < end or tried < least) and len(found) < most:
                # New examples are tried more often than old ones.
                data = change(rng, corpus[-1 - int(len(corpus) * rng.random() ** 2)], corpus, target.words)
                if len(data) > LARGEST:
                    data = data[:LARGEST]
                before = lines.seen
                finding = look(data)
                tried += 1
                if finding and (key := (finding.place, finding.what.partition(':')[0])) not in found:
                    found[key] = look(data, shorten, finding)
                elif lines.seen > before and finding is None:
                    corpus.append(data)
    finally:
        watch.stop.set()
    return list(found.values()), tried
