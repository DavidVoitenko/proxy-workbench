#!/bin/sh
# Drop protection, policy routing and the place of the tunnel in the firewall for proxy-workbench-vpn.
#
# - The own nftables table holds the drop protection. A reload of fw4 does not touch it.
# - The routing rules send everything into the tunnel except the home network and the core itself. Without a tunnel the
#   same rules end at an "unreachable" route, so nothing goes around the VPN even if the nftables table is gone.
# - fw4 treats the tunnel like the internet zone: whoever may go to the internet may go into the tunnel, and a rule that
#   blocks a device blocks it here as well. The two files for that lie in RUN_DIR, the include files of the package
#   (/usr/share/nftables.d) read them. The settings in /etc/config/firewall are never changed.
# - A second nftables table marks what goes around the tunnel because the owner has asked for it: the devices from
#   "list direct" of the settings and, with "open_ports", the answers to connections that began outside. Both are off
#   until somebody chooses them, and then this table does not exist.
set -eu

TABLE="proxy_workbench_vpn"
WAYS="proxy_workbench_ways"
# Lives in the mark of a connection, next to what other packages keep there.
WAY_BIT="0x40000000"
# A second dnsmasq for the names of the devices that go directly. The account is there on every OpenWrt and nothing else
# uses it, so its questions can be told from those of the router itself.
NAMES_PORT="10853"
NAMES_UID="1"
PREF_OWN="10047"
PREF_DNS="10048"
PREF_LOCAL="10049"
PREF_TUNNEL="10050"
DEFAULT_FWMARK="0x100"
DEFAULT_TABLE="105"
NOTE="proxy-workbench-vpn"
# The own addresses of the tunnel, the same as in config-gen.sh.
TUN_NET4="198.19.0.0/30"
TUN_NET6="fdfe:dcba:9876::/126"
PRIVATE4="10.0.0.0/8, 127.0.0.0/8, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16"
PRIVATE6="::1/128, fc00::/7, fe80::/10"

RUN_DIR="${PWB_RUN_DIR:-/var/run/proxy-workbench-vpn}"
RESOLV_FILE="${PWB_RESOLV_FILE:-/tmp/resolv.conf.d/resolv.conf.auto}"
IPV6_FILE="${PWB_IPV6_FILE:-/proc/net/if_inet6}"
DNSMASQ="${PWB_DNSMASQ:-/usr/sbin/dnsmasq}"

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

# One change at a time: the watcher of the service and the button may come together.
take_lock() {
	mkdir -p "$RUN_DIR"
	if command -v flock >/dev/null 2>&1; then
		exec 9>"$RUN_DIR/firewall.lock"
		flock 9
		return 0
	fi
	lock_dir="$RUN_DIR/firewall.lock.d"
	empty=0
	while ! mkdir "$lock_dir" 2>/dev/null; do
		owner=$(cat "$lock_dir/pid" 2>/dev/null || true)
		case "$owner" in
			''|*[!0-9]*)
				empty=$((empty + 1))
				if [ "$empty" -ge 50 ]; then
					rm -rf "$lock_dir"
					empty=0
				fi
				;;
			*)
				empty=0
				if ! kill -0 "$owner" 2>/dev/null; then
					rm -rf "$lock_dir"
					continue
				fi
				;;
		esac
		sleep 0.1 2>/dev/null || sleep 1
	done
	printf '%s\n' "$$" > "$lock_dir/pid"
	trap 'rm -rf "$lock_dir"' EXIT
	trap 'exit 1' HUP INT TERM
}

has_ipv6() {
	[ -e "$IPV6_FILE" ]
}

tunnel_up() {
	ip -o link show dev "$1" up 2>/dev/null | grep -q .
}

route_has_tun() {
	ip -4 route show table "$1" 2>/dev/null | awk -v d="$2" '
		{ for (i = 1; i < NF; i++) if ($i == "dev" && $(i + 1) == d) ok = 1 }
		END { exit !ok }'
}

