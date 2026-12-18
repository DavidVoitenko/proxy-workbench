# SPDX-License-Identifier: GPL-3.0-only
"""Prepare four ephemeral testOnly APKs in the isolated Linux ARM64 guest."""
import base64
import hashlib
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
LAB = Path("/lab")
TESTS = LAB / "tests"
WORK = Path("/tmp/sign")
RUNNER = "org.proxyworkbench.vpn.privatelab"
APP = "org.proxyworkbench.vpn.test"


def manifest(package):
    if package == RUNNER:
        target = APP
        instrument = ".TunnelCheck"
        activity = ""
        permissions = ""
    else:
        target = package
        instrument = "org.proxyworkbench.probes.Probe"
        activity = """
        <activity android:name="org.proxyworkbench.probes.Probe$Launcher" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN"/>
                <category android:name="android.intent.category.LAUNCHER"/>
            </intent-filter>
        </activity>"""
        permissions = """
    <uses-permission android:name="android.permission.INTERNET"/>
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE"/>"""
    return f"""<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{package}">
    <uses-sdk android:minSdkVersion="29" android:targetSdkVersion="35"/>{permissions}
    <application android:testOnly="true" android:allowBackup="false" android:label="Private lab">{activity}
    </application>
    <instrumentation android:name="{instrument}" android:targetPackage="{target}"/>
</manifest>"""


def run(*args, **kwargs):
    subprocess.run(args, cwd=WORK, check=True, **kwargs)


def prepare():
    if not __debug__ or sys.platform != "linux" or os.geteuid() != 0:
        raise RuntimeError("Requires a disposable guest")
    assert Path("/scripts/mode").read_text() == "test"
    os.umask(0o077)
    sys.path.insert(0, str(TESTS / "device"))
    import accept

    WORK.mkdir()
    source = LAB / "source.apk"
    digest = Path("/scripts/apk.sha").read_text().strip()
    accept.checked(source, digest)
    print("INPUT_SHA256", digest)
    for name, sha in [
        ("apksig.jar", "c070ed1394629d74641aa0906f60b2ffa1ee77e6366a1f93437f59717b1aeb89"),
        ("r8.jar", "f94dae9f2c852ad80115ad6e8ba803c6cdf8f01c137c96d7afd98482cdbc5f5a"),
    ]:
        (WORK / name).write_bytes(accept.checked(LAB / name, sha))
    stubs = accept.checked(LAB / "android.jar.b64",
                           "2983733ea44ec808d25ce4cfd64eb48ff32b0cf540921839c2043a0ee8e0b71f")
    (WORK / "android.jar").write_bytes(base64.b64decode(stubs))
    run("javac", "-cp", "apksig.jar", "-d", "host", TESTS / "device/Verify.java", TESTS / "TestApk.java")
    java = ("java", "-cp", "apksig.jar:host")
    run(*java, "Verify", source)
    tree = subprocess.check_output(["aapt2", "dump", "xmltree", source, "--file", "AndroidManifest.xml"], text=True)
    assert f'A: package="{APP}" ' in tree and "android:testOnly(0x01010272)=true" in tree
    assert '="Workbench VPN (test)"' in tree
    original = accept.payload(source)
    for file in ["TunnelCheck.java", "Probe.java"]:
        print(file, hashlib.sha256((HERE / file).read_bytes()).hexdigest())
    run("javac", "--release", "8", "-Xlint:-options", "-encoding", "UTF-8", "-cp", "android.jar",
        "-d", "classes", HERE / "TunnelCheck.java", HERE / "Probe.java")
    run("jar", "cf", "lab.jar", "-C", "classes", ".")
    run("java", "-cp", "r8.jar", "com.android.tools.r8.D8", "--min-api", "29", "--lib",
        "android.jar", "--output", ".", "lab.jar")

    pairs = [(source, "app.apk")]
    for package, stem in [(RUNNER, "runner"), ("org.example.route.one", "one"), ("org.example.route.two", "two")]:
        xml = WORK / "AndroidManifest.xml"
        xml.write_text(manifest(package))
        unsigned = WORK / (stem + "-input.apk")
        run("aapt2", "link", "-I", "/android/system/framework/framework-res.apk", "--manifest", xml, "-o", unsigned)
        with zipfile.ZipFile(unsigned, "a", zipfile.ZIP_DEFLATED) as archive:
            archive.write(WORK / "classes.dex", "classes.dex")
        pairs.append((unsigned, stem + ".apk"))

    password = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory(dir=WORK) as temp:
        key = Path(temp) / "lab.p12"
        run("keytool", "-genkeypair", "-alias", "test", "-keystore", key, "-storetype", "PKCS12",
            "-storepass:env", "LAB_PASSWORD", "-dname", "CN=Disposable network lab", "-validity", "1",
            "-keyalg", "RSA", "-keysize", "3072", stdin=subprocess.DEVNULL, env={**os.environ, "LAB_PASSWORD": password})
        for src, dest in pairs:
            run(*java, "TestApk", src, dest, key, input=password.encode("ascii"))
    assert accept.payload(WORK / "app.apk") == original
    print("Verified all four temporary APK signatures and original app payload")


if __name__ == "__main__":
    prepare()
