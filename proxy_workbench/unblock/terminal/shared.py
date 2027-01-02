"""What every command of `proxy-workbench unblock` shares: the client, private input, a question, the foreground."""
from __future__ import annotations

import argparse
from contextlib import suppress
import json
import os
from pathlib import Path
import signal
import sys
import time

from proxy_workbench.base.i18n import tr
from ..service.service import Service


POLL = .3


class Failed(Exception):
    def __init__(self, code, reason=None):
        super().__init__(code)
        self.code, self.reason = code, reason


def say(table, code):
    text = table.get(code)
    return tr(*text) if text else code


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **options):
        super().__init__(*args, allow_abbrev=False, **options)

    def error(self, message):
        # argparse repeats the wrong argument, and that can be a key pasted into the wrong place.
        shown = message if message.startswith('the following arguments are required') else tr(
            'Проверьте команду: что ей можно передать, покажет --help. Ключи передаются через стандартный ввод или файл, не аргументом.',
            'Check the command: --help shows what it takes. Keys are passed through standard input or a file, not as an argument.')
        self.exit(2, f'{self.format_usage()}{shown}\n')


# Talking to the service --------------------------------------------------------

class Client:
    """The service of the data folder, here or in the process that already owns it."""

    def __init__(self, args, *, control=False):
        from proxy_workbench.base import paths, project_sign
        self.data = (args.data or paths.default_data()).expanduser().resolve()
        project_sign.use(self.data)
        self.json = getattr(args, 'json', False)
        self.service = Service(self.data, control=control)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        # A second Ctrl+C must not interrupt the return of the computer's settings.
        with suppress(ValueError):
            for name in ('SIGINT', 'SIGTERM', 'SIGHUP', 'SIGBREAK'):
                if hasattr(signal, name):
                    signal.signal(getattr(signal, name), signal.SIG_IGN)
        self.service.close()

    def act(self, action, **fields):
        reply = self.service.act({'action': action, **{key: value for key, value in fields.items() if value is not None}})
        if not reply['ok']:
            raise Failed(reply['code'], reply.get('reason'))
        return reply

    def job(self, action, **fields):
        """Run a job to its end and return the result. Ctrl+C cancels it."""
        reply = self.act(action, **fields, **{'async': True})
        shown = None
        try:
            while True:
                row = next((row for row in self.act('state')['jobs'] if row['id'] == reply['job']), None)
                if row is None:
                    raise Failed('job_missing')
                if row['state'] != 'running':
                    break
                if row['total'] and (row['done'], row['total']) != shown and not self.json and sys.stderr.isatty():
                    shown = row['done'], row['total']
                    print(f'\r{shown[0]} / {shown[1]} ', end='', file=sys.stderr, flush=True)
                time.sleep(POLL)
        except KeyboardInterrupt:
            with suppress(Failed):
                self.act('cancel', job=reply['job'])
            raise
        finally:
            if shown:
                print(file=sys.stderr)
        if row['state'] != 'done':
            raise Failed(row['code'] or 'unavailable', row['reason'])
        return row['result'] or {}

    def wait_here(self, ident):
        """The result of a job that a local action has started in this process."""
        while (row := self.service.jobs.get(ident)).state == 'running':
            time.sleep(POLL)
        if row.state != 'done':
            raise Failed(row.code or 'unavailable', row.reason)
        return row.result or {}

    def show(self, body, *lines):
        if self.json:
            print(json.dumps({'ok': True, **body}, ensure_ascii=False), flush=True)
        else:
            for line in lines:
                print(line, flush=True)


def private_input(path, prompt):
    """Private text from a file or standard input."""
    try:
        if path and path != '-':
            return Path(path).expanduser().read_text('utf-8-sig')
        if sys.stdin.isatty():              # Windows ends a text with other keys.
            print(prompt.replace('Ctrl+D', 'Ctrl+Z, Enter') if os.name == 'nt' else prompt, file=sys.stderr, flush=True)
        return sys.stdin.read()
    except (OSError, UnicodeError):
        raise Failed('file_unreadable') from None


def secret(path, prompt):
    """One private line: from a file, from a hidden prompt or from standard input."""
    if not path and sys.stdin.isatty():
        import getpass
        return getpass.getpass(prompt + ' ').strip()
    return next(iter(private_input(path, prompt).splitlines()), '').strip()


def pause():
    time.sleep(POLL)


def agree(args, question):
    """A yes in the terminal. Programs have to pass the flag."""
    if getattr(args, 'yes', False):
        return
    if args.json or not sys.stdin.isatty():
        raise Failed('confirm_required')
    if input(f'{question} [y/N] ').strip().lower() not in ('y', 'yes', 'д', 'да'):
        raise Failed('confirm_required')


def hold(client, alive, stop, tick=None):
    """Stay in the foreground while `alive(state)` says so. Any end of the process runs `stop`."""
    try:
        while True:
            state = client.act('state')
            if not alive(state):
                return state
            if tick is not None:
                tick(state)
            time.sleep(POLL)
    except KeyboardInterrupt:
        stop()
        return None


def latency(value):
    return '' if value is None else tr(f'{value} мс', f'{value} ms')


def foreground(args, name, start, text):
    """Start one tool and keep it until Ctrl+C or until somebody else stops it."""
    with Client(args, control=True) as client:
        reply = start(client)
        client.show({key: value for key, value in reply.items() if key != 'ok'}, text(reply))
        hold(client, lambda state: state['tools'].get(name, {}).get('running'), lambda: client.act(f'{name}.stop'))


def certificate(reply):
    """The line to compare with the warning of Safari, for a page of this computer."""
    found = reply.get('fingerprint')
    return [tr(f'SHA-256 сертификата этой страницы: {found}', f'SHA-256 of the certificate of this page: {found}')] if found else []
