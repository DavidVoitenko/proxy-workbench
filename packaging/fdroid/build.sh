#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Source-only arm64-v8a build for F-Droid. Downloads nothing and includes no prebuilt binaries. The package has no Tor program
# and cannot update itself, because F-Droid does that. The same source gives the same bytes.
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo 'Usage: WITHOUT_TOR=1 OUT_DIR=/abs/path bash packaging/fdroid/build.sh vMAJOR.MINOR.PATCH' >&2
  exit 2
fi
tag=$1
case "$tag" in
  v[1-9]*.[0-9]*.[0-9]*)
    if ! printf '%s\n' "$tag" | grep -Eq '^v[1-9][0-9]{0,3}\.(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})$'; then
      echo "Invalid stable release tag: $tag" >&2
      exit 2
    fi ;;
  *)
    echo "Invalid stable release tag: $tag" >&2
    exit 2 ;;
esac

if [ "${WITHOUT_TOR:-}" != "1" ]; then
  echo 'F-Droid source builds require WITHOUT_TOR=1 (no prebuilt Tor binary).' >&2
  exit 2
fi

: "${OUT_DIR:?Set OUT_DIR to an absolute output directory}"
case "$OUT_DIR" in
  /*) ;;
  *) echo 'OUT_DIR must be an absolute path' >&2; exit 1 ;;
esac

sdk=${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}
if [ -z "$sdk" ] || [ ! -d "$sdk" ]; then
  echo 'Set ANDROID_HOME or ANDROID_SDK_ROOT to a local Android SDK directory.' >&2
  exit 1
fi

android_jar="$sdk/platforms/android-35/android.jar"
if [ ! -f "$android_jar" ]; then
  echo "Missing Android SDK platform jar: $android_jar" >&2
  exit 1
fi

# The recipe installs exactly this version. Another one gives other bytes.
build_tools="$sdk/build-tools/35.0.1"
if [ ! -d "$build_tools" ]; then
  echo "Missing Android SDK build-tools: $build_tools" >&2
  exit 1
fi

aapt2="$build_tools/aapt2"
if [ ! -x "$aapt2" ]; then
  echo "Missing executable aapt2 at $aapt2" >&2
  exit 1
fi

d8_bin="$build_tools/d8"
d8_jar="$build_tools/lib/d8.jar"
if [ ! -x "$d8_bin" ] && [ ! -f "$d8_jar" ]; then
  echo "Missing d8 under $build_tools" >&2
  exit 1
fi

root=$(cd "$(dirname "$0")/../.." && pwd)
android_dir="$root/native/android-vpn"

umask 077
mkdir -p "$OUT_DIR"
work=$(mktemp -d "$OUT_DIR/.fdroid-work.XXXXXXXX")
trap 'rm -rf "$work"' EXIT

python3 -I -B "$android_dir/release/release.py" store "$tag" "$work"

desktop_seeds="$root/proxy_workbench/unblock/seed_servers.json"
if [ ! -f "$desktop_seeds" ]; then
  echo "Missing seed server file: $desktop_seeds" >&2
  exit 1
fi
cp "$desktop_seeds" "$work/seed_servers.json"
python3 -I -B "$android_dir/release/release.py" seeds "$tag" "$work"
python3 -I -B "$android_dir/release/proxy_lists.py" "$work/proxy_lists.json"
python3 -I -B "$android_dir/release/direct_sites.py" "$work/direct_sites.json"

mkdir -p "$work/arm64-v8a" "$work/classes"
(
  cd "$android_dir/engine"
  # One line for both builds, so that the engine from F-Droid is the engine of the releases.
  tags=$(sed -n 's/^  tags=//p' ../build.sh)
  case "$tags" in
    *no_naive*) ;;
    *) echo 'The tags of the engine are no longer in native/android-vpn/build.sh' >&2; exit 1 ;;
  esac
  GOTOOLCHAIN=local CGO_ENABLED=0 GOOS=android GOARCH=arm64 \
    go build -mod=readonly -buildvcs=false -trimpath \
    -tags "$tags" -ldflags '-s -w -buildid= -checklinkname=0' \
    -o "$work/arm64-v8a/libowned.so" .
)

java_sources=("$work/Delivery.java")
while IFS= read -r src; do
  java_sources+=("$src")
done < <(find "$android_dir/src" -name '*.java' ! -path '*/update/Delivery.java' | sort)
if [ "${#java_sources[@]}" -lt 2 ]; then
  echo "No Java source files found under $android_dir/src" >&2
  exit 1
