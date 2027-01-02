"""Servers that show false pages: they leave the list at once and stay out for two weeks.

The engine looks at the certificates of four known sites and at three pages without protection that never change. What is
false must be false twice in a row. Silence is no proof, and a server that did not answer here keeps its place.
On 2 January 2027 none of 6,788 working servers did it, so only new servers and every eighth of the others are looked
at each time. Every server of the short list is looked at every time.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

BUDGET_SECONDS = 90
BATCH_SIZE = 600
OUT_SECONDS = 14 * 86_400
MAX_OUT = 2_000
ROUNDS = 8
_MARK = re.compile(r'[0-9a-f]{16}')


def mark(host: str) -> str:
    """A server in the file of those that stay out. The address itself is not written down."""
    return hashlib.sha256(f'pwb-false-pages-v1\0{host}'.encode()).hexdigest()[:16]


def due(key: str, before, now_ts: int) -> bool:
    """New servers now, the others in turn: each about once a day. `before`: short keys that the last run knew."""
    return key[:16] not in before or int(key[:8], 16) % ROUNDS == now_ts // 10_800 % ROUNDS


def look(engine: Path, nodes: list, *, budget: float = BUDGET_SECONDS, runner=subprocess.run,
         clock=time.monotonic) -> tuple[set[str], int]:
    """Keys of the servers that showed something false, and how many were looked at. Without an answer nobody is blamed."""
    false, looked, deadline = set(), 0, clock() + budget
    for start in range(0, len(nodes), BATCH_SIZE):
        left = deadline - clock()
        if left < 10:
            break
        batch = nodes[start:start + BATCH_SIZE]
        try:
            answer = runner([str(engine), '--honest'], input=json.dumps([node.outbound() for node in batch]),
                            capture_output=True, text=True, timeout=left + 30, check=True,
                            env={**os.environ, 'SEEDTOOL_HONEST_BUDGET': str(int(left))})
            rows = json.loads(answer.stdout)
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            print(f'No look at the pages ({type(exc).__name__}).', file=sys.stderr)
            break
        for row in rows if isinstance(rows, list) else ():
            at = row.get('at') if isinstance(row, dict) else None
            if type(at) is not int or not 0 <= at < len(batch):
                continue
            looked += 1
            if row.get('forged') is True or type(row.get('other')) is int and row['other'] >= 2:
                false.add(batch[at].key)
    return false, looked


def without(rows: list, false: set[str], host_of) -> tuple[list, set[str]]:
    """The rows without every entry of the same address or exit, and the marks of what leaves."""
    hosts = {host_of(row.node.server) for row in rows if row.node.key in false}
    exits = {row.exit_ip for row in rows if row.node.key in false and row.exit_ip}
    gone = [row for row in rows if host_of(row.node.server) in hosts or row.exit_ip in exits]
    left = {row.node.key for row in gone}
    return [row for row in rows if row.node.key not in left], {mark(host_of(row.node.server)) for row in gone}


def clean(raw: object, now_ts: int | None = None) -> dict[str, int]:
    """mark -> when it was caught, out of a file that may be damaged."""
    if not isinstance(raw, dict):
        return {}
    found = {key: at for key, at in raw.items()
             if isinstance(key, str) and _MARK.fullmatch(key) and type(at) is int and at >= 0
             and (now_ts is None or -86_400 <= now_ts - at <= OUT_SECONDS)}
    newest = sorted(found.items(), key=lambda item: (-item[1], item[0]))[:MAX_OUT]
    return dict(sorted(newest))
