"""One trusted child on a short-lived, authenticated group listener."""
from __future__ import annotations

from contextlib import closing, nullcontext
import os
import shutil
import subprocess

from . import allowlist_from_usage_group as usage, server as gateway, group_plan, group_ports, launch_local
from proxy_workbench.desktop import host as desktop
from .group_plan import PlanError
from proxy_workbench.base.traffic_budget import TrafficBudget


def _program(argv):
    name = argv[0]
    if (not name or name.startswith(('-', '//', '\\\\')) or '://' in name
            or any(launch_local.CREDENTIAL.search(arg) for arg in argv)
            or any(arg in ('-u', '-U', '--user') and ':' in value and not os.path.isabs(value)
                   for arg, value in zip(argv, argv[1:]))):
        raise PlanError('invalid_program')
    executable = shutil.which(name)
    if (not executable or executable.startswith(('//', '\\\\'))
            or os.name == 'nt' and executable.lower().endswith(('.bat', '.cmd'))):
        raise PlanError('invalid_program')
    return [executable, *argv[1:]]


def _environment(password, port):
    # The password is scoped to this listener. Never put it in argv, the
    # parent environment, the desktop configuration or our audit records.
    env = {key: os.environ[key] for key in launch_local.KEEP if key in os.environ and key.upper() != 'NO_PROXY'}
    url = f'http://ci:{password}@{group_ports.HOST}:{port}'
    env.update(HTTP_PROXY=url, HTTPS_PROXY=url)
    if os.name != 'nt':
        env.update(http_proxy=url, https_proxy=url)
    return env


def _client(program, env, timeout):
    try:
        result = subprocess.run(program, env=env, shell=False, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124
    except (OSError, ValueError):
        raise PlanError('launch_failed') from None
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


def _audit(layout, event, **fields):
    entry = desktop.journal(layout, usage._EVENT + event, **fields)
    if entry not in desktop.read_journal(layout):
        raise PlanError('journal_failed')


def _job(layout, manager, group, policy, args, program, undo):
    key, port = group['id'], group['port']
    # Use the normal group pool, including all its publication and denylist
    # checks. Only the pool copy sees this narrower set of exact names.
    pool = manager._pool(dict(group, route_policy=policy))
    if not pool.refresh():
        raise PlanError('empty_group')
    persisted = manager._budget(group)
    budget = persisted or TrafficBudget(args.max_bytes)
    budget.pin_session_limit(args.max_bytes)
    manager._checkpoint(key, persisted, reserved=True)
    listener = None
    status = None
    try:
        password = gateway.new_gateway_token()
        if not password:
            raise PlanError('gateway_unavailable')
        env = _environment(password, port)
        context = nullcontext((None, None))
        if args.strict_linux:
            from .allowlist_from_usage_linux import isolated
            context = isolated(program, port, env)
        with context as (sock, start):
            background, options = gateway.Background, {}
            if (args.strict_linux or args.public_dns or args.connection_timeout is not None
                    or args.max_connection_bytes is not None):
                from .allowlist_from_usage_limits import JobGateway
                background = JobGateway
                options['connection_bytes'] = args.max_connection_bytes or args.max_bytes
                options['public_dns'] = args.public_dns
            if args.strict_linux:
                if sock is None:
                    raise PlanError('isolation_unavailable')
                options['sock'] = sock
            timeout = args.connection_timeout or args.timeout
            listener = background(layout.data, host=group_ports.HOST, port=port, lan=False, token=password,
                                  pool_factory=lambda *a, **kw: pool, traffic_budget=budget,
                                  max_session=timeout, response_timeout=min(15, timeout), **options)
            if (listener.lan or listener.listen_host != group_ports.HOST or listener.port != port
                    or listener.token != password or not listener.thread.is_alive()
                    or not listener.server.is_serving() or listener.gateway.pool is not pool):
                raise PlanError('listener_changed')
            _audit(layout, 'start', group=key, selected=len(policy['rules']), max_bytes=args.max_bytes,
                   timeout=args.timeout, public_dns=args.public_dns, connection_timeout=args.connection_timeout,
                   max_connection_bytes=args.max_connection_bytes, **({'strict_linux': True} if args.strict_linux else {}))
            manager._check_config()
            status = start(args.timeout) if args.strict_linux else _client(program, env, args.timeout)
            return status
    finally:
        if listener is not None:
            listener.close()
            if listener.thread.is_alive():
                # Keep the reservation if settlement is unsafe.
                raise PlanError('stop_failed')
        manager._checkpoint(key, persisted, reserved=False)
        manager._check_config()
        fields = {}
        if undo and persisted is not None:
            # Preserve only a receipt that was valid before our own locked
            # checkpoints. An outside write still invalidates the entire undo.
            name, original = undo
            after, groups, held = group_plan._read_config(layout.data)
            manager._check_config()
            if groups != manager._groups or held != manager._held:
                raise PlanError('config_changed')
            fields.update(backup=name, receipt=usage._receipt(layout.data, key, after, manager._config_stamp, original))
        _audit(layout, 'run', group=key, exit_code=status, used_bytes=budget.session_snapshot()['used_bytes'], **fields)


def run_job(layout, args, group, policy, raw, stamp):
    program = _program(args.program)
    undo = None
    if group['limit_bytes'] is not None:
        try:
            undo = usage._undo_source(layout, args.group, raw, stamp)
        except PlanError as exc:
            if exc.code not in ('rollback_unavailable', 'stale_rollback'):
                raise
    try:
        with closing(group_ports.GroupPorts(layout.data)) as manager:
            group_plan._require_stamp(manager.path, stamp)
            if manager._damaged or manager._groups.get(args.group) != group:
                raise PlanError('config_changed')
            return _job(layout, manager, group, policy, args, program, undo)
    except group_ports.GroupPortError as exc:
        raise PlanError(exc.code) from None
    except (OSError, RuntimeError):
        raise PlanError('gateway_unavailable') from None
