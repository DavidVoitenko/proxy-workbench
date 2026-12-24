#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Uses the test build on an emulator as a person does, and looks after every step whether it still runs."""

import argparse
import json
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET

RES = Path(__file__).resolve().parents[2] / 'res'
APP = os.environ.get('WALK_APP', 'org.proxyworkbench.vpn.test')
MAIN = APP + '/org.proxyworkbench.vpn.MainActivity'
BAD = re.compile(r'FATAL EXCEPTION|Fatal signal|am_crash|am_anr|ANR in ')


def texts():
    """Every text of the app by its name, in the two languages of the walk, and the way to the languages in all."""
    known = {}
    folders = ['values', 'values-ru', *sorted(folder.name for folder in RES.glob('values-??') if folder.name != 'values-ru')]
    for folder in folders:
        for file in sorted((RES / folder).glob('*.xml')):
            for item in ET.parse(file).getroot().iter('string'):
                if folder not in folders[:2] and not re.fullmatch(r'language|face_countries|connect|disconnect|health_connected|\w+_title|(menu|help)_\w+|more_apps|seal_page|own_all|safe_now|bypass_test', item.get('name')):
                    continue
                raw = ''.join(item.itertext()).strip().strip('"')
                raw = raw.replace("\\'", "'").replace('\\"', '"').replace('\\n', '\n').replace('\\@', '@')
                known.setdefault(item.get('name'), []).append(raw)
    return known


TEXTS = texts()


class Node:
    def __init__(self, item, parent):
        self.parent = parent
        self.text = (item.get('text') or '').replace('\u00a0', ' ')
        self.desc = (item.get('content-desc') or '').replace('\u00a0', ' ')
        self.kind = (item.get('class') or '').rsplit('.', 1)[-1]
        self.package = item.get('package') or ''
        self.click = item.get('clickable') == 'true'
        self.scroll = item.get('scrollable') == 'true'
        self.on = item.get('enabled') == 'true'
        self.box = tuple(map(int, re.findall(r'-?\d+', item.get('bounds') or '[0,0][0,0]')))
        self.children = [Node(child, self) for child in item.findall('node')]

    def all(self):
        yield self
        for child in self.children:
            yield from child.all()

    @property
    def name(self):
        own = self.desc or self.text
        return own or ' '.join(filter(None, (child.name for child in self.children)))

    @property
    def middle(self):
        a, b, c, d = self.box
        return (a + c) // 2, (b + d) // 2


class Gone(Exception):
    """The emulator itself has ended: what follows would say nothing about the app."""


