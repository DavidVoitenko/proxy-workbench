# SPDX-License-Identifier: GPL-3.0-only
"""Prepare a versioned Android manifest or sign the verified release input."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

HERE = Path(__file__).resolve().parent
NS = 'http://schemas.android.com/apk/res/android'
PACKAGE = 'org.proxyworkbench.vpn'
APKSIG = 'c070ed1394629d74641aa0906f60b2ffa1ee77e6366a1f93437f59717b1aeb89'
COMPILED = b'\x03\x00\x08\x00'         # the head of an XML file that aapt2 has compiled


def packed(folder):
    """The folder in the APK: aapt2 adds the first Android version that knows a qualifier, unless the folder names one."""
    words = folder.split('-')
    if re.fullmatch(r'v\d+', words[-1]):
        return folder
    return folder + ('-v8' if 'night' in words else '-v4' if 'nodpi' in words else '')


#: The pictures of the source tree under the names that aapt2 gives them. Texts and colours are in resources.arsc.
PICTURES = {f'res/{packed(path.parent.name)}/{path.name}': path for path in (HERE.parent / 'res').glob('*/*')
            if not path.parent.name.startswith('values') and not path.name.startswith('.')}
PAYLOAD = {'AndroidManifest.xml', 'classes.dex', 'lib/arm64-v8a/libowned.so', 'resources.arsc', 'assets/LICENSE',
           'assets/public_sources.json', 'assets/service_sets.json', 'assets/whitelist_data.json', 'assets/seed_servers.json',
           'assets/proxy_lists.json'} | set(PICTURES)

#: What packaging/notices.py says about the libraries of others in the engine.
PAYLOAD.add('assets/THIRD_PARTY_NOTICES.txt')


def version(tag):
    if not re.fullmatch(r'v[1-9][0-9]{0,3}(?:\.(?:0|[1-9][0-9]{0,2})){2}', tag):
        raise ValueError('Expected a stable vMAJOR.MINOR.PATCH tag')
    major, minor, patch = map(int, tag[1:].split('.'))
    code = major * 1_000_000 + minor * 1000 + patch
    if code > 2_100_000_000:
        raise ValueError('Android versionCode limit exceeded')
    return tag[1:], code


def manifest(tag, target):
    name, code = version(tag)
    doc = ET.parse(HERE.parent / 'AndroidManifest.xml')
    root = doc.getroot()
    if root.get('package') != PACKAGE or root.find('application').get(f'{{{NS}}}testOnly') is not None:
        raise ValueError('Refusing to release a test app')
    root.set(f'{{{NS}}}versionName', name)
    root.set(f'{{{NS}}}versionCode', str(code))
    ET.register_namespace('android', NS)
    doc.write(target, encoding='utf-8', xml_declaration=True)


def seeded(data):
    """Where no list can be downloaded, the servers in the package are the only ones. A release without them is a broken build."""
    packed = json.loads(data)
    if not packed.get('open') and not packed.get('nodes'):  # the file of seeds.py, or that of the desktop
        raise ValueError('The app has no servers for the first press: set SEEDS to a file of release/seeds.py')


def inspect(apk, aapt, tag):
    name, code = version(tag)
    badging = subprocess.check_output([aapt, 'dump', 'badging', apk], text=True)
    tree = subprocess.check_output([aapt, 'dump', 'xmltree', apk, '--file', 'AndroidManifest.xml'], text=True)
    if (f"package: name='{PACKAGE}' versionCode='{code}' versionName='{name}'" not in badging or
            f"launchable-activity: name='{PACKAGE}.MainActivity'" not in badging or
            "native-code: 'arm64-v8a'" not in badging or "minSdkVersion:'29'" not in badging or
            "targetSdkVersion:'35'" not in badging or 'android:testOnly' in tree or
            'android:debuggable' in tree or 'android.permission.BIND_VPN_SERVICE' not in tree):
        raise ValueError('Unexpected Android manifest')
    with zipfile.ZipFile(apk) as z:
        if (set(z.namelist()) != PAYLOAD or len(z.namelist()) != len(PAYLOAD) or z.testzip() or
                any(not z.read(name).startswith(COMPILED) if name.endswith('.xml') else z.read(name) != source.read_bytes()
                    for name, source in PICTURES.items())):
            raise ValueError('Unexpected release APK contents')
        seeded(z.read('assets/seed_servers.json'))
        return {key: hashlib.sha256(z.read(key)).digest() for key in PAYLOAD}


def sign(tag, build, destination):
    name, _ = version(tag)
    encoded = os.environ.pop('PWB_ANDROID_KEYSTORE_BASE64', None)
    password = os.environ.pop('PWB_ANDROID_STORE_PASSWORD', None)
    pin = (HERE / 'certificate.sha256').read_text(encoding='ascii').strip()
    if not re.fullmatch('[a-f0-9]{64}', pin):
        raise ValueError('Missing certificate pin')
    source = build / 'release-input.apk'
    library = build.parent / 'apksig.jar'
    if hashlib.sha256(library.read_bytes()).hexdigest() != APKSIG:
        raise ValueError('Untrusted apksig.jar')
    payload = inspect(source, build / 'aapt2', tag)
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / f'workbench-vpn-{name}-android-arm64.apk'
    checksum = target.with_suffix('.apk.sha256')
    if target.exists() or checksum.exists():
        raise FileExistsError('Use a new delivery directory')
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        if encoded is not None or password is not None:
            if not encoded or not password:
                raise ValueError('Both signing secrets are required')
            store = folder / 'signing.p12'
            store.write_bytes(base64.b64decode(b"".join(encoded.encode("ascii").split()), validate=True))
            phrase = password.encode('utf-8')
        else:
            store = Path(os.environ['PWB_ANDROID_KEYSTORE_FILE'])
            phrase = Path(os.environ['PWB_ANDROID_PASSWORD_FILE']).read_bytes().rstrip(b'\r\n')
        signed = folder / target.name
        subprocess.run(['javac', '-proc:none', '-cp', library, '-d', folder, HERE / 'SignApk.java'], check=True)
        subprocess.run(['java', '-cp', os.pathsep.join(map(str, (library, folder))),
                        'SignApk', source, signed, store, pin], input=phrase, check=True)
        if inspect(signed, build / 'aapt2', tag) != payload:
            raise ValueError('Signed APK content differs from input')
        digest = hashlib.sha256(signed.read_bytes()).hexdigest()
        with target.open('xb') as stream, signed.open('rb') as original:
            shutil.copyfileobj(original, stream)
        with checksum.open('x', encoding='ascii', newline='\n') as stream:
            stream.write(f'{digest}  {target.name}\n')
    print(digest, target)


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('action', choices=['manifest', 'seeds', 'sign'])
    parser.add_argument('tag')
    parser.add_argument('build', type=Path)
    parser.add_argument('--dest', type=Path)
    opts = parser.parse_args()
    if opts.action == 'manifest':
        manifest(opts.tag, opts.build / 'AndroidManifest.xml')
    elif opts.action == 'seeds':
        seeded((opts.build / 'seed_servers.json').read_bytes())
    elif opts.dest:
        sign(opts.tag, opts.build.resolve(strict=True), opts.dest)
    else:
        parser.error('sign requires --dest')
