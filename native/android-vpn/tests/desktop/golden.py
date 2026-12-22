# SPDX-License-Identifier: GPL-3.0-only
"""Examples from the desktop modules, which the phone has to repeat exactly.

    python native/android-vpn/tests/desktop/golden.py       # from the repository root, writes the examples again

`diagnose.json` holds networks that answer from a script, with the report and the advice
of the desktop. The Go test replays them. tests/test_android_desktop_parity.py checks
that the desktop still gives the same answers, so a change there cannot pass unnoticed.
"""
from __future__ import annotations

import asyncio
from dataclasses import asdict
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock import diagnose, diagnose_net as net, entry_wizard, whitelist   # noqa: E402

ENGINE = ROOT / 'native/android-vpn/engine/testdata'


def _key(*parts):
    return ' '.join(str(part) for part in parts)


def _visit_key(ip, port, name, secure, fetch, trust):
    return _key(ip, port, name, 'tls' if secure else 'plain', 'page' if fetch else 'greeting', trust)


class Replay(net.Network):
    """Answers from a recorded example, each list in its own order."""

    def __init__(self, calls, six=False):
        self.calls, self.six, self.used = calls, six, {}

    def _next(self, kind, key):
        rows, at = self.calls[kind][key], self.used.get((kind, key), 0)
        self.used[kind, key] = at + 1
        return rows[at]

    def resolvers(self):
        return net.RESOLVERS6 if self.six else net.RESOLVERS

    async def system_dns(self, host, *, timeout=5.0):
        return net.DNS(*_dns(self._next('dns', host)))

    async def doh(self, host, resolver, *, timeout=5.0):
        return net.DNS(*_dns(self._next('doh', _key(host, resolver))))

    async def visit(self, ip, port, name, *, secure=True, fetch=True, trust='public', timeout=5.0):
        row = self._next('visit', _visit_key(ip, port, name, secure, fetch, trust))
        page = None
        if 'http' in row:
            page = net.HTTP(**{key: (value['host'], value['port']) if key == 'target' else value
                               for key, value in row['http'].items()})
        return net.Visit(row['tcp'], row.get('tls'), page, row.get('early', False))

    async def certificate(self, ip, port, name, *, timeout=5.0):
        row = self._next('certificate', _key(ip, port, name))
        return row and net.Certificate(**row)

    async def quic(self, ip, port=443, name=None, *, timeout=5.0):
        return self._next('quic', _key(ip, name or '-'))


def _dns(row):
    return row['outcome'], tuple(row.get('addresses', ()))


def _short(row):
    """Without the values that mean nothing: `net.HTTP()` and the phone have the same defaults."""
    return {key: value for key, value in row.items() if value not in (None, False, '', (), []) or key == 'outcome'}


