"""Check an explicitly identified personal listener and export one changedetection.io proxy."""
from __future__ import annotations

import argparse
from contextlib import closing
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import sys

from . import corporate_bundle, gateway, route_policy


_HOST = '127.0.0.1'
_LIMIT = 16384


class MonitorError(ValueError):
    """Fixed codes only. No local paths, upstream identities or response bodies."""


def _check(port):
    # The personal listener never loads a public generation or lists a top
    # upstream. These counters are a compatibility check, not proof of identity.
    try:
        with closing(HTTPConnection(_HOST, port, timeout=2)) as conn:
            conn.request('GET', '/status', headers={'Connection': 'close'})
            with conn.getresponse() as response:
                if response.status != 200:
                    raise MonitorError('gateway_unavailable')
                payload = response.read(_LIMIT + 1)
        if len(payload) > _LIMIT:
            raise MonitorError('invalid_status')
        state = json.loads(payload.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if (not isinstance(state, dict)
                or any(type(state.get(k)) is not int or state[k] != 1 for k in ('available', 'proxies'))
                or state.get('generation', False) is not None
                or state.get('binding') != gateway.Binding().as_dict()
                or state.get('quarantine_state') != 'not_applicable'
                or state.get('top') != []):
            raise MonitorError('personal_listener_required')
    except MonitorError:
        raise
    except (OSError, HTTPException):
        raise MonitorError('gateway_unavailable') from None
    except (ValueError, RecursionError):
        raise MonitorError('invalid_status') from None


def prepare(port: int, *, confirmed=False, output=None, reuse_seconds=300):
    """Without an output file, check readiness only. Never fetch a watched page."""
    if confirmed is not True:
        raise MonitorError('personal_confirmation_required')
    if type(port) is not int or not 1024 <= port <= 65535:
        raise MonitorError('invalid_port')
    if type(reuse_seconds) is not int or not 60 <= reuse_seconds <= 86400:
        raise MonitorError('invalid_interval')
    try:
        if output is not None:
            target = corporate_bundle.local_path(output)
            parent = target.parent.lstat()
            if (target.name != 'proxies.json' or
                    (os.name == 'posix' and (parent.st_uid != os.geteuid() or parent.st_mode & 0o022))):
                raise MonitorError('unsafe_output')
            if os.path.lexists(target):
                raise MonitorError('output_exists')
        _check(port)
        url = f'http://{_HOST}:{port}'
        if output is not None:
            document = {'workbench-personal': {'label': 'Workbench personal', 'url': url,
                                                'reuse_time_minimum': reuse_seconds}}
            payload = (json.dumps(document, indent=2) + '\n').encode('ascii')
            corporate_bundle.publish_private_file(target, payload, expected_parent=parent)
        return dict(ok=True, url=url, written=output is not None, identity_verified=False)
    except MonitorError:
        raise
    except FileExistsError:
        raise MonitorError('output_exists') from None
    except (ValueError, OSError, NotImplementedError):
        raise MonitorError('unsafe_output') from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '{"ok":false,"code":"invalid_arguments"}\n')


def _parser():
    parser = _Parser(prog='proxy-workbench change-monitor', description=__doc__, allow_abbrev=False)
    parser.add_argument('--personal-port', type=int, required=True, help='Current port from My proxies')
    parser.add_argument('--confirm-personal', required=True, action='store_true',
                        help='I verified this port belongs to my dedicated personal gateway')
    parser.add_argument('--output', type=Path, help='New proxies.json. Omit to check the listener only.')
    parser.add_argument('--reuse-seconds', type=int, default=300, help='Minimum reuse delay (60 to 86400)')
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        result = prepare(args.personal_port, confirmed=args.confirm_personal, output=args.output,
                         reuse_seconds=args.reuse_seconds)
    except MonitorError as exc:
        print(json.dumps(dict(ok=False, code=str(exc))), file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
