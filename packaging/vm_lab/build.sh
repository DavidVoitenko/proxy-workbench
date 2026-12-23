#!/bin/sh
# SPDX-License-Identifier: AGPL-3.0-only
set -eu
umask 077

if [ "$#" -ne 1 ] || [ "${1#/}" = "$1" ] || [ -e "$1" ] || [ -L "$1" ]; then
    echo "Usage: sh packaging/vm_lab/build.sh /absolute/path/to/new/IsolatedLinux" >&2
    exit 64
fi
if [ "$(/usr/bin/uname -m)" != arm64 ] || [ "$(/usr/bin/id -u)" -eq 0 ]; then
    echo "Build as an unprivileged native Apple Silicon user." >&2
    exit 69
fi

src=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
tmp=$(/usr/bin/mktemp -d /private/tmp/isolated-linux.XXXXXXXX)
trap '/bin/rm -r "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
export TMPDIR="$tmp"
cat > "$tmp/rights.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0">
<dict>
  <key>com.apple.security.virtualization</key>
  <true/>
</dict>
</plist>
PLIST

/usr/bin/swiftc -target arm64-apple-macos12.0 -module-cache-path "$tmp/modules" \
    -framework Virtualization "$src/IsolatedLinux.swift" -o "$tmp/IsolatedLinux"
/usr/bin/codesign --force --sign - --timestamp=none --entitlements "$tmp/rights.plist" "$tmp/IsolatedLinux"
/usr/bin/codesign --verify --strict "$tmp/IsolatedLinux"
/bin/mv "$tmp/IsolatedLinux" "$1"
