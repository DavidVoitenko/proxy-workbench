"""Local launch measurements on macOS. Run as python -m tests.web.measure_light."""
import argparse
import ctypes
import gzip
from html.parser import HTMLParser
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile
import time


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == 'script' and 'src' in values:
            self.assets.append(values['src'])
        if tag == 'link' and values.get('rel') == 'stylesheet':
            self.assets.append(values['href'])


def resident(pid):
    # PROC_PIDTASKINFO starts with virtual size and resident size in bytes.
    info = (ctypes.c_uint64 * 64)()
    if ctypes.CDLL(None).proc_pidinfo(pid, 4, 0, info, ctypes.sizeof(info)) < 16:
        raise OSError('Could not measure RSS')
    return round(info[1] / 2**20, 2)


def get(port, path, tag=None):
    connection = HTTPConnection('127.0.0.1', port, timeout=10)
    headers = {'Accept-Encoding': 'gzip'}
    if tag:
        headers['If-None-Match'] = tag
    try:
        connection.request('GET', path, headers=headers)
        with connection.getresponse() as response:
            if response.status != (304 if tag else 200):
                raise ValueError(f'{path} returned {response.status}')
            raw = response.read(16 * 1024 * 1024)
            data = gzip.decompress(raw) if response.getheader('Content-Encoding') == 'gzip' else raw
            return data, len(raw), response.getheader('ETag')
    finally:
        connection.close()


def sample(home, label, idle):
    env = dict(os.environ, HOME=home, PYTHONDONTWRITEBYTECODE='', PROXY_WORKBENCH_FETCH_URL='',
               PROXY_WORKBENCH_SYSTEM_PROXY='0', PROXY_WORKBENCH_VPN_PREVIEW='0',
               PROXY_WORKBENCH_DATA=home, PROXY_WORKBENCH_CACHE=home, PROXY_WORKBENCH_LOGS=home)
    command = [sys.executable, '-X', 'pycache_prefix=' + home + '/bytecode', '-m', 'proxy_workbench',
               'gui', '--no-browser', '--no-api', '--no-gateway', '--data', home]
    start = time.perf_counter()
    with subprocess.Popen(command, env=env, stdout=subprocess.PIPE) as process:
        try:
            if not select.select([process.stdout], [], [], 30)[0]:
                raise TimeoutError('No GUI address')
            port = int(re.search(rb'http://127\.0\.0\.1:(\d+)/', process.stdout.readline(4096))[1])
            html, wire, _ = get(port, '/')
            ready = time.perf_counter()
            page = Page()
            page.feed(html.decode())
            page.close()
            parsed = time.perf_counter()
            size = len(html)
            tags = {}
            scripts = []
            for path in dict.fromkeys(page.assets):
                body, length, tags[path] = get(port, path)
                if path.split('?')[0].endswith('.js'):
                    scripts.append(body.decode())
                size += len(body)
                wire += length
            loaded = time.perf_counter()
            for path, tag in tags.items():
                get(port, path, tag)
            checked = time.perf_counter()
            print(label, 'HTML, parse, all, 304 (ms):',
                  *(round(1000 * t, 2) for t in (ready-start, parsed-ready, loaded-start, checked-loaded)),
                  'bytes (HTML, all, wire):', len(html), size, wire, 'RSS MiB:', resident(process.pid), flush=True)
            code = '''
const scripts = JSON.parse(require("fs").readFileSync(0, "utf8"));
const {Script} = require("node:vm");
const start = performance.now();
for (const source of scripts) new Script(source);
console.log("JS compile (ms):", (performance.now() - start).toFixed(2));
'''
            subprocess.run(['node', '-e', code], input=json.dumps(scripts).encode(), timeout=30, check=True)
            if idle:
                time.sleep(600)
                print('RSS after 600 seconds (MiB):', resident(process.pid), flush=True)
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--idle', action='store_true')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as profile:
        sample(profile, 'cold', False)
        sample(profile, 'warm', args.idle)