# The devices with a default route: the cable to the provider, a modem and so on.
wan_devices() {
	{
		ip -4 route show default table main 2>/dev/null || true
		ip -6 route show default table main 2>/dev/null || true
	} | awk '{ for (i = 1; i < NF; i++) if ($i == "dev" && !seen[$(i + 1)]++) print $(i + 1) }'
}

# The name servers that the provider gave. The router asks them itself, and they often stand next to it, so without a
# rule of their own the names would go around the tunnel. A name server inside the home stays in use.
provider_resolvers() {
	[ -f "$RESOLV_FILE" ] || return 0
	wan=$(wan_devices)
	[ -n "$wan" ] || return 0
	awk '$1 == "nameserver" { sub(/%.*/, "", $2); if ($2 ~ /^[0-9A-Fa-f:.]+$/ && !seen[$2]++) print $2 }' "$RESOLV_FILE" |
		while IFS= read -r resolver; do
			family="-4"
			case "$resolver" in
				127.*|::1) continue ;;
				[fF][eE]80:*) printf '%s\n' "$resolver"; continue ;;
				*:*) family="-6" ;;
			esac
			dev=$(ip "$family" route get "$resolver" mark "$1" 2>/dev/null |
				awk '{ for (i = 1; i < NF; i++) if ($i == "dev") { print $(i + 1); exit } }')
			printf '%s\n' "$wan" | grep -qxF "${dev:-?}" && printf '%s\n' "$resolver"
		done || true
}

# The devices that go directly, one address of a network card in a line. An entry of the settings is the address alone
# or "address=name", the name is for people.
direct_devices() {
	uci -q get proxy_workbench_vpn.main.direct 2>/dev/null | tr -d "'" | awk '{
		for (i = 1; i <= NF; i++) {
			mac = tolower($i)
			sub(/=.*/, "", mac)
			if (length(mac) == 17 && mac ~ /^[0-9a-f][0-9a-f](:[0-9a-f][0-9a-f])+$/ &&
				mac != "00:00:00:00:00:00" && !index("13579bdf", substr(mac, 2, 1)) && !seen[mac]++) print mac
		}
	}' || true
}

open_ports() {
	[ "$(uci -q get proxy_workbench_vpn.main.open_ports 2>/dev/null || true)" = "1" ]
}

# Can a second dnsmasq ask for names? Not where the owner has given dnsmasq servers of his own.
names_possible() {
	[ -x "$DNSMASQ" ] && [ "$(uci -q get 'dhcp.@dnsmasq[0].noresolv' 2>/dev/null || true)" != "1" ]
}

# The ports of the router itself that are open to the outside in the firewall settings: "tcp 80" or "udp 5000-5010" in a
# line. Ports that lead to a device at home are not among them.
own_ports() {
	uci -q show firewall 2>/dev/null | tr -d "'" | awk '
	{
		at = index($0, "=")
		n = split(substr($0, 1, at - 1), part, ".")
		if (n == 3) option[part[2], part[3]] = substr($0, at + 1)
		else if (n == 2 && substr($0, at + 1) == "rule") rule[part[2]] = 1
	}
	END {
		for (one in rule) {
			if (option[one, "src"] != "wan" || option[one, "target"] != "ACCEPT" || option[one, "dest"] != "" ||
				option[one, "enabled"] == "0" || option[one, "dest_port"] == "") continue
			if (option[one, "name"] ~ /^Allow-(DHCP-Renew|DHCPv6)$/) continue
			proto = " " tolower(option[one, "proto"]) " "
			n = split(option[one, "dest_port"], port, " ")
			for (i = 1; i <= n; i++) {
				sub(/:/, "-", port[i])
				if (port[i] !~ /^[0-9]+(-[0-9]+)?$/) continue
				if (proto ~ /^  $| (tcp|6|tcpudp|all|any) /) print "tcp", port[i]
				if (proto ~ /^  $| (udp|17|tcpudp|all|any) /) print "udp", port[i]
			}
		}
	}' | sort -u || true
}

