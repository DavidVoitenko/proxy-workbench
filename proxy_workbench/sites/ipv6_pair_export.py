"""Preview or export private accesses using saved IPv6 checks. No network checks."""
from __future__ import annotations

from argparse import Namespace
from collections import Counter
from contextlib import ExitStack, closing
from functools import partial
import json
import re
import sqlite3
import sys
import time

from proxy_workbench.base import file_vault
from proxy_workbench.gateway import group_plan
from . import integrity, integrity_pair
from proxy_workbench.proxies.own import (
    desk as personal, check_ipv6 as personal_check_ipv6, history as personal_history,
)
from proxy_workbench.proxies.own import history_family as personal_history_family, profiles as personal_profiles
from proxy_workbench.proxies.checks import engine as proxytool
from . import reference_store
from proxy_workbench.base import secrets
from .ipv6_pair import MAX_ROWS, _denylist
from proxy_workbench.base.maintenance import exclusive_lock
from .reference_store import ReferenceError


_MATCHES = {'both': 'both_ipv6', 'exit': 'exit_ipv6', 'site': 'target_ipv6'}
_TWO_RUNS = {'two_' + mode for mode in _MATCHES} | {'two_dual'}
_EXPORT_ERRORS = (ValueError, OSError, sqlite3.Error, RuntimeError, secrets.SecretError, proxytool.WorkbenchError,
                  TypeError, KeyError, IndexError, OverflowError)


def _parser(*, compare=False):
    mode = 'compare' if compare else 'export'
    description = ('Compare exit families and HTTPS page results from the latest two site checkpoints offline. '
                   'No requests, resume, selection tokens or export.') if compare else __doc__
    parser = reference_store._Parser(prog=f'proxy-workbench ipv6-pair {mode}', description=description,
                                     allow_abbrev=False)
    parser.add_argument('--data', required=True, help='Directory containing the saved checks')
    parser.add_argument('--target', required=True, help='Exact saved HTTPS domain URL without a query')
    parser.add_argument('--ipv6', required=True, help='Public IPv6 address pinned for the site')
    if not compare:
        parser.add_argument('--ipv4', help='Use the last two Desktop dual-family runs in the vault (no echo). '
                                          'Both destinations must have passed twice within the last hour')
        parser.add_argument('--window', choices=('last_24h', 'two_24h', 'last_7d', 'two_7d'),
                            help='Saved profile only (default last_24h)')
        parser.add_argument('--passphrase-stdin', action='store_true', help='Read the vault password from a pipe')
    site = parser.add_argument_group('Saved site and echo runs' if compare else
                                     'Saved site and echo run (first four options required)')
    site.add_argument('--checkpoint', action='append', metavar='NAME', required=compare,
                      help='Read without resuming, within one hour of start')
    site.add_argument('--input', required=compare, help='Original ordered private proxy file')
    site.add_argument('--echo', required=compare, help='Exact HTTPS echo URL used for this run')
    site.add_argument('--echo-ipv6', required=compare, help='Original IPv6 pin for the echo')
    site.add_argument('--previous', action='append', metavar='NAME', required=compare,
                      help='Immediately preceding start. Use --checkpoint for the latest start in this directory.'
                      if compare else 'Also require each selected line to qualify in the preceding checkpoint. '
                                      'Use --checkpoint for the latest start in this data directory.')
    if compare:
        return parser
    site.add_argument('--require', choices=_MATCHES, action='append',
                      help='Require an IPv6 exit, a successful pinned site check or both (default). '
                           'Repeat the same choice when exporting preview tokens.')
    parser.add_argument('--select', nargs='+', action='extend', default=[], metavar='TOKEN',
                        help=f'Choose 1–{MAX_ROWS} tokens from one profile, dual run or checkpoint, in output order')
    parser.add_argument('--output', help='New local .txt file outside the data folder. Provide only with --select')
    parser.add_argument('--confirm-credentials', action='store_true', help='Allow plaintext logins in the new file')
    return parser


