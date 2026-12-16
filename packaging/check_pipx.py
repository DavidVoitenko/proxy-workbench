"""Install a verified local wheel with pipx and smoke-test its CLI and loopback GUI."""
from __future__ import annotations

import argparse
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'packaging'))
from proxy_workbench import portable_wheels
import verify_wheel


APP = 'proxy-workbench'
# Run inside the isolated Python children. Only the GUI may bind, once, to
# the kernel-assigned IPv4 loopback port. Never log destinations or payloads.
_GUARD = """
import os, sys
def audit(event, args):
    if event == 'socket.bind' and os.environ.get('PWB_CHECK_GUI') == '1' and args[1] == ('127.0.0.1', 0):
        with open(os.environ['PWB_CHECK_LOG'], 'a') as f:
            f.write('gui-bind\\n')
    elif event in ('socket.connect', 'socket.bind', 'socket.getaddrinfo', 'socket.gethostbyname',
                   'socket.gethostbyaddr', 'socket.sendto', 'socket.sendmsg', 'webbrowser.open'):
        with open(os.environ['PWB_CHECK_LOG'], 'a') as f:
            f.write('denied\\n')
        raise PermissionError('offline check')
sys.addaudithook(audit)
"""


def _require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def _environment(root):
    for name in ('home', 'tmp', 'bin', 'cwd', 'guard', 'data'):
        (root / name).mkdir(mode=0o700)
    (root / 'guard/sitecustomize.py').write_text(_GUARD, encoding='utf-8')
    env = dict(HOME=root/'home', TMPDIR=root/'tmp', XDG_CACHE_HOME=root/'cache',
               XDG_CONFIG_HOME=root/'config', XDG_DATA_HOME=root/'share', XDG_STATE_HOME=root/'state',
               PATH=os.pathsep.join((str(root/'bin'), os.defpath)), LANG='en_US.UTF-8',
               PIPX_HOME=root/'pipx', PIPX_BIN_DIR=root/'bin', PIPX_MAN_DIR=root/'man',
               PIPX_SHARED_LIBS=root/'pipx/shared', PIPX_DEFAULT_PYTHON=sys._base_executable,
               PIPX_DISABLE_SHARED_LIBS_AUTO_UPGRADE='1', PIPX_USE_EMOJI='0',
               PIP_CONFIG_FILE=os.devnull, PIP_NO_INDEX='1', PIP_NO_CACHE_DIR='1',
               PIP_DISABLE_PIP_VERSION_CHECK='1', PIP_KEYRING_PROVIDER='disabled',
               PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring', PYTHONNOUSERSITE='1',
               PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=root/'guard', PYTHONUTF8='1',
               PWB_CHECK_LOG=root/'events', PROXY_WORKBENCH_DATA=root/'data', PROXY_WORKBENCH_LANG='en',
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1', GIT_OPTIONAL_LOCKS='0',
               GIT_NO_REPLACE_OBJECTS='1', GIT_NO_LAZY_FETCH='1')
    return {key: str(value) for key, value in env.items()}


def _command(command, gui=False):
    if sys.platform != 'darwin':
        return list(command)
    policy = '(version 1)(allow default)(deny network*)'
    if gui:
        policy += '(allow network-bind (local ip "localhost:*"))(allow network-inbound (local ip "localhost:*"))'
    return ['/usr/bin/sandbox-exec', '-p', policy, *command]


def _run(root, env, *args):
    result = subprocess.run(_command(args), cwd=root/'cwd', env=env, capture_output=True, timeout=120)
    _require(result.returncode == 0, f'{Path(args[0]).name} failed ({result.returncode})')
    return result.stdout.strip()


def _wheel(path, expected):
    raw = path.read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == expected, 'wheel digest mismatch')
    metadata, layout = portable_wheels._wheel_metadata(raw)
    version = metadata['Version']
    _require(metadata['Name'] == APP and layout['Tag'] == 'py3-none-any' and
             path.name == f'proxy_workbench-{version}-py3-none-any.whl', 'unexpected distribution')
    return raw, version


def _check_head(root, env, wheel, version):
    """Match every installed application file to one clean committed source snapshot."""
    git = (shutil.which('git'), '-C', ROOT, '-c', 'core.fsmonitor=false')
    revision = _run(root, env, *git, 'rev-parse', '--verify', 'HEAD^{commit}').decode()
    project = tomllib.loads((ROOT/'pyproject.toml').read_text('utf-8'))
    _require(project['project']['version'] == version, 'project version mismatch')
    setup = project['tool']['setuptools']
    resources = {}
    for package, names in setup['package-data'].items():
        folder = setup['package-dir'].get(package, package.replace('.', '/'))
        for name in names:
            resources[f'{folder}/{name}'] = f"{package.replace('.', '/')}/{name}"
    files = ['pyproject.toml', 'LICENSE', 'README.md', 'requirements.txt', 'proxy_workbench',
             *[p for p in resources if not p.startswith('proxy_workbench/')]]
    _require(not _run(root, env, *git, 'status', '--porcelain', '--untracked-files=all', '--', *files),
             'dirty wheel inputs')
    archive = _run(root, env, *git, 'archive', '--format=tar', revision, '--', *files)
    with tarfile.open(fileobj=io.BytesIO(archive)) as source, zipfile.ZipFile(io.BytesIO(wheel)) as built:
        wanted = {resources.get(row.name, row.name): source.extractfile(row).read()
                  for row in source if row.isfile() and (row.name.startswith('proxy_workbench/') or row.name in resources)}
        _require(wanted == {p: built.read(p) for p in built.namelist() if p.startswith('proxy_workbench/')},
                 'source and wheel differ')
        (root/'requirements.txt').write_bytes(source.extractfile('requirements.txt').read())
    return revision


