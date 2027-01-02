"""Account for individual HTTP checks, bounded response bodies and judge requests."""
from __future__ import annotations

import contextlib
import hashlib
import ipaddress
import re
from urllib.parse import urlsplit

import httpx

from . import anonymity
from proxy_workbench.base import diagnostics
from proxy_workbench.network import pace
from proxy_workbench.base.branding import DEFAULT_REQUEST_PROFILE
from .pipeline import MeasurementDeferred
from .probe_runtime import Rate, _CheckRun


@contextlib.asynccontextmanager
async def _probe_io(max_bytes, rate=None, *, usage=None):
    """Reserve one request and a body allowance before opening a connection."""
    from . import pipeline as chain
    budget = chain.CURRENT_REQUEST_BUDGET.get()
    try:
        if isinstance(rate, Rate) and budget is not None:
            reservation = await rate.wait(budget=budget, max_bytes=max_bytes)
        else:
            if rate is not None:
                await rate.wait()
            reservation = await budget.reserve(max_bytes) if budget is not None else None
    except MeasurementDeferred as exc:
        # A capability adapter can translate exceptions into diagnostics.
        # The enclosing stage still needs to know this probe never started.
        if budget is not None:
            budget.exhausted = exc
        raise
    cap = reservation.bytes if reservation is not None else max_bytes
    if usage is None:
        usage = {}
    usage.update(max_bytes=cap, bytes=0)
    try:
        yield usage
    finally:
        if reservation is not None:
            await budget.settle(reservation, usage['bytes'])


@contextlib.asynccontextmanager
async def _http_io(proxy, config, rate, cap, factory):
    """Prepare a fresh client outside the pacing lock and admit only a ready stream.

    A factory can suspend or fail on entry. Never hold a shared start lock or
    spend a request during this step. Both pacing and the wait for body space
    use the job deadline, outside the per-request time allowance.
    """
    from .engine import _probe_io, asyncio, time
    from . import pipeline as chain
    budget = chain.CURRENT_REQUEST_BUDGET.get()
    try:
        # Older external meters expose only reserve/settle. A real job
        # can refuse a spent budget before constructing the client.
        if isinstance(budget, chain.RequestBudget):
            budget.check_available()
        if isinstance(rate, Rate):
            if rate.interval:
                async with rate._preparation:
                    await rate._wait_until_ready(budget)
                    if isinstance(budget, chain.RequestBudget):
                        budget.check_available()
            else:
                rate.check()
    except MeasurementDeferred as exc:
        if budget is not None:
            budget.exhausted = exc
        raise
    loop = asyncio.get_running_loop()
    usage = {}
    async with asyncio.timeout(config['timeout']) as timer, factory(proxy, config) as client, \
            contextlib.AsyncExitStack() as stack:
        async def dispatch(request=None):
            # One fresh client, one attempt. A redirect or authentication
            # retry must not reuse the first request's reservation.
            if usage:
                raise ValueError('unexpected second request')
            remaining = timer.when() - loop.time()
            if remaining <= 0:
                raise TimeoutError
            timer.reschedule(None)
            if isinstance(proxy, str) and pace.proxy_outside(proxy):
                await pace.CURRENT.turn(first=True, check=rate.check if isinstance(rate, Rate) else None)
            await stack.enter_async_context(_probe_io(cap, rate, usage=usage))
            timer.reschedule(loop.time() + remaining)
            if isinstance(rate, Rate):
                rate.dispatched()
            usage['started'] = time.monotonic()

        # HTTPX invokes the last request hook after asynchronous preparation
        # and immediately before handing the request to its transport.
        if isinstance(client, httpx.AsyncClient) and isinstance(rate, Rate):
            hooks = client.event_hooks['request']
            hooks.append(dispatch)
            stack.callback(hooks.remove, dispatch)
        else:
            # Injected simple clients expose only the stream boundary.
            await dispatch()
        yield client, usage