def _history_parser():
    parser = reference_store._Parser(
        prog='proxy-workbench ipv6-pair history', allow_abbrev=False,
        description='Review the latest saved IPv6 site and exit observations offline. '
                    'Separate profiles do not establish the same route.')
    parser.add_argument('--data', required=True, help='Directory containing personal.pwv')
    parser.add_argument('--passphrase-stdin', action='store_true', help='Read the vault password from a pipe')
    parser.add_argument('--site-profile', required=True, help='Saved IPv6 HTTPS profile code (8 or 24 hex digits)')
    parser.add_argument('--echo-profile', help='Separate IPv6 HTTPS echo profile code (default: site profile)')
    parser.add_argument('--window', choices=('24h', '7d'), default='24h', help='Maximum observation age (default 24h)')
    parser.add_argument('--require', choices=personal_history_family.HISTORY_FILTERS, default='all',
                        help='Filter file rows. Both requires measurements at most one hour apart.')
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


def _rules(data):
    from proxy_workbench.integrations.proxybroker.serve import _regular
    _regular(data / 'denylist.txt', missing=True)
    return _denylist(data)


def _candidates(desk, args, profiles, *, ids=None):
    rules = _rules(desk.path.parent)
    rows = {}
    for position, item in enumerate(desk._items(access_ids=ids), 1):
        history = item.get('history') or {}
        if (history.get('revision') != item['revision'] or history.get('failure_streak')
                or history.get('quarantined') or not _eligible(item, rules)):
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


def _eligible(item, rules):
    return (item['status'] not in ('expired', 'delete_pending', 'unavailable')
            and not item['over_limit'] and not rules.match(item['proxy']))


def _dual_candidates(desk, fingerprint, *, ids=None):
    rules = _rules(desk.path.parent)
    rows = {}
    for position, item in enumerate(desk._items(access_ids=ids), 1):
        if not _eligible(item, rules):
            continue
        # A vault can contain many independent selections. Avoid constructing
        # a rectangular history of every run against every unrelated access.
        runs = personal_history_family.paired_runs(desk._db, [item], destinations_only=True)['runs']
        for _, latest, prior, actual in personal_history_family.consecutive_dual(desk._db, [item], runs):
            if actual != fingerprint:
                continue
            binding = ['two_dual', desk._file.stamp, item['id'], item['revision'], rules.digest,
                       fingerprint, latest, prior]
            token = reference_store._digest(json.dumps(binding))[:32]
            rows[token] = (item, dict(token=token, file_row=position, auth=item['auth'], run=latest['run'],
                                      started=latest['started'], previous_started=prior['started']))
    desk._file.require_current(desk._file.unlock_id)
    # Earlier rows may have expired while reviewing the rest of a large file.
    now = time.time()
    return {token: pair for token, pair in rows.items()
            if now - personal_history_family._MAX_GAP <= pair[1]['previous_started'] < pair[1]['started'] <= now}


def _export(desk, args, transfer, output):
    dual = args.ipv4 is not None
    if dual:
        # Match the complete Desktop identity including the normalized IPv6 pin.
        fingerprint = reference_store._digest(json.dumps([args.target, args.ipv4, args.ipv6]))
        candidates_for = partial(_dual_candidates, desk, fingerprint)
        summary = dict(require='two_dual')
    else:
        candidates_for = partial(_candidates, desk, args, _profiles(desk, args))
        summary = dict(window=args.window)
    candidates = candidates_for()
    if not args.select:
        return dict(summary, rows=[row for _, row in candidates.values()])
    if not candidates.keys() >= set(args.select):
        raise ReferenceError('selection_changed')
    selected = [candidates[token] for token in args.select]
    if len({(row['run'], row['started']) if dual else row['profile_id'] for _, row in selected}) != 1:
        raise ReferenceError('mixed_runs' if dual else 'mixed_profiles')
    if not args.confirm_credentials and any(item['auth'] for item, _ in selected):
        raise ReferenceError('confirmation_required')
    ids = [item['id'] for item, _ in selected]
    body = dict(ids=ids, expected_accesses=[['file', item['revision']] for item, _ in selected],
                include_credentials=args.confirm_credentials, confirm=args.confirm_credentials)
    if not dual:
        body.update(profile_id=selected[0][1]['profile_id'], profile_exit_family=6, target_family=6,
                    ipv6_window=args.window)
    result = desk.handle('export', body)
    if result['skipped']:
        raise ReferenceError('selection_changed')

    def recheck():
        # The window or local policy can change during credential resolution or fsync.
        current = candidates_for(ids=ids)
        if not current.keys() >= set(args.select):
            raise ReferenceError('selection_changed')

    transfer._publish_file(output, result['content'].encode(), output.parent.lstat(), recheck)
    return dict(summary, exported=len(ids))


