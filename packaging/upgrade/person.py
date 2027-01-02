"""A person who has used the program for weeks: makes the choices and looks later whether they are still there.

    python packaging/upgrade/person.py fill ADDRESS before.json
    python packaging/upgrade/person.py see ADDRESS after.json
    python packaging/upgrade/person.py compare before.json after.json

It speaks only to the local address of the running program, as the page does. So the same person uses a published file of an
old version and the new one, and nothing here depends on how either of them keeps its files. Every address, key and password
below is invented: the networks are those of RFC 5737 and RFC 3849 and the names end in `.invalid`, so nobody is asked.

Only the standard library is used.
"""
from __future__ import annotations

import argparse
import base64
from contextlib import contextmanager
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
import time
from urllib.parse import quote

UUID = '7d9c9c2e-3f0b-4f59-9d0c-4f2a5f0a1b2c'
X25519 = 'mLmBhbVFfuw2eUyUsrk0TwIDjFyyVLbO9sY6vVbWwkI'
SECRET = base64.b64encode(bytes(range(32))).decode()
PEER = base64.b64encode(bytes(range(64, 96))).decode()

#: One key of every kind that the oldest of these versions reads, the way a seller sends them.
KEYS = '\n'.join((
    f'vless://{UUID}@203.0.113.10:443?security=reality&sni=www.example.com&fp=chrome&pbk={X25519}&sid=0123abcd'
    '&type=tcp&flow=xtls-rprx-vision#Home%20Reality',
    f'vless://{UUID}@203.0.113.11:8443?security=tls&sni=cdn.example.com&type=ws&path=%2Fway%3Fed%3D2048&host=cdn.example.com#Web%20socket',
    'vmess://' + base64.b64encode(json.dumps({
        'v': '2', 'ps': 'Old VMess', 'add': '203.0.113.12', 'port': '443', 'id': UUID, 'aid': '0', 'scy': 'auto', 'net': 'grpc',
        'type': 'gun', 'host': '', 'path': 'service', 'tls': 'tls', 'sni': 'vm.example.com'}).encode()).decode(),
    'trojan://Pass%20word-1@203.0.113.13:443?sni=tr.example.com&alpn=h2%2Chttp%2F1.1#Trojan',
    'ss://' + base64.urlsafe_b64encode(b'chacha20-ietf-poly1305:secret-word').decode().rstrip('=') + '@203.0.113.14:8388#Outline',
    'hysteria2://let-me-in@203.0.113.15:443/?sni=hy.example.com&obfs=salamander&obfs-password=cover#Hysteria',
    f'tuic://{UUID}:tuic-pass@203.0.113.16:443?congestion_control=bbr&alpn=h3&sni=tu.example.com#Tuic',
    f'wireguard://{quote(SECRET, safe="")}@203.0.113.17:51820?publickey={quote(PEER, safe="")}'
    '&address=10.7.0.2%2F32&mtu=1420&reserved=1%2C2%2C3#Own%20WireGuard',
    'socks5://buyer:seller-pass@203.0.113.18:1080#Bought%20proxy',
    'vless://' + UUID + '@[2001:db8::10]:443?security=tls&sni=six.example.com&type=tcp#Six',
))
SUBSCRIPTION = 'https://seller.invalid/sub/0123456789abcdef?token=secret'
#: Proxies that the person has bought, and the password of that list.
BOUGHT = ('http://buyer:one-pass@203.0.113.21:3128', 'socks5://buyer:two-pass@203.0.113.22:1080', 'http://203.0.113.23:8080')
PASSWORD = 'an invented password'
#: Addresses of the lists for checks.
LISTED = ('http://198.51.100.1:8080', 'http://198.51.100.2:3128', 'socks5://198.51.100.3:1080', 'socks4://198.51.100.4:4145')
SOURCE = 'https://lists.invalid/mine.txt'


class Refused(Exception):
    """The program answered a request with an error of its own."""

    def __init__(self, status, body):
        self.status, self.body = status, body
        super().__init__(f'{status} {json.dumps(body, ensure_ascii=False)[:300]}')


