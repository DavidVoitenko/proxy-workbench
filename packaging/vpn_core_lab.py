"""Opt-in macOS acceptance test of the pinned external core. Synthetic data only."""
import argparse
from contextlib import ExitStack
import hashlib
from http.client import HTTPException
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.policy import policy as vpn_policy
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network


# Restrict the external process itself, in addition to the Python test guard.
# Outbound traffic is denied except for specific ephemeral loopback ports
# in the opt-in delivery and pool-watch modes.
PROFILE = """(version 1)
(allow default)
(deny network*)
(allow network-bind (local ip "localhost:*"))
(allow network-inbound (local ip "localhost:*"))
(deny file-write*)
(allow file-write* (subpath (param "LAB")) (literal "/dev/null"))
"""


def owns(process, peer):
    """Match both ends of this connection, not just a listener on the port."""
    if process.poll() is not None:
        return False
    result = subprocess.run(['/usr/sbin/lsof', '-nP', '-a', '-p', str(process.pid),
                             '-iTCP', '-sTCP:ESTABLISHED', '-Fn'], env={'LC_ALL':'C'},
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=2)
    match = f'n127.0.0.1:{peer.remote_port}->127.0.0.1:{peer.local_port}'.encode()
    return result.returncode == 0 and process.poll() is None and match in result.stdout.splitlines()


def exercise_approved_pool(controller, data):
    """Run a real provider reload from a private, disposable desk. No upstream network."""
    from contextlib import closing
    from proxy_workbench.proxies.own import desk as personal, history as personal_history
    from proxy_workbench.vpn.personal import MAX_AGE, PersonalPool
    from proxy_workbench.vpn.pool_update import PoolStopRequired, refresh

    with closing(personal.PersonalDesk(data, system_vault_factory=lambda: None)) as desk:
        ticket = desk.handle('preview', dict(text='\n'.join(
            f'http://user:fixture@local-{n}.invalid:8123' for n in range(3))))['ticket']
        items = desk.handle('import', dict(ticket=ticket, storage='session'))['items']
        clock = time.time()
        pool = PersonalPool(desk, clock=lambda: clock)
        db = desk._db['session']
        with desk.lock, db:
            for item, age in zip(items, (120, 60, 0), strict=True):
                at = clock - age
                if not personal_history.record(db, item['id'], item['revision'], 'https://service.invalid/ready',
                                               'passed', 10, at):
                    raise VpnError('fixture_not_recorded')
                db.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=10 WHERE id=?",
                           (at, item['id']))
        pool.approve([{k: item[k] for k in ('id', 'revision', 'storage')} for item in items[:2]], confirm=True)
        expected = [entry.id for entry in pool.resolve()]
        refresh(pool, controller)
        if sorted(controller.provider_ids()) != sorted(expected):
            raise VpnError('unexpected_initial_membership')
        clock += MAX_AGE - 90
        refresh(pool, controller)
        if list(controller.provider_ids()) != expected[1:]:
            raise VpnError('unexpected_final_membership')
        clock += 60
        try:
            refresh(pool, controller)
        except PoolStopRequired:
            # The caller immediately terminates the child. Never approve the
            # third entry to keep the process alive after the last grant expires.
            return dict(approved_counts=[2, 1], stop_on_expiry=True)
        raise VpnError('expiry_not_enforced')


def _wait_mixed(child, port, deadline):
    """The controller can be ready before the separate HTTP/SOCKS listener."""
    from proxy_workbench.vpn.macos.app_routes import _owns

    while child.poll() is None:
        if time.monotonic() >= deadline:
            raise VpnError('listener_unverified')
        try:
            if _owns(child.pid, port) and child.poll() is None:
                return
        except (OSError, subprocess.SubprocessError):
            raise VpnError('listener_unverified') from None
        time.sleep(.04)
    raise VpnError('core_exited')


def _stop(child):
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=4)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=2)


