"""Run a freshly built AppImage as an ordinary user without mounting it."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

from release_start import exercise
from verify_delivery import child_environment, stop, verify_component, verify_service_catalog, wait_for_gui_page


def check_build(image, receipt):
    with image.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if (receipt['format'] != 'AppImage type 2' or receipt['python_bundled'] is not True
            or receipt['arch'] != platform.machine() or receipt['sha256'] != digest):
        raise ValueError('AppImage does not match the native frozen build receipt')


def check_reports(profile, paths, doctor):
    layout = paths['layout']
    if (paths['frozen'] is not True or paths['writable'] is not True or layout['mode'] != 'portable'
            or layout['root'] != str(profile) or layout['data'] != str(profile / 'data')):
        raise ValueError('Expected a frozen program with a writable profile beside the AppImage')
    if (doctor['ok'] is not True or doctor['internet_checked'] is not False
            or not any(row['name'] == 'resources' and row['ok'] is True and row['detail'] == 'frozen'
                       for row in doctor['checks'])):
        raise ValueError('Offline doctor did not confirm the bundled resources')


def verify_recovery(run, image, digest):
    """Use only the image's bundled subcommands after the desktop has quit."""
    backup = image.parent / 'Backup'
    restored = image.parent / 'Recovered'
    trusted = ['--current-sha256', digest]

    def copy(operation, source, destination, *extra):
        args = ['appimage', operation, str(source), *trusted, '--into', str(destination), *extra]
        plan = json.loads(run(*args))
        if (plan['status'] != 'preview' or plan['action'] != operation or plan['sha256'] != digest
                or plan['image'] != str(source) or plan['destination'] != str(destination / image.name)
                or destination.exists()):
            raise ValueError('AppImage recovery did not return the expected preview')
        ready = json.loads(run(*args, '--confirm', plan['plan_id']))
        if ready != dict(plan, status='ready'):
            raise ValueError('AppImage recovery receipt differs from the preview')
        return ready['backup_id']

    receipt = copy('backup', image, backup)
    if (backup / image.name).stat().st_mode & 0o111:
        raise ValueError('The backup image must not be executable')
    proof = ['--backup-id', receipt]
    if copy('restore', backup / image.name, restored, *proof) != receipt:
        raise ValueError('AppImage backup identity changed during recovery')
    target = restored / image.name
    result = json.loads(run('appimage', 'verify-restored', str(target), *trusted, *proof))
    if (result['action'] != 'verify-restored' or result['status'] != 'verified'
            or result['backup_id'] != receipt or result['sha256'] != digest
            or result['image'] != str(target) or result['data'] != str(restored / (image.name + '.profile') / 'data')):
        raise ValueError('The restored AppImage and stopped profile were not verified')


def verify(source, receipt, work):
    image = work / 'Proxy Workbench.AppImage'
    shutil.copy(source, image)
    check_build(image, receipt)
    profile = image.with_name(image.name + '.profile')
    home = work / 'home'
    home.mkdir()
    # smoke.py passes an arbitrary --data path, which this launcher must reject.
    env = child_environment(home, {'APPIMAGE_EXTRACT_AND_RUN': '1'})

    def run(*args):
        return subprocess.check_output([image, *args], env=env, cwd=work, timeout=90)

    paths = json.loads(run('--print-paths'))
    doctor = json.loads(run('doctor', '--json', '--api-port', '0', '--gateway-port', '0'))
    check_reports(profile, paths, doctor)
    address = profile / 'data/gui-address.json'
    with subprocess.Popen([image, '--no-browser', '--no-tray', '--no-gateway', '--port', '0',
                           '--api-port', '0'], cwd=work, env=env) as process:
        try:
            port, page = wait_for_gui_page(address, process, 90)
            services = verify_service_catalog(f'http://127.0.0.1:{port}/', page)
            component = verify_component(f'http://127.0.0.1:{port}/', page)
            run('--quit')
            if process.wait(timeout=30) != 0:
                raise RuntimeError('AppImage desktop did not exit cleanly')
        finally:
            stop(process)
    core, = (profile / 'data/vpn-core').glob('mihomo-*')
    exercise(core, component['version'])
    verify_recovery(run, image, receipt['sha256'])
    print(json.dumps(dict(arch=receipt['arch'], sha256=receipt['sha256'], recovery='verified',
                          doctor_checks=len(doctor['checks']), service_catalog=services, component=component)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('receipt', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        verify(args.image, json.loads(args.receipt.read_text(encoding='utf-8')), Path(folder).resolve())
