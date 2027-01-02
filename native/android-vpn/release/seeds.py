# SPDX-License-Identifier: GPL-3.0-only
"""Choose the servers that come with the Android app, for the first press where no list can be downloaded.

    seeds.py TARGET [--engine BINARY]     collect the lists, keep the servers that answer, write the file
    seeds.py TARGET --empty               a build without them, for example a test on this computer

Runs on the day of a release and not on a phone. The servers belong to strangers, exactly like those that the app downloads
itself, and the app uses them only after the same consent. Only lists whose authors allow copies are taken: LICENCES below.
Without a network the file is empty and the build goes on, because the app can do without it.

BINARY is the engine built for this computer: `go build -o BINARY .` in native/android-vpn/engine. Without it nothing is
tested and the servers of the freshest lists are taken as they are.
"""
import argparse
import asyncio
from collections import defaultdict
import datetime
import ipaddress
from itertools import zip_longest
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(1, str(Path(__file__).resolve().parents[3] / 'packaging'))

#: Lists of proxy_workbench/unblock/public_sources.json with a licence that allows a copy inside this GPL program.
#: Seen in the repositories on 2026-12-22. A list without one is only downloaded by the app itself.
LICENCES = {
    'shatak-hysteria2': 'GPL-3.0', 'v2go': 'GPL-3.0', 'igareck-ru-mobile': 'GPL-3.0', 'igareck-ru-whitelist': 'GPL-3.0',
    'fastnodes-hysteria2': 'MIT', 'barabama': 'MIT', 'ss-collector': 'MIT', 'myappvpn-ru': 'MIT',
    'myappvpn-mobile': 'MIT',
}
#: The MIT licence asks that every copy carries its notice, so the file has both.
OWNERS = {
    'fastnodes-hysteria2': '2026 rtwo2', 'barabama': '2026 Barabama', 'ss-collector': '2026 Milad Lagzian',
    'myappvpn-ru': '2026 indelingDanil', 'myappvpn-mobile': '2026 indelingDanil',
}
MIT = (
    'Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files '
    '(the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, '
    'publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, '
    'subject to the following conditions: The above copyright notice and this permission notice shall be included in all copies or '
    'substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT '
    'NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS '
    'OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING '
    'FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.')
KINDS = {'vless', 'vmess', 'trojan', 'ss', 'hysteria2', 'tuic', 'wireguard', 'anytls'}      # those that the app takes from strangers
OPEN, LIMITED = 240, 60     # servers for any network, and for one with approved sites in one country
OF_LIST = 400               # servers of one list that are tested
OF_SUBNET = 3               # servers of one neighbourhood: they often die together
FLAG = re.compile('[\U0001F1E6-\U0001F1FF]{2}')


def kind(node):
    """The groups of Queue.java. Every one gets places, because a network may close a whole kind."""
    if node.kind in ('hysteria2', 'tuic'):
        return 'datagrams'
    if node.kind == 'wireguard':
        return 'tunnel'
    if 'reality-opts' in node.options:
        return 'reality'
    if node.kind not in ('trojan', 'anytls') and not node.options.get('tls'):
        return 'plain'
    return 'carried' if node.options.get('network') in ('ws', 'grpc', 'h2', 'http', 'xhttp') else 'tls'


def subnet(server):
    try:
        address = ipaddress.ip_address(server)
    except ValueError:
        return server
    return str(ipaddress.ip_network(f'{address}/{24 if address.version == 4 else 48}', strict=False))


def choose(nodes, limit, priority=None, seen=None):
    """A mix of all kinds from many places. `nodes` begins with the best ones, `seen` knows for how many days they answer."""
    from proxy_workbench.unblock.nodes import seed
    groups, places = defaultdict(list), defaultdict(int)
    priority, seen = priority or {}, seen or {}
    for node in sorted(nodes, key=lambda node: (priority.get(node.key, len(priority)), -seen.get(node.key[:16], 0),
                                                node.port != 443)):
        if places[subnet(node.server)] < OF_SUBNET:
            places[subnet(node.server)] += 1
            groups[kind(node)].append(node)
    mixed = [node for row in zip_longest(*groups.values()) for node in row if node is not None]
    return seed.trim(mixed, limit, priority)


