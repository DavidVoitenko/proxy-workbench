#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Standalone build. Test and release signing use separate identities.
#
# ABIS names the processors, one package for each: arm64-v8a (the default, nearly every phone), armeabi-v7a (older and small
# phones, many TV boxes), x86_64 (Chromebooks, emulators, some boxes). For arm64-v8a Go is enough. It links the other two only
# with the C compiler of the Android NDK, whose folder is NDK or ANDROID_NDK_HOME.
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
ABIS=${ABIS:-arm64-v8a}
api=26  # Android 8, the oldest version that the app supports
ndk=
for abi in $ABIS; do
  case "$abi" in
    arm64-v8a) ;;
    armeabi-v7a|x86_64)
      if [ -z "$ndk" ]; then
        ndk=${NDK:-${ANDROID_NDK_HOME:-}}
        for ndk in "$ndk"/toolchains/llvm/prebuilt/*/bin; do break; done
        if [ ! -x "$ndk/x86_64-linux-android$api-clang" ]; then
          echo "$abi needs the Android NDK: set NDK to its folder" >&2; exit 1
        fi
      fi ;;
    *) echo "Unknown processor in ABIS: $abi" >&2; exit 2 ;;
  esac
done
if [ "$mode" = release ]; then case " $ABIS " in *' arm64-v8a '*) ;; *) echo 'A release has the package for arm64-v8a' >&2; exit 2 ;; esac; fi
if [ -n "$ndk" ]; then echo "Android NDK $(sed -n 's/^Pkg.Revision *= *//p' "$ndk/../../../../../source.properties")"; fi
python3 -I -B ../../tests/android/test_android_doors.py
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
# Banks, payments and accounts of sellers, which no server of a stranger may carry. Also the list of the computer.
python3 -I -B release/direct_sites.py "$out/direct_sites.json"
export GOTOOLCHAIN=local CGO_ENABLED=0
(
  cd engine
  go mod download
  go mod verify
  tags=with_gvisor,cmfa,no_tailscale,no_zerotier,no_easytier,with_low_memory,no_fake_tcp,no_naive
  go test -count=1 -mod=readonly -tags $tags -timeout 900s .
  # The calls of Snowflake need the list of network interfaces, which Android gives to nobody in the usual way. The library
  # that reads it another way (github.com/wlynxg/anet) reaches into the package net, so the linker must let it.
  for abi in $ABIS; do
    mkdir "$out/$abi"
    set -- build -mod=readonly -buildvcs=false -trimpath -o "$out/$abi/libowned.so"
    # Only the start of a thread comes from C then. Names and users stay in Go, as in the package for arm64.
    c="-s -w -buildid= -checklinkname=0 -linkmode=external -extldflags '-Wl,-z,max-page-size=16384 -Wl,--build-id=none'"
    case "$abi" in
      arm64-v8a) GOOS=android GOARCH=arm64 go "$@" -tags $tags -ldflags '-s -w -buildid= -checklinkname=0' . ;;
      armeabi-v7a) GOOS=android GOARCH=arm GOARM=7 CGO_ENABLED=1 CC="$ndk/armv7a-linux-androideabi$api-clang" \
        go "$@" -tags $tags,netgo,osusergo -ldflags "$c" . ;;
      x86_64) GOOS=android GOARCH=amd64 CGO_ENABLED=1 CC="$ndk/x86_64-linux-android$api-clang" \
        go "$@" -tags $tags,netgo,osusergo -ldflags "$c" . ;;
    esac
  done
)
# Classes without Android run on the JVM. The first import of an Android class takes a file off this list.
plain=
for file in $(find src -name '*.java' | sort); do
  if ! grep -Eq '^import android|android\.os\.|Context context|extends Screen' "$file"; then plain="$plain $file"; fi