def run(archive, *, relay_test=False, pool_watch=False, pool_failure=False):
    from proxy_workbench.vpn.controller import Controller, ControllerError, UpdateStatus
    from vpn_relay_fixture import local_relays

    supervised = pool_watch or pool_failure
    if (supervised and relay_test) or (pool_watch and pool_failure):
        raise VpnError('incompatible_modes')
    if sys.platform != 'darwin' or not Path('/usr/bin/sandbox-exec').exists():
        raise VpnError('sandbox_unavailable')
    with (tempfile.TemporaryDirectory(prefix='pwb-vpn-lab-') as name,
          offline_network() as problems, local_relays(relay_test or supervised) as relays,
          ExitStack() as stack):
        directory = Path(name).resolve()
        if stat.S_IMODE(directory.stat().st_mode) != 0o700:
            raise VpnError('private_directory_required')
        data = directory / 'data'
        vpn_distribution.install(data, archive=archive)
        binary, pin, version = vpn_distribution.resolve_pinned(data)
        restrictions = PROFILE + (relays.sandbox_additions() if relays else '')
        external = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p', restrictions, str(binary)]
        process_options = dict(cwd=directory, env={'HOME':name, 'TMPDIR':name, 'XDG_CONFIG_HOME':name},
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, umask=0o077)

        def verify():
            if hashlib.sha256(binary.read_bytes()).hexdigest() != pin:
                raise VpnError('binary_mismatch')

        def validate(payload):
            verify()
            reply = subprocess.run([*external, '-t', '-d', name, '-f', '-'],
                                   input=payload, timeout=15, **process_options)
            if reply.returncode:
                raise VpnError('preflight_failed')

        schemes = ('http','https','socks5','socks5h')
        with vpn_core.reserve_ports() as bindings:
            exits = []
            for scheme in schemes:
                entry = parse_exit(f'{scheme}://demo:testonly@{scheme}.invalid:8123', source=Source.OWNER_APPROVED)
                exits.append(entry)
                validate(vpn_core.render_config([entry], bindings).to_bytes())
                validate(vpn_devices.render_clash([entry], include_credentials=True, confirm=True).to_bytes())
            # Only compile a synthetic, expiring policy. Outbound connections
            # are denied by the OS sandbox even for the permitted destination.
            owned = parse_exit('https://demo:testonly@93.184.214.1:8443', source=Source.OWNER_APPROVED)
            policy = vpn_policy.Policy(dict(schema=1, app='ci-build', exit_ids=[owned.id],
                                            rules=[dict(match='93.184.216.34', action='allow')]))
            now = time.time()
            check = vpn_policy.ExitCheck(owned, 1, policy.id, 'passed', now-1, now+120, profile_id='a'*24)
            sample = vpn_policy.render_lab_config(policy, bindings, app='ci-build', exit=owned,
                                                  revision=1, profile_id='a'*24, check=check)
            validate(sample.to_bytes())
            if supervised:
                from vpn_pool_watch_fixture import approved
                watch = stack.enter_context(approved(data, relays))
                exits = watch.exits
            elif relays:
                exits = relays.exits
            starting = exits if supervised else exits[:1]
            initial, provider = vpn_core.render_supervised(starting, bindings)
            config = json.loads(initial.to_bytes())
            if config['allow-lan'] or config['tun']['enable'] or config['dns']['enable']:
                raise VpnError('unsafe_fixture')
            with vpn_core._new_file(directory/'approved.json') as dest:
                dest.write(provider.to_bytes())
            payload = initial.to_bytes()
            validate(payload)
        verify()
        child = subprocess.Popen([*external, '-d', name, '-f', '-'], stdin=subprocess.PIPE, **process_options)
        try:
            child.stdin.write(payload)
            child.stdin.close()
            controller = Controller(bindings, directory, lambda peer: owns(child, peer), expected_version=version)
            deadline = time.monotonic()+8
            while True:
                if child.poll() is not None:
                    raise VpnError('core_exited')
                try:
                    controller.verify()
                    break
                except ControllerError as exc:
                    if exc.code != 'unavailable' or time.monotonic() >= deadline:
                        raise
                    time.sleep(.04)
            if relays:
                _wait_mixed(child, bindings.mixed_port, deadline)
            if controller.provider_ids() != tuple(entry.id for entry in starting):
                raise VpnError('unexpected_initial_membership')
            if supervised:
                exercise = watch.failure if pool_failure else watch.exercise
                delivery = exercise(controller, bindings, lambda peer: owns(child, peer), lambda: _stop(child))
                if problems or child.poll() is None:
                    raise VpnError('pool_validation_failed')
                return dict(ok=True, version=version, provider_before=2, provider_after=1,
                            same_process=True, tun=False, child_stopped=True, **delivery)
            delivery = {}
            if relays:
                delivery = relays.exercise(controller, bindings, lambda peer: owns(child,peer))
            elif controller.replace(exits[1:]) != UpdateStatus.APPLIED:
                raise VpnError('refresh_failed')
            if (child.poll() is not None or
                    sorted(controller.provider_ids()) != sorted(e.id for e in exits[1:])):
                raise VpnError('unexpected_final_membership')
            counters = controller.counters()
            if problems or (not relays and (counters.connections or counters.upload_total or counters.download_total)):
                raise VpnError('unexpected_traffic')
            if not relays:
                delivery.update(exercise_approved_pool(controller, data))
                if problems or child.poll() is not None:
                    raise VpnError('pool_validation_failed')
        finally:
            _stop(child)
        return dict(ok=True, version=version, schemas=list(schemes), policy_validated=True,
                    device_profiles_checked=len(schemes), provider_before=1,
                    provider_after=len(exits)-1, same_process=True, tun=False, child_stopped=True, **delivery)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--pool-failure', action='store_true',
                       help='Observe one local TCP refusal and deliver a new request to the surviving fixture.')
    modes.add_argument('--pool-watch', action='store_true',
                       help='Observe automatic expiry using only non-forwarding loopback fixtures.')
    modes.add_argument('--relay-test', action='store_true', help='Allow only three non-forwarding loopback fixtures.')
    args = parser.parse_args(argv)
    try:
        result = run(args.archive, relay_test=args.relay_test, pool_watch=args.pool_watch,
                     pool_failure=args.pool_failure)
    except VpnError as exc:
        result = dict(ok=False,code=exc.code)
    except (OSError, ValueError, HTTPException, subprocess.SubprocessError):
        result = dict(ok=False,code='lab_failed')
    print(json.dumps(result,sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
