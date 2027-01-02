#!/bin/sh
# Stop service, remove firewall/routing rules, and clean runtime files on uninstall.
set -eu

[ -z "${IPKG_INSTROOT:-}" ] || exit 0

mode="${1:-prerm}"
INIT_SCRIPT="${PWB_INIT_SCRIPT:-/etc/init.d/proxy-workbench-vpn}"
LIBEXEC="${PWB_LIBEXEC:-/usr/libexec/proxy-workbench-vpn}"
RUN_DIR="${PWB_RUN_DIR:-/var/run/proxy-workbench-vpn}"
CACHE_DIR="${PWB_CACHE_DIR:-/tmp/proxy-workbench-vpn}"
DEFAULT_RUN="/var/run/proxy-workbench-vpn"
DEFAULT_INIT="/etc/init.d/proxy-workbench-vpn"

if [ -x "$INIT_SCRIPT" ]; then
	"$INIT_SCRIPT" stop >/dev/null 2>&1 || true
	if [ "${PKG_UPGRADE:-0}" != "1" ]; then
		"$INIT_SCRIPT" disable >/dev/null 2>&1 || true
	fi
fi

# A new version of the package is on its way: the protection holds and the server stays the same.
if [ "${PKG_UPGRADE:-0}" = "1" ] && [ "$(uci -q get proxy_workbench_vpn.main.enabled 2>/dev/null || true)" = "1" ]; then
	exit 0
fi

if [ -x "$LIBEXEC/firewall.sh" ]; then
	"$LIBEXEC/firewall.sh" remove >/dev/null 2>&1 || true
fi

if [ "$mode" = "postrm" ] && [ "${PKG_UPGRADE:-0}" != "1" ]; then
	rm -rf "$RUN_DIR" "$CACHE_DIR"
	if [ "$RUN_DIR" = "$DEFAULT_RUN" ]; then
		rm -rf /tmp/luci-indexcache* /tmp/luci-modulecache
	fi
	if [ "$INIT_SCRIPT" = "$DEFAULT_INIT" ] && [ -x /etc/init.d/rpcd ]; then
		/etc/init.d/rpcd reload >/dev/null 2>&1 || true
	fi
elif [ "$mode" = "prerm" ]; then
	rm -f "$RUN_DIR/config.json" "$RUN_DIR/config.yaml" "$RUN_DIR/probe.json" "$RUN_DIR/probe.yaml" "$RUN_DIR"/own-*
fi

exit 0
