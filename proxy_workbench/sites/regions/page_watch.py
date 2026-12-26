"""Desktop, CLI and job runner share one watch list in the workbench database."""
import asyncio
from contextlib import closing
import json
import os
import re
import time
from urllib import request

from proxy_workbench.base import i18n
from proxy_workbench.base.maintenance import exclusive_lock
from proxy_workbench.base.storage import db
from proxy_workbench.gateway.rotation import native_alerts
from proxy_workbench.proxies.export import events
from proxy_workbench.proxies.sources.http import SourceFetchError
from . import page_countries as pages, page_price


_TABLE = """CREATE TABLE IF NOT EXISTS page_watch(
    id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT UNIQUE NOT NULL, countries TEXT NOT NULL,
    channels TEXT NOT NULL, due REAL NOT NULL, history TEXT NOT NULL)"""
HOUR = 3600
CHANNELS = ('desktop', 'telegram', 'webhook')
# The site itself has answered. Everything else happened on the way to it: our proxies or the internet connection.
ANSWERS = {'open', 'login', 'captcha', 'http', 'redirect', 'empty', 'large'}


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _send(channel, event):
    countries = ', '.join(event['countries'])
    text = (f'Изменилась цена или доступность страницы №{event["id"]} ({countries}).'
            if i18n.LANG == 'ru' else f'Price or availability changed for page #{event["id"]} ({countries}).')
    if channel == 'desktop':
        program = native_alerts.executable()
        return bool(program and native_alerts.show(program, native_alerts.APP_NAME, text))
    if channel == 'webhook':
        endpoint = events._endpoint(os.environ.get('PROXY_WORKBENCH_PAGE_WEBHOOK'))
        key = f'page-{event["id"]}-{event["at"]}'
        return bool(endpoint and 200 <= events._post(endpoint, event, key) < 300)
    if channel == 'telegram':
        bot = os.environ.get('PROXY_WORKBENCH_TELEGRAM_BOT', '')
        chat = os.environ.get('PROXY_WORKBENCH_TELEGRAM_CHAT', '')
        if not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]+', bot) or not re.fullmatch(r'-?[0-9]+', chat):
            return False
        payload = json.dumps(dict(chat_id=chat, text=text)).encode()
        message = request.Request(f'https://api.telegram.org/bot{bot}/sendMessage', data=payload,
                                  headers={'Content-Type': 'application/json'})
        with request.build_opener(_NoRedirect()).open(message, timeout=8) as reply:
            return reply.status == 200 and json.loads(reply.read(8192)).get('ok') is True
    return False


def _answer(row, url):
    """Opened or not, and the price. None when the site has not said it."""
    status = row['status'] or 0
    # A proxy can answer with these itself. Inside of HTTPS only the site speaks.
    if row['reason'] not in ANSWERS or status in (407, 408, 429) or status >= 500 and not url.startswith('https://'):
        return None
    return [row['opened'], row['price']]


def _alike(one, two):
    return one[0] == two[0] and page_price.same(one[1], two[1])


def _summary(rows, history=(), url=''):
    """The new sample, and the countries to tell about.

    `state` remembers for each country what holds now and what one answer has shown since. A change counts when the
    next answer shows it too: free proxies differ, and one of them can get another page or stand in another country.
    """
    now = int(time.time())
    before = history[0].get('state', {}) if history else {}
    countries, moves = dict(before.get('countries', {})), []
    for row in rows:
        seen = _answer(row, url)
        if seen is None:
            continue
        holds, once = countries.get(row['country'], (seen, None))
        if _alike(holds, seen):
            once = None
        elif once and _alike(once, seen):
            moves.append((row['country'], holds, seen))
            holds, once = seen, None
        else:
            once = seen
        countries[row['country']] = [holds, once]
    # The countries notice one new price at different hours. It is told once.
    told = [one for one in before.get('told', []) if one[2] > now - 24 * HOUR]
    news = [country for country, old, new in moves
            if not (old[0] and new[0] and any(_alike(a, old) and _alike(b, new) for a, b, _ in told))]
    told = [one for one in told if not any(_alike(one[1], old) for _, old, _ in moves)]
    told += [[old, new, now] for _, old, new in moves if old[0] and new[0]]
    return dict(at=now, rows=rows, changes=[move[0] for move in moves], failed=[],
                state=dict(countries=countries, told=told)), news


