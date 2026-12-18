"""Prepare two reviewed local listeners together. Only the owner runs probes."""
from __future__ import annotations

from contextlib import contextmanager, ExitStack, nullcontext
import subprocess
import sys

from .vpn_exits import VpnError


def _revalidate(runtime, child, port, *, idle):
    # A prepared listener can sit idle through several service checks. Prove
    # ownership again before using the password. Windows does this in poll().
    if child.poll() is not None:
        raise VpnError('core_stopped')
    if idle and sys.platform != 'win32':
        try:
            owns = runtime._owns(child.pid, port)
        except (OSError, subprocess.SubprocessError):
            raise VpnError('listener_unverified') from None
        if not owns or child.poll() is not None:
            raise VpnError('listener_unverified')


@contextmanager
def prepare_listeners(runtime, pin, core, selected, open_one, stopped):
    """Refill a slot only after its previous listener closed successfully."""
    from concurrent.futures import ThreadPoolExecutor

    # POSIX gives each listener its own directory. Windows uses the folder
    # containing the executable, so the second job needs its own pinned copy.
    second = runtime.verified_core(*pin) if sys.platform == 'win32' else nullcontext(core)
    with (second as other, ExitStack() as first_slot, ExitStack() as second_slot,
          ThreadPoolExecutor(max_workers=2, thread_name_prefix='node-prepare') as workers):
        slots = (first_slot, second_slot)
        pending = None

        def prepare(position):
            if stopped():
                raise VpnError('interrupted')
            listener = open_one(other if position % 2 else core, selected[position][1])
            return slots[position % 2].enter_context(listener)

        @contextmanager
        def take(position):
            nonlocal pending
            ready, pending = pending, None
            if ready is None:
                ready = workers.submit(prepare, position)
            if position + 1 < len(selected) and (not ready.done() or ready.exception() is None):
                pending = workers.submit(prepare, position + 1)
            # A startup still in progress supplies its own fresh ownership
            # proof as part of the handoff. Renew it if the listener waited.
            idle = position > 0 and ready.done()
            child, port, password = ready.result()
            with slots[position % 2].pop_all():
                _revalidate(runtime, child, port, idle=idle)
                yield child, port, password

        try:
            yield take
        finally:
            # A refusal, stop or error can leave the spare unused. Wait for
            # startup before closing it. Never mask a refusal with an unused
            # startup error, or lose an unconfirmed cleanup during startup.
            if pending is not None and not pending.cancel():
                error = pending.exception()
                if isinstance(error, VpnError) and error.code == 'cleanup_unconfirmed':
                    raise error
