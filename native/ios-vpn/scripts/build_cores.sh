#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
# Downloads pinned libXray (MPL-2.0) and hev-socks5-tunnel (MIT), verifies SHA-256
# checksums from deps.json, builds XCFrameworks for iOS/iOS Simulator, and writes
# Config/CoreFrameworks.local.xcconfig for Xcode builds.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEPS_JSON="$ROOT/deps.json"
OUT_FW="$ROOT/Frameworks"
WORK="${TMPDIR:-/tmp}/pw-ios-cores-$$"
MIN_IOS="16.0"

mkdir -p "$WORK" "$OUT_FW"
trap 'rm -rf "$WORK"' EXIT

read_dep() {
  python3 -I - "$DEPS_JSON" "$1" "$2" <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding='utf-8'))
print(data[sys.argv[2]][sys.argv[3]])
PY
}

verify_sha256() {
  local file="$1"
  local expected="$2"
  local actual
  actual="$(shasum -a 256 "$file" | awk '{print $1}')"
  if [[ "$actual" != "$expected" ]]; then
    echo "SHA-256 mismatch for $file: expected $expected, got $actual" >&2
    exit 1
  fi
  echo "Verified SHA-256 for $(basename "$file"): $actual"
}

LIBXRAY_TAG="$(read_dep libXray tag)"
LIBXRAY_URL="$(read_dep libXray url)"
LIBXRAY_SHA="$(read_dep libXray sha256)"

HEV_TAG="$(read_dep hevSocks5Tunnel tag)"
HEV_URL="$(read_dep hevSocks5Tunnel url)"
HEV_SHA="$(read_dep hevSocks5Tunnel sha256)"

GOMOBILE_MOD="$(read_dep gomobile module)"
GOMOBILE_BIND="$(read_dep gomobile bindModule)"
GOMOBILE_VER="$(read_dep gomobile version)"

echo "Downloading libXray $LIBXRAY_TAG..."
curl -fSL --retry 3 --max-time 300 -o "$WORK/libxray.tar.gz" "$LIBXRAY_URL"
verify_sha256 "$WORK/libxray.tar.gz" "$LIBXRAY_SHA"
mkdir -p "$WORK/libxray"
tar -xzf "$WORK/libxray.tar.gz" -C "$WORK/libxray" --strip-components=1

echo "Downloading hev-socks5-tunnel $HEV_TAG..."
curl -fSL --retry 3 --max-time 300 -o "$WORK/hev.tar.xz" "$HEV_URL"
verify_sha256 "$WORK/hev.tar.xz" "$HEV_SHA"
mkdir -p "$WORK/hev"
tar -xJf "$WORK/hev.tar.xz" -C "$WORK/hev" --strip-components=1

echo "Installing pinned gomobile ($GOMOBILE_MOD@$GOMOBILE_VER)..."
export PATH="$(go env GOPATH)/bin:$PATH"
go install "${GOMOBILE_MOD}@${GOMOBILE_VER}"
gomobile init

echo "Building LibXray.xcframework..."
rm -rf "$OUT_FW/LibXray.xcframework"
(
  cd "$WORK/libxray"
  go get "${GOMOBILE_BIND}@${GOMOBILE_VER}" || true
  gomobile bind \
    -target ios,iossimulator \
    -iosversion "$MIN_IOS" \
    -ldflags="-s -w -buildid=" \
    -o "$OUT_FW/LibXray.xcframework" \
    .
)

echo "Building HevSocks5Tunnel.xcframework..."
rm -rf "$OUT_FW/HevSocks5Tunnel.xcframework"
build_hev_slice() {
  local sdk="$1"
  local arch="$2"
  local min_flag
  if [[ "$sdk" == "iphoneos" ]]; then
    min_flag="-miphoneos-version-min=${MIN_IOS}"
  else
    min_flag="-mios-simulator-version-min=${MIN_IOS}"
  fi
  local sdk_path
  sdk_path="$(xcrun --sdk "${sdk}" --show-sdk-path)"
  local out_dir="$WORK/hev-out/${sdk}-${arch}"
  mkdir -p "$out_dir"
  (
    cd "$WORK/hev"
    make clean >/dev/null 2>&1 || true
    make \
      PP="xcrun --sdk ${sdk} clang" \
      CC="xcrun --sdk ${sdk} clang" \
      AR="xcrun --sdk ${sdk} ar" \
      RANLIB="xcrun --sdk ${sdk} ranlib" \
      CFLAGS="-arch ${arch} ${min_flag} -isysroot ${sdk_path}" \
      LFLAGS="-arch ${arch} ${min_flag} -isysroot ${sdk_path}" \
      static
    libtool -static -o "$out_dir/libhev-socks5-tunnel.a" \
      bin/libhev-socks5-tunnel.a \
      third-part/lwip/bin/liblwip.a \
      third-part/yaml/bin/libyaml.a \
      third-part/hev-task-system/bin/libhev-task-system.a
  )
}

build_hev_slice iphoneos arm64
build_hev_slice iphonesimulator arm64
build_hev_slice iphonesimulator x86_64