class Walk:
    def __init__(self, apk, out, adb, api, eyes):
        self.apk, self.out, self.tool, self.api, self.jar = apk, out, adb, api, eyes
        self.eyes = None
        self.screen = None
        self.steps = []
        self.crashes = []
        self.absent = []  # rows that were not found, so their pages were not seen
        self.broken = []  # scenes that did not come to their end
        self.began = time.time()
        self.where = ''
        self.gone = False
        out.mkdir(parents=True, exist_ok=True)
        self.temp = Path(tempfile.mkdtemp(dir=out.parent))
        self.log = out / 'logcat.txt'
        self.adb('root')
        time.sleep(3)
        self.adb('wait-for-device')
        self.adb('push', eyes, '/data/local/tmp/eyes.jar')
        self.adb('logcat', '-c')
        self.stream = subprocess.Popen([adb, 'logcat', '-b', 'main,system,crash,events', '-v', 'threadtime'],
                                       stdout=self.log.open('wb'), stderr=subprocess.DEVNULL)
        self.read = 0

    # ---- The device ----

    def adb(self, *args, timeout=60):
        try:
            done = subprocess.run([self.tool, *map(str, args)], capture_output=True, timeout=timeout)
            return (done.stdout + done.stderr).decode('utf-8', 'replace')
        except subprocess.TimeoutExpired as late:
            return (late.stdout or b'').decode('utf-8', 'replace') + '\nTIMEOUT'

    def sh(self, command, timeout=60):
        return self.adb('shell', command, timeout=timeout)

    def ask(self, line, seconds=12):
        """One line to Eyes.java and its answer. It is started again when it has ended."""
        if self.eyes is None or self.eyes.poll() is not None:
            self.eyes = subprocess.Popen([self.tool, 'shell', 'CLASSPATH=/data/local/tmp/eyes.jar exec app_process /system/bin Eyes'],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if 'ready' not in self.hear(25):
                self.shut()
                return ''
        try:
            self.eyes.stdin.write(line.encode() + b'\n')
            self.eyes.stdin.flush()
        except OSError:
            self.shut()
            return ''
        answer = self.hear(seconds)
        if not answer:
            self.shut()
        return answer

    def hear(self, seconds):
        data, end = b'', time.time() + seconds
        while not data.endswith(b'\n') and time.time() < end:
            if select.select([self.eyes.stdout], [], [], .5)[0]:
                part = os.read(self.eyes.stdout.fileno(), 1 << 20)
                if not part:
                    print('    eyes:', data.decode('utf-8', 'replace')[-600:], flush=True)
                    return ''
                data += part
        return data.decode('utf-8', 'replace')

    def shut(self):
        if self.eyes:
            self.eyes.kill()
            self.eyes.wait()
        self.eyes = None

    def dump(self):
        """The window as a list of nodes, or None when there is none to read."""
        for _ in range(4):
            raw = self.ask('look')
            start = raw.find('<hierarchy>')
            if start >= 0:
                try:
                    root = ET.fromstring(raw[start:raw.rindex('>') + 1])
                except (ET.ParseError, ValueError) as broken:
                    print('    not readable:', broken, flush=True)
                    continue
                nodes = [node for item in root.findall('node') for node in Node(item, None).all()]
                if nodes:
                    return nodes
            elif raw:
                print('    eyes:', raw[:300].strip(), flush=True)
            time.sleep(.4)
        return None

    def picture(self, name):
        """The pages forbid screenshots, so the picture comes from the screen of the emulator itself."""
        self.adb('emu', 'screenrecord', 'screenshot', self.temp, timeout=20)
        for _ in range(10):
            files = sorted(self.temp.glob('*.png'))
            if files:
                break
            time.sleep(.2)
        else:
            return ''
        time.sleep(.15)
        target = self.out / (name + '.png')
        shutil.move(files[-1], target)
        for old in files[:-1]:
            old.unlink()
        return target.name

    # ---- What a step did ----

    def news(self):
        with self.log.open('rb') as file:
            file.seek(self.read)
            data = file.read()
        end = data.rfind(b'\n') + 1
        self.read += end
        return data[:end].decode('utf-8', 'replace').splitlines()

    def step(self, name, picture=True, read=True, wait=.9):
        time.sleep(wait)
        if 'here' not in self.sh('echo here'):
            raise Gone(name)
        lines = self.news()
        found = [line for line in lines if BAD.search(line)]
        ours = [line for line in found if APP in line or 'FATAL EXCEPTION' in line or 'Fatal signal' in line]
        if ours:
            time.sleep(1.2)
            lines += self.news()
        number = len(self.steps) + 1
        slug = f'{number:03d}-' + re.sub(r'[^\w-]+', '-', name.lower()).strip('-')[:60]
        record = {'step': number, 'name': name, 'at': round(time.time() - self.began, 1),
                  'alive': bool(re.fullmatch(r'[\d ]+', self.sh(f'pidof {APP}').strip())), 'crash': False}
        if ours:
            about = [line for line in lines if re.search(r'AndroidRuntime|am_crash|am_anr|ANR in|DEBUG  |Fatal signal|libc  ', line)]
            key = next((line.split('AndroidRuntime: ', 1)[1] for line in about
                        if 'AndroidRuntime: ' in line and re.search(r'(Exception|Error|Throwable)\b', line)
                        and 'FATAL' not in line), ours[0][-160:])
            if any(APP in line for line in about):
                record['crash'] = True
                self.crashes.append({'step': number, 'name': name, 'key': key, 'log': about[:90]})
                (self.out / (slug + '.crash.txt')).write_text('\n'.join(lines), encoding='utf-8')
                print(f'\n==== CRASH API {self.api}, step {number}: {name}\n' + '\n'.join(about[:70]) + '\n====', flush=True)
        if picture:
            record['picture'] = self.picture(slug)
        nodes = self.dump() if read else None
        if nodes is not None:
            record['texts'] = [node.name for node in nodes if (node.text or node.desc)
                               and node.package != 'com.android.systemui']
            record['package'] = next((node.package for node in nodes if node.package != 'com.android.systemui'), '')
        self.steps.append(record)
        print(f"{number:3} {record['at']:6} {'CRASH' if record['crash'] else 'ok' if record['alive'] else 'GONE'} {name}"
              + (' | ' + ' / '.join(record.get('texts', []))[:150].replace('\n', ' ')), flush=True)
        self.save()
        if record['crash'] or not record['alive']:
            self.sh('input keyevent 3')  # the next taps must not land in another app
            self.fresh()
        return nodes

    def save(self):
        (self.out / 'steps.json').write_text(json.dumps(
            {'api': self.api, 'steps': self.steps, 'crashes': self.crashes}, ensure_ascii=False, indent=1), encoding='utf-8')

    # ---- The hands ----

    def tap(self, x, y):
        if 'done' not in self.ask(f'tap {x} {y}'):
            self.sh(f'input tap {x} {y}')

    def back(self):
        self.sh('input keyevent 4')

    def swipe(self, up=True):
        width, height = self.size()
        low, high = height * 7 // 10, height // 4
        self.sh(f'input swipe {width // 2} {low if up else high} {width // 2} {high if up else low} 250')

    def find(self, nodes, *names):
        """Something with one of these texts that can be pressed."""
        plain = lambda text: ' '.join(text.replace('\u00a0', ' ').replace('\u2060', '').replace('\u00ad', '').split())  # the app binds short words together
        wanted = [plain(text) for name in names for text in TEXTS.get(name, [name])]
        for exact in (True, False):
            for node in nodes or []:
                for own in map(plain, (node.text or '', node.desc or '')):
                    if own and any(own.casefold() == text.casefold() if exact else own.startswith(text) for text in wanted):  # Android 10 writes its buttons in capitals
                        target = node
                        while target and not target.click:
                            target = target.parent
                        return target or node
        return None

    def press(self, *names, nodes=None, scroll=True):
        """Taps on a text. Looks further down the page when it is not in sight."""
        nodes = nodes or self.dump()
        last = None
        for turn in range(14 if scroll else 1):
            node = self.find(nodes, *names)
            if node:
                self.tap(*node.middle)
                return True
            if turn == 0 and scroll:  # a page keeps the place where it was left
                for _ in range(6):
                    self.swipe(up=False)
                time.sleep(.6)
                node = self.find(self.dump(), *names)
                if node:
                    self.tap(*node.middle)
                    return True
            if turn < 13 and scroll:
                self.swipe()
                time.sleep(.5)
                nodes = self.dump()
                place = [(node.text, node.desc, node.box) for node in nodes or []]
                if place == last:  # the end of the page
                    break
                last = place
        print('    not found:', names, flush=True)
        return False

    def start(self):
        self.sh(f'am start -W -n {MAIN}', timeout=40)

    def fresh(self):
        self.sh(f'am force-stop {APP}')
        self.start()
        for _ in range(8):  # a cold start takes seconds here, and a tap before the first page is lost
            time.sleep(1)
            if self.find(self.dump(), 'face_countries', 'face_start'):
                return

    def tab(self, index):
        width, height = self.size()
        self.tap(width * (2 * index + 1) // 6, height - self.bar)

    def size(self):
        if not self.screen:
            values = re.findall(r'(\d+)x(\d+)', self.sh('wm size'))
            self.screen = tuple(map(int, values[-1])) if values else (1080, 2400)
        return self.screen

    bar = 190  # from the lower edge to the middle of the tabs; learned from the first page that shows them

    def learn(self, nodes):
        tab = self.find(nodes, 'face_countries')
        if tab:
            self.bar = self.size()[1] - tab.middle[1]

    # ---- The scenes ----

    def install(self):
        print(self.adb('install', '-t', '-r', self.apk, timeout=240).strip(), flush=True)
        self.sh('settings put global hide_error_dialogs 1')
        self.sh('settings put system accelerometer_rotation 0')
        self.sh(f'appops set {APP} ACTIVATE_VPN allow')
        self.sh(f'pm grant {APP} android.permission.POST_NOTIFICATIONS')

    #: The rows of the page "More", and those of the two pages behind it that have rows of their own.
    MORE = ('share_title', 'check_title', 'opens_title', 'site_title', 'games_title', 'beside_title', 'proxies_title', 'seal_page', 'ai_title', 'more_apps', 'help_own_server', 'closed_title', 'auto_title', 'look_title', 'move_title', 'discreet_title', 'support_title',
            'project_title', 'expert_title')
    INSIDE = [('expert_title', name) for name in ('help_warp', 'menu_sites', 'must_title', 'own_all', 'help_ask_friend', 'pool_title',
                                                 'safe_now', 'bypass_test', 'menu_report', 'menu_update')] \
        + [('auto_title', 'autonet_title')] \
        + [('support_title', name) for name in ('health_title', 'risk_title', 'receive_title', 'entry_title', 'licences_title')]

    def pages(self):
        """Each page once, the first thing that a person does."""
        self.absent = []
        self.start()
        nodes = self.step('welcome')
        self.press('face_start', nodes=nodes)
        nodes = self.step('home')
        self.learn(nodes)
        self.tab(1)
        nodes = self.step('countries')
        self.tab(2)
        self.step('more')
        for name in self.MORE:
            self.page(name)
        for path in self.INSIDE:
            self.page(*path)
        self.tab(0)
        self.step('home again')
        self.complete()

    def complete(self):
        missing, self.absent = self.absent, []
        if missing:
            raise AssertionError(f'pages that nobody has seen: {missing}')

    def page(self, *path, suffix=''):
        self.tab(2)
        time.sleep(.6)
        name = path[-1]
        for row in path:
            if not self.press(row):
                self.step(name + suffix + ' has no row')
                self.absent.append(name)
                self.fresh()
                return
            time.sleep(.6)
        self.step(name + suffix, wait=1.3)
        self.swipe()
        self.step(name + suffix + ', lower', wait=.6)
        for _ in path:
            self.back()
            time.sleep(.4)
        nodes = self.step(name + suffix + ', back', picture=False)
        if not self.find(nodes, 'face_countries'):
            self.fresh()

    SKIP = {'face_home', 'face_countries', 'more', 'back', 'language'}

    def crawl(self, seconds):
        """Presses everything on every page behind "More", two pages deep."""
        end = time.time() + seconds
        seen = set()
        queue = [[name] for name in self.MORE if name != 'look_title'] + [list(path) for path in self.INSIDE]
        skip = {text for name in self.SKIP for text in TEXTS.get(name, [])}
        while queue and time.time() < end:
            path = queue.pop(0)
            nodes = self.go(path)
            if nodes is None:
                continue
            title = ' '.join([n.text for n in nodes if n.text and n.package != 'com.android.systemui'][:2])
            names = []
            for turn in range(3):
                for node in nodes or []:
                    label = node.name.strip()
                    if node.click and node.on and label and node.package.startswith(APP) and label not in skip and label not in names:
                        names.append(label)
                self.swipe()
                time.sleep(.5)
                nodes = self.dump()
            for label in names[:14]:
                if time.time() > end:
                    break
                if (title, label) in seen:
                    continue
                seen.add((title, label))
                nodes = self.go(path)
                if nodes is None or not self.press(label, nodes=nodes):
                    continue
                before = ' '.join(n.text for n in nodes)[:200]
                after = self.step('tap ' + ' > '.join([*path, label])[:90], wait=1.2)
                now = ' '.join(n.text for n in after or [])[:200]
                if after and now != before and len(path) < 3 and any(n.package == APP for n in after):
                    queue.append([*path, label])

    def go(self, path):
        """The page behind a row of texts, from a clean start of the page stack."""
        for attempt in range(2):
            self.start()
            time.sleep(.4)
            nodes = None
            for _ in range(5):
                nodes = self.dump()
                if self.find(nodes, 'face_countries'):
                    break
                self.back()
                time.sleep(.5)
                self.start()
            else:
                self.fresh()
                nodes = self.dump()
            first = path[0]
            self.tab(0 if first.startswith('@') else 2)
            time.sleep(.6)
            for name in path:
                if not self.press(name.lstrip('@')):
                    break
                time.sleep(.9)
            else:
                return self.dump()
            self.fresh()
        return None

    def connect(self):
        """A real connection through the public servers, after consent."""
        self.fresh()
        self.tab(0)
        nodes = self.step('before the connection')
        width, height = self.size()
        # The round button has a name of its own.
        if not self.press('connect', nodes=nodes, scroll=False):
            self.tap(width // 2, height * 42 // 100)
        nodes = self.step('the question about free servers')
        if self.find(nodes, 'face_way_fast'):
            self.press('face_way_fast', nodes=nodes)
            nodes = self.step('agreed')
            if self.find(nodes, 'face_off') and not self.press('connect', nodes=nodes, scroll=False):
                self.tap(width // 2, height * 42 // 100)
        for turn in range(16):
            nodes = self.step(f'connecting {turn}', picture=turn % 3 == 0, wait=6)
            if nodes and self.find(nodes, 'health_connected', 'face_home_stopped'):
                break
        self.step('result of the connection')
        return self.tunnel()

    def tunnel(self):
        on = 'tun' in self.sh('ip -o addr show | grep tun')
        print('    tunnel:', on, flush=True)
        return on

    def countries(self):
        """Countries while connected: slowly, twice, quickly."""
        sorts = {word for name in ('face_order_speed', 'face_order_name', 'face_order_many', 'face_order_region') for word in TEXTS.get(name, ())}
        for turn in range(3):
            self.tab(1)
            nodes = self.step(f'countries, connected {turn}')
            rows = [n for n in nodes or [] if n.click and n.name not in sorts and '. ' in n.name and n.package == APP and n.box[1] > self.size()[1] // 5 and n.box[3] < self.size()[1] - self.bar - 60]
            if len(rows) > turn:
                self.tap(*rows[turn].middle)
                self.step(f'country {turn} chosen: {rows[turn].name}'[:80], wait=1)
                self.step(f'country {turn} later', wait=9)
        self.tab(1)
        time.sleep(.7)
        nodes = self.dump()
        rows = [n for n in nodes or [] if n.click and n.package == APP and n.box[1] > self.size()[1] // 5]
        for node in rows[1:5]:
            x, y = node.middle
            self.tap(x, y)
            self.tap(x, y)
            self.tab(1)
        self.step('countries chosen quickly', wait=2)
        self.tab(1)
        time.sleep(.6)
        for _ in range(3):
            self.swipe()
        self.step('countries, the end of the list')
        self.tab(0)
        self.step('home after the quick taps', wait=12)

    def fresh_pages(self):
        """The countries with their orders, the page of one, a server of it, and how all this works."""
        self.tab(1)
        nodes = self.step('list of countries')
        for name in ('face_order_name', 'face_order_many', 'face_order_region'):
            if self.press(name, nodes=nodes, scroll=False):
                nodes = self.step('order ' + name)
        self.press('face_order_speed', nodes=nodes, scroll=False)
        for code, place in (('de', 'Германия'), ('ua', 'Украина'), ('us', 'Соединённые Штаты'), ('jp', 'Япония')):
            self.tab(1)
            time.sleep(.8)
            field = next((n for n in self.dump() or [] if n.kind == 'EditText'), None)
            if field:
                self.tap(*field.middle)
                time.sleep(.6)
                self.sh(f"input keyevent --longpress 67; input keyevent 67 67 67 67; input text '{code}'")
                time.sleep(1.5)
                if 'mInputShown=true' in self.sh('dumpsys input_method | grep mInputShown'):
                    self.back()
                    time.sleep(.6)
            nodes = self.step(f'search {code}')
            row = next((n for n in nodes or [] if n.click and n.name.startswith(place)), None)
            if not row:
                continue
            self.tap(*row.middle)
            for later in range(4):
                nodes = self.step(f'{place} {later}', wait=1.5 if later == 0 else 6)
            about = next((n for n in nodes or [] if n.click and n.desc.startswith('Подробнее')), None)
            if about:
                self.tap(*about.middle)
                self.step(f'{place}: a server')
                self.back()
                time.sleep(.6)
            self.swipe()
            self.step(f'{place}, lower')
            self.back()
            time.sleep(.6)
        self.tab(0)
        self.step('home after the countries, connected', wait=2)
        self.swipe()
        self.step('home after the countries, lower')
        self.tab(2)
        time.sleep(.6)
        self.step('more while connected')
        self.swipe()
        self.step('more while connected, lower')
        self.tab(2)
        if self.press('opens_title') and not time.sleep(.8) and self.press('opens_start'):
            self.step('what opens, asking')
            self.step('what opens, answers', wait=20)
            self.swipe()
            self.step('what opens, lower')
            self.back()
        for name in ('games_title', 'beside_title', 'closed_title', 'check_title'):
            self.tab(2)
            time.sleep(.6)
            if self.press(name):
                self.step(name + ', connected', wait=1.5)
                self.swipe()
                self.step(name + ', connected, lower')
                self.back()
                time.sleep(.6)
        self.fresh()
        self.tab(0)
        self.step('home after the countries', wait=6)

    def begin(self):
        """Past the first page, to the tabs."""
        self.start()
        self.press('face_start', nodes=self.step('welcome'))
        self.learn(self.step('home'))

    #: Screens on which every page has to look right: size, density, size of the letters, language.
    SCREENS = ((720, 1280, 320, 1.0, 'Русский'), (720, 1280, 320, 1.3, 'Русский'), (1080, 2400, 420, 1.0, 'Русский'),
               (1080, 2400, 420, 1.15, 'Deutsch'), (720, 1280, 320, 1.0, 'العربية'))

    def layout(self):
        """Every page on several screens: nothing lies on something else, sticks out, or is too small for a finger."""
        self.faults, self.absent = [], []
        for wide, high, dense, letters, language in self.SCREENS[self.only:self.only + 1] if self.only >= 0 else self.SCREENS:
            self.sh(f'wm size {wide}x{high}; wm density {dense}; settings put system font_scale {letters}')
            time.sleep(2)
            self.screen = None
            self.fresh()
            self.speak(language)
            name = f'{wide}x{high} {letters} {language}'
            for index in range(3):
                self.fresh() if index == 0 else None
                self.tab(index if language != 'العربية' else 2 - index)
                self.judge(f'{name}, tab {index}')
            for path in [(row,) for row in self.MORE] + self.INSIDE:
                self.tab(2 if language != 'العربية' else 0)
                time.sleep(.5)
                if all(self.press(row) and not time.sleep(.7) for row in path):
                    self.judge(f'{name}, {path[-1]}')
                    self.swipe()
                    self.judge(f'{name}, {path[-1]}, lower')
                else:
                    self.step(f'{name}, {path[-1]} has no row')
                    self.absent.append(path[-1])
                for _ in path:
                    self.back()
                    time.sleep(.35)
                if not self.find(self.dump(), 'face_countries'):
                    self.fresh()
        self.sh('wm size reset; wm density reset; settings put system font_scale 1.0')
        self.screen = None
        self.fresh()
        self.speak('Русский')
        (self.out / 'layout.json').write_text(json.dumps(self.faults, ensure_ascii=False, indent=1), encoding='utf-8')
        print(f'\n==== LAYOUT: {len(self.faults)} faults, {len(self.absent)} pages without a row: {self.absent}', flush=True)
        for fault in self.faults:
            print('LAYOUT', fault, flush=True)
        self.complete()

    def speak(self, language):
        self.learn(self.dump())
        for index in (2, 0):  # the tabs of Arabic run the other way
            self.tab(index)
            time.sleep(.7)
            if self.press('look_title') and not time.sleep(.8) and self.press(language):
                time.sleep(1.5)
                self.back()
                time.sleep(.8)
                self.learn(self.dump())
                return
            self.fresh()

    def judge(self, name):
        nodes = self.step(name, wait=1)
        wide, high = self.size()
        dense = int(re.findall(r'(\d+)', self.sh('wm density'))[-1]) / 160
        mine = [n for n in nodes or [] if n.package == APP and n.box[2] > n.box[0] and n.box[3] > n.box[1]]
        texts = [n for n in mine if n.text and not n.children]
        found = []
        for n in texts:
            if n.box[0] < 0 or n.box[2] > wide:
                found.append(f'sticks out: {n.text[:40]!r} {n.box}')
        for i, a in enumerate(texts):
            for b in texts[i + 1:]:
                w = min(a.box[2], b.box[2]) - max(a.box[0], b.box[0])
                h = min(a.box[3], b.box[3]) - max(a.box[1], b.box[1])
                if w > 4 * dense and h > 4 * dense:
                    found.append(f'lie on each other: {a.text[:30]!r} {a.box} and {b.text[:30]!r} {b.box}')
        bottom = high - self.bar - 40 * dense if self.find(nodes, 'face_countries') else high - 50 * dense
        for n in mine:
            tall, broad = (n.box[3] - n.box[1]) / dense, (n.box[2] - n.box[0]) / dense
            cut = n.box[3] >= bottom or n.box[1] <= 60 * dense  # the edge of the page cuts it, not the layout
            if n.click and not cut and (tall < 44 or broad < 44):
                found.append(f'small for a finger: {n.name[:40]!r} {broad:.0f}x{tall:.0f} dp')
        edges = {}
        for n in mine:
            if n.click and not n.children and (n.box[2] - n.box[0]) > .8 * wide or n.click and (n.box[2] - n.box[0]) > .8 * wide:
                edges.setdefault(round(n.box[0] / dense), []).append(n.name[:24])
        if len(edges) > 2:
            found.append(f'left edges: {edges}')
        self.faults += [f'{name}: {fault}' for fault in dict.fromkeys(found)]

    def proxies(self):
        for name, line in (('dead', '203.0.113.7:8000:user:pass'), ('nonsense', 'hello:::world//%%'),
                           ('no-password', '198.51.100.4:3128'), ('link', 'vless://11111111-2222-3333-4444-555555555555@203.0.113.9:443?security=tls#Test')):
            self.go(['help_own_server'])
            nodes = self.dump()
            field = next((n for n in nodes or [] if n.kind == 'EditText'), None)
            if not field:
                self.swipe()
                field = next((n for n in self.dump() or [] if n.kind == 'EditText'), None)
            if not field:
                self.step(f'own proxy {name}: no field')
                continue
            self.tap(*field.middle)
            time.sleep(.8)
            self.sh("input text '" + line.replace('%', '%%') + "'")
            self.step(f'own proxy {name}: typed', wait=2.5)  # Android 10 types slowly
            if 'mInputShown=true' in self.sh('dumpsys input_method | grep mInputShown'):
                self.back()  # puts the keyboard away, as a person does to see the button
                time.sleep(.8)
            if not self.press('own_check'):
                continue
            self.step(f'own proxy {name}: pressed', wait=1.5)
            nodes = self.step(f'own proxy {name}: answer', wait=9)
            if self.press('review_add', nodes=nodes, scroll=False):
                self.step(f'own proxy {name}: added', wait=6)

    def looks(self):
        """The other theme, and languages with long words, with other signs and from right to left."""
        for theme in ('theme_light', 'language_phone', 'theme_dark'):
            self.go(['look_title'])
            if not self.press(theme):
                continue
            self.step(theme, wait=1.5)
            for mode in ('no', 'yes') if theme == 'language_phone' else ('no',):
                self.sh(f'cmd uimode night {mode}')
                for page in (0, 1, 2):
                    self.fresh() if page == 0 else None
                    self.tab(page)
                    self.step(f'{theme}, phone at night: {mode}, tab {page}', wait=1.6)
            if theme == 'theme_light':
                for path in [(name,) for name in self.MORE] + self.INSIDE:
                    self.page(*path, suffix=', light')
        self.sh('cmd uimode night no')
        self.go(['look_title'])
        for word in ('English', 'Deutsch', '中文', 'العربية', 'Русский'):
            if not self.press(word):
                continue
            self.step('language ' + word, wait=1.8)
            self.back()  # the page of the languages has no tabs
            time.sleep(.8)
            for page in (0, 1, 2):  # the tabs of Arabic run the other way
                self.tab(page)
                self.step(f'language {word}, tab {page}', wait=1.2)
            self.tab(0 if word == 'العربية' else 2)
            time.sleep(1)
            nodes = self.dump()
            if not self.press('look_title', nodes=nodes):
                self.fresh()
                self.go(['look_title'])
            time.sleep(1)
        self.fresh()

    def life(self):
        """What the phone does around the app."""
        for page in (0, 1, 2):
            self.fresh() if page == 0 else None
            self.tab(page)
            time.sleep(.5)
            self.sh('settings put system user_rotation 1')
            self.step(f'turned, tab {page}', wait=2)
            self.sh('settings put system user_rotation 0')
            self.step(f'turned back, tab {page}', wait=1.5)
        for scale in ('1.3', '1.0'):
            self.sh(f'settings put system font_scale {scale}')
            for page in (0, 2):
                self.tab(page)
                self.step(f'font {scale}, tab {page}', wait=1.8)
        for path in (['more_apps'], ['expert_title', 'menu_sites'], ['help_own_server'], ['support_title']):
            name = path[-1]
            self.go(path)
            self.sh('settings put system user_rotation 1')
            self.step(f'{name}, turned', wait=1.8)
            self.sh('settings put system user_rotation 0')
            time.sleep(1)
            self.sh('input keyevent 3')
            time.sleep(1)
            self.sh(f'am kill {APP}')
            self.start()
            self.step(f'{name}, back after Android ended the app', wait=1.5)
        self.tab(0)
        self.sh('input keyevent 223')
        time.sleep(3)
        self.sh('input keyevent 224; wm dismiss-keyguard')
        self.step('screen off and on', wait=2)
        self.sh('input keyevent 3')
        for level in ('BACKGROUND', 'MODERATE', 'COMPLETE'):
            self.sh(f'am send-trim-memory {APP} {level}')
        self.start()
        self.step('little memory in the background')
        self.sh(f'am send-trim-memory {APP} RUNNING_CRITICAL')
        self.step('little memory in front')
        self.sh('svc wifi disable; svc data disable')
        self.step('no network', wait=6)
        self.tab(1)
        self.step('no network, countries')
        self.page('expert_title', 'menu_update', suffix=' without a network')
        self.sh('svc wifi enable; svc data enable')
        self.tab(0)
        self.step('the network is back', wait=10)

    def online(self):
        """The VPN is on, whatever the scene before has left."""
        self.start()
        self.tab(0)
        time.sleep(1)
        if self.tunnel():
            return
        self.press('connect', scroll=False)
        for _ in range(15):
            time.sleep(3)
            if self.tunnel():
                time.sleep(2)
                return
        raise AssertionError('no connection for this scene')

    def task(self):
        """What for: the server changes while the VPN stays on."""
        for row in ('task_calls', 'task_video', 'task_games', 'task_any'):
            self.online()
            nodes = self.dump()
            if not any(self.press(name, nodes=nodes, scroll=False) for name in ('task_home_any', 'task_for_video', 'task_for_calls', 'task_for_games', 'task_for_ai')):
                raise AssertionError('the home page has no row for the task')
            self.step('what for, ' + row, wait=1.2)
            self.press(row)
            for second in range(5):
                time.sleep(3)
                self.step(f'after {row}, {3 * (second + 1)} s', read=second == 4)
                if not self.tunnel():
                    raise AssertionError('the VPN went off when the task was chosen')
            self.back()
            self.tab(0)
            self.step('home for ' + row, wait=1.5)

    def english(self):
        """The pictures of the English guides, while the VPN is on."""
        self.speak('English')
        self.online()
        time.sleep(6)
        self.step('english, home connected')
        self.step('english, home connected again', wait=1.4)  # the digits of the clock roll in one of them
        self.tab(1)
        self.step('english, countries', wait=2)
        for name in ('help_own_server', 'seal_page', 'discreet_title', 'beside_title', 'move_title'):
            self.page(name, suffix=', english')
        self.speak('Русский')
        self.complete()

    def day(self):
        """The light theme with the VPN on and off, and every page in it."""
        self.go(['look_title'])
        if not self.press('theme_light'):
            raise AssertionError('the light theme cannot be chosen')
        time.sleep(1.5)
        self.back()
        for index, name in enumerate(('home', 'countries', 'more')):
            self.tab(index)
            self.step(f'light, {name}, connected', wait=2.5)
        for path in [(name,) for name in self.MORE] + self.INSIDE:
            self.page(*path, suffix=', light')
        self.tab(0)
        time.sleep(1)
        self.press('disconnect', scroll=False)
        self.step('light, home, off', wait=4)
        nodes = self.dump()
        self.press('connect', nodes=nodes, scroll=False)
        self.step('light, searching', wait=1.2)
        time.sleep(14)
        self.step('light, home after the search')
        self.go(['look_title'])
        self.press('theme_dark')
        time.sleep(1)
        self.complete()

    def probe(self):
        """Is it the light home page that ends the emulator, and in which one."""
        self.picture = lambda name: ''
        alive = lambda what: print(f'==== ALIVE after {what}, {time.time() - self.began:.0f} s', flush=True)
        self.begin()
        for connected in (False, True):
            if connected:
                self.press('connect', scroll=False)
                time.sleep(25)
            for theme in ('theme_dark', 'theme_light'):
                self.go(['look_title'])
                self.press(theme)
                time.sleep(2)
                self.back()
                self.tab(0)
                for _ in range(10):
                    time.sleep(3)
                    self.step(f'{theme}, connected {connected}')
                alive(f'{theme}, connected {connected}')
        for index in (1, 2):
            self.tab(index)
            self.step('another tab', wait=3)
        alive('the other tabs')

    def media(self):
        """The pictures of the front page and a short film of one press, in every language."""
        self.sh('cmd overlay enable com.android.internal.systemui.navbar.gestural; settings put global sysui_demo_allowed 1')
        for line in ('enter', 'clock -e hhmm 1200', 'battery -e level 100 -e plugged false', 'network -e wifi show -e level 4', 'notifications -e visible false'):
            self.sh(f'am broadcast -a com.android.systemui.demo -e command {line}')
        self.begin()
        if not self.connect():
            raise AssertionError('no connection, so there is nothing to show')
        times, folder = {}, self.out / 'media'
        folder.mkdir(exist_ok=True)
        saved = f'/data/data/{APP}/shared_prefs/screen.xml'
        for code in os.environ['WALK_CODES'].split(','):
            self.start()
            if times:
                self.tab(home)
            else:
                self.tab(0)
            time.sleep(1)
            if self.tunnel():
                self.press('disconnect', scroll=False)
                time.sleep(3)
            self.sh(f'am force-stop {APP}')
            text = self.sh(f'cat {saved}')
            text = re.sub(r'\s*<string name="language">[^<]*</string>', '', text if '<map' in text else "<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n<map>\n</map>")
            text = text.replace('<map />', '<map>\n</map>').replace('</map>', f'    <string name="language">{code}</string>\n</map>')
            (self.temp / 'screen.xml').write_text(text, encoding='utf-8')
            owner = self.sh(f'stat -c %u:%g /data/data/{APP}').strip()
            self.adb('push', self.temp / 'screen.xml', saved)
            self.sh(f'chown {owner} {saved}; chmod 660 {saved}; restorecon {saved}')
            (self.temp / 'screen.xml').unlink()
            self.start()
            time.sleep(4)
            home, more = (2, 0) if code in ('ar', 'fa', 'ur') else (0, 2)     # The tabs run the other way there.
            self.tab(home)
            width, height = self.size()
            for turn in range(3):
                film = folder / f'{code}.webm'
                film.unlink(missing_ok=True)
                self.adb('emu', 'screenrecord', 'start', '--size', '540x1200', '--fps', '30', '--bit-rate', '3000000', '--time-limit', '100', film)
                began = time.time()
                time.sleep(1.6)
                press = time.time() - began
                nodes = self.dump()
                if not self.press('connect', nodes=nodes, scroll=False):
                    self.tap(width // 2, height * 40 // 100)
                press = time.time() - began
                for _ in range(70):
                    if self.find(self.dump(), 'health_connected'):
                        break
                    time.sleep(.5)
                else:
                    self.adb('emu', 'screenrecord', 'stop')
                    print('    not connected:', code, turn, flush=True)
                    continue
                joined = time.time() - began
                time.sleep(5)
                countries = time.time() - began
                self.tab(1)
                time.sleep(4)
                self.adb('emu', 'screenrecord', 'stop')
                times[code] = dict(press=round(press, 2), connected=round(joined, 2), countries=round(countries, 2), end=round(time.time() - began, 2))
                break
            time.sleep(1.5)
            self.step(f'{code} countries', wait=2)
            self.tab(home)
            self.step(f'{code} on', wait=3)
            self.tab(more)
            time.sleep(1)
            if self.press('help_own_server'):
                self.step(f'{code} own', wait=1.5)
            print('    film:', code, times.get(code), flush=True)
            (folder / 'times.json').write_text(json.dumps(times, indent=1), encoding='utf-8')

    def version(self):
        found = re.search(r'versionName=(\S+)', self.sh(f'dumpsys package {APP}'))
        return found and found[1]

    def update(self):
        """The released app of before renews itself from GitHub, as a person would do it."""
        before, wanted = self.version(), os.environ['WALK_WANTED']
        print('    installed:', before, flush=True)
        self.begin()
        self.sh(f'appops set {APP} REQUEST_INSTALL_PACKAGES allow')
        nodes = self.go(['expert_title', 'menu_update'])
        self.step('the page of updates')
        self.press('update_check', nodes=nodes, scroll=False)
        for turn in range(70):
            nodes = self.step(f'update {turn}', picture=turn % 6 == 0, wait=4) or []
            if self.version() == wanted:
                break
            named = {node.name.strip(): node for node in nodes if node.click or node.text}
            for name, node in named.items():
                if node.package != APP and name in ('Update', 'Install', 'Обновить', 'Установить', 'Continue', 'Продолжить', 'OK'):
                    self.tap(*node.middle)
                    print('    the system asks:', name, flush=True)
                    break
                if node.package == APP and name.startswith(('Установить версию', 'Install version', 'Скачать', 'Download')):
                    self.tap(*node.middle)
                    print('    pressed:', name, flush=True)
                    break
        time.sleep(4)
        if self.version() != wanted:
            raise AssertionError(f'still {self.version()} and not {wanted}')
        self.start()
        nodes = self.step('after the update', wait=5)
        if self.find(nodes, 'face_start'):
            raise AssertionError('the app has forgotten the person')
        print('    now:', self.version(), flush=True)

    def quiet(self):
        """Another sign and name on the home screen, back again, and everything erased."""
        def icon():
            found = self.sh(f'cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER {APP}').split()
            return found[-1] if found else ''
        for row, alias in (('discreet_app_calc', 'DiscreetCalc'), ('discreet_app_default', 'DiscreetDefault')):
            self.go(['discreet_title'])
            self.press(row)
            time.sleep(3)
            if alias not in icon():
                raise AssertionError(f'the sign is {icon()!r} after {row}')
            self.sh('input keyevent 3')
            time.sleep(1)
            self.sh(f'monkey -p {APP} -c android.intent.category.LAUNCHER 1')
            self.step('started from the sign ' + alias, wait=3)
        self.go(['discreet_title'])
        self.press('discreet_erase_button')
        time.sleep(1)
        self.step('erase, the question')
        self.press('discreet_erase_yes', scroll=False)
        time.sleep(4)
        if self.sh(f'pidof {APP}').strip():
            print('    the app still runs after it has erased everything', flush=True)
        self.start()
        nodes = self.step('after erasing everything', wait=3)
        if not self.find(nodes, 'face_start'):
            raise AssertionError('not as after an installation')

    def outside(self):
        """Links and texts from other apps, good and broken."""
        for name, args in (
                ('key', "-a android.intent.action.VIEW -d 'vless://11111111-2222-3333-4444-555555555555@203.0.113.9:443?security=tls#Test'"),
                ('broken key', "-a android.intent.action.VIEW -d 'vmess://%%%'"),
                ('entry task', "-a android.intent.action.VIEW -d 'pwb-entry:broken'"),
                ('shared text', "-a android.intent.action.SEND -t text/plain --es android.intent.extra.TEXT 'hello'"),
                ('shared nothing', '-a android.intent.action.SEND -t text/plain')):
            self.sh(f'am start -W -n {MAIN} {args}', timeout=30)
            self.step('from outside: ' + name, wait=1.5)
            self.back()
            time.sleep(1.5)

    def monkey(self, seeds, events):
        for seed in seeds:
            self.fresh()
            self.tap(self.size()[0] // 2, self.size()[1] // 8)  # Android 10 may give the window its focus only now
            self.shut()  # the app then runs without a reader of the screen, as for most people
            out = self.sh(f'monkey -p {APP} -s {seed} --throttle 40 --pct-syskeys 0 --pct-nav 0 --pct-majornav 0 --pct-appswitch 2 '
                          f'--pct-anyevent 0 '
                          f'--ignore-crashes --ignore-timeouts --ignore-security-exceptions {events}', timeout=300)
            (self.out / f'monkey-{seed}.txt').write_text(out, encoding='utf-8')
            self.sh('settings put system user_rotation 0')
            self.step(f'monkey, seed {seed}', wait=2)

    def scene(self, name, action, *args):
        self.where = name
        print(f'\n---- {name}, {time.time() - self.began:.0f} s', flush=True)
        try:
            return action(*args)
        except Gone as gone:
            print(f'\n==== THE DEVICE IS GONE at "{gone}", the walk ends unfinished', flush=True)
            self.gone = True
            self.steps.append({'step': len(self.steps) + 1, 'name': name, 'walk': 'the device is gone'})
        except Exception as broken:  # the next scene still says something
            print('    the walk itself failed:', repr(broken), flush=True)
            self.steps.append({'step': len(self.steps) + 1, 'name': name, 'walk': repr(broken)})
            self.broken.append(f'{name}: {broken!r}')

    def finish(self):
        self.shut()
        self.stream.terminate()
        self.save()
        for name, command in (('exit-info', f'dumpsys activity exit-info {APP}'), ('meminfo', f'dumpsys meminfo {APP}'),
                              ('package', f'dumpsys package {APP}')):
            (self.out / (name + '.txt')).write_text(self.sh(command), encoding='utf-8')
        shutil.rmtree(self.temp, ignore_errors=True)
        kinds = {}
        for crash in self.crashes:
            kinds.setdefault(crash['key'], []).append(f"{crash['step']} {crash['name']}")
        print(f'\nAPI {self.api}: {len(self.steps)} steps, {len(self.crashes)} crashes of {len(kinds)} kinds')
        for key, where in kinds.items():
            print(' *', key, '\n     ', '; '.join(where[:12]))
        for scene in self.broken:
            print('==== NOT FINISHED:', scene, flush=True)
        return 1 if self.crashes or self.gone or self.broken else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--adb', default='adb')
    parser.add_argument('--eyes', required=True, help='Eyes.java as a jar with classes.dex')
    parser.add_argument('--api', default='')
    parser.add_argument('--crawl', type=int, default=600, help='seconds for pressing everything')
    parser.add_argument('--events', type=int, default=2500, help='random events for every seed')
    parser.add_argument('--screen', type=int, default=-1, help='only this one of SCREENS for the scene "layout"')
    parser.add_argument('--scenes', default='', help='only these, with commas between them')
    args = parser.parse_args()
    walk = Walk(args.apk, args.out.resolve(), args.adb, args.api, args.eyes)
    walk.only = args.screen
    scenes = {'install': (walk.install,), 'pages': (walk.pages,), 'connect': (walk.connect,), 'countries': (walk.countries,), 'news': (walk.fresh_pages,),
              'looks': (walk.looks,), 'layout': (walk.layout,), 'start': (walk.begin,),
              'proxies': (walk.proxies,), 'everything': (walk.crawl, args.crawl), 'life': (walk.life,),
              'outside': (walk.outside,), 'quiet': (walk.quiet,), 'task': (walk.task,), 'day': (walk.day,), 'update': (walk.update,), 'media': (walk.media,), 'probe': (walk.probe,), 'english': (walk.english,), 'monkey': (walk.monkey, (11, 42, 2026), args.events)}
    for name in args.scenes.split(',') if args.scenes else scenes:
        if not walk.gone:
            walk.scene(name, *scenes[name])
    raise SystemExit(walk.finish())


if __name__ == '__main__':
    main()
