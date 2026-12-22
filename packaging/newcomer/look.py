"""Why does an application that was started at login stay after it was asked to quit? Starts it in several ways and shows its stacks."""
import os
from pathlib import Path
import subprocess
import sys
import time

import psutil
from playwright.sync_api import sync_playwright

import walk as w
from walk import check, run, say

WAYS = (('--no-browser',), ('--background', '--no-browser'))

if __name__ == '__main__':
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('Only for disposable GitHub machines.')
    w.OUT = Path(sys.argv[1]).resolve()
    w.OUT.mkdir(parents=True, exist_ok=True)
    w.system = (w.Windows if w.WIN else w.Linux)()
    w.BEFORE, w.SELLER = w.system.read(), w.Seller()
    w.SELLER.start()
    with sync_playwright() as playwright:
        w.playwright, w.HOME = playwright, w.direct()
        number = 0
        for connected in (False, True):
            for arguments in WAYS:
                for flags in ((0, 0x208) if w.WIN else (0,)):
                    number += 1
                    name = f'{" ".join(arguments)}, flags {flags:#x}, {"connected before" if connected else "never connected"}'
                    say('=====', name)
                    data = w.OUT.parent / f'look-{number}'
                    app = w.App([sys.executable, '-m', 'proxy_workbench'], data, dict(PROXY_WORKBENCH_DATA=str(data)))
                    if connected:               # The first start makes the connection, the second one finds it.
                        app.start('--no-browser')
                        page = w.Page(app)
                        page.open()
                        page.click('#first-run-unblock', 1.5)
                        w.paste(page, f'127.0.0.1:{w.SELLER.port}:buyer:good-pass')
                        page.connected('first', 180, 1)
                        app.quit()
                    process = subprocess.Popen([*app.command, *arguments], env=app.env, cwd=w.ROOT, stdin=subprocess.DEVNULL,
                                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
                    time.sleep(12)
                    if connected:
                        app.url = f'http://127.0.0.1:{__import__("json").loads((data / "gui-address.json").read_text())["port"]}/'
                        page.open()
                        page.connected('again', 60, 1, ('connected',))
                        page.off()
                        page.chrome.close()
                    code, text, error = run(*app.command, '--quit', timeout=100, env=app.env, cwd=w.ROOT)
                    begun = time.time()
                    while process.poll() is None and time.time() - begun < 40:
                        time.sleep(.2)
                    check(f'ends: {name}', process.poll() is not None, f'--quit {code}, then {time.time() - begun:.1f} s, code {process.poll()}')
                    if process.poll() is None:
                        for item in [psutil.Process(process.pid), *psutil.Process(process.pid).children(recursive=True)]:
                            say(item.pid, ' '.join(item.cmdline())[-120:])
                            print(run('py-spy', 'dump', '--pid', item.pid)[1], flush=True)
                        for log in data.rglob('*.log'):
                            print(log, log.read_text('utf-8', 'replace')[-1500:], flush=True)
                        for item in psutil.Process(process.pid).children(recursive=True):
                            item.kill()
                        process.kill()
    os._exit(0)
