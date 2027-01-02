"""Build the macOS desktop artifact: a self-contained .app and a .dmg around it.

    python packaging/build_macos.py --no-sign            # honest unsigned build
    python packaging/build_macos.py --sign --notarize    # only with real credentials present

Notarization uses the App Store Connect API key named by MACOS_NOTARY_KEY_FILE,
MACOS_NOTARY_KEY_ID and MACOS_NOTARY_ISSUER, or the saved NOTARYTOOL_PROFILE.

Everything optional is checked before it is attempted.  If signing is asked for
and this machine has no identity, the build fails instead of producing an
unsigned artifact with a signed name; if signing is not asked for, the
provenance file records ``signed: false`` with the reason.  No credential is
created, purchased or stored here - this script only looks for one.

The build is only finished when the artifact has been started: the .app is
launched with a throwaway HOME, the page it serves is fetched over loopback,
the menu bar helper it contains has to report that it drew its status item,
and the bundle must come back byte-for-byte identical.  A build that produces
an app without the menu bar, or that writes into its own bundle, is a failed
build, not a warning.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import gzip
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from proxy_workbench.desktop import host as desktop
from release_manifest import ProvenanceError, build_manifest, write_manifest
from verify_delivery import (CheckError, child_environment, verify_component, verify_service_catalog,
                             wait_for_gui_page)
import links_helper
import package_files
import tray_helper

APP_NAME = 'Proxy Workbench'
SUPPORTED_ARCHES = ('arm64', 'x86_64')
TRAY_READY_TIMEOUT_S = 40
NOTARY_KEY_ENV = ('MACOS_NOTARY_KEY_FILE', 'MACOS_NOTARY_KEY_ID', 'MACOS_NOTARY_ISSUER')
# The first submissions of a new team can stay in progress for hours. Two of
# them have to end before the CI job and its unlocked keychain do.
NOTARY_TIMEOUT = '2h'
STAPLE_ATTEMPTS = 4
STAPLE_WAIT_S = 15
IMAGE_ATTEMPTS = 5
IMAGE_WAIT_S = 10


class BuildError(Exception):
    """The requested build cannot be produced on this machine."""


def run(argv, **kwargs):
    done = subprocess.run([str(part) for part in argv], **kwargs)
    if done.returncode != 0:
        raise BuildError(f'command failed with code {done.returncode}: {" ".join(str(p) for p in argv)}')
    return done


def app_bundle(dist, app_name=APP_NAME):
    return Path(dist) / f'{app_name}.app'


def bundle_executable(bundle, app_name=APP_NAME):
    return bundle / 'Contents' / 'MacOS' / app_name


def explanation_helper(bundle):
    """A sibling of the frozen launcher, collected as a separate executable."""
    from proxy_workbench.reports import local_explanation
    return bundle_executable(bundle).parent / local_explanation.BUNDLE_SUBFOLDER / local_explanation.HELPER_NAME


def pyinstaller_command(explicit=None):
    """How PyInstaller is invoked.

    The interpreter that is running this script runs it, not whatever
    ``pyinstaller`` happens to be on PATH: a build in a virtual environment
    without that directory on PATH used to fail with a bare
    ``No such file or directory: 'pyinstaller'``.
    """
    if explicit:
        return [str(explicit)]
    return [sys.executable, '-m', 'PyInstaller']


def build_tray_helper(root):
    """Compile the menu bar helper before PyInstaller touches anything.

    The spec compiles it again as its first step; the second call finds the
    digest-named cache file and returns it, so the source is compiled once and
    both steps agree on the same binary.
    """
    return tray_helper.build(Path(root) / 'build' / 'tray')


def _cryptography_imports():
    from cryptography.hazmat.bindings import _rust
    from PyInstaller.depend import bindepend
    return bindepend.get_imports(_rust.__file__)


def cryptography_binaries():
    """Keep the OpenSSL 3 pair used to build a dynamic cryptography extension.

    On Intel, pip builds cryptography against Homebrew while python.org's
    _ssl and _hashlib use older dylibs with identical names. PyInstaller
    keeps the first dependency per destination, which can even mix the two
    installations. Explicit binaries take precedence over those discoveries.
    A statically linked wheel needs no override. The releases have one, see
    intel_cryptography.py: Homebrew's pair needs the macOS of the build machine.
    """
    names = ('libssl.3.dylib', 'libcrypto.3.dylib')
    directories = set()
    for name, source in _cryptography_imports():
        if Path(name).name in names:
            if not source:
                raise SystemExit(f'Cannot resolve cryptography dependency: {name}')
            directories.add(Path(source).resolve().parent)
    if not directories:
        return
    if len(directories) != 1:
        raise SystemExit('cryptography links to multiple OpenSSL 3 installations.')
    folder = directories.pop()
    for name in names:
        library = folder / name
        if not library.is_file():
            raise SystemExit(f'The OpenSSL 3 pair used by cryptography is incomplete: {library}')
        yield str(library), '.'


def build_app(root, dist, *, arch, pyinstaller=None, identity=None):
    """Run PyInstaller for one architecture and return the produced .app."""
    if arch not in SUPPORTED_ARCHES:
        raise BuildError(
            f'{arch} is not a supported target here. Build a separate artifact per architecture; '
            f'supported: {", ".join(SUPPORTED_ARCHES)}. A universal2 build needs both slices built '
            f'and merged, which this script does not pretend to do.')
    if sys.platform != 'darwin' or platform.machine().lower() != arch:
        raise BuildError(f'Build {arch} on a macOS {arch} runner so the application and Swift helper '
                         'have the same native architecture.')
    command = [*pyinstaller_command(pyinstaller), '--noconfirm', '--clean',
               '--distpath', str(dist), '--workpath', str(Path(root) / 'build' / f'pyinstaller-{arch}'),
               str(Path(root) / 'packaging' / 'proxy-workbench-macos.spec')]
    env = dict(os.environ, ARCHFLAGS=f'-arch {arch}', PROXY_WORKBENCH_BUILD_ARCH=arch,
               PROXY_WORKBENCH_BUILD_IDENTITY=identity or '')
    run(command, cwd=root, env=env)
    bundle = app_bundle(dist)
    if not bundle_executable(bundle).is_file():
        raise BuildError(f'PyInstaller reported success but {bundle_executable(bundle)} is missing.')
    return bundle


def require_signature(path, identity):
    info = desktop.signature_of(path, platform='darwin')
    if not info.signed or info.authority != identity:
        raise BuildError(f'{path.name}: expected a verified signature by the selected Developer ID.')
    return info


def remove_empty_helper_link(bundle):
    """Drop only the redundant resource link created for a nested EXECUTABLE."""
    name = explanation_helper(bundle).parent.name
    frameworks = bundle / 'Contents' / 'Frameworks'
    if frameworks.resolve() != bundle.resolve() / 'Contents' / 'Frameworks':
        raise BuildError('The Frameworks directory is redirected.')
    link = frameworks / name
    if not link.is_symlink() or link.exists():
        return False
    # PyInstaller has already placed and verified the helper in Contents/MacOS.
    # A broken link to anything else indicates an invalid bundle.
    if os.readlink(link) != f'../Resources/{name}':
        raise BuildError(f'Unexpected helper link: {link}')
    link.unlink()
    return True


def sign_app(bundle, identity):
    """PyInstaller signs nested libraries. Sign both Swift tools before the outer bundle."""
    helper = tray_helper.in_bundle(bundle)
    if not helper:
        raise BuildError('The menu bar helper is missing.')
    command = ['codesign', '--force', '--options', 'runtime', '--timestamp', '--sign', identity]
    links = links_helper.in_bundle(bundle)
    if not links:
        raise BuildError('The program for clicked links is missing.')
    run([*command, helper, explanation_helper(bundle), links])
    run([*command, bundle])
    return require_signature(bundle, identity)


@dataclass(frozen=True, repr=False)
class NotaryKey:
    """An App Store Connect team key. notarytool opens the file, argv holds its path."""

    path: str
    key_id: str
    issuer: str

    def arguments(self):
        return ['--key', self.path, '--key-id', self.key_id, '--issuer', self.issuer]

    def hide(self, text):
        for value in (self.path, self.key_id, self.issuer):
            text = text.replace(value, '***')
        return text


def notary_key(environ=None):
    """The API key supplied to this build, or None when a saved profile is expected."""
    environ = os.environ if environ is None else environ
    values = [environ.get(name, '').strip() for name in NOTARY_KEY_ENV]
    if not values[0]:
        return None
    missing = [name for name, value in zip(NOTARY_KEY_ENV, values, strict=True) if not value]
    if missing:
        raise BuildError('The notary API key also requires ' + ' and '.join(missing) + '.')
    try:
        info = os.lstat(values[0])
    except OSError:
        info = None
    if info is None or not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) & 0o077:
        raise BuildError('MACOS_NOTARY_KEY_FILE must be a regular file that only its owner can read.')
    return NotaryKey(*values)


def _refusal(credentials, result, done):
    """Explain a refusal in CI, where nobody can ask notarytool a second question."""
    if not isinstance(credentials, NotaryKey):
        return ''
    lines = []
    if result.get('id'):
        log = subprocess.run(['xcrun', 'notarytool', 'log', str(result['id']), *credentials.arguments()],
                             capture_output=True, text=True)
        try:
            issues = json.loads(log.stdout).get('issues') or []
            lines = [f"{issue.get('path')}: {issue.get('message')}" for issue in issues[:20]]
        except (AttributeError, TypeError, ValueError):
            pass
    elif done.stderr:
        # Usage hints follow the reason, so prefer the line that states it.
        text = done.stderr.strip().splitlines()
        lines = [line for line in text if line.startswith('Error')][:1] or text[-1:]
    return ''.join('\n  ' + credentials.hide(line)[:400] for line in lines)


def notarize(target, credentials):
    """Only an accepted submission and a validated ticket complete notarization.

    ``credentials`` is a ``NotaryKey`` or the name of a saved notarytool profile.
    """
    if not credentials:
        raise BuildError('An App Store Connect API key or a saved notarytool profile is required.')
    access = credentials.arguments() if isinstance(credentials, NotaryKey) else ['--keychain-profile', credentials]
    with tempfile.TemporaryDirectory() as temporary:
        upload = make_zip(target, Path(temporary) / 'submission.zip') if target.suffix == '.app' else target
        # Do not use run() here: its error message repeats the whole command.
        done = subprocess.run(['xcrun', 'notarytool', 'submit', str(upload), *access,
                               '--wait', '--timeout', NOTARY_TIMEOUT, '--output-format', 'json'],
                              capture_output=True, text=True)
    try:
        result = json.loads(done.stdout)
    except (ValueError, TypeError):
        result = None
    if not isinstance(result, dict):
        raise BuildError('Unable to read the notary service response.' + _refusal(credentials, {}, done))
    if result.get('status') == 'In Progress':
        raise BuildError(f'Apple has not finished notarization in {NOTARY_TIMEOUT}. Nothing was rejected, '
                         'run this job again later.')
    if done.returncode or result.get('status') != 'Accepted' or not result.get('id'):
        raise BuildError('Apple did not accept the notarization submission.' + _refusal(credentials, result, done))
    staple(target)
    run(['xcrun', 'stapler', 'validate', target])
    return True


def staple(target):
    """An accepted ticket can take a moment to reach the servers stapler reads."""
    for attempt in range(1, STAPLE_ATTEMPTS + 1):
        try:
            return run(['xcrun', 'stapler', 'staple', target])
        except BuildError:
            if attempt == STAPLE_ATTEMPTS:
                raise
            time.sleep(STAPLE_WAIT_S)


def make_dmg(bundle, out, *, volume_name=APP_NAME):
    """A read/write compressed disk image holding the .app and an Applications link."""
    with tempfile.TemporaryDirectory() as temporary:
        staging = Path(temporary)
        run(['ditto', bundle, staging / bundle.name])
        (staging / 'Applications').symlink_to('/Applications')
        shutil.copyfile(Path(__file__).with_name('macos-open.txt'), staging / 'Open - Как открыть.txt')
        for attempt in range(1, IMAGE_ATTEMPTS + 1):
            try:
                run(['hdiutil', 'create', '-volname', volume_name, '-srcfolder', staging,
                     '-ov', '-format', 'UDZO', out])
                break
            except BuildError:              # "Resource busy": the system still looks at the new volume (release 4.2.0).
                if attempt == IMAGE_ATTEMPTS:
                    raise
                time.sleep(IMAGE_WAIT_S)
    return Path(out)


def make_zip(bundle, out):
    """The installable archive: the .app as it would be signed, inside a zip.

    A zip is a container, not a signed object - ``codesign`` will not report on
    it - so the manifest records the bundle's own signature separately rather
    than borrowing the container's empty answer.
    """
    out = Path(out)
    # Preserve symlinks, executable permissions and the stapled ticket.
    run(['ditto', '-c', '-k', '--sequesterRsrc', '--keepParent', bundle, out])
    return out


def make_executable(bundle, name):
    """Restore the execute bit on a collected binary, and say whether it was needed.

    PyInstaller copies collected data with its permissions, but an installed
    application that cannot execute its menu bar helper has no menu bar, so the
    bit is checked rather than assumed.
    """
    path = bundle / tray_helper.BUNDLE_DATA_DIR / tray_helper.BUNDLE_SUBFOLDER / name
    if not path.is_file():
        return None, False
    if os.access(path, os.X_OK):
        return path, False
    os.chmod(path, 0o755)
    return path, True


def oldest_system(data):
    """The macOS from which on a native file runs, as (11, 0, 0). Nothing for any other file.

    A file for several processors answers for the part that asks most.
    """
    if data[:4] in (b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf'):
        count, row = int.from_bytes(data[4:8], 'big'), struct.Struct('>8xQQ8x' if data[3] == 0xbf else '>8xII4x')
        if not 0 < count < 16:              # A class of Java begins with the same four bytes.
            return None
        parts = (row.unpack_from(data, 8 + index * row.size) for index in range(count))
        return max(oldest_system(data[start:start + size]) or (0,) for start, size in parts)
    if data[:4] not in (b'\xcf\xfa\xed\xfe', b'\xce\xfa\xed\xfe'):
        return None
    place = 32 if data[0] == 0xcf else 28
    for _ in range(int.from_bytes(data[16:20], 'little')):
        kind, size = struct.unpack_from('<II', data, place)
        if kind in (0x24, 0x32):            # LC_VERSION_MIN_MACOSX, and LC_BUILD_VERSION with the platform before it.
            patch, minor, major = struct.unpack_from('<BBH', data, place + (8 if kind == 0x24 else 12))
            return major, minor, patch
        place += size
    raise BuildError('A native file does not say which macOS it needs.')


def verify_system(bundle):
    """Every native part runs on the oldest macOS that Info.plist promises, also the packed network component."""
    needs = {}
    for path in sorted(bundle.rglob('*')):
        if path.is_file() and not path.is_symlink():
            data = path.read_bytes()
            if system := oldest_system(gzip.decompress(data) if path.suffix == '.gz' else data):
                needs[path.relative_to(bundle).as_posix()] = system
    if not needs:
        return needs
    with (bundle / 'Contents' / 'Info.plist').open('rb') as stream:
        promise = plistlib.load(stream)['LSMinimumSystemVersion']
    newer = [f'{name} needs {".".join(map(str, system))}' for name, system in needs.items()
             if system > tuple(map(int, f'{promise}.0.0'.split('.')[:3]))]
    if newer:
        hints = []
        if any('Python.framework/' in name for name in newer):
            hints.append('Use a python.org universal2 interpreter in an isolated virtual environment.')
        if any('playwright/driver/' in name for name in newer):
            hints.append('Use a clean release environment without the optional Playwright test driver.')
        if any('libcrypto.3.dylib' in name or 'libssl.3.dylib' in name for name in newer):
            hints.append('For OpenSSL on an Intel Mac run packaging/intel_cryptography.py before the build.')
        raise BuildError(f'Info.plist promises macOS {promise}, but the app would not start there:\n  '
                         + '\n  '.join(newer + hints))
    return needs


def verify_bundle(bundle):
    """Structural checks that do not need a signature: plist, executable, resources.

    The resource checks are the ones that catch a spec that forgot the product:
    the bundled ``proxy_workbench/ui`` directory has to exist inside the bundle,
    because that is where the interface is read from at run time, and the menu
    bar helper has to exist and be executable, because F22 is a promise the
    artifact makes to the user.
    """
    plist = bundle / 'Contents' / 'Info.plist'
    if not plist.is_file():
        raise BuildError(f'{plist} is missing: the bundle has no Info.plist.')
    info = plist.read_text(encoding='utf-8', errors='replace')
    for key in ('CFBundleIdentifier', 'CFBundleShortVersionString', 'CFBundleExecutable'):
        if key not in info:
            raise BuildError(f'Info.plist does not declare {key}.')
    if not bundle_executable(bundle).is_file():
        raise BuildError('Info.plist declares an executable that is not in the bundle.')
    if not _bundled_resource(bundle, 'index.html'):
        raise BuildError('the interface assets are not inside the bundle: ui/index.html '
                         'is missing. The spec must copy the ui directory into the app.')
    if not _bundled_resource(bundle, 'sources.json'):
        raise BuildError('sources.json is not inside the bundle; the interface would fail to start.')
    if not _bundled_resource(bundle, 'source-catalog.json'):
        # The catalog is what the Sources page reads. Without it the tab renders
        # an empty list and every built-in source looks absent, which is exactly
        # the kind of quiet breakage this check exists to refuse.
        raise BuildError('source-catalog.json is not inside the bundle; the Sources tab would '
                         'show no catalog at all. The spec must copy it into the app.')
    if not _bundled_resource(bundle, 'openapi.json'):
        raise BuildError('openapi.json is not inside the bundle; API documentation would be unavailable.')
    if not _bundled_resource(bundle, 'exit-regions.json'):
        raise BuildError('The offline exit-region reference is missing.')
    if not _bundled_resource(bundle, 'service_sets.json'):
        raise BuildError('data/service_sets.json is not inside the bundle; service presets would be unavailable.')
    for name in package_files.frozen_files():
        if not _bundled_resource(bundle, Path(name).name):
            raise BuildError(f'{name} is not inside the bundle.')
    helper = tray_helper.in_bundle(bundle)
    if helper is None:
        raise BuildError('the menu bar helper is not inside the bundle. The spec must compile it '
                         '(packaging/tray_helper.py) and collect it; an installed application has '
                         'no swiftc and would run with no menu bar at all.')
    if not os.access(helper, os.X_OK):
        raise BuildError(f'the bundled menu bar helper {helper} is not executable.')
    explanation = explanation_helper(bundle)
    if explanation.resolve() != explanation_helper(bundle.resolve()) or not explanation.is_file():
        raise BuildError(f'The local explanation helper is missing or redirected: {explanation}')
    if not os.access(explanation, os.X_OK):
        raise BuildError(f'The local explanation helper is not executable: {explanation}')
    links = links_helper.in_bundle(bundle)
    if links is None or not os.access(links, os.X_OK):
        raise BuildError('The program for clicked links is missing or not executable.')
    needs = verify_system(bundle)
    if needs:
        print(f'{len(needs)} native files, the newest system that one of them needs: macOS '
              + '.'.join(map(str, max(needs.values()))), flush=True)
    return True


def _bundled_resource(bundle, name):
    """True when a packaged file exists anywhere under the bundle's collected dirs."""
    for folder in ('Contents/Frameworks', 'Contents/Resources'):
        base = bundle / folder
        if base.is_dir() and any(path.is_file() for path in base.rglob(name)):
            return True
    return False