def _side_evidence(key, side):
    """Only a confirmed success supplies an observation time and family."""
    if side['result'] == 'missing' or side.get('status') == 'interrupted':
        return None, None, key + '_incomplete'
    if side.get('status') == 'unconfirmed':
        return None, None, key + '_unconfirmed'
    if side['result'] != 'passed' or side.get('status') != 'passed':
        return None, None, key + '_failed'
    if key == 'site':
        return side['checked_at'], side['target_family'], None
    peer = side['exit_family']
    if peer not in (4, 6):
        return side['checked_at'], None, 'exit_unknown'
    return side['checked_at'], peer, 'exit_ipv4' if peer == 4 else None


def _site_evidence(row, matched, require):
    echo_at, exit_family, echo_issue = _side_evidence('echo', row['echo'])
    checked_at, target_family, site_issue = _side_evidence('site', row['ipv6'])
    reasons, warnings = [], []
    if echo_issue:
        (warnings if require == 'site' else reasons).append(echo_issue)
    if site_issue:
        (warnings if require == 'exit' else reasons).append(site_issue)
    reasons.extend(row.get('invalid_times', ()))
    if not reasons and row['line'] not in matched:
        reasons.append('network_unverified')
    if row['inconsistent_times']:
        reasons.append('inconsistent_times')
    return dict(checked_at=checked_at, echo_at=echo_at, target_family=target_family,
                exit_family=exit_family), reasons, warnings


def _site_snapshots(args, paths, transfer):
    from . import ipv6_pair_checkpoint, ipv6_pair_site
    entries = integrity_pair._addresses(transfer._local_path(args.input))
    if len(entries) > MAX_ROWS:
        raise ReferenceError('too_many_accesses')
    targets = [args.target, args.ipv6, args.echo, args.echo_ipv6]
    rules = _rules(paths[0].parent)
    ipv6_pair_site.configs_for(*targets, rules, {entry.endpoint.host for entry in entries})
    snapshots = ipv6_pair_checkpoint.inspect_saved(paths, targets, entries)
    summary = dict(started=snapshots[0].started)
    if len(snapshots) == 2:
        current, previous = snapshots
        summary.update(previous_started=previous.started, retry_at=current.pause_until,
                       previous_retry_at=previous.pause_until)
    return entries, rules, snapshots, summary


def _observation(key, side):
    """Report only fixed labels, even for an unfamiliar saved failure status."""
    _, family, issue = _side_evidence('echo' if key == 'exit' else 'site', side)
    if issue is None or issue == 'exit_ipv4':
        return f'ipv{family}' if key == 'exit' else 'passed'
    if issue == 'exit_unknown':
        return 'family_unknown'
    if side['result'] == 'missing':
        return 'missing'
    status = side.get('status')
    if status in ('interrupted', 'unconfirmed'):
        return status
    if side['result'] == 'site_failure' and status in personal_history.SITE_FAILURES:
        return 'echo_failed' if key == 'exit' else 'failed'
    if side['result'] == 'proxy_failure' and status in personal_history.PROXY_FAILURES:
        return 'proxy_failure'
    return 'inconclusive'


