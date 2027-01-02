"""Would other open lists with a licence bring machines or countries that we do not have? Publishes nothing."""
import asyncio, collections, json, random, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging')]
import fresh_servers as fs, fresh_turns as turns
from proxy_workbench.unblock.nodes import public_nodes
RAW = 'https://raw.githubusercontent.com/'
URLS = {
    'mahdibland': ('links', 'mahdibland/V2RayAggregator/master/sub/sub_merge.txt'),
    'mhditaheri': ('base64', 'MhdiTaheri/V2rayCollector/main/sub/mix'),
    'ermaozi': ('links', 'ermaozi/get_subscribe/main/subscribe/v2ray.txt'),
    'multi-proxy': ('links', '4n0nymou3/multi-proxy-config-fetcher/main/configs/proxy_configs.txt'),
    'nirevil': ('links', 'NiREvil/vless/main/sub/SSTime'),
    'aliilapro': ('links', 'ALIILAPRO/v2rayNG-Config/main/sub.txt'),
    'subcrawler-vless': ('links', 'Leon406/SubCrawler/main/sub/share/vless'),
    'subcrawler-hysteria2': ('links', 'Leon406/SubCrawler/main/sub/share/hysteria2'),
    'subcrawler-ss': ('links', 'Leon406/SubCrawler/main/sub/share/ss'),
    'snakem982': ('links', 'snakem982/proxypool/main/source/v2ray-2.txt'),
    'mohamadfg': ('links', 'mohamadfg-dev/telegram-v2ray-configs-collector/main/category/vless.txt'),
    'hans-thomas': ('links', 'hans-thomas/v2ray-subscription/master/servers.txt'),
    'awesome-vpn': ('base64', 'awesome-vpn/awesome-vpn/master/all'),
}


async def main(engine):
    fetch = public_nodes.fetcher()
    found = await fs.collect_upstream(fetch)
    lists = {}
    for name, (kind, path) in URLS.items():
        source = public_nodes.Source(id=name, url=RAW + path, format=kind, homepage='https://github.com/' + '/'.join(path.split('/')[:2]), checked='2027-01-02')
        try:
            lists[name] = (await public_nodes.collect(fetch, consent=True, sources=(source,), limit=20000, timeout=60)).nodes
        except Exception as exc:
            print(name, repr(exc)[:200])
    have = {n.key for n in found.nodes}
    old = fs.order_candidates(fs.left_out.keep_nodes(found.nodes), limit=10**6)
    ends = {fs.fresh_quality.endpoint_id(n) for n in old}
    fresh = {}
    for name, nodes in lists.items():
        good = [n for n in fs.order_candidates(fs.left_out.keep_nodes(nodes), limit=10**6)]
        new = [n for n in good if n.key not in have and fs.fresh_quality.endpoint_id(n) not in ends]
        print(f'{name:<22} listed {len(nodes):6} usable {len(good):6} new {len(new):6}', flush=True)
        random.shuffle(new)
        for n in new[:1500]: fresh.setdefault(n.key, (n, []))[1].append(name)
        lists[name] = {n.key for n in good}
    everyone = old + [n for n, _ in fresh.values()]
    random.shuffle(everyone)
    began = time.time()
    rows, asked, _ = fs.run_engine(engine, everyone, budget=1500, speed_budget=0)
    print('asked', asked, 'answered', len(rows), round(time.time() - began), flush=True)
    time.sleep(30)
    rows2, *_ = fs.run_engine(engine, [r.node for r in rows if r.node.key in fresh], budget=600, speed_budget=0)
    keep = {r.node.key for r in rows2}
    ours = {turns.machine(r) for r in rows if r.node.key not in fresh}
    places = collections.Counter(r.country for r in {turns.machine(r): r for r in rows if r.node.key not in fresh}.values())
    for name in URLS:
        mine = [r for r in rows if r.node.key in keep and name in fresh.get(r.node.key, (0, ()))[1]]
        n = sum(name in names for _, names in fresh.values())
        extra = {turns.machine(r): r for r in mine if turns.machine(r) not in ours}
        rare = collections.Counter(r.country for r in extra.values() if places[r.country] < 5)
        both = {r.node.key for r in rows if r.node.key not in fresh}
        known = lists.get(name, set()) & have if isinstance(lists.get(name), set) else set()
        print(f'{name:<22} new asked {n:5} answered twice {len(mine):4} machines nobody else has {len(extra):4} rare {dict(rare)} | of its known {len(known)} answered {len(known & both)}', flush=True)


asyncio.run(main(Path(sys.argv[1])))