def verify_local_explanation(bundle):
    # A file can be executable and signed but still crash in the runtime.
    # Run only the on-device availability check, never a generation.
    from proxy_workbench.reports import local_explanation
    try:
        with tempfile.TemporaryDirectory(prefix='pw-explanation-') as home:
            result = subprocess.run(
                [str(explanation_helper(bundle)), 'status', '--lang', 'en'],
                env={'PATH': '', 'LANG': 'C', 'LC_ALL': 'C', 'HOME': home, 'CFFIXED_USER_HOME': home},
                input=b'', capture_output=True, timeout=30, check=True,
            )
        report = json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise BuildError('The packaged local explanation helper did not start.') from exc
    if (not isinstance(report, dict) or report.get('schema') != local_explanation.HELPER_SCHEMA
            or report.get('version') != 1 or report.get('mode') != 'status'
            or type(report.get('available')) is not bool
            or report.get('status') != ('available' if report['available'] else 'unavailable')):
        raise BuildError('The packaged local explanation helper returned an invalid status.')


def _launch_error(path):
    """Expose the native failure without copying arbitrary stderr into CI."""
    with path.open('rb') as stream:
        stream.seek(max(0, stream.seek(0, os.SEEK_END) - 8192))
        tail = stream.read(8192).decode('utf-8', errors='replace')
    symbol = re.search(r'Symbol not found: ([_A-Za-z0-9]{1,128})', tail)
    if symbol:
        return f' (missing symbol {symbol[1]})'
    errors = re.findall(r'^(\w{1,64}Error):', tail, re.MULTILINE)
    return f' ({errors[-1]})' if errors else ''


