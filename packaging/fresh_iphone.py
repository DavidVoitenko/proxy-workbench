"""Build auto-switching iPhone profiles (iphone.json, iphone.yaml, per-country) inside a `servers` folder.

    python packaging/fresh_iphone.py --dir DIR

Reads `reliable.txt`, `fresh.txt` and `servers/<CC>.txt` in DIR with no network calls
and writes compact, size-bounded sing-box and Clash/Mihomo profiles.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock.sharing import iphone_profiles  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--dir', type=Path, required=True, help='servers branch snapshot directory')
    parser.add_argument('--all-limit', type=int, default=iphone_profiles.ALL_TARGET,
                        help='max servers in iphone.json and iphone.yaml')
    parser.add_argument('--country-limit', type=int, default=iphone_profiles.COUNTRY_TARGET,
                        help='max servers in each servers/<CC>.json and servers/<CC>.yaml')
    parser.add_argument('--max-file-bytes', type=int, default=iphone_profiles.MAX_PROFILE_BYTES,
                        help='max bytes per profile file')
    parser.add_argument('--max-total-bytes', type=int, default=iphone_profiles.MAX_PROFILES_TOTAL_BYTES,
                        help='max bytes across all generated profile files')
    args = parser.parse_args(argv)

    if not args.dir.is_dir():
        print('Target directory does not exist.', file=sys.stderr)
        return 1
    info = iphone_profiles.build_branch_profiles(
        args.dir,
        all_limit=args.all_limit,
        country_limit=args.country_limit,
        max_file_bytes=args.max_file_bytes,
        max_total_bytes=args.max_total_bytes,
    )
    print(
        f"sing_box={info['sing_box']} clash={info['clash']} "
        f"countries={len(info['countries'])} bytes={info['total_bytes']}"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
