"""Review and activate a signed offline pipx update without upgrading the live venv in place."""
from __future__ import annotations

import argparse
import ast
from contextlib import ExitStack, contextmanager, suppress
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

from proxy_workbench.base import local_files as corporate_bundle, module_tree
from proxy_workbench.base.storage import db
from . import delivery_signature, offline_delivery, portable_wheels, rollout
from proxy_workbench.desktop import host as desktop
from . import update_preflight
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.base.paths import PACKAGE
from proxy_workbench.vpn.exits import VpnError


APP = 'proxy-workbench'
_DIGEST = re.compile('[a-f0-9]{64}')
_LOCKS = (desktop.INSTANCE_LOCK_NAME, 'gui-instance.lock', 'workbench.lock')
_PREFIX = '.pwb-pipx-'


def _require(condition, code):
    if not condition:
        raise VpnError(code)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def _owned(path, directory=False):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    _require(kind(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o022,
             'unsafe_installation')
    return info


def _installed(path):
    """The bytes of one installed file. The reader of kits refuses an empty one."""
    return portable_wheels._read(path, portable_wheels.MAX_WHEEL) if path.lstat().st_size else b''


def _module_hashes(code):
    modules = module_tree.modules(code)
    for folder in {path.parent for path in modules.values()} - {code}:
        _owned(folder, directory=True)
    return {name: _sha(_installed(path)) for name, path in modules.items()}


def _launcher(prefix, version):
    """Only a normal, dedicated pipx venv for this application can be switched."""
    prefix = dist._local(prefix)
    _require(prefix.name == APP and prefix.parent.name == 'venvs', 'pipx_required')
    _owned(prefix, directory=True)
    metadata = json.loads(portable_wheels._read(prefix/'pipx_metadata.json', 1 << 20),
                          object_pairs_hook=dist._unique)
    package = metadata['main_package']
    _require(package['package'] == APP and package['package_version'] == version
             and not metadata.get('injected_packages'), 'pipx_required')
    config = portable_wheels._read(prefix/'pyvenv.cfg', 65536).decode('utf-8')
    _require('include-system-site-packages = false' in config.lower().splitlines(), 'pipx_required')
    launcher = dist._local(prefix/'bin'/APP)
    _require(_owned(launcher).st_mode & stat.S_IXUSR, 'invalid_launcher')
    # A previous installation must still be the one approved for rollback,
    # even when another installer has kept the same generated console script.
    modules = _module_hashes(prefix / PACKAGE.relative_to(Path(sys.prefix).resolve()))
    _require('__main__.py' in modules and 'pipx_update.py' in modules, 'unsupported_installation')
    return launcher, _sha(_json([_sha(portable_wheels._read(launcher, 65536)), modules]))


def _entry(value):
    entry = corporate_bundle.local_path(value)
    _owned(entry.parent, directory=True)
    _require(entry.name == APP and entry.is_symlink() and entry.lstat().st_uid == os.geteuid(),
             'pipx_link_required')
    prefix = Path(sys.prefix).resolve()
    _require(sys.prefix != sys.base_prefix and Path(__file__).resolve().is_relative_to(prefix), 'pipx_required')
    active, digest = _launcher(prefix, PRODUCT_VERSION)
    _require(entry.resolve(strict=True) == active, 'launcher_changed')
    return entry, active, digest


@contextmanager
def _workspace(data, entry, *, write):
    """Respect desktop, GUI and CLI locks. Never truncate a live instance record."""
    import fcntl

    _owned(data, directory=True)
    _require(not entry.is_relative_to(data) and not data.is_relative_to(Path(sys.prefix).resolve()),
             'separate_data_required')
    with ExitStack() as stack:
        held = []
        for path in [entry.parent/'.pwb-update.lock', *(data/name for name in _LOCKS)]:
            flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
            try:
                fd = os.open(path, flags | (os.O_CREAT if write else 0), 0o600)
            except FileNotFoundError:
                if not write:
                    continue
                raise
            stack.callback(os.close, fd)
            info = os.fstat(fd)
            _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.geteuid(),
                     'unsafe_lock')
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise VpnError('workspace_busy') from None
            held.append((path, info))

        def state():
            for path, info in held:
                _require(os.path.samestat(path.lstat(), info), 'lock_changed')
            schema = update_preflight._database(data)
            _require(schema is None or schema == db.SCHEMA_VERSION, 'unsupported_database')
            stamp = update_preflight._stamp(data/db.DB_FILENAME) if schema is not None else None
            return dict(schema=schema, database=list(stamp) if stamp else None,
                        directory=[data.stat().st_dev, data.stat().st_ino])

        yield state


