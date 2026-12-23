# SPDX-License-Identifier: GPL-3.0-only
"""Writes proxies.json: spellings of proxies, and what the desktop reads in them.

    python native/android-vpn/tests/desktop/proxies.py

ProxyLinesTest compares the reader of the phone with it, and tests/android/test_android_desktop_parity.py proves that the desktop
still gives the same answers. With a file and a number it writes so many invented ones for a longer comparison.
"""
from __future__ import annotations

import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

FILE = Path(__file__).with_name('proxies.json')
#: The spellings of tests/unblock/nodes/test_unblock_proxies.py and what must not be taken for a proxy.
FIXED = (
    '1.2.3.4:8080', 'p.example.org:1080', '1.2.3.4:8080:bob:se:cr@et', 'bob:p@ss:w@rd@1.2.3.4:99', '[2001:db8::1]:1080:u:p',
    '1.2.3.4:80:user:p@h.example.org:99', '12:30', 'note: 5', 'v1.2:80', '300.1.1.1:80', '1.2.3.4:99999', '1.2.3.4:0', 'Meet at 12:30',
    'see example.org:80 there', 'https://a.example/list', 'a@b.example:22', 'key:value', '', '2001:db8::1:1080',
    'hello\r\n1.2.3.4:80\nss://x\nsocks4://h.example.org:99', '1.2.3.4:80@bob:word', 'bob:word:1.2.3.4:80', '1.2.3.4:80/bob:word',
    '1.2.3.4 : 80 : bob : word', '"1.2.3.4:80:bob:word"', '1. 1.2.3.4:80:bob:word', '1.2.3.4:80:bob:word # home',
    '1.2.3.4:80:bob:word[https://change.test/key]', 'socks5://1.2.3.4:80:bob:word', 'SOCKS5 1.2.3.4:80:bob:word', '1.2.3.4:80:bob:word:socks5',
    'tg://socks?server=1.2.3.4&port=80&user=bob&pass=word', 'https://t.me/socks?server=1.2.3.4&port=80&user=bob&pass=word',
    'https://t.me/proxy?server=1.2.3.4&port=443&secret=ab', '1.2.3.4\n80\nbob\nword', '1.2.3.4:80\nbob\nword', '1.2.3.4:80\nbob:word',
    'IP: 1.2.3.4\nPort: 80\nLogin: bob\nPassword: word', 'Host: 1.2.3.4 Port: 80 User: bob Pass: word',
    'Адрес: 1.2.3.4\nПорт: 80\nЛогин: bob\nПароль: word\nТип: SOCKS5', 'Прокси: 1.2.3.4:80\nЛогин: bob\nПароль: word',
    '{"ip": "1.2.3.4", "port": "80", "login": "bob", "password": "word"}', 'Ваш прокси 1.2.3.4:80:bob:word работает до 1.1.2027',
    '1.2.3.4:80\nЛогин: bob\nПароль: word', 'Ваш прокси\n\nsocks5://1.2.3.4:80\nlogin: bob\npassword: word\nСпасибо!',
    'Login: bob\nPassword: word\n1.2.3.4:80', 'user: bob\npass: word\nip: 1.2.3.4\nport: 80', 'Прокси 1.2.3.4:80 логин: bob пароль: word',
    '1.2.3.4:80\nЛогин bob\nПароль word', 'IP 1.2.3.4\nPort 80\nLogin bob\nPassword word',
    'IP: 1.2.3.4\nPort: 80\nHost: Germany\nLogin: bob\nPassword: word', 'ip:1.2.3.4,port:80,login:bob,password:word',
    'http://1.2.3.4:80:bob:word', 'HTTP 1.2.3.4 80 bob word', '1.2.3.4:80:bob:word:http', 'curl -x http://bob:word@1.2.3.4:80 https://example.test',
    'curl -x 1.2.3.4:80 -U bob:word https://example.test', 'https_proxy=http://bob:word@1.2.3.4:80', 'Прокси: http://bob:word@1.2.3.4:80',
    'IP: 1.2.3.4\nПорт HTTP/HTTPS: 80\nПорт SOCKS5: 81\nЛогин: bob\nПароль: word',
    'IP: 1.2.3.4\nPort: 80\nLogin: bob\nPassword: word\n\nIP: 1.2.3.5\nPort: 81\nLogin: eve\nPassword: more',
    '1.2.3.4:80\nbob:word\n\n1.2.3.5:81\neve:more', 'Login: bob\nPassword: word\n1.2.3.4:80\n\nLogin: eve\nPassword: more\n1.2.3.5:81',
    'IP: 1.2.3.4\nPort: 80\nLogin: bob\nPassword: wo,rd;x', '1.2.3.4:80 bob wo:rd', '{"ip": "1.2.3.4", "port": 80, "login": "bob", "password": "wo, r\'d"}',
    'IP: 1.2.3.4; Port: 80; Login: bob; Password: wo"rd;', '1.2.3.4 80 US elite 120ms', 'the key\nss://abc\n1.2.3.4;80;bob;word',
    'socks4://1.2.3.4:80', 'hello world', 'Meet at 12:30, room 5', 'server: 1.2.3.4\nport: 443\ntype: ss\npassword: x',
    'type: ss\nserver: 1.2.3.4\nport: 443\npassword: x', 'Server: 1.2.3.4\nPort: 443\nPassword: x\nMethod: aes-256-gcm', 'login: bob\npassword: word',
    '1.2.3.4:80:bob:', 'socks5://bob:word@1.2.3.4:80', 'socks5://1.2.3.4:80', 'http://bob:word@p.example.org:3128', 'https://bob:word@p.example.org:8443',
    'http://token@1.2.3.4:80', 'http://socks5://bob:word@1.2.3.4:80', 'socks5h://bob:word@1.2.3.4:80#Home NL', 'root@1.2.3.4:22',
    'ip,port,login,password,country\n1.2.3.4,80,bob,word,DE\n1.2.3.5,81,eve,"mo,re",Франция\n1.2.3.6,0,x,y,US',
    'IP\tПорт\tЛогин\tПароль\tТип\n1.2.3.4\t80\tbob\tword\tSOCKS5\n1.2.3.5\t81\teve\tmore\tHTTP',
    'proxy;protocol\n1.2.3.4:80:bob:word;http\n1.2.3.5:81;socks4', '[{"host":"1.2.3.4","port":80,"protocol":"socks5","speed":1.5},{"host":"1.2.3.5","port":81}]',
    '{"data":[{"ip":"1.2.3.4","http_port":80,"socks_port":81,"login":"bob","password":"word","country":"Germany"}]}',
    '["1.2.3.4:80:bob:word","5.6.7.8:81"]', '{"proxies":[{"name":"x","type":"ss","server":"1.2.3.4","port":80}]}', 'proxies:\n  - {name: x, type: http, server: 1.2.3.4, port: 80}',
    '1.2.3.4:80 5.6.7.8:81 9.10.11.12:82', '1.2.3.4:80:bob:word, 5.6.7.8:81:eve:more', '\U0001f1e9\U0001f1ea 1.2.3.4:80:bob:word', '1.2.3.4:80:bob:word | Germany',
    '✅ 1.2.3.4:80:bob:word', '- 1.2.3.4:80 (Нидерланды)', '1.2.3.4:80#Home', 'socks5 1.2.3.4 80', 'Password for the proxy bob@1.2.3.4:80 login',
)
_SEPARATORS = (':', ' ', '\t', ';', ',', '|', ' : ', '; ', ', ', ' | ')
_KINDS = ('', '', '', 'socks5', 'SOCKS5', 'http', 'HTTP', 'https', 'socks', 'socks4')
_LINKS = ('socks5://', 'http://', 'https://', 'socks://', 'socks5h://', 'SOCKS5://', 'socks4://')
_LABELS = (('IP', 'Port', 'Login', 'Password', 'Type'), ('Host', 'Port', 'User', 'Pass', 'Protocol'), ('Адрес', 'Порт', 'Логин', 'Пароль', 'Тип'),
           ('Прокси', 'Порт', 'Логін', 'Пароль', 'Тип прокси'), ('proxy ip', 'proxy port', 'username', 'password', 'type'), ('Server', 'Port', 'Username', 'Password', 'Scheme'))


