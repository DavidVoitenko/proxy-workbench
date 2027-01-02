"""Whose servers a list holds, and how machines and owners take turns in it.

On 2 January 2027 the 1,828 entries of `fresh.txt` led to 1,013 machines, and 1,253 of the entries belonged to one
owner, who also had 85 of the 100 places of `reliable.txt`. A network that closes his port, or the day on which he
stops, would have taken all of them at once. So every machine gets its first place before any gets a second one, and
no owner gets more than his share of any beginning while others answer just as steadily.

An owner is guessed from what two entries have in common: an account or key, an address, an exit. Nothing here is
published, and nothing here uses the network.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import ipaddress
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock.service import shield  # noqa: E402

#: The largest part of any beginning of a list that one owner may have while others wait with equally good servers.
SHARE = 0.5
#: Entries for one machine in one list. Another protocol can pass where the first is closed, the tenth cannot do more.
PER_MACHINE = 3


def _host(server: str) -> str:
    text = str(server).strip().strip('[]').rstrip('.').lower()
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return text
    return (getattr(address, 'ipv4_mapped', None) or address).compressed


def machine(row) -> str:
    """Where sites see the server, or its own address while nobody has looked."""
    return getattr(row, 'exit_ip', '') or _host(row.node.server)


def owners(rows) -> dict[str, str]:
    """node key -> a name for the owner. Entries with a common account, address or exit belong together."""
    parent: dict[tuple[str, str], tuple[str, str]] = {}

    def find(mark):
        parent.setdefault(mark, mark)
        while parent[mark] != mark:
            parent[mark] = parent[parent[mark]]
            mark = parent[mark]
        return mark

    first = {}
    for row in rows:
        marks = [mark for mark in shield.signs(row.node) if mark[0] == 'account']
        marks.append(('host', _host(row.node.server)))
        if exit_ip := getattr(row, 'exit_ip', ''):
            marks.append(('exit', exit_ip))
        marks.sort()
        first[row.node.key] = marks[0]
        for mark in marks[1:]:
            one, other = sorted((find(marks[0]), find(mark)))
            parent[other] = one
    return {key: ':'.join(find(mark)) for key, mark in first.items()}


class Shares:
    """Counts what every owner has in a list that grows from its beginning."""

    def __init__(self, owner_of: dict[str, str], share: float = SHARE):
        self.owner_of, self.share, self.used, self.total = owner_of, share, Counter(), 0

    def owner(self, row) -> str:
        return self.owner_of.get(row.node.key, row.node.key)

    def over(self, row) -> bool:
        """Whether one more would give this owner more than his share."""
        return self.used[self.owner(row)] >= self.share * (self.total + 1)

    def add(self, row) -> None:
        self.used[self.owner(row)] += 1
        self.total += 1


def alternate(rows, shares: Shares) -> list:
    """The same rows in the same order, but an owner who already has his share lets others pass."""
    waiting, result = list(rows), []
    while waiting:
        at = next((at for at, row in enumerate(waiting) if not shares.over(row)), 0)
        row = waiting.pop(at)
        shares.add(row)
        result.append(row)
    return result


def doors(rows, rank_fn, per_machine: int = PER_MACHINE) -> tuple[list, list]:
    """One entry for every machine, and the other ones worth keeping: first those with another protocol.

    Of equally steady entries for one machine the protocol that the list has seen least is taken, so a country has
    some of each and not one and the same everywhere.
    """
    behind, kinds = defaultdict(list), Counter()
    for row in sorted(rows, key=rank_fn):
        behind[machine(row)].append(row)
    first, more = [], []
    for group in behind.values():
        steady = rank_fn(group[0])[:2]
        front = min((row for row in group if rank_fn(row)[:2] == steady), key=lambda row: kinds[row.node.kind])
        kinds[front.node.kind] += 1
        first.append(front)
        rest = [row for row in group if row is not front]
        rest.sort(key=lambda row: row.node.kind == front.node.kind)
        more.extend(rest[:max(0, per_machine - 1)])
    return sorted(first, key=rank_fn), sorted(more, key=rank_fn)


def arrange(rows, rank_fn, *, near, owner_of=None, per_subnet: int = 3, per_machine: int = PER_MACHINE, steady: int = 2) -> list:
    """The order of one list: steady machines, second doors to steady ones, the others, and crowded subnets last.

    `rank_fn(row)[0]` is the class of steadiness, lower is better, and the second number the share of checks that were
    missed. Owners take turns only where both are equal: for variety nobody gets a server that fails more often.
    """
    shares, crowd, late = Shares(owners(rows) if owner_of is None else owner_of), Counter(), []
    first, more = doors(rows, rank_fn, per_machine)
    result = []
    for part, good in ((first, True), (more, True), (first, False), (more, False)):
        classes = defaultdict(list)
        for row in part:
            grade = rank_fn(row)[:2]
            if (grade[0] <= (steady if part is first else steady - 1)) is good:
                classes[grade].append(row)
        for grade in sorted(classes):
            fitting = []
            for row in classes[grade]:
                place = near(row.node.server)
                crowd[place] += 1
                (fitting if crowd[place] <= per_subnet else late).append(row)
            result += alternate(fitting, shares)
    return result + late