def _application(args):
    """Authenticate the distribution before inspecting static compatibility metadata."""
    for digest in (args.app_sha256, args.lock_sha256):
        _require(_DIGEST.fullmatch(digest), 'trusted_digest_required')
    proof = delivery_signature._run(argparse.Namespace(
        command='verify', delivery=args.delivery, public_key_file=args.public_key_file,
        signature=args.signature, app_sha256=args.app_sha256, app_version=None,
        app_name=None, portable_zip=False))
    version = proof['app_version']
    requirements, specifiers, _, _, _ = portable_wheels._pep()
    filename = f'proxy_workbench-{version}-py3-none-any.whl'
    package = dist._local(args.delivery)/offline_delivery.APP_DIR/filename
    raw = portable_wheels._read(package, portable_wheels.MAX_WHEEL)
    _require(hmac.compare_digest(_sha(raw), args.app_sha256), 'artifact_mismatch')
    meta, layout = portable_wheels._wheel_metadata(raw)
    _require(meta['Name'] == APP and meta['Version'] == version and layout['Tag'] == 'py3-none-any'
             and layout['Root-Is-Purelib'] == 'true', 'invalid_application_wheel')
    python_spec = str(specifiers.SpecifierSet(meta['Requires-Python']))
    database = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        prefix = f'proxy_workbench-{version}.dist-info/'
        _require(all(name.startswith(('proxy_workbench/', prefix)) for name in archive.namelist()),
                 'unexpected_wheel_member')
        # Installed releases look for these two paths, so they stay in every wheel.
        _require('proxy_workbench/pipx_update.py' in archive.namelist(), 'rollback_unavailable')  # layout: keep
        entry_points = archive.read(prefix + 'entry_points.txt').decode().strip().splitlines()
        _require(entry_points == ['[console_scripts]', APP + ' = proxy_workbench.__main__:main'],
                 'invalid_entry_point')
        # A file-only update cannot safely perform or undo a schema migration.
        tree = ast.parse(archive.read('proxy_workbench/db.py'))  # layout: keep
        for field in ('SCHEMA_VERSION', 'APPLICATION_ID', 'DB_FILENAME'):
            values = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == field for t in node.targets)]
            _require(len(values) == 1 and type(values[0]) is type(getattr(db, field)), 'unsafe_schema_transition')
            database[field] = values[0]
    roots = set()
    for line in meta.get_all('Requires-Dist', []):
        dep = requirements.Requirement(line)
        _require(not dep.url, 'direct_url_forbidden')
        if dep.marker is None or dep.marker.evaluate({'extra': ''}):
            dep.marker = None
            roots.add(dep)
    return proof, filename, raw, roots, dict(requires_python=python_spec, database=database)


def _compatible(conditions):
    specifiers = portable_wheels._pep()[1]
    _require('.'.join(map(str, sys.version_info[:3])) in specifiers.SpecifierSet(conditions['requires_python']),
             'python_incompatible')
    _require(conditions['database'] == {key: getattr(db, key) for key in
                                        ('SCHEMA_VERSION', 'APPLICATION_ID', 'DB_FILENAME')},
             'unsafe_schema_transition')


def _signed(args):
    proof, filename, raw, roots, conditions = _application(args)
    version = portable_wheels._pep()[4].Version
    _require(version(proof['app_version']) > version(PRODUCT_VERSION), 'newer_version_required')
    _compatible(conditions)
    return proof, filename, raw, roots


