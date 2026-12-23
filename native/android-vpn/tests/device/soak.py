#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Long memory and leak check on an Android emulator using plain adb."""

import argparse
import csv
import json
import os
from pathlib import Path
import re
import select
import statistics
import subprocess
import time
import xml.etree.ElementTree as ET

RES = Path(__file__).resolve().parents[2] / 'res'
APP = 'org.proxyworkbench.vpn.test'
MAIN = APP + '/org.proxyworkbench.vpn.MainActivity'
BAD = re.compile(r'FATAL EXCEPTION|Fatal signal|am_crash|am_anr|ANR in ')

MORE = (
    'share_title', 'check_title', 'opens_title', 'site_title', 'games_title',
    'beside_title', 'proxies_title', 'seal_page', 'ai_title', 'more_apps', 'help_own_server',
    'closed_title', 'auto_title', 'look_title', 'support_title', 'project_title',
    'expert_title',
)
INSIDE = (
    [('expert_title', name) for name in (
        'help_warp', 'help_tor', 'menu_sites', 'must_title',
        'own_all', 'help_ask_friend', 'pool_title', 'safe_now', 'bypass_test',
        'menu_report', 'menu_update',
    )]
    + [('support_title', name) for name in (
        'risk_title', 'receive_title', 'entry_title', 'licences_title',
    )]
)


def parse_meminfo(text):
    """Extract Java heap, native heap, total PSS, views and activities from dumpsys meminfo."""
    result = {
        'java_heap_kb': 0,
        'native_heap_kb': 0,
        'total_pss_kb': 0,
        'views': 0,
        'activities': 0,
    }
    patterns = {
        'java_heap_kb': (
            r'^\s*Java Heap:\s+(\d+)',
            r'^\s*Dalvik Heap\s+(\d+)',
        ),
        'native_heap_kb': (
            r'^\s*Native Heap:\s+(\d+)',
            r'^\s*Native Heap\s+(\d+)',
        ),
        'total_pss_kb': (
            r'^\s*TOTAL PSS:\s+(\d+)',
            r'^\s*TOTAL:\s+(\d+)',
            r'^\s*TOTAL\s+(\d+)',
        ),
        'views': (r'\bViews:\s+(\d+)',),
        'activities': (r'\bActivities:\s+(\d+)',),
    }
    for key, regexes in patterns.items():
        for pattern in regexes:
            match = re.search(pattern, text, re.MULTILINE)
            if match:
                result[key] = int(match.group(1))
                break
    return result


def _slope(values):
    n = len(values)
    if n < 2:
        return 0.0
    xs = list(range(n))
    mean_x = sum(xs) / n
    mean_y = sum(values) / n
    denom = sum((x - mean_x) ** 2 for x in xs)
    if denom == 0:
        return 0.0
    return sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, values)) / denom