def verify_launch(bundle, *, timeout=120, want_tray=True):
    """Start the built app and confirm what a user would see.

    This is the check that packaged resources, the data path, the worker
    command and the menu bar are all right: the page only appears if the
    bundled UI was found, the per-user folder only appears if the host did not
    try to write into the read-only bundle, and the menu bar only counts if the
    helper process reported the status item it drew.  Ports are chosen by the OS
    and the network stays on loopback.
    """
    verify_local_explanation(bundle)
    home = _short_home()
    # BROWSER keeps a launch check from taking over the build machine's browser:
    # a second start of the app asks the running one to show its page, and
    # that is a real user action even when a build script triggered it.
    env = child_environment(home, {'CFFIXED_USER_HOME': str(home)})
    before = _bundle_state(bundle)
    command = [str(bundle_executable(bundle)), '--no-browser', '--port', '0',
               '--api-port', '0', '--no-gateway']
    if not want_tray:
        command.append('--no-tray')
    # Leave the environment otherwise alone: a real launch is what is verified.
    stderr = home / 'launch.stderr'
    with stderr.open('wb') as stream:
        process = subprocess.Popen(command, env=env, stdout=subprocess.DEVNULL, stderr=stream)
    data = home / 'Library' / 'Application Support' / 'proxy-workbench'
    logs = home / 'Library' / 'Logs' / 'proxy-workbench'
    try:
        try:
            port, page = wait_for_gui_page(data / 'gui-address.json', process, timeout)
            address = f'http://127.0.0.1:{port}/'
            services = verify_service_catalog(address, page)
            component = verify_component(address, page)
        except CheckError as exc:
            raise BuildError(str(exc) + _launch_error(stderr)) from exc
        tray = None
        if want_tray:
            tray = _wait_for_tray(logs / 'tray.log', process, TRAY_READY_TIMEOUT_S)
        if _bundle_state(bundle) != before:
            raise BuildError('the built app wrote into its own bundle; an installed app must keep '
                             'state in the per-user folder.')
        second = _second_launch(bundle, command, env, timeout)
        if process.poll() is not None:
            raise BuildError('the first instance exited during the second launch')
        return dict(address=address, data=str(data), page_bytes=len(page),
                    bundle_unchanged=True, tray=tray, second_launch=second, service_catalog=services,
                    component=component)
    finally:
        process.terminate()
        try:
            process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(10)
        report = _tray_report(logs / 'tray.log') if want_tray else None
        left = _wait_no_helper(report, 15)
        shutil.rmtree(home, ignore_errors=True)
        if left:
            print(f'warning: the menu bar helper outlived the app (pid {left})', file=sys.stderr)


