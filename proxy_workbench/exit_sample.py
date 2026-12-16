"""Measure exit repetition or a sticky session through one local port and an owned HTTPS echo."""
from __future__ import annotations

import ipaddress
import json
import sys
import time

from . import browser_check, exit_audit, geoip, region_qa, region_run
from .provider_audit import Invalid, _Parser, _require

INTERVAL = 20
MAX_SAMPLES = 181
TIMEOUT = 10


def _parser():
    parser = _Parser(prog='proxy-workbench exit-sample', description=__doc__, allow_abbrev=False)
    parser.add_argument('--port', required=True, type=int, help='One dedicated local HTTP CONNECT port on 127.0.0.1')
    parser.add_argument('--echo-url', required=True, help='Your HTTPS endpoint returning the caller IP')
    parser.add_argument('--confirm-owner', help='Exact echo hostname. Omit for an offline preview.')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--samples', type=int, help='Count exits in 1–181 requests at 20-second intervals')
    mode.add_argument('--sticky-seconds', type=int, help='Check one session for 20–3600 seconds, in steps of 20')
    parser.add_argument('--country-db', help='Local DB-IP country CSV or CSV.GZ')
    parser.add_argument('--cafile', help='Local trusted PEM for your echo')
    parser.add_argument('--output', help='New local JSON file instead of stdout')
    parser.add_argument('--share', help='New anonymized support report including the change timeline')
    return parser


def _plan(args):
    _require(1 <= args.port <= 65535, 'invalid_port')
    if args.sticky_seconds is None:
        count = args.samples
    else:
        _require(args.sticky_seconds % INTERVAL == 0 and args.sticky_seconds >= INTERVAL, 'invalid_duration')
        count = 1 + args.sticky_seconds // INTERVAL
    _require(1 <= count <= MAX_SAMPLES, 'invalid_samples')
    _require(args.echo_url.isascii() and '?' not in args.echo_url, 'invalid_echo')
    host, _, _ = region_qa.validate_echo_url(args.echo_url)
    domain = browser_check.normalize_domain(host)
    args.echo_url, _ = browser_check.parse_target_url(args.echo_url, domain)
    if args.confirm_owner is not None:
        browser_check.validate_ownership(domain, args.confirm_owner)
    else:
        _require(args.share is None, 'preview_has_no_share')
    paths = []
    for value in (args.output, args.share):
        if value is not None:
            dest = region_run._validate_output_path(value)
            _require(not any(p.is_symlink() for p in dest.parents), 'invalid_output')
            paths.append(dest.resolve())
    _require(len(set(paths)) == len(paths), 'invalid_output')
    if args.cafile is not None:
        args.cafile = region_run._validate_cafile(args.cafile)
    return dict(mode='sticky' if args.sticky_seconds else 'repetition', requested=count,
                interval_seconds=INTERVAL, duration_seconds=(count - 1) * INTERVAL,
                country_lookup=args.country_db is not None)


def _observe(args, database):
    status, body = region_qa.https_echo(args.port, args.echo_url, TIMEOUT, cafile=args.cafile)
    if status != 200:
        raise region_qa.EchoFailure(f'http_{status}')
    address = ipaddress.ip_address(region_qa.parse_echo(body))
    if address.version == 6:
        if address.scope_id is not None:
            raise region_qa.EchoFailure('echo_body_invalid')
        address = address.ipv4_mapped or address
    if not address.is_global or address.is_multicast:
        raise region_qa.EchoFailure('echo_ip_not_public')
    return address, database.lookup(str(address)) if database is not None else None


def _measure(args, plan, database, *, sleep, monotonic, now):
    # The wall clock labels the run. Only elapsed monotonic time sets deadlines.
    start, zero = int(now()), monotonic()
    terms = dict(schema='exit-terms/1', max_gap_seconds=INTERVAL + 1)
    if args.sticky_seconds:
        terms.update(sticky_seconds=args.sticky_seconds, sessions=[dict(session='one', start=start)])
    observations, changes, tokens, previous = [], [], {}, {}
    stop = None
    for i in range(plan['requested']):
        deadline = zero + i * INTERVAL
        if i:
            wait = deadline - monotonic()
            if wait > 0:
                sleep(wait)
        actual = monotonic()
        # A suspended laptop or a late response must not trigger catch-up traffic.
        if not deadline <= actual < deadline + 1:
            stop = 'missed_interval'
            break
        at = start + int(actual - zero)
        row = dict(at=at)
        if args.sticky_seconds:
            row['session'] = 'one'
        observations.append(row)
        try:
            address, country = _observe(args, database)
        except region_qa.EchoFailure as exc:
            stop = exc.reason
            break
        family = f'ipv{address.version}'
        token = tokens.setdefault(address, len(tokens) + 1)
        row.update(exit_id=str(token), family=family)
        if country:
            row['country'] = country
        if family in previous:
            before, old = previous[family]
            if token != old:
                changes.append(dict(family=family, from_at=before, to_at=at,
                                    from_exit=old, to_exit=token))
        previous[family] = at, token

    end = start + int(monotonic() - zero)
    report = exit_audit.build(dict(schema='exit-log/1', observations=observations), terms, since=start, now=end)
    report['limits'][0] = 'one_local_port_and_owner_echo'
    report['sample'] = dict(plan, attempted=len(observations), stop_code=stop, changes=changes)
    if database is not None:
        report['sample']['attribution'] = geoip.ATTRIBUTION
    return report


def main(argv=None, *, sleep=time.sleep, monotonic=time.monotonic, now=time.time):
    try:
        args = _parser().parse_args(argv)
        plan = _plan(args)
        database = region_run.load_country_db(args.country_db) if args.country_db is not None else None
        result = 0
        if args.confirm_owner is None:
            doc = dict(schema='exit-sample-preview/1', **plan)
        else:
            doc = _measure(args, plan, database, sleep=sleep, monotonic=monotonic, now=now)
            if doc['sample']['stop_code'] or (args.sticky_seconds and not doc['verdicts']['held']):
                result = 1
        payload = exit_audit._dump(doc)
        if args.output is not None:
            region_run._save(args.output, payload)
        else:
            sys.stdout.write(payload)
        if args.share is not None:
            shared = exit_audit.share(doc)
            shared['sample'] = doc['sample']
            region_run._save(args.share, exit_audit._dump(shared))
        return result
    except KeyboardInterrupt:
        return 130
    except Invalid as exc:
        code = str(exc)
    except (region_run.RegionRunError, browser_check.BrowserCheckError, region_qa.RegionQAError) as exc:
        code = exc.code
    except (OSError, ValueError, RecursionError, OverflowError):
        code = 'sample_failed'
    print(json.dumps({'error': code}), file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
