"""The VPN of the container: one port for the devices of a home network, with a password.

Everything comes from the environment, because the page of a home server has fields for it and no terminal:

* `PROXY_WORKBENCH_VPN_PASSWORD` - the password for the devices, always needed;
* `PW_VPN_KEY` - keys or a subscription address of the person, one per line;
* `PW_VPN_STRANGERS=yes` - the consent to servers of strangers when there is no key.

The core is downloaded once into the data folder and its checksum is compared before it runs.
"""
from __future__ import annotations

import os
import sys

from proxy_workbench.base import paths
from proxy_workbench.base.i18n import tr, utf8_output
from proxy_workbench.unblock.terminal import cli
from proxy_workbench.unblock.service.service import Service


PORT = 7890
_YES = ('yes', 'true', '1', 'да')


def command(env, nodes):
    """The words of `unblock` for this container, or a refusal as ValueError with a sentence for its log."""
    if not env.get(cli.PASSWORD, '').strip():
        raise ValueError(tr(f'Задайте пароль для своих устройств в переменной {cli.PASSWORD}: от 12 знаков.',
                            f'Set a password for your devices in the variable {cli.PASSWORD}: 12 characters or more.'))
    words = ['up', '--install', '--no-system-proxy', '--kill-switch', '--listen', str(PORT)]
    if nodes:
        return words
    if env.get('PW_VPN_KEY', '').strip():       # Never strangers in the place of one's own servers without a word.
        raise ValueError(tr('PW_VPN_KEY не дал ни одного сервера: подписка или прокси не отвечают. Скоро будет новая попытка.',
                            'PW_VPN_KEY gave no server: the subscription or the proxies do not answer. There will be another '
                            'try soon.'))
    if env.get('PW_VPN_STRANGERS', '').strip().lower() in _YES:
        return [*words, '--auto', '--agree', '--hide-address']
    raise ValueError(tr(
        'Нет ключа. Вставьте свой ключ или адрес подписки в PW_VPN_KEY. Своего нет: PW_VPN_STRANGERS=yes, это согласие на '
        'серверы незнакомых людей, их владельцам видно, какие сайты вы открываете.',
        'No key. Put your key or subscription address into PW_VPN_KEY. If you have none: PW_VPN_STRANGERS=yes, that is a consent '
        'to servers of strangers, and their owners see which sites you open.'))


def _prepare(data, env):
    """Save the keys of the environment. Returns how many own keys there are."""
    service = Service(data)
    try:
        if text := env.get('PW_VPN_KEY', '').strip():
            reply = service.act(dict(action='add', text=text))
            if not reply['ok']:
                raise ValueError(tr('PW_VPN_KEY не похож на ключ или адрес подписки: ',
                                    'PW_VPN_KEY does not look like a key or a subscription address: ') + reply['code'])
            for ident in reply['subscriptions']:
                started = service.act(dict(action='refresh', id=ident))
                if started['ok']:
                    service.jobs.wait(service.jobs.get(started['job']), 60)
            if reply['detecting']:
                service.jobs.wait(service.jobs.get(reply['detecting']), 60)
        state = service.act(dict(action='state'))
        if not state['ok']:
            raise ValueError(state['code'])
        return sum(row['source'] == 'personal' and row['enabled'] for row in state['nodes'])
    finally:
        service.close()


def main(env=None):
    utf8_output()
    env = os.environ if env is None else env
    data = paths.default_data()
    try:
        command(env, True)                      # The password first: nothing else is of use without it.
        words = command(env, _prepare(data, env))
    except ValueError as exc:
        print(exc, file=sys.stderr, flush=True)
        return 1
    return cli.main(['--data', str(data), *words])


if __name__ == '__main__':
    raise SystemExit(main())
