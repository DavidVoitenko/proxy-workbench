#!/usr/bin/env python3
"""Compile the phone app for Robolectric with the class of the laboratory in the place of CoreProcess.java.

    build.py OUT            OUT gets classes/, libraries/, android.jar, aapt2, core and the resources
    build.py --fetch OUT    only libraries/. Maven Central refuses many jobs that ask for them at the same time
"""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT / 'native/android-vpn'
#: Maven Central, and the public copy that Google keeps of it. The first one refuses when many machines ask at the same time.
MAVEN = ('https://maven-central.storage-download.googleapis.com/maven2/', 'https://repo.maven.apache.org/maven2/')
# The same files with the same SHA-256 as in native/android-vpn/build.sh.
SDK = ('https://android.googlesource.com/platform/prebuilts/sdk/+/3af7c93524be6f51e092b87b17f009f13ee98b43/35/public/android.jar?format=TEXT',
       '2983733ea44ec808d25ce4cfd64eb48ff32b0cf540921839c2043a0ee8e0b71f')
AAPT = ('https://dl.google.com/dl/android/maven2/com/android/tools/build/aapt2/8.11.1-12782657/aapt2-8.11.1-12782657-linux.jar',
        '5ce2f1c4262b99174047f3d413816c57ceef5fb00a520264cf5ed564576bf250')
JAVA = Path(os.environ['JAVA_HOME']) / 'bin' if os.environ.get('JAVA_HOME') else Path()


def tags():
    """The parts of the core, as build.sh names them."""
    return re.search(r'^\s*tags=(\S+)$', (SOURCE / 'build.sh').read_text('utf-8'), re.MULTILINE)[1]


def fetch(url, digest, path, *others):
    if not path.exists():
        part = path.with_suffix('.part')
        for place in (url, *others):        # A refused machine is told to wait for many minutes, so it does not wait long here.
            done = subprocess.run(['curl', '-q', '-fsSL', '--proto', '=https', '--retry', '4', '--retry-all-errors', '--retry-max-time', '90',
                                   '--connect-timeout', '15', place, '-o', part])
            if not done.returncode:
                break
        else:
            raise SystemExit('Nobody gives ' + path.name)
        part.replace(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise SystemExit('SHA-256 mismatch: ' + path.name)
    return path


def compile(out, android, jars):
    classes, sources = out / 'classes', out / 'src'
    for folder in (classes, sources):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
    shutil.copytree(SOURCE / 'src', sources, dirs_exist_ok=True)
    for file in (HERE / 'replaced').rglob('*.java'):
        place = sources / file.relative_to(HERE / 'replaced')
        if not place.is_file():             # The class has moved. Two of them would not compile, and one of them is not the app's.
            raise SystemExit(f'{file.name} replaces nothing')
        shutil.copyfile(file, place)
    # The app swallows the reasons of a refused start, because they could name an address. The laboratory prints them.
    for name, words in (('TunnelService', ('ex',)), ('MainActivity', ('stale', 'missing', 'refused'))):
        text = (sources / f'{name}.java').read_text('utf-8')
        for word in words:
            text = text.replace(f'catch (Exception {word}) {{', f'catch (Exception {word}) {{ {word}.printStackTrace(System.out);')
        (sources / f'{name}.java').write_text(text, 'utf-8')
    compiler = [JAVA / 'javac', '-proc:none', '-nowarn', '-encoding', 'UTF-8', '-d', classes]
    subprocess.run([*compiler, '--release', '11', '-Xlint:-options', '-cp', android, *sorted(sources.rglob('*.java'))], check=True)
    path = os.pathsep.join(map(str, [classes, android, *(jar for jar in jars if not jar.name.startswith('android-all-'))]))
    subprocess.run([*compiler, '-cp', path, *sorted((HERE / 'lab').rglob('*.java'))], check=True)


def fetch_libraries(out):
    libraries = out / 'libraries'
    libraries.mkdir(parents=True, exist_ok=True)
    rows = [line.split() for line in (HERE / 'deps.lock').read_text().splitlines()]
    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(lambda row: fetch(MAVEN[0] + row[1], row[0], libraries / Path(row[1]).name, *(place + row[1] for place in MAVEN[1:])), rows))


def main():
    if sys.argv[1] == '--fetch':
        return fetch_libraries(Path(sys.argv[2]).resolve())
    out = Path(sys.argv[1]).resolve()
    jars = fetch_libraries(out)
    android = out / 'android.jar'
    android.write_bytes(base64.b64decode(fetch(*SDK, out / 'android.b64').read_bytes()))
    with zipfile.ZipFile(fetch(*AAPT, out / 'aapt2.jar')) as archive:
        (out / 'aapt2').write_bytes(archive.read('aapt2'))
    (out / 'aapt2').chmod(0o755)
    compile(out, android, jars)
    for name in ('proxy_lists', 'direct_sites'):        # The two files that build.sh makes for the package.
        subprocess.run([sys.executable, '-I', '-B', SOURCE / f'release/{name}.py', out / f'{name}.json'], check=True)
    subprocess.run([out / 'aapt2', 'compile', '--dir', SOURCE / 'res', '-o', out / 'res.zip'], check=True)
    shutil.copyfile(SOURCE / 'AndroidManifest.xml', out / 'AndroidManifest.xml')
    (out / 'java.path').write_text(str(Path(shutil.which(JAVA / 'java')).resolve()))     # sudo may choose another one later.
    subprocess.run(['go', 'build', '-mod=readonly', '-trimpath', '-tags', tags(), '-o', out / 'core', '.'], cwd=SOURCE / 'engine', check=True,
                   env=dict(os.environ, CGO_ENABLED='0'))


if __name__ == '__main__':
    main()