def _snapshot(args):
    proof, name, raw, expected = _signed(args)
    kit = dist._local(args.wheelhouse)
    portable_wheels.verify(kit, args.lock_sha256)
    roots = portable_wheels._read(kit/portable_wheels.ROOTS, portable_wheels.MAX_TEXT)
    files, report = portable_wheels._resolve(kit, roots)
    _require(hmac.compare_digest(report['lock_sha256'], args.lock_sha256), 'wheelhouse_changed')
    requirement = portable_wheels._pep()[0].Requirement
    _require({requirement(line) for line in roots.decode('ascii').splitlines() if line} == expected,
             'requirements_mismatch')
    _require(name not in files and not any(p.lower().startswith('proxy_workbench-') for p in files),
             'ambiguous_application')
    return proof, report, name, raw, files


def _installer(args):
    _require(_DIGEST.fullmatch(args.pipx_sha256), 'trusted_digest_required')
    _require(args.pipx.is_absolute() and not str(args.pipx).startswith('//'), 'trusted_pipx_required')
    path = args.pipx.resolve(strict=True)
    info = path.lstat()
    _require(path.name == 'pipx' and stat.S_ISREG(info.st_mode) and not info.st_mode & 0o022
             and info.st_uid in (0, os.geteuid()) and os.access(path, os.X_OK)
             and hmac.compare_digest(_sha(portable_wheels._read(path, 1 << 20)), args.pipx_sha256),
             'trusted_pipx_required')
    return path


def _run(command, cwd, env):
    try:
        result = subprocess.run(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=180, check=False)
    except (OSError, subprocess.SubprocessError):
        raise VpnError('installer_failed') from None
    _require(result.returncode == 0, 'installer_failed')
    return result.stdout.strip()