done
# shellcheck disable=SC2086  # The names have no spaces.
javac -encoding UTF-8 -d "$out/jvm" $plain $(find tests/unit -name '*.java')
for name in state.TextsTest state.PhoneOptionsTest state.PassingTest search.SealTest search.TaskTest state.CallsTest state.PacketLossTest state.PauseTimerTest state.RotateTest state.AutoNetTest state.DiscreetTest state.PhoneMoveTest state.WidgetFaceTest state.PowerGuideTest state.RecentCountriesTest state.PolishTest state.OfferTest servers.PoolTest session.RecoveryTest session.WakeGraceTest session.PowerBudgetTest session.VpnRequestTest session.BesideTest usb.UsbProxyTest servers.OpenNodesTest servers.OvpnFileTest session.HealthTest search.AutoWayTest search.LearnedTest search.HostingTest state.MomentTest servers.ProxyLinesTest search.ReserveTest search.QueueTest search.AtlasTest search.NetStateTest check.CheckTest check.SelfCheckTest state.CardTest state.PhoneTest qr.QrTest state.TraceTest check.ProofTest search.PairsTest check.ServicesTest servers.ProxyFinderTest state.TileTest state.ProjectTest state.LinksTest state.SupportReportTest servers.FamilyTest state.TelevisionTest state.OldAndroidTest update.OtherDeviceTest state.HelpTreeTest update.SpareNoteTest servers.KitFileTest; do
  PWB_SEEDS="$seeds" PWB_PROXY_LISTS="$out/proxy_lists.json" PWB_DIRECT_SITES="$out/direct_sites.json" java -cp "$out/jvm" "org.proxyworkbench.vpn.$name"
done
java -cp "$out/jvm" org.proxyworkbench.vpn.servers.LocalPageTest
for name in state.EventsTest session.UsageTest search.AwayTest servers.SharedTest; do java -cp "$out/jvm" "org.proxyworkbench.vpn.$name"; done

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
            authority = f"{{{ns}}}authorities"
            element.set(authority, element.get(authority).replace(package + ".", package + ".test.", 1))
    tree.write(build/"AndroidManifest.xml", encoding="utf-8", xml_declaration=True)
PY

javac --release 8 -Xlint:-options -encoding UTF-8 -cp "$out/android.jar" -d "$out/classes" $(find src -name '*.java')
jar cf "$out/classes.jar" -C "$out/classes" .
java -cp "$OUT_DIR/r8.jar" com.android.tools.r8.D8 --min-api 26 --lib "$out/android.jar" \
  --output "$out" "$out/classes.jar"
# A method that Android 8 does not have ends the app at its first use, and the stubs above are those of Android 15.
mkdir "$out/levels"
javac -cp "$OUT_DIR/r8.jar" -d "$out/levels" tests/levels/Levels.java
java -cp "$OUT_DIR/r8.jar:$out/levels" Levels "$out/android.jar" "$out/classes.jar" "$out/levels"
python3 -I -B tests/levels/check.py "$out/classes" "$out/levels/classes.dex"
# The licences of every library in the finished engine. One that is unknown, or does not go together with the GPL-3.0, ends the build.
tor=
if [ -f "$out/licenses-tor.txt" ]; then tor="--tor=$out/licenses-tor.txt"; fi
python3 -I -B ../../packaging/notices.py android --binary "$out/${ABIS%% *}/libowned.so" --seeds "$seeds" ${tor:+"$tor"} --out "$out/THIRD_PARTY_NOTICES.txt"
java -cp "$out/jvm" org.proxyworkbench.vpn.state.LicencesTest "$out/THIRD_PARTY_NOTICES.txt"
manifest=AndroidManifest.xml
if [ "$mode" != unsigned ]; then manifest="$out/AndroidManifest.xml"; fi
# Texts and colours end in resources.arsc. The pictures stay files, and release.py accepts exactly those of res/.
"$out/aapt2" compile --dir res -o "$out/res.zip"
"$out/aapt2" link -I "$out/android.jar" --manifest "$manifest" -o "$out/base.apk" "$out/res.zip"
for abi in $ABIS; do
  # The names of the files that people get, the ones of Updates.java and release.py.
  case "$abi" in
    arm64-v8a) short=arm64 input=input ;;
    armeabi-v7a) short=armv7 input=input-armv7 ;;
    *) short=$abi input=input-$abi ;;
  esac
  case "$mode" in
    test) apk="$out/test-$input.apk" ;;
    release) apk="$out/release-$input.apk" ;;
    *) apk="$out/workbench-vpn-$short-unsigned.apk" ;;
  esac
  cp "$out/base.apk" "$apk"
