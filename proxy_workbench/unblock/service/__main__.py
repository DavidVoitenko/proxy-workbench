"""Commands for a running connection, using the ordinary local client."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from proxy_workbench.base.i18n import tr
from ..terminal.shared import Client, Failed, Parser, say
from ..terminal.texts import TEXT


def main(argv=None):
    parser = Parser(prog='python -m proxy_workbench.unblock.service',
                    description=tr('Проверьте сайт через подключённый сервер.', 'Check a site through the connected server.'))
    parser.add_argument('command', choices=('retry', 'slow'), help=tr(
        'retry пробует другой сервер, slow ищет причину задержки',
        'retry tries another server, slow looks for the cause of a delay'))
    parser.add_argument('site', metavar='HOST')
    parser.add_argument('--data', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        with Client(args) as client:
            result = client.job('sites.' + args.command, site=args.site)
            if args.command == 'slow':
                client.show(result, ' '.join([result['code'], *(f'{k}={v}' for k, v in result.items() if k != 'code')]))
            else:
                reason = say(TEXT, result['before']) if result['before'] else tr('сайт открылся', 'the site opened')
                outcome = (tr('Сайт открылся через другой сервер.', 'The site opened through another server.')
                           if result['changed'] else tr('Подходящей замены нет. Сервер прежний.',
                                                        'No suitable replacement. The server is unchanged.'))
                client.show(result, f"{result['site']} ({result['previous']}): {reason}.", outcome)
            return 0
    except Failed as exc:
        if args.json:
            print(json.dumps(dict(ok=False, code=exc.code)))
        else:
            print(say(TEXT, exc.code), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
