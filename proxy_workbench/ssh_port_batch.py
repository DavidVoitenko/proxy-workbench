"""Review and check HTTPS GET / once for each selected My SSH servers bookmark."""

from __future__ import annotations

import json
import re
import secrets
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass

from . import paths, ssh_port, ssh_port_panel, ssh_port_saved, wireguard_port
from .ssh_port import _require
from .vpn_exits import VpnError
from .wireguard_port_runtime import launcher_alive

_TICKET = re.compile(r'sb1\.([0-9]{10})\.([0-9a-f]{32})\.([0-9a-f]{64})')
_REQUEST = 'GET / HTTPS 200'


@dataclass(frozen=True, repr=False)
class _Review:
    selection: tuple
    token: str
    pin: dict


def _matches(saved, pin):
    return saved is not None and saved == dict(pin, https=saved['https'])


def valid_selection(profiles, deadline):
    return (type(profiles) is list and 2 <= len(profiles) <= 8
            and all(type(name) is str and ssh_port_saved.NAME.fullmatch(name) for name in profiles)
            and len(set(profiles)) == len(profiles) and type(deadline) is int and 1 <= deadline <= 180)


def review(profiles, deadline, bookmarks, confirm=None, *, checkpoint=None, workers=2, quote=None):
    """Return a preview/refusal, or private worker records on an exact confirmation."""
    issued, nonce = int(time.time()), secrets.token_hex(16)
    if confirm is not None:
        match = _TICKET.fullmatch(confirm)
        _require(match and 0 <= issued - int(match[1]) < 60, 'review_expired')
        issued, nonce = int(match[1]), match[2]

    if quote is not None:
        from .ssh_port_cost import estimate

        cost = estimate(quote, profiles)
        if not cost['complete']:
            return {'state': 'refused', 'code': 'incomplete_quote', 'monthly_cost': cost}

    saved = bookmarks.read()
    rows, reviews, bindings = [], [], []
    for name in profiles:
        try:
            _require(name in saved, 'profile_not_saved')
            with ssh_port_panel._session() as windows:
                spec, plan = ssh_port_panel._read(name, windows=windows, review_seed=(issued, nonce))
            pin = ssh_port_saved.binding(spec, plan)
            _require(_matches(saved[name], pin), 'review_changed')
            stamps = [list(stamp) for _, stamp in plan['stamps']]
            if checkpoint:
                bindings.append(plan['checkpoint_binding'])
            reviews.append(_Review((name, stamps, spec.seconds), plan['review'], pin))
            rows.append({'profile': name, 'server': spec.server, 'ssh_port': spec.ssh_port, 'user': spec.user,
                         'allow': spec.allow, 'seconds': spec.seconds, 'fingerprint': plan['fingerprint']})
        except (OSError, ValueError, RecursionError) as exc:
            code = exc.code if isinstance(exc, VpnError) else 'invalid_profile'
            rows.append({'profile': name, 'code': code})

    if len(reviews) != len(rows):
        results = [{'profile': row['profile'], 'result': row.get('code', 'not_started')} for row in rows]
        return {'state': 'refused', 'results': results}

    # Reproduce each private, identity-bound worker ticket using the same issue
    # time and nonce. Only the digest of the ordered batch leaves the CLI.
    scope = ['ssh-batch-v1', _REQUEST, deadline, workers, [(r.selection, r.token, r.pin) for r in reviews]]
    if checkpoint:
        scope.append(checkpoint.inspect(_REQUEST, bindings, reviews, rows))
    if quote is not None:
        scope.append(['monthly_cost', cost])
    digest = ssh_port_saved.digest(scope)
    ticket = f'sb1.{issued}.{nonce}.{digest}'
    if confirm is None:
        preview = {'state': 'preview', 'profiles': rows, 'check_https': _REQUEST, 'deadline': deadline,
                   'concurrency': workers, 'expires_in': 60, 'confirm': ticket}
        if checkpoint:
            preview[checkpoint.mode] = checkpoint.name
            if checkpoint.exact:
                preview['exact'] = True
        if quote is not None:
            preview['monthly_cost'] = cost
        return preview
    _require(secrets.compare_digest(ticket, confirm), 'review_changed')
    _require(0 <= time.time() - issued < 60, 'review_expired')
    return reviews