def invent(seed):
    """One text as a seller, a friend or a careless export could write it."""
    pick = random.Random(seed)
    host = pick.choice(('1.2.3.4', '45.12.255.7', 'p.example.org', 'gw-1.proxy.example.com', '[2001:db8::1]', '198.51.100.20'))
    port, user = pick.choice(('80', '1080', '8000', '49155')), pick.choice(('bob', 'user-DE_1', 'a1B2c3', 'john.doe', 'customer-x-country-de', 'US'))
    word = pick.choice(('word', 'k3DE8s', 'p@ss', 'se:cr', 'x#y', 'Пароль1', 'a%20b', '12345', 'word!', 'NL'))
    kind = pick.choice(_KINDS)
    form = pick.randrange(9)
    if form <= 2:
        gap = pick.choice(_SEPARATORS)
        parts = pick.choice(((host, port, user, word), (host, port), (user, word, host, port), (f'{host}:{port}', user, word), (f'{host}:{port}', f'{user}:{word}')))
        text = gap.join(parts)
    elif form == 3:
        text = pick.choice((f'{user}:{word}@{host}:{port}', f'{host}:{port}@{user}:{word}', f'{host}:{port}/{user}:{word}', f'{user}@{host}:{port}'))
    elif form == 4:
        kind = ''
        text = pick.choice(_LINKS) + pick.choice((f'{user}:{word}@{host}:{port}', f'{host}:{port}:{user}:{word}', f'{host}:{port}', f'{host}:{port}/', f'{user}@{host}:{port}'))
        text += pick.choice(('', '', '#Name DE', ' Germany'))
    elif form <= 6:
        names, colon, end = pick.choice(_LABELS), pick.choice((': ', ':', ' = ', ' - ', ' ')), pick.choice(('\n', '\n', '; ', ', ', ' '))
        rows = [f'{names[0]}{colon}{host}', f'{names[1]}{colon}{port}', f'{names[2]}{colon}{user}', f'{names[3]}{colon}{word}']
        if kind:
            rows.append(f'{names[4]}{colon}{kind}')
        if pick.random() < .2:
            rows = [f'{names[0]}{colon}{host}:{port}', *rows[2:]]
        return pick.choice(('', '', 'Ваш заказ 1234\n', 'Hello!\n\n')) + end.join(rows) + pick.choice(('', '', '\n', '\nСпасибо!', '\n\nThanks'))
    elif form == 7:
        text = '\n'.join((host, port, user, word) if pick.random() < .5 else (f'{host}:{port}', user, word))
    else:
        text = pick.choice((f'tg://socks?server={host}&port={port}&user={user}&pass=word', f'https://t.me/socks?server={host}&port={port}',
                            f'curl -x {host}:{port} -U {user}:{word} https://example.test', f'curl --proxy socks5://{user}:word@{host}:{port} https://example.test',
                            f'Ваш прокси {host}:{port}:{user}:{word} до 01.02.2027', f'{host} {port} DE elite 120ms'))
    if kind and form != 7:
        text = pick.choice((f'{kind} {text}', f'{text} {kind}', f'{text}:{kind}', f'{kind}:{text}', f'[{kind}] {text}'))
    front, behind = pick.choice(('', '', '', '- ', '1. ', '"', '\U0001f1f3\U0001f1f1 ', '✅ ')), pick.choice(('', '', '', ' # note', ' Germany', ',', ' (NL)', ' 120ms'))
    return front + text + ('"' if front == '"' else behind)


def answer(text):
    from proxy_workbench.unblock.nodes.proxy_lines import split_plain
    rows, skipped, rest = split_plain(text)
    return dict(text=text, rows=[[row.line, row.last or 0, row.host, row.port, row.username, row.password, row.kind, row.country] for row in rows],
                skipped=[[row.line, row.code] for row in skipped], rest=rest)


def answers(count=160):
    return [answer(text) for text in dict.fromkeys((*FIXED, *map(invent, range(count))))]


if __name__ == '__main__':
    target, count = (Path(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) == 3 else (FILE, 160)
    target.write_text('[\n' + ',\n'.join(json.dumps(row, ensure_ascii=False, separators=(',', ':')) for row in answers(count)) + '\n]\n', encoding='utf-8')
    print(target.name, len(answers(count)))
