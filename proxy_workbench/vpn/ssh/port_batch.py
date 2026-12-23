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

from proxy_workbench.base import paths
from . import port as ssh_port, port_panel as ssh_port_panel, port_saved as ssh_port_saved
from ..wireguard import port as wireguard_port
from .port import _require
from ..exits import VpnError
from ..wireguard.port_runtime import launcher_alive

_TICKET = re.compile(r'sb1\.([0-9]{10})\.([0-9a-f]{32})\.([0-9a-f]{64})')
_REQUEST = 'GET / HTTPS 200'


@dataclass(frozen=True, repr=False)
class _Review:
    selection: tuple
    token: str | None
    pin: dict
    identity_binding: str

    @property
    def binding(self):
        return ssh_port_saved.digest([self.selection, self.pin, self.identity_binding])


@dataclass(frozen=True, repr=False)
class Retry:
    session: str
    selected: tuple
    pins: dict
    previous: dict
    revision: str | None


def _matches(saved, pin):
    return saved is not None and saved == dict(pin, https=saved['https'])


def valid_selection(profiles, deadline):
    return (type(profiles) is list and 2 <= len(profiles) <= 8
            and all(type(name) is str and ssh_port_saved.NAME.fullmatch(name) for name in profiles)
            and len(set(profiles)) == len(profiles) and type(deadline) is int and 1 <= deadline <= 180)


def _read_profiles(profiles, bookmarks, seed, checkpoint, *, connect_attempts=1):
    checking_status = seed is ssh_port._CHECKPOINT_ONLY
    saved = bookmarks.read()
    rows, reviews, bindings = [], [], []
    for name in profiles:
        try:
            _require(name in saved, 'profile_not_saved')
            if checking_status and sys.platform == 'win32':
                from .port_windows import session
                context = session(checkpoint_only=True)
            else:
                context = ssh_port_panel._session()
            with context as windows:
                spec, plan = ssh_port_panel._read(
                    name, windows=windows, review_seed=seed, connect_attempts=connect_attempts)
            pin = ssh_port_saved.binding(spec, plan)
            _require(_matches(saved[name], pin), 'review_changed')
            stamps = [list(stamp) for _, stamp in plan['stamps']]
            if checkpoint:
                bindings.append(plan['checkpoint_binding'])
            reviews.append(_Review((name, stamps, spec.seconds), None if checking_status else plan['review'],
                                   pin, plan['checkpoint_binding']))
            row = {'profile': name}
            if not checking_status:
                row.update(server=spec.server, ssh_port=spec.ssh_port, user=spec.user,
                           allow=spec.allow, seconds=spec.seconds, fingerprint=plan['fingerprint'])
            rows.append(row)
        except (OSError, ValueError, RecursionError) as exc:
            code = exc.code if isinstance(exc, VpnError) else 'invalid_profile'
            rows.append({'profile': name, 'code': code})

    if len(reviews) != len(rows):
        results = [{'profile': row['profile'], 'result': row.get('code', 'not_started')} for row in rows]
        return {'state': 'refused', 'results': results}

    if checking_status:
        return checkpoint.status(_REQUEST, bindings, reviews)
    return rows, reviews, bindings


