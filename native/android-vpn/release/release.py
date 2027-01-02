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
MAX_SEEDS = 2 << 20                  # ReserveKeeper.asset and OpenNodes.MAX_BYTES
#: What only the updates of the app by itself need. The package for a store that updates it has none of these, see Delivery.java.
SELF_UPDATE = {'android.permission.REQUEST_INSTALL_PACKAGES', 'android.permission.UPDATE_PACKAGES_WITHOUT_USER_ACTION',
               '.UpdateJob', '.Installed'}


def packed(folder):
    """The folder in the APK: aapt2 adds the first Android version that knows a qualifier, unless the folder names one."""
    words = folder.split('-')
    if re.fullmatch(r'v\d+', words[-1]):
        return folder
    return folder + ('-v8' if 'night' in words else '-v4' if 'nodpi' in words else '')


#: The pictures of the source tree under the names that aapt2 gives them. Texts and colours are in resources.arsc.
PICTURES = {f'res/{packed(path.parent.name)}/{path.name}': path for path in (HERE.parent / 'res').glob('*/*')
            if not path.parent.name.startswith('values') and not path.name.startswith('.')}
# A gradient that stands inside a picture becomes a file of its own: aapt2 calls it $<picture>__<number>.xml.
PICTURES |= {f'{name.rpartition("/")[0]}/${path.stem}__{number}.xml': path for name, path in list(PICTURES.items()) if path.suffix == '.xml'
             for number in range(path.read_text(encoding='utf-8').count('<aapt:attr '))}
#: One package for each processor: the part of its file name, and how Android calls the processor.
ABIS = {'arm64': 'arm64-v8a', 'armv7': 'armeabi-v7a', 'x86_64': 'x86_64'}


def contents(kind, *, tor=True):
    """Exactly these files are in a package, so the core of another processor cannot come along."""
    tor = {'lib/arm64-v8a/libtor.so', 'assets/licenses-tor.txt'} if tor and kind == 'arm64' else set()      # see build.sh
    return {'AndroidManifest.xml', 'classes.dex', f'lib/{ABIS[kind]}/libowned.so', 'resources.arsc', 'assets/LICENSE',
            'assets/public_sources.json', 'assets/service_sets.json', 'assets/whitelist_data.json', 'assets/seed_servers.json',
            'assets/proxy_lists.json', 'assets/direct_sites.json', 'assets/contacts.json', 'assets/help_tree.json', 'assets/THIRD_PARTY_NOTICES.txt'} | tor | set(PICTURES)


PAYLOAD = contents('arm64')


def version(tag):
    if not re.fullmatch(r'v[1-9][0-9]{0,3}(?:\.(?:0|[1-9][0-9]{0,2})){2}', tag):
        raise ValueError('Expected a stable vMAJOR.MINOR.PATCH tag')
    major, minor, patch = map(int, tag[1:].split('.'))
    code = major * 1_000_000 + minor * 1000 + patch
    if code > 2_100_000_000:
        raise ValueError('Android versionCode limit exceeded')
    return tag[1:], code


def manifest(tag, target, *, store=False):
    name, code = version(tag)
    doc = ET.parse(HERE.parent / 'AndroidManifest.xml')
    root = doc.getroot()
    if root.get('package') != PACKAGE or root.find('application').get(f'{{{NS}}}testOnly') is not None:
        raise ValueError('Refusing to release a test app')
    root.set(f'{{{NS}}}versionName', name)
    root.set(f'{{{NS}}}versionCode', str(code))
    if store:
        left = set(SELF_UPDATE)
        for parent in (root, root.find('application')):
            for item in list(parent):
                if (word := item.get(f'{{{NS}}}name')) in left:
                    parent.remove(item)
                    left.remove(word)
        if left:
            raise ValueError(f'The manifest no longer names {", ".join(sorted(left))}. Look at SELF_UPDATE again')
    ET.register_namespace('android', NS)
    doc.write(target, encoding='utf-8', xml_declaration=True)


def for_store(tag, build):
    """The manifest and Delivery.java of a package that a store builds and updates itself."""
    manifest(tag, build / 'AndroidManifest.xml', store=True)
    source = (HERE.parent / 'src/update/Delivery.java').read_text(encoding='utf-8')
    ours, theirs = 'boolean STORE = false;', 'boolean STORE = true;'
    if source.count(ours) != 1:
        raise ValueError('Delivery.java has changed')
    (build / 'Delivery.java').write_text(source.replace(ours, theirs), encoding='utf-8')


def seeded(data):
    """
    Where no list can be downloaded, the servers in the package are the only ones. A release without them is a broken build.
    Seeds.java reads the file of seeds.py ("open") and the one of the computer ("nodes"), which build.sh takes when there is no other.
    """
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError('Duplicate field in the server list')
        return obj

    if len(data) > MAX_SEEDS:
        raise ValueError('Server list too large for the app')
    found = json.loads(data.decode('utf-8'), object_pairs_hook=unique)
    if (not isinstance(found, dict) or type(found.get('schema')) is not int or found['schema'] != 1
            or 'open' in found and 'nodes' in found):
        raise ValueError('Unexpected server list format')
    rows = found.get('nodes', found.get('open', []))
    if not isinstance(rows, list) or not all(isinstance(row, dict) and isinstance(row.get('limited', False), bool) for row in rows):
        raise ValueError('Unexpected server list entries')
    if not rows or 'nodes' in found and all(row.get('limited') for row in rows):
        raise ValueError('The app has no servers for the first press: set SEEDS to a file of release/seeds.py')


