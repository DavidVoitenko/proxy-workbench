"""The sign-in page of a hotel in the finished Android app, on an emulator of a GitHub machine.

    python packaging/native_checks/hotel_android.py APK SERIAL FOLDER

The phone is in the Wi-Fi of an imaginary hotel: whatever leaves it without encryption arrives at a small server on the
machine, which answers with its sign-in page. Android notices that by itself. Then the app is opened like by a person: its
self-check has to name the sign-in first, its button has to open the page, and after the sign-in the page has to close by
itself. The pictures of both languages go into FOLDER. The guide about hotels shows them.
"""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'native/android-vpn/tests/device'))
import remote                                                       # noqa: E402

APP, PORT = 'org.proxyworkbench.vpn', 8077
CLOSED = (('-t', 'nat', '{}', 'OUTPUT', '-p', 'tcp', '--dport', '80', '-j', 'DNAT', '--to-destination', f'10.0.2.2:{PORT}'),
          ('{}', 'OUTPUT', '-p', 'tcp', '--dport', '443', '-j', 'REJECT'))
DOOR = '198.51.100.7'               # Nobody has this address. A name would need a names service of the hotel too.
#: The button has a name of its own: the heading of the app over the page is called "Sign in".
TEXT = dict(en=('Harbor Hotel', 'Guest Wi-Fi', 'Room number', 'Go online'), ru=('Отель «Гавань»', 'Wi-Fi для гостей', 'Номер комнаты', 'Войти'))
PAGE = '''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{0}</title><style>
body{{margin:0;padding:12vh 24px;font:18px/1.5 sans-serif;color:#1c2b33;background:#f3efe6}}h1{{margin:0;font-size:30px}}p{{margin:4px 0 28px;color:#5d6b73}}
input,button{{box-sizing:border-box;width:100%;margin:8px 0 20px;padding:14px;border:1px solid #b9c2c7;border-radius:10px;font:inherit}}
button{{border:0;color:#fff;background:#1d5c7a;font-weight:600}}</style><h1>{0}</h1><p>{1}</p>
<form method="post" action="/login"><label>{2}<input name="room" value="408"></label><button>{3}</button></form>'''


class Hotel(BaseHTTPRequestHandler):
    signed, lang, pages, device = False, 'en', [], None

    def do_GET(self):
        type(self).pages.append(self.path)
        if self.signed:
            self.send_response(204)
            self.send_header('Content-Length', '0')
            return self.end_headers()
        if self.path.startswith('/start'):
            return self.say(PAGE.format(*TEXT[self.lang]))
        self.send_response(302)
        self.send_header('Location', f'http://{DOOR}/start')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        type(self).signed = True
        door(self.device, '-D')                 # Before the answer: Android looks as soon as this page is there.
        self.say('<!doctype html><meta name="viewport" content="width=device-width">OK')

    def say(self, text):
        body = text.encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def door(device, change):
    """Close the way into the internet for this phone (-I) or open it (-D)."""
    for rule in CLOSED:
        device.shell('iptables', *(part.format(change) for part in rule))


def until(ready, what, seconds=60):
    end = time.monotonic() + seconds
    while not (found := ready()):
        if time.monotonic() > end:
            raise SystemExit(f'Never came: {what}')
        time.sleep(1)
    return found


def tap(device, *wanted, seconds=40):
    """Press the control with one of these names. The page is moved when it is further down."""
    def find():
        return [node for node in device.nodes() if (node.get('text') or node.get('content-desc') or '').strip() in wanted]
    end = time.monotonic() + seconds
    while not (found := find()):
        if time.monotonic() > end:
            there = [node.get('text') or node.get('content-desc') for node in device.nodes()]
            raise SystemExit(f'Not on the page: {wanted}. There is: {[text for text in there if text][:40]}')
        device.shell('input', 'swipe', '400', '1400', '400', '900', '300')
        time.sleep(1)
    left, top, right, bottom = map(int, re.findall(r'\d+', found[0].get('bounds')))
    device.shell('input', 'tap', str((left + right) // 2), str((top + bottom) // 2))
    time.sleep(1.5)


def stay(device, lang):
    Hotel.signed, Hotel.lang = False, lang
    door(device, '-I')
    words = remote.words('values' if lang == 'en' else 'values-ru')
    device.shell('cmd', 'locale', 'set-app-locales', APP, '--locales', lang)
    device.shell('am', 'force-stop', APP)
    # The phone joins the network once more, so Android looks for a sign-in page again.
    device.shell('cmd', 'connectivity', 'airplane-mode', 'enable')
    time.sleep(3)
    device.shell('cmd', 'connectivity', 'airplane-mode', 'disable')
    until(lambda: 'CAPTIVE_PORTAL' in ' '.join(re.findall(r'Capabilities: (\S+)', device.shell('dumpsys', 'connectivity'))),
          'Android has not noticed the hotel', 120)
    device.shell('am', 'start', '-W', '-n', f'{APP}/{APP}.MainActivity')
    time.sleep(4)
    for _ in range(6):                          # The first start greets the person. Each page has one button that goes on.
        names = {(node.get('text') or node.get('content-desc') or '').strip() for node in device.nodes()}
        if words['more'] in names or not (on := names & {words['face_start'], words['next']}):
            break
        tap(device, *on)
    tap(device, words['more'])
    tap(device, words['support_title'])
    tap(device, words['health_title'])
    tap(device, words['health_run'])
    until(lambda: device.visible([words['health_btn_sign_in']]), 'the self-check does not name the sign-in', 60)
    device.shot(f'{lang} health')
    tap(device, words['health_btn_sign_in'])
    time.sleep(6)
    device.shot(f'{lang} sign-in')
    until(lambda: device.visible([TEXT[lang][0]]), 'the page of the hotel is not shown')
    tap(device, TEXT[lang][3])
    until(lambda: not device.visible([words['sign_in_past']]), 'the page does not close after the sign-in', 90)
    device.shot(f'{lang} after')
    print('the hotel was asked for', sorted(set(Hotel.pages)), flush=True)
    print(f'{lang}: the self-check leads to the page of the hotel, and it closes by itself after the sign-in', flush=True)


def main():
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        raise SystemExit('Only for a machine of GitHub')
    apk, serial, folder = sys.argv[1:]
    device = remote.Device(serial, Path(folder))
    device.adb('root', check=False)
    time.sleep(3)
    subprocess.run(['adb', '-s', serial, 'wait-for-device'], timeout=60, check=True)
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Hotel)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Hotel.device = device
    # The app keeps its pages out of pictures. This emulator is thrown away afterwards and holds nobody's keys.
    # Android 14 does not know this setting yet, Android 16 does.
    device.shell('settings', 'put', 'secure', 'disable_secure_windows', '1')
    device.adb('install', '-r', apk)
    device.shell('pm', 'grant', APP, 'android.permission.POST_NOTIFICATIONS', check=False)
    for lang in ('ru', 'en'):
        stay(device, lang)


if __name__ == '__main__':
    main()