def _steady_growth(values, max_ratio):
    if len(values) < 2:
        return False, 0.0
    window = max(1, min(3, len(values) // 3))
    head = statistics.median(values[:window])
    tail = statistics.median(values[-window:])
    if head <= 0:
        return False, 0.0
    ratio = (tail - head) / head
    if ratio <= max_ratio:
        return False, ratio
    if len(values) == 2:
        return True, ratio
    thirds = max(1, len(values) // 3)
    mid = statistics.median(values[thirds:len(values) - thirds]) if len(values) >= 3 else head
    slope_up = _slope(values) > 0
    return slope_up and tail >= mid and tail > head * (1.0 + max_ratio), ratio


def judge(samples, max_heap_growth=0.20):
    """Fail when activities or views grow, or when Java or native heap grows steadily above max_heap_growth."""
    if not samples:
        return False, ['no meminfo samples recorded']
    reasons = []
    # The first quarter is not a baseline: the lists are read then, pages and the core are loaded for the first time.
    samples = samples[len(samples) // 4:]
    window = max(1, min(3, len(samples) // 3))

    activities = [int(s.get('activities', 0)) for s in samples]
    act_base = max(1, int(statistics.median(activities[:window])))
    act_end = int(statistics.median(activities[-window:]))
    if act_end > act_base or max(activities[-window:]) > act_base:
        reasons.append(f'activities grew from baseline {act_base} to {act_end}')

    views = [int(s.get('views', 0)) for s in samples]
    view_base = int(statistics.median(views[:window]))
    view_end = int(statistics.median(views[-window:]))
    view_slack = max(20, int(view_base * max_heap_growth))
    if view_base > 0 and view_end > view_base + view_slack and _slope(views) > 0:
        reasons.append(f'views grew from baseline {view_base} to {view_end}')
    elif view_base == 0 and view_end > 20:
        reasons.append(f'views grew from 0 to {view_end}')

    for field, label in (('java_heap_kb', 'Java heap'), ('native_heap_kb', 'Native heap')):
        series = [int(s.get(field, 0)) for s in samples]
        grew, ratio = _steady_growth(series, max_heap_growth)
        if grew:
            pct = round(ratio * 100.0, 1)
            reasons.append(f'{label} grew steadily by {pct}% (head {series[:window]}, tail {series[-window:]})')

    return (len(reasons) == 0), reasons


def texts():
    known = {}
    for folder in ('values', 'values-ru'):
        path = RES / folder
        if not path.is_dir():
            continue
        for file in sorted(path.glob('*.xml')):
            for item in ET.parse(file).getroot().iter('string'):
                raw = ''.join(item.itertext()).strip().strip('"')
                raw = raw.replace("\\'", "'").replace('\\"', '"').replace('\\n', '\n').replace('\\@', '@')
                known.setdefault(item.get('name'), []).append(raw)
    return known


TEXTS = texts()


class Node:
    def __init__(self, item, parent=None):
        self.parent = parent
        self.text = (item.get('text') or '').replace('\u00a0', ' ')
        self.desc = (item.get('content-desc') or '').replace('\u00a0', ' ')
        self.package = item.get('package') or ''
        self.click = item.get('clickable') == 'true'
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


class Soak:
    def __init__(self, apk, out, adb, eyes, api, rounds, connections, countries):
        self.apk = apk
        self.out = out
        self.tool = adb
        self.jar = eyes
        self.api = api
        self.rounds = rounds
        self.connections = connections
        self.countries = countries
        self.eyes = None
        self.screen = None
        self.bar = 190
        self.samples = []
        self.crashes = []
        self.read = 0
        self.out.mkdir(parents=True, exist_ok=True)
        self.log = self.out / 'logcat.txt'
        self.adb('root')
        time.sleep(2)
        self.adb('wait-for-device')
        if self.jar:
            self.adb('push', self.jar, '/data/local/tmp/eyes.jar')
        self.adb('logcat', '-c')
        self.stream = subprocess.Popen(
            [self.tool, 'logcat', '-b', 'main,system,crash,events', '-v', 'threadtime'],
            stdout=self.log.open('wb'),
            stderr=subprocess.DEVNULL,
        )

    def adb(self, *args, timeout=60):
        try:
            done = subprocess.run([self.tool, *map(str, args)], capture_output=True, timeout=timeout)
            return (done.stdout + done.stderr).decode('utf-8', 'replace')
        except subprocess.TimeoutExpired as late:
            return (late.stdout or b'').decode('utf-8', 'replace') + '\nTIMEOUT'

    def sh(self, command, timeout=60):
        return self.adb('shell', command, timeout=timeout)

    def ask(self, line, seconds=12):
        if not self.jar:
            return ''
        if self.eyes is None or self.eyes.poll() is not None:
            self.eyes = subprocess.Popen(
                [self.tool, 'shell', 'CLASSPATH=/data/local/tmp/eyes.jar exec app_process /system/bin Eyes'],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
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
                    return ''
                data += part
        return data.decode('utf-8', 'replace')

    def shut(self):
        if self.eyes:
            self.eyes.kill()
            self.eyes.wait()
        self.eyes = None

    def dump(self):
        raw = self.ask('look') if self.jar else ''
        if '<hierarchy>' not in raw:
            self.sh('uiautomator dump /data/local/tmp/soak-ui.xml')
            raw = self.sh('cat /data/local/tmp/soak-ui.xml')
        start = raw.find('<hierarchy')
        if start < 0:
            return None
        try:
            root = ET.fromstring(raw[start:raw.rindex('>') + 1])
        except (ET.ParseError, ValueError):
            return None
        return [node for item in root.findall('node') for node in Node(item).all()]

    def size(self):
        if not self.screen:
            values = re.findall(r'(\d+)x(\d+)', self.sh('wm size'))
            self.screen = tuple(map(int, values[-1])) if values else (1080, 2400)
        return self.screen

    def learn(self, nodes):
        tab = self.find(nodes, 'face_countries')
        if tab:
            self.bar = self.size()[1] - tab.middle[1]

    def tap(self, x, y):
        if 'done' not in self.ask(f'tap {x} {y}'):
            self.sh(f'input tap {x} {y}')

    def back(self):
        self.sh('input keyevent 4')

    def tab(self, index):
        width, height = self.size()
        self.tap(width * (2 * index + 1) // 6, height - self.bar)

    def swipe(self, up=True):
        width, height = self.size()
        low, high = height * 7 // 10, height // 4
        self.sh(f'input swipe {width // 2} {low if up else high} {width // 2} {high if up else low} 250')

    def find(self, nodes, *names):
        wanted = [text for name in names for text in TEXTS.get(name, [name])]
        for exact in (True, False):
            for node in nodes or []:
                for own in (node.text, node.desc):
                    if own and any(own == text if exact else own.startswith(text) for text in wanted):
                        target = node
                        while target and not target.click:
                            target = target.parent
                        return target or node
        return None

    def press(self, *names, nodes=None, scroll=True):
        nodes = nodes or self.dump()
        for turn in range(4 if scroll else 1):
            node = self.find(nodes, *names)
            if node:
                self.tap(*node.middle)
                return True
            if turn == 0 and scroll:
                for _ in range(2):
                    self.swipe(up=False)
                time.sleep(.3)
                node = self.find(self.dump(), *names)
                if node:
                    self.tap(*node.middle)
                    return True
            if turn < 3 and scroll:
                self.swipe()
                time.sleep(.35)
                nodes = self.dump()
        return False

    def pid(self):
        raw = self.sh(f'pidof {APP}').strip()
        parts = [p for p in raw.split() if p.isdigit()]
        return parts[0] if parts else ''

    def check_crashes(self, stage):
        with self.log.open('rb') as file:
            file.seek(self.read)
            data = file.read()
        end = data.rfind(b'\n') + 1
        self.read += end
        lines = data[:end].decode('utf-8', 'replace').splitlines()
        hits = [line for line in lines if BAD.search(line) and (APP in line or 'FATAL EXCEPTION' in line or 'Fatal signal' in line)]
        if hits:
            self.crashes.append({'stage': stage, 'lines': hits[:40]})
            print(f'CRASH at {stage}: {hits[0][:160]}', flush=True)

    def force_gc_and_measure(self, stage, index):
        pid = self.pid()
        if not pid:
            self.crashes.append({'stage': stage, 'lines': ['process not running']})
            print(f'GONE at {stage}', flush=True)
            return None
        self.sh(f'am send-trim-memory {APP} RUNNING_LOW')
        self.sh(f'kill -10 {pid}')
        time.sleep(1.5)
        self.sh(f'kill -10 {pid}')
        time.sleep(1.0)
        raw = self.sh(f'dumpsys meminfo {APP}')
        sample = parse_meminfo(raw)
        sample['stage'] = stage
        sample['round'] = index
        sample['at'] = round(time.time(), 1)
        self.samples.append(sample)
        self.check_crashes(stage)
        print(
            f"{stage:24} java={sample['java_heap_kb']:6}KB native={sample['native_heap_kb']:6}KB "
            f"pss={sample['total_pss_kb']:6}KB views={sample['views']:4} act={sample['activities']:2}",
            flush=True,
        )
        return sample

    def install(self):
        print(self.adb('install', '-t', '-r', self.apk, timeout=240).strip(), flush=True)
        self.sh('settings put global hide_error_dialogs 1')
        self.sh('settings put system accelerometer_rotation 0')
        self.sh('settings put system user_rotation 0')
        self.sh(f'appops set {APP} ACTIVATE_VPN allow')
        self.sh(f'pm grant {APP} android.permission.POST_NOTIFICATIONS')

    def start(self):
        self.sh(f'am start -W -n {MAIN}', timeout=40)
        time.sleep(1.2)
        nodes = self.dump()
        if self.find(nodes, 'face_start'):
            self.press('face_start', nodes=nodes, scroll=False)
            time.sleep(1.0)
            nodes = self.dump()
        self.learn(nodes)

    def run_pages_and_rotate(self):
        for r in range(1, self.rounds + 1):
            self.tab(0)
            time.sleep(.25)
            self.tab(1)
            time.sleep(.35)
            self.tab(2)
            time.sleep(.35)
            for name in MORE:
                if self.press(name):
                    time.sleep(.3)
                    self.back()
                    time.sleep(.25)
            for parent, child in INSIDE:
                self.tab(2)
                time.sleep(.25)
                if self.press(parent):
                    time.sleep(.25)
                    if self.press(child):
                        time.sleep(.25)
                        self.back()
                        time.sleep(.2)
                    self.back()
                    time.sleep(.2)
            self.sh('settings put system user_rotation 1')
            time.sleep(.4)
            self.sh('settings put system user_rotation 0')
            time.sleep(.4)
            self.tab(0)
            time.sleep(.3)
            self.force_gc_and_measure(f'pages-{r:02d}', r)

    def run_connections(self):
        width, height = self.size()
        for r in range(1, self.connections + 1):
            self.tab(0)
            time.sleep(.5)
            nodes = self.dump()
            if not self.press('connect', nodes=nodes, scroll=False):
                self.tap(width // 2, height * 42 // 100)
            time.sleep(.8)
            nodes = self.dump()
            if self.find(nodes, 'face_way_fast'):
                self.press('face_way_fast', nodes=nodes, scroll=False)
                time.sleep(.8)
                nodes = self.dump()
                if self.find(nodes, 'face_off') and not self.press('connect', nodes=nodes, scroll=False):
                    self.tap(width // 2, height * 42 // 100)
            time.sleep(2.5)
            nodes = self.dump()
            if not self.press('disconnect', 'cancel', nodes=nodes, scroll=False):
                self.tap(width // 2, height * 42 // 100)
            time.sleep(1.0)
            self.force_gc_and_measure(f'connect-{r:02d}', r)

    def run_countries(self):
        for r in range(1, self.countries + 1):
            self.tab(1)
            time.sleep(.6)
            nodes = self.dump()
            rows = [
                n for n in (nodes or [])
                if n.click and n.package == APP and n.box[1] > self.size()[1] // 5 and n.box[3] < self.size()[1] - self.bar - 60
            ]
            if len(rows) > 1:
                pick = rows[1 + ((r - 1) % min(6, len(rows) - 1))]
                self.tap(*pick.middle)
                time.sleep(1.0)
                self.back()
                time.sleep(.4)
            self.tab(0)
            time.sleep(.4)
            self.force_gc_and_measure(f'country-{r:02d}', r)

    def save(self):
        ok, reasons = judge(self.samples)
        report = {
            'api': self.api,
            'ok': ok and not self.crashes,
            'reasons': reasons,
            'crashes': self.crashes,
            'samples': self.samples,
        }
        (self.out / 'meminfo.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        fieldnames = ['stage', 'round', 'at', 'java_heap_kb', 'native_heap_kb', 'total_pss_kb', 'views', 'activities']
        with (self.out / 'meminfo.csv').open('w', newline='', encoding='utf-8') as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for sample in self.samples:
                writer.writerow({k: sample.get(k, '') for k in fieldnames})
        return report

    def run(self):
        try:
            self.install()
            self.start()
            self.force_gc_and_measure('baseline', 0)
            self.run_pages_and_rotate()
            self.run_connections()
            self.run_countries()
            report = self.save()
        finally:
            self.shut()
            self.stream.terminate()
        if report['reasons']:
            for reason in report['reasons']:
                print('FAIL:', reason, flush=True)
        print(f"Soak done: {len(self.samples)} samples, {len(self.crashes)} crashes, ok={report['ok']}", flush=True)
        return 0 if report['ok'] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--adb', default='adb')
    parser.add_argument('--eyes', default='', help='Optional Eyes.java jar with classes.dex')
    parser.add_argument('--api', default='')
    parser.add_argument('--rounds', type=int, default=30, help='Rounds of opening and closing every page')
    parser.add_argument('--connections', type=int, default=10, help='Connect and disconnect cycles')
    parser.add_argument('--countries', type=int, default=10, help='Country change cycles')
    args = parser.parse_args()
    soak = Soak(
        args.apk, args.out.resolve(), args.adb, args.eyes, args.api,
        args.rounds, args.connections, args.countries,
    )
    raise SystemExit(soak.run())


if __name__ == '__main__':
    main()