def inspect(apk, aapt, tag, kind='arm64'):
    name, code = version(tag)
    payload = contents(kind)
    badging = subprocess.check_output([aapt, 'dump', 'badging', apk], text=True)
    tree = subprocess.check_output([aapt, 'dump', 'xmltree', apk, '--file', 'AndroidManifest.xml'], text=True)
    if (f"package: name='{PACKAGE}' versionCode='{code}' versionName='{name}'" not in badging or
            not re.search(r'android:name(?:\([^)]*\))?="\.DiscreetDefault"', tree) or
            not re.search(rf'android:targetActivity(?:\([^)]*\))?="{re.escape(PACKAGE)}\.MainActivity"', tree) or
            not re.search(r'android:allowBackup(?:\([^)]*\))?=false$', tree, re.M) or
            not re.search(r'android:dataExtractionRules(?:\([^)]*\))?=@0x[0-9a-f]+$', tree, re.M) or
            f"native-code: '{ABIS[kind]}'\n" not in badging + '\n' or "minSdkVersion:'26'" not in badging or
            "targetSdkVersion:'35'" not in badging or 'android:testOnly' in tree or
            'android:debuggable' in tree or 'android.permission.BIND_VPN_SERVICE' not in tree):
        raise ValueError('Unexpected Android manifest')
    with zipfile.ZipFile(apk) as z:
        if (set(z.namelist()) != payload or len(z.namelist()) != len(payload) or
                z.getinfo('assets/seed_servers.json').file_size > MAX_SEEDS or z.testzip() or
                any(not z.read(name).startswith(COMPILED) if name.endswith('.xml') else z.read(name) != source.read_bytes()
                    for name, source in PICTURES.items())):
            raise ValueError('Unexpected release APK contents')
        seeded(z.read('assets/seed_servers.json'))
        return {key: hashlib.sha256(z.read(key)).digest() for key in payload}


def inputs(build):
    """What build.sh has made: always the package for arm64, and the others when they were asked for."""
    found = {'arm64': build / 'release-input.apk'}
    found.update((kind, path) for kind in ABIS if (path := build / f'release-input-{kind}.apk').exists())
    return found


def sign(tag, build, destination):
    name, _ = version(tag)
    encoded = os.environ.pop('PWB_ANDROID_KEYSTORE_BASE64', None)
    password = os.environ.pop('PWB_ANDROID_STORE_PASSWORD', None)
    pin = (HERE / 'certificate.sha256').read_text(encoding='ascii').strip()
    if not re.fullmatch('[a-f0-9]{64}', pin):
        raise ValueError('Missing certificate pin')
    library = build.parent / 'apksig.jar'
    if hashlib.sha256(library.read_bytes()).hexdigest() != APKSIG:
        raise ValueError('Untrusted apksig.jar')
    sources = inputs(build)
    payloads = {kind: inspect(source, build / 'aapt2', tag, kind) for kind, source in sources.items()}
    destination.mkdir(parents=True, exist_ok=True)
    targets = {kind: destination / f'workbench-vpn-{name}-android-{kind}.apk' for kind in sources}
    if any(target.exists() or target.with_suffix('.apk.sha256').exists() for target in targets.values()):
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
        subprocess.run(['javac', '-proc:none', '-cp', library, '-d', folder, HERE / 'SignApk.java'], check=True)
        for kind, target in targets.items():
            signed = folder / target.name
            subprocess.run(['java', '-cp', os.pathsep.join(map(str, (library, folder))),
                            'SignApk', sources[kind], signed, store, pin], input=phrase, check=True)
            if inspect(signed, build / 'aapt2', tag, kind) != payloads[kind]:
                raise ValueError('Signed APK content differs from input')
        # Nothing is delivered before all of them are good.
        for target in targets.values():
            signed = folder / target.name
            digest = hashlib.sha256(signed.read_bytes()).hexdigest()
            with target.open('xb') as stream, signed.open('rb') as original:
                shutil.copyfileobj(original, stream)
            with target.with_suffix('.apk.sha256').open('x', encoding='ascii', newline='\n') as stream:
                stream.write(f'{digest}  {target.name}\n')
            print(digest, target)


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('action', choices=['manifest', 'store', 'seeds', 'sign'])
    parser.add_argument('tag')
    parser.add_argument('build', type=Path)
    parser.add_argument('--dest', type=Path)
    opts = parser.parse_args()
    if opts.action == 'manifest':
        manifest(opts.tag, opts.build / 'AndroidManifest.xml')
    elif opts.action == 'store':
        for_store(opts.tag, opts.build)
    elif opts.action == 'seeds':
        with (opts.build / 'seed_servers.json').open('rb') as stream:
            seeded(stream.read(MAX_SEEDS + 1))
    elif opts.dest:
        sign(opts.tag, opts.build.resolve(strict=True), opts.dest)
    else:
        parser.error('sign requires --dest')
