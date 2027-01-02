#!/usr/bin/env python3
"""The keys of an own server in the applications of other people on an Android phone.

    python packaging/client_apps/phone.py --server FOLDER --work FOLDER --out results.json [--apps v2rayng,sing-box,hiddify]

v2rayNG, sing-box and Hiddify are installed as their authors publish them. The key goes in as our window gives it: the
link behind the button "Open in the application", and for v2rayNG the picture of the code as well. Then the button of that
application is pressed, and another program of the phone opens a page that only the own server can reach. Before the
button the same page has to stay closed. The device must be an emulator.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
import functools
import http.server
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import threading
import time
from urllib.parse import quote
import xml.etree.ElementTree as ET

from common import PAGE, PINS, PORT, WORDS, fetch, picture
from cores import another_machine


class Phone:
    def __init__(self, serial, shots):
        self.serial, self.shots, self.number = serial, shots, 0
        if not serial.startswith('emulator-'):
            raise SystemExit('only an emulator')
        shots.mkdir(parents=True, exist_ok=True)

    def adb(self, *words, timeout=60, raw=False):
        done = subprocess.run(['adb', '-s', self.serial, *map(str, words)], capture_output=True, timeout=timeout)
        return done.stdout if raw else (done.stdout + done.stderr).decode('utf-8', 'replace').strip()

    def shell(self, *words, timeout=60):
        return self.adb('shell', ' '.join(map(shlex.quote, map(str, words))), timeout=timeout)

    def shot(self, name):
        self.number += 1
        with suppress(subprocess.TimeoutExpired):
            self.shots.joinpath(f'{self.number:03}-{re.sub("[^a-zA-Z0-9-]+", "-", name)[:60]}.png').write_bytes(self.adb('exec-out', 'screencap', '-p', raw=True))

    def see(self):
        """[(words, (x, y))] of everything on the screen that has words."""
        with suppress(subprocess.TimeoutExpired, ET.ParseError, ValueError):
            self.shell('uiautomator', 'dump', '/sdcard/screen.xml', timeout=30)
            found = []
            for node in ET.fromstring(self.adb('exec-out', 'cat', '/sdcard/screen.xml', raw=True)).iter('node'):
                words = ' '.join(dict.fromkeys(filter(None, (node.get('text'), node.get('content-desc')))))
                left, top, right, bottom = map(int, re.findall(r'-?\d+', node.get('bounds')))
                if words and right > left and bottom > top:
                    found.append((words, ((left + right) // 2, (top + bottom) // 2)))
            return found
        return []

    def opens(self):
        """Another program of the phone asks for the page, as a browser would."""
        self.answer = 'no answer from the phone'
        with suppress(subprocess.TimeoutExpired):
            # There is no curl in this phone, and nc would hang up together with its input, before the answer.
            ask = rf"(printf 'GET / HTTP/1.0\r\nHost: {PAGE}\r\n\r\n'; sleep 2) | nc -w 5 {PAGE} {PORT}"
            self.answer = self.adb('shell', ask, timeout=20)
        return WORDS in self.answer


#: What a person presses, in this order of importance. Each pattern counts only a few times, so nothing goes in circles.
#: `ways`: the button "Open in the application" of our window, a copied key, or the picture of the code out of the gallery.
APPS = {
    'v2rayng': dict(package='com.v2ray.ang', client='v2rayng', ways=('link', 'copy', 'picture'), press={
        'link': [('^(Allow|OK)$', 3), ('^Start service$', 2)],
        'copy': [('^(Allow|OK)$', 3), ('(?i)import.*clipboard', 1), ('^Start service$', 2, '(?i)reality|hysteria'), ('^Add configuration$', 1)],
        'picture': [('^(Allow|OK|While using the app)$', 3), ('^Photo taken', 2), ('^Select image', 1), ('^Import from QR code$', 1, 'from Clipboard'),
                    ('^Start service$', 2, '(?i)reality|hysteria'), ('^Add configuration$', 1)]}),
    'sing-box': dict(package='io.nekohasekai.sfa', client='sing-box', ways=('link',), press={
        'link': [('^(Import|Create|Save|Continue|Allow|OK|Agree)$', 6), ('^Start$', 2), ('^Back$', 2, 'Edit Profile')]}),
    'hiddify': dict(package='app.hiddify.com', client='hiddify', ways=('copy',), press={
        'copy': [('^(Start|Agree|Continue|Allow|OK|Yes|Enable|Got it|Close)$', 8), ('(?i)clipboard', 2), ('(?i)tap to connect|^connect$', 2, '(?i)reality|172'),
                 ('(?i)add profile|new profile|^add$|add a profile', 3)]}),
}


def install(phone, name, work):
    package = APPS[name]['package']
    answer = phone.adb('install', '-r', '-g', fetch(name, 'android', work), timeout=240)
    if 'Success' not in answer:
        raise SystemExit(f'{name}: {answer[-300:]}')
    # Android's own question about a VPN is not what is tested here.
    phone.shell('appops', 'set', package, 'ACTIVATE_VPN', 'allow')
    with suppress(subprocess.TimeoutExpired):
        phone.shell('pm', 'grant', package, 'android.permission.POST_NOTIFICATIONS')


def walk(phone, name, way, seconds=120):
    """Press what a person would press until the page opens. Returns whether it did and everything that was seen."""
    left = [[re.compile(pattern), count, re.compile(*only or ('',))] for pattern, count, *only in APPS[name]['press'][way]]
    seen, end = [], time.monotonic() + seconds
    while time.monotonic() < end:
        if phone.opens():
            return True, seen
        screen = phone.see()
        words = [row[0][:80] for row in screen]
        if not seen or seen[-1] != words:
            seen.append(words)
            print('  ', name, 'shows', words[:30], flush=True)
            phone.shot(name)
        for rule in left:
            there = rule[1] and any(rule[2].search(text) for text, _ in screen)
            place = next((place for text, place in screen if there and rule[0].search(text)), None)
            if place:
                rule[1] -= 1
                print('  ', name, 'press', rule[0].pattern, place, flush=True)
                phone.shell('input', 'tap', *place)
                break
        time.sleep(2)
    return phone.opens(), seen


def copy(phone, text):
    """The key lies in the clipboard, as after a message from somebody close. It is typed into the search of Android and cut there."""
    for size in (20, 8, 3):             # The search looks at every letter, and a slow machine loses some of them.
        phone.shell('am', 'start', '-W', '-S', '-a', 'android.settings.APP_SEARCH_SETTINGS')
        time.sleep(4)
        for at in range(0, len(text), size):
            phone.shell('input', 'text', text[at:at + size].replace(' ', '%s'))
        time.sleep(3)
        if any(words == text for words, _ in phone.see()):
            break
    else:
        phone.shot('not-typed')
        raise SystemExit('the key could not be typed into the phone')
    for keys in (('113', '29'), ('113', '31')):     # Ctrl+A, Ctrl+C
        phone.shell('input', 'keycombination', *keys)
        time.sleep(1)
    phone.shell('input', 'keyevent', 'KEYCODE_HOME')


def serve(folder):
    """The address of a profile, as our list that renews itself has one in the home network."""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(folder))
    place = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=place.serve_forever, daemon=True).start()
    return place, place.server_port


def attempt(phone, name, key, gift, way, work, port):
    package = APPS[name]['package']
    phone.shell('pm', 'clear', package)
    install(phone, name, work)
    phone.shell('logcat', '-c')
    row = dict(program=name, version=PINS[name]['version'], system='android', kind=key['kind'], client=APPS[name]['client'], way=way)
    cleaned = False
    try:
        if phone.opens():
            raise SystemExit('the page opens without any VPN, so it proves nothing')
        if way != 'link':
            if way == 'copy':
                copy(phone, gift['links'][0])
            else:
                phone.adb('push', picture(gift['links'][0], work / 'code.png'), '/sdcard/Download/code.png')
                phone.shell('am', 'broadcast', '-a', 'android.intent.action.MEDIA_SCANNER_SCAN_FILE', '-d', 'file:///sdcard/Download/code.png')
            phone.shell('monkey', '-p', package, '-c', 'android.intent.category.LAUNCHER', '1')
        else:
            address = gift['deeplink']
            if address is None:             # A whole profile goes by its address.
                (work / 'web').mkdir(exist_ok=True)
                (work / 'web/profile.json').write_text(gift['file']['content'], 'utf-8')
                address = f'sing-box://import-remote-profile?url={quote(f"http://10.0.2.2:{port}/profile.json", safe="")}#Own'
            print('  ', name, 'started:', phone.shell('am', 'start', '-W', '-a', 'android.intent.action.VIEW', '-d', address)[:60].replace('\n', ' '), flush=True)
        row['opens'], seen = walk(phone, name, way)
        phone.shot(f'{name}-{key["kind"]}-{way}-{"opens" if row["opens"] else "closed"}')
        if not row['opens']:
            row['said'] = ' / '.join(seen[-1] if seen else ())[:400]
            print('  ', name, 'the phone says:', phone.answer[:200], flush=True)
            phone.shots.joinpath(f'{name}-{key["kind"]}-{way}.net').write_text('\n\n'.join(phone.shell(*words) for words in (
                ('ip', 'address'), ('ip', 'rule'), ('ip', 'route', 'get', PAGE), ('dumpsys', 'connectivity'))), 'utf-8')
            phone.shots.joinpath(f'{name}-{key["kind"]}-{way}.log').write_bytes(phone.adb('logcat', '-d', '-v', 'brief', raw=True)[-400_000:])
        phone.shell('am', 'force-stop', package)
        time.sleep(2)
        row['closed_again'] = not phone.opens()
        phone.adb('uninstall', package)
        cleaned = True
    finally:
        if not cleaned:
            with suppress(subprocess.TimeoutExpired):
                phone.shell('am', 'force-stop', package)
                phone.adb('uninstall', package)
    return row


def good(row):
    return bool(row.get('refused') or row['opens'] and row['closed_again'])


def main():
    parser = argparse.ArgumentParser(description=__doc__.partition('\n')[0])
    parser.add_argument('--server', type=Path, required=True)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--serial', default='emulator-5554')
    parser.add_argument('--apps', default=','.join(APPS))
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    work = args.work.resolve()
    owner, _ = another_machine(args.server.resolve(), work)
    (work / 'web').mkdir(exist_ok=True)
    phone, found = Phone(args.serial, work / 'shots'), []
    server, port = serve(work / 'web')
    try:
        for name in args.apps.split(','):
            for key in owner.keys():
                gift = owner.give(key['id'], APPS[name]['client'])
                if gift.get('refused'):
                    found.append(dict(program=name, version=PINS[name]['version'], system='android', kind=key['kind'], client=APPS[name]['client'],
                                      way=None, opens=False, refused=gift['refused']))
                    continue
                for way in APPS[name]['ways'] if key['kind'] == 'vless' else APPS[name]['ways'][:1]:
                    try:
                        found.append(attempt(phone, name, key, gift, way, work, port))
                    except subprocess.TimeoutExpired as slow:
                        found.append(dict(program=name, version=PINS[name]['version'], system='android', kind=key['kind'], client=APPS[name]['client'],
                                          way=way, opens=False, closed_again=True, said=f'the phone did not answer: {slow.cmd[3:6]}'))
                    print(json.dumps(found[-1], ensure_ascii=False), flush=True)
                    args.out.write_text(json.dumps(found, indent=1, ensure_ascii=False), 'utf-8')
    finally:
        server.shutdown()
        server.server_close()
    print('\n| Application | Key | How | Opens a page |\n|---|---|---|---|')
    for row in found:
        print(f'| {row["program"]} {row["version"]} | {row["kind"]} | {row["way"] or "-"} | '
              + (f'not offered: {row["refused"].rpartition(": ")[2]}' if row.get('refused') else 'yes' if good(row) else f'NO: {row.get("said", "")[:200]}'.replace('|', '/')) + ' |')
    return int(not all(map(good, found)))


if __name__ == '__main__':
    sys.exit(main())
