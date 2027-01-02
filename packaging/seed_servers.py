"""Put fresh public servers into the package, for a first press where neither GitHub nor its copies open.

    python packaging/seed_servers.py --check-alive      collect, test each server with the real core, write the file
    python packaging/seed_servers.py                    the same without the test
    python packaging/seed_servers.py --age              print how old the file is; 1 when it is older than --days

Run it shortly before a release and commit the file, so that every package and the source archive hold the same list.
The workflow "Packed servers" does this on a runner of GitHub and offers the file as an artifact. The test connects
to hundreds of servers of strangers: it belongs there and not on somebody's home line.

Only lists whose authors allow a copy (`LISTS`) are taken. The signed reliable.txt ranks matching servers before
the release checks. Its other links and the advertisements in the original names stay out of the package.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime
import importlib.util
import ipaddress
from itertools import zip_longest
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock.nodes import hosting, public_nodes, reliable, seed  # noqa: E402
from proxy_workbench.unblock.nodes.model import MAX_NODES, Node         # noqa: E402
from proxy_workbench.unblock.service.countries import from_title  # noqa: E402


def _neighbour(name):
    """Another file of this folder: this one is run as a script and loaded by tests."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f'{name}.py'))
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


def _left_out():
    return _neighbour('left_out')


def _days_seen():
    """The neighbour `fresh_known.py`, for the same reason."""
    if 'fresh_known' not in sys.modules:
        spec = importlib.util.spec_from_file_location('fresh_known', Path(__file__).with_name('fresh_known.py'))
        sys.modules['fresh_known'] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules['fresh_known'])
    return sys.modules['fresh_known'].days_seen()


#: Lists under the MIT licence, with the copyright line of each. MIT is compatible with the licence of this project.
LISTS = {
    'myappvpn-mobile': 'Copyright (c) 2026 indelingDanil',
    'myappvpn-ru': 'Copyright (c) 2026 indelingDanil',
    'fastnodes-hysteria2': 'Copyright (c) 2026 rtwo2',
    'barabama': 'Copyright (c) 2026 Barabama',
    'ss-collector': 'Copyright (c) 2026 Milad Lagzian',
}
SERVERS, LIMITED = 240, 60
#: Short key of a server -> days that our robot on GitHub has seen it answer. main() fills it, see fresh_known.py.
SEEN: dict[str, int] = {}
_UDP = frozenset({'hysteria2', 'hysteria', 'tuic', 'wireguard'})


def kind(node):
    """What a network has to let through: servers of different kinds take turns, so that one closed kind is no end."""
    if node.kind in _UDP:
        return 'udp'
    if node.options.get('network', 'tcp') not in ('tcp', ''):
        return 'web'                    # WebSocket, gRPC, XHTTP: often behind a large CDN
    return 'reality' if node.security == 'reality' else 'tls' if node.security != 'none' else 'encrypted'


def _near(node):
    """The neighbourhood of an address: servers of one owner die together."""
    try:
        address = ipaddress.ip_address(node.server)
    except ValueError:
        return '.'.join(node.server.lower().split('.')[-2:])
    return str(ipaddress.ip_network((address, 24 if address.version == 4 else 48), strict=False))


def choose(nodes, count, priority=None):
    """`count` servers: the longest known and port 443 first, not more than two of one neighbourhood, the kinds in turn."""
    groups, seen = {}, {}
    priority = priority or {}
    for node in sorted(nodes, key=lambda node: (priority.get(node.key, len(priority)), -SEEN.get(node.key[:16], 0),
                                                node.port != 443)):
        near = _near(node)
        if seen.get(near, 0) < 2:
            seen[near] = seen.get(near, 0) + 1
            groups.setdefault(kind(node), []).append(node)
    turns = zip_longest(*(groups[name] for name in ('reality', 'web', 'tls', 'udp', 'encrypted') if name in groups))
    return seed.trim([node for turn in turns for node in turn if node is not None], count, priority)


def _alive(nodes, seconds):
    """Those that answer now through the pinned core, the fastest first within each list."""
    from proxy_workbench.vpn import distribution as vpn_distribution
    from proxy_workbench.unblock.connection import controller
    with tempfile.TemporaryDirectory() as folder:
        data = Path(folder).resolve()
        vpn_distribution.install(data, download=True)
        rows = controller.check(data, nodes, timeout=seconds)
    return [row.node for row in controller.rank(rows) if row.ok]


async def _collect(fetch=None):
    found = {}
    for name in LISTS:
        try:
            found[name] = (await public_nodes.collect(fetch, consent=True, sources=[name])).nodes
        except public_nodes.UnblockError as exc:
            print(f'{name}: {exc.code}', file=sys.stderr)
    return found