def _short_home():
    """Respect the builder's TMPDIR. desktop_control shortens long socket paths."""
    return Path(tempfile.mkdtemp(prefix='pw-launch-'))


def _second_launch(bundle, command, env, timeout):
    """A second start of the artifact must reach the first one, not rival it.

    Count the same Desktop launch before and after. The bundled executable
    also handles CLI commands and worker requests in separate processes.
    """
    before = _instances(bundle, command[1:])
    # Keep both starts isolated even when the first instance exits unexpectedly.
    second = subprocess.run(command, env=env, capture_output=True, text=True, timeout=timeout, check=False)
    after = _instances(bundle, command[1:])
    if second.returncode != 0 or before != 1 or after != before:
        raise BuildError(f'second launch failed: exit={second.returncode}, instances={before}->{after}')
    said = [line.strip() for line in (second.stdout or '').splitlines() if line.strip()]
    return dict(exit_code=second.returncode, said=said[-1:] if said else [],
                instances_before=before, instances_after=after,
                one_instance=True)


def _instances(bundle, arguments):
    needle = ' '.join([str(bundle_executable(bundle)), *arguments])
    try:
        done = subprocess.run(['ps', '-Aww', '-o', 'command='], capture_output=True, text=True, timeout=20,
                              check=True)
    except (OSError, subprocess.SubprocessError):
        return -1
    return sum(1 for line in (done.stdout or '').splitlines() if line.strip() == needle)


