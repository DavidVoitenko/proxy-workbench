"""Owner-only panels, request limits and host availability.

Resolve the platform on gui so the page and its owner routes always agree.
"""
from __future__ import annotations

import os
import re

from proxy_workbench.base.offers import seen
from .documents import loaded_errors
from .http import MAX_BODY


_OWNER_PANELS = {
    '/api/device-bundle-review': 27 * 1024 * 1024,
    '/api/asset-review': MAX_BODY, '/api/vpn-trust': MAX_BODY,
    '/api/tailnet-panel': 4096, '/api/connection-review': 256 * 1024,
    '/api/wireguard-panel': 8192, '/api/wireguard-port': 65536, '/api/node-port': 65536, '/api/ssh-port': 96 * 1024,
    '/api/unblock': 12 * 1024 * 1024,  # a pasted file of 8 MiB after escaping
    '/api/host-vpn': 1024, '/api/provider-invoice': 2 * 1024 * 1024,
    '/api/purchase-claim': 8192,
    '/api/personal-ca-panel': 65536, '/api/device-replacement': 16384,
    '/api/observe-panel': 384 * 1024, '/api/tray-settings': 4096, '/api/project-sign': 512,
    '/api/signed-gallery': 2 * 1024 * 1024, '/api/blocklist-panel': 4 * 1024 * 1024,
    '/api/macos-tun': 512, '/api/tun-session': 512,
    '/api/linux-tun': 512, '/api/windows-tun': 512, '/api/desktop-batch': 32 * 1024, '/api/collection-find': 16384,
    '/api/archive-panel': 16384, '/api/workspace-panel': 384 * 1024,
    '/api/scrapoxy-import': 4 * 1024 * 1024, '/api/outage-retry': 16384,
    '/api/provider-ledger': 16384, '/api/renewal-panel': 4096,
    '/api/phone-control': 16384, '/api/grants-panel': 16384, '/api/project': 1024,
    '/api/rotation': 256 * 1024, '/api/antidetect': 2 * 1024 * 1024, '/api/ipv6-prefix': 4096,
}
_OWNER_JSON_LIMITS = {
    **_OWNER_PANELS,
    '/api/owner-archive': 2 * 1024 * 1024,
    '/api/results/direct-control': 1024,
    '/api/results/service-evidence': 8 * 1024 * 1024 + 1024,  # two 2 MiB JSON strings after escaping
    '/api/fetch': 16384, '/api/system-proxy': 16384, '/api/vpn-lab': 16384,
    '/api/developer-export': 1408 * 1024,  # 1 MiB ZeroOmega backup in base64 and its request fields
    '/api/region-options': 1024 * 1024,
    '/api/page-from-countries': 16384,
    '/api/personal/provider-reset-pages': 4096,
    '/api/personal/provider-allowlist': 4096,
    '/api/personal/provider-replacement': 128 * 1024,
    '/api/personal/attempt-report': 4096,
    '/api/personal/check-progress': 1024, '/api/personal/check-resume': 32768,
    '/api/personal/check-save': 1024, '/api/personal/check-selection': 256 * 1024,
    '/api/personal/corporate-pac': 131072,
    '/api/personal/pair-default': 16384, '/api/personal/dns-gateway': 12 * 1024 * 1024,
    '/api/personal/check-forget': 1024, '/api/personal/reference-store': 16384, '/api/network-trust': 16384,
    '/api/attempt-report': 4096, '/api/allowlist-from-usage': 128 * 1024,
    '/api/gallery-bundle': 1400000, '/api/proposal-sample': 16384,
}


