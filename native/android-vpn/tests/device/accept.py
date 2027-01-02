#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Check a local --test-only build. ADB is opt-in and always serial-scoped."""

import argparse
import base64
import hashlib
import os
from pathlib import Path
import platform
import re
import secrets
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
APP = "org.proxyworkbench.vpn.test"
RUNNER = "org.proxyworkbench.vpn.acceptance"


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def checked(path, digest):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, f"SHA-256 mismatch for {path.name}")
    return data


def payload(apk):
    with zipfile.ZipFile(apk) as archive:
        names = archive.namelist()
        pictures = {f"res/{path.parent.name}/{path.name}" for path in (HERE.parents[1] / "res").glob("*/*")
                    if not path.parent.name.startswith("values") and not path.name.startswith(".")}
        expected = {"AndroidManifest.xml", "resources.arsc", "classes.dex",
                    "lib/arm64-v8a/libowned.so", "assets/LICENSE", "assets/public_sources.json",
                    "assets/whitelist_data.json", "assets/seed_servers.json"} | pictures
        require(len(names) == len(expected) and set(names) == expected and
                all(archive.read(name).startswith(b"\x03\x00\x08\x00") for name in pictures if name.endswith(".xml")),
                "Unexpected test APK contents")
        return {name: hashlib.sha256(archive.read(name)).digest() for name in names}


def prepare(apk, digest, work):
    # Use the pinned build cache, never execute files supplied alongside an APK unchecked.
    source = work / "source.apk"
    source.write_bytes(checked(apk, digest))
    original = payload(source)
    cache = apk.parent.parent
    host, aapt_hash = {
        "Darwin": ("osx", "edd0a952e3c0e973fb2f44d83541ba42b528bac7daf47841a79ede5cc6cadf7e"),
        "Linux": ("linux", "5ce2f1c4262b99174047f3d413816c57ceef5fb00a520264cf5ed564576bf250"),
    }[platform.system()]
    release = f"aapt2-8.11.1-12782657-{host}.jar"
    for name, sha in [
        (release, aapt_hash),
        ("apksig.jar", "c070ed1394629d74641aa0906f60b2ffa1ee77e6366a1f93437f59717b1aeb89"),
        ("r8.jar", "f94dae9f2c852ad80115ad6e8ba803c6cdf8f01c137c96d7afd98482cdbc5f5a"),
    ]:
        (work / name).write_bytes(checked(cache / name, sha))
    stubs = checked(cache / "android.jar.b64",
                    "2983733ea44ec808d25ce4cfd64eb48ff32b0cf540921839c2043a0ee8e0b71f")
    (work / "android.jar").write_bytes(base64.b64decode(stubs))
    with zipfile.ZipFile(work / release) as archive:
        (work / "aapt2").write_bytes(archive.read("aapt2"))
    (work / "aapt2").chmod(0o700)

    def run(*args, **kwargs):
        subprocess.run(args, cwd=work, check=True, **kwargs)

    run("javac", "-cp", "apksig.jar", "-d", "host", HERE / "Verify.java", HERE.parent / "TestApk.java")
    java = ("java", "-cp", "apksig.jar:host")
    run(*java, "Verify", source)
    manifest = subprocess.check_output(
        ["./aapt2", "dump", "xmltree", source, "--file", "AndroidManifest.xml"], cwd=work, text=True)
    require(f'A: package="{APP}" ' in manifest and
            "android:testOnly(0x01010272)=true" in manifest and
            '="Workbench VPN (test)"' in manifest,
            "Expected the isolated testOnly app")
    print("Verified input hash, signatures, package and test flag", flush=True)

    run("javac", "--release", "8", "-Xlint:-options", "-encoding", "UTF-8", "-cp", "android.jar",
        "-d", "classes", HERE / "DeviceCheck.java")
    run("jar", "cf", "runner.jar", "-C", "classes", ".")
    run("java", "-cp", "r8.jar", "com.android.tools.r8.D8", "--min-api", "29", "--lib",
        "android.jar", "--output", ".", "runner.jar")
    run("./aapt2", "link", "-I", "android.jar", "--manifest", HERE / "AndroidManifest.xml",
        "-o", "runner-input.apk")
    with zipfile.ZipFile(work / "runner-input.apk", "a", zipfile.ZIP_DEFLATED) as archive:
        archive.write(work / "classes.dex", "classes.dex")

    sign_pair(work, run, java, source)
    require(payload(work / "app.apk") == original, "Signing changed the app payload")
    print("Built and verified both test APKs with identical app contents", flush=True)


