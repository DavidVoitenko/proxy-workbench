"""Give the commands of our pages to the real parsers. Runs in a process of its own, where nothing real can happen.

The parent writes one JSON list of words per line, this process answers with one JSON object per line.
Every command goes the way of a real start: `proxy_workbench.__main__`, a module of the package or a script
of the repository. It ends as soon as the parser has accepted the words. An audit hook refuses connections,
processes and files outside a temporary folder, so also a command that has no parser cannot do anything.
"""
from __future__ import annotations

import argparse
import asyncio  # noqa: F401 - the imports of the standard library that load a library come before the guard
import contextlib
import ctypes  # noqa: F401
import functools
import io
import json
import os
import re
import runpy
import sqlite3  # noqa: F401
import ssl  # noqa: F401
import sys
import uuid  # noqa: F401
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SHOWN = ('examples', 'integrations', 'packaging', 'docs', 'tests', 'compose.yml', 'compose.vpn.yml',
         'compose.gateway.yml', 'compose.workspace.yml', 'proxytool.py', 'gui.py')
_REFUSED = ('subprocess.', 'socket.', 'ctypes.dl', 'os.system', 'os.exec', 'os.fork', 'os.posix_spawn', 'os.spawn',
            'os.kill', 'os.startfile', 'pty.', 'webbrowser.', 'winreg.', 'urllib.')
_CHANGES = ('os.remove', 'os.rename', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.chown', 'os.link', 'os.symlink',
            'os.truncate', 'os.utime', 'shutil.', 'sqlite3.connect')


#: The words were right, only this computer has not the file or the system of the example.
SURROUNDINGS = 'file_unavailable|unsupported_platform|invalid_nonce|invalid_team_id|No such file|preset signat'


class Accepted(BaseException):
    """The parser took the words."""


class Wrong(BaseException):
    """The parser took a word that the command itself does not know."""


class Refused(BaseException):
    """The command wanted to do something real before its words were read."""


class Guard:
    active = False
    sandbox = ''

    def __call__(self, event, args):
        if not self.active:
            return
        if event.startswith(_REFUSED):
            if event.startswith('ctypes.') and _importing():
                return
            raise Refused(event)
        if event == 'open':
            path, mode, flags = args
            writes = isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)
            if not (writes or isinstance(mode, str) and set(mode) & set('wax+')):
                return
        elif event.startswith(_CHANGES):
            path = args[0] if args else ''
        else:
            return
        if isinstance(path, int) or path in (os.devnull, ':memory:'):
            return
        Guard.active = False
        try:
            inside = os.path.realpath(os.fsdecode(path)).startswith(self.sandbox)
        finally:
            Guard.active = True
        if not inside:
            raise Refused(f'{event} {os.path.basename(os.fsdecode(path))}')


def _importing():
    """A module that names a library of the system at its top does not call it yet."""
    frame = sys._getframe(1)
    while frame is not None:
        if frame.f_code.co_filename == '<frozen importlib._bootstrap>':
            return True
        frame = frame.f_back
    return False


class Watch:
    """Ends a command when the outermost parser has taken every word."""
    PARSERS = ('parse_known_args', 'parse_known_intermixed_args')

    def __init__(self):
        self.depth, self.parsed = 0, False

    def wrap(self, real):
        def parse(parser, args=None, namespace=None):
            self.depth += 1
            try:
                found, rest = real(parser, args, namespace)
            finally:
                self.depth -= 1
            if not self.depth and not rest:
                self.accept(found)
            return found, rest
        return parse

    def accept(self, found):
        if not hasattr(found, 'items') or not hasattr(found, 'command'):
            raise Accepted
        # The main commands compare their options after the parser, before the first step that changes something.
        self.parsed = True
        known = main_actions().get(found.command)
        if known and found.items and found.items[0] not in known:
            raise Wrong(f'{found.command} has no action {found.items[0]}')

    def __enter__(self):
        from proxy_workbench.proxies.checks import engine
        self.patches = [patch.object(argparse.ArgumentParser, name, self.wrap(getattr(argparse.ArgumentParser, name)))
                        for name in self.PARSERS]
        self.patches += [patch.object(engine, 'test_proxies', side_effect=Accepted), patch('os.umask', side_effect=Accepted)]
        for item in self.patches:
            item.start()
        return self

    def __exit__(self, *_):
        for item in reversed(self.patches):
            item.stop()


