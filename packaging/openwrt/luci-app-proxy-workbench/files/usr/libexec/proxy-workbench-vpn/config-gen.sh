#!/bin/sh
# Generate sing-box JSON or mihomo YAML config from a single validated proxy URI.
# Never prints passwords, UUIDs, or keys. Always enforces TLS certificate verification.
#
# With "-" instead of a URI the link is read from the standard input. The arguments of a command can be read by every
# program on the router, so the link also goes to awk through the environment and never as an argument.
#
# With the word "direct" instead of a URI the core gets no tunnel and no server. It only opens the local port and sends
# what comes there straight out, with the mark that the drop protection lets through. The router fetches the server list
# that way while everything else is blocked.
#
# The last argument is a name server for the names of the servers themselves. Without it 1.1.1.1 is asked over HTTPS.
# With PWB_TUNNEL=0 the core only opens the local port: a server can then be tried while another one is in use.
#
# The exit code says why a link cannot be used: 2 not understood, 3 a kind that the core does not have, 4 the link
# switches off the check of the certificate, 5 an address of the home network.
set -eu

MAX_URI_LEN=4096
# The addresses of the tunnel, the same as in firewall.sh.
TUN_ADDR4="198.19.0.1"
TUN_ADDR6="fdfe:dcba:9876::1/126"

die() {
	printf '%s\n' "config-gen: $1" >&2
	case "${2:-2}" in
		3|4|5) exit "$2" ;;
		*) exit 2 ;;
	esac
}

[ "$#" -eq 6 ] || [ "$#" -eq 7 ] ||
	die "usage: config-gen.sh <sing-box|mihomo> <uri|-|direct> <probe_port> <tun_name> <fwmark> <out_file> [resolver]"
engine="$1"
uri="$2"
probe_port="$3"
tun_name="$4"
fwmark_raw="$5"
out_file="$6"
resolver="${7:-}"
ntp_server="${PWB_NTP_SERVER:-}"
with_tunnel="${PWB_TUNNEL:-1}"

case "$engine" in
	sing-box|mihomo) ;;
	*) die "unsupported core" ;;
esac

case "$probe_port" in
	''|0*|*[!0-9]*|??????*) die "invalid probe port" ;;
esac
[ "$probe_port" -ge 1024 ] && [ "$probe_port" -le 65535 ] || die "probe port out of range"

printf '%s' "$tun_name" | awk '/^[A-Za-z0-9_-]+$/ && length($0) <= 15 { ok=1 } END { exit (ok ? 0 : 1) }' \
	|| die "invalid tun interface name"

printf '%s' "$fwmark_raw" | awk '/^(0[xX][0-9a-fA-F]+|[0-9]+)$/ && length($0) <= 10 { ok=1 } END { exit (ok ? 0 : 1) }' \
	|| die "invalid fwmark"
case "$fwmark_raw" in
	0x*|0X*)
		fwmark_dec=$(printf '%d' "$fwmark_raw" 2>/dev/null || true)
		;;
	*)
		fwmark_dec="$fwmark_raw"
		;;
esac
case "$fwmark_dec" in
	''|*[!0-9]*) die "invalid numeric fwmark" ;;
esac
[ "$fwmark_dec" -ge 1 ] && [ "$fwmark_dec" -le 2147483647 ] || die "fwmark out of range"

if [ -n "$resolver" ]; then
	printf '%s' "$resolver" | awk '/^[0-9a-fA-F:.]+$/ && length($0) <= 45 { ok=1 } END { exit (ok ? 0 : 1) }' \
		|| die "invalid name server"
fi
if [ -n "$ntp_server" ]; then
	printf '%s' "$ntp_server" | awk '/^[A-Za-z0-9.:-]+$/ && length($0) <= 253 { ok=1 } END { exit (ok ? 0 : 1) }' \
		|| die "invalid time server"
fi