def _change(key, before, after, reasons):
    if reasons:
        return 'not_comparable'
    positive, negative = ('ipv6', 'ipv4') if key == 'exit' else ('passed', 'failed')
    if not {before, after} <= {positive, negative}:
        return 'unknown'
    if before == after:
        return 'stable_' + before
    return 'restored' if after == positive else 'lost'


def _compare_site(args, paths, transfer):
    entries, rules, (current, previous), summary = _site_snapshots(args, paths, transfer)
    rows = []
    counts = dict(exit=Counter(), site=Counter())
    for line, (entry, prior, latest) in enumerate(zip(entries, previous.rows, current.rows, strict=True), 1):
        issues = list(latest['pair_issues'])
        for prefix, saved in (('previous_', prior), ('', latest)):
            issues.extend(prefix + error for error in saved.get('invalid_times', ()))
            if saved['inconsistent_times']:
                issues.append(prefix + 'inconsistent_times')
        if rules.match(entry.endpoint.canonical):
            issues.append('local_denied')
        row = dict(line=line)
        for key, slot in (('exit', 'echo'), ('site', 'ipv6')):
            reasons = issues.copy()
            if slot in prior['unverified_sides']:
                reasons.append('previous_network_unverified')
            if slot in latest['unverified_sides']:
                reasons.append('network_unverified')
            before = _observation(key, prior[slot])
            after = _observation(key, latest[slot])
            change = _change(key, before, after, reasons)
            row[key] = dict(previous=before, current=after, change=change, reasons=reasons)
            counts[key][change] += 1
        rows.append(row)
    return dict(summary, counts=counts, rows=rows)


def _site_candidates(args, paths, transfer):
    entries, rules, snapshots, summary = _site_snapshots(args, paths, transfer)
    current = snapshots[0]
    summary['require'] = args.require
    # Keep existing single-run tokens valid. Never reuse them across requirements or pairs.
    scope = current.revision if args.require == 'both' else f'{current.revision}/{args.require}'
    if len(snapshots) == 2:
        previous = snapshots[1]
        scope = f'two/{args.require}/{current.revision}/{previous.revision}/{rules.digest}'
    candidates = {}
    excluded = []
    for index, entry in enumerate(entries):
        line = index + 1
        reasons, warnings, evidence = [], [], {}
        for run in snapshots:
            prefix = '' if run is current else 'previous_'
            matched = run.matches[_MATCHES[args.require]]
            fields, errors, alerts = _site_evidence(run.rows[index], matched, args.require)
            evidence.update((prefix + key, value) for key, value in fields.items())
            reasons.extend(prefix + error for error in errors)
            warnings.extend(prefix + alert for alert in alerts)
        reasons.extend(current.rows[index].get('pair_issues', ()))
        if rules.match(entry.endpoint.canonical):
            reasons.append('local_denied')
        if reasons:
            excluded.append(dict(line=line, reasons=reasons))
            continue
        token = reference_store._digest(f'ipv6-site-export/{scope}/{line}')[:32]
        candidates[token] = (entry, dict(token=token, line=line, auth=entry.username is not None,
                                         warnings=warnings, **evidence))
    return candidates, dict(summary, rows=[row for _, row in candidates.values()], excluded=excluded)


def _export_site(args, paths, transfer, output):
    candidates, preview = _site_candidates(args, paths, transfer)
    if not args.select:
        return preview
    if not candidates.keys() >= set(args.select):
        raise ReferenceError('selection_changed')
    urls = []
    for token in args.select:
        entry, row = candidates[token]
        if row['auth'] and not args.confirm_credentials:
            raise ReferenceError('confirmation_required')
        urls.append(entry.endpoint.url(entry if row['auth'] else None))

    def recheck():
        current, _ = _site_candidates(args, paths, transfer)
        if not current.keys() >= set(args.select):
            raise ReferenceError('selection_changed')

    transfer._publish_file(output, ('\n'.join(urls) + '\n').encode(), output.parent.lstat(), recheck)
    del preview['rows'], preview['excluded']
    return dict(preview, exported=len(urls))


