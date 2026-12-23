"""Review and explicitly approve one signed private search or one more pass on localhost."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import re
import secrets
import sys
import time

import httpx

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base import branding
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.jobs import store as jobs, watch as watch_jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.proxies.health import pause as target_health_pause
from proxy_workbench.proxies.jobs.watch import WatchError, _digest, _number, _require, _timestamp


_SCHEMA = 'signed-find/1'
_JOB = re.compile(r'job-[0-9a-f]{16}')
_LIMITS = dict(max_items=500, max_seconds=86400, max_requests=1_000_000, max_bytes=1024**3,
               workers=64, rate=100)
_COST = ('requests', 'bytes', 'seconds')


def _parser():
    parser = watch_jobs._Parser(prog='proxy-workbench signed-find', description=__doc__, allow_abbrev=False,
                                epilog='Set PROXY_WORKBENCH_KEY privately. Keep each plan file private.')
    commands = parser.add_subparsers(dest='action', required=True)
    for action, help_text in (
        ('plan', 'preview a new private queue without running checks'),
        ('run', 'approve the reviewed search and its signed limits'),
        ('resume-plan', 'review a paused job and remaining budget'),
        ('resume', 'approve one further pass on the same queue'),
        ('replay', 'resend the exact previously approved request after losing its response'),
    ):
        sub = commands.add_parser(action, help=help_text, description=help_text, allow_abbrev=False)
        sub.add_argument('file', metavar='FILE', help='private local file, new for each preview')
        if action in ('run', 'resume'):
            flag = '--confirm-plan' if action == 'run' else '--confirm-resume'
            sub.add_argument(flag, dest='code', required=True, metavar='CODE', action=watch_jobs._OneService,
                             help='review_code from this preview')
            sub.add_argument('--confirm-region', action='store_true', required=True,
                             help='accept the displayed warning, release and limits')
        if action in ('plan', 'resume-plan'):
            sub.add_argument('--api-port', type=int, default=8765, help='127.0.0.1 only, default 8765')
        if action == 'resume-plan':
            sub.add_argument('--job', required=True, metavar='ID')
        if action != 'plan':
            continue
        sub.add_argument('--collection', required=True, metavar='ID')
        sub.add_argument('--profile', required=True, metavar='ID')
        sub.add_argument('--profile-revision', required=True, type=int)
        sub.add_argument('--region', required=True, metavar='CC', help='installed signed limits, independent of filters')
        sub.add_argument('--region-revision', required=True, type=int)
        sub.add_argument('--countries', metavar='CC,CC', help='optional country filter')
        sub.add_argument('--protocol', choices=proxytool.PROTOCOLS, default='all')
        sub.add_argument('--want', required=True, type=int, help='goal, at most max-items')
        for field, value in dict(max_items=500, max_seconds=60, max_requests=100, max_bytes=8388608,
                                 workers=8, rate=8).items():
            sub.add_argument('--' + field.replace('_', '-'), type=int, default=value,
                             help=f'1 to {_LIMITS[field]}, default {value}')
    return parser


def _identifier(value):
    return (isinstance(value, str) and apiv1.ID_PATTERN.fullmatch(value) and '@' not in value
            and value not in ('.', '..') and not value.startswith(('pwk_', 'pwg_')))


def _selection(args):
    _require(_identifier(args.collection) and _identifier(args.profile)
             and 1 <= args.profile_revision < 2**31 and 1 <= args.region_revision < 2**53
             and re.fullmatch('[a-zA-Z]{2}', args.region) and 1 <= args.want <= args.max_items
             and all(1 <= getattr(args, k) <= cap for k, cap in _LIMITS.items()), 'invalid_arguments')
    body = dict(private_find=True, no_sources=True, collection_id=args.collection, profile_id=args.profile,
                profile_revision=args.profile_revision, protocol=args.protocol, want=args.want,
                workers=args.workers, rate=args.rate,
                budget={k: getattr(args, k) for k in _LIMITS if k.startswith('max_')},
                region=dict(country=args.region.upper(), revision=args.region_revision))
    if args.countries is not None:
        _require(0 < len(args.countries) <= 512 and re.fullmatch('[A-Za-z]{2}(,[A-Za-z]{2})*', args.countries),
                 'invalid_arguments')
        codes = geoip.parse_countries(args.countries)
        _require('ZZ' not in codes, 'invalid_arguments')
        body['countries'] = ','.join(codes)
    return body


def _encode(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(',', ':')).encode('ascii')


async def _post(key, port, path, body, request_id=None):
    _require(type(port) is int and 1 <= port <= 65535, 'invalid_port')
    headers = {'Content-Type': 'application/json'}
    if request_id:
        headers['Idempotency-Key'] = request_id
    async with asyncio.timeout(20), watch_jobs._api_client(port, key, 15) as client:
        async with client.stream('POST', path, content=_encode(body), headers=headers) as reply:
            status = reply.status_code
            _require(not 300 <= status < 400, 'redirect_refused')
            _require(status == (202 if path == 'checks/run' else 200), f'api_http_{status}')
            _require(reply.headers.get('content-type', '').partition(';')[0].strip().lower() == 'application/json'
                     and reply.headers.get('content-encoding', 'identity').lower() == 'identity')
            raw = bytearray()
            async for chunk in reply.aiter_raw():
                _require(len(raw) + len(chunk) <= 32768, 'response_too_large')
                raw.extend(chunk)
    data = watch_jobs._decode(raw)
    _require(key.encode('ascii') not in _encode(data))
    return data


def _fields(data, names):
    return {name: data[name] for name in names.split()}


def _counts(data, names):
    values = _fields(data, names)
    _require(all(_number(v) for v in values.values()))
    return values


def _cost(data):
    values = _counts(data, 'requests bytes')
    _require(_timestamp(data['seconds']))
    return dict(values, seconds=data['seconds'])


def _region(data, budget):
    pin = _fields(data, 'country revision expires_at publisher_sha256 release_sha256')
    _require(re.fullmatch('[A-Z]{2}', pin['country']) and _number(pin['revision']) and 0 < pin['revision'] < 2**53
             and _timestamp(pin['expires_at']) and _digest(pin['publisher_sha256']) and _digest(pin['release_sha256']))
    warning = _fields(data['warning'], 'en ru')
    _require(all(isinstance(s, str) and 1 <= len(s) <= 400 and s.isprintable() for s in warning.values()))
    options = _fields(data['options'], 'workers rate max_bytes timeout request_profile')
    effective = _fields(data['effective'], 'workers rate max_bytes timeout request_profile')
    _require(options['request_profile'] in branding.REQUEST_PROFILES
             and effective['request_profile'] == options['request_profile'])
    for k, (low, high) in region_presets._LIMITS.items():
        valid = _timestamp if k == 'timeout' else _number
        _require(_number(options[k]) and low <= options[k] <= high and valid(effective[k])
                 and 0 < effective[k] <= options[k])
    _require(all(effective[k] == budget[k] for k in ('workers', 'rate')))
    return dict(pin, options=options, effective=effective, warning=warning)


def _remaining(data, job, budget):
    out = _fields(data, 'job_id state stop_reason can_resume next_attempt_at conservative pending_positions')
    out.update(_counts(data, 'last_seq found_at_pause checked pending'))
    _require(out['job_id'] == job and out['state'] == 'paused' and out['last_seq'] > 0
             and out['stop_reason'] in (*target_health_pause.STOPS, jobs.CODE_INTERRUPTED)
             and type(out['conservative']) is bool and type(out['can_resume']) is bool)
    positions = out['pending_positions']
    total = out['checked'] + out['pending']
    _require(0 < out['pending'] == len(positions) and total <= budget['max_items']
             and all(_number(p) and 1 <= p <= total for p in positions) and positions == sorted(set(positions)))
    if out['can_resume']:
        _require(out['next_attempt_at'] is None)
    else:
        _require('plan_id' not in data and _timestamp(out['next_attempt_at']) and out['next_attempt_at'] > data['as_of'])
    for field in ('spent', 'last_pass', 'reservation', 'budget_remaining'):
        out[field] = _cost(data[field])
    for unit in _COST:
        spent = out['spent'][unit]
        _require(out['last_pass'][unit] <= spent and 0 < out['budget_remaining'][unit]
                 <= budget['max_' + unit] - spent - out['reservation'][unit] + 1e-8)
    return out


def _review(data, selection, job):
    out = _fields(data, 'collection_id profile_id protocol countries as_of expires_at')
    out.update(_counts(data, 'profile_revision want'))
    _require(_identifier(out['collection_id']) and _identifier(out['profile_id']) and out['profile_revision'] > 0
             and out['protocol'] in proxytool.PROTOCOLS and isinstance(out['countries'], list)
             and all(re.fullmatch('[A-Z]{2}', s) for s in out['countries']))
    budget = out['budget'] = _counts(data['budget'], ' '.join(_LIMITS))
    _require(all(0 < budget[k] <= cap for k, cap in _LIMITS.items()) and 0 < out['want'] <= budget['max_items'])
    region = out['region'] = _region(data['region'], budget)
    _require(_timestamp(out['as_of']) and _timestamp(out['expires_at'])
             and out['as_of'] <= time.time() < out['expires_at'] <= min(region['expires_at'], out['as_of'] + 60),
             'plan_expired')
    if job:
        out.update(_remaining(data, job, budget))
        return out
    requested = dict(selection['budget'], workers=selection['workers'], rate=selection['rate'])
    _require(data['private_find'] is True and data['no_sources'] is True and data['max_per_host'] == 1
             and all(out[k] == selection[k] for k in ('collection_id', 'profile_id', 'profile_revision', 'want', 'protocol'))
             and out['countries'] == list(geoip.parse_countries(selection.get('countries')))
             and selection['region'] == _fields(region, 'country revision')
             and all(budget[k] <= requested[k] for k in budget))
    out.update(private_find=True, no_sources=True, max_per_host=1)
    out.update(_counts(data, 'members selected already_satisfied missing needs_measurement '
                             'minimum_new_passes candidate_shortfall'))
    out['excluded'] = _counts(data['excluded'], 'origin restricted_access invalid protocol '
                                                'unknown_country country denied max_items')
    out['evidence'] = _counts(data['evidence'], 'fresh_pass fresh_rejected expired unusable missing')
    evidence = out['evidence']
    _require(0 < out['selected'] <= budget['max_items'] and sum(evidence.values()) == out['selected']
             and sum(out['excluded'].values()) + out['selected'] == out['members']
             and out['already_satisfied'] == min(out['want'], evidence['fresh_pass'])
             and out['minimum_new_passes'] == out['missing'] == out['want'] - out['already_satisfied']
             and out['needs_measurement'] == out['selected'] - evidence['fresh_pass'] - evidence['fresh_rejected']
             and out['candidate_shortfall'] == max(0, out['missing'] - out['needs_measurement']))
    return out


def _receipt(data, saved):
    receipt = _fields(data, 'job_id state collection_id')
    _require(_JOB.fullmatch(receipt['job_id']) and receipt['collection_id'] == saved['collection_id'])
    if saved['job']:
        _require(receipt['job_id'] == saved['job'] and data['resume_confirmed'] is True and receipt['state'] == 'queued'
                 and _number(data['approved_seq']) and data['approved_seq'] == saved['last_seq'] + 1)
        return dict(receipt, resume_confirmed=True, approved_seq=data['approved_seq'],
                    spent=_cost(data['spent']), budget_remaining=_cost(data['budget_remaining']))
    selection = saved['selection']
    _require(data['plan_confirmed'] is True and data['private_find'] is True and data['no_sources'] is True
             and all(data[k] == selection[k] for k in ('profile_id', 'profile_revision', 'want'))
             and data['countries'] == list(geoip.parse_countries(selection.get('countries')))
             and receipt['state'] in jobs.JOB_STATES and data['kind'] == 'run'
             and data['budget'] == saved['budget'] and data['region'] == saved['pin']
             and data['items'] == saved['selected'])
    return dict(receipt, plan_confirmed=True, items=saved['selected'], budget=saved['budget'], region=saved['pin'])


def _seal(key, record):
    return hmac.digest(key.encode('ascii'), b'signed-find/1\0' + _encode(record), 'sha256').hex()


async def _preview(args, key, save):
    job = getattr(args, 'job', None)
    if args.action == 'resume-plan':
        _require(_JOB.fullmatch(job), 'invalid_job')
    body = {} if job else _selection(args)
    data = await _post(key, args.api_port, f'jobs/{job}/resume-plan' if job else 'checks/plan', body)
    review = _review(data, body, job)
    if review.get('can_resume') is False:
        return review
    token = data['plan_id']
    _require(re.fullmatch('[a-f0-9]{48}', token) and token not in _encode(review).decode('ascii'))
    pin = _fields(review['region'], 'country revision publisher_sha256 release_sha256 expires_at options')
    record = dict(schema=_SCHEMA, port=args.api_port, job=job, selection=body, plan_id=token,
                  last_seq=review.get('last_seq'), collection_id=review['collection_id'], selected=review.get('selected'),
                  pin=pin, budget=review['budget'], as_of=review['as_of'], expires_at=review['expires_at'],
                  request_id=secrets.token_hex(24), approved=False,
                  review_hash=hashlib.sha256(_encode(review)).hexdigest())
    mac = _seal(key, record)
    save(dict(record, mac=mac))
    return dict(review, review_code=mac[:12])


async def _submit(args, key, saved, save):
    _require(saved is not None, 'plan_missing')
    mac = saved.pop('mac', None)
    _require(saved.get('schema') == _SCHEMA and _digest(mac) and hmac.compare_digest(_seal(key, saved), mac),
             'invalid_plan_or_key')
    job = saved['job']
    if job is not None:
        _require(_JOB.fullmatch(job), 'invalid_job')
        action, path = 'resume', f'jobs/{job}/resume-region'
        body = dict(last_seq=saved['last_seq'], confirm_resume=True)
    else:
        action, path = 'run', 'checks/run'
        selection = saved['selection']
        _require(selection['private_find'] is True and selection['no_sources'] is True and selection['region'])
        body = dict(selection, confirm_plan=True)
    body.update(plan_id=saved['plan_id'], confirm_region=True)
    if args.action == 'replay':
        _require(saved['approved'] is True, 'not_approved')
    else:
        _require(args.action == action and saved['approved'] is False, 'wrong_action')
        _require(args.code == mac[:12] and args.confirm_region, 'review_mismatch')
        _require(saved['as_of'] <= time.time() < saved['expires_at'], 'plan_expired')
        # Commit consent and the stable request ID before I/O, including a hard stop during send.
        saved['approved'] = True
        save(dict(saved, mac=_seal(key, saved)))
    data = await _post(key, saved['port'], path, body, saved['request_id'])
    return dict(_receipt(data, saved), replay=args.action == 'replay')


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        key = watch_jobs._api_key()
        with watch_jobs._private_file(args.file) as (saved, save):
            if args.action in ('plan', 'resume-plan'):
                _require(saved is None, 'file_exists')
                output = asyncio.run(_preview(args, key, save))
            else:
                output = asyncio.run(_submit(args, key, saved, save))
        watch_jobs._write(sys.stdout, json.dumps(output, ensure_ascii=False, allow_nan=False, indent=2) + '\n')
        return 0
    except KeyboardInterrupt:
        return 130
    except WatchError as exc:
        error = str(exc)
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError):
        error = 'api_unavailable'
    except (OSError, RuntimeError):
        error = 'file_unavailable'
    except (TypeError, KeyError, ValueError, OverflowError, RecursionError):
        error = 'invalid_response'
    print(json.dumps({'error': error}), file=sys.stderr)
    return 2