def _silent(sample, url):
    return not any(_answer(row, url) for row in sample['rows'])


def _report(snapshot):
    return dict({key: value for key, value in snapshot.items() if key != 'state'}, csv=pages.table(snapshot['rows']))


def _watches(conn, pool):
    found = []
    for row in conn.execute('SELECT id,url,due,countries,channels FROM page_watch ORDER BY id'):
        countries = json.loads(row['countries'])
        found.append(dict(id=row['id'], url=row['url'], due=int(row['due']), countries=countries,
                          channels=json.loads(row['channels']), waiting=not any(pool.get(code) for code in countries)))
    return found


def _measure(url, countries, pool):
    try:
        return asyncio.run(pages.compare(url, countries, pool))
    except (SourceFetchError, TimeoutError) as exc:
        if getattr(exc, 'code', 'SOURCE_DNS_ERROR') == 'SOURCE_DNS_ERROR':
            raise ValueError('lookup') from None
        raise


def action(data, body):
    if type(body) is not dict:
        raise ValueError
    op = body.get('action')
    if op in ('list', 'history', 'stop'):
        if op == 'list':
            if set(body) != {'action'}:
                raise ValueError
            pool = pages.available(data)
            countries = list(pool)
            result = dict(countries=countries, defaults=countries[:10], watches=[])
            if not (data / db.DB_FILENAME).is_file():
                return result
        elif set(body) != {'action', 'id'} or type(body['id']) is not int or not 1 <= body['id'] < 2**63:
            raise ValueError
        with closing(db.connect(data / db.DB_FILENAME, read_only=op != 'stop')) as conn:
            db.assert_current(conn)
            if op == 'list':
                if db._table_exists(conn, 'page_watch'):
                    result['watches'] = _watches(conn, pool)
                return result
            if op == 'stop':
                conn.execute('DELETE FROM page_watch WHERE id=?', (body['id'],))
                return dict(watches=_watches(conn, pages.collection(data)))
            row = conn.execute('SELECT history FROM page_watch WHERE id=?', (body['id'],)).fetchone()
            if not row:
                raise ValueError
            history = json.loads(row[0])
            history[0].pop('state', None)
            return dict(_report(history[0]), history=history)
    if op == 'blacklist':
        from . import page_blacklist
        if body.keys() - {'action', 'ip'}:
            raise ValueError
        ip_value = body.get('ip', '')
        if ip_value is not None and (type(ip_value) is not str or len(ip_value) > 64):
            raise ValueError
        return page_blacklist.check_blacklist(ip=ip_value or '')
    if op in ('compare', 'speed', 'owner_vpn'):
        from . import page_owner_vpn, page_speed, page_views
        allowed = {
            'compare': {'action', 'url', 'countries', 'search_query', 'search_engine', 'search_url',
                        'measure_speed', 'samples', 'respect_robots'},
            'speed': {'action', 'url', 'countries', 'samples', 'respect_robots'},
            'owner_vpn': {'action', 'url', 'countries', 'compare_direct', 'respect_robots'},
        }[op]
        if body.keys() - allowed:
            raise ValueError
        respect_robots = body.get('respect_robots', True)
        if type(respect_robots) is not bool:
            raise ValueError
        url = pages.address(body.get('url'))
        requested = body.get('countries')
        if requested is not None:
            requested = pages.selection(requested, {})
        samples = body.get('samples', page_speed.DEFAULT_SAMPLES)
        if op in ('compare', 'speed'):
            if type(samples) is not int or not 1 <= samples <= page_speed.MAX_SAMPLES:
                raise ValueError
        if op == 'compare':
            search_query = body.get('search_query', '')
            search_engine = body.get('search_engine', 'duckduckgo')
            search_url = body.get('search_url', '')
            measure_speed = body.get('measure_speed', False)
            if (type(search_query) is not str or type(search_engine) is not str
                    or type(search_url) is not str or type(measure_speed) is not bool):
                raise ValueError
            page_views.search_target(search_query, search_engine, search_url)
        if op == 'owner_vpn':
            compare_direct = body.get('compare_direct', False)
            if type(compare_direct) is not bool:
                raise ValueError
        with exclusive_lock(data / 'page-check.lock'):
            pool = pages.available(data, requested)
            countries = requested or pages.selection(None, pool)
            try:
                if op == 'compare':
                    return asyncio.run(page_views.compare_views(
                        url, countries, pool,
                        search_query=search_query, search_engine=search_engine, search_url=search_url,
                        respect_robots=respect_robots, measure_speed=measure_speed, speed_samples=samples,
                    ))
                if op == 'speed':
                    return asyncio.run(page_speed.measure_countries(
                        url, countries, pool, samples=samples, respect_robots=respect_robots,
                    ))
                return asyncio.run(page_owner_vpn.check_owner_vpn(
                    url, countries, pool, compare_direct=compare_direct, respect_robots=respect_robots,
                ))
            except (SourceFetchError, TimeoutError) as exc:
                if getattr(exc, 'code', 'SOURCE_DNS_ERROR') == 'SOURCE_DNS_ERROR':
                    raise ValueError('lookup') from None
                raise
    if op not in ('check', 'watch') or body.keys() - {'action', 'url', 'countries', 'channels'}:
        raise ValueError
    if op == 'check' and 'channels' in body:
        raise ValueError
    channels = body.get('channels', ['desktop'])
    if type(channels) is not list or len(channels) > 3 or any(c not in CHANNELS for c in channels):
        raise ValueError
    url = pages.address(body.get('url'))
    requested = body.get('countries')
    if requested is not None:
        requested = pages.selection(requested, {})
    with exclusive_lock(data / 'page-check.lock'):
        pool = pages.available(data, requested)
        countries = requested or pages.selection(None, pool)
        if op == 'watch':
            with closing(db.open_db(data / db.DB_FILENAME)[0]) as conn:
                conn.execute(_TABLE)
                watches = _watches(conn, pool)
                if len(watches) >= 10 or any(item['url'] == url for item in watches):
                    raise ValueError('watch_limit')
        sample, _ = _summary(_measure(url, countries, pool), url=url)
        result = _report(sample)
        if op == 'watch':
            with closing(db.connect(data / db.DB_FILENAME)) as conn:
                cursor = conn.execute('INSERT INTO page_watch(url,countries,channels,due,history) VALUES(?,?,?,?,?)',
                                      (url, json.dumps(countries), json.dumps(sorted(set(channels))),
                                       time.time() + HOUR, json.dumps([sample])))
                result.update(id=cursor.lastrowid, watches=_watches(conn, pool))
        return result


