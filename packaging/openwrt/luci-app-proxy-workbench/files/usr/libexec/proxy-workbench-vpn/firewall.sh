#!/bin/sh
# Manage isolated fw4/nftables kill-switch table and policy routing for proxy-workbench-vpn.
# Never modifies inet fw4 directly. Always restores cleanly on remove.
set -eu

TABLE="proxy_workbench_vpn"
RULE_PREF="10050"
DEFAULT_FWMARK="0x100"
DEFAULT_TABLE="105"

die() {
	printf '%s\n' "firewall: $1" >&2
	exit 1
}

validate_tun() {
	printf '%s' "$1" | awk '/^[A-Za-z0-9_-]+$/ && length($0) <= 15 { ok=1 } END { exit (ok ? 0 : 1) }' \
		|| die "invalid tun interface name"
}

validate_fwmark() {
	printf '%s' "$1" | awk '/^(0[xX][0-9a-fA-F]+|[0-9]+)$/ && length($0) <= 10 { ok=1 } END { exit (ok ? 0 : 1) }' \
		|| die "invalid fwmark"
}

validate_route_table() {
	case "$1" in
		''|0*|*[!0-9]*|????*) die "invalid route table" ;;
	esac
	[ "$1" -ge 1 ] && [ "$1" -le 252 ] || die "route table out of range"
}

ip_literal_kind() {
	host="$1"
	host="${host#\[}"
	host="${host%\]}"
	awk -v h="$host" 'BEGIN {
		if (h ~ /^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$/) {
			n = split(h, o, ".")
			if (n != 4) exit 1
			for (i = 1; i <= 4; i++) {
				if (o[i] + 0 < 0 || o[i] + 0 > 255) exit 1
			}
			print "v4"
			exit 0
		}
		if (h ~ /^[0-9a-fA-F:]+$/ && index(h, ":") > 0) {
			print "v6"
			exit 0
		}
		print "name"
	}'
}

cmd_apply() {
	[ "$#" -ge 3 ] || die "usage: firewall.sh apply <tun_name> <server_host> <kill_switch> [fwmark] [route_table]"
	tun_name="$1"
	server_host="$2"
	kill_switch="$3"
	fwmark="${4:-$DEFAULT_FWMARK}"
	route_table="${5:-$DEFAULT_TABLE}"

	validate_tun "$tun_name"
	case "$kill_switch" in
		0|1) ;;
		*) die "kill_switch must be 0 or 1" ;;
	esac
	validate_fwmark "$fwmark"
	validate_route_table "$route_table"

	server_clean="${server_host#\[}"
	server_clean="${server_clean%\]}"
	addr_kind=$(ip_literal_kind "$server_clean")

	# Remove any stale state first so apply is idempotent.
	nft delete table inet "$TABLE" >/dev/null 2>&1 || true
	ip rule del pref "$RULE_PREF" >/dev/null 2>&1 || true
	ip -6 rule del pref "$RULE_PREF" >/dev/null 2>&1 || true

	mark_rule="meta mark $fwmark accept"
	if [ "$addr_kind" = "v4" ]; then
		mark_rule="meta mark $fwmark ip daddr $server_clean accept"
	elif [ "$addr_kind" = "v6" ]; then
		mark_rule="meta mark $fwmark ip6 daddr $server_clean accept"
	fi

	drop_rule=""
	if [ "$kill_switch" = "1" ]; then
		drop_rule="counter drop"
	fi

	nft -f - <<EOF || die "failed to apply nftables table"
table inet $TABLE {
	chain forward_guard {
		type filter hook forward priority -10; policy accept;
		ct state established,related iifname "$tun_name" accept
		ip daddr { 10.0.0.0/8, 127.0.0.0/8, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16 } accept
		ip6 daddr { ::1/128, fc00::/7, fe80::/10 } accept
		oifname "$tun_name" accept
		$drop_rule
	}

	chain output_guard {
		type filter hook output priority -10; policy accept;
		oifname "lo" accept
		ip daddr { 10.0.0.0/8, 127.0.0.0/8, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16 } accept
		ip6 daddr { ::1/128, fc00::/7, fe80::/10 } accept
		udp dport { 67, 68 } accept
		meta l4proto icmpv6 accept
		oifname "$tun_name" accept
		$mark_rule
		$drop_rule
	}
}
EOF

	if ! ip rule add not fwmark "$fwmark" lookup "$route_table" pref "$RULE_PREF"; then
		nft delete table inet "$TABLE" >/dev/null 2>&1 || true
		die "failed to add ip rule"
	fi
	if ! ip route replace default dev "$tun_name" table "$route_table"; then
		ip rule del pref "$RULE_PREF" >/dev/null 2>&1 || true
		nft delete table inet "$TABLE" >/dev/null 2>&1 || true
		die "failed to add default route in table $route_table"
	fi

	# Best-effort IPv6 policy route without failing IPv4-only routers.
	ip -6 rule add not fwmark "$fwmark" lookup "$route_table" pref "$RULE_PREF" >/dev/null 2>&1 || true
	ip -6 route replace default dev "$tun_name" table "$route_table" >/dev/null 2>&1 || true
}

cmd_remove() {
	fwmark="${1:-$DEFAULT_FWMARK}"
	route_table="${2:-$DEFAULT_TABLE}"
	validate_fwmark "$fwmark"
	validate_route_table "$route_table"

	nft delete table inet "$TABLE" >/dev/null 2>&1 || true
	ip rule del pref "$RULE_PREF" >/dev/null 2>&1 || true
	ip -6 rule del pref "$RULE_PREF" >/dev/null 2>&1 || true
	ip route flush table "$route_table" >/dev/null 2>&1 || true
	ip -6 route flush table "$route_table" >/dev/null 2>&1 || true
	return 0
}

cmd_status() {
	if nft list table inet "$TABLE" >/dev/null 2>&1; then
		printf 'active\n'
		return 0
	fi
	printf 'inactive\n'
	return 1
}

[ "$#" -ge 1 ] || die "usage: firewall.sh <apply|remove|status> ..."
sub="$1"
shift
case "$sub" in
	apply) cmd_apply "$@" ;;
	remove) cmd_remove "$@" ;;
	status) cmd_status ;;
	*) die "unknown subcommand" ;;
esac