# A tunnel with an IPv6 address does not start on a router without IPv6.
tun6=""
if [ "$(cat "${PWB_IPV6_OFF_FILE:-/proc/sys/net/ipv6/conf/default/disable_ipv6}" 2>/dev/null || echo 1)" = "0" ]; then
	tun6="$TUN_ADDR6"
fi

write_out() {
	out_dir=$(dirname "$out_file")
	mkdir -p "$out_dir"
	umask 077
	tmp_out=$(mktemp "$out_dir/.pwb-cfg.XXXXXX")
	trap 'rm -f "$tmp_out"' EXIT HUP INT TERM
	cat > "$tmp_out"
	chmod 0600 "$tmp_out"
	mv -f "$tmp_out" "$out_file"
	trap - EXIT HUP INT TERM
}

if [ -n "$resolver" ]; then
	boot_json="{ \"type\": \"udp\", \"tag\": \"boot-dns\", \"server\": \"$resolver\" }"
	boot_yaml="$resolver"
	case "$resolver" in *:*) boot_yaml="[$resolver]" ;; esac
else
	boot_json='{ "type": "https", "tag": "boot-dns", "server": "1.1.1.1" }'
	boot_yaml="https://1.1.1.1/dns-query"
fi

if [ "$uri" = "direct" ]; then
	if [ "$engine" = "sing-box" ]; then
		ntp_json=""
		if [ -n "$ntp_server" ]; then
			ntp_json="
  \"ntp\": { \"enabled\": true, \"server\": \"$ntp_server\", \"interval\": \"30m\", \"write_to_system\": true },"
		fi
		write_out <<EOF
{
  "log": { "level": "fatal", "timestamp": false },
  "dns": { "servers": [ $boot_json ], "final": "boot-dns", "strategy": "prefer_ipv4" },$ntp_json
  "inbounds": [ { "type": "mixed", "tag": "probe-in", "listen": "127.0.0.1", "listen_port": $probe_port } ],
  "outbounds": [ { "type": "direct", "tag": "direct" } ],
  "route": {
    "auto_detect_interface": true,
    "default_mark": $fwmark_dec,
    "default_domain_resolver": "boot-dns",
    "final": "direct"
  }
}
EOF
	else
		ntp_yaml=""
		if [ -n "$ntp_server" ]; then
			ntp_yaml="
ntp:
  enable: true
  server: \"$ntp_server\"
  port: 123
  interval: 30
  write-to-system: true"
		fi
		write_out <<EOF
mixed-port: $probe_port
bind-address: "127.0.0.1"
allow-lan: false
mode: direct
log-level: silent
ipv6: true
routing-mark: $fwmark_dec$ntp_yaml
dns:
  enable: true
  ipv6: true
  enhanced-mode: redir-host
  nameserver:
    - "$boot_yaml"
EOF
	fi
	exit 0
fi

if [ "$uri" = "-" ]; then
	uri=""
	IFS= read -r uri || [ -n "$uri" ] || die "no link"
fi
uri_len=$(printf '%s' "$uri" | wc -c | tr -d ' \t\r\n')
[ "$uri_len" -gt 5 ] && [ "$uri_len" -le "$MAX_URI_LEN" ] || die "URI length out of bounds"

# Reject control characters, CR, LF, backslash, quotes, and spaces in raw URI.
PWB_TEXT="$uri" LC_ALL=C awk 'BEGIN {
	u = ENVIRON["PWB_TEXT"]
	sq = sprintf("%c", 39)
	for (i = 1; i <= length(u); i++) {
		c = substr(u, i, 1)
		if (c == "\n" || c == "\r" || c == "\t" || c == "\"" || c == "\\" || c == sq || c == " ") exit 1
		if (c ~ /[[:cntrl:]]/) exit 1
	}
}' || die "unsafe characters in URI"