def _wait_no_helper(report, timeout):
    """Wait for this launch's status item, without logging other processes' arguments."""
    pid = report.get('pid') if isinstance(report, dict) else None
    if type(pid) is not int or pid <= 1:
        return None
    deadline = time.monotonic() + timeout
    while _alive(pid):
        if time.monotonic() >= deadline:
            return pid
        time.sleep(0.25)
    return None


def _bundle_state(bundle):
    """Names and sizes of everything in the bundle, to prove a launch changed none of it."""
    return sorted((str(path.relative_to(bundle)), path.stat().st_size)
                  for path in bundle.rglob('*') if path.is_file())


def _wait_for_tray(path, process, timeout):
    """Wait for the helper to report the status item it drew.

    The report comes from the helper itself into its own log, so this is the
    menu bar talking about itself, not the build guessing from a file name.
    """
    deadline = time.monotonic() + timeout
    report = None
    while time.monotonic() < deadline:
        report = _tray_report(path)
        if report is not None:
            break
        if process.poll() is not None:
            raise BuildError('the built app exited before the menu bar helper reported anything.')
        time.sleep(0.25)
    if report is None:
        raise BuildError(f'the menu bar helper of the built app did not report within {timeout}s '
                         f'(nothing in {path}).')
    if not report.get('status_item'):
        raise BuildError(f'the menu bar helper did not create a status item: {report}')
    if not _alive(report.get('pid')):
        raise BuildError(f'the menu bar helper reported pid {report.get("pid")} and then it was gone.')
    return report