async def _read_probe_body(response, usage, *, chunks=None):
    """Read at most the reserved allowance, without an extra overflow read.

    A full buffer needs an unencoded Content-Length to prove it is complete;
    otherwise it is a truncated measurement, never evidence for an assertion.
    """
    cap = usage['max_bytes']
    body = bytearray()
    if cap <= 0:
        raise ValueError('BODY_TOO_LARGE')
    # HTTPX rechunks *after* decoding. Asking it for a full buffer hides
    # every byte preceding a disconnect or timeout. Other transports can
    # bound the read at the source, so still pass them the reservation.
    chunk_size = None if isinstance(response, httpx.Response) else cap
    if chunks is None:
        chunks = response.aiter_bytes(chunk_size=chunk_size)
    async for chunk in chunks:
        remaining = cap - len(body)
        if len(chunk) > remaining:
            # HTTPX may have already delivered the whole last chunk. Only
            # count it for length evidence. Never copy or hash the excess.
            usage['observed_bytes'] = len(body) + len(chunk)
            usage['bytes'] = cap
            raise ValueError('BODY_TOO_LARGE')
        body.extend(chunk)
        usage['bytes'] = len(body)
        if len(body) >= cap:
            complete = (response.headers.get('content-length') == str(len(body))
                        and not response.headers.get('content-encoding'))
            if not complete:
                raise ValueError('BODY_TOO_LARGE')
            break
    return bytes(body)


class _ReservedDownload:
    """Keep admission outside the speed test's transfer clock and timeout."""

    def __init__(self, transport, usage, rate):
        self.transport, self.usage, self.rate = transport, usage, rate

    async def download(self, target, *, options, reuse=False, trace=None):
        from dataclasses import replace
        from . import probes
        usage = self.usage
        extra = probes.download_kwargs(self.transport, reuse=reuse, trace=trace)
        usage['bytes'] = usage['max_bytes']  # conservative for older readers
        try:
            bounded = replace(target, max_bytes=usage['max_bytes'])
            if isinstance(self.rate, Rate):
                self.rate.dispatched()
            result = await self.transport.download(bounded, options=options, **extra)
        except BaseException:
            # The whole-probe deadline cancels the reader before it can return.
            if trace is not None and trace.started_at is not None:
                usage['bytes'] = trace.bytes
            raise
        usage['bytes'] = result.bytes
        return result


class _BudgetedProbeTransport:
    """Apply pacing and the shared budget to each capability request."""

    def __init__(self, transport, rate=None):
        self.transport = transport
        self.rate = rate

    async def send(self, request, *, options):
        from .engine import _probe_io
        from dataclasses import replace
        async with _probe_io(request.max_bytes, self.rate) as usage:
            usage['bytes'] = usage['max_bytes']  # conservative on interruption
            bounded = replace(request, max_bytes=usage['max_bytes'])
            if isinstance(self.rate, Rate):
                self.rate.dispatched()
            response = await self.transport.send(bounded, options=options)
            usage['bytes'] = len(response.body)
            return response

    async def send_stage(self, request, *, options):
        return await self.send(request, options=options)

    async def _capability(self, method, request, *, options, spec):
        from .engine import _probe_io
        from dataclasses import replace
        key = 'max_frame_bytes' if method == 'websocket' else 'max_bytes'
        request_cap = request.max_bytes or options.max_body_bytes
        cap = min(request_cap, int(spec.budget.get(key, request_cap)))
        async with _probe_io(cap, self.rate) as usage:
            usage['bytes'] = usage['max_bytes']
            bounded = replace(spec, budget={**spec.budget, key: usage['max_bytes']})
            request = replace(request, max_bytes=usage['max_bytes'])
            if isinstance(self.rate, Rate):
                self.rate.dispatched()
            trace = await getattr(self.transport, method)(request, options=options, spec=bounded)
            usage['bytes'] = trace.bytes_in if method == 'websocket' else trace.bytes
            return trace

    async def websocket(self, request, *, options, spec):
        return await self._capability('websocket', request, options=options, spec=spec)

    async def hold(self, request, *, options, spec):
        return await self._capability('hold', request, options=options, spec=spec)