class OwnerPanelsMixin:
    def _ssh_port_enabled(self):
        from .app import sys
        panel = seen(self.app, '_ssh_port')
        return (sys.platform in ('darwin', 'linux', 'win32') and panel is not None
                and panel.host.server is self.server and panel.host.app is self.app
                and self.server.server_address[0] == '127.0.0.1' and self.server.server_port == self.app._gui_port
                and not panel.host._quitting and not panel.closed)

    def _node_port_enabled(self):
        panel = seen(self.app, '_node_port')
        return (panel is not None and panel.host.server is self.server and panel.host.app is self.app
                and self.server.server_address[0] == '127.0.0.1' and self.server.server_port == self.app._gui_port
                and not panel.host._quitting and not panel.closed)

    def _unblock_enabled(self):
        panel = seen(self.app, '_unblock')
        return (panel is not None and panel.host.server is self.server and panel.host.app is self.app
                and self.server.server_address[0] == '127.0.0.1' and self.server.server_port == self.app._gui_port
                and not panel.host._quitting and not panel.closed)

    def _wireguard_port_enabled(self):
        panel = seen(self.app, '_wireguard_port')
        return (panel is not None and panel.host.server is self.server and panel.host.app is self.app
                and self.server.server_address[0] == '127.0.0.1' and self.server.server_port == self.app._gui_port
                and not panel.host._quitting and not panel.closed)

    def _installed_tun_enabled(self, platform):
        session = getattr(self.app, '_tun_session', None)
        return (self._host_vpn_enabled() or
                session is not None and session.enabled(self.app, self.server, platform))

    def _macos_tun_enabled(self):
        from .app import sys
        panel = getattr(self.app, '_macos_tun_panel', None)
        return (sys.platform == 'darwin' and self._installed_tun_enabled('darwin') and self.app.vpn_preview is not None
                and panel is not None and panel.host.app is self.app and panel.host.server is self.server
                and not panel.host._quitting and self.server.server_port == self.app._gui_port)

    def _windows_tun_enabled(self):
        from .app import sys
        host = getattr(self.app, '_desktop_host', None)
        return (sys.platform == 'win32' and self._installed_tun_enabled('win32') and self.app.vpn_preview is not None
                and getattr(self.app, '_windows_tun_panel', None) is not None and host is not None
                and host.app is self.app and host.server is self.server and not host._quitting
                and self.server.server_port == self.app._gui_port)

    def _linux_tun_enabled(self):
        from .app import sys
        host = getattr(self.app, '_desktop_host', None)
        return (sys.platform == 'linux' and self._installed_tun_enabled('linux') and self.app.vpn_preview is not None
                and getattr(self.app, '_linux_tun_panel', None) is not None and host is not None
                and host.app is self.app and host.server is self.server and not host._quitting
                and self.server.server_port == self.app._gui_port)

    def _host_vpn_enabled(self):
        from .app import sys
        return (sys.platform in ('darwin', 'linux', 'win32') and os.environ.get('PROXY_WORKBENCH_HOST_VPN') == '1'
                and self.server.server_address[0] == '127.0.0.1')

    def _owner_panel(self, path, payload):
        """Keep desktop-only operations behind the owner session and strict JSON reader."""
        from .app import sys
        from proxy_workbench.vpn.exits import VpnError
        from proxy_workbench.proxies.health.outage_retry import RetryError
        from proxy_workbench.proxies.providers.renewal_panel import RenewalPanelError
        from proxy_workbench.unblock.nodes.model import UnblockError
        if not isinstance(payload, dict):
            return self.respond(400, dict(code='invalid_request'))
        if path in ('/api/phone-control', '/api/grants-panel', '/api/device-replacement',
                    '/api/observe-panel', '/api/vpn-trust') and self.app.vpn_preview is None:
            return self.respond(404, dict(code='disabled'))
        # Fixed imports also make the optional handlers visible to frozen desktop builds.
        if path == '/api/collection-find':
            from proxy_workbench.proxies.sources.collection_find import handler
        elif path == '/api/device-bundle-review':
            if self.server.server_address[0] != '127.0.0.1':
                return self.respond(404, dict(code='disabled'))
            if not self._browser_request() or 'X-Workbench-Session' not in self.headers:
                return self.respond(403, dict(code='session_required'))
            from proxy_workbench.vpn.devices.bundle_panel import handler
        elif path == '/api/desktop-batch':
            from proxy_workbench.desktop.batch import handler
        elif path == '/api/tun-session':
            if not self._browser_request() or 'X-Workbench-Session' not in self.headers:
                return self.respond(403, dict(code='session_required'))
            session = getattr(self.app, '_tun_session', None)
            if session is None or not session.matches(self.app, self.server, sys.platform):
                return self.respond(404, dict(code='disabled'))

            def handler(app, body):
                return session.open(app, self.server, sys.platform, body)
        elif path == '/api/macos-tun':
            if not self._macos_tun_enabled():
                return self.respond(404, dict(code='disabled'))
            if not self._browser_request() or 'X-Workbench-Session' not in self.headers:
                return self.respond(403, dict(code='session_required'))
            from proxy_workbench.vpn.macos.status_panel import handler
        elif path == '/api/windows-tun':
            if not self._windows_tun_enabled():
                return self.respond(404, dict(code='disabled'))
            if not self._browser_request() or 'X-Workbench-Session' not in self.headers:
                return self.respond(403, dict(code='session_required'))
            from proxy_workbench.vpn.windows.service import handler
        elif path == '/api/linux-tun':
            if not self._linux_tun_enabled():
                return self.respond(404, dict(code='disabled'))
            if not self._browser_request() or 'X-Workbench-Session' not in self.headers:
                return self.respond(403, dict(code='session_required'))
            from proxy_workbench.vpn.linux.controls import handler
        elif path == '/api/node-port':
            if not self._node_port_enabled():
                return self.respond(404, dict(code='disabled'))
            if not self._browser_request() or 'X-Workbench-Session' not in self.headers:
                return self.respond(403, dict(code='session_required'))
            from proxy_workbench.vpn.clients.node_port_panel import handler
        elif path == '/api/unblock':
            if not self._unblock_enabled():
                return self.respond(404, dict(code='disabled'))
            if not self._browser_request() or 'X-Workbench-Session' not in self.headers:
                return self.respond(403, dict(code='session_required'))
            from proxy_workbench.unblock.service.service import handler
        elif path == '/api/ssh-port':
            if not self._ssh_port_enabled():
                return self.respond(404, dict(code='disabled'))
            from proxy_workbench.vpn.ssh.port_panel import handler
        elif path == '/api/wireguard-port':
            if not self._wireguard_port_enabled():
                return self.respond(404, dict(code='disabled'))
            from proxy_workbench.vpn.wireguard.port_panel import handler
        elif path == '/api/wireguard-panel':
            if sys.platform != 'linux' or not self._host_vpn_enabled():
                return self.respond(404, dict(code='disabled'))
            from proxy_workbench.vpn.wireguard.panel import handler
        elif path == '/api/tailnet-panel':
            if sys.platform != 'linux' or not self._host_vpn_enabled():
                return self.respond(404, dict(code='disabled'))
            from proxy_workbench.network.tailnet_panel import handler
        elif path == '/api/connection-review':
            if (isinstance(payload, dict) and isinstance(payload.get('action'), str)
                    and payload['action'].startswith('risk-')
                    and self.server.server_address[0] != '127.0.0.1'):
                return self.respond(404, dict(code='disabled'))
            from proxy_workbench.sites.connection_review import handler
        elif path == '/api/vpn-trust':
            from proxy_workbench.vpn.trust_panel import handler
        elif path == '/api/observe-panel':
            if (isinstance(payload, dict) and 'display_addresses' in payload
                    and self.server.server_address[0] != '127.0.0.1'):
                return self.respond(404, dict(code='disabled'))
            if (isinstance(payload, dict) and payload.get('action') in ('pair-review', 'pair-before', 'pair-ready', 'pair-after')
                    and (sys.platform == 'win32' or not self._host_vpn_enabled())):
                return self.respond(404, dict(code='disabled'))
            from proxy_workbench.sites.observe_panel import handler
        elif path == '/api/device-replacement':
            from proxy_workbench.vpn.sharing.replacement import handler
        elif path == '/api/personal-ca-panel':
            from proxy_workbench.proxies.own.ca_panel import handler
        elif path == '/api/tray-settings':
            from proxy_workbench.desktop.tray_settings import handler
        elif path == '/api/project-sign':
            from proxy_workbench.base.project_sign import handler
        elif path == '/api/asset-review':
            from proxy_workbench.delivery.catalog.panel import handler
        elif path == '/api/signed-gallery':
            from proxy_workbench.integrations.gallery.signed_panel import handler
        elif path == '/api/blocklist-panel':
            from proxy_workbench.proxies.sources.blocklist_panel import handler
        elif path == '/api/host-vpn':
            if not self._host_vpn_enabled():
                return self.respond(404, dict(code='disabled'))
            from proxy_workbench.vpn.host_vpn_panel import handler
        elif path == '/api/provider-invoice':
            from proxy_workbench.proxies.providers.invoice import handler
        elif path == '/api/purchase-claim':
            from proxy_workbench.proxies.providers.purchase_claim import handler
        elif path in ('/api/rotation', '/api/antidetect', '/api/ipv6-prefix'):
            # Logins and server scripts leave only to the owner's own page.
            if self.server.server_address[0] != '127.0.0.1':
                return self.respond(404, dict(code='disabled'))
            if path == '/api/rotation':
                from proxy_workbench.gateway.rotation.settings import handler
            elif path == '/api/antidetect':
                from .antidetect_panel import handler
            else:
                from .ipv6_prefix_panel import handler
        elif path == '/api/provider-ledger':
            from proxy_workbench.proxies.providers.ledger import handler
        elif path == '/api/scrapoxy-import':
            from proxy_workbench.integrations.scrapoxy.migration import handler
        elif path == '/api/archive-panel':
            from proxy_workbench.proxies.history.archive_panel import handler
        elif path == '/api/workspace-panel':
            from proxy_workbench.workspace.panel import handler
        elif path == '/api/outage-retry':
            from proxy_workbench.proxies.health.outage_retry import handler
        elif path == '/api/renewal-panel':
            from proxy_workbench.proxies.providers.renewal_panel import handler
        elif path == '/api/phone-control':
            from proxy_workbench.vpn.devices.phone_control import handler
        elif path == '/api/grants-panel':
            from proxy_workbench.vpn.sharing.grants_panel import handler
        elif path == '/api/project':
            from .project_desk import handler
        else:
            return self.respond(404, dict(code='unavailable'))
        try:
            result = handler(self.app, payload)
        except (VpnError, RetryError, RenewalPanelError, UnblockError,
                *loaded_errors(('proxy_workbench.proxies.own.desk', 'PersonalError'))) as exc:
            code = exc.code
            if not isinstance(code, str) or not re.fullmatch('[a-zA-Z][a-zA-Z0-9_]{0,63}', code):
                code = 'unavailable'
            error = 'Import refused.' if path == '/api/scrapoxy-import' else 'Cannot complete this operation.'
            return self.respond(400 if code == 'invalid_request' else 409, dict(code=code, error=error))
        except Exception:
            # Parser errors and storage exceptions may contain private access data.
            return self.respond(503, dict(code='unavailable'))
        return self.respond(200, result)