url_decode() {
	PWB_TEXT="$1" LC_ALL=C awk 'BEGIN {
		s = ENVIRON["PWB_TEXT"]
		out = ""
		len = length(s)
		hex = "0123456789abcdef"
		for (i = 1; i <= len; i++) {
			c = substr(s, i, 1)
			if (c == "%" && i + 2 <= len) {
				h1 = index(hex, tolower(substr(s, i + 1, 1))) - 1
				h2 = index(hex, tolower(substr(s, i + 2, 1))) - 1
				if (h1 >= 0 && h2 >= 0) {
					code = h1 * 16 + h2
					if (code < 32 || code == 127) exit 1
					out = out sprintf("%c", code)
					i += 2
					continue
				}
			}
			out = out c
		}
		print out
	}'
}

check_safe_field() {
	PWB_TEXT="$1" LC_ALL=C awk 'BEGIN {
		s = ENVIRON["PWB_TEXT"]
		if (length(s) > 1024) exit 1
		for (i = 1; i <= length(s); i++) {
			c = substr(s, i, 1)
			if (c == "\n" || c == "\r" || c == "\t" || c == "\"" || c == "\\" || c ~ /[[:cntrl:]]/) exit 1
		}
	}' || die "unsafe characters in field"
}

check_host_not_private() {
	h=$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')
	h="${h#\[}"
	h="${h%\]}"
	[ -n "$h" ] || die "empty host"
	awk -v h="$h" 'BEGIN {
		if (length(h) > 253) exit 1
		if (h == "localhost" || h ~ /\.localhost$/ || h ~ /\.local$/) exit 5
		if (h ~ /^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$/) {
			n = split(h, o, ".")
			if (n != 4) exit 1
			for (i = 1; i <= 4; i++) {
				if (o[i] + 0 < 0 || o[i] + 0 > 255) exit 1
			}
			a = o[1] + 0; b = o[2] + 0
			if (a == 0 || a == 10 || a == 127) exit 5
			if (a == 169 && b == 254) exit 5
			if (a == 172 && b >= 16 && b <= 31) exit 5
			if (a == 192 && b == 168) exit 5
			if (a == 100 && b >= 64 && b <= 127) exit 5
			if (a >= 224) exit 5
		} else if (index(h, ":") > 0) {
			if (h !~ /^[0-9a-f:]+$/) exit 1
			if (h ~ /:::/) exit 1
			if (h ~ /^:[^:]/ || h ~ /[^:]:$/) exit 1
			d = index(h, "::")
			if (d > 0) {
				left_s = substr(h, 1, d - 1)
				right_s = substr(h, d + 2)
				if (index(right_s, "::") > 0) exit 1
				nl = (left_s == "") ? 0 : split(left_s, lh, ":")
				nr = (right_s == "") ? 0 : split(right_s, rh, ":")
				if (nl + nr >= 8) exit 1
				for (i = 1; i <= nl; i++) {
					if (length(lh[i]) < 1 || length(lh[i]) > 4) exit 1
					g[i] = lh[i]
				}
				for (i = nl + 1; i <= 8 - nr; i++) g[i] = "0"
				for (i = 1; i <= nr; i++) {
					if (length(rh[i]) < 1 || length(rh[i]) > 4) exit 1
					g[8 - nr + i] = rh[i]
				}
			} else {
				ng = split(h, g, ":")
				if (ng != 8) exit 1
				for (i = 1; i <= 8; i++) {
					if (length(g[i]) < 1 || length(g[i]) > 4) exit 1
				}
			}
			hex = "0123456789abcdef"
			for (i = 1; i <= 8; i++) {
				v = 0
				for (j = 1; j <= length(g[i]); j++) {
					v = v * 16 + index(hex, substr(g[i], j, 1)) - 1
				}
				gn[i] = v
			}
			if (gn[1] == 0 && gn[2] == 0 && gn[3] == 0 && gn[4] == 0 && gn[5] == 0 && gn[6] == 0 && gn[7] == 0 && (gn[8] == 0 || gn[8] == 1)) exit 5
			if (gn[1] >= 64512 && gn[1] <= 65023) exit 5
			if (gn[1] >= 65024 && gn[1] <= 65279) exit 5
			if (gn[1] >= 65280) exit 5
			if (gn[1] == 0 && gn[2] == 0 && gn[3] == 0 && gn[4] == 0 && gn[5] == 0 && gn[6] == 65535) {
				a = int(gn[7] / 256); b = gn[7] % 256
				if (a == 0 || a == 10 || a == 127) exit 5
				if (a == 169 && b == 254) exit 5
				if (a == 172 && b >= 16 && b <= 31) exit 5
				if (a == 192 && b == 168) exit 5
				if (a == 100 && b >= 64 && b <= 127) exit 5
				if (a >= 224) exit 5
			}
		} else {
			if (h !~ /^[a-z0-9.-]+$/ || h ~ /^\./ || h ~ /\.$/ || h ~ /\.\./) exit 1
		}
	}' || die "disallowed or invalid server host" "$?"
}

