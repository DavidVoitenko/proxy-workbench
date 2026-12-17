"""A short-lived, explicitly approved UDP listener owned by the personal desk."""
from __future__ import annotations

import threading
import time
from types import SimpleNamespace

from . import personal, system_proxy_gateway
from .personal_udp import Approval
from .proxybroker_serve import _fresh


def _finish(desk, approval):
    approval.stop()
    with desk.lock:
        # A concurrent disconnect can already have settled this reservation
        # and started another listener, even for the same account and port.
        if getattr(desk.listener, '_udp_associate', None) is approval:
            try:
                desk._close_listener()
            finally:
                desk._save_file()


def _watch(desk, approval, binding, stop):
    try:
        while not stop.wait(min(1, max(0, approval._deadline - time.monotonic()))):
            if not approval.live():
                break
            binding.probe(binding.port)
            approval.recheck()
    except Exception:
        # A lost policy, vault, budget or listener always ends the lease.
        pass
    finally:
        _finish(desk, approval)


def start(desk, body):
    if (set(body) != {'ids', 'expected_accesses', 'confirm', 'confirm_udp', 'udp_target', 'seconds'}
            or type(body['ids']) is not list or len(body['ids']) != 1
            or type(body['seconds']) is not int or not 1 <= body['seconds'] <= 900
            or type(body['udp_target']) is not str or len(body['udp_target']) > 21):
        raise personal.PersonalError('invalid_request')
    if body['confirm'] is not True or body['confirm_udp'] is not True:
        raise personal.PersonalError('confirmation_required')

    stop = threading.Event()
    approval = None
    try:
        with desk.lock:
            if desk.closed or desk.running or desk.sync.busy or desk.listener is not None:
                raise personal.PersonalError('busy')
            item, = desk._selected(body)
            if not _fresh(item):
                raise personal.PersonalError('check_first')
            approval = Approval(desk, item, body['udp_target'], stop)
            if not approval.permits_delivery():
                raise personal.PersonalError('udp_unavailable')
            desk._open_listener([item], body, udp_associate=approval)
            listener = desk.listener
            binding = system_proxy_gateway._Selection(SimpleNamespace(personal=desk), True)

        # The listener loop needs the desk lock for its heartbeat. During
        # the probe the port is withheld and UDP ASSOCIATE is refused.
        binding.probe(binding.port)
        approval.measure(listener.gateway, body['seconds'])
        binding.probe(binding.port)
        with desk.lock:
            if desk.listener is not listener or not approval.live():
                raise personal.PersonalError('udp_unavailable')
            approval.recheck()
            result = desk.listing()
            threading.Thread(target=_watch, args=(desk, approval, binding, stop),
                             name='personal-udp', daemon=True).start()
            return result
    except Exception as exc:
        if approval is not None:
            _finish(desk, approval)
        if isinstance(exc, personal.PersonalError):
            raise
        raise personal.PersonalError('udp_unavailable') from None