def _install(release, args, snapshot, installer):
    proof, _, name, raw, files = snapshot
    for folder in ('config', 'home', 'tmp', 'wheels', 'empty-data'):
        (release/folder).mkdir(mode=0o700)
    kit = release/'wheels'
    for filename, content in {**files, name: raw}.items():
        with (kit/filename).open('xb') as stream:
            stream.write(content)
    # Read back every staged file. The installer sees only this private
    # snapshot, never a path back to the supplied removable media.
    _require(set(os.listdir(kit)) == set(files) | {name}, 'wheelhouse_changed')
    for filename, content in {**files, name: raw}.items():
        _require(portable_wheels._read(kit/filename, portable_wheels.MAX_WHEEL) == content,
                 'wheelhouse_changed')
    env = dict(PATH=os.defpath, HOME=release/'home', TMPDIR=release/'tmp',
               XDG_CONFIG_HOME=release/'config', PIPX_HOME=release/'pipx',
               PIPX_BIN_DIR=release/'bin', PIPX_MAN_DIR=release/'man',
               PIPX_DISABLE_SHARED_LIBS_AUTO_UPGRADE='1', PIPX_DEFAULT_PYTHON=sys._base_executable,
               PIP_NO_INDEX='1', PIP_CONFIG_FILE=os.devnull, PIP_DISABLE_PIP_VERSION_CHECK='1',
               PIP_NO_CACHE_DIR='1', PIP_KEYRING_PROVIDER='disabled', PYTHONNOUSERSITE='1',
               PROXY_WORKBENCH_DATA=release/'empty-data', PROXY_WORKBENCH_LANG='en',
               PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring')
    _require(_installer(args) == installer, 'installer_changed')
    flags = '--pip-args=--no-index --only-binary=:all: --find-links=' + kit.as_uri()
    _run([installer, 'install', '--backend', 'pip', '--skip-maintenance', '--fetch-python', 'never',
          '--python', sys._base_executable, flags, kit/name], release, env)
    prefix = release/'pipx/venvs'/APP
    launcher, _ = _launcher(prefix, proof['app_version'])
    _require((release/'bin'/APP).resolve(strict=True) == launcher, 'invalid_launcher')
    site = prefix / PACKAGE.parent.relative_to(Path(sys.prefix).resolve())
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for member in archive.namelist():
            if member.startswith('proxy_workbench/') and not member.endswith('/'):
                _require(_installed(site/member) == archive.read(member), 'installation_mismatch')
    _require(_run([launcher, '--version'], release, env) == f"Proxy Workbench {proof['app_version']}".encode(),
             'installation_mismatch')
    return launcher


def _switch(entry, expected, target, *, restoring=False):
    """Publish a complete replacement link in one rename. Never remove the previous venv."""
    temp = entry.parent/('.pwb-link-' + os.urandom(16).hex())
    os.symlink(target, temp)
    try:
        # A failed activation may have left a dangling link. Only reclaim our exact target.
        _require(entry.is_symlink() and (entry.readlink() if restoring else entry.resolve(strict=True)) == expected,
                 'launcher_changed')
        os.replace(temp, entry)
    finally:
        with suppress(FileNotFoundError):
            temp.unlink()


@contextmanager
def _staging(entry, active):
    original = entry.readlink()
    release = Path(tempfile.mkdtemp(prefix=_PREFIX, dir=entry.parent))
    before = release.lstat()
    try:
        yield release
    except BaseException:
        # Keep the new venv if another writer took over or the rollback did not finish.
        with suppress(OSError, RuntimeError):
            if (entry.is_symlink() and entry.readlink() in (original, active) and entry.resolve(strict=True) == active
                    and os.path.samestat(before, release.lstat())):
                shutil.rmtree(release)
        raise


def _update(args, entry, active, launcher_hash, data, state):
    mirror = None
    if getattr(args, 'mirror', None) is not None:
        from . import pipx_mirror
        args, mirror = pipx_mirror.select(args)
    snapshot = _snapshot(args)
    proof, report, _, _, _ = snapshot
    _require(not rollout.stopped(data, proof['app_version']), 'catalog_unpublished')
    installer = _installer(args)
    public = dict(current_version=PRODUCT_VERSION, version=proof['app_version'],
                  publisher=proof['key_sha256'], manifest_sha256=proof['manifest_sha256'],
                  app_sha256=args.app_sha256, lock_sha256=args.lock_sha256, pipx_sha256=args.pipx_sha256,
                  target=report['target'], dependency_wheels=report['wheels'])
    if mirror is not None:
        _require(proof['manifest_sha256'] == mirror['manifest_sha256']
                 and proof['key_sha256'] == mirror['publisher']
                 and proof['app_version'] == mirror['version'] and report['target'] == mirror['target'],
                 'mirror_changed')
        pipx_mirror.require_current(mirror)
        public['mirror'] = mirror
    private = dict(public=public, entry=str(entry), previous=str(active), previous_sha256=launcher_hash,
                   installer=str(installer), workspace=state(), data=str(data))
    plan = _sha(_json(private))
    if args.command == 'review':
        return dict(ok=True, code='reviewed', plan=plan, applied=False, **public)
    _require(args.confirm is True and args.plan == plan, 'plan_changed')
    with _staging(entry, active) as release:
        candidate = _install(release, args, snapshot, installer)
        if mirror is not None:
            # A long installation can outlive the catalog or a removable device.
            _require(pipx_mirror.select(args)[1] == mirror, 'mirror_changed')
        _require(_entry(entry) == (entry, active, launcher_hash) and state() == private['workspace'], 'plan_changed')
        corporate_bundle.publish_private_file(release/'previous.json', _json(private))
        if mirror is not None:
            pipx_mirror.require_current(mirror)
        _require(not rollout.stopped(data, proof['app_version']), 'catalog_unpublished')
        try:
            _switch(entry, active, candidate)
            _require(entry.resolve(strict=True) == candidate and os.access(entry, os.X_OK), 'activation_failed')
        except BaseException:
            if entry.is_symlink() and entry.readlink() == candidate:
                _require(_launcher(active.parents[1], PRODUCT_VERSION) == (active, launcher_hash), 'previous_changed')
                _switch(entry, candidate, active, restoring=True)
            raise
    return dict(ok=True, code='applied', plan=plan, applied=True, **public)


def _rollback(args, entry, active, data, state):
    release = active.parents[4]
    _require(release.parent == entry.parent and release.name.startswith(_PREFIX), 'rollback_unavailable')
    dist._safe(release.lstat(), directory=True)
    raw = portable_wheels._read(release/'previous.json', 65536)
    _require(_DIGEST.fullmatch(args.plan) and hmac.compare_digest(_sha(raw), args.plan), 'wrong_plan')
    receipt = json.loads(raw, object_pairs_hook=dist._unique)
    _require(receipt['entry'] == str(entry) and receipt['data'] == str(data)
             and receipt['public']['version'] == PRODUCT_VERSION
             and receipt['workspace'] == state(), 'rollback_data_changed')
    previous, digest = _launcher(Path(receipt['previous']).parents[1], receipt['public']['current_version'])
    _require(str(previous) == receipt['previous'] and digest == receipt['previous_sha256'], 'previous_changed')
    _switch(entry, active, previous)
    return dict(ok=True, code='rolled_back', version=receipt['public']['current_version'])


def _parser() -> argparse.ArgumentParser:
    parser = dist._Parser(prog='proxy-workbench pipx-update', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    build = commands.add_parser('mirror-create', allow_abbrev=False,
                                help='sign and publish a new local folder of offline releases')
    build.add_argument('--mirror', required=True, type=Path)
    build.add_argument('--public-key-file', required=True, type=Path)
    build.add_argument('--key-stdin', required=True, action='store_true')
    build.add_argument('--valid-days', type=int, default=7, help='catalog lifetime in days (1 to 90)')
    build.add_argument('--release', nargs=5, action='append', required=True,
                       metavar=('DELIVERY', 'SIGNATURE', 'WHEELHOUSE', 'APP_SHA256', 'LOCK_SHA256'))
    inspect = commands.add_parser('mirror-check', allow_abbrev=False,
                                  help='authenticate local media and select a compatible newer release')
    inspect.add_argument('--mirror', required=True, type=Path)
    inspect.add_argument('--public-key-file', required=True, type=Path)
    inspect.add_argument('--include-preview', action='store_true')
    for name in ('review', 'apply', 'rollback'):
        cmd = commands.add_parser(name, allow_abbrev=False)
        cmd.add_argument('--entry', required=True, type=Path, help='active pipx proxy-workbench symlink')
        cmd.add_argument('--data', required=True, type=Path, help='existing application data directory')
        if name != 'rollback':
            source = cmd.add_mutually_exclusive_group(required=True)
            source.add_argument('--delivery', type=Path)
            source.add_argument('--mirror', type=Path)
            cmd.add_argument('--include-preview', action='store_true', help='allow catalog previews')
            cmd.add_argument('--public-key-file', required=True, type=Path)
            cmd.add_argument('--signature', type=Path)
            cmd.add_argument('--app-sha256')
            cmd.add_argument('--wheelhouse', type=Path)
            cmd.add_argument('--lock-sha256')
            cmd.add_argument('--pipx', required=True, type=Path)
            cmd.add_argument('--pipx-sha256', required=True)
        if name != 'review':
            cmd.add_argument('--plan', required=True, help='SHA-256 from the approved review')
            cmd.add_argument('--confirm', action='store_true', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command in ('review', 'apply'):
        explicit = (args.signature, args.app_sha256, args.wheelhouse, args.lock_sha256)
        if args.mirror is not None and any(item is not None for item in explicit):
            parser.error('do not mix mirror and delivery inputs')
        if args.delivery is not None and (args.include_preview or not all(explicit)):
            parser.error('direct delivery requires a signature, wheelhouse and both hashes')
    try:
        if args.command in ('mirror-create', 'mirror-check'):
            from . import pipx_mirror
            result = pipx_mirror.create(args) if args.command == 'mirror-create' else pipx_mirror.check(args)
        else:
            _require(os.name == 'posix' and not getattr(sys, 'frozen', False), 'pipx_required')
            data = dist._local(args.data)
            entry, active, digest = _entry(args.entry)
            with _workspace(data, entry, write=args.command != 'review') as state:
                if args.command == 'rollback':
                    result = _rollback(args, entry, active, data, state)
                else:
                    result = _update(args, entry, active, digest, data, state)
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    except update_preflight.Refusal:
        result = dict(ok=False, code='workspace_unavailable')
    except Exception:
        result = dict(ok=False, code='update_refused')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