# All that the second table depends on, to see a change. Empty when nothing goes around the tunnel.
ways_text() {
	devices=$(direct_devices)
	for device in $devices; do
		printf 'direct %s\n' "$device"
	done
	if [ -n "$devices" ] && names_possible; then
		for resolver in $1; do
			printf 'names %s\n' "$resolver"
		done
	fi
	if open_ports; then
		for device in $(wan_devices); do
			printf 'outside %s\n' "$device"
		done
		own_ports | sed 's/^/own /'
	fi
}

# The values of one kind from ways_text with commas between them.
ways_list() {
	printf '%s\n' "$ways" | awk -v kind="$1" -v quote="${2:-}" '$1 == kind {
		printf "%s%s%s%s", (n++ ? ", " : ""), quote, $2, quote
	}'
}

# Chains only mark and never let anything through: a packet still has to pass the drop protection.
add_ways() {
	if [ -z "$ways" ]; then
		nft delete table inet "$WAYS" >/dev/null 2>&1 || true
		return 0
	fi
	direct=$(ways_list direct)
	outside=$(ways_list outside '"')
	direct_rules=""
	names_chain=""
	names_rules=""
	outside_rule=""
	if [ -n "$direct" ]; then
		direct_rules="ether saddr { $direct } ct mark set ct mark or $WAY_BIT
		ether saddr { $direct } meta mark set $fwmark"
	fi
	if [ -n "$(ways_list names)" ]; then
		names_rules=$(names_nft "meta mark set $fwmark")
		names_chain="chain names {
		type nat hook prerouting priority -105; policy accept;
		ether saddr { $direct } fib daddr type local meta l4proto { tcp, udp } th dport 53 redirect to :$NAMES_PORT
	}"
	fi
	if [ -n "$outside" ]; then
		outside_rule="iifname { $outside } ct direction original ct mark set ct mark or $WAY_BIT"
	fi
	nft -f - <<NFT || return 1
table inet $WAYS
delete table inet $WAYS
table inet $WAYS {
	chain marks {
		type filter hook prerouting priority -150; policy accept;
		$direct_rules
		$outside_rule
		ct direction reply ct mark & $WAY_BIT != 0 meta mark set $fwmark
	}
	chain answers {
		type route hook output priority -150; policy accept;
		ct direction reply ct mark & $WAY_BIT != 0 meta mark set $fwmark
		$names_rules
	}
	$names_chain
}
NFT
}

# The questions of the second dnsmasq to the name servers of the provider, with $1 as the verdict.
names_nft() {
	printf '%s\n' "$ways" | awk -v uid="$NAMES_UID" -v verdict="$1" '$1 == "names" {
		printf "\t\tmeta skuid %s %s daddr %s meta l4proto { tcp, udp } th dport 53 %s\n",
			uid, (index($2, ":") ? "ip6" : "ip"), $2, verdict
	}'
}

# In the order of the arguments. The way into the tunnel has to go before the one of the home network, or the home network
# would go into the tunnel too for a moment, and every open connection to the router would break.
delete_rules() {
	for pref in "$@"; do
		for family in -4 -6; do
			left=64
			while [ "$left" -gt 0 ] && ip "$family" rule del pref "$pref" >/dev/null 2>&1; do
				left=$((left - 1))
			done
		done
	done
}

flush_routes() {
	ip -4 route flush table "$1" >/dev/null 2>&1 || true
	ip -6 route flush table "$1" >/dev/null 2>&1 || true
}

rules_there() {
	for pref in "$PREF_LOCAL" "$PREF_TUNNEL"; do
		[ -n "$(ip "$1" rule show pref "$pref" 2>/dev/null || true)" ] || return 1
	done
}

delete_all_rules() {
	rm -f "$RUN_DIR/rules" "$RUN_DIR/extra"
	delete_rules "$PREF_TUNNEL" "$PREF_DNS" "$PREF_OWN" "$PREF_LOCAL"
}

# $1 -4 or -6, $2 mark, $3 table. The home network keeps its own routes, only the default route of the main table is
# passed over.
add_rules() {
	ip "$1" rule add lookup main suppress_prefixlength 0 pref "$PREF_LOCAL" &&
		ip "$1" rule add not fwmark "$2" lookup "$3" pref "$PREF_TUNNEL"
}

