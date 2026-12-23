#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Standalone ARM64 build. Test and release signing use separate identities.
set -eu
case "$#:$*" in
  0:) mode=unsigned ;;
  1:--test-only) mode=test ;;
  2:--prepare-release\ v*) mode=release; tag=$2 ;;
  2:--release\ v*) mode=release; tag=$2 ;;
  *) echo 'Usage: ./build.sh [--test-only | --prepare-release vX.Y.Z | --release vX.Y.Z]' >&2; exit 2 ;;
esac
# Only for an emulator without an ARM processor. No build that can be released takes it, and the tests of the
# source, which every other build runs, are left out here: the device shows the app also in the middle of a change.
engine=${PWB_TEST_ENGINE:-}
case "$engine:$mode" in
  :*|amd64:test) ;;
  *) echo 'PWB_TEST_ENGINE=amd64 is only for --test-only' >&2; exit 2 ;;
esac
cd "$(dirname "$0")"
: "${OUT_DIR:?Set OUT_DIR to a private absolute build directory}"
case "$OUT_DIR" in /*) ;; *) echo 'OUT_DIR must be absolute' >&2; exit 1 ;; esac
umask 077
mkdir -p "$OUT_DIR"
out=$(mktemp -d "$OUT_DIR/build.XXXXXXXX")
if [ "$mode" = release ]; then
  python3 -I -B release/release.py manifest "$tag" "$out"
fi
# Servers for the first press where no list can be downloaded, chosen by release/seeds.py on the day of a release, or
# else those that the desktop has in its package.
seeds="$out/seed_servers.json"
desktop=../../proxy_workbench/unblock/seed_servers.json
if [ -f "${SEEDS:-}" ] && ! grep -q '"open":\[\]' "$SEEDS"; then
  cp "$SEEDS" "$seeds"
elif [ -f "$desktop" ]; then
  cp "$desktop" "$seeds"
else
  printf '{"schema":1,"open":[],"limited":{}}\n' > "$seeds"
fi
if [ "$mode" = release ]; then python3 -I -B release/release.py seeds "$tag" "$out"; fi
# The lists of free proxies that the computer reads first, from its catalogue.
python3 -I -B release/proxy_lists.py "$out/proxy_lists.json"
export GOTOOLCHAIN=local CGO_ENABLED=0
(
  cd engine
  go mod download
  go mod verify
  [ "$engine" ] || go test -count=1 -mod=readonly -tags with_gvisor,cmfa,no_tailscale,no_zerotier,no_easytier -timeout 180s .
  GOOS=android GOARCH=arm64 go build -mod=readonly -buildvcs=false -trimpath \
    -tags with_gvisor,cmfa,no_tailscale,no_zerotier,no_easytier -ldflags '-s -w -buildid=' -o "$out/libowned.so" .
  if [ "$engine" ]; then
    # Go links Android for x86_64 only with the C compiler of the NDK. Names are still resolved by Go, as on ARM.
    CGO_ENABLED=1 CC="${ANDROID_NDK_LATEST_HOME:?}/toolchains/llvm/prebuilt/linux-x86_64/bin/x86_64-linux-android29-clang" \
      GOOS=android GOARCH=amd64 go build -mod=readonly -buildvcs=false -trimpath \
      -tags with_gvisor,cmfa,no_tailscale,no_zerotier,no_easytier,netgo \
      -ldflags '-s -w -buildid= -extldflags=-Wl,-z,max-page-size=16384' -o "$out/libowned-amd64.so" .
  fi
)
# Classes without Android run on the JVM. The first import of an Android class takes a file off this list.
plain=
for file in src/*.java; do
  if ! grep -Eq '^import android|android\.os\.|Context context|extends Screen' "$file"; then plain="$plain $file"; fi
done
# shellcheck disable=SC2086  # The names have no spaces.
javac -encoding UTF-8 -d "$out/jvm" $plain tests/Texts.java tests/*Test.java
for name in TextsTest OfferTest PoolTest RecoveryTest VpnRequestTest UsbProxyTest OpenNodesTest HealthTest AutoWayTest MomentTest ProxyLinesTest ReserveTest QueueTest AtlasTest CheckTest PhoneTest QrTest TraceTest ServicesTest ProxyFinderTest; do
  [ "$engine" ] || PWB_SEEDS="$seeds" PWB_PROXY_LISTS="$out/proxy_lists.json" java -cp "$out/jvm" "org.proxyworkbench.vpn.$name"
done

# Get only the public API stubs and two open-source Android build tools.
python3 - "$OUT_DIR" "$out" "$mode" <<'PY'
import base64, hashlib, pathlib, platform, subprocess, sys, zipfile

cache, build = map(pathlib.Path, sys.argv[1:3])
def fetch(name, url, digest):
    path = cache / name
    if not path.exists():
        subprocess.run(["curl", "-q", "--proto", "=https", "--proto-redir", "=https", "-fsSL",
                        "--max-time", "180", "--retry", "2", url, "-o", str(build/name)], check=True)
        data = (build/name).read_bytes()
    else:
        data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit("SHA-256 mismatch: " + name)
    if not path.exists():
        (build/name).rename(path)
    return data

host, digest = {
    "Darwin": ("osx", "edd0a952e3c0e973fb2f44d83541ba42b528bac7daf47841a79ede5cc6cadf7e"),
    "Linux": ("linux", "5ce2f1c4262b99174047f3d413816c57ceef5fb00a520264cf5ed564576bf250"),
}[platform.system()]
maven = "https://dl.google.com/dl/android/maven2/com/android/tools/"
release = "8.11.1-12782657"
name = f"aapt2-{release}-{host}.jar"
fetch(name, maven + f"build/aapt2/{release}/{name}", digest)
with zipfile.ZipFile(cache/name) as archive:
    (build/"aapt2").write_bytes(archive.read("aapt2"))
(build/"aapt2").chmod(0o700)
fetch("r8.jar", maven + "r8/8.11.32/r8-8.11.32.jar",
      "f94dae9f2c852ad80115ad6e8ba803c6cdf8f01c137c96d7afd98482cdbc5f5a")
sdk = "https://android.googlesource.com/platform/prebuilts/sdk/+/3af7c93524be6f51e092b87b17f009f13ee98b43"
stubs = fetch("android.jar.b64", sdk + "/35/public/android.jar?format=TEXT",
              "2983733ea44ec808d25ce4cfd64eb48ff32b0cf540921839c2043a0ee8e0b71f")
(build/"android.jar").write_bytes(base64.b64decode(stubs))
if sys.argv[3] in ("test", "release"):
    fetch("apksig.jar", maven + "build/apksig/8.11.1/apksig-8.11.1.jar",
          "c070ed1394629d74641aa0906f60b2ffa1ee77e6366a1f93437f59717b1aeb89")
if sys.argv[3] == "test":
    import xml.etree.ElementTree as ET
    tree = ET.parse("AndroidManifest.xml")
    root = tree.getroot()
    package = root.attrib["package"]
    root.set("package", package + ".test")
    ns = "http://schemas.android.com/apk/res/android"
    ET.register_namespace("android", ns)
    app = root.find("application")
    app.set(f"{{{ns}}}testOnly", "true")
    app.set(f"{{{ns}}}label", "Workbench VPN (test)")
    for element in app:
        name = f"{{{ns}}}name"
        if element.get(name, "").startswith("."):
            element.set(name, package + element.get(name))
        # Two installed apps cannot have one provider.
        if element.tag == "provider":
            element.set(f"{{{ns}}}authorities", package + ".test.files")
    tree.write(build/"AndroidManifest.xml", encoding="utf-8", xml_declaration=True)
PY

javac --release 8 -Xlint:-options -encoding UTF-8 -cp "$out/android.jar" -d "$out/classes" src/*.java
jar cf "$out/classes.jar" -C "$out/classes" .
java -cp "$OUT_DIR/r8.jar" com.android.tools.r8.D8 --min-api 29 --lib "$out/android.jar" \
  --output "$out" "$out/classes.jar"
# A method that Android 10 does not have ends the app at its first use, and the stubs above are those of Android 15.
mkdir "$out/levels"
javac -cp "$OUT_DIR/r8.jar" -d "$out/levels" tests/levels/Levels.java
java -cp "$OUT_DIR/r8.jar:$out/levels" Levels "$out/android.jar" "$out/classes.jar" "$out/levels"
python3 -I -B tests/levels/check.py "$out/classes" "$out/levels/classes.dex"
apk="$out/workbench-vpn-arm64-unsigned.apk"
manifest=AndroidManifest.xml
if [ "$mode" = test ]; then
  manifest="$out/AndroidManifest.xml"
  apk="$out/test-input.apk"
elif [ "$mode" = release ]; then
  manifest="$out/AndroidManifest.xml"
  apk="$out/release-input.apk"
fi
# Texts and colours end in resources.arsc. The pictures stay files, and release.py accepts exactly those of res/.
"$out/aapt2" compile --dir res -o "$out/res.zip"
"$out/aapt2" link -I "$out/android.jar" --manifest "$manifest" -o "$apk" "$out/res.zip"
python3 - "$apk" <<'PY'
import hashlib, pathlib, struct, sys, zipfile
apk = pathlib.Path(sys.argv[1])
core = apk.parent / "libowned.so"
with core.open("rb") as f:
    h = f.read(64)
    if h[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<HH", h, 16) != (3, 183):
        raise SystemExit("Expected an arm64 Android PIE")
    f.seek(struct.unpack_from("<Q", h, 32)[0])
    for _ in range(struct.unpack_from("<H", h, 56)[0]):
        fields = struct.unpack("<IIQQQQQQ", f.read(56))
        if fields[0] == 1 and fields[-1] < 16384:
            raise SystemExit("ELF segment lacks 16 KiB alignment")
with zipfile.ZipFile(apk, "a", compression=zipfile.ZIP_DEFLATED) as z:
    z.write(core, "lib/arm64-v8a/libowned.so")
    emulator = apk.parent / "libowned-amd64.so"
    if emulator.exists() and apk.name == "test-input.apk":
        z.write(emulator, "lib/x86_64/libowned.so")
    z.write(apk.parent / "classes.dex", "classes.dex")
    z.write("LICENSE", "assets/LICENSE")
    # The same catalog of open lists and the same approved subnets as on the desktop, one source for both.
    # The files of the computer, unchanged: the phone and it cannot differ.
    for name in ("unblock/public_sources.json", "unblock/whitelist_data.json", "data/service_sets.json"):
        z.write("../../proxy_workbench/" + name, "assets/" + name.partition("/")[2])
    for name in ("seed_servers.json", "proxy_lists.json"):
        z.write(apk.parent / name, "assets/" + name)
with zipfile.ZipFile(apk) as z:
    if z.testzip() is not None or not z.read("classes.dex").startswith(b"dex\n"):
        raise SystemExit("Damaged APK")
    table = z.getinfo("resources.arsc")
    z.fp.seek(table.header_offset + 26)
    lengths = struct.unpack("<HH", z.fp.read(4))
    if table.compress_type != zipfile.ZIP_STORED or (z.fp.tell()+sum(lengths)) % 4:
        raise SystemExit("Invalid resources alignment")
if apk.name != "test-input.apk": print(hashlib.sha256(apk.read_bytes()).hexdigest(), apk)
PY
if [ "$mode" = test ]; then
  javac -cp "$OUT_DIR/apksig.jar" -d "$out/jvm" tests/TestApk.java
  python3 - "$OUT_DIR" "$out" "$apk" <<'PY'
import hashlib, os, pathlib, secrets, subprocess, sys, tempfile
cache, build, source = map(pathlib.Path, sys.argv[1:])
def inspect(*args):
    return subprocess.check_output([build/"aapt2", "dump", *args], text=True)
manifest = inspect("xmltree", source, "--file", "AndroidManifest.xml")
if ("org.proxyworkbench.vpn.test" not in manifest or
    not any("android:testOnly" in line and "true" in line for line in manifest.splitlines())):
    raise SystemExit("Only the isolated test application may be signed")
with tempfile.TemporaryDirectory(dir=build) as temp:
    file = pathlib.Path(temp)/"temporary.p12"
    password = secrets.token_urlsafe(32)
    subprocess.run(["keytool", "-genkeypair", "-alias", "test", "-keystore", file,
                    "-storetype", "PKCS12", "-storepass:env", "PWB_EPHEMERAL_PASSWORD",
                    "-dname", "CN=Workbench local test only", "-validity", "30",
                    "-keyalg", "RSA", "-keysize", "3072"], check=True, stdin=subprocess.DEVNULL,
                   env={**os.environ, "PWB_EPHEMERAL_PASSWORD": password})
    target = build/"workbench-vpn-arm64-test.apk"
    subprocess.run(["java", "-cp", str(cache/"apksig.jar") + os.pathsep + str(build/"jvm"),
                    "TestApk", source, target, file], input=password.encode("ascii"), check=True)
    print(hashlib.sha256(target.read_bytes()).hexdigest(), target)
PY
  apk="$out/workbench-vpn-arm64-test.apk"
fi
"$out/aapt2" dump badging "$apk" | grep -E '^(package:|launchable-activity:|native-code:)'

if [ "$mode" = release ]; then
  if [ "$1" = --release ]; then
    python3 -I -B release/release.py sign "$tag" "$out" --dest "$out/dist"
  else
    printf '%s\n' "$out" > "$OUT_DIR/release-build-path"
  fi
fi
