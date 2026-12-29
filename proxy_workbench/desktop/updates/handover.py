"""Desktop coordination between old and new processes for seamless VPN updates."""
from __future__ import annotations

from contextlib import suppress
import os
from pathlib import Path
import threading
import time

from proxy_workbench.delivery import handover as delivery_handover
from proxy_workbench.delivery.handover import HandoverError
from proxy_workbench.unblock.connection import handover as connection_handover
from proxy_workbench.unblock.connection.runtime import Session


class HandoverCoordinator:
    """Runs inside the old process during SelfUpdate.finish() to pass a live core."""

    def __init__(self, data, lease, *, timeout: float = delivery_handover.DEFAULT_TIMEOUT):
        self.data = Path(data)
        self.lease = lease
        self.timeout = float(timeout)
        self.server = delivery_handover.HandoverServer()
        self._stop = threading.Event()
        self._done = threading.Event()
        self._thread: threading.Thread | None = None
        self._result: dict | None = None
        self._closed = False
        self._lock = threading.Lock()

    def publish(self, update_token: str = '', *, ttl: float = delivery_handover.DEFAULT_TTL) -> Path:
        self.lease.set_update_token(update_token)
        return self.server.publish(
            self.data,
            core_pid=self.lease.core_pid,
            core_started=self.lease.core_started,
            update_token=update_token,
            ttl=ttl,
        )

    def start_waiting(self, *, expected_pid: int | None = None, peer_check=None,
                      timeout: float | None = None) -> None:
        self._stop_waiter()
        self._stop = threading.Event()
        self._done = threading.Event()
        self._result = None
        wait_for = self.timeout if timeout is None else float(timeout)
        stop = self._stop
        done = self._done

        def run():
            try:
                outcome = self.server.serve_once(
                    self.lease.offer,
                    timeout=wait_for,
                    expected_pid=expected_pid,
                    peer_check=peer_check,
                    stop_event=stop,
                )
            except Exception:
                outcome = dict(accepted=False, code='handover_aborted', peer_pid=None)
            with self._lock:
                self._result = outcome
            done.set()

        self._thread = threading.Thread(target=run, name='update-handover', daemon=True)
        self._thread.start()

    @property
    def last_result(self) -> dict | None:
        with self._lock:
            return dict(self._result) if self._result is not None else None

    @property
    def rejected(self) -> bool:
        with self._lock:
            return self._done.is_set() and (self._result or {}).get('accepted') is not True

    def wait_accepted(self, timeout: float | None = None) -> bool:
        if self.lease.committed:
            return True
        limit = self.timeout if timeout is None else float(timeout)
        if not self._done.wait(limit):
            self._stop.set()
            self._stop_waiter()
            return False
        result = self.last_result or {}
        if result.get('accepted') is True:
            self.lease.commit()
            self.server.close(self.data)
            return True
        return False

    def reset_for_rollback(self, *, update_token: str = 'rollback',
                           ttl: float = delivery_handover.DEFAULT_TTL,
                           timeout: float | None = None) -> Path:
        """Rotate the ticket and wait for the restored old process while keeping the core alive."""
        self._stop_waiter()
        path = self.publish(update_token, ttl=ttl)
        self.start_waiting(timeout=timeout)
        return path

    def _stop_waiter(self) -> None:
        thread, self._thread = self._thread, None
        if thread is not None:
            self._stop.set()
            thread.join(timeout=2.0)

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self._stop_waiter()
        with suppress(Exception):
            self.server.close(self.data)
        if not self.lease.committed:
            self.lease.abort()


class PendingAdoption:
    """Adopted session held by the new (or rolled-back) process until startup is confirmed."""

    def __init__(self, received, session, adoption):
        self._received = received
        self.session = session
        self.adoption = adoption
        self._finished = False

    @property
    def core_pid(self) -> int:
        return self.adoption.core.pid

    def attach_to_service(self, service) -> None:
        """Install the live adopted session onto `service.connection` before `service.open()`."""
        from proxy_workbench.unblock.service.connection import _extras

        connection = service.connection
        options = self.adoption.options
        connection.settings = service.options(dict(
            port=self.adoption.port, strategy=options.strategy, weak_link=options.weak_link,
            game_mode=options.game_mode, two_paths=options.two_paths, site_countries=options.site_countries,
            chain=list(options.chain), pairs=list(options.pairs), device=options.tun,
        ))
        connection.extras = _extras(options)
        connection.session, connection.adopted = self.session, True
        self.session.rule = service.promise
        self.session._on_event = service._session_event
        connection.holding = False
        connection._used = frozenset(node.key for node in connection.live_main())
        if options.game_mode:
            locked = next((node for node in self.adoption.live if node.key == self.session._game_locked), None)
            if locked is not None:
                service.game._last_server = (locked.key[:16], locked.name)
            service.game.tick()
        service.wake()

    def confirm(self) -> None:
        if self._finished:
            return
        self._finished = True
        self._received.accept()

    def reject(self, code: str = 'startup_aborted') -> None:
        if self._finished:
            return
        self._finished = True
        # Detach the core before stopping the local session wrapper so the sender keeps it alive.
        with suppress(Exception):
            if self.session._core is not None:
                self.session._handed_over = True
                self.session._core.detach()
            self.session.stop()
        self._received._keepalive_taken = False
        with suppress(Exception):
            self._received.reject(code)


def prepare_receive(data, *, version: str = '', update_token: str | None = None,
                    require_keepalive: bool = True, require_closes: bool = False,
                    timing=None, verify_process=None, verify_ports=None,
                    peer_check=None, timeout: float = delivery_handover.DEFAULT_TIMEOUT) -> PendingAdoption | None:
    """Open, verify and adopt a live core if a handover ticket exists in `data`."""
    if not os.path.lexists(Path(data) / delivery_handover.TICKET_NAME):
        return None
    received = None
    try:
        received = delivery_handover.open_handover(
            data,
            version=version,
            update_token=update_token,
            timeout=timeout,
            peer_check=peer_check,
        )
        adoption = connection_handover.verify_and_adopt_core(
            received.offer,
            received.keepalive_fd,
            require_keepalive=require_keepalive,
            require_closes=require_closes,
            verify_process=verify_process,
            verify_ports=verify_ports,
        )
        received.take_keepalive()
        session = Session(
            data,
            port=adoption.port,
            password=adoption.password,
            kill_switch=adoption.kill_switch,
            timing=timing,
            transferable=True,
        )
        try:
            session.adopt(adoption)
        except BaseException:
            # Make sure sender keeps core alive if local session adopt fails.
            adoption.core.detach()
            received._keepalive_taken = False
            raise
        return PendingAdoption(received, session, adoption)
    except HandoverError as exc:
        if received is not None:
            received.reject(exc.code)
        return None
    except Exception:
        if received is not None:
            received.reject('handover_aborted')
        return None


def attach_panel(host, pending: PendingAdoption):
    """Create the UnblockPanel with the adopted session attached before `service.open()`."""
    from proxy_workbench.unblock.service.service import Panel as UnblockPanel

    panel = UnblockPanel(host)
    if panel.service is not None:
        pending.attach_to_service(panel.service)
    return panel
