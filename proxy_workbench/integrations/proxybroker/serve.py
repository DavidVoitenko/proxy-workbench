"""One explicitly selected personal listener for the lifetime of a CLI job."""
from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
from datetime import date
import getpass
import json
import os
import re
import signal
import sqlite3
import stat
import threading
import time
from types import SimpleNamespace
import warnings

from proxy_workbench.base import admission as core, local_files as corporate_bundle, file_vault
from proxy_workbench.gateway import group_plan
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.network import system_proxy, system_proxy_gateway
from proxy_workbench.base.maintenance import exclusive_lock
from proxy_workbench.workspace.transfer import WorkspaceTransferError, _read_passphrase


class ServeError(ValueError):
    """Only fixed local error codes may cross the command boundary."""


def _validate(args):
    if (args.verify_ssl or args.post) and (args.list_accounts or args.udp_target or args.pac or args.dns_profile):
        raise ServeError('invalid_arguments')
    if args.host != '127.0.0.1':
        raise ServeError('invalid_arguments')
    if args.backlog is not None or args.prefer_connect or args.max_tries is not None or args.limits is not None:
        if (args.list_accounts or args.udp_target or args.pac or args.preview_pac
                or args.backlog is not None and not 1 <= args.backlog <= 100):
            raise ServeError('invalid_arguments')
    if args.timeout is not None or args.max_conn is not None:
        if (args.list_accounts or args.udp_target or args.preview_pac
                or args.timeout is not None and not 1 <= args.timeout <= 8
                or args.max_conn is not None and not 1 <= args.max_conn <= 24):
            raise ServeError('invalid_arguments')
    if (args.pac or args.confirm_sha256 or args.approved_proxy or args.confirm_owned_host
            or args.preview_pac or args.confirm_direct_host):
        hosts = args.confirm_owned_host or ()
        if (args.list_accounts or args.udp_target or args.confirm_udp or args.dns_profile or args.ca_file
                or args.confirm_dns or args.confirm_credentials
                or any(len(values or ()) != 1 for values in (args.pac, args.confirm_sha256, args.approved_proxy))
                or not 1 <= len(hosts) <= 64 or len(set(hosts)) != len(hosts)):
            raise ServeError('invalid_arguments')
    if args.udp_target or args.confirm_udp:
        if args.list_accounts or args.dns_profile or len(args.udp_target or ()) != 1:
            raise ServeError('invalid_arguments')
        if not args.confirm_udp:
            raise ServeError('udp_confirmation_required')
    if args.dns_profile or args.ca_file or args.confirm_dns or args.confirm_credentials:
        if (args.list_accounts or len(args.dns_profile or ()) != 1
                or len(args.ca_file or ()) != 1):
            raise ServeError('invalid_arguments')
        if not args.confirm_dns:
            raise ServeError('dns_confirmation_required')
    if args.list_accounts:
        if args.revision is not None or args.confirm_owner or args.port:
            raise ServeError('invalid_arguments')
    elif (not args.confirm_owner or not re.fullmatch('acc_[a-f0-9]{24}', args.account or '')
          or args.revision is None or args.revision < 1):
        raise ServeError('confirmation_required')
    if not 1 <= args.seconds <= 900 or (args.port != 0 and not 1024 <= args.port <= 65535):
        raise ServeError('invalid_arguments')


def _regular(path, *, missing=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if missing:
            return
        raise ServeError('vault_missing') from None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or os.name != 'nt' and (info.st_uid != os.geteuid() or info.st_mode & 0o022)):
        raise ServeError('unsafe_storage')


def _unlock(desk, piped):
    try:
        if piped:
            password = _read_passphrase(confirm=False, use_stdin=True)
        else:
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                password = getpass.getpass('Workbench file vault passphrase: ')
    except (WorkspaceTransferError, getpass.GetPassWarning, EOFError, OSError):
        raise ServeError('vault_password') from None
    desk.handle('vault-unlock', dict(password=password))


def _fresh(item):
    stamp = item['checked_at']
    history = item.get('history') or {}
    return (item['storage'] == 'file' and item['auth'] and item['status'] == 'passed'
            and not item['over_limit'] and type(stamp) in (float, int)
            and (not item.get('expires') or item['expires'] >= date.today().isoformat())
            and 0 <= time.time() - stamp < core.DEFAULT_MAX_AGE_SECONDS
            and not history.get('quarantined') and history.get('last_ok') == stamp
            and history.get('revision') == item['revision'])


def _upstream_dns(desk, args, item):
    from proxy_workbench.network.dns import gateway as dns_gateway, lab as dns_lab
    endpoint = personal.parse_entry(item['proxy']).endpoint
    store = desk._store(item['storage'])
    access = desk._access(store, item)
    with store.resolve(access.id, access_revision=item['revision']) as resolved:
        entry = personal.Entry(endpoint, resolved.username, resolved.password)
        try:
            return dns_gateway.bind(entry, args.dns_profile[0], args.ca_file[0],
                                    confirm_credentials=args.confirm_credentials)
        except dns_lab.LabInputError as exc:
            raise ServeError(exc.code) from None