python3 - "$apk" "$abi" <<'PY'
import hashlib, pathlib, struct, sys, zipfile
apk, abi = pathlib.Path(sys.argv[1]), sys.argv[2]
wide = abi != "armeabi-v7a"
machine = {"arm64-v8a": 183, "armeabi-v7a": 40, "x86_64": 62}[abi]
programs = [apk.parent / abi / "libowned.so"]
# The Tor Project builds for every processor, but this app has tried tor only on this one. Elsewhere it does not offer the way.
if abi == "arm64-v8a" and (apk.parent / "libtor.so").exists():
    programs.append(apk.parent / "libtor.so")
for program in programs:
    with program.open("rb") as f:
        h = f.read(64)
        if h[:6] != (b"\x7fELF\x02\x01" if wide else b"\x7fELF\x01\x01") or struct.unpack_from("<HH", h, 16) != (3, machine):
            raise SystemExit(f"Expected an Android PIE for {abi}: {program.name}")
        f.seek(struct.unpack_from("<Q", h, 32)[0] if wide else struct.unpack_from("<I", h, 28)[0])
        for _ in range(struct.unpack_from("<H", h, 56 if wide else 44)[0]):
            fields = struct.unpack("<IIQQQQQQ", f.read(56)) if wide else struct.unpack("<8I", f.read(32))
            if fields[0] == 1 and fields[-1] < 16384:
                raise SystemExit("ELF segment lacks 16 KiB alignment: " + program.name)
with zipfile.ZipFile(apk, "a", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    # Android runs programs only from this folder of an installed app, and only under such a name.
    for program in programs:
        z.write(program, f"lib/{abi}/{program.name}")
    if len(programs) > 1:
        z.write(apk.parent / "licenses-tor.txt", "assets/licenses-tor.txt")
    z.write(apk.parent / "classes.dex", "classes.dex")
    z.write("LICENSE", "assets/LICENSE")
    # The same catalog of open lists and the same approved subnets as on the desktop, one source for both.
    # The files of the computer, unchanged: the phone and it cannot differ.
    for name in ("unblock/public_sources.json", "unblock/whitelist_data.json", "data/service_sets.json"):
        z.write("../../proxy_workbench/" + name, "assets/" + name.partition("/")[2])
    z.write("../../frontend/contacts.json", "assets/contacts.json")
    z.write("help_tree.json", "assets/help_tree.json")
    for name in ("seed_servers.json", "proxy_lists.json", "direct_sites.json", "THIRD_PARTY_NOTICES.txt"):
        z.write(apk.parent / name, "assets/" + name)
with zipfile.ZipFile(apk) as z:
    if z.testzip() is not None or not z.read("classes.dex").startswith(b"dex\n"):
        raise SystemExit("Damaged APK")
    table = z.getinfo("resources.arsc")
    z.fp.seek(table.header_offset + 26)
    lengths = struct.unpack("<HH", z.fp.read(4))
    if table.compress_type != zipfile.ZIP_STORED or (z.fp.tell()+sum(lengths)) % 4:
        raise SystemExit("Invalid resources alignment")
if not apk.name.startswith("test-input"): print(hashlib.sha256(apk.read_bytes()).hexdigest(), apk)
PY
if [ "$mode" = test ]; then
  javac -cp "$OUT_DIR/apksig.jar" -d "$out/jvm" tests/TestApk.java
  python3 - "$OUT_DIR" "$out" "$apk" "$short" <<'PY'
import hashlib, os, pathlib, secrets, subprocess, sys, tempfile
cache, build, source = map(pathlib.Path, sys.argv[1:4])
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
    target = build/f"workbench-vpn-{sys.argv[4]}-test.apk"
    subprocess.run(["java", "-cp", str(cache/"apksig.jar") + os.pathsep + str(build/"jvm"),
                    "TestApk", source, target, file], input=password.encode("ascii"), check=True)
    print(hashlib.sha256(target.read_bytes()).hexdigest(), target)
PY
  apk="$out/workbench-vpn-$short-test.apk"
fi
"$out/aapt2" dump badging "$apk" | grep -E '^(package:|launchable-activity:|leanback-launchable-activity:|native-code:)'
done

if [ "$mode" = release ]; then
  if [ "$1" = --release ]; then
    python3 -I -B release/release.py sign "$tag" "$out" --dest "$out/dist"
  else
    printf '%s\n' "$out" > "$OUT_DIR/release-build-path"
  fi
fi