def _budgeted_transport(transport, rate=None):
    from .engine import _BudgetedProbeTransport
    from . import pipeline as chain
    if rate is None and chain.CURRENT_REQUEST_BUDGET.get() is None:
        return transport
    return _BudgetedProbeTransport(transport, rate)


def _reference_length(target, response, usage):
    """Require a complete, unencoded GET with a corroborated exact length."""
    expected = target.get('max_body_bytes')
    if (not expected or expected != target.get('min_body_bytes') or usage['max_bytes'] != expected
            or target['method'] != 'GET' or response.status_code != 200
            or any(name in response.headers for name in ('content-encoding', 'transfer-encoding', 'content-range'))):
        return None
    observed = usage.get('observed_bytes', usage['bytes'])
    if response.headers.get('content-length') == str(observed):
        if observed == expected:
            return 'matched'
        return 'longer' if observed > expected else 'shorter'
    return None


async def request_once(proxy, target, config, rate, *, client_factory=None, body_observer=None,
                       content_reference=None, _repeats=pace.REPEATS):
    from .engine import (
        _http_io, _network_down, _read_probe_body, _reference_length, _response_profile, local_os_error,
        merge_headers, proxy_client, time,
    )
    from proxy_workbench.base import http_outcomes
    from . import pipeline as chain
    deferred_response = None
    device_offline = False
    usage = {}
    expected = target.get('max_body_bytes')
    exact_length = (type(expected) is int and expected > 0
                    and type(target.get('min_body_bytes')) is int and expected == target['min_body_bytes'])
    length = None
    standard = comparison = None
    adaptive = isinstance(rate, _CheckRun) and config.get('adaptive_timeout')
    result = dict(ok=False, status=None, ms=None, bytes=0, error=None)
    try:
        if isinstance(rate, _CheckRun) and id(target) in rate._targets:
            profile = rate.profiles.get(id(target))
        else:
            profile = _response_profile(target, config['max_bytes'])
        cap = min(config['max_bytes'], profile.max_body_bytes) if profile else config['max_bytes']
        if profile is None and content_reference is None and body_observer is None:
            if isinstance(rate, _CheckRun) and rate.references:
                standard = rate.references.get(id(target))
            if standard is not None or '/.well-known/proxy-workbench/v1/' in target['url']:
                from ..own import reference as personal_reference
                standard = standard or personal_reference.builtin(target)
        if adaptive:
            timeout = rate.timeout_for(target, config['timeout'])
            result['timeout_s'] = timeout
            if timeout < config['timeout']:
                config = dict(config, timeout=timeout,
                              connect_timeout=min(timeout, config.get('connect_timeout', timeout)))
        headers = merge_headers(config.get('request_profile', DEFAULT_REQUEST_PROFILE), target['headers'])
        async with _http_io(proxy, config, rate, cap, client_factory or proxy_client) as (client, usage):
            if isinstance(proxy, str):
                from . import wire_report
                wire_report.watch(client, proxy, target, result)
            guard = getattr(rate, 'site_guard', None)
            if guard is not None:
                guard.before_request(rate)
            async with client.stream(target['method'], target['url'], headers=headers) as response:
                result['status'] = response.status_code
                if guard is not None and (response.status_code >= 300
                                          or response.headers.get('cf-mitigated') == 'challenge'):
                    guard.stop(rate, site=True)
                if response.status_code not in target['statuses']:
                    if isinstance(rate, Rate) and (
                            response.status_code == 429 or response.status_code in http_outcomes.TRANSIENT_TARGET_STATUSES):
                        try:
                            rate.defer(target, response.status_code, response.headers)
                        except MeasurementDeferred as deferred:
                            # Stream cleanup may itself raise a transport error.
                            # Only this response's own deferral takes precedence.
                            deferred_response = deferred
                            raise
                    result['error'] = f'HTTP_{response.status_code}'
                    result['error_stage'] = {407: 'auth', 429: 'rate_limit'}.get(response.status_code, 'target')
                    return result
                # A status-only success may be a request for human
                # verification. Record the refusal without keeping the
                # headers or reading an unrelated challenge body.
                status_only = (profile is None and response.status_code == 200 and target['method'] == 'GET'
                               and not target['contains'] and not target['sha256'])
                if ((status_only or standard) and response.headers.get('cf-mitigated') == 'challenge'
                        and response.headers.get('content-type', '').partition(';')[0].strip().lower() == 'text/html'):
                    result.update(error='CONTENT_MISMATCH', outcome='verification_required')
                    return result
                try:
                    if standard is not None:
                        body, comparison = await personal_reference.measure(response, usage, standard, _read_probe_body)
                    elif content_reference is None:
                        body = await _read_probe_body(response, usage)
                    else:
                        from ..own import reference as personal_reference
                        body, result['reference_status'] = await personal_reference.measure(
                            response, usage, content_reference, _read_probe_body
                        )
                except ValueError as exc:
                    if str(exc) == 'BODY_TOO_LARGE' and usage['max_bytes'] < cap:
                        # The run cut the response short. This does not
                        # establish that the target's size rule failed.
                        result['budget_limited'] = True
                    raise
                finally:
                    result['bytes'] = usage['bytes']
                    if exact_length:
                        length = _reference_length(target, response, usage)
                if guard is not None and http_outcomes.verification_form(body, response.headers.get('content-type', '')):
                    guard.stop(rate, site=True)
                if profile is not None:
                    from . import probes
                    answer = probes.ProbeResponse(
                        status=response.status_code, body=body,
                        headers=(('content-type', response.headers.get('content-type', '')),))
                    outcome = probes.evaluate_response(profile, answer, body_limit=usage['max_bytes'])
                    # The optional diagnostic detail may contain private response data.
                    result['ok'] = outcome.ok
                    if not outcome.ok:
                        result.update(error=outcome.code, error_code=outcome.code,
                                      error_stage=diagnostics.stage_of(outcome.code))
                elif target['contains'] is not None and target['contains'].encode() not in body:
                    result['error'] = 'CONTENT_MISMATCH'
                elif ((status_only or standard) and
                      http_outcomes.verification_form(body, response.headers.get('content-type', ''))):
                    result.update(error='CONTENT_MISMATCH', outcome='verification_required')
                elif standard is not None:
                    if comparison == 'changed':
                        result['error'] = 'HASH_MISMATCH'
                    elif comparison != 'matched' and target['sha256']:
                        result.update(error='REFERENCE_UNVERIFIED', error_stage='assertion')
                    else:
                        result['ok'] = True
                elif target['sha256'] and hashlib.sha256(body).hexdigest() != target['sha256'].lower():
                    result['error'] = 'HASH_MISMATCH'
                else:
                    result['ok'] = True
                if body_observer is not None and result['ok']:
                    body_observer(body)
    except (chain.BudgetExhausted, MeasurementDeferred):
        raise
    except Exception as exc:
        if deferred_response is not None:
            raise deferred_response from None
        local = local_os_error(exc)
        if local is not None:
            if isinstance(rate, Rate) and _network_down(local):
                device_offline = True
                rate.network_down()
            # This machine ran out of sockets: no verdict about the proxy.
            raise
        attempt = pace.attempt_of(exc)
        if attempt is not None and await pace.CURRENT.lost(
                *attempt, check=rate.check if isinstance(rate, Rate) else None):
            # Neither did the router have room. Ask again, and leave the proxy for later when it never has.
            if not _repeats:
                raise MeasurementDeferred('LOCAL_NETWORK_BUSY', 'The router had no room.') from None
            return await request_once(proxy, target, config, rate, client_factory=client_factory,
                                      body_observer=body_observer, content_reference=content_reference,
                                      _repeats=_repeats - 1)
        # Broken proxies raise more than httpx errors (socksio parses raw replies).
        # The stage and the stable code come from the one classifier, so the
        # funnel in a diagnostic packet can tell "the proxy died at the TCP
        # stage" from "the target answered 503".
        result['ok'] = False
        too_large = isinstance(exc, ValueError) and str(exc) == 'BODY_TOO_LARGE'
        result['error'] = 'BODY_TOO_LARGE' if too_large else type(exc).__name__
        result['error_stage'], result['error_code'] = diagnostics.classification(result['error'] if too_large else exc)
        # A rejected CONNECT has a proxy response, no target response. Retain
        # only a leading status code, never the proxy's free-form reason.
        refused = isinstance(exc, httpx.ProxyError) and re.match(r'^([45][0-9]{2})(?:\s|$)', str(exc))
        if refused:
            result['proxy_status'] = int(refused[1])
            if result['proxy_status'] == 407:
                result.update(error='HTTP_407', error_stage='auth', error_code='AUTH_FAILED')
            else:
                result['outcome'] = 'proxy_rejected'
        elif (isinstance(exc, httpx.ProxyError) and proxy.startswith(('socks5://', 'socks5h://'))
              and str(exc) == 'Invalid username/password'):
            # HTTPX maps an RFC 1929 rejection to this local error. Never
            # attach the exception text or invent an HTTP response code.
            result.update(outcome='proxy_auth', error_stage='auth', error_code='AUTH_FAILED')
        elif isinstance(exc, httpx.TransportError):
            result['outcome'] = 'transport_error'
            if isinstance(exc, httpx.ProxyError) and proxy.startswith(('socks5://', 'socks5h://')):
                http_outcomes.record_socks5_refusal(result, str(exc))
    finally:
        start = usage.get('started')
        if start is not None:
            result['ms'] = round((time.monotonic() - start) * 1000, 2)
            if adaptive:
                rate.observe_latency(target, result)
        if result['error'] in ('CONTENT_MISMATCH', 'HASH_MISMATCH'):
            result['error_stage'] = 'assertion'
        if 'outcome' not in result:
            result['outcome'] = http_outcomes.classify(result)
        if ((length == 'longer' and result['error'] != 'BODY_TOO_LARGE')
                or (length == 'shorter' and result['error'] != 'BODY_TOO_SMALL')
                or (length == 'matched' and not result['ok'])):
            length = None
        if content_reference is not None and (
                result.get('outcome') == 'verification_required'
                or (not result['ok'] and result.get('error') != 'CONTENT_MISMATCH')):
            result['reference_status'] = 'unverified'
        if standard is not None:
            result['reference'] = 'unverified'
            if result['ok'] and comparison == 'matched':
                result['reference'] = 'matched'
            elif result['error'] == 'HASH_MISMATCH' and comparison == 'changed':
                result['reference'] = 'mismatch'
        elif target.get('sha256'):
            # evaluate_response checks the fingerprint before JSON assertions.
            if result['ok'] or result['error'] == 'JSON_ASSERT':
                result['reference'] = 'matched'
            elif result['error'] == 'HASH_MISMATCH':
                result['reference'] = 'mismatch'
            else:
                result['reference'] = 'unverified'
                if length in ('longer', 'shorter'):
                    result['reference_length'] = length
        elif exact_length:
            # Keep length-only evidence separate from SHA-256 counters.
            result['exact_length'] = length or 'unverified'
        if start is not None and (observe := getattr(rate, 'observe_interruption', None)):
            observe(proxy, target, result, deferred_response, device_offline)
    return result