class Page:
    """What an open page of the program can do: read, send and wait for a job of the connection."""

    def __init__(self, port):
        self.port, self.pass_ = int(port), None

    def _send(self, method, path, body=None, *, patience=60):
        headers = {'X-Workbench-Request': 'gui', 'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin',
                   'Sec-Fetch-Dest': 'empty', 'Origin': f'http://127.0.0.1:{self.port}', 'X-Workbench-Language': 'en'}
        if self.pass_:
            headers['X-Workbench-Session'] = self.pass_
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers['Content-Type'] = 'application/json'
        link = http.client.HTTPConnection('127.0.0.1', self.port, timeout=patience)
        try:
            link.request(method, path, data, headers)
            reply = link.getresponse()
            raw = reply.read()
        finally:
            link.close()
        try:
            value = json.loads(raw)
        except ValueError:
            value = raw.decode('utf-8', 'replace')
        if reply.status != 200:
            raise Refused(reply.status, value)
        return value

    def open(self):
        self.pass_ = None
        self.pass_ = self._send('POST', '/api/session', {})['session']
        return self

    def get(self, path):
        return self._send('GET', path)

    def post(self, path, **body):
        """A check or a timetable holds the folder for a moment. Then the person presses the button again."""
        end = time.monotonic() + 20
        while True:
            try:
                return self._send('POST', path, body)
            except Refused as exc:
                if exc.status != 409 or time.monotonic() > end:
                    raise
            time.sleep(1)

    def act(self, action, **fields):
        """One action of the connection. A job is followed to its end."""
        reply = self._send('POST', '/api/unblock', dict(action=action, **fields))
        if not reply.get('ok'):
            raise Refused(200, reply)
        if 'job' not in reply or action in ('cancel', 'answer'):
            return reply
        end = time.monotonic() + 120
        while time.monotonic() < end:
            jobs = self._send('POST', '/api/unblock', dict(action='state'))['jobs']
            row = next((item for item in jobs if item['id'] == reply['job']), None)
            if row is None or row['state'] != 'running':
                if row and row['state'] == 'failed':
                    raise Refused(200, row)
                return row
            time.sleep(.3)
        raise Refused(200, dict(code='job_never_ends', action=action))

    def state(self):
        return self._send('POST', '/api/unblock', dict(action='state'))


def by_name(page):
    """The servers of the person by their names. The ids belong to the version."""
    return {row['name']: row for row in page.state()['nodes']}


# -- what the person does, one function for each thing ----------------------

