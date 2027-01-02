"""Measure startup time before vs after deterministic bytecode compilation and check reproducibility."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'packaging'))
try:
    import build_linux_portable as builder
finally:
    sys.path.pop(0)


def _measure(cmd: list[str], env: dict[str, str], runs: int) -> dict:
    # One warmup run avoids cold-page-cache skew between the first and second variants.
    subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True, timeout=60)
    times_ms = []
    for _ in range(runs):
        start = time.perf_counter()
        subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True, timeout=60)
        times_ms.append((time.perf_counter() - start) * 1000.0)
    return {
        'runs': runs,
        'median_ms': round(statistics.median(times_ms), 2),
        'min_ms': round(min(times_ms), 2),
        'max_ms': round(max(times_ms), 2),
    }


def _speedup(before: dict, after: dict) -> float:
    return round((before['median_ms'] - after['median_ms']) / before['median_ms'] * 100.0, 1) if before['median_ms'] > 0 else 0.0


def bench_portable(runs: int = 5) -> dict:
    with tempfile.TemporaryDirectory(prefix='pwb-bench-') as work:
        base = Path(work).resolve()
        home = base / 'home'
        home.mkdir()
        plain = base / 'plain'
        compiled_a = base / 'compiled-a'
        compiled_b = base / 'compiled-b'

        r_plain = builder.build(plain, compile_pyc=False)
        r_a = builder.build(compiled_a, compile_pyc=True)
        time.sleep(1.1)
        r_b = builder.build(compiled_b, compile_pyc=True)

        reproducible = r_a['manifest_sha256'] == r_b['manifest_sha256']
        env = dict(os.environ, HOME=str(home), PYTHONDONTWRITEBYTECODE='1')
        before = _measure([sys.executable, str(plain / 'packaging/linux_portable.py'), '--version'], env, runs)
        after = _measure([sys.executable, str(compiled_a / 'packaging/linux_portable.py'), '--version'], env, runs)
        import_before = _measure(
            [sys.executable, '-B', '-P', '-s', '-c', 'import proxy_workbench.web.app'],
            dict(env, PYTHONPATH=str(plain)), runs,
        )
        import_after = _measure(
            [sys.executable, '-B', '-P', '-s', '-c', 'import proxy_workbench.web.app'],
            dict(env, PYTHONPATH=str(compiled_a)), runs,
        )
        return {
            'kind': 'portable',
            'plain_manifest_sha256': r_plain['manifest_sha256'],
            'compiled_manifest_sha256': r_a['manifest_sha256'],
            'reproducible': reproducible,
            'before_ms': before,
            'after_ms': after,
            'speedup_pct': _speedup(before, after),
            'import_before_ms': import_before,
            'import_after_ms': import_after,
            'import_speedup_pct': _speedup(import_before, import_after),
        }


def bench_docker(image: str, runs: int = 5, before_image: str | None = None) -> dict:
    env = dict(os.environ)
    def run_stats(img: str) -> dict:
        base_cmd = ['docker', 'run', '--rm', '--pull=never', '--network=none']
        return {
            'version_ms': _measure([*base_cmd, img, '--version'], env, runs),
            'import_ms': _measure(
                [*base_cmd, '--entrypoint', 'python', img, '-c', 'import proxy_workbench.web.app'],
                env, runs,
            ),
        }
    after = run_stats(image)
    report = {'kind': 'docker', 'image': image, 'after': after}
    if before_image:
        before = run_stats(before_image)
        report['before_image'] = before_image
        report['before'] = before
        report['version_speedup_pct'] = _speedup(before['version_ms'], after['version_ms'])
        report['import_speedup_pct'] = _speedup(before['import_ms'], after['import_ms'])
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs', type=int, default=5)
    parser.add_argument('--before-docker-image', help='optional uncompiled Docker image to compare against')
    parser.add_argument('--docker-image', help='optional compiled Docker image to benchmark')
    args = parser.parse_args(argv)
    report = {'portable': bench_portable(args.runs)}
    if args.docker_image:
        report['docker'] = bench_docker(args.docker_image, args.runs, before_image=args.before_docker_image)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report['portable']['reproducible'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