async def detect_own_ips(config):
    """IPs of this machine as the judge sees them; kept in memory only.

    ``global_only=False`` is deliberate: a self-hosted judge echoes the
    loopback or LAN address it saw, and dropping it left the baseline empty --
    which then made every endpoint look "elite" for want of a comparison, or
    "unknown" because the judge could not be verified.  The judge host's own
    addresses are still subtracted, so its server address never becomes ours.

    One request shows one address. A computer with IPv4 and IPv6 has two, and a
    proxy that passed on the other one used to count as anonymous or elite.
    """
    from .engine import TLS, asyncio, merge_headers

    url = config['anonymity']['judge_url']
    headers = merge_headers(config.get('request_profile', DEFAULT_REQUEST_PROFILE))

    async def ask(timeout, **bound):
        transport = httpx.AsyncHTTPTransport(verify=TLS, trust_env=False, **bound)
        async with httpx.AsyncClient(transport=transport, trust_env=False, timeout=timeout,
                                     follow_redirects=False) as client:
            body = await anonymity.fetch_judge(client, url, headers)
        return anonymity.extract_public_ips(body.decode('utf-8', errors='replace'), global_only=False)

    own = await ask(config['timeout'])
    # Judges such as azenv also print their own server address; never treat it as ours.
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(urlsplit(url).hostname, None)
        servers = {ipaddress.ip_address(info[4][0].split('%')[0]) for info in infos}
    except (OSError, ValueError):
        servers = set()
    names = {address.compressed for address in servers}
    own -= names
    seen = {ipaddress.ip_address(address).version for address in own}
    for version, local in ((4, '0.0.0.0'), (6, '::')):
        if seen and version not in seen and {address.version for address in servers} == {4, 6}:
            # No answer only means that this network has no such address.
            with contextlib.suppress(httpx.HTTPError, httpx.InvalidURL, TimeoutError, OSError, ValueError):
                own |= await ask(min(3, config['timeout']), local_address=local) - names
    if not own:
        raise ValueError('judge URL не показал IP этого устройства')
    return own


