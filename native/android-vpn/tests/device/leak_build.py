# SPDX-License-Identifier: GPL-3.0-only
"""Pair the x86_64 test build with its instrumentation, using the tools from build.sh."""
from pathlib import Path
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from accept import APP, require, sign_pair


#: The instrumentation of each test: its manifest and its classes.
TESTS = {"leak": ("LeakCheck", "LeakStream"), "life": ("LifeSetup", "LifeProbe"), "second": ("OtherCheck",), "voice": ("Voice",)}


def build(source, work, test="leak"):
    out = source.parent
    work.mkdir()
    manifest = subprocess.check_output(
        [out / "aapt2", "dump", "xmltree", source, "--file", "AndroidManifest.xml"], text=True)
    require(source.name == "workbench-vpn-x86_64-test.apk" and f'package="{APP}"' in manifest and
            any("android:testOnly" in line and "true" in line for line in manifest.splitlines()),
            "Only the isolated x86_64 test package can be paired")

    def run(*args, **kwargs):
        subprocess.run(args, cwd=work, check=True, **kwargs)

    sdk = out / "android.jar"
    app = out / "classes.jar"
    run("javac", "--release", "8", "-Xlint:-options", "-cp", f"{sdk}:{app}", "-d", "classes",
        *(HERE / f"{name}.java" for name in TESTS[test]))
    run("java", "-cp", out.parent / "r8.jar", "com.android.tools.r8.D8", "--min-api", "26",
        "--lib", sdk, "--classpath", app, "--output", ".", *sorted((work / "classes").rglob("*.class")))
    run(out / "aapt2", "link", "-I", sdk, "--manifest", HERE / f"{test}.xml", "-o", "runner-input.apk")
    with zipfile.ZipFile(work / "runner-input.apk", "a", zipfile.ZIP_DEFLATED) as archive:
        archive.write(work / "classes.dex", "classes.dex")
    # The packages for other devices have keys of their own. second.py needs one that the same publisher has signed.
    other = [(out / f"workbench-vpn-{kind}-test.apk", f"other-{kind}.apk") for kind in ("armv7", "arm64")] if test == "second" else []
    sign_pair(work, run, ("java", "-cp", f"{out.parent}/apksig.jar:{out}/jvm"), source, *other)
    with zipfile.ZipFile(source) as before, zipfile.ZipFile(work / "app.apk") as after:
        require(before.namelist() == after.namelist() and all(before.read(n) == after.read(n)
                for n in before.namelist()), "Signing changed the test application")


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), *(word.removeprefix("--") for word in sys.argv[3:]))