def _tray_report(path):
    try:
        text = path.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return None
    for line in reversed(text.splitlines()):
        marker = line.find('ready ')
        if marker < 0:
            continue
        try:
            report = json.loads(line[marker + len('ready '):])
            if isinstance(report, dict):
                return report
        except ValueError:
            continue
    return None


def _alive(pid):
    try:
        os.kill(int(pid), 0)
    except (TypeError, ValueError, ProcessLookupError, PermissionError) as exc:
        return isinstance(exc, PermissionError)
    except OSError:
        return False
    return True


def main(argv=None):
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--arch', default=platform.machine().lower(), choices=list(SUPPORTED_ARCHES))
    parser.add_argument('--dist', default=str(root / 'dist'))
    parser.add_argument('--sign', action=argparse.BooleanOptionalAction, default=False,
                        help='sign with a valid Developer ID Application identity')
    parser.add_argument('--notarize', action='store_true', help='submit to Apple notary service')
    parser.add_argument('--no-dmg', action='store_true')
    parser.add_argument('--channel', default='stable')
    parser.add_argument('--notes-url', default=None)
    parser.add_argument('--pyinstaller', default=None, help='path to the pyinstaller entry point')
    parser.add_argument('--no-verify', action='store_true', help='skip starting the built app')
    parser.add_argument('--no-tray', action='store_true',
                        help='do not require a menu bar (a build machine without a window session)')
    args = parser.parse_args(argv)
    dist = Path(args.dist).absolute()  # PyInstaller runs in the source folder

    from proxy_workbench.base.branding import PRODUCT_VERSION
    if args.notarize and not args.sign:
        print('--notarize requires --sign', file=sys.stderr)
        return 3
    signing = desktop.signing_status() if args.sign else None
    if args.sign and (not signing.available or not signing.identity.startswith('Developer ID Application: ')):
        print(f'refusing to build without a valid Developer ID Application: {signing.reason}', file=sys.stderr)
        return 3
    notary = None
    if args.notarize:
        try:
            notary = notary_key()
        except BuildError as exc:
            print(f'refusing to build a notarized release: {exc}', file=sys.stderr)
            return 3
        if notary is None:
            notarization = desktop.notarization_status()
            if not notarization.available:
                print(f'refusing to build a notarized release: {notarization.reason}', file=sys.stderr)
                return 3
            notary = notarization.profile
    identity = signing.identity if signing else None

    tray_helper_path, tray_reason = (None, 'not built')
    if sys.platform == 'darwin':
        tray_helper_path, tray_reason = build_tray_helper(root)
    print(json.dumps(dict(menu_bar_helper=str(tray_helper_path or ''), reason=tray_reason),
                     ensure_ascii=False), flush=True)

    try:
        bundle = build_app(root, dist, arch=args.arch, pyinstaller=args.pyinstaller, identity=identity)
        helper, fixed = make_executable(bundle, desktop.TRAY_HELPER_NAME)
        if links_helper.in_bundle(bundle):
            os.chmod(links_helper.in_bundle(bundle), 0o755)
        verify_bundle(bundle)
        changed = remove_empty_helper_link(bundle)
        if args.sign:
            sign_app(bundle, identity)
        elif changed:
            # Removing the link changes the resource seal. Local previews use
            # no publisher identity, timestamp service or network connection.
            run(['codesign', '--force', '--sign', '-', '--timestamp=none', bundle])
        if changed:
            run(['codesign', '--verify', '--deep', '--strict', bundle])
        launch = None if args.no_verify else verify_launch(bundle, want_tray=not args.no_tray)
        notarized = args.notarize and notarize(bundle, notary)
        bundle_signature = require_signature(bundle, identity) if args.sign else desktop.signature_of(bundle)
        if not args.sign and bundle_signature.signed:
            raise BuildError('Unexpected publisher signature on an unsigned build.')
        artifacts = [make_zip(bundle, dist / f'proxy-workbench-{PRODUCT_VERSION}-macos-{args.arch}.zip')]
        if not args.no_dmg:
            dmg = make_dmg(bundle, dist / f'proxy-workbench-{PRODUCT_VERSION}-macos-{args.arch}.dmg')
            if args.sign:
                run(['codesign', '--force', '--timestamp', '--identifier', dmg.name, '--sign', identity, dmg])
                require_signature(dmg, identity)
            if args.notarize:
                notarize(dmg, notary)
            artifacts.append(dmg)
        manifest = build_manifest(artifacts, version=PRODUCT_VERSION, channel=args.channel,
                                  notes_url=args.notes_url, platform='darwin')
        if not args.no_dmg:
            disk = manifest['artifacts'][-1]
            if disk['signature']['signed'] != args.sign or (args.sign and disk['signature']['authority'] != identity):
                raise BuildError('The final disk image signature does not match the requested signing mode.')
            disk['notarized'] = notarized
    except (BuildError, OSError, ProvenanceError) as exc:
        print(f'build failed: {exc}', file=sys.stderr)
        return 2

    manifest['arch'] = args.arch
    manifest['built_at'] = time.time()
    manifest['verified'] = dict(bundle_structure=True, launched=bool(launch), detail=launch)
    manifest['menu_bar'] = dict(
        helper=str(helper) if helper else None, built_on_this_machine=bool(tray_helper_path),
        reason=tray_reason, execute_bit_restored=bool(fixed),
        checked=bool(launch) and not args.no_tray,
        confirmed=bool(launch and launch.get('tray')),
        report=(launch or {}).get('tray'))
    if not manifest['menu_bar']['checked']:
        # Say which of the two it is: a menu bar nobody looked at is not a
        # menu bar that was not there.
        option = '--no-verify' if args.no_verify else '--no-tray'
        manifest['menu_bar']['reason'] = desktop.tr(
            f'При сборке с {option} значок в строке меню не проверялся.',
            f'The menu bar item was not checked because the build used {option}.')
    manifest['bundle'] = dict(name=bundle.name, signature=bundle_signature.as_dict(),
                              notarized=notarized)
    path = write_manifest(dist / f'proxy-workbench-{PRODUCT_VERSION}-macos-{args.arch}.manifest.json', manifest)
    print(f'manifest: {path}')
    print(f"  {bundle.name}: signed={bundle_signature.signed} ({bundle_signature.reason})"
          f"{', notarized' if manifest['bundle']['notarized'] else ', not notarized'}")
    print(f"  menu bar: {'confirmed at launch' if manifest['menu_bar']['confirmed'] else 'NOT confirmed'}"
          f" ({manifest['menu_bar']['reason']})")
    if launch:
        print(f"  second launch: {json.dumps(launch['second_launch'], ensure_ascii=False)}")
    for entry in manifest['artifacts']:
        print(f"  {entry['name']}: container signed={entry['signature']['signed']} "
              f"({entry['signature']['reason']})")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