async def judge_proxy(proxy, config, rate, own_ips):
    """The anonymity verdict, with the code that explains an ``unknown``.

    ``classify_detail`` and not ``classify``: the two-key form throws away the
    very thing the user needs when the level is ``unknown`` -- whether the
    answer was empty, a CAPTCHA, or an unverified judge -- and it throws away
    the exit address the judge itself labelled.  Both now travel into the row.
    """
    from .engine import _http_io, _read_probe_body, merge_headers, proxy_client
    from . import pipeline as chain
    from . import wire_report
    usage = {}
    response = None

    def observed(*args, **kwargs):
        return dict(anonymity.result(*args, **kwargs),
                    observation=wire_report.judge_fields(response, usage, own_ips))

    headers = merge_headers(config.get('request_profile', DEFAULT_REQUEST_PROFILE))
    try:
        async with _http_io(proxy, config, rate, anonymity.MAX_JUDGE_BYTES, proxy_client) as (client, usage):
            async with client.stream('GET', config['anonymity']['judge_url'], headers=headers) as response:
                if not 200 <= response.status_code < 300:
                    raise ValueError(f'HTTP_{response.status_code}')
                body = await _read_probe_body(response, usage)
    except (chain.BudgetExhausted, MeasurementDeferred):
        raise
    except ValueError as exc:
        return observed('unknown', error=str(exc), started=usage.get('started'))
    except Exception as exc:
        # An anonymity check that failed is unknown, never a pass: the level the
        # user asked for is not granted on a failed request.
        return observed('unknown', error=diagnostics.classification(exc)[1], started=usage.get('started'))
    # ``judge_verified`` says the direct bootstrap really did show one of our
    # addresses.  Without that baseline an echo that leaks nothing proves
    # nothing, and the level stays ``unknown`` rather than ``elite``.
    detail = anonymity.classify_detail(body, own_ips, judge_verified=bool(own_ips))
    return observed(detail['level'], detail['signals'], started=usage.get('started'),
                            exit_address=detail.get('exit_ip') or anonymity.exit_ip(body),
                            code=detail.get('code'))