class Invented(Replay):
    """A random network that mostly behaves like one kind of block. It records what it said."""

    V4 = ('93.184.216.34', '104.16.1.1', '151.101.1.1')
    V6 = ('2606:4700::1111', '2a04:4e42::1')
    ODD = ('192.168.1.1', '10.10.34.35', '198.18.0.7', '64:ff9b::5db8:d822', '0.0.0.0', '100.64.1.1')
    FAILED = ('timeout', 'reset', 'refused', 'unreachable', 'error')
    CALM, NOISY = 0.92, 0.45

    def __init__(self, draw):
        super().__init__(dict(dns={}, doh={}, visit={}, certificate={}, quic={}), draw.random() < 0.08)
        self.draw = draw
        self.theme = draw.choice(('open', 'open', 'poisoned', 'address', 'name', 'name', 'freeze', 'mitm', 'page', 'silent',
                                  'allowed', 'allowed', 'chaos', 'plain'))
        self.calm = draw.choice((self.CALM, self.CALM, self.NOISY))
        self.word = draw.choice(('timeout', 'reset', 'not_tls'))
        self.leads = draw.choice((None, None, None, ('www.example.org', 443), ('sorry.example.net', 80), ('10.1.1.1', 443)))
        self.real = tuple(draw.sample(self.V6 if self.six else self.V4, draw.choice((1, 2)))) + (
            (draw.choice(self.V6),) if draw.random() < 0.3 else ())

    def _say(self, kind, key, value):
        self.calls[kind].setdefault(key, []).append(value)
        return value

    def _as_planned(self):
        return self.draw.random() < self.calm

    async def system_dns(self, host, *, timeout=5.0):
        draw, foreign = self.draw, host not in diagnose.ALLOWED
        row = ('ok', self.real if foreign else (draw.choice(self.V4),))
        if self.theme == 'poisoned' and foreign and host != 'example.com':
            row = draw.choice((('ok', ('192.168.1.1',)), ('ok', ('10.10.34.35',)), ('not_found', ()), ('timeout', ()),
                               ('ok', ('151.101.65.1',)), ('dns_error', ())))
        elif self.theme == 'silent':
            row = draw.choice((('timeout', ()), ('dns_error', ()), ('ok', self.real)))
        if not self._as_planned():
            row = draw.choice((('ok', (draw.choice(self.ODD),)), ('no_data', ()), ('timeout', ()),
                               ('ok', (draw.choice(self.V4), draw.choice(self.V6)))))
        self._say('dns', host, _short(dict(outcome=row[0], addresses=list(row[1]))))
        return net.DNS(*row)

    async def doh(self, host, resolver, *, timeout=5.0):
        draw = self.draw
        row = ('ok', self.real)
        if self.theme in ('silent', 'allowed'):
            row = draw.choice((('timeout', ()), ('reset', ())))
        elif self.theme == 'mitm' and draw.random() < 0.5:
            row = 'untrusted', ()
        if not self._as_planned():
            row = draw.choice((('nxdomain', ()), ('no_data', ()), ('timeout', ()), ('http_error', ()), ('untrusted', ()),
                               ('ok', (draw.choice(self.ODD),)), ('ok', (draw.choice(self.V4),))))
        self._say('doh', _key(host, resolver), _short(dict(outcome=row[0], addresses=list(row[1]))))
        return net.DNS(*row)

    def _page(self, secure, name):
        draw = self.draw
        page = net.HTTP(draw.choice((200, 200, 200, 404, 301)), 45000, draw.choice(('sample', 'complete')),
                        h3=secure and draw.random() < 0.3)
        if page.status == 301:
            page = net.HTTP(301, 41000, 'complete', target=self.leads)
        if self.theme == 'freeze' and secure:
            page = net.HTTP(200, draw.choice((16000, 19000, 3000)), draw.choice(('stalled', 'stalled', 'reset', 'truncated')),
                            padded=draw.random() < 0.3)
        if self.theme == 'page' and not secure:
            page = net.HTTP(draw.choice((200, 302, 403)), 900, 'complete', block_page=True)
        if not self._as_planned():
            page = draw.choice((net.HTTP(429, 41000, 'complete', retry_after=draw.choice((None, 30))), net.HTTP(451, 41000),
                                net.HTTP(403, 41000), net.HTTP(503, 41000), net.HTTP(200, 41000, captcha=True),
                                net.HTTP(0, 700, 'reset'), net.HTTP(200, 41000, 'stalled', padded=True),
                                net.HTTP(200, 5000, 'truncated'), net.HTTP(200, 20000, 'stalled')))
        return page

    def _seen(self, ip, port, name, secure, fetch, trust):
        draw, foreign = self.draw, name not in diagnose.ALLOWED
        neutral = name in diagnose.CONTROL
        good = net.Visit('ok', 'ok' if secure else None, self._page(secure, name) if fetch else None)
        plan = good
        if self.theme == 'address' and not neutral:
            plan = net.Visit(draw.choice(('timeout', 'timeout', 'reset', 'refused')))
        elif self.theme == 'name' and not neutral or self.theme == 'page' and secure and not neutral:
            plan = net.Visit('ok', self.word) if secure else net.Visit('ok', None, net.HTTP(0, 100, 'reset') if fetch else None)
            if draw.random() < 0.25 and secure:
                plan = net.Visit('ok', 'alert', early=True)
        elif self.theme == 'mitm' and secure:
            plan = net.Visit('ok', 'ok' if trust == 'system' else 'untrusted')
        elif self.theme == 'silent' or self.theme == 'allowed' and foreign:
            plan = net.Visit(draw.choice(('timeout', 'timeout', 'reset')))
        elif self.theme == 'poisoned' and ip not in self.real:
            plan = draw.choice((net.Visit('timeout'), net.Visit('ok', 'mismatch' if secure else None), net.Visit('ok', 'untrusted')))
        elif self.theme == 'plain' and secure:
            plan = net.Visit('refused')
        elif self.theme == 'chaos':
            plan = None
        if plan is None or not self._as_planned():
            plan = draw.choice((net.Visit(draw.choice(self.FAILED)), good,
                                net.Visit('ok', draw.choice(('timeout', 'reset', 'untrusted', 'expired', 'mismatch', 'alert',
                                                             'not_tls', 'error')), early=False) if secure else good,
                                net.Visit('ok', 'alert', early=True) if secure else good))
        if not secure and (plan.tls is not None or plan.tcp == 'ok' and plan.http is None and fetch):
            plan = net.Visit('ok', None, self._page(False, name))
        return plan

    async def visit(self, ip, port, name, *, secure=True, fetch=True, trust='public', timeout=5.0):
        visit = self._seen(ip, port, name, secure, fetch, trust)
        page = visit.http and _short(dict(asdict(visit.http), target=visit.http.target and dict(
            host=visit.http.target[0], port=visit.http.target[1])))
        self._say('visit', _visit_key(ip, port, name, secure, fetch, trust),
                  _short(dict(tcp=visit.tcp, tls=visit.tls, http=page, early=visit.early)))
        return visit

    async def certificate(self, ip, port, name, *, timeout=5.0):
        draw = self.draw
        row = None if draw.random() < 0.3 else dict(
            issuer=draw.choice(('CN=Filter', 'CN=Filter', 'CN=Real CA')), leaf=draw.choice(('aa', 'bb', 'cc')),
            covers=draw.random() < 0.6)
        self._say('certificate', _key(ip, port, name), row)
        return row and net.Certificate(**row)

    async def quic(self, ip, port=443, name=None, *, timeout=5.0):
        outcome = self.draw.choice(('answered', 'answered', 'answered', 'silent', 'silent', 'refused', 'unreachable'))
        self._say('quic', _key(ip, name or '-'), outcome)
        return outcome


