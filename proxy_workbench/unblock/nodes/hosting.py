"""Whose network a server stands in, and which of them pass here.

A filter often closes a whole hosting company at once, or cuts every connection to it after the first kilobytes. Then
nine servers of a kind are silent for one reason, and the tenth, at a small company, works. Our own list writes the
number of the network behind the title of each server, ` · AS24940`. Other lists do not, and their servers keep the
order that they had.

Public servers die by themselves too, and on a bad evening all of them are silent. So a company is judged only against
the other servers of the same look: how many of its servers answered, and how many would have if it were like the rest.
Old looks count less every day. All of this is an order and nothing more, no server is ever left out.

The same rules are in native/android-vpn/src/search/Hosting.java, and tests/fixtures/hosting_memory.json is read by the
tests of both. Only `front` is for the computer alone: the phone tells a cut server from a whole one within the same wave.
"""
from __future__ import annotations

import re


OPENED, SILENT, FROZEN = 'opened', 'silent', 'frozen'
#: After so many seconds an old look counts half, and after `AGE` nothing.
HALF, AGE = 4 * 86400, 14 * 86400
#: A connection that stops halfway is the work of a filter. A silent server may simply be dead.
_WEIGHT = {OPENED: 1, SILENT: 1, FROZEN: 2}
#: So many servers of other companies have to be in the same look before anything is compared. Silence needs them: it has many
#: reasons. So many cut connections of one company are the work of a filter as soon as a page has opened through another one.
OTHERS, CUTS = 4, 3
#: How far a company can move forward or back.
LEAST, MOST = .25, 2.0
MOST_COMPANIES = 40
#: No company is known better than by so many servers, or one long search would still count when it is long out of date.
FULL = 12
#: From here on a company counts as one that passes, and up to here as a closed one. See `front`.
PASSES, CLOSED = 1.5, .5
_NUMBER = re.compile(r'\s*·\s*AS(\d{1,10})(?=\s*(?:\(\d+\))?$)', re.ASCII)


def number(title):
    """The number of the network behind a title of our own list, or None."""
    found = _NUMBER.search(title)
    return int(found[1]) if found and 0 < int(found[1]) < 1 << 32 else None


def shown(title):
    """The title as a person reads it."""
    return _NUMBER.sub('', title)


def titled(title, network):
    """The title with the number of the network, which `number` reads."""
    return f'{title} · AS{network}' if network else title


def clean(value, now):
    """{number: [opened, expected, time]} from a saved file. What is damaged, old or from the future is left out."""
    found = {}
    for name, row in value.items() if type(value) is dict else ():
        if (type(name) is str and name.isascii() and name.isdecimal() and 0 < int(name) < 1 << 32
                and type(row) is list and len(row) == 3
                and all(type(item) in (int, float) and 0 <= item < 1e12 for item in row) and now - AGE < row[2] <= now + 86400):
            found[int(name)] = list(row)
    return found


def _faded(row, now):
    share = .5 ** (max(0, now - row[2]) / HALF)
    return row[0] * share, row[1] * share


def learn(known, rows, now):
    """`known` after one look. `rows` are (number or None, outcome) of the servers that were really asked."""
    seen, opened, asked = {}, 0, 0
    for network, outcome in rows:
        good, weight = outcome == OPENED, _WEIGHT[outcome]
        opened, asked = opened + good, asked + weight
        if network is not None:
            row = seen.setdefault(network, [0, 0, 0])
            row[0] += good
            row[1] += weight
            row[2] += outcome == FROZEN
    found = dict(known)
    for network, (good, weight, cuts) in seen.items():
        others, all_others = opened - good, asked - weight
        # Nobody to compare with, or nothing passed at all.
        if not opened or all_others < OTHERS and not (cuts >= CUTS and others):
            continue
        before = _faded(known[network], now) if network in known else (0, 0)
        good, expected = before[0] + good, before[1] + weight * others / all_others
        share = min(1, FULL / max(good, expected, FULL))
        found[network] = [round(good * share, 3), round(expected * share, 3), int(now)]
    keep = sorted(found, key=lambda network: (-sum(_faded(found[network], now)), network))[:MOST_COMPANIES]
    return {network: found[network] for network in keep}


def worth(known, network, now):
    """How much more often a server of this company answers here than the others do. 1 when nobody knows."""
    if network not in known:
        return 1.0
    good, expected = _faded(known[network], now)
    return min(MOST, max(LEAST, (good + 1) / (expected + 1)))


def order(items, network_of, known, now):
    """The same items: those of a company that passes here move forward, those of a closed one back."""
    items = list(items)
    if not known:
        return items
    ranked = [((place + 1) / worth(known, network_of(item), now) ** 2, place) for place, item in enumerate(items)]
    return [items[place] for _, place in sorted(ranked)]


def front(items, network_of, known, now, some):
    """The same items for the first wave of a search, which ends at the first answers.

    The servers of a company that cuts connections answer as quickly as the others, so a few of them in the first wave are
    enough to fill it. `some` servers of the companies that pass here begin, and those of the closed ones come after everybody
    else. This is for one wave: the next one follows `order`, so a company that was judged wrongly gets its turn soon.
    """
    items = list(items)
    if not known:
        return items
    worths = [worth(known, network_of(item), now) for item in items]
    best = [place for place, value in enumerate(worths) if value >= PASSES][:some]
    taken = set(best)
    fine = [place for place, value in enumerate(worths) if value > CLOSED and place not in taken]
    return [items[place] for place in (*best, *fine, *(place for place, value in enumerate(worths) if value <= CLOSED))]
