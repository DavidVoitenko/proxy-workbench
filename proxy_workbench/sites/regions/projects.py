"""Playwright Test projects for regional QA of your own site, from verified group ports only.

An explicit command checks the ports of a :mod:`proxy_workbench.sites.regions.qa` profile
with the existing :class:`~proxy_workbench.sites.regions.qa.RegionVerifier` and writes a
small JSON artifact.  ``examples/regional-qa.cjs`` turns that artifact into the
``projects`` array of a ``playwright.config``.

The artifact holds only the name, the expected country and the ``127.0.0.1`` port
of each *verified* group port, plus the name, country and reason code of every
skipped one.  It never contains a URL (echo, proxy or attribution), exit
addresses, credentials or a host: the adapter always connects to ``127.0.0.1``.
The DB-IP attribution is printed by the command instead.

    python -m proxy_workbench.regional_projects \\
        --profile qa-ports.json --echo https://echo.your-site.example/ip \\
        --geoip "<data folder>/geoip/dbip-country-lite.csv.gz" \\
        --data "<data folder>" --out regional-projects.json --strict

Exit status: 0 when at least one port is verified (and, with ``--strict``, none
is skipped); 1 otherwise; 2 for invalid arguments.  The artifact is written in
every non-argument case, so a failed run replaces an older, still fresh file
instead of leaving it behind.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from proxy_workbench.proxies.checks.geography import geoip
from . import qa as region_qa

SCHEMA = 1
KIND = 'proxy-workbench/regional-projects'
DEFAULT_MAX_AGE = 3600
MIN_MAX_AGE = 60
MAX_MAX_AGE = 24 * 3600


def build(results, *, strict=False, max_age=DEFAULT_MAX_AGE, error=None, now=None):
    """The artifact for ``RegionVerifier.run()`` results.

    A verified result becomes a project only through :func:`region_qa.endpoint`,
    which refuses anything that is not verified.  Every other result is listed
    under ``skipped`` with its reason.
    """
    if type(max_age) is not int or not MIN_MAX_AGE <= max_age <= MAX_MAX_AGE:
        raise region_qa.RegionQAError('invalid_max_age', f'max age must be {MIN_MAX_AGE}..{MAX_MAX_AGE} seconds')
    projects, skipped = [], []
    for result in results:
        if not isinstance(result, region_qa.RegionResult):
            raise TypeError('expected RegionResult values from RegionVerifier.run()')
        if result.verified:
            point = region_qa.endpoint(result)
            if point.proxy_url != f'http://{region_qa.HOST}:{point.port}':
                raise region_qa.RegionQAError('host_not_loopback', point.name)
            projects.append(dict(name=point.name, country=point.country, port=point.port))
        else:
            entry = result.entry
            skipped.append(dict(name=entry.name, country=entry.country, reason=result.reason))
    return dict(schema=SCHEMA, kind=KIND, generated_at=int(time.time() if now is None else now),
                max_age_seconds=max_age, strict=bool(strict), error=error,
                projects=projects, skipped=skipped)


def passed(doc):
    """True when CI may run the regional projects."""
    if doc['error'] or not doc['projects']:
        return False
    return not (doc['strict'] and doc['skipped'])


def summary_lines(doc):
    lines = [f"regional projects: {len(doc['projects'])} ready, {len(doc['skipped'])} skipped"]
    if doc['error']:
        lines.append(f"  error: {doc['error']}")
    for row in doc['projects']:
        lines.append(f"  ready {row['name']} {row['country']} 127.0.0.1:{row['port']}")
    for row in doc['skipped']:
        lines.append(f"  skip  {row['name']} {row['country']}: {row['reason']}")
    if not doc['error'] and not doc['projects']:
        lines.append('  FAILED: no verified port, nothing to test')
    elif doc['strict'] and doc['skipped']:
        lines.append('  FAILED: --strict and some ports were not verified')
    return lines


def write(path, doc):
    """Atomic write next to ``path``. A symlinked destination is refused."""
    path = Path(path)
    if path.is_symlink():
        raise region_qa.RegionQAError('output_symlink', str(path))
    handle, temporary = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            json.dump(doc, stream, indent=2, sort_keys=True)
            stream.write('\n')
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def run(args, *, now=None, verifier=region_qa.RegionVerifier):
    """Verify, build and write. Returns the artifact. ``verifier`` is injectable for tests."""
    try:
        entries = region_qa.load_profile(Path(args.profile).expanduser())
        database = geoip.CountryDB.load_optional(Path(args.geoip).expanduser())
        groups = region_qa.configured_groups(Path(args.data).expanduser()) if args.data else None
        results = verifier(entries, echo_url=args.echo, country_db=database, groups=groups,
                           samples=args.samples, timeout=args.timeout, cafile=args.cafile).run()
        doc = build(results, strict=args.strict, max_age=args.max_age, now=now)
    except region_qa.RegionQAError as failure:
        doc = build((), strict=args.strict, max_age=args.max_age, error=failure.code, now=now)
    except Exception:
        # An unexpected failure still invalidates an older artifact, then surfaces.
        write(args.out, build((), strict=args.strict, max_age=args.max_age, error='verification_failed', now=now))
        raise
    write(args.out, doc)
    return doc


def parser():
    command = argparse.ArgumentParser(
        prog='python -m proxy_workbench.regional_projects',
        description='Write Playwright Test regional projects for verified 127.0.0.1 group ports only.')
    command.add_argument('--profile', required=True, help='JSON profile of your 127.0.0.1 group ports')
    command.add_argument('--echo', required=True, help='your own HTTPS echo URL returning the client IP')
    command.add_argument('--geoip', required=True, help='local DB-IP country CSV(.gz) file')
    command.add_argument('--data', default=None, help='Proxy Workbench data folder; ports must match group-ports.json')
    command.add_argument('--samples', type=int, default=1, help='echo samples per port, 1..10')
    command.add_argument('--timeout', type=float, default=10.0, help='seconds per request')
    command.add_argument('--cafile', default=None, help='CA file for a private echo certificate')
    command.add_argument('--max-age', type=int, default=DEFAULT_MAX_AGE,
                         help=f'seconds the artifact stays valid, {MIN_MAX_AGE}..{MAX_MAX_AGE}')
    command.add_argument('--strict', action='store_true', help='fail when any port is not verified')
    command.add_argument('--out', required=True, help='artifact path, e.g. regional-projects.json')
    return command


def main(argv=None, *, now=None, verifier=region_qa.RegionVerifier, stdout=None):
    command = parser()
    args = command.parse_args(argv)
    if not MIN_MAX_AGE <= args.max_age <= MAX_MAX_AGE:
        command.error(f'--max-age must be {MIN_MAX_AGE}..{MAX_MAX_AGE}')
    out = Path(args.out)
    if out.is_symlink() or out.is_dir() or not out.parent.is_dir():
        command.error('--out must be a regular file path in an existing folder')
    doc = run(args, now=now, verifier=verifier)
    stream = stdout or sys.stdout
    for line in summary_lines(doc):
        print(line, file=stream)
    print(geoip.ATTRIBUTION, file=stream)
    return 0 if passed(doc) else 1


if __name__ == '__main__':
    sys.exit(main())
