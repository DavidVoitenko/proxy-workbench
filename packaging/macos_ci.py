"""Prepare the optional macOS identity on a disposable CI runner."""
import base64
import binascii
import os
from pathlib import Path
import subprocess
import tempfile


def prepare(env):
    names = ('MACOS_CERTIFICATE', 'MACOS_CERTIFICATE_PASSWORD', 'MACOS_KEYCHAIN_PASSWORD',
             'NOTARYTOOL_PROFILE')
    if not any(env.get(name) for name in (*names, 'MACOS_SIGNING_IDENTITY', 'LEGACY_APPLE_AUTH')):
        return False
    missing = [name for name in names if not env.get(name, '').strip()]
    if missing:
        raise SystemExit('Incomplete macOS signing configuration. Missing ' + ', '.join(missing))
    # Do not let secrets propagate to subprocesses or expose them in argv.
    clean = {name: env[name] for name in ('HOME', 'PATH', 'TMPDIR') if name in env}
    profile = env['NOTARYTOOL_PROFILE'].strip()
    if subprocess.run(['xcrun', 'notarytool', 'history', '--keychain-profile', profile],
                      env=clean, capture_output=True, timeout=90).returncode:
        raise SystemExit('Cannot access the configured notarytool profile on this runner.')
    folder = Path(env['RUNNER_TEMP'])
    keychain = folder / 'workbench-build.keychain-db'
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        cert = Path(temp) / 'identity.p12'
        try:
            cert.write_bytes(base64.b64decode(env['MACOS_CERTIFICATE'].strip(), validate=True))
        except (ValueError, binascii.Error):
            raise SystemExit('MACOS_CERTIFICATE must contain base64 PKCS#12 data.') from None
        # security -i reads commands from stdin. Restrict its quoting syntax
        # and capture both streams, including diagnostics on failed imports.
        def quote(value):
            if any(c in str(value) for c in '"\\\r\n\0'):
                raise SystemExit('Unsupported character in macOS signing configuration.')
            return '"' + str(value) + '"'

        key = quote(keychain.as_posix())
        unlock = quote(env['MACOS_KEYCHAIN_PASSWORD'])
        secret = quote(env['MACOS_CERTIFICATE_PASSWORD'])
        for command in (
                f'create-keychain -p {unlock} {key}',
                f'unlock-keychain -p {unlock} {key}',
                f'import {quote(cert.as_posix())} -k {key} -f pkcs12 -P {secret} -T /usr/bin/codesign',
                f'set-key-partition-list -S apple-tool:,apple: -s -k {unlock} {key}'):
            done = subprocess.run(['security', '-iq'], input=command + '\n', text=True,
                                  env=clean, capture_output=True, timeout=30)
            if done.returncode:
                raise SystemExit('Signing keychain setup failed at ' + command.split()[0])
    # Keep the login keychain available for the pre-provisioned notary profile.
    subprocess.run(['security', 'list-keychains', '-d', 'user', '-s', str(keychain), 'login.keychain-db'],
                   env=clean, check=True, timeout=30)
    return True


if __name__ == '__main__':
    signed = prepare(os.environ)
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
        print(f'sign={"true" if signed else "false"}', file=output)
