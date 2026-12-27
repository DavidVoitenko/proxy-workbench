"""Immediate wake and network-change recovery without dropping protection or speeding up polling."""
from __future__ import annotations

import threading
import time

from .controller import Result, expected_status
from ..nodes.model import UnblockError


def _has_route(options):
    return bool(getattr(options, 'chain', ()) or tuple(
        ident for pair in getattr(options, 'pairs', ()) for ident in pair.split(':')))


class Wake:
    """The part of `runtime.Session` that resets backoff pauses and checks the current server first."""

    def _reset_wake_state(self):
        self._last_good = None

    def _reset_pauses(self):
        self._scans = 0
        self._failed = 0
        self._mute = 0
        self._crashes = 0
        self._next = 0.0
        self._vain = float('-inf')
        self._vains = 0
        self._hinted = float('-inf')
        self._away = 0.0
        self._home_at = 0.0
        self._warm_at = 0.0
        self._country_probe_at = 0.0
        self._hurry = False

    def _wait_restart(self, pause):
        """Wait out a core restart pause, unless stopped or woken by a network/wake signal."""
        deadline = time.monotonic() + pause
        while not self._stop.is_set() and not self._signal:
            left = deadline - time.monotonic()
            if left <= 0:
                break
            self._kick.wait(left)
            self._kick.clear()
        if self._stop.is_set():
            return True
        if self._signal:
            self._crashes = 0
        return False

    def _probe_node(self, core, name, node):
        try:
            timeout = self._probe_timeout(self._dns_deadline)
            delay = core.controller.delay(name, self._url, timeout, expected_status(self._url))
            return delay, None
        except UnblockError as exc:
            if exc.code == 'controller_unavailable':
                raise
            return None, 'timeout' if exc.code == 'timeout' else 'unknown'

    def _on_signal(self, core, reason):
        self._slow = None
        self._reset_pauses()
        self._forget_site_exits(core)
        self._event({'wake': 'woke', 'network': 'network_changed'}.get(reason, 'online'))
        # Old connections belong to the old network and would only hang.
        core.controller.close_all()
        core.controller.flush_dns()
        self._renew_dns(core)
        # Re-check the rule synchronously: the event above may have invalidated exit proofs.
        if self.rule is not None and self._obey(core):
            self._sweep_now = True
            return None
        if (self._state == 'on' and getattr(self._loaded, 'country_exits', ())
                and not getattr(self._loaded, 'game_mode', False) and not getattr(self._loaded, 'site_pins', None)):
            self._seek = not self._answers(core)
            self._sweep_now = False
            return self._sweep()
        return self._recover_after_signal(core)

    def _recover_after_signal(self, core):
        epoch, reloads = self._epoch, self._reloads
        if (not self._named or self._direct_names or self._split
                or getattr(self._loaded, 'site_paths', ())):
            self._sweep_now = False
            return self._sweep()
        chosen = next((item for item in self._live if item.key == self._chosen), None)
        locked = (next((item for item in self._live if item.key == self._game_locked), None)
                  if getattr(self._options, 'game_mode', False) and self._game_locked else None)
        if chosen is not None and chosen.name in self._named:
            preferred = chosen.name
        elif locked is not None and locked.name in self._named:
            preferred = locked.name
        elif self._current in self._named:
            preferred = self._current
        elif self._last_good in self._named:
            preferred = self._last_good
        else:
            self._sweep_now = False
            return self._sweep()

        node = self._named[preferred]
        sealed = self._sealed_keys()
        others = {} if (self._manual() or locked is not None) else self._others(preferred)
        keep = preferred if self._state == 'on' else None
        extra_keys = self._site_probe_keys()
        tested_keys = {node.key}

        # Step A: probe the current (or last working) server first.
        delay, code = self._probe_node(core, preferred, node)
        if self._stop.is_set() or epoch != self._epoch or core is not self._core or self._waiting_dns():
            self._sweep_now = True
            return None
        first_row = Result(node, delay, code)
        self._remember([first_row])
        if first_row.ok:
            if self._state == 'on' and self._current == preferred and self.permitted(node, self._options):
                with self._op:
                    if not self._stop.is_set() and epoch == self._epoch and self._core is core:
                        self._passed(core, delay)
                        self._scans = 0
                        self._seek = False
                        self._sweep_now = False
                        if extra_keys - tested_keys:
                            self._country_probe_at = 0.0
                            self._kick.set()
                        if reloads == self._reloads:
                            self._first.set()
                return None
            has_permitted_spare = any(self.permitted(other, self._options) for other in others.values())
            # Independent selectors stay closed until their own measurements arrive.
            ready = bool(extra_keys) and self.permitted(node, self._options)
            self._choose([first_row], epoch, complete=ready or not others or not has_permitted_spare, keep=keep)
            if ((self._state == 'on' and self._current == preferred and self.permitted(node, self._options))
                    or not others or not has_permitted_spare):
                self._seek = False
                self._sweep_now = False
                if extra_keys - tested_keys:
                    self._country_probe_at = 0.0
                    self._kick.set()
                with self._op:
                    if reloads == self._reloads:
                        self._first.set()
                return None

        # Step B: current failed (or is not permitted while spares are); probe spares in priority order.
        self._seek = True
        rows = [first_row]
        if others:
            early_stop = threading.Event()

            def found(row):
                rows.append(row)
                tested_keys.add(row.node.key)
                self._remember([row])
                if row.ok and (self._state != 'on' or self._seek):
                    self._choose(rows, epoch)
                if row.ok and (sealed or (self._state == 'on' and self._current is not None)):
                    early_stop.set()

            self._test(
                core, others, found,
                lambda: self._stop.is_set() or epoch != self._epoch or early_stop.is_set(),
                parallel=1 if sealed else 64, deadline=self._dns_deadline,
            )
        self._choose(rows, epoch, complete=True, keep=None)
        if self._stop.is_set() or epoch != self._epoch:
            self._sweep_now = True
            return None
        self._seek = False
        self._sweep_now = False
        if extra_keys - tested_keys:
            self._country_probe_at = 0.0
            self._kick.set()
        if self._state != 'on' and len(self._pool) > len(self._live) and not _has_route(self._options):
            self._refill()
        with self._op:
            if reloads == self._reloads:
                self._first.set()
        return None