def desktop_tokens(desk, items, runs):
    """Attach mode-specific choices to the existing private history, without resolving credentials."""
    try:
        rules = _rules(desk.path.parent)
    except (OSError, ValueError):
        # Keep observations readable when the local policy cannot authorize export.
        return
    bindings = [[item['storage'], item['id'], item['revision'], item['proxy'], item['auth']] for item in items]
    scope = reference_store._digest(json.dumps([bindings, rules.digest]))
    revisions = {}
    for run in runs:
        separate = run.get('site_echo')
        # A selective recheck can replace a side in this same run. Re-review
        # the visible snapshot before exporting, even for an untouched row.
        snapshot = [(row['echo' if separate else 'ipv4'], row['ipv6']) for row in run['rows']]
        revision = reference_store._digest(json.dumps([scope, run['run'], run['code'], run['started'], snapshot]))
        revisions[run['run']] = revision
        run['repeated_positions'] = {key: [] for key in _MATCHES.values()} if separate else {'dual': []}
        for item, row in zip(items, run['rows'], strict=True):
            if not _eligible(item, rules):
                continue
            if not separate:
                row['export_tokens'] = {}
                continue
            # A short destination code alone cannot identify a run or an access.
            proof = [revision, row['position']]
            row['export_tokens'] = {
                mode: reference_store._digest(json.dumps([proof, mode]))[:32]
                for mode, key in _MATCHES.items() if row['position'] in run['matching_positions'][key]
            }

    # One independent match for the same requirement in each of the last two runs.
    # Bind both snapshots so that even a successful recheck needs a new preview.
    for index, latest, prior in personal_history_family.consecutive(desk._db, items, runs):
        row = latest['rows'][index]
        position = row['position']
        for mode, key in _MATCHES.items():
            if all(position in run['matching_positions'][key] for run in (latest, prior)):
                latest['repeated_positions'][key].append(position)
                row['previous_started'] = prior['started']
                if mode in row.get('export_tokens', {}):
                    proof = [revisions[latest['run']], revisions[prior['run']], position, 'two_' + mode]
                    row['export_tokens']['two_' + mode] = reference_store._digest(json.dumps(proof))[:32]

    for index, latest, prior, fingerprint in personal_history_family.consecutive_dual(desk._db, items, runs):
        row = latest['rows'][index]
        latest['repeated_positions']['dual'].append(row['position'])
        row['previous_started'] = prior['started']
        if 'export_tokens' in row:
            proof = [revisions[latest['run']], revisions[prior['run']], row['position'], 'two_dual', fingerprint]
            row['export_tokens']['two_dual'] = reference_store._digest(json.dumps(proof))[:32]


