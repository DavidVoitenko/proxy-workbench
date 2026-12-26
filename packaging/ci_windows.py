"""Launch Windows deliveries from temporary installs on the native CI runner.

The firewall closes the network to each of them. The page stays reachable, because Windows does not filter loopback.
"""
import argparse
from contextlib import contextmanager
import json
import locale
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import build_portable as kit
from build_windows import iscc_path, require_windows
from package_managers import ISS_PATH, installer_facts, windows_release
from proxy_workbench.desktop import host as desktop
from proxy_workbench.base.branding import PRODUCT_VERSION
from verify_delivery import (CheckError, child_environment, stop, verify_component, verify_service_catalog,
                             wait_for_gui_page)


def environment(home):
    home.mkdir()
    temp = home / 'Temp'
    temp.mkdir()
    env = child_environment(home)
    for name in list(env):
        if name.startswith(('PROXY_WORKBENCH_', 'GITHUB_', 'ACTIONS_')) or name in ('PYTHONPATH', 'PYTHONHOME'):
            del env[name]
    env.update(PROXY_WORKBENCH_LANG='en', PROXY_WORKBENCH_UPDATES='off', USERPROFILE=str(home), LOCALAPPDATA=str(home / 'Local'),
               APPDATA=str(home / 'Roaming'), TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp))
    return env


@contextmanager
def offline(folder):
    """No program of this folder reaches any other computer. It needs the administrator, which a CI runner is."""
    netsh = str(Path(os.environ['SystemRoot']) / 'System32' / 'netsh.exe')
    rule = f'name=pw-delivery-offline-{os.getpid()}'
    try:
        for name in kit.SUBSYSTEMS:
            subprocess.run([netsh, 'advfirewall', 'firewall', 'add', 'rule', rule, 'dir=out', 'action=block',
                            f'program={folder / name}'], check=True, timeout=60)
        yield
    finally:
        subprocess.run([netsh, 'advfirewall', 'firewall', 'delete', 'rule', rule], check=True, timeout=60)


def component(folder, env, data, expected):
    """Ask the command line for the network component, as the first connection does."""
    result = subprocess.run([folder / kit.CLI_EXE, 'vpn', '--data', str(data), '--download'], env=env,
                            cwd=env['USERPROFILE'], capture_output=True, timeout=200)
    answer = json.loads(result.stdout)
    if answer.get('code') != expected:
        raise CheckError(f'{folder.name}: expected {expected} from the component, received {answer}')
    if expected == 'ok':
        program, = (data / 'vpn-core').glob('mihomo-*.exe')
        said = subprocess.run([program, '-v'], capture_output=True, text=True, timeout=60).stdout
        if answer['version'] not in said:
            raise CheckError(f'The installed component does not run: {said[:200]}')
        print(f'{folder.name}: {said.splitlines()[0]}')


def install_desktop(dist, target, env):
    # /DIR and /VERYSILENT alone would still register the uninstaller in HKCU.
    # Compile only the installer again. Keep the published setup untouched.
    installer_facts()
    compiler = iscc_path()
    if not compiler:
        raise CheckError('Inno Setup is required for the Windows delivery check')
    output = target.parent / 'Inno'
    output.mkdir()
    subprocess.run([compiler, '/DCiFilesOnly=1', f'/DProductVersion={PRODUCT_VERSION}',
                    f'/DOutDir={output}', f'/DSourceDir={dist}', '/Fci-files-only', ISS_PATH],
                   check=True, timeout=300, cwd=output, env=env)
    subprocess.run([output / 'ci-files-only.exe', '/VERYSILENT', '/SUPPRESSMSGBOXES',
                    '/NORESTART', '/NOCLOSEAPPLICATIONS', '/NORESTARTAPPLICATIONS', f'/DIR={target}'],
                   check=True, timeout=120, cwd=output, env=env)
    if {p.name for p in target.iterdir()} != {*kit.LEGACY_MEMBERS, *(p.name for p in (dist / kit.CORE_DIR).iterdir())}:
        raise CheckError('Unexpected files in the isolated Desktop installation')


def check_programs(folder, expected):
    for name, digest in expected.items():
        path = folder / name
        if path.is_symlink() or not path.is_file() or desktop.sha256_file(path) != digest:
            raise CheckError(f'{path} differs from the verified Windows executable')


