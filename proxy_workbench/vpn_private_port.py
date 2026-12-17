"""One loopback-only, authenticated client port for an approved private access."""

from __future__ import annotations

import hmac
import re

from .vpn_exits import VpnError
from .vpn_personal import _selection


def _binding(desk):
    return getattr(getattr(desk, "listener", None), "protected_binding", None)


def public(desk):
    with desk.lock:
        binding = _binding(desk)
        if not binding:
            return {}
        return {"private_port": {"port": desk.listener.port, "binding": binding}}


def interrupt(desk):
    if not _binding(desk):
        return
    with desk.lock:
        if _binding(desk):
            try:
                desk._close_listener()
            finally:
                desk._save_file()


def action(desk, pool, body):
    if body.get("confirm") is not True:
        raise VpnError("confirmation_required")
    if body.get("action") == "private-port-close":
        key = body.get("binding")
        if (
            set(body) != {"action", "confirm", "binding"}
            or type(key) is not str
            or not re.fullmatch("[a-f0-9]{32}", key)
        ):
            raise VpnError("invalid_request")
        with desk.lock:
            if not hmac.compare_digest(_binding(desk) or "", key):
                raise VpnError("preview_expired")
            interrupt(desk)
            return {"closed": True}
    if (
        set(body) != {"action", "confirm", "selection", "confirm_port"}
        or body["confirm_port"] is not True
        or len(_selection(body["selection"])) != 1
    ):
        raise VpnError("invalid_request")
    with desk.lock:
        if desk.running or desk.sync.busy or desk.listener is not None:
            raise VpnError("busy")
        try:
            (row,) = pool.approve(body["selection"], confirm=True)
            exits = tuple(pool.resolve())
            request = {
                "ids": [row["id"]],
                "expected_accesses": [[row["storage"], row["revision"]]],
                "confirm": True,
                "hard_limit": True,
            }
            desk._open_listener(desk._selected(request), request, protected=True)
            try:
                port = desk.listener
                if (
                    port.listen_host != "127.0.0.1"
                    or port.lan
                    or not port.token
                    or not port.protected_binding
                    or port.gateway.allow_local_without_auth
                    or not port.thread.is_alive()
                    or tuple(pool.resolve()) != exits
                ):
                    raise VpnError("preview_expired")
                # Only this response includes the temporary password. Never
                # return the upstream access, nor embed a password in a URL.
                return {
                    "port": port.port,
                    "binding": port.protected_binding,
                    "password": port.token,
                }
            except Exception:
                interrupt(desk)
                raise
        finally:
            pool.revoke()