fi

javac --release 8 -Xlint:-options -encoding UTF-8 -cp "$android_jar" -d "$work/classes" "${java_sources[@]}"
jar cf "$work/classes.jar" -C "$work/classes" .
if [ -x "$d8_bin" ]; then
  "$d8_bin" --min-api 26 --lib "$android_jar" --output "$work" "$work/classes.jar"
else
  java -cp "$d8_jar" com.android.tools.r8.D8 --min-api 26 --lib "$android_jar" --output "$work" "$work/classes.jar"
fi

python3 -I -B "$root/packaging/notices.py" android \
  --binary "$work/arm64-v8a/libowned.so" \
  --seeds "$work/seed_servers.json" \
  --out "$work/THIRD_PARTY_NOTICES.txt"

"$aapt2" compile --dir "$android_dir/res" -o "$work/res.zip"
"$aapt2" link -I "$android_jar" --manifest "$work/AndroidManifest.xml" -o "$work/base.apk" "$work/res.zip"

staged="$work/workbench-vpn-arm64-unsigned.apk"
cp "$work/base.apk" "$staged"

python3 -I -B - "$staged" "$work" "$root" <<'PY'
from pathlib import Path
import runpy
import struct
import sys
import zipfile

apk = Path(sys.argv[1])
work = Path(sys.argv[2])
root = Path(sys.argv[3])
android_dir = root / 'native' / 'android-vpn'
program = work / 'arm64-v8a' / 'libowned.so'

with program.open('rb') as handle:
    header = handle.read(64)
    if header[:6] != b'\x7fELF\x02\x01' or struct.unpack_from('<HH', header, 16) != (3, 183):
        raise SystemExit('Expected an Android arm64-v8a PIE in libowned.so')
    handle.seek(struct.unpack_from('<Q', header, 32)[0])
    for _ in range(struct.unpack_from('<H', header, 56)[0]):
        fields = struct.unpack('<IIQQQQQQ', handle.read(56))
        if fields[0] == 1 and fields[-1] < 16384:
            raise SystemExit('ELF segment lacks 16 KiB alignment: libowned.so')

with zipfile.ZipFile(apk, 'a', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
    archive.write(program, 'lib/arm64-v8a/libowned.so')
    archive.write(work / 'classes.dex', 'classes.dex')
    archive.write(android_dir / 'LICENSE', 'assets/LICENSE')
    for rel in ('unblock/public_sources.json', 'unblock/whitelist_data.json', 'data/service_sets.json'):
        archive.write(root / 'proxy_workbench' / rel, 'assets/' + rel.partition('/')[2])
    archive.write(root / 'frontend' / 'contacts.json', 'assets/contacts.json')
    archive.write(android_dir / 'help_tree.json', 'assets/help_tree.json')
    for name in ('seed_servers.json', 'proxy_lists.json', 'direct_sites.json', 'THIRD_PARTY_NOTICES.txt'):
        archive.write(work / name, 'assets/' + name)

# Exactly the files of a release without Tor, in one order and without the time of this build.
repro = runpy.run_path(str(root / 'packaging' / 'android_repro.py'))
digest = repro['normalize'](apk, repro['RELEASE']['contents']('arm64', tor=False))
print(f'{digest}  workbench-vpn-arm64-unsigned.apk')
PY

python3 -I -B "$root/packaging/fdroid/check_recipe.py" --apk "$staged" --aapt2 "$aapt2" --tag "$tag"
target="$OUT_DIR/workbench-vpn-arm64-unsigned.apk"
mv -f "$staged" "$target"
echo "Built $target"
