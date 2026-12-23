"""Owner-requested Linux USB profile and metered personal port diagnostics."""
from __future__ import annotations

from contextlib import closing
from http.client import HTTPConnection, HTTPException
import json
import re

from . import trusted_networks_linux as linux
from proxy_workbench.base.route_policy import unique_fields
from proxy_workbench.vpn.exits import VpnError


def _check_gateway(slot, port, stream):
    # The local launcher passes its current owner session through a private
    # pipe. Never accept a URL, follow redirects or output server messages.
    try:
        if stream is None or stream.isatty():
            raise ValueError
        raw = stream.read(1025)
        if len(raw) > 1024:
            raise ValueError
        session = json.loads(raw, object_pairs_hook=unique_fields)
        if type(session) is not dict or set(session) != {'api_port', 'api_token'}:
            raise ValueError
        api, token = session['api_port'], session['api_token']
        if (type(api) is not int or not 1 <= api <= 65535 or api == port
                or type(token) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{43}', token)):
            raise ValueError
    except (OSError, ValueError, RecursionError):
        raise VpnError('invalid_desktop_session') from None
    try:
        with closing(HTTPConnection('127.0.0.1', api, timeout=20)) as connection:
            body = dict(action='inspect-mobile', confirm=True, port=port, slot=slot)
            connection.request('POST', '/api/network-trust', json.dumps(body),
                               headers={'X-Workbench-Token': token, 'Content-Type': 'application/json'})
            with connection.getresponse() as response:
                raw = response.read(1025)
                if len(raw) > 1024:
                    raise ValueError
                result = json.loads(raw, object_pairs_hook=unique_fields)
                if type(result) is not dict:
                    raise ValueError
                if response.status == 200 and result.get('matched') is True:
                    return dict(selected=slot, matched=True)
                code = result.get('code')
                if response.status != 409 or code not in (
                        'mobile_watch_required', 'mobile_limit_required', 'mobile_path_unavailable',
                        'mobile_profile_missing', 'mobile_not_primary', 'mobile_path_mismatch', 'mobile_port_paused'):
                    raise ValueError
    except (OSError, ValueError, RecursionError, HTTPException):
        raise VpnError('desktop_unavailable') from None
    raise VpnError(code)


def inspect(slot, port, stream):
    if slot is not None and not 1 <= slot <= 64:
        raise VpnError('invalid_arguments')
    if port is not None:
        if slot is None or not 1 <= port <= 65535:
            raise VpnError('invalid_arguments')
        return _check_gateway(slot, port, stream)
    try:
        profiles = linux._Reader().usb_profiles(slot)
        return dict(profiles=profiles) if slot is None else dict(selected=slot, primary=True)
    except VpnError:
        raise
    except (OSError, ValueError, TypeError, LookupError, OverflowError, RecursionError):
        raise VpnError('network_ambiguous') from None