def desktop_export(desk, items, body):
    """Release exactly the reviewed rows from one paired run, under the desk lock."""
    mode, tokens = body.get('require'), body.get('select')
    confirm = body.get('confirm_credentials', False)
    if (body.keys() - {'confirm_credentials'} != {'ids', 'expected_accesses', 'run', 'require', 'select'}
            or len(items) > MAX_ROWS or type(mode) is not str
            or mode not in _MATCHES and mode not in _TWO_RUNS
            or type(confirm) is not bool or type(tokens) is not list or not 1 <= len(tokens) <= len(items)
            or any(type(token) is not str for token in tokens) or len(set(tokens)) != len(tokens)):
        raise personal.PersonalError('invalid_selection')

    def selected(current):
        runs = personal_history_family.paired_runs(desk._db, current)['runs']
        separate = mode != 'two_dual'
        run = next((r for r in runs if r['run'] == body['run'] and bool(r.get('site_echo')) == separate), None)
        if not run:
            raise personal.PersonalError('family_export_changed')
        desktop_tokens(desk, current, runs if mode in _TWO_RUNS else [run])
        choices = {row['export_tokens'][mode]: (item, row) for item, row in zip(current, run['rows'], strict=True)
                   if mode in row.get('export_tokens', {})}
        if not choices.keys() >= set(tokens):
            raise personal.PersonalError('family_export_changed')
        chosen = [choices[token][0] for token in tokens]
        if any(item['storage'] == 'file' for item in chosen):
            try:
                desk._file.require_current(desk._file.unlock_id)
            except (OSError, file_vault.VaultError):
                raise personal.PersonalError('vault_changed') from None
        starts = [run['started']]
        if mode in _TWO_RUNS:
            starts.extend(choices[token][1]['previous_started'] for token in tokens)
        now = time.time()
        if not all(0 <= now - started <= personal_history_family._MAX_GAP for started in starts):
            raise personal.PersonalError('family_export_changed')
        return chosen

    chosen = selected(items)
    if any(item['auth'] for item in chosen) and not confirm:
        raise personal.PersonalError('confirmation_required')
    result = desk.export(chosen, dict(include_credentials=confirm, confirm=confirm))
    if result['skipped']:
        raise personal.PersonalError('family_export_changed')
    # Unlocking the keychain can take time. Re-read the selection, route, policy and evidence.
    selected(desk._selected(body))
    result['filename'] = 'my-proxies-ipv4-ipv6.txt' if mode == 'two_dual' else f'my-proxies-ipv6-{mode}.txt'
    return result


def _checkpoint_names(args):
    if args.previous is not None:
        if not args.checkpoint or len(args.previous) != 1 or args.previous == args.checkpoint:
            raise ReferenceError('invalid_arguments')
        args.previous = args.previous[0]
    if args.checkpoint is not None:
        if len(args.checkpoint) != 1:
            raise ReferenceError('invalid_arguments')
        args.checkpoint = args.checkpoint[0]


def _validate_source(args):
    _checkpoint_names(args)
    site_options = (args.input, args.echo, args.echo_ipv6)
    if args.ipv4 is not None and (args.checkpoint is not None or args.window is not None):
        raise ReferenceError('invalid_arguments')
    if args.checkpoint is not None:
        if not all(site_options) or args.window is not None or args.passphrase_stdin or len(args.require or []) > 1:
            raise ReferenceError('invalid_arguments')
        args.require = args.require[0] if args.require else 'both'
        return
    if args.require is not None or any(value is not None for value in site_options):
        raise ReferenceError('invalid_arguments')
    try:
        if args.ipv4 is None:
            args.window = args.window or 'last_24h'
        else:
            args.ipv4 = personal_check_ipv6.public_address(args.ipv4, 4)
        if '?' in args.target:
            raise ValueError
        pin = dict(address=args.ipv6, confirm_owned=dict(target=args.target, address=args.ipv6))
        args.ipv6 = personal_check_ipv6.pin(dict(target=args.target, ipv6_pin=pin))['address']
    except ValueError:
        raise ReferenceError('invalid_target') from None
    if not file_vault.supported():
        raise ReferenceError('vault_unsupported')


