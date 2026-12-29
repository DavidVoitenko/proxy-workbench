#!/bin/sh
# Verify signed server lists and signed manifests with pinned Ed25519 keys.
# Pure POSIX sh + awk + openssl. Fail closed on every error.
set -eu

MAX_LIST_BYTES=2097152
MAX_MANIFEST_BYTES=262144
MAX_SIG_BYTES=512
DEFAULT_MAX_AGE=259200
KEY_DIR="${PWB_KEY_DIR:-/usr/share/proxy-workbench-vpn/keys}"

die() {
	printf '%s\n' "verify-list: $1" >&2
	exit 1
}

file_size() {
	wc -c < "$1" | tr -d ' \t\r\n'
}

# The BusyBox of OpenWrt has no od, so count the newlines in the last byte.
ends_with_newline() {
	[ "$(tail -c 1 "$1" | wc -l | tr -d ' \t\r\n')" = 1 ]
}

sha256_hex() {
	if command -v sha256sum >/dev/null 2>&1; then
		sha256sum "$1" | awk '{print tolower($1)}'
	elif command -v openssl >/dev/null 2>&1; then
		openssl dgst -sha256 "$1" | awk '{print tolower($NF)}'
	else
		die "missing sha256 tool"
	fi
}

check_regular_file() {
	path="$1"
	limit="$2"
	[ -e "$path" ] || die "missing file"
	[ ! -L "$path" ] || die "symlink rejected"
	[ -f "$path" ] || die "not a regular file"
	sz=$(file_size "$path")
	case "$sz" in
		''|*[!0-9]*) die "invalid file size" ;;
	esac
	[ "$sz" -le "$limit" ] || die "file exceeds size limit"
}

validate_rel_path() {
	rp="$1"
	case "$rp" in
		fresh.txt) return 0 ;;
		servers/[A-Z][A-Z].txt) return 0 ;;
		*) die "invalid list path" ;;
	esac
}

validate_manifest_entry_path() {
	mp="$1"
	case "$mp" in
		fresh.txt|opens.json|proxies.txt|report.json) return 0 ;;
		servers/[A-Z][A-Z].txt) return 0 ;;
		proxies/*.txt)
			base="${mp#proxies/}"
			case "$base" in
				''|.*|*/*|*..*) return 1 ;;
				*) return 0 ;;
			esac
			;;
		*) return 1 ;;
	esac
}

