#!/usr/bin/env python3
"""The keys of an own server in sing-box, Xray and Mihomo on this computer: by link, by profile and by picture.

    python packaging/client_apps/cores.py --system linux --server FOLDER --work FOLDER --out results.json
    python packaging/client_apps/cores.py --system windows --work FOLDER --out results.json

On Linux the server is another machine, `own_server.sh` has made it, and our command installs it there over SSH. On
Windows there is no second machine, so the same configuration runs on this one. Each program gets the key as the window
gives it, opens the page that stands behind the server, and then the same key with one wrong letter must open nothing.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import parse_qs, unquote, urlsplit

from common import PAGE, PINS, PORT, WORDS, Owner, program, read_picture

from proxy_workbench.unblock.nodes.links import parse_link, to_link
from proxy_workbench.unblock.servers import server


def free():
    with socket.create_server(('127.0.0.1', 0)) as door:
        return door.getsockname()[1]


def opens(port, seconds=25):
    """The address that the page has seen, or None."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        done = subprocess.run(['curl', '-q', '-sS', '--noproxy', '', '--proxy', f'socks5h://127.0.0.1:{port}', '--max-time', '6', f'http://{PAGE}:{PORT}/'],
                              capture_output=True, text=True)
        lines = done.stdout.splitlines()
        if lines[:1] == [WORDS]:
            return lines[1]
        time.sleep(.7)
    return None


# --- How each program takes a key -------------------------------------------------


def xray_outbound(link):
    """A link as v2rayN and v2rayNG read it: https://github.com/XTLS/Xray-core/discussions/716 and its page on Hysteria."""
    parts = urlsplit(link)
    given = {name: values[0] for name, values in parse_qs(parts.query).items()}
    tls = {name: given[key] for name, key in (('serverName', 'sni'), ('fingerprint', 'fp')) if key in given}
    if parts.scheme == 'vless':
        stream = {'network': 'raw' if given.get('type', 'tcp') == 'tcp' else given['type'], 'security': given['security']}
        if given['security'] == 'reality':
            stream['realitySettings'] = {**tls, 'password': given['pbk'], 'shortId': given.get('sid', '')}
        else:
            stream['tlsSettings'] = tls
        return {'protocol': 'vless', 'streamSettings': stream, 'settings': {
            'address': parts.hostname, 'port': parts.port, 'id': unquote(parts.username), 'encryption': given.get('encryption', 'none'),
            'flow': given.get('flow', '')}}
    if parts.scheme in ('hysteria2', 'hy2'):
        if 'alpn' in given:
            tls['alpn'] = given['alpn'].split(',')
        if 'pinSHA256' in given:
            tls['pinnedPeerCertSha256'] = given['pinSHA256'].replace(':', '').lower()
        stream = {'network': 'hysteria', 'security': 'tls', 'tlsSettings': tls,
                  'hysteriaSettings': {'version': 2, 'auth': unquote(parts.username) + (':' + unquote(parts.password) if parts.password else '')}}
        if given.get('obfs') == 'salamander':
            stream['finalmask'] = {'udp': [{'type': 'salamander', 'settings': {'password': given['obfs-password']}}]}
        return {'protocol': 'hysteria', 'streamSettings': stream, 'settings': {'version': 2, 'address': parts.hostname, 'port': parts.port}}
    raise ValueError(parts.scheme)


def by_link(name, link, port, folder):
    """(command, file) that starts this program with one link. sing-box reads no links, see `by_profile`."""
    if name == 'xray':
        config = {'log': {'loglevel': 'warning'}, 'inbounds': [{'listen': '127.0.0.1', 'port': port, 'protocol': 'socks', 'settings': {'udp': True}}],
                  'outbounds': [xray_outbound(link)]}
        (folder / 'config.json').write_text(json.dumps(config))
        return ['run', '-c', str(folder / 'config.json')]
    if name == 'mihomo':
        (folder / 'links.txt').write_text(link + '\n', 'utf-8')
        config = {'mode': 'rule', 'log-level': 'warning', 'mixed-port': port, 'allow-lan': False, 'proxy-providers': {
            'mine': {'type': 'file', 'path': './links.txt'}}, 'proxy-groups': [{'name': 'go', 'type': 'select', 'use': ['mine']}], 'rules': ['MATCH,go']}
        (folder / 'config.yaml').write_text(json.dumps(config))
        return ['-d', str(folder), '-f', str(folder / 'config.yaml')]
    return None


