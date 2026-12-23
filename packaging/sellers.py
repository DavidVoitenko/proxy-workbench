"""The tables of the guide "A VPN of your own", made from the one file with the facts.

    python packaging/sellers.py            # say whether both guides match the file
    python packaging/sellers.py --write    # put the tables into the guides

Prices grow old. Read every page in `sources` again, correct docs/_data/sellers.json, set `checked`
to that day and run this with --write. tests/project/test_sellers.py asks for it after 120 days.
"""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
FACTS = ROOT / 'docs' / '_data' / 'sellers.json'
GUIDES = {'en': ROOT / 'docs' / 'start' / 'buy-own-vpn.md', 'ru': ROOT / 'docs' / 'start' / 'buy-own-vpn.ru.md'}
MAX_DAYS = 120
MONTHS = 'января февраля марта апреля мая июня июля августа сентября октября ноября декабря'.split()

WORDS = {
    'en': dict(server=('Seller', 'Smallest plan that fits', 'Where', 'How to pay', 'What they ask', 'How to try'),
               proxy=('Seller', 'Data centre', 'Home', 'Mobile', 'How to pay', 'What they ask', 'How to try'),
               memory='memory', traffic='traffic', month='a month', hour='an hour', none='not found', sources='Pages'),
    'ru': dict(server=('Продавец', 'Самый маленький подходящий тариф', 'Где', 'Чем платить', 'Что спросят', 'Как попробовать'),
               proxy=('Продавец', 'Дата-центр', 'Домашние', 'Мобильные', 'Чем платить', 'Что спросят', 'Как попробовать'),
               memory='памяти', traffic='трафик', month='в месяц', hour='за час', none='не нашли', sources='Страницы'),
}


def load():
    return json.loads(FACTS.read_text(encoding='utf-8'))


def day(value, lang):
    when = date.fromisoformat(value)
    return f'{when.day} {MONTHS[when.month - 1]} {when.year}' if lang == 'ru' else f'{when.day} {when:%B} {when.year}'


def money(value, currency, lang):
    text = f'{value:.2f}'.removesuffix('.00') if value >= 1 else f'{value:g}'
    sign = {'USD': '$', 'EUR': '€'}[currency]
    return f'{text.replace(".", ",")} {sign}' if lang == 'ru' else sign + text


def memory(value, lang):
    size, unit = (value // 1024, ('GB', 'ГБ')) if value >= 1024 else (value, ('MB', 'МБ'))
    return f'{size} {unit[lang == "ru"]}'


def _pages(row):
    """The first page is behind the name. The others stand as numbers."""
    return ' '.join(f'[{number}]({url})' for number, url in enumerate(row['sources'][1:], 2))


def _table(head, rows):
    return '\n'.join(['| ' + ' | '.join(head) + ' |', '| ' + ' | '.join('---' for _ in head) + ' |',
                      *('| ' + ' | '.join(row) + ' |' for row in rows)])


def servers(facts, lang):
    words, rows = WORDS[lang], []
    for row in facts['servers']:
        price = f'**{money(row["price"], row["currency"], lang)}** {words["month"]}'
        if row['hourly']:
            price += f', {money(row["hourly"], row["currency"], lang)} {words["hour"]}'
        plan = f'{row["plan"]}: {memory(row["memory_mb"], lang)} {words["memory"]}, {words["traffic"]} {row["traffic"][lang]}. {price}'
        if row['price_note']:
            plan += '. ' + row['price_note'][lang]
        rows.append((f'[{row["name"]}]({row["sources"][0]}), {row["country"][lang]} {_pages(row)}'.rstrip(), plan, row['places'][lang],
                     row['pay'][lang], row['asks'][lang], row['try'][lang]))
    return _table(words['server'], rows)


def logins(facts, lang):
    return '\n'.join(f'- {row["name"]}: {row["login"][lang]}' for row in facts['servers'] if row['login'])


def proxies(facts, lang):
    words = WORDS[lang]
    return _table(words['proxy'], [(
        f'[{row["name"]}]({row["sources"][0]}) {_pages(row)}'.rstrip(),
        *((row[kind] or {}).get(lang) or words['none'] for kind in ('datacentre', 'home', 'mobile')),
        row['pay'][lang], row['asks'][lang], row['try'][lang]) for row in facts['proxies']])


BLOCKS = dict(servers=servers, logins=logins, proxies=proxies, day=lambda facts, lang: (
    f'Цены и правила прочитаны на сайтах продавцов {day(facts["checked"], lang)}. С тех пор они могли измениться: перед оплатой посмотрите страницу продавца.'
    if lang == 'ru' else
    f'We read the prices and rules on the sites of the sellers on {day(facts["checked"], lang)}. They may have changed since: look at the page of the seller before you pay.'))


def render(text, facts, lang):
    for name, make in BLOCKS.items():
        begin, end = f'<!-- sellers: {name} -->', f'<!-- /sellers: {name} -->'
        if text.count(begin) != 1 or text.count(end) != 1:
            raise ValueError(f'{name}: one pair of marks is needed')
        body = make(facts, lang)
        text = re.sub(re.escape(begin) + '.*?' + re.escape(end), lambda _: f'{begin}\n\n{body}\n\n{end}', text, flags=re.S)
    return text


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', action='store_true')
    args, facts, stale = parser.parse_args(arguments), load(), []
    for lang, path in GUIDES.items():
        before = path.read_text(encoding='utf-8')
        after = render(before, facts, lang)
        if after != before:
            stale.append(path.name)
            if args.write:
                path.write_text(after, encoding='utf-8', newline='\n')
    print(('Written: ' if args.write else 'Run with --write: ') + ', '.join(stale) if stale else 'Both guides match the file.')
    return int(bool(stale) and not args.write)


if __name__ == '__main__':
    raise SystemExit(main())