check_port() {
	p="$1"
	case "$p" in
		''|0*|*[!0-9]*|??????*) die "invalid server port" ;;
	esac
	[ "$p" -ge 1 ] && [ "$p" -le 65535 ] || die "server port out of range"
}

query_get() {
	q="$1"
	key="$2"
	PWB_TEXT="$q" awk -v k="$key" 'BEGIN {
		n = split(ENVIRON["PWB_TEXT"], parts, "&")
		for (i = 1; i <= n; i++) {
			eq = index(parts[i], "=")
			if (eq > 0) {
				pk = tolower(substr(parts[i], 1, eq - 1))
				if (pk == tolower(k)) {
					print substr(parts[i], eq + 1)
					exit 0
				}
			}
		}
	}'
}

check_no_insecure() {
	q="$1"
	for flag in allowinsecure insecure skip-cert-verify allow_insecure; do
		val=$(query_get "$q" "$flag" | tr '[:upper:]' '[:lower:]')
		case "$val" in
			1|true|yes|on) die "insecure TLS option rejected" 4 ;;
		esac
	done
}

sanitize_label() {
	raw="$1"
	dec=$(url_decode "$raw" 2>/dev/null || printf '%s' "$raw")
	printf '%s' "$dec" | LC_ALL=C tr -cd 'A-Za-z0-9 ._()-' | awk '{ gsub(/ +/, " "); sub(/^ /, ""); sub(/ $/, ""); print substr($0, 1, 64) }'
}

# Split scheme://rest#frag
scheme=$(printf '%s' "$uri" | awk '{ i = index($0, "://"); if (i < 2) exit 1; print tolower(substr($0, 1, i - 1)) }') \
	|| die "missing URI scheme"
rest="${uri#*://}"
frag=""
case "$rest" in
	*#*)
		frag="${rest#*#}"
		rest="${rest%%#*}"
		;;
esac
query=""
case "$rest" in
	*\?*)
		query="${rest#*\?}"
		rest="${rest%%\?*}"
		;;
esac
# Strip optional path segment after authority.
rest="${rest%%/*}"

check_no_insecure "$query"

case "$scheme" in
	trojan|vless|ss|hysteria2) ;;
	hy2) scheme="hysteria2" ;;
	vmess|ssr|hysteria|tuic|anytls|wireguard|wg|awg|ssh|socks|socks5|naive*|mierus|juicity|hysteria2+*|hy2+*) die "unsupported scheme" 3 ;;
	*) die "not a link of a server" ;;
esac

case "$rest" in
	*@*)
		userinfo="${rest%@*}"
		hostport="${rest##*@}"
		;;
	*)
		die "missing user credentials in URI"
		;;
esac

# Split host:port (supports bracketed IPv6).
case "$hostport" in
	\[*\]:*)
		host="${hostport#\[}"
		host="${host%%\]:*}"
		port="${hostport##*\]:}"
		;;
	*:*)
		host="${hostport%:*}"
		port="${hostport##*:}"
		;;
	*)
		die "missing server port in URI"
		;;
esac

check_host_not_private "$host"
check_port "$port"