def review(profiles, deadline, bookmarks, confirm=None, *, checkpoint=None, workers=2, quote=None,
           connect_attempts=1, retry=None):
    """Return a preview/refusal, or private worker records on an exact confirmation."""
    issued, nonce = int(time.time()), secrets.token_hex(16)
    if confirm is not None:
        match = _TICKET.fullmatch(confirm)
        _require(match and 0 <= issued - int(match[1]) < 60, 'review_expired')
        issued, nonce = int(match[1]), match[2]

    if quote is not None:
        from .port_cost import estimate

        cost = estimate(quote, profiles)
        if not cost['complete']:
            return {'state': 'refused', 'code': 'incomplete_quote', 'monthly_cost': cost}

    selection = _read_profiles(profiles, bookmarks, (issued, nonce), checkpoint, connect_attempts=connect_attempts)
    if isinstance(selection, dict):
        return selection
    rows, reviews, bindings = selection
    # Reproduce each private, identity-bound worker ticket using the same issue
    # time and nonce. Only the digest of the ordered batch leaves the CLI.
    scope = ['ssh-batch-v1', _REQUEST, deadline, workers, [(r.selection, r.token, r.pin) for r in reviews]]
    if checkpoint:
        scope.append(checkpoint.inspect(_REQUEST, bindings, reviews, rows))
    if quote is not None:
        scope.append(['monthly_cost', cost])
    if retry:
        # Check the entire original group, including profiles that will
        # receive no traffic. Bind the subset to this exact closed run.
        _require(tuple(profiles) == tuple(retry.pins)
                 and all(r.binding == retry.pins[r.selection[0]] for r in reviews)
                 and (not checkpoint or checkpoint.revision == retry.revision), 'review_changed')
        scope.append(['retry', retry.session, retry.selected])
        rows = [row for row in rows if row['profile'] in retry.selected]
        _require(tuple(row['profile'] for row in rows) == retry.selected
                 and all(row.get('action', 'check') == 'check' for row in rows), 'review_changed')
    digest = ssh_port_saved.digest(scope)
    ticket = f'sb1.{issued}.{nonce}.{digest}'
    if confirm is None:
        preview = {'state': 'preview', 'profiles': rows, 'check_https': _REQUEST, 'deadline': deadline,
                   'concurrency': workers, 'expires_in': 60, 'confirm': ticket}
        if connect_attempts > 1:
            preview['connect_attempts'] = connect_attempts
            preview['max_tcp_attempts'] = connect_attempts * sum(r.get('action', 'check') == 'check' for r in rows)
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
            from .port_desktop_windows import WindowsChild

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
    parser.add_argument('--deadline', type=int, help='Shared time limit in seconds (1–180, default 60)')
    parser.add_argument('--workers', type=int, choices=(1, 2),
                        help='Maximum simultaneous SSH checks (default 2)')
    parser.add_argument('--connect-attempts', type=int, choices=(1, 2, 3), action='append',
                        help='Maximum TCP attempts per profile before SSH authentication (default 1)')
    progress = parser.add_mutually_exclusive_group()
    progress.add_argument('--checkpoint', metavar='NAME', help='Save progress under a new local name')
    progress.add_argument('--resume', metavar='NAME', help='Review again and retry only unfinished checks')
    progress.add_argument('--status', metavar='NAME', help='Read progress offline in the original profile order')
    parser.add_argument('--exact', action='store_true',
                        help='Retain completed failures as well as passes. Repeat on --resume and --status')
    parser.add_argument('--quote', action='append', metavar='FILE',
                        help='Include a local monthly VPS estimate in the review. Repeat the quote on approval.')
    parser.add_argument('--confirm-owner', action='store_true', help='Approve every listed server and HTTPS request')
    parser.add_argument('--confirm', metavar='REVIEW')
    return parser


def run(argv):
    args = _parser().parse_args(argv)
    if args.status is not None:
        _require(not args.confirm_owner and args.confirm is None and args.quote is None
                 and args.workers is None and args.deadline is None and args.connect_attempts is None)
    if args.connect_attempts is not None:
        _require(len(args.connect_attempts) == 1)
    args.connect_attempts = (args.connect_attempts or [1])[0]
    if args.deadline is None:
        args.deadline = 60
    if args.workers is None:
        args.workers = 2
    _require(valid_selection(args.profiles, args.deadline))
    _require(args.confirm_owner == (args.confirm is not None), 'owner_confirmation_required')
    bookmarks = ssh_port_saved.Bookmarks(paths.default_data())
    checkpoint = None
    if args.checkpoint is not None or args.resume is not None or args.status is not None:
        from .port_checkpoint import Checkpoint

        if args.status is not None:
            checkpoint = Checkpoint(bookmarks.path.parent, args.status, True, args.profiles, exact=args.exact)
            report = _read_profiles(args.profiles, bookmarks, ssh_port._CHECKPOINT_ONLY, checkpoint)
            print(json.dumps(report))
            return 0 if report['state'] == 'status' else 2
        name = args.resume if args.resume is not None else args.checkpoint
        checkpoint = Checkpoint(bookmarks.path.parent, name, args.resume is not None, args.profiles, exact=args.exact)
    else:
        _require(not args.exact)
    with checkpoint.exclusive() if checkpoint and args.confirm_owner else nullcontext():
        return _run(args, bookmarks, checkpoint)


def _run(args, bookmarks, checkpoint):
    reviewed = review(args.profiles, args.deadline, bookmarks, args.confirm,
                      checkpoint=checkpoint, workers=args.workers, quote=args.quote,
                      connect_attempts=args.connect_attempts)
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
