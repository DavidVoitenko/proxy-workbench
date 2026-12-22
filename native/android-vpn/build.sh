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
cd "$(dirname "$0")"
: "${OUT_DIR:?Set OUT_DIR to a private absolute build directory}"
case "$OUT_DIR" in /*) ;; *) echo 'OUT_DIR must be absolute' >&2; exit 1 ;; esac
umask 077
mkdir -p "$OUT_DIR"
out=$(mktemp -d "$OUT_DIR/build.XXXXXXXX")
if [ "$mode" = release ]; then
  python3 -I -B release/release.py manifest "$tag" "$out"
fi
export GOTOOLCHAIN=local CGO_ENABLED=0
(
  cd engine
  go mod download
  go mod verify
  go test -count=1 -mod=readonly -tags with_gvisor,cmfa,no_tailscale,no_zerotier,no_easytier -timeout 180s .
  # The calls of Snowflake need the list of network interfaces, which Android gives to nobody in the usual way. The library
  # that reads it another way (github.com/wlynxg/anet) reaches into the package net, so the linker must let it.
  GOOS=android GOARCH=arm64 go build -mod=readonly -buildvcs=false -trimpath \
    -tags with_gvisor,cmfa,no_tailscale,no_zerotier,no_easytier -ldflags '-s -w -buildid= -checklinkname=0' -o "$out/libowned.so" .
)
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
  if [ "$mode" = release ]; then echo '::warning::The app has no servers of its own: set SEEDS to a file of release/seeds.py' >&2; fi
fi
# Classes without Android run on the JVM. The first import of an Android class takes a file off this list.
plain=
for file in src/*.java; do
  if ! grep -Eq '^import android|android\.os\.|Context context|extends Screen' "$file"; then plain="$plain $file"; fi
done
# shellcheck disable=SC2086  # The names have no spaces.
javac -encoding UTF-8 -d "$out/jvm" $plain tests/Texts.java tests/*Test.java
for name in TextsTest OfferTest PoolTest RecoveryTest VpnRequestTest UsbProxyTest OpenNodesTest HealthTest AutoWayTest LearnedTest MomentTest ProxyLinesTest ReserveTest QueueTest PhoneTest QrTest TraceTest ServicesTest; do
  PWB_SEEDS="$seeds" java -cp "$out/jvm" "org.proxyworkbench.vpn.$name"
done

# Get only the public API stubs and two open-source Android build tools.
python3 - "$OUT_DIR" "$out" "$mode" <<'PY'
import base64, hashlib, os, pathlib, platform, subprocess, sys, tarfile, zipfile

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
# The program tor as the Tor Project builds it for Android. Its SHA-256 is in sha256sums-signed-build.txt, which they sign.
# The transports of the same package are left out, because the core has them linked in. WITHOUT_TOR=1 makes an app of 3 MB less.
if os.environ.get("WITHOUT_TOR") != "1":
    tor = "16.0.4"
    bundle = f"tor-expert-bundle-android-aarch64-{tor}.tar.gz"
    for place in ("archive.torproject.org/tor-package-archive", "dist.torproject.org"): # the second one drops old versions
        try:
            fetch(bundle, f"https://{place}/torbrowser/{tor}/{bundle}", "b2f633359e1484912cd4edf5ea1290aebb0a9f3f1993f4efcf73cb8fe3e9b9b0")
            break
        except subprocess.CalledProcessError:
            if place.startswith("dist"):
                raise
    with tarfile.open(cache/bundle) as archive:
        (build/"libtor.so").write_bytes(archive.extractfile("tor/libTor.so").read())
        licenses = [f"tor 0.4.9.18 from {bundle} of the Tor Project, built with OpenSSL, Libevent, zlib and zstd. This build is covered by the\n"
                    "GNU General Public License, version 3. Source: https://gitlab.torproject.org/tpo/core/tor, tag tor-0.4.9.18.\n"
                    "The recipe of the build: https://gitlab.torproject.org/tpo/applications/tor-browser-build\n"
                    "The transports obfs4, WebTunnel, meek and Snowflake in the core of this app come from\n"
                    "https://gitlab.torproject.org/tpo/anti-censorship/pluggable-transports, versions in engine/go.mod.\n"]
        for name in ("tor", "openssl", "libevent", "zlib", "zstd-bsd", "lyrebird"):
            licenses.append(f"\n==== {name} ====\n\n" + archive.extractfile(f"docs/{name}.txt").read().decode())
        (build/"licenses-tor.txt").write_text("".join(licenses), encoding="utf-8")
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
programs = [path for path in (apk.parent / "libowned.so", apk.parent / "libtor.so") if path.exists()]
for program in programs:
    with program.open("rb") as f:
        h = f.read(64)
        if h[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<HH", h, 16) != (3, 183):
            raise SystemExit("Expected an arm64 Android PIE: " + program.name)
        f.seek(struct.unpack_from("<Q", h, 32)[0])
        for _ in range(struct.unpack_from("<H", h, 56)[0]):
            fields = struct.unpack("<IIQQQQQQ", f.read(56))
            if fields[0] == 1 and fields[-1] < 16384:
                raise SystemExit("ELF segment lacks 16 KiB alignment: " + program.name)
with zipfile.ZipFile(apk, "a", compression=zipfile.ZIP_DEFLATED) as z:
    # Android runs programs only from this folder of an installed app, and only under such a name.
    for program in programs:
        z.write(program, "lib/arm64-v8a/" + program.name)
    if len(programs) > 1:
        z.write(apk.parent / "licenses-tor.txt", "assets/licenses-tor.txt")
    z.write(apk.parent / "classes.dex", "classes.dex")
    z.write("LICENSE", "assets/LICENSE")
    # The same catalog of open lists and the same approved subnets as on the desktop, one source for both.
    # The files of the computer, unchanged: the phone and it cannot differ.
    for name in ("unblock/public_sources.json", "unblock/whitelist_data.json", "data/service_sets.json"):
        z.write("../../proxy_workbench/" + name, "assets/" + name.partition("/")[2])
    z.write(apk.parent / "seed_servers.json", "assets/seed_servers.json")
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
