"""Keep servers out of the lists that this project publishes, because their owner asked for it.

    python packaging/left_out.py add 203.0.113.7          an address, a network (203.0.113.0/24) or a name (example.org)
    python packaging/left_out.py find 203.0.113.7         is it left out: exit code 0 for yes, 1 for no
    python packaging/left_out.py clean DIR                take such lines out of the lists in DIR

`left-out.txt` holds only the SHA-256 of what is left out, so that the file does not become one more list of these
servers. That is no secret: whoever knows an address can look it up here, and all IPv4 addresses can be tried.
A name also covers the names below it, a network covers every address in it.

What this cannot do: other lists on the internet keep the server, and the apps read those themselves.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import ipaddress
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PATH = Path(__file__).with_name('left-out.txt')
#: The largest networks that can be left out. A request for half of the internet is a mistake or an attack.
WIDEST = {4: 16, 6: 32}
_LINE = re.compile(r'^([0-9a-f]{64})(?:\s+\d{4}-\d{2}-\d{2})?$')
_NAME = re.compile(r'^(?=.{4,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]$')


def _digest(form: str) -> str:
    return hashlib.sha256(form.encode('ascii')).hexdigest()


def _bare(host: str) -> str:
    return str(host).strip().strip('[]').rstrip('.').lower()


def _ascii(name: str) -> str | None:
    try:
        name = name if name.isascii() else name.encode('idna').decode('ascii')
    except UnicodeError:
        return None
    return name if _NAME.fullmatch(name) else None


def canonical(value: str) -> str:
    """The one way in which an address, a network or a name is written before it is hashed."""
    text = _bare(value)
    try:
        network = ipaddress.ip_network(text, strict=False)
    except ValueError:
        name = _ascii(text)
        if name is None:
            raise ValueError(f'not an address, a network or a name: {value!r}') from None
        return name
    if network.prefixlen < WIDEST[network.version]:
        raise ValueError(f'too wide, at most /{WIDEST[network.version]}: {value!r}')
    return str(network)


def forms(host: str):
    """Everything under which one host may have been left out."""
    text = _bare(host)
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        name = _ascii(text)
        labels = name.split('.') if name else []
        for start in range(len(labels) - 1):
            yield '.'.join(labels[start:])
        return
    address = getattr(address, 'ipv4_mapped', None) or address
    for length in range(WIDEST[address.version], address.max_prefixlen + 1):
        yield str(ipaddress.ip_network((address, length), strict=False))


def load(path: Path = PATH) -> frozenset[str]:
    """The digests. A damaged line stops the work: a wish must not get lost without a word."""
    found = set()
    for number, raw in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        match = _LINE.fullmatch(line)
        if match is None:
            raise ValueError(f'{path.name}:{number}: not a SHA-256 with a date')
        found.add(match.group(1))
    return frozenset(found)


def wanted_out(hosts, digests: frozenset[str]) -> bool:
    """True when the owner of one of these hosts asked to be left out."""
    return bool(digests) and any(_digest(form) in digests for host in hosts if host for form in forms(host))


def hosts_of(node) -> list[str]:
    """The names of a server: where it is and what it calls itself, for instance behind a CDN."""
    options = node.options
    found = [node.server, node.sni]
    for name in ('ws-opts', 'http-opts', 'h2-opts', 'xhttp-opts'):
        part = options.get(name)
        if not isinstance(part, dict):
            continue
        headers = part.get('headers')
        for value in (part.get('host'), *((headers or {}).values() if isinstance(headers, dict) else ())):
            found.extend(value if isinstance(value, (list, tuple)) else [value])
    return [value for value in found if isinstance(value, str)]


def keep_nodes(nodes, digests: frozenset[str] | None = None) -> list:
    digests = load() if digests is None else digests
    return [node for node in nodes if not wanted_out(hosts_of(node), digests)]


def _line_hosts(line: str) -> list[str]:
    from proxy_workbench.unblock.nodes import links
    from proxy_workbench.unblock.nodes.model import UnblockError
    try:
        return hosts_of(links.parse_link(line))
    except UnblockError:
        # A plain proxy: `http://address:port` or `address:port`.
        return [line.split('://', 1)[-1].rsplit(':', 1)[0]]


def clean_text(text: str, digests: frozenset[str]) -> tuple[str, int]:
    kept, gone = [], 0
    for line in text.splitlines(keepends=True):
        bare = line.strip()
        if bare and not bare.startswith('#') and wanted_out(_line_hosts(bare), digests):
            gone += 1
            continue
        kept.append(line)
    return ''.join(kept), gone


def clean(folder: Path, digests: frozenset[str] | None = None) -> int:
    """Take the servers out of finished lists, for a part that was kept from the last time."""
    digests = load() if digests is None else digests
    if not digests:
        return 0
    total = 0
    for path in sorted([*folder.glob('*.txt'), *folder.glob('servers/*.txt'), *folder.glob('proxies/*.txt')]):
        text, gone = clean_text(path.read_text(encoding='utf-8'), digests)
        if gone:
            path.write_text(text, encoding='utf-8', newline='')
            total += gone
    return total


def add(value: str, path: Path = PATH, today: str | None = None) -> bool:
    """Write the digest down. False when it is there already."""
    digest = _digest(canonical(value))
    if digest in load(path):
        return False
    text = path.read_text(encoding='utf-8')
    with path.open('a', encoding='utf-8', newline='') as file:
        file.write(('' if text.endswith('\n') or not text else '\n')
                   + f'{digest} {today or datetime.date.today().isoformat()}\n')
    return True


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('add', 'find'):
        commands.add_parser(name).add_argument('host')
    commands.add_parser('clean').add_argument('folder', type=Path)
    args = parser.parse_args(argv)
    if args.command == 'clean':
        print(f'Left out: {clean(args.folder)}')
        return 0
    try:
        if args.command == 'add':
            print('Added.' if add(args.host) else 'It is there already.')
            return 0
        canonical(args.host)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    there = wanted_out([args.host.split('/', 1)[0]], load())
    print('Left out.' if there else 'Not left out.')
    return 0 if there else 1


if __name__ == '__main__':
    raise SystemExit(main())
