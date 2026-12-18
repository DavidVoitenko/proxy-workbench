"""Validate a previously approved profile against one platform's exact renderer."""

from __future__ import annotations

import hmac
import json
import re

from . import personal, route_policy, vpn_core
from .secrets import Endpoint
from .vpn_exits import Source, VpnError, from_personal


def approved_default(raw, *, target):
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
        expected = vpn_core.default_route_document(
            [access], match[1], target=target
        ).to_bytes()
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