mkdir -p "$WORK/hev-out/iphonesimulator-universal"
lipo -create \
  -arch arm64 "$WORK/hev-out/iphonesimulator-arm64/libhev-socks5-tunnel.a" \
  -arch x86_64 "$WORK/hev-out/iphonesimulator-x86_64/libhev-socks5-tunnel.a" \
  -output "$WORK/hev-out/iphonesimulator-universal/libhev-socks5-tunnel.a"

mkdir -p "$WORK/hev-headers/HevSocks5Tunnel"
cp "$WORK/hev/src/hev-main.h" "$WORK/hev-headers/HevSocks5Tunnel/"
if [[ -f "$WORK/hev/module.modulemap" ]]; then
  cp "$WORK/hev/module.modulemap" "$WORK/hev-headers/HevSocks5Tunnel/"
else
  cat > "$WORK/hev-headers/HevSocks5Tunnel/module.modulemap" <<'EOF'
module HevSocks5Tunnel [system] {
    header "hev-main.h"
    export *
}
EOF
fi

xcodebuild -create-xcframework \
  -library "$WORK/hev-out/iphoneos-arm64/libhev-socks5-tunnel.a" -headers "$WORK/hev-headers" \
  -library "$WORK/hev-out/iphonesimulator-universal/libhev-socks5-tunnel.a" -headers "$WORK/hev-headers" \
  -output "$OUT_FW/HevSocks5Tunnel.xcframework"

LIBXRAY_IOS_SLICE="$(basename "$(find "$OUT_FW/LibXray.xcframework" -maxdepth 1 -type d -name 'ios-*' ! -name '*simulator*' | head -n 1)")"
LIBXRAY_SIM_SLICE="$(basename "$(find "$OUT_FW/LibXray.xcframework" -maxdepth 1 -type d -name 'ios-*simulator*' | head -n 1)")"
HEV_IOS_SLICE="$(basename "$(find "$OUT_FW/HevSocks5Tunnel.xcframework" -maxdepth 1 -type d -name 'ios-*' ! -name '*simulator*' | head -n 1)")"
HEV_SIM_SLICE="$(basename "$(find "$OUT_FW/HevSocks5Tunnel.xcframework" -maxdepth 1 -type d -name 'ios-*simulator*' | head -n 1)")"

if [[ -z "$LIBXRAY_IOS_SLICE" || -z "$LIBXRAY_SIM_SLICE" || -z "$HEV_IOS_SLICE" || -z "$HEV_SIM_SLICE" ]]; then
  echo "Failed to detect expected XCFramework slices in $OUT_FW" >&2
  exit 1
fi

cat > "$ROOT/Config/CoreFrameworks.local.xcconfig" <<EOF
// Generated by scripts/build_cores.sh — do not commit.
FRAMEWORK_SEARCH_PATHS[sdk=iphoneos*] = \$(inherited) \$(SRCROOT)/Frameworks/LibXray.xcframework/${LIBXRAY_IOS_SLICE}
FRAMEWORK_SEARCH_PATHS[sdk=iphonesimulator*] = \$(inherited) \$(SRCROOT)/Frameworks/LibXray.xcframework/${LIBXRAY_SIM_SLICE}
LIBRARY_SEARCH_PATHS[sdk=iphoneos*] = \$(inherited) \$(SRCROOT)/Frameworks/HevSocks5Tunnel.xcframework/${HEV_IOS_SLICE}
LIBRARY_SEARCH_PATHS[sdk=iphonesimulator*] = \$(inherited) \$(SRCROOT)/Frameworks/HevSocks5Tunnel.xcframework/${HEV_SIM_SLICE}
SWIFT_INCLUDE_PATHS[sdk=iphoneos*] = \$(inherited) \$(SRCROOT)/Frameworks/HevSocks5Tunnel.xcframework/${HEV_IOS_SLICE}/Headers/HevSocks5Tunnel
SWIFT_INCLUDE_PATHS[sdk=iphonesimulator*] = \$(inherited) \$(SRCROOT)/Frameworks/HevSocks5Tunnel.xcframework/${HEV_SIM_SLICE}/Headers/HevSocks5Tunnel
HEADER_SEARCH_PATHS[sdk=iphoneos*] = \$(inherited) \$(SRCROOT)/Frameworks/HevSocks5Tunnel.xcframework/${HEV_IOS_SLICE}/Headers
HEADER_SEARCH_PATHS[sdk=iphonesimulator*] = \$(inherited) \$(SRCROOT)/Frameworks/HevSocks5Tunnel.xcframework/${HEV_SIM_SLICE}/Headers
OTHER_LDFLAGS = \$(inherited) -framework LibXray -lhev-socks5-tunnel -lresolv
SWIFT_ACTIVE_COMPILATION_CONDITIONS = \$(inherited) USE_REAL_CORE
EOF

echo "Built XCFrameworks into $OUT_FW"
ls -la "$OUT_FW"
echo "=== LibXray headers ==="
find "$OUT_FW/LibXray.xcframework" -name '*.h' -print
echo "=== hev-main.h ==="
cat "$OUT_FW/HevSocks5Tunnel.xcframework/${HEV_IOS_SLICE}/Headers/HevSocks5Tunnel/hev-main.h" || true
