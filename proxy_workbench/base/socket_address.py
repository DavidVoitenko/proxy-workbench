"""Numeric socket addresses in the form every event loop accepts."""
from __future__ import annotations


def socket_address(ip, port):
    """asyncio on Windows takes a two-item address for IPv4, so an IPv6 address carries all four."""
    return (ip, port, 0, 0) if ':' in ip else (ip, port)
