"""Run a freshly built AppImage as an ordinary user without mounting it."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

from verify_delivery import child_environment, stop, verify_service_catalog, wait_for_gui_page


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
            run('--quit')
            if process.wait(timeout=30) != 0:
                raise RuntimeError('AppImage desktop did not exit cleanly')
        finally:
            stop(process)
    print(json.dumps(dict(arch=receipt['arch'], sha256=receipt['sha256'],
                          doctor_checks=len(doctor['checks']), service_catalog=services)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('receipt', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        verify(args.image, json.loads(args.receipt.read_text(encoding='utf-8')), Path(folder).resolve())