def by_profile(name, text, port, folder):
    config = json.loads(text)
    if name == 'sing-box':
        # On a phone the way in is the VPN. Here it is a local port, and everything behind it stays as it was given out.
        config['inbounds'] = [dict(type='mixed', tag='door', listen='127.0.0.1', listen_port=port)]
        (folder / 'config.json').write_text(json.dumps(config))
        return ['run', '--disable-color', '-c', str(folder / 'config.json'), '-D', str(folder)]
    config['mixed-port'] = port
    (folder / 'config.yaml').write_text(json.dumps(config))
    return ['-d', str(folder), '-f', str(folder / 'config.yaml')]


def attempt(binary, make, text, seconds=25):
    """(the address that the page saw, what the program said)."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
        folder, port = Path(place), free()
        command = make(text, port, folder)
        with open(folder / 'log.txt', 'wb') as log:
            running = subprocess.Popen([str(binary), *command], stdout=log, stderr=subprocess.STDOUT)
        try:
            seen = opens(port, seconds)
        finally:
            running.kill()
            running.wait()
        return seen, (folder / 'log.txt').read_text('utf-8', 'replace').strip()[-600:]


def spoiled(text):
    """The same key with other secrets. It must open nothing, or the page says nothing about the key at all."""
    if '://' in text[:20]:
        scheme, _, rest = text.partition('://')
        secret, at, place = rest.partition('@')
        return f'{scheme}://' + ('00000000' if re.fullmatch('[0-9a-f-]{36}', secret) else 'wrongwro') + secret[8:] + at + place
    return re.sub(r'("uuid": ?")[0-9a-f]{8}', r'\g<1>00000000', re.sub(r'("password": ?")[^"]{6}', r'\g<1>wrong-', text))


# --- The server ---------------------------------------------------------------------


def another_machine(folder, work):
    """Installed by our own command over SSH, as a person does it. The keys come back into the list of the application."""
    owner = Owner(work / 'owner')
    address = (folder / 'address').read_text().strip()
    host_key = owner.run('server', 'host-key', address)['host_key']
    owner.run('server', 'install', '--host', address, '--identity', str(folder / 'ssh'), '--host-key', host_key, '--yes')
    return owner, None


def this_machine(work):
    """Windows: the plan of the same command, and the pinned core runs it here."""
    address = next(item[4][0] for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET) if not item[4][0].startswith('127.'))
    subprocess.run(['netsh', 'interface', 'ipv4', 'add', 'address', 'Loopback Pseudo-Interface 1', PAGE, '255.255.255.255'], check=True)
    time.sleep(3)
    started = []
    try:
        page = subprocess.Popen([sys.executable, str(Path(__file__).with_name('page.py')), PAGE, str(PORT), str(work / 'page.jsonl')])
        started.append(page)
        plan = server.create_plan(address, cover='www.bing.com')
        home = work / 'server'
        home.mkdir(exist_ok=True)
        (home / 'config.yaml').write_bytes(server._config(plan))
        core = program('mihomo', 'windows', work)
        with open(work / 'server.log', 'wb') as log:
            running = subprocess.Popen([str(core), '-d', str(home), '-f', str(home / 'config.yaml')], stdout=log, stderr=subprocess.STDOUT)
        started.append(running)
        time.sleep(4)
        owner = Owner(work / 'owner')
        owner.run('add', given='\n'.join(to_link(node) for node in server.client_nodes(plan)))
        return owner, tuple(started)
    except BaseException:
        for process in started:
            process.kill()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        raise


# --- All together ---------------------------------------------------------------------

#: program -> the applications of our window whose text it reads here
READERS = {'mihomo': ('clash-mi', 'v2rayng'), 'sing-box': ('sing-box',), 'xray': ('v2rayng',)}


def look(owner, system, work):
    found = []
    for name, clients in READERS.items():
        binary = program(name, system, work)
        for key in owner.keys():
            for client in clients:
                gift = owner.give(key['id'], client)
                texts = [('profile', gift['file']['content'], by_profile)] if (gift.get('file') or {}).get('name', '').startswith('profile') else [
                    ('link', link, by_link) for link in gift.get('links') or ()]
                if texts and texts[0][0] == 'link' and gift.get('qr_svg'):
                    texts.append(('picture', read_picture(texts[0][1]), by_link))
                row = dict(program=name, version=PINS[name]['version'], system=system, kind=key['kind'], client=client)
                if not texts:
                    found.append(dict(row, way=None, opens=False, refused=gift.get('refused') or 'nothing to hand over'))
                for way, text, make in texts:
                    if text is None:
                        found.append(dict(row, way=way, opens=False, said='ZXing does not read the picture'))
                        continue
                    started = time.monotonic()
                    seen, said = attempt(binary, lambda *rest, make=make: make(name, *rest), text)
                    result = dict(row, way=way, opens=seen is not None, seconds=round(time.monotonic() - started, 1))
                    if way == 'picture':
                        result['same_text'] = text == texts[0][1]
                    if seen is None:
                        result['said'] = said
                    elif way != 'picture':
                        wrong = spoiled(text)
                        result['wrong_key_opens'] = wrong != text and attempt(binary, lambda *rest, make=make: make(name, *rest), wrong, 7)[0] is not None
                        result['key_was_changed'] = wrong != text
                    found.append(result)
                    print(json.dumps(result, ensure_ascii=False), flush=True)
    return found


def pictures(number=100):
    """How many of so many new keys ZXing does not read as they were written."""
    links = [to_link(node) for _ in range(number // 2) for node in server.client_nodes(server.create_plan('203.0.113.7', cover='www.example.com'))]
    return sum(read_picture(link) != link for link in links), len(links)


def good(row):
    if row.get('refused'):              # The window has said so before anybody was given anything.
        return True
    return row['opens'] and not row.get('wrong_key_opens') and row.get('key_was_changed', True) and row.get('same_text', True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.partition('\n')[0])
    parser.add_argument('--system', choices=('linux', 'windows'), required=True)
    parser.add_argument('--server', type=Path, help='the folder of own_server.sh')
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    owner, running = another_machine(args.server.resolve(), args.work.resolve()) if args.system == 'linux' else this_machine(args.work.resolve())
    try:
        for key in owner.keys():                # A key of ours that our own reader would not understand is no key.
            assert parse_link(owner.give(key['id'], 'v2rayng')['links'][0]).kind == key['kind']
        found = look(owner, args.system, args.work.resolve())
    finally:
        for process in running or ():
            process.kill()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
    args.out.write_text(json.dumps(found, indent=1, ensure_ascii=False), 'utf-8')
    unread, all_of_them = pictures()
    print(f'\nPictures of {all_of_them} new keys: ZXing reads {all_of_them - unread}.')
    print('\n| Program | Key | How | Opens a page |\n|---|---|---|---|')
    for row in found:
        print(f'| {row["program"]} {row["version"]}, {row["system"]} | {row["kind"]} | {row["way"] or "-"} ({row["client"]}) | '
              + (f'not offered: {row["refused"].rpartition(": ")[2]}' if row.get('refused') else 'yes' if good(row) else 'NO: ' + str(row.get('said') or 'a wrong key opens too')[:160].replace('\n', ' ').replace('|', '/')) + ' |')
    return int(unread > 0 or not all(map(good, found)))


if __name__ == '__main__':
    raise SystemExit(main())
