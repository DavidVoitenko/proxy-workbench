"""One manual HTTPS check via a credential-free personal proxy. No desk or VPN state."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import re
import stat

import httpx

from . import ca as corporate_ca
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.proxies.checks import engine
from .ca import CorporateCAError


def _url(value, *, origin=False):
    """Match the actual HTTPX authority. Reject alternate spellings and URL credentials."""
    try:
        if not isinstance(value, str) or not value.isascii() or len(value) > 2048 or '?' in value:
            raise ValueError
        parsed, host, port = engine._parse_source_url(value)
        url = httpx.URL(value)
        if (parsed.scheme != 'https' or value.strip() != value or (origin and parsed.path not in ('', '/'))
                or url.raw_host.decode('ascii') != host or (url.port or 443) != port
                or url.raw_path != (parsed.path or '/').encode('ascii')):
            raise ValueError
        literal = engine._source_ip_literal(host)
        if literal is not None:
            if str(literal) != host:
                raise ValueError
        elif any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)
                 for label in host.split('.')):
            raise ValueError
        return url
    except (ValueError, httpx.InvalidURL):
        raise CorporateCAError('invalid_origin' if origin else 'invalid_target') from None


def _rules(data):
    """Read only the personal desk's local exclusion rules. Do not initialize a desk."""
    directory = Path(data)
    path = directory / 'denylist.txt'
    try:
        if (str(directory).startswith(('//', '\\\\')) or not stat.S_ISDIR(directory.lstat().st_mode)):
            raise CorporateCAError('invalid_data_directory')
        try:
            if not stat.S_ISREG(path.lstat().st_mode):
                raise CorporateCAError('invalid_denylist')
        except FileNotFoundError:
            pass
        rules = engine.load_local_denylist(directory)
    except OSError:
        raise CorporateCAError('invalid_data_directory') from None
    if rules.error or rules.invalid:
        raise CorporateCAError('invalid_denylist')
    return rules


async def check(*, data, pem, confirm_sha256, origin, target, proxy):
    """Operator-only inputs. Never accept this profile from a network request."""
    allowed, url = _url(origin, origin=True), _url(target)
    if allowed.netloc != url.netloc:
        raise CorporateCAError('origin_mismatch')
    try:
        config = personal_check.check_config(str(url))
    except ValueError:
        raise CorporateCAError('invalid_target') from None
    try:
        entry = personal.parse_entry(proxy)
    except personal.PersonalError:
        raise CorporateCAError('invalid_proxy') from None
    if entry.username is not None or entry.password is not None:
        raise CorporateCAError('proxy_credentials_forbidden')
    endpoint = entry.endpoint
    rules = _rules(data)
    if rules.match(endpoint.canonical):
        raise CorporateCAError('local_denied')
    context = corporate_ca.build_context(pem, confirm_sha256)
    try:
        async with asyncio.timeout(config['connect_timeout']):
            address = await personal_check.resolve_address(endpoint)
    except ValueError:
        raise CorporateCAError('local_denied') from None
    except OSError:
        raise CorporateCAError('proxy_resolution_failed') from None
    numeric = f'[{address}]' if ':' in address else address
    if rules.match(f'{endpoint.scheme}://{numeric}:{endpoint.port}'):
        raise CorporateCAError('local_denied')

    # HTTPX maps both TLS handshakes to ConnectError. Retain only the
    # failing stage, never the trace payload or the transport's exception text.
    tls_stage = tls_failure = None

    async def trace(event, info):
        nonlocal tls_stage, tls_failure
        if event.endswith('.start_tls.started'):
            tls_stage = 'target' if info.get('ssl_context') is context else 'proxy'
        elif event.endswith('.start_tls.failed'):
            tls_failure = tls_stage

    async def watch(request):
        request.extensions['trace'] = trace

    def make_client(proxy_url, settings):
        if proxy_url != endpoint.canonical:
            raise ValueError('unexpected_proxy')
        client = personal_check.private_client(endpoint, address, None, settings, target_context=context, target_url=url)
        client.event_hooks['request'].append(watch)
        return client

    sample = await engine.request_once(endpoint.canonical, config['targets'][0], config, None,
                                       client_factory=make_client)
    # This identity cannot be a personal_history profile key. Never send this
    # diagnostic to a scheduler, vault, provider, ranking or VPN eligibility check.
    fields = ['manual-ca-v1', endpoint.canonical, str(url), confirm_sha256.lower(), config['request_profile_digest']]
    identity = hashlib.sha256(json.dumps(fields, separators=(',', ':')).encode()).hexdigest()
    status = sample.get('status')
    if sample['ok']:
        code = 'passed'
    elif status is not None and 300 <= status < 400:
        code = 'redirect_refused'
    elif tls_failure:
        code = tls_failure + '_tls_failed'
    else:
        code = 'request_failed'
    return dict(ok=sample['ok'], code=code, status=status, profile_id='manual-ca-v1:' + identity)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', required=True, help='existing application data directory for denylist.txt only')
    parser.add_argument('--pem', required=True, help='absolute local path to public CA certificates')
    parser.add_argument('--confirm-sha256', required=True, help='independently confirmed SHA-256 of the entire PEM')
    parser.add_argument('--origin', required=True, help='exact authorized HTTPS origin, including nonstandard port')
    parser.add_argument('--target', required=True, help='one HTTPS health check URL without a query')
    parser.add_argument('--proxy', required=True, help='one personal proxy address without credentials')
    args, unknown = parser.parse_known_args(argv)
    if unknown:
        parser.error('unrecognized arguments')
    try:
        report = asyncio.run(check(**vars(args)))
    except CorporateCAError as exc:
        report = dict(ok=False, code=exc.code)
    except (OSError, httpx.TransportError, engine.MeasurementDeferred):
        report = dict(ok=False, code='request_failed')
    print(json.dumps(report, indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
