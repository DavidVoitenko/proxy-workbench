"""Check independent copies nightly or prepare a local Desktop mirror plan offline."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import re
import sys

_HERE = Path(__file__).resolve()
for _entry in (str(_HERE.parents[1]), str(_HERE.parent)):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)
from public_stats import get_bytes
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.delivery.catalog import mirrors
from proxy_workbench.unblock.nodes import opens, public_nodes, signed_list
from proxy_workbench.vpn.exits import VpnError
from sign_update import Refusal, write_new


async def check_root(root, *, keys=signed_list.KEYS, version=None, pin=None):
    base = root + public_nodes.BACKUP_PATH
    manifest = await get_bytes(base + 'manifest.txt', limit=opens.MANIFEST_MAX_BYTES)
    signature = await get_bytes(base + 'manifest.sig', limit=opens.SIG_MAX_BYTES)
    if not manifest or not signature:
        return False
    for name, limit in (('fresh.txt', public_nodes.MAX_BYTES), ('opens.json', opens.MAX_BYTES),
                        ('report.json', 1_000_000)):
        raw = await get_bytes(base + name, limit=limit)
        if not raw or not opens.verify_manifest_file(name, raw, manifest, signature, keys=keys):
            return False
        if name == 'fresh.txt':
            body = signed_list.proved(name, raw, keys)
            if not body or not signed_list.whole(raw, body) or b'://' not in body:
                return False
        if name == 'opens.json' and not opens.is_fresh(opens.parse_opens(raw)):
            return False
    if version:
        url = f'{root}/proxy-workbench/desktop/v{version}/updates.json'
        raw = await get_bytes(url, limit=check.MAX_MANIFEST)
        return bool(raw) and hashlib.sha256(raw).hexdigest() == pin
    return True


async def nightly(roots, version, pin):
    if not roots:
        print('No backup configured.')
        return 0
    failed = False
    for number, root in enumerate(mirrors.sources(roots), 1):
        try:
            ok = await check_root(root, version=version, pin=pin)
        except (ValueError, RecursionError):
            ok = False
        print(f"Backup {number}: {'ok' if ok else 'failed'}")
        failed |= not ok
    return int(failed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--nightly', action='store_true')
    mode.add_argument('--plan', type=Path, help='new update-mirrors.json for Desktop')
    parser.add_argument('--version')
    parser.add_argument('--sha256', help='independently trusted SHA-256 of updates.json')
    args = parser.parse_args(argv)
    try:
        roots = public_nodes.backup_roots()
        if args.plan or args.version or args.sha256:
            if not check.VERSION.fullmatch(args.version or '') or not re.fullmatch('[0-9a-f]{64}', args.sha256 or ''):
                parser.error('A release version and catalog digest are required.')
        if args.nightly:
            return asyncio.run(nightly(roots, args.version, args.sha256))
        # Desktop verifies the pin, all signatures and installer digest before staging.
        plan = dict(version=args.version, catalog_sha256=args.sha256, mirrors=mirrors.sources(roots))
        write_new(args.plan, (json.dumps(plan, indent=2) + '\n').encode('ascii'))
        return 0
    except (public_nodes.UnblockError, VpnError, Refusal, check.Refusal, OSError):
        print('Check the backup roots and destination.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
