"""Import a throwaway certificate the way a signed macOS release does, on a disposable machine.

The release creates its keychain with real secrets and only after a tag exists.
This check makes a self-signed certificate that lives one day, gives it to the
same code and asks Apple's own `security` whether codesign could use it.
"""
from __future__ import annotations

import argparse
import base64
import datetime
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from split_tun import disposable, finish, require  # noqa: E402

NAME = 'Workbench CI'
_SECURITY = '/usr/bin/security'


def identity(password):
    """PKCS#12 data with the old encryption, the only one that Apple's import reads."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import PrivateFormat, pkcs12

    key = rsa.generate_private_key(65537, 2048)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, NAME)])
    now = datetime.datetime.now(datetime.timezone.utc)
    certificate = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                   .serial_number(1).not_valid_before(now - datetime.timedelta(minutes=5))
                   .not_valid_after(now + datetime.timedelta(days=1))
                   .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.CODE_SIGNING]), True)
                   .sign(key, hashes.SHA256()))
    encryption = (PrivateFormat.PKCS12.encryption_builder().kdf_rounds(2048)
                  .key_cert_algorithm(pkcs12.PBES.PBESv1SHA1And3KeyTripleDESCBC).hmac_hash(hashes.SHA1())
                  .build(password.encode('ascii')))
    return pkcs12.serialize_key_and_certificates(NAME.encode('ascii'), key, certificate, None, encryption)


def _security(*arguments):
    done = subprocess.run([_SECURITY, *arguments], capture_output=True, text=True, timeout=60)
    require(done.returncode == 0, 'security_failed', f'{arguments[0]}: {done.stderr[-500:]}')
    return done.stdout + done.stderr


def search_list():
    return re.findall(r'"(.+)"', _security('list-keychains', '-d', 'user'))


def run():
    disposable(('darwin',))
    import macos_ci

    before = search_list()
    secrets = dict(MACOS_CERTIFICATE=base64.b64encode(identity('fixture')).decode('ascii'),
                   MACOS_CERTIFICATE_PASSWORD='fixture')
    clean = {name: os.environ[name] for name in ('HOME', 'PATH', 'TMPDIR') if name in os.environ}
    folder = Path(os.environ['RUNNER_TEMP'])
    try:
        keychain = macos_ci.import_identity(secrets, folder, clean)
        require(NAME in _security('find-identity', '-p', 'codesigning', str(keychain)), 'identity_missing')
        settings = _security('show-keychain-info', str(keychain))
        require(f'timeout={macos_ci.UNLOCKED_SECONDS}s' in settings, 'keychain_locks_too_early', settings)
    finally:
        if (folder / macos_ci.KEYCHAIN).exists():
            _security('delete-keychain', str(folder / macos_ci.KEYCHAIN))
        _security('list-keychains', '-d', 'user', '-s', *before)
    require(search_list() == before, 'search_list_not_restored')
    return dict(ok=True, platform='macos', unlocked_seconds=macos_ci.UNLOCKED_SECONDS, restored=True)


def main(argv=None):
    argparse.ArgumentParser(description=__doc__, allow_abbrev=False).parse_args(argv)
    return finish('Signing keychain', run)


if __name__ == '__main__':
    raise SystemExit(main())
