"""Build a PEP 503 file index from trusted local wheels, optionally testing pip and pipx."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile
import zipfile
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging'))
import check_pipx as smoke
from proxy_workbench import __version__
from proxy_workbench.delivery import portable_wheels as wheels

APP = smoke.APP

# pip's vendored urllib3 probes IPv6 availability at import time. Refuse
# that local bind before the general audit hook counts it as outbound I/O.
_PROBE_GUARD = """
import sys
def deny_probe(event, args):
    if event == 'socket.bind' and args[1] == ('::1', 0):
        raise PermissionError('offline check')
sys.addaudithook(deny_probe)
"""


def _application(path, digest, include_preview):
    raw = wheels._read(path, wheels.MAX_WHEEL)
    if hashlib.sha256(raw).hexdigest() != digest.lower():
        raise ValueError('wheel digest mismatch')
    metadata, layout = wheels._wheel_metadata(raw)
    requirements, specifiers, _, _, versions = wheels._pep()
    if (path.name != f'proxy_workbench-{__version__}-py3-none-any.whl'
            or metadata['Name'] != APP or metadata['Version'] != __version__
            or layout.get_all('Tag') != ['py3-none-any']):
        raise ValueError('unexpected application or version')
    if versions.Version(__version__).is_prerelease and not include_preview:
        raise ValueError('preview wheel requires --include-preview')
    if platform.python_version() not in specifiers.SpecifierSet(metadata.get('Requires-Python', '')):
        raise ValueError('incompatible Python')
    deps = [requirements.Requirement(line) for line in metadata.get_all('Requires-Dist', [])]
    if any(req.url for req in deps):
        raise ValueError('direct dependency URL')
    active = {req for req in deps if req.marker is None or req.marker.evaluate({'extra': ''})}
    roots = (ROOT / 'requirements.txt').read_bytes()
    if active != {requirements.Requirement(line) for line in roots.decode('ascii').splitlines()
                  if line.strip() and not line.lstrip().startswith('#')}:
        raise ValueError('wheel dependencies differ from requirements.txt')
    return raw, roots


def _page(links):
    return ('<!doctype html>\n<html><head><title>Offline wheels</title></head><body>\n'
            + '\n'.join(links) + '\n</body></html>\n').encode('ascii')


def _write_index(index, payload):
    """Use only the in-memory bytes whose hashes went into the trusted lock."""
    utils = wheels._pep()[3]
    projects = {}
    for filename, raw in payload.items():
        name = utils.parse_wheel_filename(filename)[0]
        if name in projects:
            raise ValueError('duplicate project')
        projects[name] = (filename, raw)
    # Write the root listing last. Never merge with an existing index.
    index.mkdir(mode=0o700)
    for name, (filename, raw) in sorted(projects.items()):
        project = index / name
        project.mkdir(mode=0o700)
        (project / filename).write_bytes(raw)
        url = quote(filename) + '#sha256=' + hashlib.sha256(raw).hexdigest()
        (project / 'index.html').write_bytes(_page([f'<a href="{url}">{filename}</a>']))
    (index / 'index.html').write_bytes(_page(
        f'<a href="{name}/">{name}</a>' for name in sorted(projects)))


def build(index, wheelhouse, lock_sha256, wheel, sha256, include_preview=False):
    app, roots = _application(wheel, sha256, include_preview)
    source = wheels._check_path(wheelhouse)
    target = wheels._check_path(index.parent) / index.name
    if target.is_relative_to(source):
        raise ValueError('use a separate index directory')
    payload, report = wheels._resolve(source, roots)
    if report['lock_sha256'] != lock_sha256.lower():
        raise ValueError('wheel lock mismatch')
    del payload[wheels.LOCK], payload[wheels.ROOTS]
    payload[wheel.name] = app
    _write_index(target, payload)
    return dict(ok=True, version=__version__, wheel_sha256=sha256.lower(),
                lock_sha256=report['lock_sha256'], target=report['target'],
                dependency_wheels=report['wheels'], include_preview=include_preview)


def _guest():
    smoke._require(sys.platform == 'linux' and os.geteuid() != 0,
                   'use a disposable, unprivileged Linux guest account')
    smoke._require({entry.name for entry in Path('/sys/class/net').iterdir()} == {'lo'},
                   'guest must have only the loopback interface')


def check(index, pipx, include_preview, *, gui_wheel=None, chrome=False):
    if os.name != 'posix':
        raise ValueError('pipx check requires POSIX')
    if chrome and not gui_wheel:
        raise ValueError('Chrome check requires a verified GUI wheel')
    with tempfile.TemporaryDirectory(prefix='pwb-index-') as name:
        root = Path(name).resolve()
        env = smoke._environment(root)
        (root / 'guard/sitecustomize.py').write_text(_PROBE_GUARD + smoke._GUARD, encoding='utf-8')
        del env['PIP_NO_INDEX']
        env['PIP_INDEX_URL'] = index.resolve().as_uri() + '/'
        flags = ['--only-binary=:all:', '--index-url=' + env['PIP_INDEX_URL']]
        if include_preview:
            flags.append('--pre')

        def run(*args):
            return smoke._run(root, env, *args)

        def installed_version(python, package):
            return run(python, '-c', 'from importlib.metadata import version; import sys; '
                       'print(version(sys.argv[1]))', package).decode()

        def verify(python, cli):
            smoke._require(installed_version(python, APP) == __version__, 'wrong package version')
            run(python, '-m', 'pip', 'check')
            smoke._require(run(cli, '--version') == f'Proxy Workbench {__version__}'.encode(),
                           'wrong CLI version')
            run(cli, 'profile-gallery', 'check', '--json')

        if gui_wheel:
            smoke._require(shutil.which(APP, path=env['PATH']) is None, 'pre-existing CLI in guest')
        venv = root / 'venv'
        python = venv / 'bin/python'
        run(sys.executable, '-m', 'venv', venv)
        pip_version = installed_version(python, 'pip')
        run(python, '-m', 'pip', 'install', APP, *flags)
        verify(python, venv / 'bin' / APP)
        pipx = pipx.absolute()
        run(pipx, 'install', APP, '--backend', 'pip', '--skip-maintenance', '--fetch-python', 'never',
            '--python', sys._base_executable, '--pip-args=' + ' '.join(flags))
        venv = root / 'pipx/venvs' / APP
        cli = root / 'bin' / APP
        smoke._require(cli.is_symlink() and cli.resolve() == (venv / 'bin' / APP).resolve(),
                       'unexpected pipx entry point')
        verify(venv / 'bin/python', APP)
        pipx_version = run(pipx, '--version').decode()
        smoke._require(not (root / 'events').exists(), 'unexpected network or browser action')
        result = dict(pip=pip_version, pipx=pipx_version, cli=True, pip_check=True)
        if gui_wheel:
            # Exercise native extensions and confirm the optional tray stayed out.
            run(venv / 'bin/python', '-I', '-c',
                'import _cffi_backend, cryptography.hazmat.bindings._rust, socksio, sys\n'
                'if sys.platform == "linux": import secretstorage\n'
                'from importlib.util import find_spec; '
                'raise SystemExit(any(find_spec(m) for m in ("PIL", "pystray")))')
            smoke._guard_gui(root, env, venv)
            count, version = smoke._gui(root, env, APP, gui_wheel, handoff_version=__version__, chrome=chrome)
            if chrome:
                result.update(chrome=version, quick_start=True, configure_in_scan=True)
            smoke._require((root / 'events').read_text().splitlines() == ['gui-bind', 'browser-handoff'],
                           'unexpected socket or browser action')
            result.update(gui_http=200, gui_assets=count, gui_exit=0, browser_handoff=True, gui_state=True,
                          uid=os.geteuid(), tray=False)
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--index', type=Path, required=True, help='new directory for the file index')
    parser.add_argument('--wheelhouse', type=Path, required=True)
    parser.add_argument('--lock-sha256', required=True)
    parser.add_argument('--wheel', type=Path, required=True)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--include-preview', action='store_true')
    parser.add_argument('--check-pipx', type=Path, metavar='EXECUTABLE',
                        help='test both pip and pipx in disposable environments')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--check-chrome', action='store_true',
                       help='test the installed UI in local Chrome on macOS or in an isolated Linux guest')
    modes.add_argument('--check-gui', action='store_true',
                       help='also open the installed GUI in an isolated Linux guest')
    args = parser.parse_args()
    chrome = vars(args).pop('check_chrome')
    gui = vars(args).pop('check_gui') or chrome
    pipx = vars(args).pop('check_pipx')
    try:
        if gui:
            if not pipx:
                parser.error(('--check-chrome' if chrome else '--check-gui') + ' requires --check-pipx')
            if chrome and sys.platform == 'darwin':
                smoke._require(os.geteuid() != 0, 'use an unprivileged account')
            else:
                _guest()
        report = build(**vars(args))
        if pipx:
            wheel = smoke._wheel(args.index / APP / args.wheel.name, report['wheel_sha256'])[0] if gui else None
            report['checks'] = check(args.index, pipx, args.include_preview, gui_wheel=wheel, chrome=chrome)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as error:
        parser.exit(1, f'offline index failed: {error}\n')
    print(json.dumps(report, sort_keys=True))
