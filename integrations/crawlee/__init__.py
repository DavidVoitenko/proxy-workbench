"""Crawlee sessions restricted to explicitly selected Desktop listeners."""
from contextlib import asynccontextmanager

from .monitor import desktop_proxy_configuration, report_refusal, tiered_desktop_session

__all__ = ['desktop_proxy_configuration', 'desktop_session', 'monitor_from_desktop', 'report_refusal',
           'tiered_desktop_session']


@asynccontextmanager
async def desktop_session(*, api_port: int, api_token: str, access_id: str, port: int,
                          owner_host: str, max_checks: int):
    """Yield check() only if Desktop confirms the owner's exact listener and host."""
    selected = dict(api_port=api_port, api_token=api_token, access_id=access_id, port=port)
    async with tiered_desktop_session(tiers=[selected], owner_host=owner_host, max_checks=max_checks) as (check, _):
        yield check


async def monitor_from_desktop(*, api_port: int, api_token: str, access_id: str, port: int, owner_host: str) -> int:
    """Check the approved HTTPS service once without redirects or retries."""
    async with desktop_session(api_port=api_port, api_token=api_token, access_id=access_id, port=port,
                               owner_host=owner_host, max_checks=1) as check:
        return await check()