# What the router itself sends around the tunnel: the names for the devices that go directly and the answers of its own
# opened ports. The marks of the second table come too late for them, because without a tunnel the first look for a route
# already ends at "unreachable". The drop protection still lets only answers through.
add_own_rules() {
	printf '%s\n' "$ways" | while read -r kind what port; do
		case "$kind" in
			names)
				family="-4"
				case "$what" in *:*) family="-6" ;; esac
				for proto in udp tcp; do
					ip "$family" rule add uidrange "$NAMES_UID-$NAMES_UID" to "$what" ipproto "$proto" dport 53 \
						lookup main pref "$PREF_OWN" >/dev/null 2>&1 || true
				done
				;;
			own)
				ip -4 rule add iif lo ipproto "$what" sport "$port" lookup main pref "$PREF_OWN" >/dev/null 2>&1 || true
				! has_ipv6 || ip -6 rule add iif lo ipproto "$what" sport "$port" lookup main pref "$PREF_OWN" >/dev/null 2>&1 || true
				;;
		esac
	done
}

add_guard() {
	mark_rule="meta mark $fwmark accept"
	case "$(ip_literal_kind "$server_clean")" in
		v4) mark_rule="meta mark $fwmark ip daddr $server_clean accept" ;;
		v6) mark_rule="meta mark $fwmark ip6 daddr $server_clean accept" ;;
	esac
	dns_rules=$(printf '%s\n' "$resolvers" | awk -v mark="$fwmark" -v tun="$tun_name" 'NF {
		printf "\t\tmeta mark != %s oifname != \"%s\" %s daddr %s meta l4proto { tcp, udp } th dport 53 counter drop\n",
			mark, tun, (index($1, ":") ? "ip6" : "ip"), $1
	}')

	# Only the chosen devices and the answers to the outside pass. The address of the card is looked at again here, and
	# not only the mark: other packages use the same marks.
	direct=$(ways_list direct)
	outside=$(ways_list outside '"')
	ways_forward=""
	ways_output=""
	if [ -n "$direct" ]; then
		ways_forward="ether saddr { $direct } accept"
		ways_output=$(names_nft accept)
	fi
	if [ -n "$ways" ]; then
		ways_forward="$ways_forward
		ct direction reply ct mark & $WAY_BIT != 0 accept"
		ways_output="$ways_output
		ct direction reply ct mark & $WAY_BIT != 0 accept"
	fi
	if [ -n "$outside" ]; then
		ways_forward="$ways_forward
		iifname { $outside } ct direction original ct mark & $WAY_BIT != 0 accept"
	fi

	# One transaction: the old table goes and the new one comes at the same moment.
	# Protocols 4, 41 and 47 and the ports 1701 and 1723 carry the connection to the provider itself (DS-Lite, 6in4,
	# L2TP, PPTP). What is inside was already looked at on its way into them.
	nft -f - <<NFT || return 1
table inet $TABLE
delete table inet $TABLE
table inet $TABLE {
	chain forward_guard {
		type filter hook forward priority -10; policy accept;
		iifname "$tun_name" ct state established,related accept
		oifname "$tun_name" accept
		ip daddr { $PRIVATE4 } accept
		ip6 daddr { $PRIVATE6 } accept
		$ways_forward
		counter drop
	}

	chain output_guard {
		type filter hook output priority -10; policy accept;
		oifname "lo" accept
		oifname "$tun_name" accept
$dns_rules
		$mark_rule
		$ways_output
		ip daddr { $PRIVATE4, 224.0.0.0/4, 255.255.255.255 } accept
		ip6 daddr { $PRIVATE6, ff00::/8 } accept
		udp dport { 67, 68, 546, 547 } accept
		meta l4proto { igmp, icmpv6 } accept
		meta l4proto { 4, 41, 47 } accept
		udp dport 1701 accept
		tcp dport 1723 accept
		counter drop
	}
}
NFT
}

fw4_loaded() {
	nft list table inet fw4 >/dev/null 2>&1
}