def _serve(desk, args, stop, ready=None):
    # The outer AppImage runtime can exit without forwarding SIGTERM to
    # the frozen Python process. Follow the same ownership chain as WireGuard.
    from proxy_workbench.vpn.wireguard.port_runtime import launcher_alive
    alive = launcher_alive()
    request = dict(ids=[args.account], expected_accesses=[['file', args.revision]], confirm=True)
    with desk.lock:
        item, = desk._selected(request)
        if not _fresh(item):
            raise ServeError('check_first')
        if not args.matches(item) or args.prefer_connect and not item['proxy'].startswith(('http://', 'https://')):
            raise ServeError('account_filter_mismatch')
        if args.verify_ssl or args.post:
            from proxy_workbench.proxies.own import post as personal_post, tls as personal_tls

            def permitted():
                if args.post:
                    return personal_post.matches(desk, item, args.max_resp_time[0] if args.max_resp_time else None)
                return personal_tls.matches(desk, item)

            if not permitted():
                raise ServeError('account_filter_mismatch')
        if args.logger:
            args.logger.debug('serve: selected one checked personal account')
        if args.limits is not None:
            request['broker_limits'] = dict(min_req_proxy=args.limits.min_req_proxy,
                                             max_error_rate=args.limits.max_error_rate,
                                             max_resp_time=args.limits.max_resp_time,
                                             max_tries=args.limits.max_tries)
            if args.limits.http_allowed_codes:
                request['broker_limits']['http_allowed_codes'] = sorted(args.limits.http_allowed_codes)
        if args.backlog is not None:
            request['backlog'] = args.backlog
        if args.prefer_connect:
            request['prefer_connect'] = True
        vault = desk._file
        unlock = vault.unlock_id
        vault.require_current(unlock)
        if stop.is_set() or not alive():
            return
        guard = None
        if args.pac:
            from proxy_workbench.network.corporate import pac as corporate_pac, pac_gateway as corporate_pac_gateway
            from proxy_workbench.proxies.checks import engine as proxytool
            try:
                guard = corporate_pac_gateway.PACGrant(args, item, vault, stop)
            except corporate_pac.CorporatePACError as exc:
                raise ServeError(exc.code) from None
            rules = proxytool.load_local_denylist(desk.path.parent)
            if (rules.error or rules.invalid or rules.match(guard.proxy)
                    or any(rules.match(f'https://{host}:443') for host in guard.direct)):
                raise ServeError('blocked')
            guard.bind_rules(desk.path.parent, rules)
            if args.preview_pac:
                print(json.dumps(dict(applied=False, pac_sha256=guard.digest, upstream_pinned=True,
                                      transport='connect', port=443, rows=guard.rows)))
                return
        upstream_dns = _upstream_dns(desk, args, item) if args.dns_profile else None
        udp = None
        if args.udp_target:
            from proxy_workbench.proxies.own.udp import Approval
            try:
                udp = Approval(desk, item, args.udp_target[0], stop)
            except ValueError:
                raise ServeError('udp_unavailable') from None
        if args.review:
            args.review.confirm(item, vault, args)
            args.review.require_current()
            vault.require_current(unlock)
            if not _fresh(item):
                raise ServeError('check_first')
        try:
            desk._open_listener([item], request, port=args.port, upstream_dns=upstream_dns,
                                udp_associate=udp, pac_guard=guard,
                                client_timeout=args.timeout, client_limit=args.max_conn)
        except OSError:
            raise ServeError('listener_unavailable') from None
    try:
        # Use the same identity, policy, budget and live-loop checks as the
        # Python lease. Never attach to a replacement on a recycled port.
        # An occupied final slot is healthy when monitoring our own capped
        # port. Keep every other readiness check, including the vault guard.
        binding = system_proxy_gateway._Selection(SimpleNamespace(personal=desk), True,
                                                 require_free_slot=args.max_conn is None)
        if (args.limits is not None and args.limits != desk.listener.broker_limits
                or args.max_tries is not None and binding._service.attempts != 1):
            raise ServeError('gateway_unavailable')
        if udp is not None:
            binding.probe(binding.port)
            try:
                udp.measure(desk.listener.gateway, args.seconds)
            except ValueError:
                raise ServeError('udp_unavailable') from None
        deadline = guard.deadline if guard else time.monotonic() + args.seconds
        wall = guard.wall if guard else time.time() + args.seconds
        announced = False
        while not stop.is_set() and alive():
            vault.require_current(unlock)
            if args.limits is not None and binding._service._broker_quality.stopped:
                raise ServeError('quality_limit')
            try:
                binding.probe(binding.port)
            except system_proxy.ProxyError:
                if guard and guard.changed:
                    raise ServeError('pac_changed') from None
                if guard and (guard.time_remaining() <= 0 or stop.is_set()):
                    break
                raise
            if args.verify_ssl or args.post:
                with system_proxy_gateway._locked(desk.lock):
                    if not permitted():
                        raise ServeError('account_filter_mismatch')
            if args.review:
                args.review.require_current()
                if not _fresh(item):
                    raise ServeError('check_first')
            remaining = min(deadline - time.monotonic(), wall - time.time())
            if remaining <= 0 or stop.is_set() or not alive():
                break
            if udp is not None:
                try:
                    udp.recheck()
                except ValueError:
                    raise ServeError('udp_unavailable') from None
            if not announced:
                if guard:
                    # Even a client guessing the fixed port must wait for the full readiness probe.
                    service = desk.listener.gateway
                    if (service._grant_guard is not guard or service.pool.route_policy is not guard
                            or service.endpoint.canonical != guard.proxy or guard.revoked):
                        raise ServeError('gateway_unavailable')
                    guard.active = True
                if ready is not None:
                    ready.set_result(binding.port)
                else:
                    scheme = 'socks5' if udp is not None else 'http'
                    address = f'{scheme}://127.0.0.1:{binding.port}'
                    print(json.dumps(dict(address=address, seconds=args.seconds)) if args.json else address, flush=True)
                if args.logger:
                    args.logger.info('serve: loopback listener ready')
                announced = True
            stop.wait(min(1.0, remaining))
    finally:
        # The CLI owns this desk exclusively. Settle the durable reservation
        # before releasing the desktop lock, including on an interrupted lease.
        stop.set()
        desk.handle('disconnect', {})
        if args.logger:
            args.logger.info('serve: loopback listener stopped')