def sign_pair(work, run, java, source, *more):
    """`more`: other packages under the same new key, each with the name of its signed file."""
    # Android requires matching signers for instrumentation. Never keep or reuse a build key.
    password = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        key = Path(tmp) / "temporary.p12"
        run("keytool", "-genkeypair", "-alias", "test", "-keystore", key, "-storetype", "PKCS12",
            "-storepass:env", "PWB_EPHEMERAL_PASSWORD", "-dname", "CN=Workbench acceptance only",
            "-validity", "1", "-keyalg", "RSA", "-keysize", "3072", stdin=subprocess.DEVNULL,
            env={**os.environ, "PWB_EPHEMERAL_PASSWORD": password})
        for src, dest in [(source, "app.apk"), ("runner-input.apk", "runner.apk"), *more]:
            run(*java, "TestApk", src, dest, key, input=password.encode("ascii"))


def exercise(adb, work):
    def shell(*args):
        return adb("shell", *args).strip()

    require(adb("get-state").strip() == "device", "Test device unavailable")
    require(shell("am", "get-current-user") == "0" and
            shell("pm", "list", "users").count("UserInfo{") == 1, "Use a single-user test device")
    require(int(shell("getprop", "ro.build.version.sdk")) >= 29 and
            "arm64-v8a" in shell("getprop", "ro.product.cpu.abilist").split(","),
            "Android 10+ arm64 required")
    packages = shell("pm", "list", "packages", "-u").splitlines()
    require("package:android" in packages and
            not any(f"package:{pkg}" in packages for pkg in (APP, RUNNER)),
            "Cannot verify a clean device or a test package already exists")
    installed = []
    try:
        for pkg, filename in [(APP, "app.apk"), (RUNNER, "runner.apk")]:
            result = adb("install", "--user", "0", "-R", "-t", str(work / filename))
            require("Success" in result.splitlines(), f"Failed installing {pkg}")
            installed.append(pkg)
        result = shell("am", "instrument", "--user", "0", "-w", f"{RUNNER}/.DeviceCheck")
        stage = re.search(r"^INSTRUMENTATION_RESULT: stage=([a-z-]+)$", result, re.MULTILINE)
        require(stage and stage[1] == "passed" and result.endswith("INSTRUMENTATION_CODE: -1"),
                "Device acceptance failed at " + (stage[1] if stage else "instrumentation"))
    finally:
        errors = []
        for pkg in reversed(installed):
            try:
                if adb("uninstall", pkg).strip() != "Success":
                    errors.append(pkg)
            except (OSError, subprocess.SubprocessError):
                errors.append(pkg)
        require(not errors, "Check cleanup on the test device for " + ", ".join(errors))
    print("Device passed import, rejection, Keystore, VPN cancellation and deletion. Test apps removed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path, help="test APK in its original build directory")
    parser.add_argument("sha256", help="digest printed by the trusted local build")
    parser.add_argument("--serial", help="install and test on this clean offline Android device only")
    args = parser.parse_args()
    if args.serial is not None:
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.serial), "Specify a USB/AVD serial")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        prepare(args.apk.resolve(), args.sha256, work)
        if args.serial is None:
            print("Host check only. No ADB calls or Android checks.")
            return

        def adb(*command):
            return subprocess.check_output(["adb", "-s", args.serial, *command], timeout=120, text=True)

        exercise(adb, work)


if __name__ == "__main__":
    try:
        main()
    except subprocess.SubprocessError as error:
        raise SystemExit(f"Command failed: {error}") from None
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        raise SystemExit(str(error)) from None