def _measure(review, bookmarks, guard):
    name = review.selection[0]
    child = None
    result = {'profile': name, 'result': 'ssh_unavailable'}
    try:
        guard()
        _require(_matches(bookmarks.read().get(name), review.pin), 'review_changed')
        guard()
        if sys.platform == 'win32':
            from .ssh_port_desktop_windows import WindowsChild

            child = WindowsChild()
        else:
            child = ssh_port_panel._Child()
        # The pool thread consumes the validated events itself. No additional
        # monitor can race this reader, or retain an open port after a verdict.
        child.launch(review, secrets.token_urlsafe(24), guard, monitor=False)
        guard()
        child.check()
        for row in child.events:
            guard()
            if row is not None:
                raise VpnError('ssh_closed')
            if child.https['result'] != 'checking':
                result.update(child.https)
                break
    except VpnError as exc:
        result['result'] = exc.code
    except (ValueError, EOFError, OSError, RuntimeError, subprocess.SubprocessError):
        pass  # Never include worker diagnostics or user paths in results.
    finally:
        if child is not None:
            try:
                clean = child.close()
            except (OSError, subprocess.SubprocessError):
                clean = False
            if not clean:
                result['cause'] = result['result']
                result['result'] = 'cleanup_unconfirmed'
    return result


def measure_all(reviews, bookmarks, seconds, check_owner, report=None, *, workers=2):
    end, wall = time.monotonic() + seconds, time.time() + seconds

    def guard():
        check_owner()
        _require(time.monotonic() < end and time.time() < wall, 'deadline')

    def check(review):
        row = _measure(review, bookmarks, guard)
        if report:
            report(row)
        return row

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(check, reviews))


def _parser():
    parser = ssh_port._Parser(prog='proxy-workbench ssh-port check-saved', description=__doc__, allow_abbrev=False)
    parser.add_argument('profiles', nargs='+', metavar='PROFILE', help='2–8 distinct saved names')
    parser.add_argument('--deadline', type=int, default=60, help='Shared time limit in seconds (1–180, default 60)')
    parser.add_argument('--workers', type=int, choices=(1, 2), default=2,
                        help='Maximum simultaneous SSH checks (default 2)')
    progress = parser.add_mutually_exclusive_group()
    progress.add_argument('--checkpoint', metavar='NAME', help='Save progress under a new local name')
    progress.add_argument('--resume', metavar='NAME', help='Review again and retry only unfinished checks')
    parser.add_argument('--exact', action='store_true',
                        help='With --checkpoint or --resume, retain completed failures as well as passes')
    parser.add_argument('--quote', action='append', metavar='FILE',
                        help='Include a local monthly VPS estimate in the review. Repeat the quote on approval.')
    parser.add_argument('--confirm-owner', action='store_true', help='Approve every listed server and HTTPS request')
    parser.add_argument('--confirm', metavar='REVIEW')
    return parser


def run(argv):
    args = _parser().parse_args(argv)
    _require(valid_selection(args.profiles, args.deadline))
    _require(args.confirm_owner == (args.confirm is not None), 'owner_confirmation_required')
    bookmarks = ssh_port_saved.Bookmarks(paths.default_data())
    checkpoint = None
    if args.checkpoint is not None or args.resume is not None:
        from .ssh_port_checkpoint import Checkpoint

        name = args.resume if args.resume is not None else args.checkpoint
        checkpoint = Checkpoint(bookmarks.path.parent, name, args.resume is not None, args.profiles, exact=args.exact)
    else:
        _require(not args.exact)
    with checkpoint.exclusive() if checkpoint and args.confirm_owner else nullcontext():
        return _run(args, bookmarks, checkpoint)


def _run(args, bookmarks, checkpoint):
    reviewed = review(args.profiles, args.deadline, bookmarks, args.confirm,
                      checkpoint=checkpoint, workers=args.workers, quote=args.quote)
    if isinstance(reviewed, dict):
        print(json.dumps(reviewed))
        return 0 if reviewed['state'] == 'preview' else 2
    alive = launcher_alive()

    def check_owner():
        _require(not stop and alive(), 'cancelled')

    def measure(pending, guard, report=None):
        return measure_all(pending, bookmarks, args.deadline, guard, report, workers=args.workers)

    with wireguard_port._signals() as stop:
        if checkpoint:
            summary = checkpoint.execute(reviewed, measure, check_owner)
        else:
            results = measure(reviewed, check_owner)
            ok = all(row['result'] == 'passed' for row in results)
            summary = {'state': 'finished', 'ok': ok, 'results': results}
    print(json.dumps(summary))
    return 0 if summary['ok'] else 1
