"""Command `proxy-workbench unblock vault`: manage the opt-in OS key lock."""
from __future__ import annotations

import json

from proxy_workbench.base.i18n import tr
from proxy_workbench.base.vault import ProfileVault, VaultError, may_ask
from .shared import Client, Failed, agree


def add_parsers(command, group):
    sub = group('vault', 'запирание ключей и паролей средствами системы',
                'lock keys and passwords using the operating system store')
    command('status', 'показать состояние замка', 'show the lock state', sub)
    command('on', 'включить замок ключей', 'turn the key lock on', sub)
    command('off', 'выключить замок и вернуть обычные файлы', 'turn the lock off and restore plain files', sub)
    item = command('reset', 'отложить нечитаемые запертые файлы в сторону и выключить замок',
                   'move unreadable locked files aside and turn the lock off', sub)
    item.add_argument('--yes', action='store_true', help=tr('не спрашивать подтверждение', 'do not ask for confirmation'))


_STATES = {
    'off': ('выключен', 'off'),
    'ok': ('включён', 'on'),
    'locked': ('заперт: разблокируйте связку ключей системы и повторите',
               'locked: unlock the system keychain and try again'),
    'key_lost': ('ключ потерян: восстановите из копии или выполните vault reset',
                 'key lost: restore from a backup or run vault reset'),
    'unavailable': ('хранилище ключей системы недоступно',
                    'system key store is unavailable'),
    'corrupt': ('запертый файл повреждён', 'locked file is damaged'),
}


def _describe(status):
    lines = [tr('Замок: ', 'Lock: ') + tr(*_STATES.get(status.get('state'), ('неизвестно', 'unknown')))]
    backend = status.get('backend') or status.get('available_backend')
    if backend:
        lines.append(tr('Хранилище: ', 'Store: ') + str(backend))
    sealed = status.get('sealed_files') or []
    if sealed:
        lines.append(tr('Запертые файлы: ', 'Locked files: ') + ', '.join(sealed))
    if status.get('moved_aside'):
        lines.append(tr('Отложено в сторону: ', 'Moved aside: ') + ', '.join(status['moved_aside']))
    return lines


def _run_offline(data, action_name, agree_flag=False):
    pv = ProfileVault(data)
    try:
        with may_ask():                         # Somebody has typed this and waits for the answer.
            if action_name == 'status':
                return pv.status(probe=True)
            if action_name == 'on':
                return pv.enable()
            if action_name == 'off':
                return pv.disable()
            if action_name == 'reset':
                if not agree_flag:
                    raise Failed('confirm_required')
                return pv.reset()
    except VaultError as exc:
        raise Failed(exc.code) from None
    raise Failed('invalid_request')


def _vault(args):
    client = Client(args)
    folder = client.service.folder
    if args.what == 'reset' and not args.yes:
        agree(args, tr('Отложить запертые файлы в сторону (*.locked-*.vault) и выключить замок?',
                       'Move locked files aside (*.locked-*.vault) and turn the lock off?'))
    if folder.exists():
        action_map = {
            'status': ('vault.status', {}),
            'on': ('vault.enable', {}),
            'off': ('vault.disable', {}),
            'reset': ('vault.reset', {'agree': True}),
        }
        name, payload = action_map[args.what]
        try:
            with client:
                reply = client.act(name, **payload)
        except Failed as exc:
            if exc.code != 'already_running':
                raise
            reply = _run_offline(client.data, args.what, agree_flag=True)
    else:
        reply = _run_offline(client.data, args.what, agree_flag=getattr(args, 'yes', False))
    result = {k: v for k, v in reply.items() if k != 'ok'}
    if args.json:
        print(json.dumps(dict(ok=True, **result), ensure_ascii=False), flush=True)
    else:
        for line in _describe(result):
            print(line, flush=True)
    return 0


COMMANDS = dict(vault=_vault)
__all__ = ['COMMANDS', 'add_parsers']
