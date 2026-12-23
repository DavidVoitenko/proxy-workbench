"""Validate a previously approved profile against one platform's exact renderer."""

from __future__ import annotations

import hmac
import json
import re

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base import route_policy
from .. import core as vpn_core
from proxy_workbench.base.secrets import Endpoint
from ..exits import Source, VpnError, from_personal


def approved_default(raw, *, target, ipv6_tcp=False):
    """Admit only the exact byte format of the reviewed default-route export."""
    try:
        doc = json.loads(
            raw.decode("utf-8"), object_pairs_hook=route_policy.unique_fields
        )
        (proxy,) = doc["proxies"]
        (resolver,) = doc["dns"]["nameserver"]
        match = re.fullmatch(r"https://([0-9.]{7,15})/dns-query#Personal", resolver)
        if not match:
            raise ValueError
        endpoint = Endpoint("https", proxy["server"], proxy["port"], 4)
        entry = personal.Entry(endpoint, proxy.get("username"), proxy.get("password"))
        access = from_personal(entry, source=Source.OWNER_APPROVED)
        if type(ipv6_tcp) is not bool:
            raise ValueError
        # Matching the administrator's selection proves the file format only.
        # A file is never a capability measurement for the parsed access.
        expected = vpn_core._default_bytes([access], match[1], target=target, ipv6_tcp=ipv6_tcp).to_bytes()
        if hmac.compare_digest(expected, raw):
            return access, match[1]
    except (
        ValueError,
        KeyError,
        TypeError,
        RecursionError,
        UnicodeError,
        personal.PersonalError,
    ):
        pass
    raise VpnError("invalid_default_tun")