def measured(case, network):
    """What the desktop says about one example."""
    if case['kind'] == 'allowed':
        report = asyncio.run(diagnose.whitelist(network, country=case['country'] or None))
        return dict(report=report.public())
    report = asyncio.run(diagnose.diagnose(case['host'], port=case['port'], network=network, country=case['country'] or None))
    return dict(report=report.public(), advice={
        str(nodes).lower(): [item.public() for item in diagnose.advise(
            report, has_nodes=nodes, has_own_server=False, has_domain=False)] for nodes in (True, False)})


def invent(seed):
    draw = random.Random(seed)
    network = Invented(draw)
    kind = 'allowed' if draw.random() < 0.12 else 'site'
    case = dict(kind=kind, host=draw.choice(('example.org', 'example.org', 'example.org', '93.184.216.34', 'router.lan')),
                port=draw.choice((443, 443, 443, 443, 80, 8443)), country=draw.choice(('', '', '', 'RU', 'IR')), six=network.six,
                calls=network.calls)
    if kind == 'allowed':
        case.update(host='', port=0)
    return dict(case, **measured(case, network))


def _features(case):
    """What an example can teach: every verdict, and every step that led to one."""
    report = case['report']
    if case['kind'] == 'allowed':
        return {('allowed', report['active'], report['confidence'], report['name_passes'], report['address_passes'])}
    verdict = report['code'], report['confidence'], report['redirect'] is None
    steps = [item['probe'] for item in report['evidence']]
    return {verdict, (report['code'], report['udp']), (report['code'], case['port'] == 80, tuple(steps[-3:])),
            *((report['code'], item['probe'], item['outcome']) for item in report['evidence'] if item['probe'].startswith('site_')),
            *((report['code'], other) for other in report['also'])}


def diagnoses(count=180, tries=12000):
    """The fewest examples that show every step at least once, then a sample of the rest."""
    known, chosen, spare = set(), [], []
    for seed in range(tries):
        case = invent(seed)
        fresh = _features(case) - known
        known |= fresh
        (chosen if fresh else spare).append((len(fresh), seed, case))
    chosen.sort(key=lambda row: (-row[0], row[1]))
    return [case for _, _, case in [*chosen, *spare][:count]]


def tasks(count=24):
    """Tasks of the entry wizard with the replies of an invented network."""
    result = []
    for seed in range(count):
        draw = random.Random(1000 + seed)
        calls = {}
        words = draw.choice((whitelist.OUTCOMES, ('passed',), ('no_tcp', 'refused'), ('tls_silent', 'no_tcp', 'passed')))

        async def connect(address, port, name, timeout):
            outcome = draw.choice(words)
            calls.setdefault(_key(address, port, name, timeout), []).append(outcome)
            return outcome

        target = dict(target=dict(address='93.184.216.34', port=443, names=list(
            draw.sample(('max.ru', 'ozon.ru', 'vk.com', 'ya.ru', 'rutube.ru', 'dzen.ru'), draw.randint(1, 6))))) \
            if seed % 3 else {}
        text = entry_wizard._pack('task', dict(id=f'example-{seed:04}', until=2_000_000_000, timeout=6, sites=entry_wizard.SITES,
                                               control=entry_wizard.CONTROL, **target))
        answer = asyncio.run(entry_wizard.run_task(text, connect=connect, vpn=False, link='mobile'))
        result.append(dict(task=text, calls=calls, answer=answer))
    return result


def write(path, value):
    path.parent.mkdir(exist_ok=True)
    rows = ',\n'.join(json.dumps(row, ensure_ascii=False, separators=(',', ':')) for row in value)
    path.write_text(f'[\n{rows}\n]\n', encoding='utf-8')
    print(path.relative_to(ROOT), len(value), path.stat().st_size)


if __name__ == '__main__':
    if len(sys.argv) == 3:          # a long comparison: a folder for PWB_TEST_DATA and the number of examples
        Path(sys.argv[1], 'diagnose.json').write_text(json.dumps([invent(seed) for seed in range(int(sys.argv[2]))]))
        sys.exit()
    write(ENGINE / 'diagnose.json', diagnoses())
    write(ENGINE / 'tasks.json', tasks())
