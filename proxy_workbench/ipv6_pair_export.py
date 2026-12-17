"""Preview or export private accesses with saved IPv6 exit and target evidence. No network checks."""
from __future__ import annotations

from contextlib import ExitStack, closing
import json
import re
import sqlite3
import sys
import time

from . import file_vault, group_plan, integrity, personal, personal_check_ipv6, personal_history
from . import personal_profiles, proxytool, reference_store, secrets
from .ipv6_pair import MAX_ROWS
from .maintenance import exclusive_lock
from .reference_store import ReferenceError


def _parser():
    parser = reference_store._Parser(prog='proxy-workbench ipv6-pair export', description=__doc__,
                                     allow_abbrev=False)
    parser.add_argument('--data', required=True, help='Stopped Workbench folder containing personal.pwv')
    parser.add_argument('--target', required=True, help='Exact saved HTTPS domain URL without a query')
    parser.add_argument('--ipv6', required=True, help='Public IPv6 address pinned in the saved profile')
    parser.add_argument('--window', choices=('last_24h', 'two_24h', 'last_7d', 'two_7d'), default='last_24h')
    parser.add_argument('--passphrase-stdin', action='store_true', help='Read the vault password from a pipe')
    parser.add_argument('--select', nargs='+', action='extend', default=[], metavar='TOKEN',
                        help=f'Choose 1–{MAX_ROWS} preview tokens from one profile, in output order')
    parser.add_argument('--output', help='New local .txt file outside the data folder. Provide only with --select')
    parser.add_argument('--confirm-credentials', action='store_true', help='Allow plaintext logins in the new file')
    return parser


def _profiles(desk, args):
    profiles = set()
    for entry in personal_profiles.entries(desk._db):
        spec = entry['spec']
        if (spec['target'] == args.target and 'ipv6_pin' in spec
                and personal_check_ipv6.pin(spec)['address'] == args.ipv6):
            profiles.add(entry['id'])
    if not profiles:
        raise ReferenceError('profile_not_found')
    return profiles


def _candidates(desk, args, profiles, *, ids=None):
    from .proxybroker_serve import _regular
    data = desk.path.parent
    _regular(data / 'denylist.txt', missing=True)
    rules = proxytool.load_local_denylist(data)
    if rules.error or rules.invalid:
        raise ReferenceError('invalid_denylist')
    rows = {}
    for position, item in enumerate(desk._items(access_ids=ids), 1):
        history = item.get('history') or {}
        if (item['status'] in ('expired', 'delete_pending', 'unavailable') or item['over_limit']
                or history.get('revision') != item['revision'] or history.get('failure_streak')
                or history.get('quarantined') or rules.match(item['proxy'])):
            continue
        for site in history['sites']:
            key = site['profile_id']
            if key not in profiles or not personal_history.matches_ipv6(
                    site, args.window, time.time(), target=True, exit_required=True):
                continue
            previous = site['ipv6']['previous_exit_at'] if args.window.startswith('two_') else None
            # A row number alone can change owners. Bind the preview to the sealed
            # file, exact access revision, pinned profile and qualifying attempts.
            binding = [desk._file.stamp, item['id'], item['revision'], key, args.window, site['checked_at'], previous]
            token = reference_store._digest(json.dumps(binding))[:32]
            rows[token] = (item, dict(token=token, file_row=position, profile_id=key, auth=item['auth'],
                                      checked_at=site['checked_at'], previous_at=previous,
                                      exit_family=site['exit_family'], target_family=site['target_family']))
    desk._file.require_current(desk._file.unlock_id)
    return rows


def _export(desk, args, transfer, output):
    profiles = _profiles(desk, args)
    candidates = _candidates(desk, args, profiles)
    if not args.select:
        return dict(window=args.window, rows=[row for _, row in candidates.values()])
    if not candidates.keys() >= set(args.select):
        raise ReferenceError('selection_changed')
    selected = [candidates[token] for token in args.select]
    if len({row['profile_id'] for _, row in selected}) != 1:
        raise ReferenceError('mixed_profiles')
    if not args.confirm_credentials and any(item['auth'] for item, _ in selected):
        raise ReferenceError('confirmation_required')
    ids = [item['id'] for item, _ in selected]
    body = dict(ids=ids, expected_accesses=[['file', item['revision']] for item, _ in selected],
                profile_id=selected[0][1]['profile_id'], profile_exit_family=6, target_family=6,
                ipv6_window=args.window, include_credentials=args.confirm_credentials, confirm=args.confirm_credentials)
    result = desk.handle('export', body)
    if result['skipped']:
        raise ReferenceError('selection_changed')

    def recheck():
        # The window or local policy can change during credential resolution or fsync.
        current = _candidates(desk, args, profiles, ids=ids)
        if not current.keys() >= set(args.select):
            raise ReferenceError('selection_changed')

    transfer._publish_file(output, result['content'].encode(), output.parent.lstat(), recheck)
    return dict(exported=len(ids), window=args.window)


def _run(args):
    if (bool(args.select) != (args.output is not None) or args.confirm_credentials and not args.select
            or len(args.select) > MAX_ROWS or len(set(args.select)) != len(args.select)
            or any(not re.fullmatch('[a-f0-9]{32}', token) for token in args.select)):
        raise ReferenceError('invalid_selection')
    try:
        if '?' in args.target:
            raise ValueError
        pin = dict(address=args.ipv6, confirm_owned=dict(target=args.target, address=args.ipv6))
        args.ipv6 = personal_check_ipv6.pin(dict(target=args.target, ipv6_pin=pin))['address']
    except ValueError:
        raise ReferenceError('invalid_target') from None
    if not file_vault.supported():
        raise ReferenceError('vault_unsupported')
    from . import proxybroker_serve as vault_cli, workspace_transfer as transfer
    try:
        data = group_plan._check_folder(transfer._local_path(args.data))
        output = None
        if args.output is not None:
            output = transfer._local_path(args.output)
            if output.suffix.lower() != '.txt' or output.is_relative_to(data) or ':' in output.name:
                raise ReferenceError('invalid_output')
            group_plan._check_folder(output.parent)
            if output.exists():
                raise ReferenceError('output_exists')
        lock = data / group_plan.LOCK
        vault_cli._regular(lock, missing=True)
        vault_cli._regular(data / file_vault.FILENAME)
        with ExitStack() as stack:
            try:
                stack.enter_context(exclusive_lock(lock))
            except RuntimeError:
                raise ReferenceError('gui_or_manager_busy') from None
            desk = stack.enter_context(closing(personal.PersonalDesk(data, file_only=True)))
            vault_cli._unlock(desk, args.passphrase_stdin)
            return _export(desk, args, transfer, output)
    except (group_plan.PlanError, transfer.WorkspaceTransferError) as exc:
        raise ReferenceError(exc.code) from None
    except (vault_cli.ServeError, file_vault.VaultError) as exc:
        raise ReferenceError(str(exc)) from None
    except personal.PersonalError as exc:
        raise ReferenceError(exc.code) from None


def main(argv):
    try:
        report = _run(_parser().parse_args(argv))
    except (ValueError, OSError, sqlite3.Error, RuntimeError, secrets.SecretError, proxytool.WorkbenchError,
            TypeError, KeyError, IndexError, OverflowError) as exc:
        code = str(exc) if isinstance(exc, ReferenceError) else 'unavailable'
        print(json.dumps(dict(error=code)), file=sys.stderr)
        return integrity.EXIT_ERROR
    print(json.dumps(report))
    return integrity.EXIT_INSUFFICIENT if report.get('rows') == [] else integrity.EXIT_CONSISTENT
