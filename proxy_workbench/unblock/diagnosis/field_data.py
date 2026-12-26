"""The shared summary of field reports: read it, take a hint from it, build it.

A person's application only reads. The summary is one JSON file for everybody, so
downloading it tells the server nothing about the operator, and it is used only
when its signature or its pinned SHA-256 is right. `suggest` then gives an order in
which to try the ways. It is a hint with a count and a date, never a statement that
a way works here: that takes a check on this very network.

`merge` is for the owner of the project. It joins the reports people sent, publishes
no cell with fewer than five people behind it, and throws away copies and reports that
do not fit. What it cannot do: tell five people from one patient person with five
accounts. Read `Merged.review` before publishing.

Reports lie in the folder as `person/report.txt`, one subfolder with any label for each
person. Files outside subfolders have no known sender, so equal ones count once.

    gh issue list --state all --limit 1000 --search "Field report in:title" --json number,author,body > issues.json
    (umask 077; python -c "import secrets; print(secrets.token_hex(32))" > field.key)     # once, keep it private
    python -m proxy_workbench.unblock.field_data REPORTS docs/field-summary.json --issues issues.json --sign < field.key

The answer names the public half of the key: it belongs into `PUBLISHER`.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import sys

from . import field_report as reports_format
from .field_report import LATENCY, METHODS, NETWORKS, OPERATORS, WHITELIST, Report
from ..nodes.model import UnblockError


SCHEMA = 'proxy-workbench/field-summary/1'
FILE = 'field-summary.json'
#: The same file from the repository and from the project site, in case one is blocked.
URLS = ('https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/HEAD/docs/field-summary.json',
        'https://proxyworkbench.com/field-summary.json')
#: Raw Ed25519 public key of the project owner. Without it only a pinned file is accepted.
PUBLISHER = None

MIN_REPORTS = 5                     # no cell is read below this, or published with fewer people
FEW = 20                            # below this a hint is called weak
WINDOW = 8                          # weeks that one summary covers
OLD = 6                             # weeks after which a hint is called old
MAX_PER_ORIGIN = 4                  # networks one sender can report in a week: two SIM cards, home, work
MAX_BYTES = 4 * 1024 * 1024
MAX_ISSUES_BYTES = 32 * 1024 * 1024
MAX_REPORTS = 100_000
_DOMAIN = b'proxy-workbench/field-summary/v1\0'
_PLACE = ('country', 'operator', 'region', 'network', 'whitelist', 'method')
_COUNTS = ('works', 'unstable', 'fails')


# --- the summary --------------------------------------------------------------------------------

@dataclass(frozen=True)
class Cell:
    """Reports about one way in one place. No operator: the whole country. No region: the whole operator."""

    country: str
    operator: str | None
    region: str | None
    network: str
    whitelist: str
    method: str
    works: int
    unstable: int
    fails: int
    latency: str | None                 # the most frequent class among successes
    first: str
    last: str                           # weeks of the oldest and the newest report
    last_works: str | None                  # week of the newest report that says 'works'

    @property
    def reports(self):
        return self.works + self.unstable + self.fails

    @property
    def place(self):
        return tuple(getattr(self, name) for name in _PLACE)

    def row(self):
        return dict(zip(_PLACE, self.place), works=self.works, unstable=self.unstable, fails=self.fails,
                    latency=self.latency, first=self.first, last=self.last, last_works=self.last_works)


@dataclass(frozen=True)
class Summary:
    date: str | None = None
    cells: tuple[Cell, ...] = field(default=(), repr=False)

    def public(self):
        return dict(date=self.date, cells=len(self.cells))


#: Shipped with the application. Empty until real reports exist: an invented table would
#: send people to ways that nobody has seen working.
BUILTIN = Summary()


def _day(text):
    day = date.fromisoformat(text)
    if day.isoformat() != text:                     # '2026-W52-1' is a date for Python too
        raise ValueError
    return day


def _week(text):
    start = reports_format.monday(text)
    if reports_format.week_of(start) != text:       # '2026-W5' would break the order of texts
        raise ValueError
    return start.date()


def _cell(row, made):
    """One cell out of JSON. Every value is on a closed list, as in a report."""
    if type(row) is not dict or row.keys() != set(Cell.__dataclass_fields__):
        raise ValueError
    cell = Cell(**row)
    texts = (cell.country, cell.network, cell.whitelist, cell.method, cell.first, cell.last)
    optional = (cell.operator, cell.region, cell.latency, cell.last_works)
    if (any(type(value) is not str for value in texts)
            or any(type(value) not in (str, type(None)) for value in optional)):
        raise ValueError
    counts = (cell.works, cell.unstable, cell.fails)
    if any(type(value) is not int or not 0 <= value <= MAX_REPORTS for value in counts):
        raise ValueError
    if (cell.country not in reports_format.COUNTRIES or cell.network not in NETWORKS
            or cell.whitelist not in WHITELIST or cell.method not in METHODS or cell.reports < MIN_REPORTS
            or cell.latency not in (None, *LATENCY)
            or cell.operator is not None and cell.operator not in reports_format.operators(cell.country)
            or cell.region is not None and (cell.operator is None
                                            or cell.region not in reports_format.regions(cell.country))
            or not _week(cell.first) <= _week(cell.last) <= made + timedelta(weeks=1)
            or (cell.last_works is None) != (cell.works == 0)
            or cell.last_works is not None and not _week(cell.first) <= _week(cell.last_works) <= _week(cell.last)):
        raise ValueError
    return cell


def _order(cell):
    return tuple(value or '' for value in cell.place)


def _document(summary):
    return dict(schema=SCHEMA, date=summary.date, cells=[cell.row() for cell in summary.cells])


def _signed_bytes(document):
    return _DOMAIN + json.dumps(document, sort_keys=True, separators=(',', ':')).encode('ascii')


def dump(summary, private_key=None) -> bytes:
    """The file to publish. `private_key` is an `Ed25519PrivateKey`; it is used here and not kept."""
    document = _document(summary)
    if private_key is not None:
        document['signature'] = private_key.sign(_signed_bytes(document)).hex()
    return (json.dumps(document, indent=1) + '\n').encode('ascii')


def _no_repeats(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _verified(document, signature, public_key):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(bytes.fromhex(signature), _signed_bytes(document))
        return True
    except (InvalidSignature, TypeError, ValueError):
        return False


def load(body, *, sha256=None, public_key=None, now=None) -> Summary:
    """A summary out of file bytes. At least one anchor is required, and each given one must hold."""
    public_key = public_key or PUBLISHER
    if sha256 is None and public_key is None:
        raise UnblockError('summary_untrusted')
    if type(body) not in (bytes, bytearray) or len(body) > MAX_BYTES:
        raise UnblockError('summary_invalid')
    if sha256 is not None and hashlib.sha256(body).hexdigest() != str(sha256).lower():
        raise UnblockError('summary_mismatch')
    try:
        document = json.loads(body, object_pairs_hook=_no_repeats)
        signature = document.pop('signature', None)
        if document.keys() != {'schema', 'date', 'cells'}:
            raise ValueError
        if public_key is not None and not _verified(document, signature, public_key):
            raise UnblockError('summary_untrusted')
        if document['schema'] != SCHEMA or type(document['cells']) is not list:
            raise ValueError
        made = _day(document['date'])
        cells = tuple(_cell(row, made) for row in document['cells'])
        if len({cell.place for cell in cells}) != len(cells):
            raise ValueError
    except (AttributeError, KeyError, OverflowError, TypeError, ValueError, RecursionError):
        raise UnblockError('summary_invalid') from None
    if made > reports_format.clock(now).date() + timedelta(days=1):
        raise UnblockError('summary_from_future')
    return Summary(document['date'], cells)


def _write(path, body):
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError:
        raise UnblockError('summary_not_saved') from None
    reports_format.write_private(path, body, 'summary_not_saved')


def _bounded(path, limit):
    with open(path, 'rb') as stream:
        return stream.read(limit + 1)


def read(folder, *, sha256=None, public_key=None, now=None) -> Summary:
    """The copy saved by `refresh`, checked again, or `BUILTIN` when there is none."""
    try:
        body = _bounded(Path(folder) / FILE, MAX_BYTES)
    except FileNotFoundError:
        return BUILTIN
    except OSError:
        raise UnblockError('summary_unavailable') from None
    return load(body, sha256=sha256, public_key=public_key, now=now)


async def refresh(fetch, folder, *, sha256=None, public_key=None, urls=URLS, now=None) -> Summary:
    """Download the summary on command and keep it. `fetch(url)` returns bytes and may be async.

    A signed but older file is refused, so nobody can bring back last month's table. After
    any failure the saved copy stays as it was.
    """
    from ..nodes.public_nodes import download

    anchors = dict(sha256=sha256, public_key=public_key, now=now)
    if sha256 is None and (public_key or PUBLISHER) is None:
        raise UnblockError('summary_untrusted')         # do not even ask: the answer could not be used
    try:
        known = read(folder, **anchors)
    except UnblockError:
        known = BUILTIN
    problem = UnblockError('summary_unavailable')
    for url in urls:
        try:
            body = bytes(await download(fetch, url))
            summary = load(body, **anchors)
            if known.date and summary.date < known.date:
                raise UnblockError('summary_outdated')
        except UnblockError as error:
            # A refused file is worth more to the person than a silent mirror after it.
            problem = error if error.code.startswith('summary_') else problem
            continue
        except Exception:                               # any failure of a custom `fetch`
            continue
        await asyncio.to_thread(_write, Path(folder) / FILE, body)
        return summary
    raise UnblockError(problem.code)


# --- the hint -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Option:
    """What people reported about one way. `scope` is the narrowest place with enough reports.

    `last` is the week of the newest report and `last_works` that of the newest success: when they
    differ, the way may have been blocked in between.
    """

    method: str
    scope: str                          # 'region', 'operator' or 'country'
    works: int
    unstable: int
    fails: int
    latency: str | None
    last: str
    last_works: str | None

    @property
    def reports(self):
        return self.works + self.unstable + self.fails

    @property
    def score(self):
        """Lower bound of the success share (Wilson, 95 %), so 5 of 5 does not beat 90 of 100."""
        total, z = self.reports, 1.96
        share = (self.works + self.unstable / 2) / total
        middle = share + z * z / (2 * total)
        spread = z * math.sqrt((share * (1 - share) + z * z / (4 * total)) / total)
        return round((middle - spread) / (1 + z * z / total), 6)

    def public(self):
        return dict(method=self.method, scope=self.scope, reports=self.reports, works=self.works,
                    unstable=self.unstable, fails=self.fails, latency=self.latency, last=self.last,
                    last_works=self.last_works, few=self.reports < FEW)


@dataclass(frozen=True)
class Suggestion:
    """`options` in the order in which to try them. Empty means that nobody knows yet.

    notes: 'no_data'; 'few_reports' and 'old_data' (its newest success is old) about the first
    option; 'wider_area' when some numbers come from a wider place than asked; 'whitelist_unknown'
    when the caller has not checked it; 'nothing_works' when no way has a single success.
    """

    date: str | None
    options: tuple[Option, ...] = ()
    notes: tuple[str, ...] = ()

    @property
    def methods(self):
        return tuple(item.method for item in self.options)

    def public(self):
        return dict(date=self.date, options=[item.public() for item in self.options], notes=list(self.notes))


def _frequent(counts):
    return min(counts, key=lambda name: (-counts[name], LATENCY.index(name))) if counts else None


def _option(scope, cells):
    # Two cells meet here only when one of them has an unknown whitelist state.
    main = max(cells, key=lambda cell: cell.works + cell.unstable)
    return Option(main.method, scope, *(sum(getattr(cell, name) for cell in cells) for name in _COUNTS),
                  main.latency, max(cell.last for cell in cells),
                  max((cell.last_works for cell in cells if cell.last_works), default=None))


def suggest(operator, region=None, network='mobile', *, whitelist=None, summary=BUILTIN, now=None) -> Suggestion:
    """The order of ways for this network, from the narrowest place that has enough reports.

    While a whitelist is on, only reports made under a whitelist count: ways that work on
    ordinary days are misleading then.
    """
    if type(operator) is not str or operator not in OPERATORS:
        raise UnblockError('invalid_operator')
    country = operator.partition('-')[0]
    if region is not None and region not in reports_format.regions(country):
        raise UnblockError('invalid_region')
    if network not in NETWORKS:
        raise UnblockError('invalid_network')
    if whitelist is not None and type(whitelist) is not bool:
        raise UnblockError('invalid_whitelist')
    states = ('on',) if whitelist else ('off', 'unknown')
    other = operator.endswith('-other')             # a mix of small operators, never counted alone
    places = [('region', operator, region)] if region and not other else []
    places += [] if other else [('operator', operator, None)]
    places.append(('country', None, None))
    options = {}
    for scope, name, part in places:
        found = {}
        for cell in summary.cells:
            if (cell.country, cell.operator, cell.region, cell.network) == (country, name, part, network) \
                    and cell.whitelist in states:
                found.setdefault(cell.method, []).append(cell)
        for method, cells in found.items():
            options.setdefault(method, _option(scope, cells))
    ordered = sorted(options.values(), key=lambda item: (-item.score, -item.works, METHODS.index(item.method)))
    notes = [] if whitelist is not None else ['whitelist_unknown']
    if not ordered:
        return Suggestion(summary.date, (), ('no_data', *notes))
    first, today = ordered[0], reports_format.clock(now)
    if not any(item.works or item.unstable for item in ordered):
        notes.append('nothing_works')
    if first.reports < FEW:
        notes.append('few_reports')
    if today - reports_format.monday(first.last_works or first.last) > timedelta(weeks=OLD + 1):
        notes.append('old_data')
    if other or any(item.scope != places[0][0] for item in ordered):
        notes.append('wider_area')
    return Suggestion(summary.date, tuple(ordered), tuple(notes))


# --- for the owner: joining reports ---------------------------------------------------------------

@dataclass(frozen=True)
class Merged:
    """`skipped` counts reports by reason: invalid, expired, copy, flood, outlier, and repeat: the
    same person reported the same ways again in a later week.

    `review` names what a person should look at before publishing. 'burst': one week holds
    several times more reports about an operator than usual.
    """

    summary: Summary
    used: int
    skipped: dict
    review: tuple[dict, ...] = ()

    def public(self):
        return dict(self.summary.public(), used=self.used, skipped=dict(self.skipped), review=list(self.review))


def cell_status(works: int, unstable: int, fails: int) -> str:
    """Summarize aggregate counts for one operator and method."""
    total = works + unstable + fails
    if total <= 0 or (works == 0 and unstable == 0):
        return 'fails'
    if (works + unstable) * 10 >= total * 7 and works * 2 >= total:
        return 'works'
    return 'unstable'


def from_issues(rows, *, now=None, weeks=None):
    """(text, author) pairs from `gh issue list --json number,author,body`, the oldest issue first.

    The order matters, because a later report of one person corrects the earlier one and `gh`
    lists the newest first. Deleted accounts share one label. No author reaches the summary.
    """
    if not isinstance(rows, (list, tuple)):
        raise UnblockError('issues_invalid')
    if len(rows) > MAX_REPORTS:
        raise UnblockError('too_many_reports')
    if weeks is not None and (type(weeks) is not int or not 1 <= weeks <= 52):
        raise UnblockError('invalid_window')
    moment = reports_format.clock(now) if weeks is not None else None
    oldest = moment - timedelta(weeks=weeks) if moment is not None else None
    selected = []
    try:
        for row in rows:
            if type(row) is not dict or 'number' not in row or 'body' not in row:
                raise ValueError
            number = row['number']
            body = row['body']
            if type(number) is not int or (body is not None and type(body) is not str):
                raise ValueError
            author = row.get('author')
            if author is not None:
                if type(author) is not dict:
                    raise ValueError
                login = author.get('login')
                if login is not None and type(login) is not str:
                    raise ValueError
            labels = row.get('labels')
            if labels is not None:
                if not isinstance(labels, (list, tuple)):
                    raise ValueError
                skip = False
                for label in labels:
                    if type(label) is not dict or type(label.get('name')) is not str:
                        raise ValueError
                    if label['name'] in ('invalid', 'duplicate'):
                        skip = True
                if skip:
                    continue
            if oldest is not None and row.get('createdAt') is not None:
                created_raw = row['createdAt']
                if type(created_raw) is not str:
                    raise ValueError
                created = datetime.fromisoformat(created_raw.replace('Z', '+00:00'))
                if created.tzinfo is None:
                    raise ValueError
                created = created.astimezone(timezone.utc)
                if not oldest <= created <= moment + timedelta(days=1):
                    continue
            selected.append((number, body or '', ((author or {}).get('login') or 'ghost')))
    except (AttributeError, KeyError, OverflowError, TypeError, ValueError):
        raise UnblockError('issues_invalid') from None
    selected.sort(key=lambda item: item[0])
    return [(body, f'github:{login}') for _, body, login in selected]


def _incoming(item, now):
    """(content, origin) of one element of `merge`."""
    content, origin = item if type(item) is tuple and len(item) == 2 else (item, None)
    if isinstance(content, Path):
        try:
            content = _bounded(content, reports_format.MAX_TEXT)
        except OSError:
            raise UnblockError('report_invalid') from None
    if type(content) is Report:
        content = reports_format.text_of(content, now=now)
    return content, origin


def _place(report):
    return report.country, report.operator, report.network, report.whitelist


def _fingerprint(report):
    """What makes two reports the same. Speed and the week are left out: one person may repeat a check."""
    return (*_place(report), report.region, tuple((line.method, line.result) for line in report.lines))


def _distinct(incoming, now, window, skipped):
    """(person, report) pairs, one per person, network and week.

    Without a known sender equal reports come from one person as far as anybody can tell.
    """
    accepted = set(reports_format.weeks(now, back=window - 1))
    named, unnamed, senders = {}, {}, Counter()
    for item in incoming:
        try:
            content, origin = _incoming(item, now)
            report = reports_format.parse(content, now=now)
        except UnblockError:
            skipped['invalid'] += 1
            continue
        if report.week not in accepted:
            skipped['expired'] += 1
        elif origin is None:
            key = _fingerprint(report), report.week
            skipped['copy'] += key in unnamed
            unnamed.setdefault(key, report)
        else:
            sender = str(origin).lower()
            key = (sender, *_place(report), report.week)
            if key in named:
                skipped['copy'] += 1        # the later one is a correction
            elif senders[sender, report.week] >= MAX_PER_ORIGIN:
                skipped['flood'] += 1
                continue
            else:
                senders[sender, report.week] += 1
            named[key] = report
    known = {_fingerprint(report) for report in named.values()}
    extra = [(key[0], report) for key, report in unnamed.items() if key[0] not in known]
    skipped['copy'] += len(unnamed) - len(extra)
    return [*((key[0], report) for key, report in named.items()), *extra]


def _fitting(reports, minimum, skipped):
    """Drop reports claiming that ways work which fail for nearly everybody else that week.

    The usual cause is a check made with a VPN switched on, the bad one is a false table.
    Reports of the opposite kind stay: a new block looks like that on its first day, and
    a wrong "it works" is the more dangerous mistake.
    """
    votes = Counter()
    for _, report in reports:
        for line in report.lines:
            votes[_place(report), report.week, line.method, line.result == 'fails'] += 1
    result = []
    for person, report in reports:
        against = 0
        for line in report.lines:
            key = _place(report), report.week, line.method
            failed, others = votes[*key, True], votes[*key, True] + votes[*key, False] - 1
            against += line.result == 'works' and others >= minimum and failed >= 0.8 * others
        if against >= 2:
            skipped['outlier'] += 1
        else:
            result.append((person, report))
    return result


def _bursts(reports, window):
    counts = Counter((report.operator, report.network, report.week) for _, report in reports)
    result = []
    for (operator, network, week), count in sorted(counts.items()):
        others = [counts[key] for key in counts if key[:2] == (operator, network) and key[2] != week]
        others += [0] * (window - 1 - len(others))
        if count >= FEW and count > 5 * max(1, median(others or [0])):
            result.append(dict(code='burst', operator=operator, network=network, week=week, reports=count))
    return tuple(result)


def _newest(reports):
    """The last word of each person about each way on each network: {(person, place, way): (report, line)}.

    Somebody who writes every week is one person. Counted each time, five weeks of one
    person would become a published cell, and an old "works" would outvote a new block.
    """
    return {(person, _place(report), line.method): (report, line)
            for person, report in sorted(reports, key=lambda pair: pair[1].week) for line in report.lines}


def _count(newest, minimum):
    """Cells of the three levels. The mixed `other` operator exists only inside its country."""
    groups = {}
    for (person, _, method), (report, line) in newest.items():
        scopes = [(None, None)]
        if not report.operator.endswith('-other'):
            scopes.append((report.operator, None))
            if report.region:
                scopes.append((report.operator, report.region))
        for operator, region in scopes:
            key = report.country, operator, region, report.network, report.whitelist, method
            groups.setdefault(key, []).append((person, report.week, line))
    cells = {}
    for key, rows in groups.items():
        if len({person for person, _, _ in rows}) >= minimum:
            results = Counter(line.result for _, _, line in rows)
            speeds = Counter(line.latency for _, _, line in rows if line.latency)
            seen = [week for _, week, _ in rows]
            cells[key] = Cell(*key, *(results[name] for name in _COUNTS), _frequent(speeds), min(seen), max(seen),
                              max((week for _, week, line in rows if line.result == 'works'), default=None))
    return cells


def _hide_remainders(cells, minimum):
    """Subtracting published parts from their total must not reveal a group below the limit."""
    def drop(parent, parts):
        """Leave out the smallest part when the rest would be too small. A part is never below the limit."""
        left = cells[parent].reports - sum(cells[key].reports for key in parts)
        return min(parts, key=lambda key: (cells[key].reports, key)) if parts and 0 < left < minimum else None

    for parent in [key for key in cells if key[1] is None]:
        gone = drop(parent, [key for key in cells if key[1] and key[2] is None
                             and (key[0], key[3:]) == (parent[0], parent[3:])])
        if gone:
            cells = {key: cell for key, cell in cells.items() if (key[1], key[3:]) != (gone[1], gone[3:])}
    for parent in [key for key in cells if key[1] and key[2] is None]:
        gone = drop(parent, [key for key in cells if key[2] and (key[1], key[3:]) == (parent[1], parent[3:])])
        if gone:
            del cells[gone]
    return cells


def merge(reports, *, now=None, minimum=MIN_REPORTS, weeks=WINDOW) -> Merged:
    """Join reports into a summary.

    Each item is a `Report`, its text or bytes, a `Path`, or a pair of one of these and the
    sender ('github:name' or any label). A sender counts once per network, with the newest
    week. Reports without a sender count once when they are equal, so name the people you
    know to be different.
    """
    if type(minimum) is not int or minimum < MIN_REPORTS:
        raise UnblockError('threshold_too_low')
    if type(weeks) is not int or not 1 <= weeks <= 52:
        raise UnblockError('invalid_window')
    skipped = Counter()
    distinct = _distinct(reports, now, weeks, skipped)
    if len(distinct) > MAX_REPORTS:
        raise UnblockError('too_many_reports')
    fitting = _fitting(distinct, minimum, skipped)
    newest = _newest(fitting)
    used = len({id(report) for report, _ in newest.values()})
    skipped['repeat'] = len(fitting) - used
    cells = _hide_remainders(_count(newest, minimum), minimum)
    summary = Summary(reports_format.clock(now).date().isoformat(), tuple(sorted(cells.values(), key=_order)))
    return Merged(summary, used, {name: count for name, count in skipped.items() if count},
                  _bursts(distinct, weeks))


def _key_from_stdin():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    if sys.stdin is None or sys.stdin.isatty():
        raise UnblockError('private_key_stdin_required')        # a typed key would stay on the screen
    try:
        key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(sys.stdin.read(67).strip()))
    except ValueError:
        raise UnblockError('invalid_private_key') from None
    if PUBLISHER is not None and key.public_key().public_bytes_raw() != PUBLISHER:
        raise UnblockError('invalid_private_key')       # every application would refuse the file
    return key


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m proxy_workbench.unblock.field_data',
                                     description='Join field reports into one summary file. Publishes nothing.')
    parser.add_argument('folder', type=Path, help='folder with person/*.txt reports, or *.txt of unknown people')
    parser.add_argument('output', type=Path, help='the summary to write')
    parser.add_argument('--issues', type=Path, help='output of: gh issue list --state all --limit 1000 '
                                                    '--search "Field report in:title" --json number,author,body')
    parser.add_argument('--weeks', type=int, default=WINDOW)
    parser.add_argument('--sign', action='store_true', help='read the hex Ed25519 private key from standard input')
    args = parser.parse_args(argv)
    try:
        if not args.folder.is_dir():
            raise UnblockError('folder_missing')
        items = [*sorted(args.folder.glob('*.txt')),
                 *((path, f'folder:{path.parent.name}') for path in sorted(args.folder.glob('*/*.txt')))]
        if args.issues:
            try:
                raw = _bounded(args.issues, MAX_ISSUES_BYTES)
                if len(raw) > MAX_ISSUES_BYTES:
                    raise ValueError
                rows = json.loads(raw.decode('utf-8'))
            except (OSError, RecursionError, UnicodeDecodeError, ValueError):
                raise UnblockError('issues_invalid') from None
            items += from_issues(rows)
        if not items:
            raise UnblockError('nothing_to_merge')
        key = _key_from_stdin() if args.sign else None
        merged = merge(items, weeks=args.weeks)
        body = dump(merged.summary, key)
        _write(args.output, body)
    except UnblockError as error:
        print(json.dumps(dict(ok=False, code=error.code)))
        return 1
    print(json.dumps(dict(ok=True, **merged.public(), sha256=hashlib.sha256(body).hexdigest(), signed=args.sign,
                          public_key=key and key.public_key().public_bytes_raw().hex()), indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