sni_raw=$(query_get "$query" "sni")
[ -n "$sni_raw" ] || sni_raw=$(query_get "$query" "peer")
sni=""
if [ -n "$sni_raw" ]; then
	sni=$(url_decode "$sni_raw")
	check_safe_field "$sni"
	printf '%s' "$sni" | awk '/^[A-Za-z0-9._-]+$/ { ok=1 } END { exit (ok ? 0 : 1) }' || die "invalid sni"
else
	sni="$host"
fi

fp_raw=$(query_get "$query" "fp")
fp="chrome"
if [ -n "$fp_raw" ]; then
	fp_dec=$(printf '%s' "$fp_raw" | tr '[:upper:]' '[:lower:]')
	case "$fp_dec" in
		chrome|firefox|edge|safari|ios|android|random|randomized) fp="$fp_dec" ;;
		*) die "unsupported TLS fingerprint" 3 ;;
	esac
fi

pbk_raw=$(query_get "$query" "pbk")
sid_raw=$(query_get "$query" "sid")
flow_raw=$(query_get "$query" "flow")
type_raw=$(query_get "$query" "type" | tr '[:upper:]' '[:lower:]')
[ -n "$type_raw" ] || type_raw="tcp"

if [ -n "$pbk_raw" ]; then
	printf '%s' "$pbk_raw" | awk '/^[A-Za-z0-9_-]+$/ && length($0) >= 32 && length($0) <= 64 { ok=1 } END { exit (ok ? 0 : 1) }' \
		|| die "invalid reality public key"
fi
if [ -n "$sid_raw" ]; then
	printf '%s' "$sid_raw" | awk '/^[0-9a-fA-F]+$/ && length($0) <= 16 { ok=1 } END { exit (ok ? 0 : 1) }' \
		|| die "invalid reality short id"
fi

secret=""
ss_method=""
ss_pass=""

case "$scheme" in
	trojan|hysteria2)
		secret=$(url_decode "$userinfo")
		[ -n "$secret" ] || die "empty password"
		check_safe_field "$secret"
		;;
	vless)
		secret=$(url_decode "$userinfo")
		printf '%s' "$secret" | awk '/^[A-Za-z0-9-]+$/ && length($0) >= 8 && length($0) <= 64 { ok=1 } END { exit (ok ? 0 : 1) }' \
			|| die "invalid vless uuid"
		sec_mode=$(query_get "$query" "security" | tr '[:upper:]' '[:lower:]')
		if [ -z "$sec_mode" ] && [ -n "$pbk_raw" ]; then
			sec_mode="reality"
		fi
		case "$sec_mode" in
			tls|reality) ;;
			*) die "vless requires tls or reality" 3 ;;
		esac
		if [ "$sec_mode" = "reality" ] && [ -z "$pbk_raw" ]; then
			die "reality requires pbk"
		fi
		;;
	ss)
		[ -z "$(query_get "$query" "plugin")" ] || die "unsupported shadowsocks plugin" 3
		ui_decoded="$userinfo"
		case "$ui_decoded" in
			*:*)
				ss_method=$(url_decode "${ui_decoded%%:*}")
				ss_pass=$(url_decode "${ui_decoded#*:}")
				;;
			*)
				ui_dec=$(url_decode "$ui_decoded") || die "invalid ss userinfo"
				case "$ui_dec" in
					*:*)
						ss_method="${ui_dec%%:*}"
						ss_pass="${ui_dec#*:}"
						;;
					*)
						# Decode base64url / base64 userinfo.
						b64=$(printf '%s' "$ui_dec" | tr '_-' '/+')
						rem=$(( ${#b64} % 4 ))
						[ "$rem" -ne 1 ] || die "invalid ss base64 userinfo"
						[ "$rem" -eq 2 ] && b64="${b64}=="
						[ "$rem" -eq 3 ] && b64="${b64}="
						command -v openssl >/dev/null 2>&1 || die "openssl required to decode ss URI"
						plain=$(printf '%s' "$b64" | openssl base64 -d -A 2>/dev/null) || die "invalid ss base64 userinfo"
						case "$plain" in
							*:*)
								ss_method="${plain%%:*}"
								ss_pass="${plain#*:}"
								;;
							*) die "invalid ss credentials" ;;
						esac
						;;
				esac
				;;
		esac
		case "$ss_method" in
			aes-128-gcm|aes-256-gcm|chacha20-ietf-poly1305|2022-blake3-aes-128-gcm|2022-blake3-aes-256-gcm) ;;
			*) die "unsupported or weak ss cipher" 3 ;;
		esac
		[ -n "$ss_pass" ] || die "empty ss password"
		check_safe_field "$ss_pass"
		;;
	*)
		die "unsupported scheme" 3
		;;
