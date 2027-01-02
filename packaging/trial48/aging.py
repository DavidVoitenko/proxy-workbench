"""A measurement that publishes nothing: every list of the last days and everything in the open lists, asked at one moment."""
import argparse, asyncio, collections, hashlib, json, os, random, re, secrets, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging')]
import fresh_servers as fs
from proxy_workbench.unblock.nodes import links, public_nodes

quality, salt = fs.fresh_quality, secrets.token_bytes(16)
hidden = lambda value: hashlib.sha256(salt + str(value).encode()).hexdigest()[:12] if value else ''


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True).stdout


def nodes_of(text):
    for line in text.splitlines():
        if '://' in line:
            try:
                yield links.parse_link(line)
            except Exception:
                pass


async def by_source():
    fetch, gate = public_nodes.fetcher(), asyncio.Semaphore(6)
    async def one(source):
        async with gate:
            try:
                found = await public_nodes.collect(fetch, consent=True, sources=(source,), limit=public_nodes.MAX_LISTED, timeout=100)
                return source.id, found.nodes, found.reports[0]
            except Exception as exc:
                return source.id, (), repr(exc)
    return await asyncio.gather(*(one(s) for s in fs.upstream_sources()))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--engine', type=Path); p.add_argument('--out', type=Path); p.add_argument('--hours', type=float, default=50)
    a = p.parse_args()
    began = time.time()
    repo = a.out / 'repo.git'; a.out.mkdir(parents=True, exist_ok=True)
    subprocess.run(['git', 'init', '-q', '--bare', str(repo)], check=True)
    acts = [l.split('\t') for l in Path(__file__).with_name('acts.tsv').read_text().splitlines()]
    now = time.time()
    import datetime
    acts = [(datetime.datetime.fromisoformat(t.replace('Z', '+00:00')).timestamp(), sha) for t, sha in acts]
    url = 'https://github.com/DavidVoitenko/proxy-workbench.git'
    git(repo, 'fetch', '-q', '--depth', '1', url, 'refs/heads/servers:refs/heads/newest')
    newest = git(repo, 'rev-parse', 'newest').decode().strip()
    shas = [sha for t, sha in acts if now - t < a.hours * 3600 and sha != newest]
    git(repo, 'fetch', '-q', '--depth', '1', url, *shas)
    known, where = {}, collections.defaultdict(set)
    snaps = []
    for sha in [newest, *shas]:
        names = [n for n in git(repo, 'ls-tree', '-r', '--name-only', sha).decode().splitlines()
                 if n in ('fresh.txt', 'reliable.txt') or re.fullmatch(r'servers/[A-Z]{2}\.txt', n)]
        for name in names:
            for node in nodes_of(git(repo, 'show', f'{sha}:{name}').decode()):
                known.setdefault(node.key, node); where[node.key].add(len(snaps))
        snaps.append(sha)
    print('snapshots', len(snaps), 'servers in them', len(known), round(time.time() - began), flush=True)
    sources = collections.defaultdict(list); reports = {}
    lists = asyncio.run(by_source())
    for name, nodes, report in lists:
        reports[name] = report if isinstance(report, str) else {**report.public()}
        for node in nodes:
            sources[node.key].append(name)
    merged = public_nodes._merge([nodes for _, nodes, _ in lists], public_nodes.MAX_LISTED)
    kept = fs.left_out.keep_nodes(merged)
    clean, spoof = quality.filter_suspicious_nodes(kept, check_public=False)
    wide = fs.order_candidates(clean, limit=10 ** 6)
    first = {n.key for n in wide[:fs.MAX_CANDIDATES]}
    print('listed', len(merged), 'clean', len(clean), 'candidates', len(wide), round(time.time() - began), flush=True)
    claimed = {n.key: fs.valid_country(fs.countries.from_title(n.name)) for n in wide}
    union = {**known, **{n.key: n for n in wide}}
    union = [n for n in fs.left_out.keep_nodes(union.values()) if fs.exportable(n) and quality.suspicious_reason(n) is None]
    random.shuffle(union)
    print('asked', len(union), flush=True)
    rows1, asked, opened = fs.run_engine(a.engine, union, budget=1700, speed_budget=0)
    print('first', asked, opened, len(rows1), round(time.time() - began), flush=True)
    one = {r.node.key: r for r in rows1}
    time.sleep(60)
    rows2, asked2, _ = fs.run_engine(a.engine, [r.node for r in rows1], budget=600, speed_budget=0)
    two = {r.node.key: r for r in rows2}
    print('second', asked2, len(rows2), round(time.time() - began), flush=True)
    alive = [one[k].node for k in two]
    random.shuffle(alive)
    honest = {}
    for start in range(0, len(alive), 1000):
        part = alive[start:start + 1000]
        t = time.time()
        answer = subprocess.run([str(a.engine), '--honest'], input=json.dumps([n.outbound() for n in part]), capture_output=True, text=True,
                                timeout=400, env={**os.environ, 'SEEDTOOL_HONEST_BUDGET': '240'})
        try:
            for row in json.loads(answer.stdout):
                honest[part[row['at']].key] = row
        except ValueError:
            print('honest failed', answer.returncode, answer.stderr[:300])
        print('honest', len(part), len(honest), round(time.time() - t), 'forged', sum(bool(r.get('forged')) for r in honest.values()),
              'other', collections.Counter(r['other'] for r in honest.values()), 'plain', collections.Counter(r['plain'] for r in honest.values()), flush=True)
        if time.time() - began > 3000:
            break
    rows = []
    for n in union:
        r1, r2, h = one.get(n.key), two.get(n.key), honest.get(n.key)
        rows.append([n.key[:16], hidden(quality.endpoint_id(n)), hidden(quality.canonical_host(n.server)), n.kind, int(n.port), int(bool(n.options.get('skip-cert-verify'))),
                     claimed.get(n.key), r1.country if r1 else None, r1.delay if r1 else 0, r2.country if r2 else None, r2.delay if r2 else 0,
                     hidden(r1.exit_ip) if r1 else '', hidden(r2.exit_ip) if r2 else '', sorted(where.get(n.key, ())), sources.get(n.key, []), int(n.key in first),
                     [int(bool(h.get('forged'))), h['plain'], h['other']] if h else None])
    (a.out / 'aging.json').write_text(json.dumps(dict(at=now, snaps=snaps, reports=reports, asked=asked, rows=rows), separators=(',', ':')))
    odd = collections.Counter(re.sub(r'\d+\.\d+\.\d+\.\d+', 'IP', h['what'])[:120] for h in honest.values() if h.get('what'))
    (a.out / 'odd.json').write_text(json.dumps(odd.most_common(80), indent=1))
    print(json.dumps(odd.most_common(25), indent=1), round(time.time() - began))


if __name__ == '__main__':
    main()