def rows(nodes):
    """Names in lists carry advertisements. The flag stays, because the page of the countries reads it."""
    found = []
    for number, node in enumerate(nodes, 1):
        flag = FLAG.search(node.name)
        found.append(node.outbound(' '.join(filter(None, (flag and flag[0], f'{node.kind} {number}')))))
    return found


def tested(engine, nodes):
    """Those that open a page now, the fastest first."""
    text = json.dumps([node.outbound() for node in nodes])
    answer = subprocess.run([engine, '--alive'], input=text, capture_output=True, text=True, timeout=900, check=True)
    return [nodes[at] for at, _ in sorted(json.loads(answer.stdout), key=lambda row: row[1])]


def days_seen(fetch=None):
    """How long our robot on GitHub has seen which server answer. Nothing where its files are missing, as at F-Droid."""
    try:
        from fresh_known import days_seen as known
    except ImportError:
        async def known(fetch=None):
            return {}
    return known(fetch)


async def lists(fetch=None, seen=None):
    """The usable servers of every list, by its description. Of a long one those come along that have worked for days."""
    from proxy_workbench.unblock.nodes import public_nodes
    from proxy_workbench.unblock.nodes.model import UnblockError
    found, seen = {}, seen or {}
    for source in public_nodes.catalog():
        if source.id not in LICENCES:
            continue
        try:
            nodes = (await public_nodes.collect(fetch, consent=True, sources=[source.id], limit=public_nodes.MAX_LISTED)).nodes
            found[source] = sorted((node for node in nodes if node.kind in KINDS),
                                   key=lambda node: -seen.get(node.key[:16], 0))[:OF_LIST]
        except UnblockError:
            print('No answer from the list', source.id, file=sys.stderr)
    return found


def document(found, engine=None, today=None, seen=None):
    everything = list({node.key: node for nodes in found.values() for node in nodes}.values())
    order = {node.key: at for at, node in enumerate(tested(engine, everything))} if engine else None
    alive = lambda nodes: sorted((node for node in nodes if node.key in order), key=lambda node: order[node.key]) if engine else nodes
    general, limited = [], {}
    for source, nodes in found.items():
        if source.purpose == 'whitelist':
            limited.setdefault(source.region, []).append(nodes)
        else:
            general.append(alive(nodes))
    mixed = [node for row in zip_longest(*general) for node in row if node is not None]
    # The desktop release already verified reliable.txt. Only rank matches that passed this build's own filters.
    from proxy_workbench.unblock.nodes import seed
    shortlist = seed.shortlist() if mixed else None
    priority = {node.key: at for at, node in enumerate(shortlist.nodes)} if shortlist else {}
    result = dict(schema=1, made=(today or datetime.datetime.now(datetime.timezone.utc).date()).isoformat(), tested=bool(engine),
                  sources=[dict(id=source.id, homepage=source.homepage, licence=LICENCES[source.id],
                                **({'copyright': OWNERS[source.id]} if source.id in OWNERS else {})) for source in found],
                  notice=MIT if OWNERS.keys() & {source.id for source in found} else '',
                  open=rows(choose({node.key: node for node in mixed}.values(), OPEN, priority, seen)), limited={})
    for region, groups in limited.items():
        # A server for such a network may refuse everybody from abroad, so a silent one is no reason to leave it out.
        nodes = [node for row in zip_longest(*groups) for node in row if node is not None]
        live = alive(nodes)
        result['limited'][region] = rows(choose({node.key: node for node in [*live, *nodes]}.values(), LIMITED))
    return result


def main(arguments=None, fetch=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('target', type=Path)
    parser.add_argument('--engine', type=Path)
    parser.add_argument('--empty', action='store_true')
    opts = parser.parse_args(arguments)
    result = document({})
    if not opts.empty:
        seen = asyncio.run(days_seen(fetch))
        found = asyncio.run(lists(fetch, seen))
        try:
            result = document(found, opts.engine, seen=seen)
        except (subprocess.SubprocessError, OSError, ValueError) as error:
            print('The servers could not be tested:', type(error).__name__, file=sys.stderr)
            result = document(found, seen=seen)
    opts.target.write_text(json.dumps(result, ensure_ascii=True, separators=(',', ':')) + '\n', encoding='ascii')
    print(f"{len(result['open'])} servers, {sum(map(len, result['limited'].values()))} for networks with approved sites, tested: {result['tested']}")


if __name__ == '__main__':
    main()
