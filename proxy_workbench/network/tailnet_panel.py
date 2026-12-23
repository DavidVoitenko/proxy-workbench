"""Owner Desktop controls for personal Tailscale exits on Linux."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import os
import secrets
import sys
import threading

from . import tailnet_exit as exits
from proxy_workbench.vpn.host_vpn_panel import _local
from .tailnet_local import LocalClient, node_id
from proxy_workbench.vpn.exits import VpnError


@dataclass(frozen=True, repr=False)
class _Review:
    gateway: object
    operation: str
    node: str
    binding: str
    receipt: tuple | None
    confirmation: str
    expires: int


def _receipt(directory):
    try:
        info = os.stat(exits._RECORD, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return None
    return info.st_dev, info.st_ino, info.st_ctime_ns


def _request(app, payload, gateway, review):
    action = payload.get('action')
    if action == 'list' and set(payload) == {'action'}:
        result = exits._read(LocalClient(), 'panel')
        with app.mutex:
            if _local(app) is not gateway:
                raise VpnError('state_changed')
        return dict(ok=True, **result)

    operation = payload.get('operation')
    fields = {'action', 'operation', 'node'}
    if action == 'apply':
        fields.update(('confirm', 'confirmation'))
    if action not in ('preview', 'apply') or operation not in ('select', 'clear') or set(payload) != fields:
        raise VpnError('invalid_request')
    key = node_id(payload['node'])
    clear = operation == 'clear'
    if action == 'apply':
        token = payload['confirmation']
        if (payload['confirm'] is not True or type(token) is not str or not token.isascii()
                or review is None or review.gateway is not gateway or review.operation != operation
                or review.node != key or not secrets.compare_digest(review.confirmation, token)
                or exits._now() >= review.expires):
            raise VpnError('review_required')

    client = LocalClient()
    with exits._runtime(create=True) as directory:
        _, snapshot, node, binding = exits._target(client, directory, key, clear=clear)
        revision = _receipt(directory)
        if action == 'preview':
            with app.mutex:
                if _local(app) is not gateway:
                    raise VpnError('state_changed')
                ttl = exits._REVIEW_SECONDS
                token = secrets.token_urlsafe(32)
                app._tailnet_review = _Review(gateway, operation, key, binding, revision, token,
                                              exits._now() + ttl * 10**9)
            return dict(ok=True, operation=operation, node=exits._public(node),
                        confirmation=token, expires_in=ttl)

        @contextmanager
        def guard():
            with app.mutex:
                if (_local(app) is not gateway or binding != review.binding
                        or revision != review.receipt or exits._now() >= review.expires):
                    raise VpnError('review_required')
                yield

        result = exits._change(client, directory, snapshot, node, binding, clear=clear, guard=guard())
        return dict(ok=True, operation=operation, **result)


def handler(app, payload) -> dict:
    try:
        if sys.platform != 'linux':
            raise VpnError('disabled')
        if type(payload) is not dict:
            raise VpnError('invalid_request')
        with app.mutex:
            try:
                gateway = _local(app)
            except VpnError:
                app._tailnet_review = None
                raise
            if not hasattr(app, '_host_vpn_lock'):
                app._host_vpn_lock = threading.Lock()
            lock = app._host_vpn_lock
            if not lock.acquire(blocking=False):
                raise VpnError('busy')
            review = getattr(app, '_tailnet_review', None)
            app._tailnet_review = None
        try:
            return _request(app, payload, gateway, review)
        finally:
            lock.release()
    except VpnError as exc:
        if exc.code in exits._ERRORS or exc.code in ('invalid_request', 'disabled', 'lan_enabled'):
            return dict(ok=False, code=exc.code)
    except Exception:
        pass  # Never expose daemon responses, local paths or exception text.
    return dict(ok=False, code='outcome_unknown')
