"""Prepare the optional macOS identity on a disposable CI runner.

Everything lives in RUNNER_TEMP: a new keychain with the Developer ID
certificate and, for a clean runner, the App Store Connect API key that
notarytool reads directly. The workflow deletes both after the build.
"""
import base64
import binascii
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile

KEYCHAIN = 'workbench-build.keychain-db'
NOTARY_KEY = 'workbench-notary.p8'
CERTIFICATE = ('MACOS_CERTIFICATE', 'MACOS_CERTIFICATE_PASSWORD')
API_KEY = ('MACOS_NOTARY_KEY', 'MACOS_NOTARY_KEY_ID', 'MACOS_NOTARY_ISSUER')
PROFILE = 'NOTARYTOOL_PROFILE'
OPTIONAL = ('MACOS_KEYCHAIN_PASSWORD', 'MACOS_SIGNING_IDENTITY', 'LEGACY_APPLE_AUTH')
# The keychain must outlast the build. New keychains lock after five minutes.
UNLOCKED_SECONDS = 6 * 3600
KEY_ID = re.compile(r'[A-Za-z0-9]{8,32}')
ISSUER = re.compile(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}')


def _private_key(value):
    """Accept the downloaded .p8 text or its base64 form. Never echo the input."""
    from cryptography.exceptions import UnsupportedAlgorithm
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    text = value.strip()
    if not text.startswith('-----BEGIN '):
        try:
            text = base64.b64decode(''.join(text.split()), validate=True).decode('ascii').strip()
        except (ValueError, binascii.Error):
            raise SystemExit('MACOS_NOTARY_KEY must contain the .p8 file or its base64 text.') from None
    data = text.replace('\r\n', '\n').encode('ascii', 'replace') + b'\n'
    try:
        key = load_pem_private_key(data, None)
    except (TypeError, ValueError, UnsupportedAlgorithm):
        key = None
    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
        raise SystemExit('MACOS_NOTARY_KEY is not an App Store Connect API key (.p8).')
    return data


def notary_arguments(env, folder):
    """Return the notarytool credentials. Only the path of the key reaches argv."""
    if not any(env.get(name) for name in API_KEY):
        return ['--keychain-profile', env[PROFILE].strip()]
    key_id, issuer = (env[name].strip() for name in API_KEY[1:])
    if not KEY_ID.fullmatch(key_id):
        raise SystemExit('MACOS_NOTARY_KEY_ID must be the key ID from App Store Connect.')
    if not ISSUER.fullmatch(issuer):
        raise SystemExit('MACOS_NOTARY_ISSUER must be the issuer UUID of a team key.')
    data = _private_key(env['MACOS_NOTARY_KEY'])
    path = folder / NOTARY_KEY
    path.unlink(missing_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
    with os.fdopen(os.open(path, flags, 0o600), 'wb') as stream:
        stream.write(data)
    return ['--key', str(path), '--key-id', key_id, '--issuer', issuer]


def check_notary(credentials, clean):
    """Stop before a long build when Apple would refuse the submission."""
    try:
        done = subprocess.run(['xcrun', 'notarytool', 'history', *credentials],
                              env=clean, capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.SubprocessError):
        raise SystemExit('notarytool did not answer on this runner.') from None
    if not done.returncode:
        return
    # Tell a wrong key (401) from an unsigned agreement (403), without the raw output.
    status = re.search(r'HTTP status code: (\d{3})', f'{done.stdout or ""}{done.stderr or ""}')
    what = 'App Store Connect API key' if '--key' in credentials else 'configured notarytool profile'
    raise SystemExit(f'Apple did not accept the {what}' + (f' (HTTP {status[1]}).' if status else '.'))


def import_identity(env, folder, clean):
    """Create an unlocked keychain that holds nothing but the supplied certificate."""
    keychain = folder / KEYCHAIN
    # Nobody has to remember a password for a keychain that lives one job.
    password = env.get('MACOS_KEYCHAIN_PASSWORD', '').strip() or secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        cert = Path(temp) / 'identity.p12'
        try:
            cert.write_bytes(base64.b64decode(''.join(env['MACOS_CERTIFICATE'].split()), validate=True))
        except (ValueError, binascii.Error):
            raise SystemExit('MACOS_CERTIFICATE must contain base64 PKCS#12 data.') from None

        # security -i reads commands from stdin. Restrict its quoting syntax
        # and capture both streams, including diagnostics on failed imports.
        def quote(value):
            if any(c in str(value) for c in '"\\\r\n\0'):
                raise SystemExit('Unsupported character in macOS signing configuration.')
            return '"' + str(value) + '"'

        key = quote(keychain.as_posix())
        unlock = quote(password)
        secret = quote(env['MACOS_CERTIFICATE_PASSWORD'])
        for command in (
                f'create-keychain -p {unlock} {key}',
                f'set-keychain-settings -u -t {UNLOCKED_SECONDS} {key}',
                f'unlock-keychain -p {unlock} {key}',
                f'import {quote(cert.as_posix())} -k {key} -f pkcs12 -P {secret} -T /usr/bin/codesign',
                f'set-key-partition-list -S apple-tool:,apple: -s -k {unlock} {key}'):
            done = subprocess.run(['security', '-iq'], input=command + '\n', text=True,
                                  env=clean, capture_output=True, timeout=30)
            if done.returncode:
                raise SystemExit('Signing keychain setup failed at ' + command.split()[0])
    # Keep the login keychain available for a pre-provisioned notary profile.
    subprocess.run(['security', 'list-keychains', '-d', 'user', '-s', str(keychain), 'login.keychain-db'],
                   env=clean, check=True, timeout=30)
    return keychain


def prepare(env):
    if not any(env.get(name) for name in (*CERTIFICATE, *API_KEY, PROFILE, *OPTIONAL)):
        return False
    api = any(env.get(name) for name in API_KEY)
    if api and env.get(PROFILE):
        raise SystemExit(f'Set either the API key or {PROFILE}, not both.')
    # A clean GitHub runner has no saved profile, so ask for the API key first.
    names = (*CERTIFICATE, *(API_KEY if api or not env.get(PROFILE) else (PROFILE,)))
    missing = [name for name in names if not env.get(name, '').strip()]
    if missing:
        raise SystemExit('Incomplete macOS signing configuration. Missing ' + ', '.join(missing))
    # Do not let secrets propagate to subprocesses or expose them in argv.
    clean = {name: env[name] for name in ('HOME', 'PATH', 'TMPDIR') if name in env}
    folder = Path(env['RUNNER_TEMP'])
    try:
        check_notary(notary_arguments(env, folder), clean)
        import_identity(env, folder, clean)
    except BaseException:
        (folder / NOTARY_KEY).unlink(missing_ok=True)
        raise
    return True


if __name__ == '__main__':
    signed = prepare(os.environ)
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
        print(f'sign={"true" if signed else "false"}', file=output)
        key = Path(os.environ['RUNNER_TEMP']) / NOTARY_KEY
        if signed and key.is_file():
            print(f'notary_key={key}', file=output)
