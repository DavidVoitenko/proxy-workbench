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
                    description=tr('Проверьте сайт, звонки или закреплённый сервер.',
                                   'Check a site, voice calls, or a pinned server.'))
    parser.add_argument('command', choices=('retry', 'slow', 'calls', 'media', 'pin'), help=tr(
        'retry пробует другой сервер, slow ищет причину задержки, calls проверяет звонки, media проверяет CapCut и видео, pin закрепляет сервер за сайтом',
        'retry tries another server, slow looks for the cause of a delay, calls checks voice calls, media checks CapCut and video, pin pins a server to a site'))
    parser.add_argument('site', nargs='?', metavar='HOST')
    parser.add_argument('--switch', action='store_true', help=tr(
        'для calls: переключиться на найденный сервер', 'for calls: switch to the found server'))
    parser.add_argument('--server', metavar='ID', help=tr(
        'для pin: id сервера', 'for pin: server id'))
    parser.add_argument('--unpin', action='store_true', help=tr(
        'для pin: снять закрепление', 'for pin: remove pin'))
    parser.add_argument('--answer', choices=('wait', 'switch', 'unpin'), help=tr(
        'для pin: ответ при недоступности сервера', 'for pin: answer when the pinned server is unavailable'))
    parser.add_argument('--data', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    if args.command in ('retry', 'slow') and not args.site:
        parser.error('the following arguments are required: HOST')
    args.target = args.site
    try:
        with Client(args) as client:
            if args.command in ('calls', 'media', 'pin'):
                from .one_site.fit_more import cli_run
                return cli_run(args, client)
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
