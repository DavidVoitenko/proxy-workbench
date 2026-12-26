"""Recheck a short sample of the signed servers branch between full renewals.

    python packaging/keep_fresh.py --prev-dir SNAPSHOT --engine ENGINE --out-dir UPDATES
    python packaging/keep_fresh.py --prev-dir SNAPSHOT --engine ENGINE --dry-run

Only the updates go into the empty output directory. Sign them with fresh_sign.py
sign --dir UPDATES --base-dir SNAPSHOT. The input snapshot is always read-only.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fresh_servers as servers  # noqa: E402
import fresh_sign  # noqa: E402
from proxy_workbench.unblock.connection.pins import dial_hosts  # noqa: E402
from proxy_workbench.unblock.nodes import opens, signed_list  # noqa: E402
from proxy_workbench.unblock.sharing import iphone_profiles as profiles  # noqa: E402

life = servers.fresh_life
quality = servers.fresh_quality
SAMPLE = 300
MIN_ALIVE = 20
PASS_SECONDS = 90
WAIT_SECONDS = 60


def check_snapshot(directory: Path) -> dict[str, int]:
    """Validate before probing and measure the same files as the full collector."""
    size = count = 0
    sizes = {}
    limits = {'manifest.txt': opens.MANIFEST_MAX_BYTES, 'manifest.sig': opens.SIG_MAX_BYTES}
    for folder in (directory, directory / 'servers', directory / 'proxies'):
        if folder.is_symlink():
            raise ValueError('Unsafe snapshot directory')
        if not folder.exists():
            continue
        for path in folder.iterdir():
            if folder == directory and path.name in ('.git', 'servers', 'proxies'):
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError('Unsafe snapshot file')
            length = path.stat().st_size
            count += 1
            size += length
            if count > 2048 or size > 2 * quality.BRANCH_MAX_BYTES or length > limits.get(path.name, profiles.MAX_INPUT_BYTES):
                raise ValueError('Oversized snapshot')
            name = path.relative_to(directory).as_posix()
            # The full job measures the branch before adding the report and signatures.
            if name in ('report.json', 'manifest.txt', 'manifest.sig'):
                continue
            if name in ('fresh.txt', 'reliable.txt') or (folder == directory / 'servers' and path.suffix == '.txt'):
                with path.open('rb') as stream:
                    head = stream.readline(8192)
                    if head.startswith(b'# signed 1 ') and stream.readline(128) == fresh_sign.RENEW:
                        length -= len(head) + len(fresh_sign.RENEW)
            sizes[name] = length
    if not any(fresh_sign.verify_directory(directory, fresh_sign._load_public_key(key))[0]
               for key in signed_list.KEYS):
        raise ValueError('Unverified snapshot')
    return sizes


def candidates(directory: Path, now: int) -> list[servers.Measured]:
    """Start with reliable.txt, then fill by full-run history, preserving list order on ties."""
    stability = quality.load_stability(directory / 'stability.json', now_ts=now)
    previous = life.load_life(directory / 'life.json', now_ts=now)
    excluded = servers.left_out.load()
    ranked = []
    for name, limit in (('reliable.txt', quality.RELIABLE_MAX), ('fresh.txt', servers.MAX_TOTAL)):
        text = profiles._read_bounded(directory / name)
        nodes = profiles.parse_public_links(text, max_lines=limit)
        kept = servers.left_out.keep_nodes(nodes, excluded)
        clean, _ = quality.filter_suspicious_nodes(kept)
        group = []
        for node in clean:
            if not servers.exportable(node) or not all(map(servers.public_nodes.public_host, dial_hosts(node))):
                continue
            key = life.server_key(node)
            checks, _, hours = life.prospective(previous, key, now)
            passes, attempts = quality.prospective_24h(stability, key, now)
            group.append(servers.Measured(node, '', 0, checks=checks, life_hours=hours,
                                          passes_24h=passes, attempts_24h=attempts))
        ranked.extend(sorted(group, key=lambda row: servers.rank_key(row)[:4]))

    unique = {}
    for row in ranked:
        unique.setdefault(quality.endpoint_id(row.node), row)
        if len(unique) == SAMPLE:
            break
    return list(unique.values())


def recheck(engine, sample, *, runner, sleeper):
    """Use the same two page and exit checks as the full job, without speed downloads."""
    rows, _, _ = servers.run_engine(engine, [row.node for row in sample], budget=PASS_SECONDS,
                                   speed_budget=0, runner=runner)
    if len(rows) < MIN_ALIVE:
        return []
    history = {row.node.key: row for row in sample}
    first = [replace(history[row.node.key], country=row.country, delay=row.delay, exit_ip=row.exit_ip)
             for row in rows]
    confirmed, _ = quality.recheck_survivors(
        first, engine, run_engine_fn=servers.run_engine, wait_seconds=WAIT_SECONDS,
        recheck_budget=PASS_SECONDS, speed_budget=0, batch_size=SAMPLE, runner=runner, sleeper=sleeper,
    )
    verified, _ = quality.dedupe_measured(confirmed, servers.rank_key)
    return verified


def build_updates(verified: list[servers.Measured], sizes: dict[str, int]) -> dict[str, bytes]:
    """Never use unchecked fresh.txt or old country lists as profile fallbacks."""
    reliable = quality.select_reliable(verified, rank_fn=servers.rank_key)
    if not reliable:
        return {}
    root_list = servers.render_links(reliable)
    groups = []

    def offer(files, *, pair=False):
        growth = sum(len(body) - sizes.get(name, 0) for name, body in files.items())
        groups.append((growth, pair, files))

    def build_pair(stem, primary, fallback, limit):
        sb, clash = profiles._try_build_pair(primary, fallback, limit=limit, max_file_bytes=profiles.MAX_PROFILE_BYTES)
        if sb and clash:
            offer({stem + '.json': sb.body, stem + '.yaml': clash.body}, pair=True)

    primary = profiles.parse_public_links(root_list)
    chosen, _ = servers.select_servers(verified)
    fallback = profiles.parse_public_links(servers.render_links(chosen))
    build_pair('iphone', primary, fallback, profiles.ALL_TARGET)
    if not groups:
        return {}
    offer({'reliable.txt': root_list.encode()})
    countries = servers.select_country_files(verified, limit=profiles.COUNTRY_TARGET)
    for code, rows in sorted(countries.items(), key=lambda item: -len(item[1])):
        stem = f'servers/{code}'
        short = quality.select_reliable(rows, rank_fn=servers.rank_key, per_country=profiles.COUNTRY_TARGET)
        text = servers.render_links(short)
        if text:
            offer({stem + '.reliable.txt': text.encode()})
        build_pair(stem, profiles.parse_public_links(text), profiles.parse_public_links(servers.render_links(rows)),
                   profiles.COUNTRY_TARGET)

    # Credit shrinking replacements first. Never trim a full list or split a profile pair.
    remaining = quality.BRANCH_MAX_BYTES - sum(sizes.values())
    profile_room = profiles.MAX_PROFILES_TOTAL_BYTES - sum(
        size for name, size in sizes.items() if name in ('iphone.json', 'iphone.yaml')
        or (name.startswith('servers/') and profiles._COUNTRY_PROFILE_RE.fullmatch(Path(name).name))
    )
    updates = {}
    for growth, pair, files in sorted(groups, key=lambda item: item[0] > 0):
        if growth > 0 and (growth > remaining or (pair and growth > profile_room)):
            continue
        updates.update(files)
        remaining -= growth
        if pair:
            profile_room -= growth
    if remaining < 0 or profile_room < 0 or not {'iphone.json', 'reliable.txt'} <= updates.keys():
        return {}
    return updates


def main(argv=None, *, runner=subprocess.run, sleeper=time.sleep) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--prev-dir', required=True, type=Path)
    parser.add_argument('--engine', required=True, type=Path)
    parser.add_argument('--out-dir', type=Path)
    parser.add_argument('--dry-run', action='store_true', help='probe and build in memory only')
    args = parser.parse_args(argv)
    if not args.dry_run and not args.out_dir:
        parser.error('--out-dir is required unless --dry-run is set')

    try:
        if not args.dry_run and args.out_dir.resolve().is_relative_to(args.prev_dir.resolve()):
            raise ValueError('Write updates outside the base snapshot')
        sizes = check_snapshot(args.prev_dir)
        sample = candidates(args.prev_dir, int(time.time()))
        verified = recheck(args.engine, sample, runner=runner, sleeper=sleeper) if len(sample) >= MIN_ALIVE else []
        print(f'candidates={len(sample)} verified={len(verified)}')
        if len(verified) < MIN_ALIVE:
            print('Too few confirmed servers. Keeping the previous lists.')
            return 2
        updates = build_updates(verified, sizes)
        if not updates:
            print('No usable set of updates fits. Keeping the previous lists.')
            return 2
        print(f'files={len(updates)} bytes={sum(map(len, updates.values()))} dry_run={args.dry_run}')
        if not args.dry_run:
            args.out_dir.mkdir(parents=True, exist_ok=True)
            if args.out_dir.is_symlink() or any(args.out_dir.iterdir()):
                raise ValueError('Expected an empty output directory')
            for name, body in updates.items():
                profiles._atomic_write_bytes(args.out_dir / name, body)
    except (OSError, ValueError, RecursionError, OverflowError, servers.UnblockError, subprocess.SubprocessError) as exc:
        print(f'Recheck failed ({type(exc).__name__}). Keeping the previous lists.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