# Convert YYYY-MM-DDTHH:MM:SSZ to UTC Unix epoch using Howard Hinnant's civil-to-days formula.
iso_to_epoch() {
	ts="$1"
	awk -v ts="$ts" '
	BEGIN {
		if (ts !~ /^[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z$/) exit 1
		y = substr(ts, 1, 4) + 0
		m = substr(ts, 6, 2) + 0
		d = substr(ts, 9, 2) + 0
		hh = substr(ts, 12, 2) + 0
		mm = substr(ts, 15, 2) + 0
		ss = substr(ts, 18, 2) + 0
		if (m < 1 || m > 12 || d < 1 || d > 31 || hh > 23 || mm > 59 || ss > 59) exit 1
		y0 = y
		if (m <= 2) y0 = y0 - 1
		if (y0 >= 0) era = int(y0 / 400); else era = int((y0 - 399) / 400)
		yoe = y0 - era * 400
		if (m > 2) mp = m - 3; else mp = m + 9
		doy = int((153 * mp + 2) / 5) + d - 1
		doe = yoe * 365 + int(yoe / 4) - int(yoe / 100) + doy
		days = era * 146097 + doe - 719468
		print days * 86400 + hh * 3600 + mm * 60 + ss
	}'
}

verify_ed25519_sig() {
	msg_file="$1"
	sig_bin="$2"
	command -v openssl >/dev/null 2>&1 || die "openssl is required"
	[ -d "$KEY_DIR" ] || die "missing key directory"
	found_key=0
	for pem in "$KEY_DIR"/*.pem; do
		[ -f "$pem" ] && [ ! -L "$pem" ] || continue
		found_key=1
		if openssl pkeyutl -verify -pubin -inkey "$pem" -rawin -in "$msg_file" -sigfile "$sig_bin" >/dev/null 2>&1; then
			return 0
		fi
	done
	[ "$found_key" -eq 1 ] || die "no public keys found"
	die "signature verification failed"
}

check_b64_sig64() {
	sig_b64="$1"
	out_bin="$2"
	len=$(printf '%s' "$sig_b64" | wc -c | tr -d ' \t\r\n')
	[ "$len" -eq 88 ] || die "invalid signature length"
	printf '%s' "$sig_b64" | awk '
	/^[A-Za-z0-9+\/][A-Za-z0-9+\/]*==$/ && length($0) == 88 { ok=1 }
	END { exit (ok ? 0 : 1) }
	' || die "invalid signature encoding"
	printf '%s' "$sig_b64" | openssl base64 -d -A > "$out_bin" 2>/dev/null || die "signature base64 decode failed"
	sig_sz=$(file_size "$out_bin")
	[ "$sig_sz" -eq 64 ] || die "decoded signature must be 64 bytes"
}

atomic_write() {
	src="$1"
	dest="$2"
	dest_dir=$(dirname "$dest")
	mkdir -p "$dest_dir"
	tmp_out=$(mktemp "$dest_dir/.pwb-verify.XXXXXX")
	chmod 0644 "$tmp_out"
	cp "$src" "$tmp_out"
	mv -f "$tmp_out" "$dest"
}

cmd_verify_list() {
	[ "$#" -eq 3 ] || die "usage: verify-list <rel_path> <input_file> <output_file>"
	rel_path="$1"
	in_file="$2"
	out_file="$3"

	validate_rel_path "$rel_path"
	check_regular_file "$in_file" "$MAX_LIST_BYTES"

	work=$(mktemp -d "${TMPDIR:-/tmp}/pwb-verify.XXXXXX")
	trap 'rm -rf "$work"' EXIT HUP INT TERM

	# Extract first line without trailing LF. Reject CR inside header.
	first=$(sed -n '1p' "$in_file")
	[ -n "$first" ] || die "missing signed header"
	printf '%s' "$first" | awk '{ if (index($0, "\r") > 0) exit 1 }' || die "CR in header rejected"

	# Parse header strictly: # signed 1 <path> <time> <lines> <hashes> <sig>
	parsed=$(printf '%s\n' "$first" | awk -v expected_path="$rel_path" '
	{
		if (index($0, "  ") > 0 || substr($0, 1, 1) == " " || substr($0, length($0), 1) == " ") exit 1
		n = split($0, a, " ")
		if (n != 8) exit 1
		if (a[1] != "#" || a[2] != "signed" || a[3] != "1") exit 1
		if (a[4] != expected_path) exit 1
		if (a[5] !~ /^[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z$/) exit 1
		if (a[6] !~ /^[0-9]+$/ || length(a[6]) > 4) exit 1
		lines = a[6] + 0
		if (lines < 1 || lines > 9999) exit 1
		if (a[7] !~ /^[0-9a-f,]+$/) exit 1
		if (a[8] !~ /^[A-Za-z0-9+\/]+==$/ || length(a[8]) != 88) exit 1
		print a[5]
		print lines
		print a[7]
		print a[8]
	}') || die "malformed signed header"

	stamp=$(printf '%s\n' "$parsed" | sed -n '1p')
	block_lines=$(printf '%s\n' "$parsed" | sed -n '2p')
	hashes_csv=$(printf '%s\n' "$parsed" | sed -n '3p')
	sig_b64=$(printf '%s\n' "$parsed" | sed -n '4p')

	# Check timestamp freshness.
	made_epoch=$(iso_to_epoch "$stamp") || die "invalid header timestamp"
	now_epoch="${PWB_NOW:-$(date -u +%s)}"
	max_age="${PWB_MAX_AGE:-$DEFAULT_MAX_AGE}"
	case "$now_epoch" in ''|*[!0-9]*) die "invalid clock value" ;; esac
	case "$max_age" in ''|*[!0-9]*) die "invalid max age" ;; esac
	if [ "$now_epoch" -gt "$made_epoch" ]; then
		age=$((now_epoch - made_epoch))
		[ "$age" -le "$max_age" ] || die "signed list expired"
	fi

	# Verify Ed25519 signature over everything before the final space + signature.
	msg_prefix="${first% *}"
	printf '%s' "$msg_prefix" > "$work/msg"
	check_b64_sig64 "$sig_b64" "$work/sig.bin"
	verify_ed25519_sig "$work/msg" "$work/sig.bin"

	# Extract body bytes strictly after the first newline byte (preserving exact EOF newline presence).
	header_bytes=$(printf '%s\n' "$first" | wc -c | tr -d ' \t\r\n')
	total_bytes=$(file_size "$in_file")
	[ "$total_bytes" -gt "$header_bytes" ] || die "empty signed list body"
	skip_bytes=$((header_bytes + 1))
	tail -c "+$skip_bytes" "$in_file" > "$work/body"

	# Count hash entries.
	hash_count=$(printf '%s' "$hashes_csv" | awk -F',' '
	{
		for (i = 1; i <= NF; i++) {
			if (length($i) != 32 || $i !~ /^[0-9a-f]+$/) exit 1
		}
		print NF
	}') || die "invalid hash list in header"

	# Split body into blocks of block_lines lines preserving exact raw bytes.
	mkdir -p "$work/blocks"

	# Pure POSIX byte-faithful line splitter: preserve trailing newline status.
	has_trailing_nl=0
	if ends_with_newline "$work/body"; then has_trailing_nl=1; fi

	block_count=$(awk -v bl="$block_lines" -v dir="$work/blocks" -v tnl="$has_trailing_nl" '
	{
		buf[++n] = $0
	}
	END {
		idx = 0
		for (i = 1; i <= n; i += bl) {
			idx++
			file = sprintf("%s/b%06d", dir, idx)
			end = i + bl - 1
			if (end > n) end = n
			for (j = i; j <= end; j++) {
				if (j == n && tnl == 0) {
					printf "%s", buf[j] > file
				} else {
					printf "%s\n", buf[j] > file
				}
			}
			close(file)
		}
		print idx
	}' "$work/body")

	[ "$block_count" -ge 1 ] || die "no blocks in signed list"
	[ "$block_count" -le "$hash_count" ] || die "unexpected extra blocks after signed list"

	: > "$work/verified"
	verified_blocks=0
	idx=1
	while [ "$idx" -le "$block_count" ]; do
		bfile=$(printf '%s/blocks/b%06d' "$work" "$idx")
		expected=$(printf '%s' "$hashes_csv" | awk -F',' -v i="$idx" '{print $i}')
		actual_full=$(sha256_hex "$bfile")
		actual=$(printf '%s' "$actual_full" | cut -c1-32)
		if [ "$actual" != "$expected" ]; then
			if [ "$idx" -eq "$block_count" ]; then
				# Network cut the trailing block; keep already verified prefix.
				break
			fi
			die "block hash mismatch"
		fi
		cat "$bfile" >> "$work/verified"
		verified_blocks=$((verified_blocks + 1))
		idx=$((idx + 1))
	done

	[ "$verified_blocks" -ge 1 ] || die "no verified blocks remained"
	atomic_write "$work/verified" "$out_file"
}

cmd_verify_manifest() {
	[ "$#" -eq 4 ] || die "usage: verify-manifest <manifest_file> <sig_file> <rel_path> <target_file>"
	manifest_file="$1"
	sig_file="$2"
	rel_path="$3"
	target_file="$4"

	validate_rel_path "$rel_path"
	check_regular_file "$manifest_file" "$MAX_MANIFEST_BYTES"
	check_regular_file "$sig_file" "$MAX_SIG_BYTES"
	check_regular_file "$target_file" "$MAX_LIST_BYTES"

	work=$(mktemp -d "${TMPDIR:-/tmp}/pwb-mverify.XXXXXX")
	trap 'rm -rf "$work"' EXIT HUP INT TERM

	sig_b64=$(tr -d '\r\n' < "$sig_file")
	check_b64_sig64 "$sig_b64" "$work/sig.bin"
	verify_ed25519_sig "$manifest_file" "$work/sig.bin"

	# Ensure manifest uses LF only and ends with LF.
	ends_with_newline "$manifest_file" || die "manifest missing trailing newline"
	awk '{ if (index($0, "\r") > 0) exit 1 }' "$manifest_file" || die "manifest contains CR"

	# Validate structure, timestamp, sorting, uniqueness, and extract target entry.
	entry=$(awk -v target="$rel_path" '
	NR == 1 {
		if ($0 != "version 1") exit 1
		next
	}
	NR == 2 {
		if ($0 !~ /^time [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z$/) exit 1
		stamp = substr($0, 6)
		next
	}
	{
		n = split($0, a, " ")
		if (n != 3) exit 1
		if (a[1] !~ /^[0-9a-f]+$/ || length(a[1]) != 64) exit 1
		if (a[2] !~ /^[0-9]+$/) exit 1
		p = a[3]
		if (p !~ /^[A-Za-z0-9_.\/-]+$/) exit 1
		if (prev != "" && p < prev) exit 1
		if (seen[p]) exit 1
		seen[p] = 1
		prev = p
		if (p == target) {
			found = a[1] " " a[2]
		}
	}
	END {
		if (NR < 2) exit 1
		print stamp
		if (found != "") print found
	}' "$manifest_file") || die "invalid manifest format"

	stamp=$(printf '%s\n' "$entry" | sed -n '1p')
	target_line=$(printf '%s\n' "$entry" | sed -n '2p')
	[ -n "$target_line" ] || die "target missing from manifest"

	made_epoch=$(iso_to_epoch "$stamp") || die "invalid manifest timestamp"
	now_epoch="${PWB_NOW:-$(date -u +%s)}"
	max_age="${PWB_MAX_AGE:-$DEFAULT_MAX_AGE}"
	if [ "$now_epoch" -gt "$made_epoch" ]; then
		age=$((now_epoch - made_epoch))
		[ "$age" -le "$max_age" ] || die "manifest expired"
	fi

	expected_hash=$(printf '%s\n' "$target_line" | awk '{print $1}')
	expected_size=$(printf '%s\n' "$target_line" | awk '{print $2}')

	actual_size=$(file_size "$target_file")
	[ "$actual_size" = "$expected_size" ] || die "manifest size mismatch"
	actual_hash=$(sha256_hex "$target_file")
	[ "$actual_hash" = "$expected_hash" ] || die "manifest sha256 mismatch"
}

[ "$#" -ge 1 ] || die "usage: verify-list.sh <verify-list|verify-manifest> ..."
sub="$1"
shift
case "$sub" in
	verify-list) cmd_verify_list "$@" ;;
	verify-manifest) cmd_verify_manifest "$@" ;;
	*) die "unknown subcommand" ;;
esac
