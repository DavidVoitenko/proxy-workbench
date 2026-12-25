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
from . import page_countries as pages


_TABLE = """CREATE TABLE IF NOT EXISTS page_watch(
    id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT UNIQUE NOT NULL, countries TEXT NOT NULL,
    channels TEXT NOT NULL, due REAL NOT NULL, history TEXT NOT NULL)"""
HOUR = 3600
CHANNELS = ('desktop', 'telegram', 'webhook')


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


def _summary(rows, history):
    previous = {r['country']: r for r in history[0]['rows']} if history else {}
    changes = []
    for row in rows:
        old = previous.get(row['country'])
        if old and (old['opened'], old['price']) != (row['opened'], row['price']):
            changes.append(row['country'])
    return dict(at=int(time.time()), rows=rows, changes=changes, failed=[])


def _report(snapshot):
    return dict(snapshot, csv=pages.table(snapshot['rows']))


def _watches(conn):
    return [dict(id=row['id'], url=row['url'], due=int(row['due']), countries=json.loads(row['countries']),
                 channels=json.loads(row['channels']))
            for row in conn.execute('SELECT id,url,due,countries,channels FROM page_watch ORDER BY id')]


def _measure(url, countries, pool):
    return asyncio.run(pages.compare(url, countries, pool))


def action(data, body):
    if type(body) is not dict:
        raise ValueError
    op = body.get('action')
    if op in ('list', 'history', 'stop'):
        if op == 'list':
            if set(body) != {'action'}:
                raise ValueError
            countries = list(pages.collection(data))
            result = dict(countries=countries, defaults=countries[:10], watches=[])
            if not (data / db.DB_FILENAME).is_file():
                return result
        elif set(body) != {'action', 'id'} or type(body['id']) is not int or not 1 <= body['id'] < 2**63:
            raise ValueError
        with closing(db.connect(data / db.DB_FILENAME, read_only=op != 'stop')) as conn:
            db.assert_current(conn)
            if op == 'list':
                if db._table_exists(conn, 'page_watch'):
                    result['watches'] = _watches(conn)
                return result
            if op == 'stop':
                conn.execute('DELETE FROM page_watch WHERE id=?', (body['id'],))
                return dict(watches=_watches(conn))
            row = conn.execute('SELECT history FROM page_watch WHERE id=?', (body['id'],)).fetchone()
            if not row:
                raise ValueError
            history = json.loads(row[0])
            return dict(_report(history[0]), history=history)
    if op not in ('check', 'watch') or body.keys() - {'action', 'url', 'countries', 'channels'}:
        raise ValueError
    if op == 'check' and 'channels' in body:
        raise ValueError
    channels = body.get('channels', ['desktop'])
    if type(channels) is not list or len(channels) > 3 or any(c not in CHANNELS for c in channels):
        raise ValueError
    url = pages.address(body.get('url'))
    with exclusive_lock(data / 'page-check.lock'):
        pool = pages.collection(data)
        countries = pages.selection(body.get('countries'), pool)
        if op == 'watch':
            with closing(db.open_db(data / db.DB_FILENAME)[0]) as conn:
                conn.execute(_TABLE)
                watches = _watches(conn)
                if len(watches) >= 10 or any(item['url'] == url for item in watches):
                    raise ValueError('watch_limit')
        sample = _summary(_measure(url, countries, pool), [])
        result = _report(sample)
        if op == 'watch':
            with closing(db.connect(data / db.DB_FILENAME)) as conn:
                cursor = conn.execute('INSERT INTO page_watch(url,countries,channels,due,history) VALUES(?,?,?,?,?)',
                                      (url, json.dumps(countries), json.dumps(sorted(set(channels))),
                                       time.time() + HOUR, json.dumps([sample])))
                result.update(id=cursor.lastrowid, watches=_watches(conn))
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
        pool = pages.collection(data)
        countries = pages.selection(json.loads(saved['countries']), pool)
        try:
            rows = _measure(saved['url'], countries, pool)
        except (ValueError, TimeoutError):
            rows = [dict(country=c, opened=False, reason='badAddress', title='', language='', price='',
                         status=None, attempts=0, ms=0, checked_at=int(time.time())) for c in countries]
        sample = _summary(rows, history)
        history = [sample, *history[:89]]
        updated = conn.execute('UPDATE page_watch SET history=? WHERE id=?', (json.dumps(history), watch))
        if not updated.rowcount or not sample['changes']:
            return
        event = dict(event='page_changed', id=watch, at=sample['at'], countries=sample['changes'])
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
