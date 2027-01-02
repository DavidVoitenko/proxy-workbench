"""Go through the page with VoiceOver and Safari on a disposable Mac, and compare what is spoken.

    python packaging/native_checks/screen_reader_macos.py --out FOLDER

VoiceOver tells a script its last phrase only after the switch "Allow VoiceOver to be controlled with AppleScript", and
macOS asks a person whether the program of the job may talk to VoiceOver. Nobody is there to answer. The image of GitHub
already lets it talk to System Events, so the check copies that permission. Afterwards it takes back both. The keys are
real ones and go through macOS.
"""
from __future__ import annotations

import argparse
from contextlib import closing, suppress
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))

import screen_reader
from split_tun import CheckFailed, disposable, finish, require, wait

ALLOWED = '/private/var/db/Accessibility/.VoiceOverAppleScriptEnabled'
STARTER = '/System/Library/CoreServices/VoiceOver.app/Contents/MacOS/VoiceOverStarter'
SWITCH = ('com.apple.VoiceOver4/default', 'SCREnableAppleScript')
SPLASH = ('com.apple.VoiceOverTraining', 'doNotShowSplashScreen')
PERMISSIONS = Path.home() / 'Library/Application Support/com.apple.TCC/TCC.db'
# Option with Tab reaches every element in Safari, as the settings of Safari say.
KEYS = {'tab': 'key code 48 using {option down}', 'enter': 'key code 36'}


def script(text, seconds=15):
    done = subprocess.run(['/usr/bin/osascript', '-e', text], capture_output=True, text=True, timeout=seconds)
    if done.returncode:
        raise CheckFailed('script_refused', done.stderr.strip()[-300:])
    return done.stdout.rstrip('\n')


class VoiceOver:
    """Its last phrase is asked many times a second. It has no list of phrases."""
    button = 'button'                       # It speaks the language of the Mac, and the page its own.

    def __init__(self):
        self.said, self.last, self.stop = [], '', threading.Event()
        subprocess.Popen([STARTER], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait(self._answers, 'voiceover_silent', 60, 1)
        self.thread = threading.Thread(target=self._listen, daemon=True)
        self.thread.start()

    def _answers(self):
        with suppress(CheckFailed, subprocess.TimeoutExpired):
            script('tell application "VoiceOver" to return content of last phrase')
            return True

    def _listen(self):
        # One script that goes on saves a start of osascript for each question.
        loop = ('set old to ""\nrepeat\n  try\n    tell application "VoiceOver" to set now to content of last phrase\n'
                '    if now is not old then\n      log now\n      set old to now\n    end if\n  end try\n  delay 0.03\nend repeat')
        self.asker = subprocess.Popen(['/usr/bin/osascript', '-e', loop], stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
        began = time.monotonic()
        for line in self.asker.stderr:
            if text := line.strip():
                print(f'{time.monotonic() - began:7.1f} {text}', file=sys.stderr, flush=True)
                self.said.append(text)

    def _read(self):
        new, self.said = self.said, []
        return new

    def heard(self, seconds):
        # It really speaks, and a new sentence waits until the one before is over.
        return screen_reader.quiet(self._read, 3 * seconds, 60)

    def press(self, key):
        script(f'tell application "System Events" to {KEYS[key]}')

    def close(self):
        self.asker.kill()
        subprocess.run(['/usr/bin/pkill', '-f', 'VoiceOver.app/Contents/MacOS/VoiceOver'], timeout=15)


def permit():
    """Who may talk to System Events may also talk to VoiceOver, until `forbid`."""
    with closing(sqlite3.connect(PERMISSIONS, timeout=20)) as base, base:
        base.row_factory = sqlite3.Row
        given = base.execute("SELECT * FROM access WHERE service='kTCCServiceAppleEvents' "
                             "AND indirect_object_identifier='com.apple.systemevents' AND auth_value=2").fetchall()
        require(given, 'no_permission_to_copy')
        for row in given:
            new = dict(row) | dict(indirect_object_identifier='com.apple.VoiceOver', indirect_object_code_identity=None)
            base.execute(f'INSERT OR REPLACE INTO access ({",".join(new)}) VALUES ({",".join("?" * len(new))})', list(new.values()))


def forbid():
    with closing(sqlite3.connect(PERMISSIONS, timeout=20)) as base, base:
        base.execute("DELETE FROM access WHERE service='kTCCServiceAppleEvents' AND indirect_object_identifier='com.apple.VoiceOver'")


def allow():
    """Turn the switch on, and return how to put it back."""
    had = Path(ALLOWED).exists()
    before = {row: subprocess.run(['defaults', 'read', *row], capture_output=True, text=True).stdout.strip() for row in (SWITCH, SPLASH)}
    subprocess.run(['sudo', '-n', '/bin/sh', '-c', f'printf a > {ALLOWED}'], check=True, timeout=30)
    for row in (SWITCH, SPLASH):
        subprocess.run(['defaults', 'write', *row, '-bool', 'true'], check=True, timeout=30)
    permit()

    def back():
        forbid()
        if not had:
            subprocess.run(['sudo', '-n', '/bin/rm', '-f', ALLOWED], timeout=30)
        for row, value in before.items():
            subprocess.run(['defaults', *(('write', *row, '-bool', str(value == '1').lower()) if value else ('delete', *row))], timeout=30)
    return back


def front():
    script('tell application "System Events" to set frontmost of process "Safari" to true')
    return script('tell application "System Events" to return name of first process whose frontmost is true') == 'Safari'


def listen(language, out):
    from tests.support.spoken_way import Way
    with Way(language) as way:
        reader = VoiceOver()
        try:
            # Safari is awake before the page, otherwise its first window takes the focus from it.
            subprocess.run(['/usr/bin/open', '-a', 'Safari', way.url], check=True, timeout=60)
            wait(lambda: subprocess.run(['/usr/bin/pgrep', '-x', 'Safari'], capture_output=True).returncode == 0, 'browser_missing', 60, 1)
            time.sleep(4)
            wait(front, 'browser_not_in_front', 60, 1)
            time.sleep(4)
            return screen_reader.go(reader, way, language)
        except BaseException:
            subprocess.run(['/usr/sbin/screencapture', '-x', str(out / f'screen-{language}.png')], timeout=30)
            with suppress(CheckFailed, subprocess.TimeoutExpired):
                print('windows:', script('tell application "System Events" to return name of every process whose visible is true'), file=sys.stderr)
            print('heard so far:', *reader.heard(1), sep='\n  ', file=sys.stderr)
            raise
        finally:
            subprocess.run(['/usr/bin/pkill', '-x', 'Safari'], timeout=15)
            reader.close()
            time.sleep(2)


def run(out):
    disposable(('darwin',))
    out.mkdir(parents=True, exist_ok=True)
    back = allow()
    try:
        records = [listen(language, out) for language in screen_reader.LANGUAGES]
    finally:
        back()
    wrong = screen_reader.report(records, out)
    print((out / 'heard.md').read_text('utf-8'), file=sys.stderr)
    require(not wrong, 'not_as_expected', '\n'.join(wrong))
    return dict(ok=True, reader='VoiceOver', languages=list(screen_reader.LANGUAGES), steps=sum(len(record.steps) for record in records))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--out', type=Path, default=Path(tempfile.gettempdir()) / 'pwb-heard')
    args = parser.parse_args(argv)
    return finish('The page with VoiceOver', lambda: run(args.out.resolve()))


if __name__ == '__main__':
    raise SystemExit(main())