esac

# What is not written into the config below must not pass here: such a server would only cost time.
case "$scheme:$type_raw" in
	*:tcp|vless:ws) ;;
	*) die "unsupported transport type" 3 ;;
esac
obfs_pass=""
cert_pin=""
if [ "$scheme" = "hysteria2" ]; then
	case "$(query_get "$query" "obfs")" in
		'') ;;
		salamander)
			obfs_pass=$(url_decode "$(query_get "$query" "obfs-password")")
			[ -n "$obfs_pass" ] || die "empty obfuscation password"
			check_safe_field "$obfs_pass"
			;;
		*) die "unsupported obfuscation" 3 ;;
	esac
	# A server with a certificate of its own. mihomo compares the fingerprint, sing-box cannot.
	pin_raw=$(query_get "$query" "pinSHA256")
	cert_pin=""
	if [ -n "$pin_raw" ]; then
		cert_pin=$(url_decode "$pin_raw") || die "invalid certificate fingerprint"
		cert_pin=$(printf '%s' "$cert_pin" | tr '[:upper:]' '[:lower:]')
		cert_pin="${cert_pin#sha256:}"
		cert_pin=$(printf '%s' "$cert_pin" | tr -d ':-')
	fi
	if [ -n "$cert_pin" ]; then
		[ "$engine" = "mihomo" ] || die "sing-box cannot compare a certificate with its fingerprint" 3
		printf '%s' "$cert_pin" | awk '/^[0-9a-f]+$/ && length($0) == 64 { ok=1 } END { exit (ok ? 0 : 1) }' \
			|| die "invalid certificate fingerprint"
	fi
fi

ws_path=""
ws_host=""
if [ "$type_raw" = "ws" ]; then
	ws_path_raw=$(query_get "$query" "path")
	if [ -n "$ws_path_raw" ]; then
		ws_path=$(url_decode "$ws_path_raw") || die "invalid ws path"
	else
		ws_path="/"
	fi
	check_safe_field "$ws_path"
	ws_host_raw=$(query_get "$query" "host")
	if [ -n "$ws_host_raw" ]; then
		ws_host=$(url_decode "$ws_host_raw") || die "invalid ws host"
	else
		ws_host="$sni"
	fi
	check_safe_field "$ws_host"
fi

# YAML single-quote helper: reject quotes already checked by check_safe_field; wrap safely.
yaml_q() {
	printf '"%s"' "$1"
}

