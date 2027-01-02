"""Ask lists made at one time again, all at the same moment: how many answer, how many machines and owners are behind them."""
import collections, hashlib, json, os, random, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging')]
import fresh_servers as fs, fresh_known, fresh_turns as turns
from dataclasses import replace
from proxy_workbench.unblock.nodes import links


def read(path):
    return [links.parse_link(l) for l in path.read_text().splitlines() if '://' in l and not l.startswith('#')] if path.is_file() else []


def main():
    engine, out = Path(sys.argv[1]), Path(sys.argv[2])
    dirs = {a.split('=')[0]: Path(a.split('=')[1]) for a in sys.argv[3:]}
    lists, union = {}, {}
    for name, d in dirs.items():
        lists[name] = {'fresh': read(d / 'fresh.txt'), 'reliable': read(d / 'reliable.txt'), 'all': fresh_known.previous(d)}
        meta = json.loads((d / 'fresh.json').read_text())
        print(name, 'checked', meta['checked_at'], {k: meta.get(k) for k in ('asked', 'opened', 'answered', 'published', 'recheck', 'carried', 'false_pages', 'deduped')}, 'countries', len(meta['countries']), 'sum machines', sum((meta.get('machines') or {}).values()))
        for part in lists[name].values():
            for n in part: union.setdefault(n.key, n)
    from proxy_workbench.unblock.nodes.model import Node
    for title, where in (('packed', ROOT / 'proxy_workbench/unblock/seed_servers.json'), ('packnew', Path(__file__).with_name('seed_new.json')), ('packlong', Path(__file__).with_name('seed_new2.json'))):
        body = json.loads(where.read_text())
        packed = [Node(r['name'], r['options'], 'public') for r in body['nodes']]
        lists[title] = {'fresh': packed}
        print(title, body['date'], len(packed))
        for n in packed: union.setdefault(n.key, n)
    nodes = list(union.values()); random.shuffle(nodes)
    rows1, *_ = fs.run_engine(engine, nodes, budget=600, speed_budget=0)
    time.sleep(30)
    rows2, *_ = fs.run_engine(engine, [r.node for r in rows1], budget=500, speed_budget=0)
    one = {r.node.key: r for r in rows1}; ok = {r.node.key: r for r in rows2 if r.country == one[r.node.key].country}
    own = turns.owners(ok.values()); big = collections.Counter(own.values()).most_common(1)[0][0]
    now = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    result = {'at': now}
    for name, parts in lists.items():
        for part, ns in parts.items():
            cuts = {'fresh': (100, 300, 10**6), 'reliable': (12, 48, 100), 'all': (10**6,)}[part]
            for cut in cuts:
                some = ns[:cut]; al = [ok[n.key] for n in some if n.key in ok]
                others = [r for r in al if own[r.node.key] != big]
                row = dict(listed=len(some), answered=len(al), pct=round(100 * len(al) / max(1, len(some)), 1), machines=len({turns.machine(r) for r in al}), owners=len({own[r.node.key] for r in al}),
                           without_largest=len(others), countries=len({r.country for r in al}), kinds=dict(collections.Counter(r.node.kind for r in al)))
                result[f'{name} {part} {min(cut, len(ns))}'] = row
                print(f'{name:>6} {part:<9} first {min(cut, len(ns)):>5}', row, flush=True)
    for name, parts in lists.items():
        per = collections.defaultdict(set)
        for n in parts.get('all', ()):
            if n.key in ok: per[ok[n.key].country].add(turns.machine(ok[n.key]))
        print(name, 'countries with one machine', sorted(c for c, v in per.items() if len(v) == 1))
        result[name + ' single'] = sorted(c for c, v in per.items() if len(v) == 1)
    out.mkdir(parents=True, exist_ok=True)
    (out / f'compare-{now[11:13]}{now[14:16]}.json').write_text(json.dumps(result, indent=1))


main()
