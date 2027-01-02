#!/bin/sh
# Downloads files of an official OpenWrt release for x86-64 into this folder and checks their sums:
# openwrt_fetch.sh 25.12.7 FILE...
# The servers sometimes break off a large file or become very slow. Then the next one goes on where the last has stopped.
# The sums always come from the main server, so a mirror cannot change a file.
set -eu

place="releases/$1/targets/x86/64"
shift

fetch() {
	for turn in 1 2 3; do
		for server in downloads.openwrt.org downloads.cdn.openwrt.org ${mirror:-}; do
			if curl -fsSL --http1.1 --proto '=https' --proto-redir '=https' --connect-timeout 20 \
				--speed-limit 400000 --speed-time 15 -C - -o "$1" "https://$server/$place/$1"; then
				return 0
			fi
		done
		sleep $((turn * 5))
	done
	echo "$place/$1 cannot be downloaded" >&2
	return 1
}

[ -s sha256sums ] || fetch sha256sums
mirror=ftp.halifax.rwth-aachen.de/openwrt
for name in "$@"; do
	fetch "$name"
	grep " \\*$name\$" sha256sums | sha256sum -c -
done