fw4_has_tunnel() {
	nft list chain inet fw4 input 2>/dev/null | grep -qF "$NOTE"
}

fw4_reload() {
	"${PWB_FW4:-fw4}" -q reload >/dev/null 2>&1 || true
}

# Puts the tunnel beside the internet devices in every zone that holds one of them. $1 is 1 when the tunnel is there.
# Without it only the port for the names of the devices that go directly is needed.
fw4_update() {
	fw4_loaded || return 0          # The firewall is switched off, so nothing rejects the tunnel.
	[ "$1" = "1" ] || [ -n "$(ways_list names)" ] || [ -f "$RUN_DIR/fw4-input.nft" ] || return 0

	mkdir -p "$RUN_DIR"
	new_zone="$RUN_DIR/.zone.new"
	new_input="$RUN_DIR/.input.new"
	if [ "$1" = "1" ]; then
		zones=$(for dev in $(wan_devices); do
			"${PWB_FW4:-fw4}" -q device "$dev" 2>/dev/null || true
		done | awk '/^[A-Za-z0-9_]+$/ && !seen[$0]++')
		[ -n "$zones" ] || zones="wan"
		{
			printf 'table inet fw4 {\n'
			for zone in $zones; do
				printf '\tchain accept_to_%s { oifname "%s" counter accept comment "%s"; }\n' "$zone" "$tun_name" "$NOTE"
				printf '\tchain reject_to_%s { oifname "%s" counter reject comment "%s"; }\n' "$zone" "$tun_name" "$NOTE"
				printf '\tchain drop_to_%s { oifname "%s" counter drop comment "%s"; }\n' "$zone" "$tun_name" "$NOTE"
			done
			printf '}\n'
		} > "$new_zone"
	else
		cat "$RUN_DIR/fw4-zone.nft" > "$new_zone" 2>/dev/null || true
	fi
	# The core takes the connections of the home from the tunnel at its own address.
	{
		printf 'iifname "%s" ip saddr %s ip daddr %s meta l4proto tcp counter accept comment "%s"\n' \
			"$tun_name" "$TUN_NET4" "$TUN_NET4" "$NOTE"
		printf 'iifname "%s" ip6 saddr %s ip6 daddr %s meta l4proto tcp counter accept comment "%s"\n' \
			"$tun_name" "$TUN_NET6" "$TUN_NET6" "$NOTE"
		if [ -n "$(ways_list names)" ]; then
			printf 'ether saddr { %s } meta l4proto { tcp, udp } th dport %s ct status dnat counter accept comment "%s"\n' \
				"$(ways_list direct)" "$NAMES_PORT" "$NOTE"
		fi
		# A new start of the firewall also ends the shortcuts of open connections ("flow offloading"), which would keep
		# their old way. So a changed list of devices has to change this file.
		printf '# %s\n' "$(ways_list direct)"
	} > "$new_input"

	if fw4_has_tunnel && [ "$(cat "$new_zone" "$new_input")" = \
		"$(cat "$RUN_DIR/fw4-zone.nft" "$RUN_DIR/fw4-input.nft" 2>/dev/null || true)" ]; then
		rm -f "$new_zone" "$new_input"
		return 0
	fi
	mv -f "$new_zone" "$RUN_DIR/fw4-zone.nft"
	mv -f "$new_input" "$RUN_DIR/fw4-input.nft"
	fw4_reload
	fw4_has_tunnel
}

fw4_remove_tunnel() {
	chains=""
	if [ -f "$RUN_DIR/fw4-zone.nft" ]; then
		chains=$(awk '$1 == "chain" { print $2 }' "$RUN_DIR/fw4-zone.nft")
	fi
	rm -f "$RUN_DIR/fw4-zone.nft" "$RUN_DIR/fw4-input.nft"
	fw4_has_tunnel || return 0
	fw4_reload
	# A reload empties the chains that only this script needed and leaves them there.
	for chain in $chains; do
		if ! nft list chain inet fw4 "$chain" 2>/dev/null | awk 'NR > 2 && NF && $1 != "}" { found=1 } END { exit !found }'; then
			nft delete chain inet fw4 "$chain" >/dev/null 2>&1 || true
		fi
	done
}