if [ "$engine" = "sing-box" ]; then
	case "$scheme" in
		trojan)
			outbound=$(cat <<EOF
    {
      "type": "trojan",
      "tag": "proxy",
      "server": "$host",
      "server_port": $port,
      "password": "$secret",
      "tls": {
        "enabled": true,
        "server_name": "$sni",
        "insecure": false,
        "utls": { "enabled": true, "fingerprint": "$fp" }
      }
    }
EOF
)
			;;
		vless)
			reality_json=""
			if [ -n "$pbk_raw" ]; then
				reality_json=$(printf ',\n        "reality": { "enabled": true, "public_key": "%s", "short_id": "%s" }' "$pbk_raw" "$sid_raw")
			fi
			flow_json=""
			if [ -n "$flow_raw" ]; then
				check_safe_field "$flow_raw"
				flow_json=$(printf ',\n      "flow": "%s"' "$flow_raw")
			fi
			transport_json=""
			if [ "$type_raw" = "ws" ]; then
				transport_json=$(printf ',\n      "transport": { "type": "ws", "path": "%s", "headers": { "Host": "%s" } }' "$ws_path" "$ws_host")
			fi
			outbound=$(cat <<EOF
    {
      "type": "vless",
      "tag": "proxy",
      "server": "$host",
      "server_port": $port,
      "uuid": "$secret"$flow_json,
      "tls": {
        "enabled": true,
        "server_name": "$sni",
        "insecure": false,
        "utls": { "enabled": true, "fingerprint": "$fp" }$reality_json
      }$transport_json
    }
EOF
)
			;;
		ss)
			outbound=$(cat <<EOF
    {
      "type": "shadowsocks",
      "tag": "proxy",
      "server": "$host",
      "server_port": $port,
      "method": "$ss_method",
      "password": "$ss_pass"
    }
EOF
)
			;;
		hysteria2)
			obfs_json=""
			if [ -n "$obfs_pass" ]; then
				obfs_json=$(printf ',\n      "obfs": { "type": "salamander", "password": "%s" }' "$obfs_pass")
			fi
			outbound=$(cat <<EOF
    {
      "type": "hysteria2",
      "tag": "proxy",
      "server": "$host",
      "server_port": $port,
      "password": "$secret"$obfs_json,
      "tls": {
        "enabled": true,
        "server_name": "$sni",
        "insecure": false
      }
    }
EOF
)
			;;
	esac

	tun6_json=""
	[ -z "$tun6" ] || tun6_json=", \"$tun6\""
	tun_json=""
	if [ "$with_tunnel" = "1" ]; then
		tun_json=$(cat <<EOF
,
    {
      "type": "tun",
      "tag": "tun-in",
      "interface_name": "$tun_name",
      "address": ["$TUN_ADDR4/30"$tun6_json],
      "mtu": 1500,
      "auto_route": false,
      "strict_route": false,
      "stack": "system"
    }
EOF
)
	fi
	# The log stays silent: it would name the sites that people open. IPv6 answers are left out, few servers have it.
	write_out <<EOF
{
  "log": { "level": "fatal", "timestamp": false },
  "dns": {
    "servers": [
      { "type": "https", "tag": "remote-dns", "server": "1.1.1.1", "detour": "proxy" },
      $boot_json
    ],
    "final": "remote-dns",
    "strategy": "ipv4_only"
  },
  "inbounds": [
    {
      "type": "mixed",
      "tag": "probe-in",
      "listen": "127.0.0.1",
      "listen_port": $probe_port
    }$tun_json
  ],
  "outbounds": [
$outbound,
    { "type": "direct", "tag": "direct" }
  ],
  "route": {
    "auto_detect_interface": true,
    "default_mark": $fwmark_dec,
    "default_domain_resolver": { "server": "boot-dns", "strategy": "prefer_ipv4" },
    "final": "proxy",
    "rules": [
      { "action": "sniff" },
      { "protocol": "dns", "action": "hijack-dns" },
      { "ip_is_private": true, "outbound": "direct" }
    ]
  }
}
EOF
else
	case "$scheme" in
		trojan)
			proxy_yaml=$(cat <<EOF
  - name: "proxy"
    type: trojan
    server: $(yaml_q "$host")
    port: $port
    password: $(yaml_q "$secret")
    sni: $(yaml_q "$sni")
    skip-cert-verify: false
    client-fingerprint: $(yaml_q "$fp")
    udp: true
EOF
)
			;;
		vless)
			reality_yaml=""
			if [ -n "$pbk_raw" ]; then
				reality_yaml=$(printf '\n    reality-opts:\n      public-key: "%s"\n      short-id: "%s"' "$pbk_raw" "$sid_raw")
			fi
			flow_yaml=""
			if [ -n "$flow_raw" ]; then
				check_safe_field "$flow_raw"
				flow_yaml=$(printf '\n    flow: "%s"' "$flow_raw")
			fi
			ws_yaml=""
			if [ "$type_raw" = "ws" ]; then
				ws_yaml=$(printf '\n    network: ws\n    ws-opts:\n      path: "%s"\n      headers:\n        Host: "%s"' "$ws_path" "$ws_host")
			fi
			proxy_yaml=$(cat <<EOF
  - name: "proxy"
    type: vless
    server: $(yaml_q "$host")
    port: $port
    uuid: $(yaml_q "$secret")
    tls: true
    servername: $(yaml_q "$sni")
    skip-cert-verify: false
    client-fingerprint: $(yaml_q "$fp")
    udp: true$flow_yaml$reality_yaml$ws_yaml
EOF
)
			;;
		ss)
			proxy_yaml=$(cat <<EOF
  - name: "proxy"
    type: ss
    server: $(yaml_q "$host")
    port: $port
    cipher: $(yaml_q "$ss_method")
    password: $(yaml_q "$ss_pass")
    udp: true
EOF
)
			;;
		hysteria2)
			obfs_yaml=""
			if [ -n "$obfs_pass" ]; then
				obfs_yaml=$(printf '\n    obfs: salamander\n    obfs-password: "%s"' "$obfs_pass")
			fi
			[ -z "$cert_pin" ] || obfs_yaml=$(printf '%s\n    fingerprint: "%s"' "$obfs_yaml" "$cert_pin")
			proxy_yaml=$(cat <<EOF
  - name: "proxy"
    type: hysteria2
    server: $(yaml_q "$host")
    port: $port
    password: $(yaml_q "$secret")
    sni: $(yaml_q "$sni")
    skip-cert-verify: false$obfs_yaml
EOF
)
			;;
	esac

	# mihomo takes the address of the tunnel from the fake range, although no fake addresses are given out.
	tun6_yaml="[]"
	[ -z "$tun6" ] || tun6_yaml="[ \"$tun6\" ]"
	tun_enable="true"
	[ "$with_tunnel" = "1" ] || tun_enable="false"
	write_out <<EOF