@functools.cache
def main_actions():
    """The words after `source`, `pool`, `schedule` and so on: the parser takes any, the command does not."""
    from proxy_workbench.cli import completion
    _, table = completion._grammar({})
    return {key.removeprefix('after/'): set(words) for key, words in table.items()
            if key.startswith('after/') and '/' not in key.removeprefix('after/')}


def _start(words):
    kind, name, argv = words[0], words[1], words[2:]
    sys.argv = [name, *argv]
    if kind == 'program':
        from proxy_workbench.__main__ import main
        return main(argv)
    if kind == 'module':
        return runpy.run_module(name, run_name='__main__', alter_sys=True)
    sys.path.insert(0, str((ROOT / name).parent))
    try:
        return runpy.run_path(str(ROOT / name), run_name='__main__')
    finally:
        sys.path.pop(0)


def try_one(words):
    """What the parser says: ok, wrong (it does not take the words) or unread (it never came to read them)."""
    out, err = (io.TextIOWrapper(io.BytesIO(), encoding='utf-8', write_through=True) for _ in range(2))
    stdin, argv = sys.stdin, sys.argv
    sys.stdin = io.TextIOWrapper(io.BytesIO(b''), encoding='utf-8')
    with Watch() as watch, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        Guard.active = True
        try:
            code = _start(words)
            state, text = ('wrong' if code == 2 else 'ok'), str(code or '')
        except Accepted:
            state, text = 'ok', ''
        except Wrong as exc:
            state, text = 'wrong', str(exc)
        except Refused as exc:
            state, text = ('ok' if watch.parsed else 'unread'), str(exc)
        except SystemExit as exc:
            # A parser says no with 2. Other numbers and words come from the work after it.
            state, text = ('wrong' if exc.code == 2 else 'ok'), str(exc.code)
        except BaseException as exc:
            state, text = ('ok' if watch.parsed else 'wrong'), f'{type(exc).__name__}: {exc}'
        finally:
            Guard.active = False
    sys.stdin, sys.argv = stdin, argv
    shown, complaint = (stream.buffer.getvalue().decode('utf-8', 'replace') for stream in (out, err))
    said = (complaint.strip() or shown.strip()).splitlines()
    if state == 'ok' and re.search('invalid_arguments|unrecognized arguments', ' '.join(said)):
        state = 'wrong'
    elif state == 'wrong' and re.search(SURROUNDINGS, ' '.join(said) + text):
        state = 'unread'
    options = set(re.findall(r'(?<![\w-])--?[A-Za-z][\w-]*', shown)) if '--help' in words else ()
    return {'state': state, 'text': text, 'said': ' '.join(said[-3:])[-400:], 'options': sorted(options)}


def main():
    sandbox = os.path.realpath(sys.argv[1])
    os.chdir(sandbox)
    for name in SHOWN:
        with contextlib.suppress(FileExistsError):
            os.symlink(ROOT / name, name)
    os.environ.update(HOME=sandbox, USERPROFILE=sandbox, APPDATA=sandbox, LOCALAPPDATA=sandbox, XDG_CONFIG_HOME=sandbox,
                      XDG_DATA_HOME=sandbox, XDG_STATE_HOME=sandbox, XDG_CACHE_HOME=sandbox,
                      PROXY_WORKBENCH_DATA=os.path.join(sandbox, 'data'), PROXY_WORKBENCH_LANG='en')
    sys.path.insert(0, str(ROOT))
    Guard.sandbox = sandbox + os.sep
    main_actions()
    sys.addaudithook(Guard())
    answers = sys.stdout
    for line in sys.stdin:
        print(json.dumps(try_one(json.loads(line))), file=answers, flush=True)


if __name__ == '__main__':
    main()
