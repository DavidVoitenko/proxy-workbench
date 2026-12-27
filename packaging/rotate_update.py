"""Issue or check a one-hop Desktop publisher change. Never overwrite an installed pin."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

from cryptography.exceptions import InvalidSignature

_HERE = Path(__file__).resolve()
for _entry in (str(_HERE.parents[1]), str(_HERE.parent)):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

import sign_update as signer
from build_asset_wheel import read_publisher
from proxy_workbench.delivery import publisher_transition as transition, update_preflight as check
from proxy_workbench.desktop.host import UpdateError


def message(current, successor, *, version='', days=7):
    if (type(current) is not bytes or len(current) != 32
            or type(successor) is not bytes or len(successor) != 32
            or type(days) is not int or not 1 <= days <= 90
            or type(version) is not str or version and not check.VERSION.fullmatch(version)):
        raise ValueError('bad publisher change')
    now = int(time.time())
    fields = dict(format=transition.FORMAT, predecessor=current.hex(), successor=successor.hex(),
                  version=version, issued_at=now, expires_at=now + days * transition.DAY)
    return fields, transition.message(fields)


def issue(current, successor, seed, *, version='', days=7):
    fields, data = message(current, successor, version=version, days=days)
    key = signer.signing_key(seed, current.hex())
    return dict(fields, signature=key.sign(data).hex())


def verify(current, document, catalog):
    version = catalog.get('version') if isinstance(catalog, dict) else None
    if isinstance(document, dict) and document.get('version') == '':
        version = ''  # A detached export, never accepted as an embedded authorization.
    successor = transition.verify(document, current, version)
    if isinstance(catalog, dict) and 'transition' in catalog and catalog['transition'] != document:
        raise ValueError('different transition')
    # Require proof of possession before exporting a pin. A provisioned build still enforces its own key.
    check._verify_catalog(catalog, successor.hex(), require_newer=True)
    return successor


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--current', type=Path, required=True)
    parser.add_argument('--current-sha256', required=True, help='independent fingerprint of the current public key')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--issue', type=Path, help='successor .pub file to certify')
    mode.add_argument('--verify', type=Path, help='signed transition JSON')
    parser.add_argument('--new-sha256')
    parser.add_argument('--version', help='authorize this exact X.Y.Z for inclusion in the signed catalog')
    parser.add_argument('--valid-days', type=int, help='1 to 90 days, default 7')
    parser.add_argument('--key-stdin', action='store_true')
    parser.add_argument('--catalog', type=Path, help='release catalog signed by the successor')
    parser.add_argument('--output', type=Path, required=True)
    args, extra = parser.parse_known_args(argv)
    if extra:
        parser.error('Unrecognized arguments.')
    if args.issue and (not args.new_sha256 or args.catalog or args.output.suffix != '.json'):
        parser.error('Issuing requires --new-sha256 and a new JSON destination.')
    if args.verify and (not args.catalog or args.key_stdin or args.new_sha256 or args.version is not None
                        or args.valid_days is not None or args.output.suffix != '.pub'):
        parser.error('Verification requires --catalog and a new .pub destination.')
    try:
        signer._check_destination(args.output)
        current = read_publisher(args.current, args.current_sha256)
        if args.issue:
            successor = read_publisher(args.issue, args.new_sha256)
            doc = issue(current, successor, signer.read_private_key(args.key_stdin), version=args.version or '',
                        days=7 if args.valid_days is None else args.valid_days)
            signer.write_new(args.output, (json.dumps(doc, indent=2) + '\n').encode('ascii'))
        else:
            _, doc = check._read_pointer(args.verify)
            _, catalog = check._read_pointer(args.catalog)
            successor = verify(current, doc, catalog)
            signer.write_new(args.output, (successor.hex() + '\n').encode('ascii'))
        print('Successor SHA-256:', hashlib.sha256(successor).hexdigest())
        return 0
    except (signer.Refusal, check.Refusal, UpdateError, InvalidSignature, OSError, ValueError, RecursionError):
        print('Publisher change refused.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
