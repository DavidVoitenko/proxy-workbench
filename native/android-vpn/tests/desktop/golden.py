# SPDX-License-Identifier: GPL-3.0-only
"""Examples from the desktop modules, which the phone has to repeat exactly.

    python native/android-vpn/tests/desktop/golden.py       # from the repository root, writes the examples again

`phone.json` holds files, codes and reports for the Java tests. `diagnose.json` holds networks that answer from a script, with the report and the advice
of the desktop. The Go test replays them. tests/test_android_desktop_parity.py checks
that the desktop still gives the same answers, so a change there cannot pass unnoticed.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import io
import ipaddress
import json
from pathlib import Path
import random
import sys
from unittest import mock
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock import (   # noqa: E402
    cdn, diagnose, diagnose_net as net, entry_wizard, field_report, handoff, links, portmap, share, whitelist,
    whitelist_relay)
from proxy_workbench.unblock.model import UnblockError   # noqa: E402

ENGINE = ROOT / 'native/android-vpn/engine/testdata'
PHONE = Path(__file__).with_name('phone.json')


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


async def _unasked(*_):
    return 'unknown'


# The examples hold what both programs do step by step. The second look at a network, after only services have opened
# that an approved list may contain, the question about datagrams and the lists of more countries are not in them: the
# phone has those in a form of its own, above `allowedOnly` and with tests of its own. The clock of this computer
# must not choose a list either.
@mock.patch.multiple(diagnose, ALLOWED_IN={'RU': diagnose.ALLOWED}, COMMON=frozenset(), here=lambda: None, _datagrams=_unasked)
@mock.patch.object(diagnose, 'BUSY', 0)     # A recorded router needs no time to recover.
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
        link = asyncio.run(entry_wizard.run_task(text, connect=connect, vpn=False, link='mobile'))
        answer = entry_wizard._unpack('result', link)
        result.append(dict(task=text, request={key: value for key, value in entry_wizard.read_task(text).items() if key != 'id'},
                           calls=calls, result=link, answer={key: answer[key] for key in ('sites', 'control', 'target')}))
    return result


# --- files, codes and reports -------------------------------------------------------------------

LINKS = (
    'vless://b831381d-6324-4d53-ad4f-8cda48b30811@203.0.113.7:443?security=reality&pbk=lE5Yl1nTjTnPr0rXoNZuBeq2tq4xBn1GzDmrHcSRPmA'
    '&sni=www.example.com&flow=xtls-rprx-vision#Дом',
    'trojan://Example-Key1@example.org:443?security=tls&sni=example.org&type=ws&path=%2Fx#Office',
    'hysteria2://Example-Key1@198.51.100.4:8443?sni=example.org#Fast')
PASSWORD = 'ABCDE-FGHJK-MNPQR-STVWX'
NOW = 1_766_404_800                     # Monday, 22 December 2025, 12:00 UTC


def opened(data, password, now=NOW):
    """What the desktop says about a bundle: a code or its contents."""
    try:
        found = handoff.open_bundle(data, password, clock=lambda: now)
    except UnblockError as error:
        return dict(code=error.code)
    return dict(code='', files=[[item.name, item.size, item.sha256] for item in found.files], expired=found.expired,
                keys=[node.key for node in found.nodes], sealed=found.sealed, expires=found.expires or 0)


def bundles():
    nodes = [links.parse_link(link) for link in LINKS]
    guide = share.File('guide.txt', 'text/plain', b'Read me first.\n')
    apk = share.File('workbench-vpn-9.9.9-android-arm64.apk', 'application/octet-stream', bytes(range(256)) * 8)
    clock = dict(clock=lambda: NOW)
    whole = handoff.bundle(nodes, [guide, apk], password=PASSWORD, expires=NOW + 1000, **clock)
    plain = handoff.bundle((), [guide], **clock)
    swapped = bytearray(whole)
    swapped[whole.index(b'Read me')] ^= 1
    other = handoff.bundle((), [share.File('guide.txt', 'text/plain', b'Read me FIRST.\n')], password='x' * 16, **clock)
    with zipfile.ZipFile(io.BytesIO(whole)) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    # Somebody replaces a file and corrects its sum. Only the seal can tell.
    evil = b'Read them out\n\n'
    members['files/guide.txt'], members['manifest.json'] = evil, members['manifest.json'].replace(
        hashlib.sha256(members['files/guide.txt']).hexdigest().encode(), hashlib.sha256(evil).hexdigest().encode())
    replaced = handoff._archive(list(members.items()))
    table = int.from_bytes(plain[-6:-2], 'little')
    hidden = plain[:table] + b'junk' + plain[table:-6] + (table + 4).to_bytes(4, 'little') + plain[-2:]
    newer = plain.replace(b'open/v1', b'open/v7')
    head = plain.index(b'{')
    old, new = plain[head:].split(b'PK', 1)[0], newer[head:].split(b'PK', 1)[0]
    newer = newer.replace(_crc(old), _crc(new))
    cases = [('whole', whole, PASSWORD, NOW), ('typed by hand', whole, 'abcde fghjk mnpqr stvwx', NOW),
             ('wrong password', whole, 'ABCDE-FGHJK-MNPQR-STVWY', NOW), ('expired', whole, PASSWORD, NOW + 2000),
             ('only a file', plain, None, NOW), ('a broken byte', bytes(swapped), PASSWORD, NOW),
             ('cut', whole[:-30], PASSWORD, NOW), ('something before it', b'junk' + plain, None, NOW),
             ('newer', newer, None, NOW), ('other seal', other, 'x' * 16, NOW), ('empty', b'', None, NOW),
             ('protection removed', plain, PASSWORD, NOW), ('a replaced file', replaced, PASSWORD, NOW),
             ('something hidden', hidden, None, NOW)]
    return [dict(name=name, data=base64.b64encode(data).decode(), password=password or '', now=now, **opened(data, password, now))
            for name, data, password, now in cases]


def _crc(raw):
    return zlib.crc32(raw).to_bytes(4, 'little')


def series():
    result = []
    for data in (handoff.pack_nodes([links.parse_link(link) for link in LINKS]), b'x' * 5000, random.Random(5).randbytes(3000)):
        result.append(dict(data=base64.b64encode(data).decode(), codes=handoff.qr_chunks(data)))
    return result


#: Attempts as (way, milliseconds or 0, server).
ATTEMPTS = (
    [('reality_tcp', 120, 'a'), ('reality_tcp', 0, 'b'), ('desync:records-split', 700, 'site 0'), ('hysteria2', 0, 'c')],
    [('ws_cdn', 1500, 'a')] + [('ws_cdn', 0, 'a')] * 2 + [('amneziawg', 299, 'x'), ('amneziawg', 301, 'y')],
    [('hysteria2', 0, 'a')])


def reports():
    result = []
    for tries, (operator, region, network, limited, now) in zip(ATTEMPTS, (
            ('ru-mts', None, 'mobile', True, 1_766_404_800), ('ir-other', 'ir-1', 'home', None, 1_767_225_600),
            ('tr-turknet', 'tr-marmara', 'home', False, 1_798_761_600))):
        when = datetime.fromtimestamp(now, timezone.utc)
        report = field_report.build([field_report.Attempt(method, bool(ms), 1, ms or None, server) for method, ms, server in tries],
                                    operator=operator, region=region, network=network, whitelist=limited, now=when)
        draft = field_report.github_draft(report, now=when)
        result.append(dict(tries=[list(item) for item in tries], operator=operator, region=region, network=network, whitelist=limited,
                           now=now, text=draft.body, file=field_report.file_name(report), link=draft.url))
    return result


def ways():
    """The name of the way for nodes of every kind, None when the report has no honest one."""
    account = 'b831381d-6324-4d53-ad4f-8cda48b30811@'
    found = [links.parse_link(link) for link in (
        *LINKS, f'vless://{account}104.16.5.5:443?security=tls&type=ws&sni=a.example',
        f'vmess://{account}[2606:4700::5]:443?security=tls&type=ws', f'vless://{account}8.8.4.4:443?security=tls&type=ws',
        f'vless://{account}203.0.113.7:443?security=none', 'ss://YWVzLTI1Ni1nY206eA@1.2.3.4:443',
        f'{LINKS[0].partition("#")[0]}&type=grpc')]
    wireguard = {'type': 'wireguard', 'server': '1.2.3.4', 'port': 51820, 'ip': '10.0.0.2',
                 'private-key': 'eCtXsJZ27+4PbhDkHnB923tkUn2Gj59wZw5wFA75MnU=',
                 'public-key': 'Cr8hWlKvtDt7nrvf+f0brNQQzabAqrjfBvas9pmowjo='}
    for server, hidden in (('1.2.3.4', {'jc': 4, 'jmin': 40, 'jmax': 70}), ('1.2.3.4', {'h1': '1', 'h2': '2'}), ('1.2.3.4', {'h1': '7'}),
                           ('162.159.192.1', {'jc': 4}), ('engage.cloudflareclient.com', {'jc': 4}), ('1.2.3.4', {})):
        found.append(links.make(dict(wireguard, server=server, **({'amnezia-wg-option': hidden} if hidden else {})), 'w'))
    return [dict(node=node.outbound(), method=field_report.method_of(node)[0]) for node in found]


ADDRESSES = ('1.1.1.1', '10.0.0.1', '100.64.0.1', '100.128.0.1', '127.0.0.1', '169.254.1.1', '172.16.0.1', '172.32.0.1', '192.0.0.1',
             '192.0.2.1', '192.168.1.1', '192.169.1.1', '198.18.0.1', '198.51.100.1', '203.0.113.7', '224.0.0.1', '240.0.0.1',
             '255.255.255.255', '0.0.0.0', '168.63.129.16', '2606:4700::1111', '::1', '::', 'fe80::1', 'fd00::1', '2001:db8::1',
             '2002:c0a8:101::1', '2002:808:808::1', '64:ff9b::808:808', '64:ff9b::a00:1', '64:ff9b:1::1', '::ffff:8.8.8.8', 'ff02::1')


def approved():
    """Addresses inside and beside the subnets of every list, and whether a server there is likely to open."""
    lists, found = whitelist.Lists(), {}
    for source in lists.sources:
        if source.kind != 'names':
            for entry in source.entries[::max(1, len(source.entries) // 25)]:
                subnet = ipaddress.ip_network(entry)
                for address in (subnet[0], subnet[-1], subnet[0] - 1, subnet[-1] + 1):
                    opened_, closed = lists.find_address(address)
                    found[str(address)] = bool(opened_) and not closed
    return {**found, **{address: bool(lists.find_address(ipaddress.ip_address(address))[0]) for address in ADDRESSES}}


def pinned():
    """Servers with a name in every kind of link, and the same ones at an address."""
    account, found = 'b831381d-6324-4d53-ad4f-8cda48b30811@s.example:443', []
    for kind in ('vless', 'vmess', 'trojan'):
        for security in ('tls', 'none') if kind != 'trojan' else ('tls',):
            for network in ('tcp', 'ws', 'http', 'grpc', 'xhttp') if kind == 'vless' else ('tcp', 'ws', 'grpc'):
                for more in ('', '&sni=n.example', '&host=h.example', '&sni=n.example&host=h.example'):
                    with contextlib.suppress(UnblockError):
                        found.append(links.parse_link(f'{kind}://{account}?security={security}&type={network}&path=%2Fx&serviceName=x{more}#x'))
    found += [links.parse_link(link) for link in (
        'ss://YWVzLTI1Ni1nY206eA@s.example:443', 'hysteria2://x@s.example:443', 'hysteria2://x@s.example:443?sni=n.example',
        'tuic://b831381d-6324-4d53-ad4f-8cda48b30811:x@s.example:443', 'anytls://x@s.example:443', LINKS[0].replace('203.0.113.7', 's.example'))]
    return [dict(node=node.outbound(), pinned=whitelist_relay.through(node, '198.51.100.77', node.port).outbound()) for node in found]


def codes():
    texts = ('pwb-entry://task/abc', LINKS[0], handoff.qr_chunks(random.Random(5).randbytes(3000))[0], 'Ключ ' * 90)
    return [dict(text=text, rows=[''.join('1' if cell else '0' for cell in row) for row in share.qr_matrix(text)]) for text in texts]


def phone():
    own = 'https://files.example.net/workbench'
    places = handoff.mirrors('3.4.0', gitlab='https://gitlab.example.org/team/app/', own=own)
    name = 'workbench-vpn-3.4.0-android-arm64.apk'
    return dict(
        bundles=bundles(), series=series(), qr=codes(), reports=reports(), ways=ways(),
        public={address: portmap.allowed(address) for address in ADDRESSES}, approved=approved(), pinned=pinned(),
        weeks=[[at, field_report.week_of(datetime.fromtimestamp(at, timezone.utc))]
               for at in range(1_766_404_800, 1_766_404_800 + 800 * 86400, 11 * 86400)],
        words=dict(codes=diagnose.CODES, actions=diagnose.ACTIONS, confidence=diagnose.CONFIDENCE, outcomes=whitelist.OUTCOMES,
                   sites=entry_wizard.SITES, control=entry_wizard.CONTROL, countries=field_report.COUNTRIES,
                   operators=field_report.OPERATORS, regions=field_report.REGIONS, methods=field_report.METHODS,
                   networks=field_report.NETWORKS, cdn=[net for ranges in cdn.BUILTIN.values() for net in ranges.networks]),
        mirrors=dict(gitlab='https://gitlab.example.org/team/app/', own=own, urls={place.id: place.url(name) for place in places}),
        tasks=[dict(task=row['task'], request=row['request'], answer=row['answer'], result=row['result']) for row in tasks(6)])


def write(path, value):
    path.parent.mkdir(exist_ok=True)
    def short(item):
        return json.dumps(item, ensure_ascii=False, separators=(',', ':'))
    text = ('{\n' + ',\n'.join(f'{short(name)}:{short(item)}' for name, item in value.items()) + '\n}\n' if type(value) is dict
            else '[\n' + ',\n'.join(map(short, value)) + '\n]\n')
    path.write_text(text, encoding='utf-8')
    print(path.relative_to(ROOT), len(value), path.stat().st_size)


if __name__ == '__main__':
    if len(sys.argv) == 3:          # a long comparison: a folder for PWB_TEST_DATA and the number of examples
        Path(sys.argv[1], 'diagnose.json').write_text(json.dumps([invent(seed) for seed in range(int(sys.argv[2]))]))
        sys.exit()
    write(ENGINE / 'diagnose.json', diagnoses())
    write(ENGINE / 'tasks.json', tasks())
    write(PHONE, phone())