@contextmanager
def _file_desk(directory, piped):
    """Keep both CLI readers on the same local-only vault and folder lock."""
    try:
        data = group_plan._check_folder(corporate_bundle.local_path(directory))
        lock = data / group_plan.LOCK
        _regular(lock, missing=True)
        _regular(data / file_vault.FILENAME)
        with ExitStack() as stack:
            try:
                stack.enter_context(exclusive_lock(lock))
            except RuntimeError:
                raise ServeError('gui_or_manager_busy') from None
            desk = stack.enter_context(closing(personal.PersonalDesk(data, file_only=True)))
            _unlock(desk, piped)
            yield desk
    except ServeError:
        raise
    except personal.PersonalError as exc:
        known = ('check_selection_changed', 'invalid_selection', 'vault_unauthorized', 'vault_unsupported',
                 'vault_password', 'vault_changed', 'check_first', 'blocked', 'budget_exhausted', 'check_cooldown')
        raise ServeError(exc.code if exc.code in known else 'gateway_unavailable') from None
    except (OSError, ValueError, RuntimeError, sqlite3.Error, file_vault.VaultError,
            system_proxy.ProxyError):
        raise ServeError('gateway_unavailable') from None


def _serve_script(desk, args, stop):
    """Keep normal TCP monitoring independent of the trusted script's event loop."""
    from . import queue as broker

    ready = Future()

    def monitor():
        try:
            _serve(desk, args, stop, ready)
        finally:
            if not ready.done():
                ready.set_result(None)

    with ThreadPoolExecutor(max_workers=1) as pool:
        listener = pool.submit(monitor)
        try:
            port = ready.result()
            if port is None or stop.is_set():
                raise ServeError('gateway_unavailable')
            scope = broker.local_proxybroker(app=SimpleNamespace(personal=desk), port=port,
                                             confirm_owner=True, verify_ssl=args.verify_ssl)
            arguments = [str(port) if arg == '{port}' else arg for arg in args.script_args]
            try:
                broker._execute_script(scope, args.review.program.co_filename, arguments, review=args.review)
            except SystemExit as exc:
                if exc.code not in (0, None):
                    raise ServeError('script_failed') from None
            except broker.BrokerError as exc:
                raise ServeError(str(exc)) from None
            except ServeError:
                raise
            except Exception:  # Never copy a script traceback or private arguments to the CLI.
                raise ServeError('script_failed') from None
            args.review.require_current()
            if stop.is_set():
                raise ServeError('listener_stopped')
        except KeyboardInterrupt:
            raise ServeError('interrupted') from None
        finally:
            stop.set()
            # Preserve the listener's own failure even if its loss also
            # interrupted a script lease. Always finish settling the account.
            listener.result()


def run(args):
    _validate(args)
    with _file_desk(args.data, args.passphrase_stdin) as desk, ExitStack() as stack:
        if args.list_accounts:
            rows = [dict(id=row['id'], revision=row['revision'], endpoint=row['proxy'],
                         fresh=_fresh(row)) for row in desk._items()]
            print(json.dumps(rows, allow_nan=False))
        else:
            stop = threading.Event()
            if threading.current_thread() is threading.main_thread():
                for number in (signal.SIGINT, signal.SIGTERM):
                    handler = signal.default_int_handler if args.script else lambda *_: stop.set()
                    previous = signal.signal(number, handler)
                    stack.callback(signal.signal, number, previous)
            if args.script:
                _serve_script(desk, args, stop)
            else:
                _serve(desk, args, stop)
    return 0