def _run(args, *, password=None, history=False, compare=False):
    if history:
        for code in (args.site_profile, args.echo_profile):
            if code is not None and not re.fullmatch('[a-f0-9]{8}(?:[a-f0-9]{16})?', code):
                raise ReferenceError('invalid_arguments')
        if not file_vault.supported():
            raise ReferenceError('vault_unsupported')
    elif compare:
        _checkpoint_names(args)
    else:
        if (bool(args.select) != (args.output is not None) or args.confirm_credentials and not args.select
                or len(args.select) > MAX_ROWS or len(set(args.select)) != len(args.select)
                or any(not re.fullmatch('[a-f0-9]{32}', token) for token in args.select)):
            raise ReferenceError('invalid_selection')
        _validate_source(args)
    from proxy_workbench.integrations.proxybroker import serve as vault_cli
    from proxy_workbench.workspace import transfer
    try:
        data = group_plan._check_folder(transfer._local_path(args.data))
        output = None
        if not history and not compare and args.output is not None:
            output = transfer._local_path(args.output)
            if output.suffix.lower() != '.txt' or output.is_relative_to(data) or ':' in output.name:
                raise ReferenceError('invalid_output')
            group_plan._check_folder(output.parent)
            if output.exists():
                raise ReferenceError('output_exists')
        if not history and args.checkpoint is not None:
            from . import ipv6_pair_checkpoint
            with ipv6_pair_checkpoint.locked_export(data, args.checkpoint, args.previous, existing=compare) as paths:
                if compare:
                    return _compare_site(args, paths, transfer)
                return _export_site(args, paths, transfer, output)
        lock = data / group_plan.LOCK
        vault_cli._regular(lock, missing=True)
        vault_cli._regular(data / file_vault.FILENAME)
        with ExitStack() as stack:
            try:
                stack.enter_context(exclusive_lock(lock))
            except RuntimeError:
                raise ReferenceError('gui_or_manager_busy') from None
            desk = stack.enter_context(closing(personal.PersonalDesk(data, file_only=True)))
            if password is None:
                vault_cli._unlock(desk, args.passphrase_stdin)
            else:
                desk.handle('vault-unlock', dict(password=password))
            if history:
                report = personal_history_family.site_exit_report(
                    desk._db, desk._items(), args.site_profile, args.echo_profile, args.window, args.require)
                desk._file.require_current(desk._file.unlock_id)
                return report
            return _export(desk, args, transfer, output)
    except (group_plan.PlanError, transfer.WorkspaceTransferError) as exc:
        raise ReferenceError(exc.code) from None
    except (vault_cli.ServeError, file_vault.VaultError) as exc:
        raise ReferenceError(str(exc)) from None
    except personal.PersonalError as exc:
        raise ReferenceError(exc.code) from None


def export_dual(data, *, password: str, target: str, ipv4: str, ipv6: str,
                select=(), output=None, confirm_credentials: bool = False) -> dict:
    """Preview saved dual destinations or write reviewed tokens to a new private text file.

    The return value contains no proxy URLs or credentials. Failures raise ReferenceError.
    """
    if (any(type(value) is not str for value in (password, target, ipv4, ipv6))
            or type(confirm_credentials) is not bool or type(select) not in (tuple, list)
            or any(type(token) is not str for token in select)):
        raise ReferenceError('invalid_arguments')
    args = Namespace(data=data, target=target, ipv4=ipv4, ipv6=ipv6, select=list(select), output=output,
                     confirm_credentials=confirm_credentials, checkpoint=None, previous=None,
                     input=None, echo=None, echo_ipv6=None, window=None, require=None)
    try:
        return _run(args, password=password)
    except ReferenceError:
        raise
    except _EXPORT_ERRORS:
        raise ReferenceError('unavailable') from None


def main(argv, *, history=False, compare=False):
    try:
        parser = _history_parser() if history else _parser(compare=compare)
        report = _run(parser.parse_args(argv), history=history, compare=compare)
    except _EXPORT_ERRORS as exc:
        code = str(exc) if isinstance(exc, ReferenceError) else 'unavailable'
        print(json.dumps(dict(error=code)), file=sys.stderr)
        return integrity.EXIT_ERROR
    print(json.dumps(report))
    if compare:
        changes = report['counts']['exit'].keys() | report['counts']['site'].keys()
        if changes & {'unknown', 'not_comparable'}:
            return integrity.EXIT_INSUFFICIENT
        if changes & {'lost', 'restored'}:
            return integrity.EXIT_DIFFERENCE
    return integrity.EXIT_INSUFFICIENT if report.get('rows') == [] else integrity.EXIT_CONSISTENT
