"""Check the signed disk image without mounting it or running its contents."""
from __future__ import annotations

import os
import re
from subprocess import DEVNULL, SubprocessError, run
import sys

from . import desktop, update_preflight as check
from .branding import PRODUCT_NAME, PRODUCT_VERSION


_CODESIGN = '/usr/bin/codesign'
_HOST_REQUIRED = 'macos_signed_app_required'


def verify_image(package, candidate, recheck):
    """Use only the executing Desktop process as the Developer ID trust anchor."""
    if (sys.platform != 'darwin' or package.suffix != '.dmg'
            or package.name != check._target(candidate.version)
            or desktop.compare_versions(candidate.version, PRODUCT_VERSION) <= 0):
        raise check.Refusal('unsupported_desktop_target')
    bundle = desktop.macos_bundle() if desktop.frozen() else None
    if bundle is None or bundle.name != PRODUCT_NAME + '.app':
        raise check.Refusal(_HOST_REQUIRED)

    def probe(failure, *command):
        recheck()
        try:
            done = run(list(command), stdin=DEVNULL, capture_output=True, timeout=60, cwd='/',
                       env={'PATH': '/usr/bin:/usr/sbin:/bin:/sbin', 'LC_ALL': 'C'})
        except (OSError, SubprocessError):
            raise check.Refusal('macos_tool_unavailable') from None
        recheck()
        if done.returncode:
            raise check.Refusal(failure)
        return done.stderr + b'\n' + done.stdout

    # Display is only a hint. Test the Apple chain, certificate class and team
    # against our live PID as well, even if the bundle on disk was replaced.
    report = probe(_HOST_REQUIRED, _CODESIGN, '--display', '--verbose=4', str(bundle))
    teams = re.findall(rb'^TeamIdentifier=([^\n]*)$', report, re.M)
    if len(teams) != 1 or not re.fullmatch(rb'[A-Z0-9]{10}', teams[0]):
        raise check.Refusal(_HOST_REQUIRED)
    team = teams[0].decode('ascii')
    developer = ('=anchor apple generic and certificate 1[field.1.2.840.113635.100.6.2.6] exists '
                 'and certificate leaf[field.1.2.840.113635.100.6.1.13] exists '
                 f'and certificate leaf[subject.OU] = "{team}"')
    host = (developer + ' and identifier "org.proxyworkbench.app" '
            'and info[CFBundleIdentifier] = "org.proxyworkbench.app" '
            f'and info[CFBundleExecutable] = "{PRODUCT_NAME}" '
            f'and info[CFBundleName] = "{PRODUCT_NAME}" '
            f'and info[CFBundleShortVersionString] = "{PRODUCT_VERSION}" '
            f'and info[CFBundleVersion] = "{PRODUCT_VERSION}"')
    verify = (_CODESIGN, '--verify', '--strict', '--verbose=2')
    probe(_HOST_REQUIRED, *verify, '--deep', '-R', host, str(os.getpid()))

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