def build(found, *, alive=None, today=None, shortlist=None, network_of=lambda node: 0):
    """The document out of {list: servers}. `alive` keeps those that answer, `network_of` knows whose network they stand in."""
    # What comes with the application is chosen by us, so each of these servers has to prove its certificate.
    found = {name: [node for node in nodes if seed.checks_tls(node)]
             for name, nodes in found.items() if name in LISTS}
    ranked = shortlist.nodes if shortlist and reliable.fresh(shortlist.stamp) else ()
    priority = {node.key: at for at, node in enumerate(ranked)}
    limited = {item.id for item in public_nodes.catalog() if item.purpose == 'whitelist'}
    special = [node for name in found if name in limited for node in found[name]]
    general = [found[name] for name in found if name not in limited]
    matches = [node for group in general for node in group if node.key in priority]
    usual = list(public_nodes._merge([matches, *general], MAX_NODES,
                                     {node.key for node in special}))
    if alive is not None:
        # Enough to choose from. The rest of the long lists would only cost their owners traffic.
        special, usual = choose(special, 200), choose(usual, 1200, priority)
        works = {node.key for node in alive([*special, *usual])}
        special, usual = ([node for node in group if node.key in works] for group in (special, usual))
    rows = [(node, True) for node in choose(special, LIMITED)]
    rows += [(node, False) for node in choose(usual, SERVERS, priority)]
    packed = {node.key for node, limited_only in rows if not limited_only}
    order = {node.key[:16]: from_title(node.name) or '' for node in ranked if node.key in packed}

    def row(node, for_limits):
        country = from_title(node.name)
        name = f'{country} · {node.server}' if country else node.server
        return dict(name=hosting.titled(name, network_of(node)), options=node.options,
                    **(dict(limited=True) if for_limits else {}))
    lists = [dict(id=item.id, homepage=item.homepage, license='MIT', copyright=LISTS[item.id])
             for item in public_nodes.catalog() if found.get(item.id)]
    body = dict(schema=1, date=today or datetime.date.today().isoformat(), tested=alive is not None, lists=lists,
                nodes=[row(node, for_limits) for node, for_limits in rows])
    if order:
        body['reliable'] = dict(checked_at=shortlist.stamp, servers=order)
    return body


def write(body, path=seed.PATH):
    """One server in a line, so that a review shows what has changed."""
    head = {name: value for name, value in body.items() if name != 'nodes'}
    lines = ',\n'.join('  ' + json.dumps(row, ensure_ascii=False, sort_keys=True) for row in body['nodes'])
    text = json.dumps(head, ensure_ascii=False, indent=1)[:-2] + f',\n "nodes": [\n{lines}\n ]\n}}\n'
    raw = text.encode('utf-8')
    if len(raw) > seed.MAX_BYTES or len(body['nodes']) > seed.MAX_SERVERS:
        raise ValueError('Packed server list too large')
    json.loads(raw)
    path.write_bytes(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check-alive', action='store_true', help='keep only servers that answer through the real core')
    parser.add_argument('--age', action='store_true', help='only tell how old the file is')
    parser.add_argument('--days', type=int, default=3)
    parser.add_argument('--least', type=int, default=40, help='with fewer servers the old file stays')
    parser.add_argument('--out', type=Path, default=seed.PATH)
    parser.add_argument('--networks', type=Path, help='DB-IP ASN Lite, downloaded there when it is absent')
    args = parser.parse_args(argv)
    if args.age:
        body = seed.document(args.out)
        try:
            days = (datetime.date.today() - datetime.date.fromisoformat(body.get('date'))).days
        except (ValueError, TypeError):
            print('Invalid packed server list.', file=sys.stderr)
            return 1
        if type(body.get('tested')) is not bool:
            return 1
        print(f'{len(body["nodes"])} packed servers, {days} days old, {"tested" if body["tested"] else "not tested"}')
        meta = body.get('reliable')
        if type(meta) is dict and reliable.fresh(meta.get('checked_at')) and type(meta.get('servers')) is dict:
            print(f'{len(meta["servers"])} matched the signed shortlist of {meta["checked_at"]}.')
        else:
            print('No fresh signed ranking. The ordinary packed servers remain available.')
        return int(not 0 <= days <= args.days or len(body['nodes']) < args.least)
    found = {name: _left_out().keep_nodes(nodes) for name, nodes in asyncio.run(_collect()).items()}
    SEEN.update(asyncio.run(_days_seen()) if found else {})
    shortlist = asyncio.run(reliable.download(public_nodes.fetcher(max_bytes=reliable.MAX_BYTES))) if found else None
    servers = _neighbour('fresh_servers')
    numbers = servers.network_numbers(args.networks)
    body = build(found, alive=(lambda nodes: _alive(nodes, 5.0)) if args.check_alive else None, shortlist=shortlist,
                 network_of=lambda node: numbers(servers.dialed_address(node)))
    if len(body['nodes']) < args.least:
        print(f'Only {len(body["nodes"])} servers: the old file stays.', file=sys.stderr)
        return 1
    write(body, args.out)
    print(f'{len(body.get("reliable", {}).get("servers", {}))} matched the signed shortlist.')
    kinds = {}
    for item in body['nodes']:
        name = kind(Node.build(item['options'], item['name'], 'public'))
        kinds[name] = kinds.get(name, 0) + 1
    print(f'{len(body["nodes"])} servers, {sum("limited" in item for item in body["nodes"])} for limited networks: {kinds}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
