#!/bin/sh
# Downloads files of an official OpenWrt release for x86-64 into this folder and checks their sums:
# openwrt_fetch.sh 25.12.7 FILE...
# The server often breaks off a large file in the middle, so a second try goes on where the first one has stopped.
set -eu

base="https://downloads.openwrt.org/releases/$1/targets/x86/64"
shift

fetch() {
	for pause in 5 10 20 40 0; do
		if curl -fsSL --http1.1 --proto '=https' --proto-redir '=https' --connect-timeout 20 --max-time 400 -C - -o "$1" "$base/$1"; then
			return 0
		fi
		sleep "$pause"
	done
	echo "$base/$1 cannot be downloaded" >&2
	return 1
}

[ -s sha256sums ] || fetch sha256sums
for name in "$@"; do
	fetch "$name"
	grep " \\*$name\$" sha256sums | sha256sum -c -
done
