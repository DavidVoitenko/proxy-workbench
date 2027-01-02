"""Press the button of the phone's app. Its real classes run in Robolectric, its real core runs as a process beside it."""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import places


def package_files():
    """The files of the computer that build.sh puts into the package of the app. A new one there is a new one here."""
    script = (places.ROOT / 'native/android-vpn/build.sh').read_text('utf-8')
    found = re.search(r'for name in (\([^)]*\)):\n\s+z\.write\("\.\./\.\./proxy_workbench/" \+ name', script)
    return ast.literal_eval(found[1])


def extra_assets(seat, built):
    """Static assets copied into the lab APK beside the files from package_files()."""
    return (seat / 'seed_servers.json', built / 'proxy_lists.json', built / 'direct_sites.json',
            places.ROOT / 'frontend/contacts.json', places.ROOT / 'native/android-vpn/help_tree.json')


def main():
    seat = Path(sys.argv[1])
    order = json.loads((seat / 'order.json').read_text())
    built = Path(os.environ['LAB_PHONE'])
    home, assets = seat / 'phone', seat / 'assets'
    for folder in (home / 'com/android/tools', assets, seat / 'tmp'):
        folder.mkdir(parents=True)
    for name in package_files():
        (assets / name.partition('/')[2]).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(places.ROOT / 'proxy_workbench' / name, assets / name.partition('/')[2])
    for file in extra_assets(seat, built):
        shutil.copyfile(file, assets / file.name)
    apk, manifest = seat / 'resources.apk', built / 'AndroidManifest.xml'
    subprocess.run([built / 'aapt2', 'link', '-I', built / 'android.jar', '--manifest', manifest, '-o', apk, '-A', assets, built / 'res.zip'], check=True)
    (home / 'com/android/tools/test_config.properties').write_text(
        f'android_merged_manifest={manifest.as_uri()}\nandroid_resource_apk={apk.as_uri()}\nandroid_custom_package=org.proxyworkbench.vpn\n')
    (home / 'robolectric.properties').write_text('qualifiers=en-w392dp-h872dp-port-notnight-440dpi\n')
    jars = [jar for jar in sorted((built / 'libraries').glob('*.jar')) if not jar.name.startswith('android-all-')]
    options = {'java.io.tmpdir': seat / 'tmp', 'java.awt.headless': 'true', 'robolectric.offline': 'true',
               'robolectric.dependency.dir': built / 'libraries', 'lab.seat': seat, 'lab.core': built / 'core',
               'lab.bridge': built / 'bridge', 'lab.tun': 'phone0', 'lab.resolver': places.RESOLVER}
    subprocess.run([(built / 'java.path').read_text('utf-8').strip(), '-Xmx1500m',
                    *(f'--add-opens=java.base/{name}=ALL-UNNAMED' for name in ('java.io', 'java.lang', 'java.lang.reflect', 'java.net', 'java.nio', 'java.util')),
                    *(f'-D{key}={value}' for key, value in options.items()),
                    '-cp', os.pathsep.join(map(str, (home, built / 'classes', built / 'android.jar', *jars))),
                    'org.junit.runner.JUnitCore', 'org.proxyworkbench.vpn.Press'], cwd=seat)
    result = json.loads((seat / 'phone.json').read_text())
    seconds = result.pop('tenths', 0) / 10
    if result['connected']:
        result.update(json.loads((seat / 'connected.at').read_text()), seconds=seconds, **json.loads((seat / 'measured.json').read_text()))
    else:
        result.update(way=None, **({'told_after': seconds} if result.get('told') else {}))
    (seat / 'result.json').write_text(json.dumps(result))


if __name__ == '__main__':
    main()
