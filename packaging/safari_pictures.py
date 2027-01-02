"""Pictures for docs/start/safari-mac: what macOS and Safari show while Proxy Workbench is on, and after it is off.

    python packaging/safari_pictures.py --out FOLDER

Only on a disposable Mac of GitHub. The proxy is set and put back by the program itself, in the same session as in
native_checks/system_proxy_macos.py. Apple's own networksetup confirms both states before a picture is taken. Turn the
PNG files into WebP with packaging/safari_pictures.py --webp FOLDER, which needs Pillow.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'packaging/native_checks'), str(ROOT)]

from split_tun import LOCAL, CheckFailed, disposable, finish, require, wait  # noqa: E402

PORT = 17890                                # The usual port of the program, so the picture looks as at home.
LANGUAGES = ('en', 'ru')
PROXIES = 'x-apple.systempreferences:com.apple.Network-Settings.extension?Proxies'
ADVANCED = dict(en='Advanced', ru='Дополнения')
ROWS = dict(en=366, ru=383)                 # Where the last rows of this window begin. Under them is the Dock.
NAMES = ('safari-proxy-on', 'safari-proxy-off', 'safari-settings')


def script(text, check=True):
    done = subprocess.run(['/usr/bin/osascript', '-e', text], capture_output=True, text=True, timeout=30)
    if done.returncode and check:
        raise CheckFailed('script_refused', done.stderr.strip()[-300:])
    return done.stdout.strip()


def frame(process):
    """Place and size of the front window, or None."""
    text = script(f'tell application "System Events" to tell process "{process}" to get {{position, size}} of window 1', check=False)
    numbers = [int(part) for part in text.split(',') if part.strip().lstrip('-').isdigit()]
    return numbers if len(numbers) == 4 and min(numbers[2:]) > 200 else None


def picture(process, path):
    """One window, when it has stopped to move."""
    script(f'tell application "System Events" to set frontmost of process "{process}" to true')
    place = wait(lambda: frame(process), 'no_window', 40, .5)
    time.sleep(2.5)
    place = frame(process) or place
    subprocess.run(['/usr/sbin/screencapture', '-x', '-R', ','.join(map(str, place)), str(path)], check=True, timeout=30)
    require(path.stat().st_size > 20_000, 'empty_picture')


def close(*applications):
    """Not with a script: macOS would ask a person whether this job may talk to the application."""
    for name in applications:
        subprocess.run(['/usr/bin/pkill', '-x', name], timeout=15)
    time.sleep(2)


def proxies(path):
    close('System Settings')
    subprocess.run(['/usr/bin/open', PROXIES], check=True, timeout=30)
    picture('System Settings', path)


def safari(language, path):
    close('Safari')
    subprocess.run(['/usr/bin/open', '-a', 'Safari', 'about:blank'], check=True, timeout=30)
    wait(lambda: frame('Safari'), 'no_window', 60, 1)
    script('tell application "System Events" to set frontmost of process "Safari" to true')
    script('tell application "System Events" to keystroke "," using command down')
    time.sleep(2)
    script(f'tell application "System Events" to tell process "Safari" to click button "{ADVANCED[language]}" of toolbar 1 of window 1')
    picture('Safari', path)


def run(out):
    disposable(('darwin',))
    from system_proxy_macos import Gateway, MacOS, Owner

    out.mkdir(parents=True, exist_ok=True)
    system = MacOS()
    before = system.saved(), system.active()
    require(not before[1], 'proxy_already_on')
    wide = subprocess.run(['defaults', 'read', '-g', 'AppleLanguages'], capture_output=True, text=True).stdout

    class Usual(Gateway):
        address, allow_reuse_address = (LOCAL, PORT), True

    try:
        for language in LANGUAGES:
            subprocess.run(['defaults', 'write', '-g', 'AppleLanguages', '-array', language, 'en'], check=True, timeout=30)
            with Usual() as gateway, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
                owner = Owner(system, home, gateway.port, 'stop')
                try:
                    owner.reaches('active')
                    wait(lambda: system.active() == dict.fromkeys(('HTTP', 'HTTPS'), (LOCAL, gateway.port)), 'route_not_active')
                    proxies(out / f'safari-proxy-on.{language}.png')
                    safari(language, out / f'safari-settings.{language}.png')
                    close('System Settings', 'Safari')
                    owner.stop()
                    owner.reaches('off')
                finally:
                    owner.close()
            wait(lambda: (system.saved(), system.active()) == before, 'not_put_back', 40)
            proxies(out / f'safari-proxy-off.{language}.png')
    except BaseException:
        subprocess.run(['/usr/sbin/screencapture', '-x', str(out / 'screen.png')], timeout=30)
        raise
    finally:
        with suppress(CheckFailed, subprocess.SubprocessError):
            close('System Settings', 'Safari')
        if wide:
            subprocess.run(['defaults', 'write', '-g', 'AppleLanguages', wide], timeout=30)
    return dict(ok=True, pictures=sorted(path.name for path in out.glob('*.png')), put_back=True)


def webp(folder):
    """`name.en.png` becomes `name.webp` and `name.ru.png` becomes `name.ru.webp`, as the guides want it.

    The window of Safari is wider than the screen of the machine, and only its last rows matter.
    """
    from PIL import Image
    target = ROOT / 'docs/assets/screenshots/open'
    for name in NAMES:
        for language in LANGUAGES:
            image = Image.open(folder / f'{name}.{language}.png').convert('RGB')
            if name == 'safari-settings':
                image = image.crop((0, ROWS[language], 640, ROWS[language] + 160))
            image.save(
                target / f'{name}{"" if language == "en" else "." + language}.webp', method=6,
                quality=97 if name == 'safari-settings' else 88)      # It is small already, and its copy has to be smaller.


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--out', type=Path)
    parser.add_argument('--webp', type=Path, metavar='FOLDER')
    args = parser.parse_args(argv)
    if args.webp:
        return webp(args.webp)
    if not args.out:
        parser.error('--out or --webp is required')
    return finish('Pictures of Safari', lambda: run(args.out.resolve()))


if __name__ == '__main__':
    raise SystemExit(main())
