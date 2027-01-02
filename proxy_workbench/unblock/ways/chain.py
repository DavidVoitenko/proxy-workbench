"""A foreground loopback port using the current Double pair and one bought proxy."""
from __future__ import annotations

from contextlib import closing
import getpass
from pathlib import Path
import re
import sys
import time
import warnings

from proxy_workbench.base import paths
from proxy_workbench.base.i18n import tr
from ..connection import controller, local_ports, pins
from ..nodes import links, paid_exit, profile
from ..nodes.model import UnblockError
from ..nodes.store import Store
from ..service.service import ask
from ..terminal.shared import Parser


def _active(folder, proxy):
    """Only a pair proved in use. A new pair or a changed level ends the extra port."""
    state = ask(folder, {'action': 'state'}, timeout=5)
    session, shield, options = state.get('session'), state.get('shield'), state.get('options')
    if (state.get('ok') is not True or not all(type(row) is dict for row in (session, shield, options))
            or session.get('phase') != 'connected' or session.get('way') != 'double'
            or session.get('stopping') is not False or session.get('device') is not False
            or shield.get('level') != 'two' or shield.get('now') != 'two' or shield.get('proving') is not False
            or options.get('checked_only') is not False and not profile.proven(proxy)):
        raise UnblockError('no_pair')
    pair = shield.get('pair')
    if type(pair) is not dict or type(pair.get('id')) is not str or not re.fullmatch(
            '[a-f0-9]{16}:[a-f0-9]{16}', pair['id']):
        raise UnblockError('no_pair')
    return pair['id'], options.get('allow_public') is True


def _read_proxy():
    prompt = tr('Ссылка HTTP или SOCKS5 с логином и паролем (ввод скрыт) ',
                'HTTP or SOCKS5 link with username and password (hidden) ')
    if sys.stdin.isatty():
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            text = getpass.getpass(prompt)
    else:
        text = sys.stdin.readline(links.MAX_LINK + 1)
    if len(text) > links.MAX_LINK:
        raise UnblockError('invalid_link')
    return links.parse_link(text.strip())


def _node(store, ident):
    matches = [node for node in store.nodes() if node.key[:16] == ident]
    if len(matches) != 1:
        raise UnblockError('chain_unknown_node')
    return matches[0]


def serve(data, proxy, *, saved=False):
    paid_exit.check(proxy)
    store = Store(data)
    pair, public = _active(store.folder, proxy)
    nodes = [_node(store, ident) for ident in pair.split(':')]
    # A second instance of a WireGuard peer or of an OpenVPN account would take replies from the main connection.
    if any(node.kind in profile.TUNNELS or pins.names(node) for node in nodes) or len(pins.look(nodes)) != 2:
        raise UnblockError('chain_unsupported')
    options = profile.Options(pairs=(pair,), allow_public=public)
    number = local_ports.free_port()
    document = paid_exit.build(nodes, options, proxy=proxy, mixed_port=number)
    document['mixed-port'] = 0
    print(' → '.join([*pair.split(':'), f'{proxy.kind.upper()} {proxy.key[:16]}', tr('сайт', 'site')]), flush=True)

    def still_wanted():
        if _active(store.folder, proxy) != (pair, public) or saved and _node(store, proxy.key[:16]) != proxy:
            raise UnblockError('no_pair')

    with controller.Cores(data) as cores, closing(controller.Core(cores)) as core:
        core.controller.load(profile.encode(document))
        still_wanted()
        core.controller.delay(profile.OPEN, controller.TEST_URL, expected=controller.expected_status(controller.TEST_URL))
        still_wanted()
        core.listen(number)
        print(tr('Прокси для программы', 'App proxy'), f'{profile.LOOPBACK}:{number}', '(Ctrl+C)', flush=True)
        while core.alive():
            time.sleep(2)
            still_wanted()
        raise UnblockError('core_crashed')


def main(argv=None):
    parser = Parser(description=tr('Свой прокси после двойной защиты. Остановка по Ctrl+C.',
                                   'Your proxy after Double protection. Stop with Ctrl+C.'))
    parser.add_argument('--data', type=Path, help=tr('Папка данных', 'Data folder'))
    parser.add_argument('--proxy-id', help=tr('Номер своего прокси из unblock list. Без него ввод скрыт.',
                                             'Own proxy ID from unblock list. Omit for hidden input.'))
    args = parser.parse_args(argv)
    data = (args.data or paths.default_data()).expanduser().resolve()
    try:
        saved = args.proxy_id is not None
        proxy = _node(Store(data), args.proxy_id) if saved else _read_proxy()
        serve(data, proxy, saved=saved)
    except KeyboardInterrupt:
        return 0
    except (UnblockError, EOFError, OSError, ValueError, getpass.GetPassWarning) as exc:
        print(tr('Порт закрыт. Проверьте прокси и двойную защиту.',
                 'Port closed. Check your proxy and Double protection.'),
              exc.code if isinstance(exc, UnblockError) else '', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
