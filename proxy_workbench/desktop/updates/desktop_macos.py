"""Separate unmounted signature checks from an explicitly confirmed DiskImageMounter handoff."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import re
from subprocess import DEVNULL, SubprocessError, run
import sys
import tempfile

from .. import host as desktop
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION


_TEMP = '/private/tmp'
_MOUNTER = '/System/Library/CoreServices/DiskImageMounter.app'
_CODESIGN = '/usr/bin/codesign'
_HOST_REQUIRED = 'macos_signed_app_required'


def verify_image(package, candidate, recheck):
    """Use only the executing Desktop process as the Developer ID trust anchor."""
    if (sys.platform != 'darwin' or package.suffix != '.dmg'
            or package.name != check._target(candidate.version)
            or desktop.compare_versions(candidate.version, PRODUCT_VERSION) <= 0):
        raise check.Refusal('unsupported_desktop_target')
    return _verify(recheck, package)


def verify_running(recheck):
    if sys.platform != 'darwin':
        raise check.Refusal(_HOST_REQUIRED)
    return _verify(recheck)


def _probe(recheck, failure, *command):
    recheck()
    try:
        done = run(list(command), stdin=DEVNULL, capture_output=True, timeout=60, cwd='/',
                   env={'PATH': '/usr/bin:/usr/sbin:/bin:/sbin', 'LC_ALL': 'C'})
    except (OSError, SubprocessError):
        raise check.Refusal('macos_tool_unavailable') from None
    recheck()
    if done.returncode:
        raise check.Refusal(failure)
    return done


def _developer(team):
    if not re.fullmatch('[A-Z0-9]{10}', team):
        raise check.Refusal(_HOST_REQUIRED)
    return ('=anchor apple generic and certificate 1[field.1.2.840.113635.100.6.2.6] exists '
            'and certificate leaf[field.1.2.840.113635.100.6.1.13] exists '
            f'and certificate leaf[subject.OU] = "{team}"')


def _app_requirement(team, version):
    return (_developer(team) + ' and identifier "org.proxyworkbench.app" '
            'and info[CFBundleIdentifier] = "org.proxyworkbench.app" '
            f'and info[CFBundleExecutable] = "{PRODUCT_NAME}" '
            f'and info[CFBundleName] = "{PRODUCT_NAME}" '
            f'and info[CFBundleShortVersionString] = "{version}" '
            f'and info[CFBundleVersion] = "{version}"')


def _verify(recheck, package=None):
    bundle = desktop.macos_bundle() if desktop.frozen() else None
    if bundle is None or bundle.name != PRODUCT_NAME + '.app':
        raise check.Refusal(_HOST_REQUIRED)

    def probe(failure, *command):
        done = _probe(recheck, failure, *command)
        return done.stderr + b'\n' + done.stdout

    # Display is only a hint. Test the Apple chain, certificate class and team
    # against our live PID as well, even if the bundle on disk was replaced.
    report = probe(_HOST_REQUIRED, _CODESIGN, '--display', '--verbose=4', str(bundle))
    teams = re.findall(rb'^TeamIdentifier=([^\n]*)$', report, re.M)
    if len(teams) != 1 or not re.fullmatch(rb'[A-Z0-9]{10}', teams[0]):
        raise check.Refusal(_HOST_REQUIRED)
    team = teams[0].decode('ascii')
    developer = _developer(team)
    host = _app_requirement(team, PRODUCT_VERSION)
    verify = (_CODESIGN, '--verify', '--strict', '--verbose=2')
    probe(_HOST_REQUIRED, *verify, '--deep', '-R', host, str(os.getpid()))

    if package is None:
        return team

    # The release builder signs the DMG under its official filename. Require
    # this signed identifier as well as the Ed25519 catalog's digest and name.
    image = str(package.absolute())
    probe('macos_signature_failed', *verify, '-R', developer + f' and identifier "{package.name}"', image)
    probe('macos_ticket_failed', '/usr/bin/xcrun', 'stapler', 'validate', image)
    assessment = probe('macos_policy_failed', '/usr/sbin/spctl', '--assess', '--type', 'open',
                       '--context', 'context:primary-signature', '--ignore-cache', '--no-cache',
                       '--verbose=4', image)
    if re.findall(rb'^source=([^\n]*)$', assessment, re.M) != [b'Notarized Developer ID']:
        raise check.Refusal('macos_policy_failed')
    return team


def confirm_publication(version, digest):
    from proxy_workbench.base.i18n import tr

    message = tr('Сверить этот выпуск с GitHub один раз? Desktop запросит только сведения о последнем '
                 'выпуске. Ежедневные проверки GitHub не включатся. Следующий запрос возможен через 24 часа. '
                 'DMG останется закрытым.',
                 'Check this release against GitHub once? Desktop will request only the latest release '
                 'metadata. Daily GitHub checks will stay off. The next request is possible in 24 hours. '
                 'The DMG will stay closed.')
    return dialog(f'{message}\n\n{version}\nupdates.json SHA-256 {digest}', confirm=True,
                  action=tr('Сверить с GitHub', 'Check GitHub once'))


def dialog(text, *, confirm=False, action=None):
    """Use the alternate button only. Failure, timeout and default all decline."""
    import ctypes as c
    from proxy_workbench.base.i18n import tr

    cf = c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    ref = c.c_void_p
    cf.CFStringCreateWithCString.argtypes = [ref, c.c_char_p, c.c_uint32]
    cf.CFStringCreateWithCString.restype = ref
    cf.CFRelease.argtypes = [ref]
    cf.CFRelease.restype = None
    alert = cf.CFUserNotificationDisplayAlert
    alert.argtypes = [c.c_double, c.c_ulong, *([ref] * 8), c.POINTER(c.c_ulong)]
    alert.restype = c.c_int32
    with ExitStack() as stack:
        def string(value):
            result = cf.CFStringCreateWithCString(None, value.encode('utf-8'), 0x08000100)
            if not result:
                raise check.Refusal('macos_tool_unavailable')
            stack.callback(cf.CFRelease, result)
            return result

        answer = c.c_ulong(3)
        default = tr('Отмена', 'Cancel') if confirm else 'OK'
        alternate = string(action or tr('Открыть DMG', 'Open DMG')) if confirm else None
        status = alert(0, 2, None, None, None, string(PRODUCT_NAME), string(text),
                       string(default), alternate, None, c.byref(answer))
        return confirm and status == 0 and answer.value == 1


@contextmanager
def pin(path):
    """Hold an open descriptor. Only the separate dispatch copy is made immutable."""
    with check._checked_open(path, check._stamp(path)) as stream:
        if os.fstat(stream.fileno()).st_nlink != 1:
            raise check.Refusal('hardlink_refused')
        yield


@contextmanager
def _protect(folder_fd, file_fd):
    """Darwin flags apply only to our two disposable inodes, never to user files."""
    import ctypes as c
    import stat
    import time

    libc = c.CDLL('/usr/lib/libSystem.B.dylib', use_errno=True)
    flags = libc.fchflags
    flags.argtypes = [c.c_int, c.c_uint32]
    quarantine = libc.fsetxattr
    quarantine.argtypes = [c.c_int, c.c_char_p, c.c_char_p, c.c_size_t, c.c_uint32, c.c_int]
    # The fresh copy carries no untrusted resource fork. Mark it as downloaded
    # even if the user's downloader did not set a quarantine attribute.
    value = f'0081;{int(time.time()):x};{PRODUCT_NAME};'.encode()
    if quarantine(file_fd, b'com.apple.quarantine', value, len(value), 0, 0):
        raise check.Refusal('macos_image_unprotected')

    def change(fd, value):
        if flags(fd, value):
            raise check.Refusal('macos_image_unprotected')

    with ExitStack() as stack:
        for fd in (file_fd, folder_fd):
            original = os.fstat(fd).st_flags
            change(fd, original | stat.UF_IMMUTABLE)
            stack.callback(change, fd, original)
        yield


def open_image(package, stamp, candidate, team, recheck, before_open, *, installed=None):
    """Keep DiskImageMounter on a private immutable copy through synchronous handoff."""
    if sys.platform != 'darwin' or package.name != check._target(candidate.version) or package.suffix != '.dmg':
        raise check.Refusal('unsupported_desktop_target')
    # Use the system's sticky temporary directory, never a path from the browser,
    # environment or source folder. The original image stays where the user put it.
    with tempfile.TemporaryDirectory(prefix='.pwb-dmg-', dir=_TEMP) as folder, ExitStack() as stack:
        image = Path(folder) / package.name
        directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        stack.callback(os.close, directory)
        fd = os.open(package.name, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600, dir_fd=directory)
        staged = stack.enter_context(os.fdopen(fd, 'w+b'))
        with check._checked_open(package, stamp) as source:
            remaining = candidate.size
            while remaining:
                chunk = source.read(min(remaining, 1024 * 1024))
                if not chunk:
                    raise check.Refusal('changed_during_check')
                staged.write(chunk)
                remaining -= len(chunk)
        staged.flush()
        os.fsync(fd)
        stack.enter_context(_protect(directory, fd))
        expected = check._file_stamp(os.fstat(fd))

        def ready():
            recheck()
            if (not os.path.samestat(os.fstat(directory), image.parent.lstat())
                    or os.fstat(fd).st_nlink != 1):
                raise check.Refusal('changed_during_check')
            check._require_unchanged(image, expected)

        ready()
        check._artifact_digest(image, expected, candidate.sha256)
        if verify_image(image, candidate, ready) != team:
            raise check.Refusal('macos_signature_failed')
        ready()
        before_open()
        ready()
        # Launch Services must use the named system app, never a registered
        # default handler. Wait for that instance before discarding the copy.
        result = run(['/usr/bin/open', '-n', '-W', '-a', _MOUNTER, str(image)],
                     stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL, cwd='/',
                     env={'PATH': '/usr/bin:/usr/sbin:/bin:/sbin', 'LC_ALL': 'C'})
        if result.returncode:
            raise check.Refusal('macos_open_failed')
        if installed is not None:
            from . import desktop_bundle as bundle

            ready()
            return bundle.replace(image, installed, candidate, team, ready)
        return True
