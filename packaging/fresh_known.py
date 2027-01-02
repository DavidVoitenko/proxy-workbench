"""The servers that our own list had before: they are asked first, and a gap in the lists of others does not lose them.

In ten days of 2026 about 96 of 100 servers of a list still answered when the next one was made three hours later,
but only 91 of 100 stood in it. The others were alive and had not been asked: a list of somebody else did not arrive,
or ten thousand candidates were full. Twice that took 31 of the 100 servers of `reliable.txt` for three hours.

A server that no open list names any more stays for two days at most, and only while it answers.
"""
from __future__ import annotations

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock.nodes import links  # noqa: E402
from proxy_workbench.unblock.nodes.model import Node, UnblockError  # noqa: E402

UNLISTED_SECONDS = 48 * 3600
#: A country with fewer servers than this in the last list gives those that were silent a second chance.
FEW = 4
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_LINES = 20_000
_COUNTRY_FILE = re.compile(r'[A-Z]{2}\.txt')


def previous(directory: Path | None) -> list[Node]:
    """Every server of the last published list, each once. A missing or broken file is no list."""
    if directory is None:
        return []
    folder = directory / 'servers'
    files = [directory / 'reliable.txt', directory / 'fresh.txt']
    if folder.is_dir() and not folder.is_symlink():
        files += sorted(path for path in folder.iterdir() if _COUNTRY_FILE.fullmatch(path.name))
    found: dict[str, Node] = {}
    for path in files:
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
                continue
            text = path.read_text(encoding='utf-8')
        except (OSError, UnicodeError):
            continue
        for line in text.splitlines()[:MAX_LINES]:
            if '://' not in line or line.startswith('#'):
                continue
            try:
                node = links.parse_link(line.strip())
            except (UnblockError, ValueError):
                continue
            found.setdefault(node.key, Node(node.name, node.options, 'public'))
    return list(found.values())


def carried(before: list[Node], listed: set[str], life: dict, now_ts: int) -> tuple[list[Node], set[str]]:
    """Those of the last list that the open lists do not name now, and the short keys of them."""
    kept = []
    for node in before:
        entry = life.get(node.key[:16])
        if node.key in listed or entry is None:
            continue
        if not entry.gone or 0 <= now_ts - entry.gone <= UNLISTED_SECONDS:
            kept.append(node)
    return kept, {node.key[:16] for node in kept}


def answered(life: dict, stability) -> frozenset[str]:
    """Short keys of everything that has answered in the last day."""
    return frozenset(life) | frozenset(stability.entries or ())


def few(before: list[Node], country_of, least: int = FEW) -> list[Node]:
    """The servers of countries that had almost none in the last list."""
    places: dict[str, list[Node]] = {}
    for node in before:
        if code := country_of(node.name):
            places.setdefault(code, []).append(node)
    return [node for nodes in places.values() if len(nodes) < least for node in nodes]
