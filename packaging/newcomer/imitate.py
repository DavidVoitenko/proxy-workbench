"""Turn this disposable checkout into the source of an imitated release, for packaging/newcomer/update.py.

    python packaging/newcomer/imitate.py 4.0.1 [--broken | --stuck]

Only two things differ from the product: the version, and the address that is asked for releases, which is a server on this
machine. The product has no switch for that address and must not get one, so the change is made here, in a copy that is thrown
away. `--broken` is a version that answers `--version` and crashes as soon as its page should open. `--stuck` does not crash: it
waits behind a window (on Windows) or for nothing, and its page never comes.
"""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SITE = 'http://127.0.0.1:8123'


def edit(name, old, new):
    path = ROOT / name
    text = path.read_text('utf-8')
    if text.count(old) != 1:
        raise SystemExit(f'{name}: {text.count(old)} places instead of one: {old[:60]}')
    path.write_text(text.replace(old, new), 'utf-8', newline='\n')


if __name__ == '__main__':
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('This rewrites the checkout. Only for disposable GitHub machines.')
    version = sys.argv[1]
    subprocess.run(['git', 'checkout', '-q', os.environ['GITHUB_SHA'], '--', '.'], cwd=ROOT, check=True)
    edit('proxy_workbench/base/branding.py', 'PRODUCT_VERSION = "4.0.0"', f'PRODUCT_VERSION = "{version}"')
    edit('pyproject.toml', 'version = "4.0.0"', f'version = "{version}"')
    edit('proxy_workbench/desktop/updates/self_release.py',
         "def __init__(self, *, api=version_notice.LATEST_URL, site=PROJECT_URL, hosts=HOSTS, scheme='https'):",
         f"def __init__(self, *, api='{SITE}/api/latest', site='{SITE}', hosts=frozenset(('{SITE[7:]}',)), scheme='http'):")
    if len(sys.argv) > 2:
        trouble = "raise RuntimeError('This version is broken on purpose.')" if sys.argv[2] == '--broken' else (
            "import ctypes, sys, time; sys.platform == 'win32' and ctypes.windll.user32.MessageBoxW(None, 'Stuck on purpose', 'Stuck', 0x10); time.sleep(10 ** 6)")
        path = ROOT / 'proxy_workbench/web/app.py'
        text = path.read_text('utf-8')
        at = text.index('\n', text.index('):', text.index('\ndef main(')))
        path.write_text(text[:at] + '\n    ' + trouble + text[at:], 'utf-8', newline='\n')
    # The Linux image is built from the committed sources.
    subprocess.run(['git', '-c', 'user.name=imitation', '-c', 'user.email=imitation@example.invalid', 'commit', '-qam',
                    f'Imitation of {version}'], cwd=ROOT, check=True)
    print('This checkout is now', version, *sys.argv[2:])