def run_due(data):
    """Run one due page outside calendar locks. Reserve the hour before network I/O."""
    with exclusive_lock(data / 'page-check.lock'), closing(db.connect(data / db.DB_FILENAME)) as conn:
        now = time.time()
        saved = conn.execute('SELECT * FROM page_watch WHERE due<=? ORDER BY due LIMIT 1', (now,)).fetchone()
        if not saved:
            return
        watch = saved['id']
        conn.execute('UPDATE page_watch SET due=? WHERE id=?', (now + HOUR, watch))
        history = json.loads(saved['history'])
        countries = pages.selection(json.loads(saved['countries']), {})
        pool = pages.available(data, countries)
        try:
            rows = _measure(saved['url'], countries, pool)
        except ValueError as exc:
            rows = [dict(country=c, opened=False, reason='lookup' if str(exc) == 'lookup' else 'badAddress', title='',
                         language='', price='', price_note='', status=None, attempts=0, ms=0,
                         checked_at=int(time.time())) for c in countries]
        sample, news = _summary(rows, history, saved['url'])
        history[0].pop('state', None)
        # Nights without internet or proxies must not push the prices out of the history.
        idle = _silent(sample, saved['url']) and _silent(history[0], saved['url'])
        history = [sample, *history[1 if idle else 0:89]]
        updated = conn.execute('UPDATE page_watch SET history=? WHERE id=?', (json.dumps(history), watch))
        if not updated.rowcount or not news:
            return
        event = dict(event='page_changed', id=watch, at=sample['at'], countries=news)
        for channel in json.loads(saved['channels']):
            try:
                if _send(channel, event):
                    continue
            except Exception:
                # A delivery exception can contain the bot or webhook URL.
                pass
            sample['failed'].append(channel)
        if sample['failed']:
            conn.execute('UPDATE page_watch SET history=? WHERE id=?', (json.dumps(history), watch))
