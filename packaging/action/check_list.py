"""The work of action.yml: check a list of proxies with the command `test` and tell the result to the workflow.

The settings come from the variables PW_…, see action.yml. Nothing of a list is printed: a log of a public
repository can be read by everybody. The working ones go only into the file that the author of the workflow has named.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PROTOCOLS = ('http', 'socks4', 'socks5', 'auto')
#: Without a login: the command `test` takes no passwords, and a workflow file is no place for them.
ADDRESS = re.compile(r'(?:(?:https?|socks4a?|socks5h?)://)?(?:[\w.-]+|\[[\da-fA-F:.]+\]):\d{1,5}/?', re.ASCII | re.IGNORECASE)
PROJECT = 'https://github.com/DavidVoitenko/proxy-workbench'


def number(name, low, high, kind=int):
    text = os.environ.get(f'PW_{name}', '').strip()
    try:
        value = kind(text)
        if low <= value <= high:
            return value
    except ValueError:
        pass
    raise SystemExit(f'::error::{name.lower().replace("_", "-")} must be a number from {low} to {high}')


def switch(name):
    value = os.environ.get(f'PW_{name}', '').strip().lower()
    if value not in ('true', 'false', ''):
        raise SystemExit(f'::error::{name.lower().replace("_", "-")} must be true or false')
    return value == 'true'


def addresses(files, protocol):
    """(the different addresses of the files in their order, how many lines are something else)"""
    found, strange = {}, 0
    for name in files:
        try:
            text = Path(name).read_text(encoding='utf-8-sig', errors='replace')
        except OSError:
            raise SystemExit(f'::error::The list {name} cannot be read') from None
        for line in text.splitlines():
            line = line.partition(' ')[0].partition('\t')[0].strip()
            if not line or line.startswith(('#', '//')):
                continue
            if not ADDRESS.fullmatch(line):
                strange += 1
                continue
            found[line if '://' in line or protocol in ('http', 'auto') else f'{protocol}://{line}'] = None
    return list(found), strange


def check(lines, folder, protocol):
    """The answer of `proxy-workbench test --json`."""
    chosen, config = folder / 'list.txt', folder / 'service.json'
    chosen.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    target = dict(url=os.environ.get('PW_URL', '').strip() or 'https://example.com/')
    if words := os.environ.get('PW_CONTAINS', ''):
        target['contains'] = words
    config.write_text(json.dumps(dict(targets=[target])), encoding='utf-8')
    timeout = number('TIMEOUT', 1, 60, float)
    command = [sys.executable, '-m', 'proxy_workbench', 'test', '--json', '--input', str(chosen), '--config', str(config),
               '--data', str(folder / 'data'), '--attempts', '2', '--workers', str(number('WORKERS', 1, 128)),
               '--timeout', str(timeout), '--connect-timeout', str(min(timeout, 5)),
               '--deadline', str(round(number('MINUTES', 0.1, 300, float) * 60, 1))]
    command += ['--detect-protocols'] if protocol == 'auto' else []
    command += ['--allow-private-endpoints'] if switch('ALLOW_PRIVATE') else []
    # The settings of the caller, a proxy of the runner among them, must not change what is measured.
    clean = {name: value for name, value in os.environ.items()
             if name.upper() not in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'PYTHONHOME') and not name.startswith('PROXY_WORKBENCH_')}
    done = subprocess.run(command, env=clean | dict(PYTHONPATH=str(ROOT), PROXY_WORKBENCH_LANG='en'), capture_output=True,
                          text=True, encoding='utf-8')
    try:
        result = json.loads(done.stdout)
    except ValueError:
        result = dict(state='error')
    if done.returncode not in (0, 1) or result['state'] == 'error':
        # A wrong setting. The program names it, and it never repeats an address in such a line.
        words = result.get('error') or (done.stderr.strip().splitlines() or ['The check did not start'])[-1]
        if words == 'NO_VALID_ADDRESSES':
            words = 'No address of the list may be checked. For a proxy on the runner itself set allow-private to true.'
        raise SystemExit(f'::error::{words[:300]}')
    return result


def working(result):
    """The addresses that answered. With `auto` one address can answer in two ways: it still counts once."""
    kept = {}
    for item in result['items']:
        if item['state'] == 'passed':
            kept.setdefault(item['proxy'].partition('://')[2], item['proxy'])
    return list(kept.values())


def report(result, lines, strange, chosen, good, now):
    """(outputs, badge, summary)"""
    states = {item['proxy'].partition('://')[2]: False for item in result['items'] if item['state'] != 'pending'}
    checked = len(states)
    share = round(100 * len(good) / checked, 1) if checked else 0.0
    day = f'{now:%Y-%m-%d %H:%M} UTC'
    badge = dict(schemaVersion=1, label='checked with Proxy Workbench', message=f'{len(good)} of {checked} answered · {now:%Y-%m-%d}',
                 color='0f9d6b' if good else 'red')
    speeds = sorted(item['latency_ms'] for item in result['items'] if item['state'] == 'passed' and item['latency_ms'])
    rows = [('Different addresses in the list', len(lines)), ('Checked', checked), ('**Answered**', f'**{len(good)}** ({share} %)')]
    if strange:
        rows.insert(1, ('Lines that are not an address', strange))
    if speeds:
        rows.append(('Usual time for an answer', f'{round(speeds[len(speeds) // 2])} ms'))
    summary = ['### Proxies', '', '| | |', '| --- | --- |', *(f'| {name} | {value} |' for name, value in rows), '',
               *([f'The list is longer than the limit, so {len(chosen)} addresses were chosen at random.', ''] if len(chosen) < len(lines) else []),
               f'Answered means: opened the page from this server of GitHub at {day}. From your own line the result can be different.',
               '', f'[Proxy Workbench]({PROJECT})', '']
    return dict(total=len(lines), checked=checked, working=len(good), share=share), badge, '\n'.join(summary)


def append(name, text):
    if path := os.environ.get(name):
        with open(path, 'a', encoding='utf-8') as stream:
            stream.write(text)


def put(name, text):
    """A file that the author of the workflow has asked for."""
    if path := os.environ.get(name, '').strip():
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text, encoding='utf-8', newline='\n')


def main():
    protocol = os.environ.get('PW_PROTOCOL', '').strip().lower() or 'http'
    if protocol not in PROTOCOLS:
        raise SystemExit(f'::error::protocol must be one of {", ".join(PROTOCOLS)}')
    files = [line.strip() for line in os.environ.get('PW_LIST', '').splitlines() if line.strip()]
    if not files:
        raise SystemExit('::error::list names no file')
    least, limit = number('MIN_WORKING', 0, 1_000_000), number('SAMPLE', 0, 1_000_000)
    lines, strange = addresses(files, protocol)
    if not lines:
        raise SystemExit('::error::The list has no addresses in the form host:port')
    chosen = random.sample(lines, limit) if 0 < limit < len(lines) else lines
    with tempfile.TemporaryDirectory() as folder:
        result = check(chosen, Path(folder), protocol)
    good = working(result)
    outputs, badge, summary = report(result, lines, strange, chosen, good, datetime.now(timezone.utc))
    put('PW_WORKING_FILE', ''.join(f'{proxy}\n' for proxy in good))
    put('PW_BADGE_FILE', json.dumps(badge, ensure_ascii=False) + '\n')
    append('GITHUB_OUTPUT', ''.join(f'{name}={value}\n' for name, value in outputs.items()))
    append('GITHUB_STEP_SUMMARY', summary)
    print(f'{outputs["working"]} of {outputs["checked"]} checked proxies answered, {outputs["total"]} in the list.')
    if len(good) < least:
        print(f'::error::{len(good)} proxies answered, the workflow asks for {least}.')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