read_arguments() {
	[ "$#" -ge 3 ] || die "usage: firewall.sh <apply|keep|check> <tun_name> <server_host> <kill_switch> [fwmark] [route_table]"
	tun_name="$1"
	server_clean="${2#\[}"
	server_clean="${server_clean%\]}"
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
}

# Brings everything into the state that fits the moment. With a tunnel: all traffic goes into it. Without one: nothing
# leaves (protection on) or everything goes as without a VPN (protection off). An empty server name lets the core look
# for a server.
cmd_apply() {
	read_arguments "$@"
	resolvers=$(provider_resolvers "$fwmark")
	ways=$(ways_text "$resolvers")
	: > "$RUN_DIR/on"

	if [ "$kill_switch" = "1" ]; then
		add_guard || die "failed to apply nftables table"
		printf '%s\n' "$server_clean" > "$RUN_DIR/server_guard"
	else
		nft delete table inet "$TABLE" >/dev/null 2>&1 || true
		rm -f "$RUN_DIR/server_guard"
	fi
	add_ways || die "failed to mark the ways around the tunnel"
	printf '%s\n' "$ways" > "$RUN_DIR/ways"

	up=0
	if tunnel_up "$tun_name"; then up=1; fi
	fw4_update "$up" || die "the firewall does not let the tunnel through"

	if [ "$up" = "0" ] && [ "$kill_switch" = "0" ]; then
		delete_all_rules
		flush_routes "$route_table"
		return 0
	fi

	ip -4 route replace unreachable default metric 4000 table "$route_table" || die "failed to add a route"
	if [ "$up" = "1" ]; then
		ip -4 route replace default dev "$tun_name" table "$route_table" || die "failed to add the route of the tunnel"
	fi
	if has_ipv6; then
		# Few servers have IPv6. An answer "unreachable" makes the devices take IPv4 at once.
		ip -6 route replace unreachable default metric 4000 table "$route_table" || die "failed to add an IPv6 route"
	fi

	for resolver in $resolvers; do
		case "$resolver" in
			*:*)
				if [ "$up" = "1" ]; then
					ip -6 route replace "$resolver" dev "$tun_name" table "$route_table" >/dev/null 2>&1 || true
				fi
				;;
		esac
	done
	printf '%s\n' "$resolvers" > "$RUN_DIR/resolvers"

	# Rules that are right stay as they are, so a new server or another choice of devices disturbs nothing at home.
	six=0
	if has_ipv6; then six=1; fi
	wanted="$fwmark $route_table $six"
	if [ "$wanted" != "$(cat "$RUN_DIR/rules" 2>/dev/null || true)" ] || ! rules_there -4 ||
		{ [ "$six" = "1" ] && ! rules_there -6; }; then
		delete_all_rules
		add_rules -4 "$fwmark" "$route_table" || die "failed to add ip rule"
		if [ "$six" = "1" ]; then
			add_rules -6 "$fwmark" "$route_table" || die "failed to add IPv6 rule"
		fi
		printf '%s\n' "$wanted" > "$RUN_DIR/rules"
	fi
	wanted=$(printf '%s\n%s\n' "$resolvers" "$ways")
	if [ ! -f "$RUN_DIR/extra" ] || [ "$wanted" != "$(cat "$RUN_DIR/extra")" ]; then
		delete_rules "$PREF_DNS" "$PREF_OWN"
		add_own_rules
		for resolver in $resolvers; do
			family="-4"
			case "$resolver" in *:*) family="-6" ;; esac
			for proto in udp tcp; do
				# "0/mark" means "without the mark". The word "not" would turn the whole rule around.
				ip "$family" rule add fwmark "0/$fwmark" iif lo to "$resolver" ipproto "$proto" dport 53 \
					lookup "$route_table" pref "$PREF_DNS" >/dev/null 2>&1 || true
			done
		done
		printf '%s\n' "$wanted" > "$RUN_DIR/extra"
	fi
}

