"""One loopback-only, authenticated client port for an approved private access."""

from __future__ import annotations

import hmac
import re

from .vpn_exits import VpnError
from .vpn_personal import _selection


def _binding(desk):
    return getattr(getattr(desk, "listener", None), "protected_binding", None)


def _replace_binding(desk):
    return getattr(getattr(desk, "listener", None), "replace_binding", None)


def public(desk):
    with desk.lock:
        binding = _binding(desk)
        if not binding:
            replace = _replace_binding(desk)
            return {"replace_port": replace} if replace else {}
        return {"private_port": {"port": desk.listener.port, "binding": binding}}


def _close_locked(desk):
    try:
        desk._close_listener()
    finally:
        desk._save_file()


def interrupt(desk):
    if not _binding(desk):
        return
    with desk.lock:
        if _binding(desk):
            _close_locked(desk)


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
            _close_locked(desk)
            return {"closed": True}
    replace = body.get("replace_port")
    if (
        set(body) - {"replace_port"} != {"action", "confirm", "selection", "confirm_port"}
        or ("replace_port" in body and (
            type(replace) is not str or not re.fullmatch("[a-f0-9]{32}", replace)
        ))
        or body["confirm_port"] is not True
        or len(_selection(body["selection"])) != 1
    ):
        raise VpnError("invalid_request")
    with desk.lock:
        if desk.running or desk.sync.busy:
            raise VpnError("busy")
        if replace:
            if not hmac.compare_digest(_replace_binding(desk) or "", replace):
                raise VpnError("preview_expired")
        elif desk.listener is not None:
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
            if replace:
                # Validate before disconnecting. Settle existing usage first,
                # then re-read the budget. Never restore an unauthenticated
                # listener implicitly, even on a failed replacement.
                if not desk._selected(request)[0]["auth"]:
                    raise VpnError("check_first")
                _close_locked(desk)
                if tuple(pool.resolve()) != exits:
                    raise VpnError("preview_expired")
            try:
                desk._open_listener(desk._selected(request), request, protected=True)
                port = desk.listener
                if (
                    port.listen_host != "127.0.0.1"
                    or port.lan
                    or [s.getsockname() for s in port.server.sockets] != [("127.0.0.1", port.port)]
                    or not port.token
                    or port.gateway.token != port.token
                    or port._udp_associate is not None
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
                # The desk lock excludes competing opens. Even a failed
                # protection check (including a missing binding) must retire
                # the new listener before returning an error.
                if desk.listener is not None:
                    _close_locked(desk)
                raise
        finally:
            pool.revoke()
