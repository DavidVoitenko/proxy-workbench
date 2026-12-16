#!/usr/bin/python3 -I
"""OpenWrt CLI and the optional loopback service. Empty arguments show help."""
import os
from pathlib import Path
import signal
import stat
import sys


def check_crypto(expected):
    import cryptography
    if cryptography.__version__ != expected:
        raise SystemExit('OpenWrt package requires python3-cryptography ' + expected
                         + '. Rebuild against the installed release feed.')
    # A distro version is usable only with the same verification, vault and
    # signing interfaces as the application. Never fall back to weaker checks.
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    from cryptography.x509 import verification
    for api, names in (
            (x509.Certificate, ('not_valid_before_utc', 'not_valid_after_utc', 'verify_directly_issued_by')),
            (verification, ('PolicyBuilder', 'Store', 'DNSName', 'IPAddress', 'VerificationError')),
            (Ed25519PublicKey, ('public_bytes_raw', 'verify')),
            (Ed25519PrivateKey, ('sign',)), (X25519PrivateKey, ('public_key',)),
            (AESGCM, ('encrypt', 'decrypt')), (Scrypt, ('derive',))):
        for name in names:
            if not hasattr(api, name):
                raise SystemExit('Incompatible python3-cryptography: missing ' + name)
    hashes.Hash(hashes.SHA256()).finalize()


def service_args(args):
    home = Path('/etc/proxy-workbench')
    info = home.lstat()
    if (os.geteuid() == 0 or info.st_uid != os.geteuid() or not stat.S_ISDIR(info.st_mode)
            or stat.S_IMODE(info.st_mode) != 0o700 or Path.home() != home):
        raise SystemExit('Service requires a private /etc/proxy-workbench owned by the service user (0700)')
    if (len(args) != 2 or not args[1].isascii() or not args[1].isdecimal()
            or len(args[1]) > 5 or not 1024 <= int(args[1]) <= 65535):
        raise SystemExit('Invalid local API port')
    # procd sends SIGTERM. Let CLI serve close its job runner and database
    # through the same finally block as a foreground Ctrl+C.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    return ['serve', '--host', '127.0.0.1', '--port', args[1], '--data', str(home / 'data')]


def main():
    sys.dont_write_bytecode = True
    os.umask(0o077)
    lib = Path(__file__).resolve().parents[1] / 'lib' / 'proxy-workbench'
    sys.path.insert(0, str(lib))
    try:
        import json
        requirements = json.loads((lib / 'runtime.json').read_text('utf-8'))
        version = f'{sys.version_info.major}.{sys.version_info.minor}'
        if version != requirements['python']:
            raise SystemExit('OpenWrt package requires Python ' + requirements['python'])
        check_crypto(requirements['cryptography'])
        import socksio, sqlite3, ssl, tzdata
        args = sys.argv[1:] or ['--help']
        if args[0] == '--openwrt-service':
            args = service_args(args)
        # Keep the CLI and its per-user layout reports on the same data root.
        data = os.environ.get('PROXY_WORKBENCH_DATA') or str(Path.home() / '.local/share/proxy-workbench/data')
        for index, arg in enumerate(args):
            if arg == '--':
                break
            if arg == '--data' and index + 1 < len(args):
                data = args[index + 1]
            elif arg.startswith('--data='):
                data = arg.partition('=')[2]
        os.environ['PROXY_WORKBENCH_DATA'] = data
        from proxy_workbench import __main__ as app
        if app.resolve(args)[0] != 'cli':
            raise SystemExit('OpenWrt is CLI-only. Run proxy-workbench --help.')
    except ImportError as exc:
        raise SystemExit('OpenWrt runtime module missing or incompatible: ' + str(exc.name)) from None
    return app.main(args)


if __name__ == '__main__':
    raise SystemExit(main())