def _http(port, method, path):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        conn.request(method, path)
        reply = conn.getresponse()
        _require(reply.status == 200, 'GUI HTTP check failed')
        return reply.getheader('X-Workbench-Instance'), reply.read()
    finally:
        conn.close()


def _gui(root, env, cli, wheel):
    address = root/'data/gui-address.json'
    command = [cli, 'gui', '--no-browser', '--no-api', '--no-gateway', '--port', '0']
    child = subprocess.Popen(_command(command, gui=True), env=dict(env, PWB_CHECK_GUI='1'), cwd=root/'cwd',
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    try:
        deadline = time.monotonic() + 30
        while not address.exists():
            _require(child.poll() is None and time.monotonic() < deadline, 'GUI did not start')
            time.sleep(.05)
        identity = json.loads(address.read_text('utf-8'))
        port = identity['port']
        _require(type(port) is int and 1 <= port <= 65535, 'invalid GUI port')
        instance, _ = _http(port, 'HEAD', '/')
        _require(instance and instance == identity['instance'], 'wrong GUI instance')
        _, page = _http(port, 'GET', '/')
        _require(b'/app.js' in page, 'missing GUI page')
        _, css = _http(port, 'GET', '/style.css')
        with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
            _require(css == archive.read('proxy_workbench/ui/style.css'), 'GUI assets differ from wheel')
        child.send_signal(signal.SIGINT)
        _require(child.wait(timeout=15) == 0, 'GUI did not exit cleanly')
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)


def check(pipx, wheelhouse, lock_sha256, wheel, sha256, *, previous=None, previous_sha256=None):
    _require(os.name == 'posix', 'POSIX process and symlink checks required')
    _require(bool(previous) == bool(previous_sha256), 'missing previous wheel or digest')
    raw, version = _wheel(wheel, sha256)
    old = None
    if previous:
        older, old = _wheel(previous, previous_sha256)
        parse = portable_wheels._pep()[-1].Version
        _require(parse(old) < parse(version), 'upgrade requires a previous version')
    with tempfile.TemporaryDirectory(prefix='pwb-pipx-') as name:
        root = Path(name).resolve()
        env = _environment(root)
        revision = _check_head(root, env, raw, version)
        kit = root/'kit'
        portable_wheels.create(kit, wheelhouse, root/'requirements.txt')
        deps = portable_wheels.verify(kit, lock_sha256)
        current = root/wheel.name
        current.write_bytes(raw)
        verify_wheel.verify(current)
        if previous:
            (kit/previous.name).write_bytes(older)
        else:
            shutil.copyfile(current, kit/wheel.name)
        flags = '--pip-args=--no-index --only-binary=:all: --pre --find-links=' + kit.as_uri()
        pipx_version = _run(root, env, pipx, '--version').decode()
        _run(root, env, pipx, 'install', '--backend', 'pip', '--skip-maintenance', '--fetch-python', 'never',
             '--python', sys._base_executable, flags, APP)
        venv = root/'pipx/venvs'/APP
        cli = root/'bin'/APP
        _require(cli.is_symlink() and cli.resolve() == (venv/'bin'/APP).resolve()
                 and Path(shutil.which(APP, path=env['PATH'])) == cli, 'unexpected entry point')
        _require(_run(root, env, APP, '--version') == f'Proxy Workbench {old or version}'.encode(),
                 'wrong initial version')
        if previous:
            shutil.copyfile(current, kit/wheel.name)
            _run(root, env, pipx, 'upgrade', '--skip-maintenance', '--backend', 'pip', flags, APP)
        _require(cli.is_symlink() and cli.resolve() == (venv/'bin'/APP).resolve()
                 and list((root/'bin').iterdir()) == [cli]
                 and [p for p in (root/'pipx/venvs').iterdir() if p.is_dir()] == [venv],
                 'duplicate or missing installation')
        _require(_run(root, env, APP, '--version') == f'Proxy Workbench {version}'.encode(), 'wrong version')
        _run(root, env, venv/'bin/python', '-m', 'pip', 'check')
        # pipx can give its entry point a -E shebang. Install only the audit
        # hook in this disposable venv so the normal command remains intact.
        site = Path(_run(root, env, venv/'bin/python', '-c',
                         "import sysconfig; print(sysconfig.get_path('purelib'))").decode()).resolve()
        _require(site.is_relative_to(venv) and site.is_dir(), 'unexpected installation root')
        with (site/'_pwb_temp_audit.py').open('x', encoding='utf-8') as hook:
            hook.write(_GUARD)
        with (site/'_pwb_temp_audit.pth').open('x', encoding='ascii') as marker:
            marker.write('import _pwb_temp_audit\n')
        env.pop('PYTHONPATH')
        _gui(root, env, APP, raw)
        _require((root/'events').read_text().splitlines() == ['gui-bind'], 'unexpected socket or browser action')
        return dict(ok=True, version=version, previous=old, commit=revision, pipx=pipx_version,
                    wheel_sha256=sha256, dependency_wheels=deps['wheels'], environments=1,
                    gui_http=200, gateway=False, api=False, browser=False, gui_exit=0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pipx', type=Path, default=shutil.which('pipx'))
    parser.add_argument('--wheelhouse', type=Path, required=True)
    parser.add_argument('--lock-sha256', required=True)
    parser.add_argument('--wheel', type=Path, required=True)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--previous', type=Path)
    parser.add_argument('--previous-sha256')
    args = parser.parse_args()
    if not args.pipx:
        parser.error('pipx unavailable')
    print(json.dumps(check(**vars(args)), sort_keys=True))
