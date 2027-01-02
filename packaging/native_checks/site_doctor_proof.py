"""Proof script for package `sites` (4.8.0): real Mihomo core family routing & packaged CLI binary checks.

Run by coordinator on Linux, Windows, and macOS GitHub runners (never against the owner's live network).
Modes:
  core   -- Start the pinned local Mihomo binary against loopback fake HTTPS servers and verify that
            four names of one site (`shop.example`, `www.shop.example`, `api.shop.example`, `cdn.shop.example`)
            share one path while hosting tenants (`alice.github.io`, `bob.github.io`) stay separate.
  binary -- Verify `proxy-workbench unblock retry|slow|media|pin|calls` runs from a packaged binary
            (Windows `proxy-workbench-cli.exe`, macOS `Proxy Workbench`, Linux AppImage).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def check_binary(binary: Path) -> int:
    if not binary.is_file():
        print(f'ERROR: binary not found: {binary}', file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        for cmd in ('retry', 'slow', 'media', 'pin', 'calls'):
            proc = subprocess.run(
                [str(binary), 'unblock', cmd, '--help'],
                capture_output=True, text=True, timeout=30,
            )
            if proc.returncode != 0:
                print(f'FAIL: {cmd} --help exited {proc.returncode}: {proc.stderr}', file=sys.stderr)
                return 1
        proc = subprocess.run(
            [str(binary), 'unblock', 'pin', 'list', '--json', '--data', tmp],
            capture_output=True, text=True, timeout=30,
        )
        if proc.returncode != 0:
            print(f'FAIL: pin list exited {proc.returncode}: {proc.stderr}', file=sys.stderr)
            return 1
        data = json.loads(proc.stdout.strip().splitlines()[-1])
        if data.get('ok') is not True or 'items' not in data:
            print(f'FAIL: unexpected pin list output: {data}', file=sys.stderr)
            return 1
    print(json.dumps(dict(ok=True, mode='binary', binary=str(binary))))
    return 0


def _resolve_core(core_path: Path | None, core_data: Path | None) -> Path | None:
    if core_path is not None:
        return core_path
    if core_data is None:
        return None
    from proxy_workbench.vpn import distribution
    found = Path(distribution.resolve_pinned(core_data)[0])
    return found if found.is_file() else None


def _run_live_core(resolved_core: Path, config: dict, four: tuple[str, ...], bob: str) -> None:
    """Launch the pinned Mihomo core against loopback fake servers and verify family routing."""
    import subprocess as sp
    from tests.unblock.nodes import test_unblock_profile as model

    with tempfile.TemporaryDirectory() as tmp:
        tunnel = model.Socks('tunnel')
        origin = model.Server('origin')
        names = model.Names()
        live = model.Live()
        live.setUp()
        try:
            for item in (tunnel, origin, names):
                live.add(item)
            mixed = live.free_port()
            live_cfg = model.build(
                [tunnel.node()],
                model.Options(first_login='first-0123456789', first_direct=(*four, 'alice.github.io')),
                mixed_port=mixed,
            )
            live_cfg['tun'] = {'enable': False}
            live_cfg['dns']['listen'] = f'127.0.0.1:{live.free_port()}'
            live_cfg['dns']['default-nameserver'] = [names.url]
            live_cfg['dns']['nameserver'] = [names.url]
            live_cfg['dns']['proxy-server-nameserver'] = [names.url]
            live_cfg['rules'] = [r for r in live_cfg['rules'] if not r.startswith('IN-USER,')]
            live.port = mixed
            cfg_path = Path(tmp) / 'config.yaml'
            cfg_path.write_text(model.encode(live_cfg).decode('utf-8'), encoding='utf-8')
            check_proc = sp.run(
                [str(resolved_core), '-t', '-d', tmp, '-f', str(cfg_path)],
                capture_output=True, text=True, timeout=30,
            )
            if check_proc.returncode != 0:
                raise RuntimeError(f'mihomo config check failed: {check_proc.stdout}\n{check_proc.stderr}')
            live.launch(str(resolved_core), '-d', tmp, '-f', str(cfg_path))
            live.ready()
            for host in (*four, 'alice.github.io'):
                got = live.get(host, origin.port)
                if got != 'origin ':
                    raise RuntimeError(f'{host} went {got!r}, expected DIRECT (origin)')
            got_bob = live.get(bob, origin.port)
            if got_bob != f'tunnel {bob}':
                raise RuntimeError(f'{bob} went {got_bob!r}, expected tunnel')
        finally:
            live.tearDown()


def check_core(core_path: Path | None, core_data: Path | None = None) -> int:
    from proxy_workbench.unblock.nodes import profile
    from proxy_workbench.unblock.service.one_site import first_way
    from tests.unblock.nodes import test_unblock_profile as model

    four = ('shop.example', 'www.shop.example', 'api.shop.example', 'cdn.shop.example')
    alice, bob = 'alice.github.io', 'bob.github.io'
    assert len({first_way.family(name) for name in four}) == 1
    assert first_way.family(alice) != first_way.family(bob)

    config = model.make(
        [model.reality()],
        profile.Options(first_login='first-0123456789', first_direct=(*four, alice)),
    )
    direct_set = set(config['rule-providers']['first-sites']['payload'])
    if direct_set != {*four, alice}:
        print(f'FAIL: unexpected first-sites payload: {direct_set}', file=sys.stderr)
        return 1
    # Verify bob.github.io stays on the Open proxy path.
    rules = [r for r in config['rules'] if not r.startswith('IN-USER,')]
    if model.send({**config, 'rules': rules}, bob) != 'Open':
        print('FAIL: bob.github.io did not stay on Open', file=sys.stderr)
        return 1
    for host in four:
        if model.send({**config, 'rules': rules}, host) != 'DIRECT':
            print(f'FAIL: {host} did not go DIRECT', file=sys.stderr)
            return 1
    resolved_core = _resolve_core(core_path, core_data)
    if core_path is not None or core_data is not None:
        if resolved_core is None or not resolved_core.is_file():
            print(f'ERROR: core binary not found (mihomo={core_path}, core_data={core_data})', file=sys.stderr)
            return 2
        try:
            _run_live_core(resolved_core, config, four, bob)
        except Exception as exc:
            print(f'FAIL: live core proof failed: {exc}', file=sys.stderr)
            return 1
    print(json.dumps(dict(ok=True, mode='core', four=list(four), alice=alice, bob=bob, mihomo_tested=resolved_core is not None)))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode', required=True)
    p_bin = sub.add_parser('binary')
    p_bin.add_argument('path', type=Path)
    p_core = sub.add_parser('core')
    p_core.add_argument('--mihomo', type=Path, default=None)
    p_core.add_argument('--core-data', type=Path, default=None)
    args = parser.parse_args(argv)
    if args.mode == 'binary':
        return check_binary(args.path)
    return check_core(args.mihomo, args.core_data)


if __name__ == '__main__':
    raise SystemExit(main())
