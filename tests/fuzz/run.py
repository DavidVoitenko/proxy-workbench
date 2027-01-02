"""A long run: every reader for so many minutes, on every processor."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import multiprocessing
import os
from pathlib import Path
import time

from .engine import fuzz

# Linux would copy the process with the event loop of the readers in it. Then one worker takes the wake-up of another,
# and that one waits for ever.
WORKERS = multiprocessing.get_context('spawn')


def one(name, seconds, seed):
    from tests.support.offline_guard import offline_network
    from .targets import TARGETS
    target = next(item for item in TARGETS if item.name == name)
    with offline_network() as attempts:
        found, tried = fuzz(target, seconds, seed)
    if attempts:
        raise RuntimeError(f'{name}: a reader wanted to open a connection')
    return name, found, tried


def main(argv=None):
    from .targets import TARGETS
    names = [target.name for target in TARGETS]
    parser = argparse.ArgumentParser(prog='python -m tests.fuzz', description=__doc__)
    parser.add_argument('--minutes', type=float, default=10, help='for all readers together (default 10)')
    parser.add_argument('--seed', type=int, default=int(time.time() // 86400), help='another number tries other inputs (default: the day)')
    parser.add_argument('--only', choices=names, nargs='+', default=names)
    parser.add_argument('--jobs', type=int, default=os.cpu_count() or 1)
    parser.add_argument('--out', type=Path, help='a folder for the inputs that were found')
    args = parser.parse_args(argv)
    seconds, bad = args.minutes * 60 * args.jobs / max(len(args.only), args.jobs), 0
    print(f'seed {args.seed}, {seconds:.0f} seconds for each of {len(args.only)} readers', flush=True)
    with ProcessPoolExecutor(args.jobs, WORKERS) as pool:
        for name, found, tried in pool.map(one, args.only, [seconds] * len(args.only), [args.seed] * len(args.only)):
            print(f'{name:20} {tried:9,} inputs, {len(found) or "no"} findings', flush=True)
            for index, finding in enumerate(found):
                bad += 1
                print(finding, finding.trace, sep='\n', flush=True)
                if args.out:
                    args.out.mkdir(parents=True, exist_ok=True)
                    data = finding.data if isinstance(finding.data, bytes) else finding.data.encode('utf-8', 'surrogatepass')
                    (args.out / f'{name}-{index}.bin').write_bytes(data)
                    (args.out / f'{name}-{index}.json').write_text(json.dumps(dict(
                        reader=name, what=finding.what, place=finding.place, seed=args.seed), indent=1) + '\n', encoding='utf-8')
    return int(bool(bad))
