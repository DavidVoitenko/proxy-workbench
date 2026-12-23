# SPDX-License-Identifier: GPL-3.0-only
"""Runs the app in Robolectric, with the real services, pages and touches. Only the core is missing.

    stand.py BUILD WORK TEST...      BUILD: a build.* folder of build.sh, WORK: an empty or used folder, TEST: Auto, Real or Taps
    stand.py --fetch WORK            only the libraries

The libraries come from Maven Central, each with a pinned SHA-256. TAPS_PAGE names the pages that Taps opens.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1]
MAVEN = 'https://repo.maven.apache.org/maven2/'
JAVA = Path(os.environ['JAVA_HOME']) / 'bin' if os.environ.get('JAVA_HOME') else Path()


def dependency(line, folder):
    digest, artifact = line.split()
    path = folder / Path(artifact).name
    if not path.exists():
        part = path.with_suffix('.part')
        subprocess.run(['curl', '-fsSL', '--proto', '=https', '--retry', '8', '--retry-all-errors', '--retry-max-time', '600', '--connect-timeout', '15', MAVEN + artifact, '-o', part], check=True)
        part.replace(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        sys.exit('SHA-256 mismatch: ' + path.name)
    return path


def fetch(work):
    folder = Path(work).resolve() / 'libraries'
    folder.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(2) as pool:         # Maven Central refuses a client that asks for much at once
        return folder, list(pool.map(lambda line: dependency(line, folder), (HERE / 'deps.lock').read_text().splitlines()))


def main(build, work, *tests):
    if build == '--fetch':
        return fetch(work)
    build, work = Path(build).resolve(strict=True), Path(work).resolve()
    job = work / 'job'
    if job.exists():
        sys.exit(f'{job} is there already, choose another folder')
    libraries, jars = fetch(work)
    android, aapt = build / 'android.jar', build / 'aapt2'
    classes, tmp = job / 'classes', job / 'tmp'
    for folder in (classes / 'com/android/tools', tmp, job / 'assets'):
        folder.mkdir(parents=True)
    for name in ('public_sources.json', 'whitelist_data.json'):
        shutil.copyfile(SOURCE.parents[1] / 'proxy_workbench/unblock' / name, job / 'assets' / name)
    shutil.copyfile(SOURCE.parents[1] / 'proxy_workbench/data/service_sets.json', job / 'assets/service_sets.json')
    shutil.copyfile(build / 'proxy_lists.json', job / 'assets/proxy_lists.json')      # build.sh has made it
    # The scenarios count servers, so the packed ones, which change with every release, stay out.
    (job / 'assets/seed_servers.json').write_text('{"schema":1,"open":[],"limited":{}}')

    def run(*command):
        subprocess.run(list(map(str, command)), check=True, cwd=job, env=dict(os.environ, TMPDIR=str(tmp)))

    manifest, apk = SOURCE / 'AndroidManifest.xml', job / 'resources.apk'
    run(aapt, 'compile', '--dir', SOURCE / 'res', '-o', 'res.zip')
    run(aapt, 'link', '-I', android, '--manifest', manifest, '-o', apk, '-A', 'assets', 'res.zip')
    compiler = [JAVA / 'javac', '-proc:none', '-encoding', 'UTF-8', '-d', classes]
    run(*compiler, '--release', '8', '-Xlint:-options', '-cp', android, *sorted((SOURCE / 'src').glob('*.java')))
    # Android itself belongs only to the class loader of Robolectric.
    path = os.pathsep.join(map(str, [classes, android, *(jar for jar in jars if not jar.name.startswith('android-all-'))]))
    run(*compiler, '-cp', path, *sorted((HERE / 'harness').glob('*.java')))
    (classes / 'com/android/tools/test_config.properties').write_text(
        f'android_merged_manifest={manifest.as_uri()}\nandroid_resource_apk={apk.as_uri()}\nandroid_custom_package=org.proxyworkbench.vpn\n')
    (classes / 'robolectric.properties').write_text('qualifiers=en-w392dp-h872dp-port-notnight-440dpi\n')
    run(JAVA / 'java', f'-Djava.io.tmpdir={tmp}', '-Djava.awt.headless=true', '-Xmx3g', '-Drobolectric.offline=true',
        f'-Drobolectric.dependency.dir={libraries}', '-cp', path, 'org.junit.runner.JUnitCore', *('org.proxyworkbench.vpn.' + test for test in tests))


if __name__ == '__main__':
    try:
        main(*sys.argv[1:])
    except subprocess.CalledProcessError as error:
        sys.exit(f'{Path(error.cmd[0]).name} failed ({error.returncode})')