def launch(folder, env, *, portable):
    cli = folder / kit.CLI_EXE
    home = Path(env['USERPROFILE'])
    user_data = home / 'Local' / kit.PRODUCT
    data = folder / 'data' if portable else user_data
    cache = folder / 'cache' if portable else data / 'Cache'
    logs = folder / 'logs' if portable else home / 'Roaming' / kit.PRODUCT / 'Logs'
    expected = dict(mode='portable' if portable else 'per-user', root=str(folder if portable else data),
                    data=str(data), cache=str(cache), logs=str(logs))
    before = set(folder.iterdir())

    def run(*args):
        return subprocess.check_output([cli, *args], env=env, cwd=home, timeout=90)

    def host_report(command):
        # Frozen host commands can use the Windows ANSI code page on a pipe.
        raw = run(command)
        try:
            return json.loads(raw)
        except UnicodeDecodeError:
            return json.loads(raw.decode(locale.getencoding()))

    paths = host_report('--print-paths')
    if (paths['frozen'] is not True or paths['writable'] is not True or Path(paths['executable']) != cli
            or any(paths['layout'][key] != value for key, value in expected.items())):
        raise CheckError(f'Unexpected executable or profile for {cli}')
    try:
        doctor = json.loads(run('doctor', '--json', '--api-port', '0', '--gateway-port', '0'))
    except subprocess.CalledProcessError as exc:
        checks = json.loads(exc.output)['checks']
        failures = [(row['name'], row['code']) for row in checks if row['ok'] is not True]
        raise CheckError(f'Offline doctor failed ({exc.returncode}): {failures}') from None
    if (doctor['ok'] is not True or doctor['internet_checked'] is not False
            or not any(c['name'] == 'resources' and c['ok'] is True and c['detail'] == 'frozen'
                       for c in doctor['checks'])):
        raise CheckError('Offline doctor did not verify frozen resources')
    with subprocess.Popen([folder / kit.GUI_EXE, '--no-browser', '--no-tray', '--no-gateway',
                           '--port', '0', '--api-port', '0'], cwd=home, env=env) as process:
        try:
            port, page = wait_for_gui_page(data / 'gui-address.json', process, 120)
            base = f'http://127.0.0.1:{port}/'
            services = verify_service_catalog(base, page)
            packed = verify_component(base, page)
            status = host_report('--status')
            if status['ok'] is not True or status['url'] != base or process.poll() is not None:
                raise CheckError('The delivered CLI did not reach its own Desktop')
            run('--quit')
            if process.wait(timeout=30) != 0:
                raise CheckError('Desktop did not exit cleanly')
        finally:
            stop(process)
    if portable:
        if user_data.exists() or (home / 'Roaming' / kit.PRODUCT).exists():
            raise CheckError('Portable Desktop wrote into the per-user profile')
        before.update((data, cache, logs))
    if set(folder.iterdir()) != before or not all(p.is_dir() for p in (data, cache, logs)):
        raise CheckError('Unexpected Windows program or profile folders after shutdown')
    print(json.dumps(dict(program=str(folder), profile=expected['mode'], service_catalog=services, component=packed)))


def verify(dist, work):
    release = windows_release(dist, PRODUCT_VERSION)
    if release['setup'] is None:
        raise CheckError('The verified per-user setup is missing')
    entries = release['entries']
    legacy = release['names']['portable']
    expected = {name: entries[name]['sha256'] for name in kit.SUBSYSTEMS}
    result = kit.build_kit(dist, out=work)
    completed = []
    for name, archive, digest in (('portable-kit', result.path, result.sha256),
                                  ('portable-zip', dist / legacy, entries[legacy]['sha256']),
                                  ('installed', None, None)):
        env = environment(work / f'{name} home')
        folder = work / f'{name} Desktop'
        if archive is None:
            install_desktop(dist, folder, env)
        else:
            kit.install_kit(archive, folder, sha256=digest, expected=expected)
        check_programs(folder, expected)
        with offline(folder):
            launch(folder, env, portable=name == 'portable-kit')
            # A marked copy takes no other data folder than its own.
            component(folder, env, folder / 'data' if name == 'portable-kit' else work / f'{name} component', 'ok')
        check_programs(folder, expected)
        completed.append(name)
    # The same program without the packed files proves that the firewall was closed.
    bare = work / 'bare'
    bare.mkdir()
    shutil.copy2(folder / kit.CLI_EXE, bare)
    with offline(bare):
        component(bare, env, work / 'bare component', 'download_failed')
    return ','.join(completed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dist', type=Path)
    args = parser.parse_args()
    require_windows()
    with tempfile.TemporaryDirectory(prefix='pw-delivery-') as temporary:
        launches = verify(args.dist.resolve(), Path(temporary).resolve())
    # Record completion only after the last shutdown and temporary directory cleanup.
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
        print(f"launches={os.environ['GITHUB_SHA']}/{os.environ['GITHUB_RUN_ID']}/{launches}", file=output)


if __name__ == '__main__':
    main()
