"""Desktop service integration for the home gateway card in 'Other devices'.

Registers actions:
  - home_gateway.status
  - home_gateway.discover  (job, explicit consent)
  - home_gateway.start     (job)
  - home_gateway.stop      (job, "Put everything back")

Never alters the Linux container gateway or starts automatically without user action.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import ctypes
import ipaddress
import re
import time

from proxy_workbench.gateway import lan
from proxy_workbench.network.recovery import HomeGatewayJournal
from proxy_workbench.unblock.connection import elevated_home
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service.jobs import action, blocking, job
from proxy_workbench.unblock.service.tools import Tool
from proxy_workbench.unblock.sharing import handoff_page, share_page
from . import desktop, discovery


_HEX_ID = re.compile(r'^[a-f0-9]{16}$')


def _own_servers(service):
    """Personal, enabled TLS / Reality / WireGuard servers eligible for the gateway."""
    rows = []
    ports_by_id = {row['id']: row for row in (service.many.ports.view().get('rows') or []) if type(row) is dict}
    for entry, public in service.entries():
        node = entry.node
        if not entry.enabled or node.source != 'personal':
            continue
        if not (node.kind == 'wireguard' or node.options.get('tls') or node.options.get('reality-opts')
                or public.get('security') in ('tls', 'reality')):
            continue
        ident = public['id']
        port_row = ports_by_id.get(ident)
        rows.append(dict(
            id=ident,
            name=public.get('name') or ident,
            kind=node.kind,
            port=port_row['port'] if port_row else None,
            port_state=port_row['state'] if port_row else 'off',
        ))
    return rows


def _home_adapter():
    """Return (host, Interface) for the primary private LAN adapter, or (None, None)."""
    candidates = share_page.addresses()
    if not candidates:
        return None, None
    inventory = lan.interfaces()
    for row in candidates:
        host = row['host']
        if host in inventory:
            return host, inventory[host]
    return None, None


def _service_state_snapshot(service):
    """Build the same state dictionary shape that `desktop._server` and `desktop.preflight` inspect."""
    raw = service.state()
    if type(raw) is dict:
        return dict(raw, ok=True)
    return dict(ok=False)


class HomeGatewayManager:
    """Owns the running foreground desktop web gateway inside the service loop."""

    def __init__(self, service):
        self._service = service
        self._gateway = None
        self._task = None
        self._mode = None
        self._devices = ()
        self._server_id = None
        self._port = None
        self._host = None
        self._network = None
        self._stranger_warning = False
        self._tv_note = False
        self._started_at = None
        self._lock = asyncio.Lock()
        self._journal = HomeGatewayJournal(service.folder / 'home-gateway-journal.json', scope='home-gateway')

    def status(self, *, include_preflight=True):
        host, iface = _home_adapter()
        network = iface.network if iface else None
        subnet_mask = prefix_length = None
        if network:
            with suppress(ValueError):
                net = ipaddress.IPv4Network(network, strict=False)
                subnet_mask, prefix_length = str(net.netmask), net.prefixlen
        running = self._gateway is not None
        numbers = []
        if running and self._host and self._network:
            for dev in self._devices:
                with suppress(ValueError):
                    numbers.append(desktop.network_numbers(self._host, self._network, dev))
        last_seen = self._gateway.last_seen() if running and self._gateway is not None else {}
        issues = []
        if include_preflight and host and iface and not running:
            issues = desktop.preflight(
                host, iface, list(self._devices) or [], _service_state_snapshot(self._service),
                mode='web', server_id=self._server_id, accept_strangers=self._stranger_warning,
            )
            # Without chosen devices yet, omit invalid_device and no_server from passive status banner.
            issues = [item for item in issues if item.get('code') not in ('invalid_device', 'no_server')]
        released = elevated_home.everything_released()
        return dict(
            running=running,
            mode=self._mode,
            host=self._host or host,
            network=self._network or network,
            subnet_mask=subnet_mask,
            prefix_length=prefix_length,
            devices=list(self._devices),
            server_id=self._server_id,
            port=self._port,
            numbers=numbers,
            last_seen=last_seen,
            own_servers=_own_servers(self._service),
            active_stranger_warning=self._stranger_warning,
            issues=issues,
            everything_supported=released,
            everything_reason='' if released else 'trial_pending',
            needs_restore=self._journal.needs_recovery(),
            tv_note=self._tv_note,
            started_at=self._started_at,
        )

    def discover(self, *, probe_lan=True, stopped=lambda: False):
        host, iface = _home_adapter()
        if not host or not iface:
            return dict(ok=True, devices=[], host=None, network=None, ipv6_on=False,
                        wifi=dict(kind='unknown', reasons=[]), issues=[dict(code='no_home_network')])
        devices = discovery.discover_devices(host, iface.network, iface.name, probe_lan=probe_lan, stopped=stopped)
        ipv6_on = discovery.check_ipv6_on(iface.name)
        wifi = handoff_page.network_state(host, iface.network, iface.name)
        port_info = discovery.check_ports_free(host)
        issues = desktop.preflight(
            host, iface, [d['address'] for d in devices[:1]] or [], _service_state_snapshot(self._service),
            mode='web', server_id=None, accept_strangers=False,
            ipv6_check=lambda _: ipv6_on,
            port_check=lambda _h, _p: port_info,
            wifi_check=lambda _h, _n, _i: wifi,
        )
        issues = [item for item in issues if item.get('code') not in ('invalid_device', 'no_server')]
        net = ipaddress.IPv4Network(iface.network, strict=False)
        return dict(
            host=host,
            network=str(net),
            subnet_mask=str(net.netmask),
            prefix_length=net.prefixlen,
            devices=devices,
            ipv6_on=ipv6_on,
            wifi=wifi,
            ports=port_info,
            issues=issues,
            own_servers=_own_servers(self._service),
            everything_supported=elevated_home.everything_released(),
        )

    async def start(self, devices, *, server_id=None, mode='web', ipv4_confirmed=False, accept_strangers=False):
        if mode not in ('web', 'everything'):
            raise UnblockError('invalid_mode')
        if type(devices) is not list:
            raise UnblockError('invalid_request')
        clean_devices = list(dict.fromkeys(str(item).strip() for item in devices if str(item).strip()))
        async with self._lock:
            host, iface = await blocking(_home_adapter)
            state = await blocking(_service_state_snapshot, self._service)
            if mode == 'everything' and not elevated_home.everything_released():
                return dict(started=False, refused=True, issues=[dict(code='everything_not_released')])
            if mode == 'web' and not ipv4_confirmed:
                return dict(started=False, refused=True, issues=[dict(code='ipv4_confirm_required')])
            if server_id is not None and (type(server_id) is not str or not _HEX_ID.fullmatch(server_id)):
                raise UnblockError('invalid_request')
            issues = await blocking(
                desktop.preflight, host, iface, clean_devices, state,
                mode=mode, server_id=server_id, accept_strangers=accept_strangers,
            )
            if issues:
                return dict(started=False, refused=True, issues=issues)

            await self._stop_unlocked()
            if mode == 'everything':
                # Mode 'everything' requires the elevated helper extension.
                return dict(started=False, refused=True, issues=[dict(code='helper_required')])

            port_row = await blocking(self._ensure_port, server_id)
            port = port_row['port']
            home = desktop.Home(host, tuple(clean_devices), port)
            gateway = desktop.Gateway(home)
            try:
                await gateway.open()
            except OSError:
                port_info = await blocking(discovery.check_ports_free, host)
                if port_info.get('taken'):
                    return dict(started=False, refused=True, issues=[dict(code='port_taken', ports=port_info['taken'])])
                if port_info.get('needs_rights'):
                    return dict(started=False, refused=True, issues=[dict(code='needs_rights', ports=port_info['needs_rights'])])
                raise UnblockError('device_unavailable') from None
            self._gateway = gateway
            self._mode = mode
            self._devices = tuple(clean_devices)
            self._server_id = server_id
            self._port = port
            self._host = host
            self._network = iface.network
            self._stranger_warning = bool(accept_strangers)
            self._tv_note = False
            self._started_at = int(time.time())
            self._task = asyncio.create_task(self._watch(iface, server_id, port))
            hold = getattr(self._service, 'hold', None)
            if callable(hold):
                await hold('home_gateway', Tool(
                    view=lambda: self.status(include_preflight=False),
                    close=self.stop,
                ))
            numbers = [desktop.network_numbers(host, iface.network, dev) for dev in clean_devices]
            return dict(started=True, refused=False, issues=[], numbers=numbers, host=host, port=port, mode=mode)

    def _ensure_port(self, server_id):
        if server_id:
            return self._service.many.ports.add(server_id)
        raise UnblockError('unknown_node')

    async def _watch(self, iface, server_id, port):
        try:
            while self._gateway is not None:
                await asyncio.sleep(1.0)
                if self._gateway is None:
                    break
                self._gateway.questions.expire()
                current = (await blocking(lan.interfaces)).get(self._host)
                state = await blocking(_service_state_snapshot, self._service)
                try:
                    fwd = await blocking(desktop._forwarding, iface)
                except (OSError, AttributeError, ctypes.ArgumentError):
                    fwd = False
                if current != iface or fwd or desktop._state_protected(state):
                    await self.stop()
                    return
                try:
                    desktop._server(state, port, False)
                except ValueError:
                    await self.stop()
                    return
        except asyncio.CancelledError:
            return
        except Exception:
            await self.stop()

    async def _stop_unlocked(self):
        task, self._task = self._task, None
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        gateway, self._gateway = self._gateway, None
        was_running = gateway is not None
        if gateway is not None:
            await gateway.close()
        tools = getattr(self._service, 'tools', None)
        if isinstance(tools, dict):
            tools.pop('home_gateway', None)
        restored = False
        if self._journal.needs_recovery():
            ext = elevated_home.HomeExtension(folder=self._service.folder)
            try:
                restored = await blocking(ext.forwarder.recover)
            except (UnblockError, OSError):
                restored = False
        self._mode = None
        self._started_at = None
        if was_running or restored:
            self._tv_note = True
        return dict(stopped=True, restored=restored or was_running, tv_note=self._tv_note)

    async def stop(self):
        async with self._lock:
            return await self._stop_unlocked()


def manager(service):
    inst = getattr(service, '_home_gateway_manager', None)
    if inst is None:
        inst = HomeGatewayManager(service)
        service._home_gateway_manager = inst
    return inst


@action('home_gateway.status')
def home_gateway_status(service):
    return manager(service).status(include_preflight=False)


@job('home_gateway.discover', key='home_gateway', wait=True, agree=(bool, False))
async def home_gateway_discover(service, job, agree):
    return await blocking(manager(service).discover, probe_lan=bool(agree), stopped=job.stopped)


@job('home_gateway.start', key='home_gateway', wait=True, devices=list, server_id=(str, None),
     mode=(str, 'web'), ipv4_confirmed=(bool, False), accept_strangers=(bool, False))
async def home_gateway_start(service, job, devices, server_id, mode, ipv4_confirmed, accept_strangers):
    return await manager(service).start(
        devices, server_id=server_id, mode=mode,
        ipv4_confirmed=ipv4_confirmed, accept_strangers=accept_strangers,
    )


@job('home_gateway.stop', key='home_gateway', wait=True)
async def home_gateway_stop(service, job):
    return await manager(service).stop()
