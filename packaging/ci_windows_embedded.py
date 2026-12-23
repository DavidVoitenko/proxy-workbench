"""Build and exercise an unsigned embedded Windows ZIP in the manual CI job."""
from __future__ import annotations

import argparse
import json
import locale
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_windows_embedded as builder
import ci_windows
import embedded_launcher
from proxy_workbench import __version__
from proxy_workbench.desktop import host as desktop
from proxy_workbench.delivery import portable_wheels as wheels
from proxy_workbench.base.branding import PRODUCT_NAME
from verify_delivery import CheckError, _marker_version, stop, verify_service_catalog, wait_for_gui_page

BUNDLE = f'proxy-workbench-{__version__}-windows-x64-embedded.zip'
PRIVATE = ('data', 'cache', 'logs')


def build(inputs, out, version, runtime_sha256):
    if builder._host_python() != version:
        raise CheckError('The build interpreter must match WINDOWS_EMBED_PYTHON_VERSION')
    wheel, = inputs.glob('*.whl')
    wheelhouse = inputs / 'wheels'
    # The build interpreter initially has only pip. Use the same offline
    # resolver as offline-kit without importing the application CLI yet.
    payload, lock = wheels._resolve(wheelhouse, (builder.ROOT / wheels.ROOTS).read_bytes())
    for name in (wheels.ROOTS, wheels.LOCK):
        with (wheelhouse / name).open('xb') as stream:
            stream.write(payload[name])
    out.mkdir()
    report = builder.build(
        runtime=inputs / f'python-{version}-embed-amd64.zip', runtime_sha256=runtime_sha256,
        wheel=wheel, wheel_sha256=desktop.sha256_file(wheel), wheelhouse=wheelhouse,
        lock_sha256=lock['lock_sha256'], out=out, include_preview=True)
    (out / wheels.LOCK).write_bytes(payload[wheels.LOCK])
    (out / 'receipt.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    (out / (BUNDLE + '.sha256')).write_bytes(f"{report['zip_sha256']}  {BUNDLE}\n".encode('ascii'))
    print(json.dumps(report, indent=2))


def launch(root, home, version):
    env = ci_windows.environment(home)
    # Keep the runner's installed Python and scripts off the program search path.
    system = Path(env['SYSTEMROOT'])
    env['PATH'] = os.pathsep.join(map(str, (system / 'System32', system)))
    cli = root / 'proxy-workbench-cli.cmd'

    def run(option):
        return subprocess.check_output([cli, option], env=env, cwd=home, timeout=90)

    def host_report(option):
        raw = run(option)
        try:
            return json.loads(raw)
        except UnicodeDecodeError:
            # CPython in isolated mode ignores PYTHONUTF8 on Windows pipes.
            return json.loads(raw.decode(locale.getencoding()))

    if run('--version').strip() != f'{PRODUCT_NAME} {__version__}'.encode():
        raise CheckError('Unexpected embedded application version')
    paths = host_report('--print-paths')
    layout = paths['layout']
    if (paths['frozen'] is not False or paths['writable'] is not True or paths['python'] != version
            or Path(paths['executable']) != root / 'python.exe'
            or Path(paths['resource_root']) != root / 'Lib' / 'proxy_workbench'
            or layout['mode'] != 'portable' or Path(layout['root']) != root
            or any(Path(layout[key]) != root / key or not (root / key).is_dir() for key in PRIVATE)):
        raise CheckError('The embedded interpreter, resources or portable profile resolved outside the kit')

    # Use START.cmd's windowed entry point directly so the test can disable
    # browser integration, bind an ephemeral port and supervise the process.
    command = [root / 'pythonw.exe', '-IB', root / builder.LAUNCHER,
               '--no-browser', '--no-tray', '--no-api', '--no-gateway', '--port', '0']
    address = root / 'data/gui-address.json'
    previous = _marker_version(address)
    with subprocess.Popen(command, env=env, cwd=home) as process:
        try:
            port, page = wait_for_gui_page(address, process, 120, previous_marker=previous)
            base = f'http://127.0.0.1:{port}/'
            services = verify_service_catalog(base, page)
            status = host_report('--status')
            if status.get('ok') is not True or status.get('url') != base or process.poll() is not None:
                raise CheckError('The CLI could not reach the embedded Desktop')
            run('--quit')
            if process.wait(timeout=30) != 0:
                raise CheckError('The embedded Desktop failed to shut down cleanly')
        finally:
            stop(process)
    if any((home / path).exists() for path in ('Local/proxy-workbench', 'Roaming/proxy-workbench')):
        raise CheckError('Desktop created an external user profile')
    embedded_launcher._verify(root)
    print(json.dumps(dict(location=root.name, mode=layout['mode'], service_catalog=services)))


def verify(out, work, version, runtime_sha256):
    report = json.loads((out / 'receipt.json').read_bytes())
    archive = out / BUNDLE
    digest = desktop.sha256_file(archive)
    if (report['zip'] != BUNDLE or report['zip_sha256'] != digest or report['python'] != version
            or report['runtime_sha256'] != runtime_sha256.lower()
            or report['lock_sha256'] != desktop.sha256_file(out / wheels.LOCK)
            or (out / (BUNDLE + '.sha256')).read_bytes() != f'{digest}  {BUNDLE}\n'.encode('ascii')):
        raise CheckError('Embedded artifacts differ from the build receipt')
    # Only extract the verified product of this job into an empty directory.
    with zipfile.ZipFile(archive) as built:
        built.extractall(work)
    root = work / builder.manifest.ZIP_ROOT
    if set(work.iterdir()) != {root} or any((root / key).exists() for key in PRIVATE):
        raise CheckError('Unexpected files or user profile in the delivery')
    embedded_launcher._verify(root)
    launch(root, work / 'first home', version)
    probe = 'data/ci-move-probe'
    (root / probe).write_bytes(b'portable')
    moved = root.rename(work / 'Moved Workbench')
    launch(moved, work / 'second home', version)
    if root.exists() or (moved / probe).read_bytes() != b'portable':
        raise CheckError('The relocated profile did not follow the program')
    if desktop.sha256_file(archive) != digest:
        raise CheckError('The original delivery changed during testing')
    print(f'{digest}  {BUNDLE}')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('build', 'verify'))
    action = parser.parse_args(argv).action
    version = os.environ['EMBED_VERSION']
    digest = os.environ['EMBED_SHA256']
    out = Path('embedded-dist')
    if action == 'build':
        build(Path('embedded-inputs'), out, version, digest)
    else:
        ci_windows.require_windows()
        with tempfile.TemporaryDirectory(prefix='pw-embed-') as name:
            verify(out, Path(name).resolve(), version, digest)


if __name__ == '__main__':
    main()