mixed-port: $probe_port
bind-address: "127.0.0.1"
allow-lan: false
mode: rule
log-level: silent
ipv6: true
routing-mark: $fwmark_dec
dns:
  enable: true
  ipv6: false
  enhanced-mode: redir-host
  fake-ip-range: $TUN_ADDR4/16
  nameserver:
    - "https://1.1.1.1/dns-query#proxy"
  proxy-server-nameserver:
    - "$boot_yaml"
tun:
  enable: $tun_enable
  device: $(yaml_q "$tun_name")
  stack: system
  mtu: 1500
  inet6-address: $tun6_yaml
  dns-hijack:
    - "any:53"
    - "tcp://any:53"
  auto-route: false
  auto-detect-interface: false
proxies:
$proxy_yaml
rules:
  - IP-CIDR,10.0.0.0/8,DIRECT,no-resolve
  - IP-CIDR,127.0.0.0/8,DIRECT,no-resolve
  - IP-CIDR,169.254.0.0/16,DIRECT,no-resolve
  - IP-CIDR,172.16.0.0/12,DIRECT,no-resolve
  - IP-CIDR,192.168.0.0/16,DIRECT,no-resolve
  - IP-CIDR6,fc00::/7,DIRECT,no-resolve
  - IP-CIDR6,fe80::/10,DIRECT,no-resolve
  - MATCH,proxy
EOF
fi

label=$(sanitize_label "$frag")
[ -n "$label" ] || label="$host"
# The name as its owner has written it, in any language. Only what could break a line or a text in quotes is left out.
name=$(url_decode "$frag" 2>/dev/null | LC_ALL=C tr -d '\001-\037\177"\134' || true)
[ -n "$name" ] || name="$host"
printf 'host=%s\nport=%s\nscheme=%s\nlabel=%s\nname=%s\n' "$host" "$port" "$scheme" "$label" "$name"
