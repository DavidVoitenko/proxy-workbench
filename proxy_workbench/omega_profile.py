"""Write a ZeroOmega schema 2 backup for a confirmed, local HTTP gateway."""
from __future__ import annotations

import argparse
import json
import re
import sys

from . import corporate_bundle


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo an unrecognized value, URI, credential or file name.
        raise ValueError('invalid_arguments')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog='proxy-workbench omega-profile', allow_abbrev=False,
                     description='Write a ZeroOmega backup with one fixed 127.0.0.1 HTTP gateway. '
                                 'Restoring this file replaces extension settings. Make a backup first.')
    parser.add_argument('--port', required=True, action='append', metavar='PORT',
                        help='port of your running local gateway')
    parser.add_argument('--output', required=True, action='append', metavar='FILE', help='new local .bak file')
    parser.add_argument('--confirm-local', action='store_true',
                        help='I confirmed this port belongs to my own running HTTP gateway')
    return parser


def render(port, *, confirm_local=False):
    """No browser access, network probes or external profile data."""
    if confirm_local is not True:
        raise ValueError('confirmation_required')
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('invalid_port')
    name = 'Workbench'
    profile = dict(name=name, profileType='FixedProfile', color='#99ccee',
                   fallbackProxy=dict(scheme='http', host='127.0.0.1', port=port),
                   bypassList=[dict(conditionType='BypassCondition', pattern=host)
                               for host in ('127.0.0.1', '::1', 'localhost')])
    options = {
        'schemaVersion': 2,
        '-startupProfileName': '',
        '-quickSwitchProfiles': [],
        '-enableQuickSwitch': False,
        '-refreshOnProfileChange': True,
        '-revertProxyChanges': True,
        '-confirmDeletion': True,
        '-showInspectMenu': True,
        '-addConditionsToBottom': False,
        '-showResultProfileOnActionBadgeText': False,
        '-showExternalProfile': True,
        '-downloadInterval': 0,
        '+' + name: profile,
    }
    # Options.parseOptions detects plain JSON by the very first character.
    return json.dumps(options, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if len(args.port) != 1 or len(args.output) != 1:
            raise ValueError('invalid_arguments')
        if not re.fullmatch('[1-9][0-9]{0,4}', args.port[0]):
            raise ValueError('invalid_port')
        data = render(int(args.port[0]), confirm_local=args.confirm_local)
    except ValueError as exc:
        error = str(exc)
    else:
        try:
            corporate_bundle.publish_private_file(args.output[0], data)
        except FileExistsError:
            error = 'output_exists'
        except (OSError, ValueError, NotImplementedError):
            error = 'output_unavailable'
        else:
            print('ZeroOmega backup saved. Restore replaces extension settings. Make a backup first.')
            return 0
    print(error, file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
