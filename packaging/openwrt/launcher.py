#!/usr/bin/python3 -I
"""Manual CLI entry point. Empty arguments show help and never start the desktop."""
import os
from pathlib import Path
import sys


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
        import cryptography
        if cryptography.__version__ != requirements['cryptography']:
            raise SystemExit('OpenWrt package requires python3-cryptography ' + requirements['cryptography'])
        # Check the native module as well as its Python version metadata.
        from cryptography.hazmat.primitives import hashes
        hashes.Hash(hashes.SHA256()).finalize()
        import socksio, sqlite3, ssl, tzdata
        from proxy_workbench import __main__ as app
        args = sys.argv[1:] or ['--help']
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
        if app.resolve(args)[0] != 'cli':
            raise SystemExit('OpenWrt is CLI-only. Run proxy-workbench --help.')
    except ImportError as exc:
        raise SystemExit('OpenWrt runtime module missing or incompatible: ' + str(exc.name)) from None
    return app.main(args)


if __name__ == '__main__':
    raise SystemExit(main())