# The same for the watcher. "remove" takes the mark away, so a watcher that comes a moment later changes nothing.
cmd_keep() {
	[ -e "$RUN_DIR/on" ] || return 0
	cmd_apply "$@"
}

# Does everything fit the moment? The core may have started anew, the provider may have given other name servers, and
# another program may have emptied the firewall.
cmd_check() {
	read_arguments "$@"
	guard=0
	nft list table inet "$TABLE" >/dev/null 2>&1 && guard=1
	[ "$guard" = "$kill_switch" ] || return 1
	if [ "$kill_switch" = "1" ]; then
		[ "$server_clean" = "$(cat "$RUN_DIR/server_guard" 2>/dev/null || true)" ] || return 1
	fi
	resolvers=$(provider_resolvers "$fwmark")
	ways=$(ways_text "$resolvers")
	[ "$ways" = "$(cat "$RUN_DIR/ways" 2>/dev/null || true)" ] || return 1
	if [ -n "$ways" ]; then
		nft list table inet "$WAYS" >/dev/null 2>&1 || return 1
		[ -z "$(ways_list names)" ] || ! fw4_loaded || fw4_has_tunnel || return 1
	fi
	up=0
	if tunnel_up "$tun_name"; then up=1; fi
	if [ "$kill_switch" = "1" ] || [ "$up" = "1" ]; then
		[ "$resolvers" = "$(cat "$RUN_DIR/resolvers" 2>/dev/null || true)" ] || return 1
	fi
	if [ "$up" = "0" ]; then
		if [ "$kill_switch" = "1" ]; then
			rules_there -4 && { ! has_ipv6 || rules_there -6; }
		else
			[ -z "$(ip -4 rule show pref "$PREF_TUNNEL" 2>/dev/null || true)" ]
		fi
		return
	fi
	rules_there -4 || return 1
	if has_ipv6; then rules_there -6 || return 1; fi
	route_has_tun "$route_table" "$tun_name" || return 1
	! fw4_loaded || fw4_has_tunnel
}

cmd_remove() {
	if [ "$#" -ge 1 ]; then
		fwmark="$1"
	else
		fwmark=$(uci -q get proxy_workbench_vpn.main.fwmark 2>/dev/null || true)
		printf '%s' "$fwmark" | awk '/^(0[xX][0-9a-fA-F]+|[0-9]+)$/ && length($0) <= 10 { ok=1 } END { exit (ok ? 0 : 1) }' || fwmark="$DEFAULT_FWMARK"
	fi
	if [ "$#" -ge 2 ]; then
		route_table="$2"
	else
		route_table=$(uci -q get proxy_workbench_vpn.main.route_table 2>/dev/null || true)
		case "$route_table" in ''|0*|*[!0-9]*|????*) route_table="$DEFAULT_TABLE" ;; esac
		if [ "$route_table" -lt 1 ] || [ "$route_table" -gt 252 ]; then
			route_table="$DEFAULT_TABLE"
		fi
	fi
	validate_fwmark "$fwmark"
	validate_route_table "$route_table"

	rm -f "$RUN_DIR/on" "$RUN_DIR/resolvers" "$RUN_DIR/ways" "$RUN_DIR/server_guard"
	nft delete table inet "$TABLE" >/dev/null 2>&1 || true
	nft delete table inet "$WAYS" >/dev/null 2>&1 || true
	delete_all_rules
	flush_routes "$route_table"
	fw4_remove_tunnel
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

[ "$#" -ge 1 ] || die "usage: firewall.sh <apply|keep|check|remove|status|resolvers|names> ..."
sub="$1"
shift
case "$sub" in
	apply) take_lock; cmd_apply "$@" ;;
	keep) take_lock; cmd_keep "$@" ;;
	check) cmd_check "$@" ;;
	remove) take_lock; cmd_remove "$@" ;;
	status) cmd_status ;;
	resolvers) provider_resolvers "${1:-$DEFAULT_FWMARK}" ;;
	names) [ -n "$(direct_devices)" ] && names_possible && printf '%s\n' "$NAMES_PORT" ;;
	*) die "unknown subcommand" ;;
esac
