#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""What the main thread does during a cold start: stacks every quarter of a second, with a free and with a busy processor."""
import collections, json, re, subprocess, sys, time
from pathlib import Path

APK, OUT, ADB = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
APP = 'org.proxyworkbench.vpn.test'
OUT.mkdir(parents=True, exist_ok=True)


def adb(*words, check=False):
    return subprocess.run([ADB, *words], capture_output=True, text=True, errors='replace', timeout=120, check=check).stdout


def shell(line): return adb('shell', line)


adb('root'); time.sleep(3); adb('wait-for-device')
adb('install', '-t', '-g', APK)
time.sleep(60)      # the services of a new phone calm down
rows = []
for turn in range(8):
    busy = turn >= 4
    shell(f'am force-stop {APP}; rm -rf /data/anr/*')
    if busy:
        shell('for i in 1 2 3 4 5 6; do (timeout 25 sh -c "while :; do :; done" &) ; done')
    time.sleep(2)
    start = subprocess.Popen([ADB, 'shell', f'am start -W -n {APP}/org.proxyworkbench.vpn.MainActivity'], stdout=subprocess.PIPE, text=True)
    shell(f'for i in $(seq 1 24); do p=$(pidof {APP}) && kill -3 $p; sleep 0.25; done')
    said = start.communicate(timeout=60)[0]
    time.sleep(2)
    folder = OUT / f'turn{turn}'
    adb('pull', '/data/anr', str(folder))
    tops = collections.Counter()
    for file in sorted(folder.rglob('*')):
        if not file.is_file():
            continue
        text = file.read_text(errors='replace')
        found = re.search(r'"main" prio.*?\n\n', text, re.S)
        if found:
            frames = [line.strip()[3:] for line in found[0].splitlines() if line.strip().startswith(('at ', 'native: #0'))]
            ours = next((f for f in frames if 'proxyworkbench' in f), '-')
            tops[(frames[0][:90] if frames else '?') + '  <-  ' + ours[:120]] += 1
    total = re.search(r'TotalTime: (\d+)', said)
    rows.append(dict(turn=turn, busy=busy, total=total and int(total[1]), tops=tops.most_common(12)))
    print(json.dumps(rows[-1], ensure_ascii=False, indent=1), flush=True)
    if busy:
        time.sleep(12)
(OUT / 'cold.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1))