@contextmanager
def own_proxies():
    """Two proxies on this computer that answer every site themselves, and one that is switched off."""
    class Proxy(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header('Content-Length', '2')
            self.end_headers()
            self.wfile.write(b'ok')

        def log_message(self, *_):
            pass

    servers = [ThreadingHTTPServer(('127.0.0.1', 0), Proxy) for _ in range(3)]
    addresses = [f'http://127.0.0.1:{server.server_port}' for server in servers]
    for server in servers[:2]:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    servers[2].server_close()
    try:
        yield addresses
    finally:
        for server in servers[:2]:
            server.shutdown()
            server.server_close()


def add_keys(page):
    done = page.act('add', text=KEYS)
    if done['added'] != len(KEYS.splitlines()):
        raise Refused(200, done)


def subscribe(page):
    """The seller cannot be reached, so the address stays in the list with its error."""
    try:
        page.act('subscribe', url=SUBSCRIPTION)
    except Refused as exc:
        if 'source_' not in str(exc):
            raise


def name_a_server(page):
    page.act('rename', id=by_name(page)['Trojan']['id'], name='Кухня и дача')


def switch_a_server_off(page):
    page.act('enable', ids=[by_name(page)['Old VMess']['id']], enabled=False)


def star_a_server(page):
    page.act('countries.star', id=by_name(page)['Hysteria']['id'], on=True)


def choose_a_server(page):
    page.act('select', id=by_name(page)['Home Reality']['id'])


#: The switches of the connection, one after another. A version takes those that it has.
OPTIONS = (
    dict(mode='blocked'), dict(domains=['video.example.com', 'news.example.org']),
    dict(direct_domains=['bank.example.com', 'shop.example.net']), dict(must_open=['https://forum.example.com/']),
    dict(avoid_countries=['FR', 'IT']), dict(country='NL'), dict(tell_lost=False), dict(own_place='DE'), dict(strange_on=True),
    dict(home_off=True), dict(auto=True), dict(use_desync=True), dict(system_proxy=False), dict(checked_only=True),
    dict(weak_link=True), dict(two_paths=True), dict(site_countries={'bank.example.com': 'DE'}), dict(first_way=True),
    dict(first_way_blocked=True), dict(kill_switch=True), dict(use_desync=False), dict(hide_address=True),
    dict(strict_network=True), dict(shield='two', entry_country='PL', own_place='DE'))


def choose_connection(page):
    for wish in OPTIONS:
        try:
            page.act('save_options', **wish)
        except Refused as exc:
            if 'invalid_request' not in str(exc):
                raise Refused(exc.status, dict(wish=wish, answer=exc.body)) from None


def order_countries(page):
    page.act('countries.order', order='name')


def no_helpers(page):
    page.act('guard.save', helpers=True)


def port_for_a_server(page):
    try:
        page.act('port.add', id=by_name(page)['Outline']['id'])
    except Refused as exc:
        if 'core_missing' not in str(exc):          # The number is kept, and the port opens with the component.
            raise


def watch_by_the_clock(page):
    page.act('watch.every', minutes=45, least=3)
    page.act('address.every', minutes=30)


def link_of_a_mobile_proxy(page):
    page.act('address.save_link', url='https://rotate.invalid/change?key=secret', interval=120)


def pin_a_site(page):
    page.act('site.pin', site='shop.example.net', id=by_name(page)['Hysteria']['id'])


def encrypted_keys(page):
    page.act('vault.enable')


def check_proxies(page):
    """A real check of own proxies, so there is a history with results, and marks on them."""
    with own_proxies() as addresses:
        made = page.post('/api/collections', name='At home')['collection']
        page.post('/api/collections/members', collection=made, proxies=addresses)
        settings = dict(page.get('/api/settings'), use_sources=False, proxies='', collection=made, attempts=1, timeout=3,
                        connect_timeout=2, prefilter=0, targets=[dict(name='Shop', url='http://shop.invalid/health', statuses=[200],
                                                                     contains='ok', headers={}, method='GET')])
        page.post('/api/start', action='run', settings=settings)
        end = time.monotonic() + 180
        while page.get('/api/state').get('running'):
            if time.monotonic() > end:
                raise Refused(200, dict(code='check_never_ends'))
            time.sleep(.5)
    rows = page.get('/api/results')['rows']
    good = [row['proxy'] for row in rows if row['proxy'] in addresses[:2]]
    page.post('/api/results/bulk', op='favorite', scope='selected', proxies=good[:1])
    page.post('/api/results/bulk', op='tag', tag='home', scope='selected', proxies=good)
    page.post('/api/results/bulk', op='note', note='Работает с телевизором', scope='selected', proxies=good[:1])


def pool(page):
    page.post('/api/pools/create', id='shop', desired=2, minimum=1, reserve=1)
    page.post('/api/gateway/config', pool_id='shop')


def port_for_a_group(page):
    page.post('/api/group-ports', action='save', name='Work', port=18811, protocol='http', country='DE', max_latency=900, tag='home',
              pool_id='', limit_bytes=500_000_000, period='month')


def change_of_exit(page):
    settings = page.post('/api/rotation', action='status')['settings']
    settings.update(enabled=True, hosts=['shop.example.net'], interval_seconds=600, tiers=['public'])
    page.post('/api/rotation', action='save', settings=settings)


def checks_settings(page):
    settings = page.get('/api/settings')
    settings.update(attempts=4, timeout=11, connect_timeout=5, workers=33, rate=44, min_success=.5, countries='DE,NL', use_sources=True, collection='',
                    proxies='\n'.join(LISTED), denylist='198.51.100.200\nbad.example.com', max_latency=1500, prefilter=256,
                    targets=[dict(name='My shop', url='https://shop.example.net/health', statuses=[200, 204], contains='ok',
                                  headers={}, method='GET')])
    page.post('/api/settings', **settings)


def sources(page):
    page.post('/api/sources/add', url=SOURCE)
    rows = page.get('/api/source-catalog')['selection']['selected_ids']
    page.post('/api/sources/toggle', id=next(row for row in rows if row.startswith('cur-')), disabled=True)


def lists(page):
    made = page.post('/api/collections', name='For the shop')
    page.post('/api/collections/members', collection=made['collection'], proxies=list(LISTED))


def views(page):
    page.post('/api/views', name='Fast in Europe', query=dict(country='DE', sort='speed', min_success='0.5'),
              columns=['proxy', 'country', 'latency'])


def timetable(page):
    page.post('/api/schedules/action', action='add', id='night', interval_minutes=360, timezone='Europe/Berlin',
              quiet_hours=['22:00-07:00'])
    page.post('/api/schedules/action', action='add', id='weekend', interval_minutes=720)
    page.post('/api/schedules/action', action='disable', id='weekend')


def service_set(page):
    presets = [row['id'] for row in page.get('/api/service-catalog')['presets'][:3]]
    page.post('/api/service-catalog/save', id='my-set', title='Мои сервисы', preset_ids=presets, combination='all')


def bought_proxies(page):
    """The list behind a password of its own."""
    page.post('/api/personal/vault-create', password=PASSWORD, confirm=True)
    seen_ = page.post('/api/personal/preview', text='\n'.join(BOUGHT))
    page.post('/api/personal/import', ticket=seen_['ticket'], storage='file', provider='Seller', note='до марта')


def no_updates(page):
    page.post('/api/version-notice', action='self-configure', enabled=False)


def keep_the_connection(page):
    page.post('/api/version-notice', action='self-keep-connection', enabled=True)


def spare_places(page):
    page.post('/api/version-notice', action='self-fallback', enabled=True, mirror='')


def icon_and_login(page):
    """The icon beside the clock and the start at login, with the rotating proxy."""
    now = page.post('/api/tray-settings', action='status')
    if not now.get('supported'):
        page.post('/api/desktop/action', action='autostart-on')
        return
    done = page.post('/api/tray-settings', action='save', enabled=True, autostart=bool(now.get('login_supported')),
                     gateway=bool(now.get('login_supported')), confirmed=True)
    if not done.get('ok'):
        raise Refused(200, done)


def api_key(page):
    page.post('/api/api-keys/bootstrap', name='My scripts')


#: In this order, because some choices need an earlier one.
DONE = (add_keys, subscribe, name_a_server, switch_a_server_off, star_a_server, choose_a_server, choose_connection, order_countries,
        no_helpers, port_for_a_server, watch_by_the_clock, link_of_a_mobile_proxy, pin_a_site, encrypted_keys, check_proxies, pool,
        port_for_a_group, change_of_exit, checks_settings, sources, lists, views, timetable, service_set, bought_proxies, no_updates,
        keep_the_connection, spare_places, icon_and_login, api_key)
#: What needs a real computer of the person: a key store, a desktop, a login.
REAL = frozenset((encrypted_keys, icon_and_login))


def fill(page, *, real=True):
    """Make every choice that this version has. Returns what it did not take, by name."""
    refused = {}
    for step in DONE:
        if step in REAL and not real:
            continue
        try:
            step(page)
        except (Refused, KeyError, IndexError, StopIteration, TypeError) as exc:
            refused[step.__name__] = f'{type(exc).__name__}: {exc}'
    return refused


# -- what the person sees ----------------------------------------------------

def _pick(row, *names):
    return {name: row[name] for name in names if name in row}


def _servers(page):
    state = page.state()
    names = {row['id']: row['name'] for row in state['nodes']}
    found = {'server ' + row['name']: _pick(row, 'kind', 'server', 'port', 'transport', 'security', 'sni', 'source', 'enabled', 'star')
             for row in state['nodes']}
    found['the chosen server'] = names.get(state['session'].get('selected'))
    for row in state['subscriptions']:
        found['subscription ' + row['host']] = _pick(row, 'id', 'name', 'enabled')
    return found


def _options(page):
    return page.state()['options']


def _clock(page):
    many = page.state()['many']
    return dict(address_every=many['turn']['minutes'], watch_every=many['watch']['minutes'], watch_least=many['watch']['least'],
                ports=[_pick(row, 'name', 'port') for row in many['ports']['rows']])


def _saved(page):
    state = page.state()
    return dict(mobile_link=state['saved']['address_link'], helpers=state['guard']['helpers'],
                order=page.act('countries')['result']['order'] if 'job' in page._send(
                    'POST', '/api/unblock', dict(action='countries')) else page.act('countries').get('order'))


def _pins(page):
    return {row['site']: row['name'] for row in page.act('site.pins')['items']}


def _locks(page):
    return _pick(page.act('vault.status'), 'state', 'enabled', 'provider')


def _settings(page):
    found = page.get('/api/settings')
    selection = found.pop('source_selection')
    # The lists of the program itself change with it. The person's own and the switched off ones must not.
    found.pop('sources')
    return dict(found, own_lists=sorted(json.dumps(row, sort_keys=True) for row in selection['custom_sources']),
                lists_off=sorted(selection['download_disabled_ids']))


def _collections(page):
    return {row['name'] if row['kind'] == 'private' else row['id']: _pick(row, 'kind', 'members', 'archived')
            for row in page.get('/api/collections')['collections']}


def _views(page):
    return {row['name']: _pick(row, 'query', 'columns') for row in page.get('/api/views')['views']}


def _schedules(page):
    return {row['id']: dict(_pick(row, 'kind', 'enabled', 'interval_minutes', 'timezone', 'pool_id', 'windows', 'quiet_hours', 'runs'),
                            paused_by_person=row['pause_reason'] == 'paused_user') for row in page.get('/api/schedules')['schedules']}


def _sets(page):
    return {row['id']: _pick(row, 'title', 'version', 'required', 'optional', 'combination', 'min_passes')
            for row in page.get('/api/service-catalog')['sets'] if row['id'] == 'my-set'}


def _results(page):
    found = {}
    for row in page.get('/api/results?view=all')['rows']:
        found[row['proxy']] = _pick(row, 'favorite', 'tags', 'note', 'excluded')
    return dict(found, annotations=page.get('/api/annotations'))


def _pools(page):
    pools = page.get('/api/pools')['pools']
    return dict({row['id']: _pick(row, 'desired', 'minimum', 'reserve', 'collection_id', 'profile_id') for row in pools},
                gateway=page.get('/api/gateway/options')['bindings'])


def _groups(page):
    return {row['name']: {key: row.get(key) for key in ('port', 'protocol', 'country', 'max_latency', 'tag', 'pool_id', 'limit_bytes',
                                                        'period')} for row in page.get('/api/group-ports')['groups']}


def _rotation(page):
    found = page.post('/api/rotation', action='status')
    return dict(found['settings'], chosen=found['chosen'])


def _bought(page):
    try:
        page.post('/api/personal/vault-unlock', password=PASSWORD)
    except Refused as exc:
        if 'vault_exists' not in str(exc):      # That means: it is open already.
            raise
    return {row['proxy']: _pick(row, 'login', 'provider', 'note', 'expires', 'storage', 'limit_mb')
            for row in page.post('/api/personal/list')['items']}


def _updates(page):
    found = page.get('/api/version-notice')
    return _pick(found['own'], 'auto', 'keep_connection', 'fallback_enabled', 'custom_mirror')


def _desktop(page):
    found = page.post('/api/tray-settings', action='status')
    login = page.get('/api/desktop')['autostart'] or {}
    return dict(_pick(found, 'enabled', 'autostart', 'gateway'), login=login.get('enabled'))


def _keys(page):
    return {row['name']: _pick(row, 'id', 'prefix', 'state', 'permissions', 'scope') for row in page.post('/api/api-keys/list')['keys']}


SEEN = dict(servers=_servers, connection=_options, clock=_clock, saved=_saved, pins=_pins, locks=_locks, checks=_settings,
            lists=_collections, views=_views, schedules=_schedules, services=_sets, results=_results, pools=_pools, groups=_groups,
            rotation=_rotation, bought=_bought, updates=_updates, desktop=_desktop, api_keys=_keys)


def see(page):
    """Everything that a person would miss, without what changes by itself: times, counters, the numbers of a process."""
    found = {}
    for topic, look in SEEN.items():
        try:
            found[topic] = look(page)
        except (Refused, KeyError, TypeError) as exc:
            found[topic] = f'cannot be seen: {type(exc).__name__}: {exc}'
    return found


# -- what is missing ---------------------------------------------------------

def lost(before, after):
    """The same as `compare` for two pictures of `see`, without the topics that the version of before did not have."""
    return compare({topic: value for topic, value in before.items() if type(value) is not str}, after)


def compare(before, after, path=''):
    """Lines about everything that was there before and is gone or different. New things are no loss."""
    if type(before) is dict and type(after) is dict:
        return [line for key, value in before.items() for line in (
            compare(value, after[key], f'{path}/{key}') if key in after else [f'{path}/{key}: gone, was {_short(value)}'])]
    if type(before) is list and type(after) is list and before and type(before[0]) is dict and len(before) == len(after):
        return [line for index, (left, right) in enumerate(zip(before, after)) for line in compare(left, right, f'{path}/{index}')]
    return [] if before == after else [f'{path}: {_short(before)} -> {_short(after)}']


def _short(value):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return text if len(text) <= 200 else text[:200] + '...'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='what', required=True)
    for name in ('fill', 'see'):
        one = sub.add_parser(name)
        one.add_argument('port', type=int)
        one.add_argument('out', type=Path)
        one.add_argument('--not-real', action='store_true', help='leave the key store, the icon and the login of this computer alone')
    one = sub.add_parser('compare')
    one.add_argument('before', type=Path)
    one.add_argument('after', type=Path)
    args = parser.parse_args(argv)
    if args.what == 'compare':
        rows = lost(*(json.loads(path.read_text(encoding='utf-8')) for path in (args.before, args.after)))
        print('\n'.join(rows) or 'nothing is missing')
        return bool(rows)
    page = Page(args.port).open()
    if args.what == 'fill':
        for name, why in fill(page, real=not args.not_real).items():
            print(f'not taken: {name}: {why}', file=sys.stderr)
    args.out.write_text(json.dumps(see(page), ensure_ascii=False, indent=1, sort_keys=True), encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
