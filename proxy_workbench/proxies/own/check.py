"""One explicit private access per request, isolated from public discovery."""
import asyncio
import ipaddress
import json
import socket
import ssl
import threading
import weakref
from contextlib import asynccontextmanager, suppress
from contextvars import Context, ContextVar
from types import SimpleNamespace

import httpcore
import httpx

from proxy_workbench.base import http_outcomes, private_dial as personal_dial
from ..checks import engine
from proxy_workbench.base import secrets as vaults
from .exit_country import Evidence


def with_saved_reference(data, body, connections=None):
    """Bind the owner default once, before profile identity and cooldown checks."""
    if 'reference_pair' in body:
        from . import pair as personal_pair
        return personal_pair.snapshot(data, body, connections)
    if ('reference' in body or body.get('exit_lookup', False) is not False
            or body.get('contains') is not None or body.get('expected_status', 200) != 200
            or body.get('method', 'GET') != 'GET' or body.get('headers') or body.get('sha256') is not None):
        return body
    from proxy_workbench.sites import reference_store
    reference = reference_store.lookup(data, body.get('target'))
    return body if reference is None else dict(body, reference=reference)


def content_reference(config):
    """Use the same comparison for dispatch, skipped attempts and history."""
    if config.get('exit_lookup'):
        return None
    target = config['targets'][0]
    if 'reference_pair' in target:
        return target['reference_pair']
    if 'reference' in target:
        return target['reference']
    if '/.well-known/proxy-workbench/v1/' in target['url']:
        from . import reference as personal_reference
        return personal_reference.builtin(target)
    return None


def bind_manual_ca(data, task, config):
    """Pin only an owner-approved manual check. Never load a CA from the request body."""
    from proxy_workbench.network.corporate import personal_ca as corporate_personal_ca
    from . import history as personal_history
    if len(config['targets']) != 1 or '_manual_ca' in config:
        raise ValueError('invalid_target_tls')
    target = config['targets'][0]
    if '_personal_ca_id' in target:
        raise ValueError('invalid_target_tls')
    if config.get('exit_lookup') is not False:
        return task
    binding = corporate_personal_ca.binding_for(data, target)
    if binding is None:
        return task
    if 'reference_pair' in target:
        # Approval is scoped to one exact URL, never to the companion files.
        raise ValueError('invalid_target_tls')
    target['_personal_ca_id'] = binding.identity
    config['_manual_ca'] = binding
    return personal_history.profile_id(target)


def require_current_ca(config):
    """Fail closed if a bound run has lost its approval or changed its destination."""
    from proxy_workbench.network.corporate.personal_ca import Binding
    binding = config.get('_manual_ca')
    if type(binding) is not Binding or len(config['targets']) != 1 or config.get('exit_lookup') is not False:
        raise ValueError('invalid_target_tls')
    target = config['targets'][0]
    if (target.get('_personal_ca_id') != binding.identity or target.get('method') != 'GET'
            or target.get('headers') or any(not 200 <= n < 300 for n in target['statuses'])):
        raise ValueError('invalid_target_tls')
    binding.require_current(target['url'])
    return binding


def check_config(target, *, status=None, contains=None):
    if not isinstance(target, str) or not 1 <= len(target) <= 2048:
        raise ValueError('target')
    _, host, _ = engine._parse_source_url(target)
    address = engine._source_ip_literal(host)
    if (target != target.strip() or engine._is_blocked_source_hostname(host)
            or (address is not None and engine._is_blocked_source_ip(address))):
        raise ValueError('target')
    args = SimpleNamespace(attempts=1, timeout=8, connect_timeout=4, max_bytes=262144)
    if status is not None and (type(status) is not int or not 200 <= status <= 399):
        raise ValueError('status')
    if contains is not None and (not isinstance(contains, str) or not contains.strip() or len(contains) > 256):
        raise ValueError('body rule')
    rule = dict(url=target, contains=contains)
    if status is not None:
        rule['statuses'] = [status]
    return engine.validate_targets([rule], args)


# Two full eight-worker selections may overlap if the OS has not released
# the first run's lookups. No backlog of work can outlive a cancellation.
_DNS_SLOTS = threading.BoundedSemaphore(16)
manual_dns = ContextVar('manual_dns', default=False)


class _ResolverBusy(Exception):
    pass


def _deliver_dns(waiter, answer):
    if not waiter.done():
        waiter.set_result(answer)


def _system_lookup(host, port, destination, slots):
    """The OS call may outlive the desk. Keep no strong link to its loop or task."""
    try:
        answer = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except Exception as exc:  # noqa: BLE001 - Relay resolver errors to the waiting task.
        answer = exc.with_traceback(None)
    finally:
        slots.release()
    waiter = destination()
    if waiter is not None:
        # A cancelled check can close its loop concurrently with delivery.
        with suppress(RuntimeError):
            waiter.get_loop().call_soon_threadsafe(_deliver_dns, waiter, answer)


async def _manual_lookup(host, port):
    # asyncio.run joins its default executor even after a DNS await has
    # been cancelled. Only this bare, bounded OS call can finish later.
    waiter = asyncio.get_running_loop().create_future()
    slots = _DNS_SLOTS
    if not slots.acquire(blocking=False):
        raise _ResolverBusy
    try:
        worker = threading.Thread(target=_system_lookup, name='personal-dns', daemon=True,
                                  args=(host, port, weakref.ref(waiter), slots))
        # Also isolate Python builds with thread context inheritance enabled.
        Context().run(worker.start)
    except (MemoryError, OSError, RuntimeError):
        slots.release()
        raise _ResolverBusy from None
    answer = await waiter
    if isinstance(answer, Exception):
        raise answer
    return answer


async def resolve_address(endpoint, *, dual=False):
    """Pin one public address only after validating every resolution."""
    if endpoint.is_hostname:
        if engine._is_blocked_source_hostname(endpoint.host):
            raise ValueError('non-public proxy')
        if manual_dns.get():
            answers = await _manual_lookup(endpoint.host, endpoint.port)
        else:
            answers = await asyncio.get_running_loop().getaddrinfo(
                endpoint.host, endpoint.port, type=socket.SOCK_STREAM)
        addresses = [info[4][0] for info in answers]
    else:
        addresses = [endpoint.host]
    if not addresses:
        raise socket.gaierror('empty answer')
    for address in addresses:
        if '%' in address or engine._is_blocked_source_ip(address):
            raise ValueError('non-public proxy')
    if dual and len(addresses) > 1:
        first = ipaddress.ip_address(addresses[0])
        first = getattr(first, 'ipv4_mapped', None) or first
        for address in addresses[1:]:
            other = ipaddress.ip_address(address)
            other = getattr(other, 'ipv4_mapped', None) or other
            if first.version != other.version:
                return personal_dial.Pair(str(first), str(other))
    return addresses[0]


async def _check_address(endpoint, limiter):
    """Share only a live lookup in this run. getaddrinfo supplies no TTL."""
    pending = getattr(limiter, 'pending_dns', None)
    if not pending or not endpoint.is_hostname or endpoint.canonical not in pending:
        return await resolve_address(endpoint, dual=True)
    key = endpoint.canonical
    lookup = pending[key]
    if lookup is None or lookup.task.done():
        lookup = SimpleNamespace(task=asyncio.create_task(resolve_address(endpoint, dual=True)), waiters=0)
        pending[key] = lookup
    lookup.waiters += 1
    try:
        # Each access has its own deadline. One timeout cannot cancel the
        # query while another access is still waiting for its answer.
        return await asyncio.shield(lookup.task)
    finally:
        lookup.waiters -= 1
        if not lookup.waiters:
            if pending[key] is lookup:
                pending[key] = None
            if not lookup.task.done():
                lookup.task.cancel()
            elif not lookup.task.cancelled():
                # All shields can be cancelled on the same turn as a DNS
                # error. Consume it before the loop can log a raw exception.
                lookup.task.exception()


@asynccontextmanager
async def _until_pause(limiter):
    """Interrupt only pre-connection work. Never cancel a connected stream."""
    if limiter is None:
        yield
        return
    limiter.check()

    # The same signal wakes workers waiting for a QPS slot. Keep the actual
    # dial in this task so a concurrent Stop cannot orphan a returned socket.
    async def interrupt(timer):
        await limiter._interrupted.wait()
        timer.reschedule(asyncio.get_running_loop().time())

    try:
        async with asyncio.timeout(None) as timer:
            watcher = asyncio.create_task(interrupt(timer))
            try:
                yield
            finally:
                watcher.cancel()
    except TimeoutError:
        # Only our own deadline means a pause. Outer deadlines and explicit
        # cancellation retain their normal timeout and Stop semantics.
        if timer.expired():
            limiter.check()
        raise


class _PinnedBackend:
    """Keep the original hostname for HTTPS certificate verification."""

    def __init__(self, base, endpoint, address, limiter=None):
        self.base, self.endpoint, self.address = base, endpoint, address
        self.limiter = limiter

    async def connect_tcp(self, host, port, **kwargs):
        if host != self.endpoint.host or port != self.endpoint.port:
            raise httpx.ConnectError('unexpected proxy destination')
        async with _until_pause(self.limiter):
            if isinstance(self.address, personal_dial.Route):
                stream = await self.address.connect_tcp(self.base, port, **kwargs)
            else:
                stream = await self.base.connect_tcp(host=self.address, port=port, **kwargs)
        # A dial can become ready on the same loop turn as the pause, before
        # its watcher runs. Close it before HTTPcore can send credentials.
        if self.limiter is not None and self.limiter.backoff:
            try:
                await stream.aclose()
            finally:
                self.limiter.check()
        return stream

    async def sleep(self, seconds):
        return await self.base.sleep(seconds)


def private_client(endpoint, address, auth, config, *, target_context=None, target_url=None):
    """Only an explicitly scoped request can use separate trust inside the proxy tunnel."""
    hooks = {}
    binding = None
    if '_manual_ca' in config:
        if target_context is not None or target_url is not None:
            raise ValueError('invalid_target_tls')
        binding = require_current_ca(config)
        target_context, target_url = binding.context, binding.url
    if target_context is not None or target_url is not None:
        if (not isinstance(target_context, ssl.SSLContext) or not target_context.check_hostname
                or target_context.verify_mode != ssl.CERT_REQUIRED or (auth is not None and binding is None)
                or target_context.minimum_version < ssl.TLSVersion.TLSv1_2 or not target_url):
            raise ValueError('invalid_target_tls')
        expected = httpx.URL(target_url)
        if expected.scheme != 'https' or not expected.host or expected.userinfo:
            raise ValueError('invalid_target_tls')

        async def restrict(request):
            if (request.method != 'GET' or request.url != expected
                    or request.headers.get_list('host') != [expected.netloc.decode('ascii')]
                    or any(name in request.headers for name in ('authorization', 'proxy-authorization', 'cookie'))
                    or 'sni_hostname' in request.extensions):
                raise ValueError('unexpected_target')

        hooks['request'] = [restrict]
    proxy = httpx.Proxy(endpoint.canonical, auth=auth,
                        ssl_context=engine.TLS if endpoint.scheme == 'https' else None)
    transport = httpx.AsyncHTTPTransport(verify=engine.TLS if target_context is None else target_context,
                                         trust_env=False, proxy=proxy, retries=0)
    # HTTPX does not expose a resolver parameter. A transport version
    # without this hook must fail closed instead of resolving again.
    limiter = config.get('_private_rate')
    targets = config.get('targets') or []
    if any('ipv6_pin' in target or '_ipv4_pin' in target for target in targets):
        from . import check_ipv6 as personal_check_ipv6
        if len(targets) != 1 or (target_url is not None and target_url != targets[0]['url']):
            raise ValueError('unexpected_target')
        backend = _PinnedBackend(transport._pool._network_backend, endpoint, address, limiter)
        transport._pool = personal_check_ipv6.pool(proxy, backend, targets[0], target_context or engine.TLS)
    elif endpoint.is_hostname or limiter is not None:
        pool = transport._pool
        pool._network_backend = _PinnedBackend(pool._network_backend, endpoint, address, limiter)
    return httpx.AsyncClient(transport=transport, timeout=engine.request_timeout(config),
                             trust_env=False, follow_redirects=False, event_hooks=hooks)


_REAL_PRIVATE_CLIENT = private_client


def echo_facts(body, countries, *, observer=None):
    """Only an unambiguous HTTPS echo is evidence. Never persist its IP or body."""
    if len(body) > 4096:
        return None, None
    try:
        text = body.decode('utf-8').strip()
        if text.startswith('{'):
            data = json.loads(text, object_pairs_hook=lambda pairs: pairs)
            addresses = [val for key, val in data if key in ('ip', 'origin')]
            if len(addresses) != 1 or not isinstance(addresses[0], str):
                return None, None
            text = addresses[0]
        if '%' in text:
            return None, None
        ip = ipaddress.ip_address(text)
        if not engine._is_blocked_source_ip(ip):
            if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
                ip = ip.ipv4_mapped
            if observer is not None:
                observer(ip.packed)
            return (countries.lookup(str(ip)) if countries else None), ip.version
    except (ValueError, RecursionError, TypeError):
        pass
    return None, None


def _tcp_failure(exc):
    """Locate a refusal or deadline at the TCP dial, independently of scoring."""
    seen = set()
    timed_out = False
    while isinstance(exc, BaseException) and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, socket.gaierror):
            return 'dns_error'
        if isinstance(exc, ssl.SSLError):
            return 'unknown'
        if isinstance(exc, ConnectionRefusedError) or getattr(exc, 'winerror', None) == 10061:
            # A deadline can retain an earlier refusal as exception context.
            # It does not confirm the same refusal for the current attempt.
            return 'proxy_timeout' if timed_out else 'proxy_error'
        if isinstance(exc, (TimeoutError, httpcore.ConnectTimeout, httpx.ConnectTimeout)):
            timed_out = True
        elif isinstance(exc, OSError) and exc.errno is not None:
            # Route and device errors do not establish that the proxy failed.
            return 'unknown'
        exc = exc.__cause__ or exc.__context__
    return 'proxy_timeout' if timed_out else 'unknown'


def _outcome(sample, mode, target, tcp_failure):
    """Return the desk status and the observed failure stage, before scoring."""
    status, proxy_status = sample.get('status'), sample.get('proxy_status')
    error, kind = sample.get('error'), sample.get('outcome')
    if status == 407 and proxy_status is None:
        # Only the final GET/HEAD sets headers_sent. HTTPS sends it after
        # CONNECT and TLS. SOCKS5 authentication never uses an HTTP status.
        wire = sample.get('wire') or {}
        if ((sample.get('headers_sent') is True and target.get('url', '').lower().startswith('https://'))
                or wire.get('reply') == [5, 0]):
            return 'failed', 'service_error'
    if (status == 407 or proxy_status == 407
            or (status is None and proxy_status is None and kind == 'proxy_auth')):
        auth = 'auth_required' if mode == vaults.MODE_NONE else 'auth_failed'
        return auth, auth
    if proxy_status is not None:
        # A refused CONNECT (including 429 or 503) never reached target TLS.
        # It neither establishes a service outage nor proves a bad TCP dial.
        return 'failed', 'unknown'
    if status in (429, 503):
        return 'target_unavailable', 'target_unavailable'
    if kind == 'verification_required':
        return 'blocked', 'verification_required'
    if status == 403 or kind == 'forbidden':
        return 'blocked', 'blocked'
    if (sample.get('ok') is True and not error and not sample.get('error_code')
            and kind in (None, 'passed') and type(status) is int and 200 <= status < 400
            and status in target['statuses']):
        return 'passed', 'passed'
    if error in ('CONTENT_MISMATCH', 'HASH_MISMATCH'):
        return 'failed', error.lower()
    if type(status) is int and (400 <= status < 600 or error == f'HTTP_{status}'):
        return 'failed', 'service_error'
    if sample.get('error_stage') == 'dns' or tcp_failure == 'dns_error':
        return 'dns_error', 'dns_error'
    if status is None and tcp_failure in ('proxy_error', 'proxy_timeout'):
        return ('timeout' if tcp_failure == 'proxy_timeout' else 'failed'), tcp_failure
    if error in ('TimeoutError', 'ConnectTimeout', 'ReadTimeout', 'WriteTimeout', 'PoolTimeout'):
        return 'timeout', 'unknown'
    # A reset, truncated body or TLS failure can occur after a valid status
    # or inside a tunnel. Neither proves an endpoint or service failure.
    return 'failed', 'unknown'


def _deferred(limiter):
    reason = {'LOCAL_NETWORK_UNAVAILABLE': 'network_down', 'NETWORK_UNCERTAIN': 'network_uncertain',
              'LOCAL_RESOLVER_BUSY': 'unavailable'}.get(
        limiter.backoff.get('stop_reason'), 'target_unavailable')
    return reason, None, None, reason, 0, None


def _network_down(limiter, cause=None):
    """Stop admission without cancelling other checks or replacing a service hold."""
    if isinstance(limiter, engine.Rate):
        if limiter.backoff:
            return _deferred(limiter)
        try:
            limiter.network_down()
        except engine.MeasurementDeferred:
            resource = engine.local_resource(cause)
            if resource and limiter.backoff.get('stop_reason') == 'LOCAL_NETWORK_UNAVAILABLE':
                limiter.backoff['local_resource'] = resource
            return _deferred(limiter)
    return 'network_down', None, None, 'network_down', 0, None


class _Measurement(tuple):
    """Preserve the six public result fields and attach optional measured evidence."""
    reference_status = None
    reference_encoding = None
    https_connect = None
    service_tls = None
    country_evidence = None
    lesson = None
    no_reply = False
    cert_forged = False


async def _check_cert_forgery(store, access, endpoint, config, limiter, address, *, latency_ms=None) -> bool:
    """Check witness sites once for a passing private HTTPS check."""
    if ('_manual_ca' in config or 'ipv6_pin' in config['targets'][0]
            or not config['targets'][0]['url'].lower().startswith('https://')
            or config.get('check_certificates') is False
            or private_client is not _REAL_PRIVATE_CLIENT):
        return False
    if access.mode != vaults.MODE_NONE:
        with store.resolve(access.id, access_revision=access.access_revision) as resolved:
            creds = vaults.transport_credentials(access, resolved, scheme=endpoint.scheme)
    else:
        creds = None
    return await engine.check_cert_forgery(
        endpoint.canonical, config, limiter,
        credentials=creds, connect_address=address, latency_ms=latency_ms)


async def check_one(store, access, endpoint, config, limiter, rules, *, countries=None, exit_observer=None,
                    check_certificates=False):
    if 'reference_pair' in config['targets'][0]:
        from . import pair as personal_pair
        return await personal_pair.measure(store, access, endpoint, config, limiter, rules,
                                           check_certificates=check_certificates)
    return await _single(store, access, endpoint, config, limiter, rules,
                         countries=countries, exit_observer=exit_observer,
                         check_certificates=check_certificates)


async def _single(store, access, endpoint, config, limiter, rules, *, countries=None, exit_observer=None,
                  address=None, share_address=False, check_certificates=False):
    country = family = None
    target = config['targets'][0]
    bound = '_manual_ca' in config
    if bound:
        require_current_ca(config)
    elif '_personal_ca_id' in target:
        raise ValueError('invalid_target_tls')
    observe_exit = config.get('exit_lookup') is True and target['url'].lower().startswith('https://')

    def observe(body):
        nonlocal country, family
        if target.get('_family_pair') is True:
            from . import check_ipv6 as personal_check_ipv6
            family = personal_check_ipv6.peer_family(body)
            if family is not None:
                return
        notify = (lambda packed: exit_observer(access.id, packed)) if exit_observer is not None else None
        country, family = echo_facts(body, countries, observer=notify)

    if rules.match(endpoint.canonical):
        return 'blocked', None, None, 'local_denied', 0, None
    rate = limiter if isinstance(limiter, engine.Rate) and limiter.control is not None else None
    try:
        if address is None:
            async with asyncio.timeout(config['connect_timeout']), _until_pause(rate if endpoint.is_hostname else None):
                address = await _check_address(endpoint, limiter)
        def recheck():
            limiter.check()
            if bound:
                require_current_ca(config)

        address = personal_dial.select(endpoint, address, rules, recheck)
        if address is None:
            return 'blocked', None, None, 'local_denied', 0, None
    except _ResolverBusy:
        # No DNS attempt took place. Preserve the selection and let open
        # streams finish, without claiming an outage or a proxy failure.
        if not limiter.backoff:
            limiter.backoff = {'stop_reason': 'LOCAL_RESOLVER_BUSY'}
            limiter.control.pause()
            limiter.want_reached()
        return _deferred(limiter)
    except engine.MeasurementDeferred:
        return _deferred(limiter)
    except OSError as exc:
        if rate is not None and rate.backoff:
            return _deferred(rate)
        if (local := engine.local_os_error(exc)) is not None:
            return _network_down(limiter, local)
        measurement = _Measurement(('dns_error', None, None, 'dns_error', 0, None))
        measurement.no_reply = isinstance(exc, TimeoutError) or (
            isinstance(exc, socket.gaierror) and exc.errno == socket.EAI_AGAIN)
        return measurement
    except ValueError:
        return 'blocked', None, None, 'local_denied', 0, None
    # HTTPX uses ConnectError and ConnectTimeout for TLS as well as TCP.
    # Track just this request's proxy dial. Never retain trace payloads,
    # which can include credentials during SOCKS negotiation.
    connecting = False
    tcp_failure = None
    local_failure = False

    async def trace(event, info):
        nonlocal connecting, tcp_failure, local_failure
        if bound and event.endswith(('.connect_tcp.started', '.start_tls.started')):
            # HTTPX dispatch can wait for pacing after the initial client hooks.
            # No trace payload or upstream credential enters the approval record.
            require_current_ca(config)
        # HTTPcore can drop the OS cause when reraising a transport error.
        # Keep just the signal and close admission before transport cleanup.
        if (event.endswith('.failed') and not event.endswith(('.close.failed', '.response_closed.failed'))
                and (local := engine.local_os_error(info.get('exception'))) is not None):
            local_failure = True
            _network_down(limiter, local)
        if event.endswith('.connect_tcp.started'):
            connecting = info.get('host') in (endpoint.host, address) and info.get('port') == endpoint.port
            tcp_failure = None
        elif event.endswith('.connect_tcp.complete'):
            connecting = False
        elif connecting and event.endswith('.connect_tcp.failed'):
            tcp_failure = _tcp_failure(info.get('exception'))
            connecting = False

    async def watch(request):
        request.extensions.setdefault('trace', trace)

    reference = content_reference(config)
    encoding = None
    cert_forged = False

    async def observe_encoding(response):
        # Record only a fixed category. The existing bounded reader still
        # owns the stream, decoding, framing checks and final comparison.
        nonlocal encoding
        if response.status_code == 200:
            coding = response.headers.get('content-encoding', 'identity').strip(' \t').lower()
            encoding = coding if coding in ('identity', 'gzip', 'deflate') else 'unsupported'

    try:
        with store.resolve(access.id, access_revision=access.access_revision) as resolved:
            def client(proxy, settings):
                if proxy != endpoint.canonical:
                    raise ValueError('unexpected endpoint')
                auth = resolved.auth if access.mode != vaults.MODE_NONE else None
                # Keep the run handle local to this transport, outside the saved profile.
                instance = private_client(endpoint, address, auth, dict(settings, _private_rate=rate))
                instance.event_hooks['request'].append(watch)
                if reference is not None:
                    instance.event_hooks['response'].append(observe_encoding)
                return instance

            extra = {'content_reference': reference} if reference is not None else {}
            sample = await engine.request_once(endpoint.canonical, target, config,
                                               limiter, client_factory=client,
                                               body_observer=observe if observe_exit else None, **extra)
            if bound:
                # The engine catches transport exceptions as failed samples.
                # Revocation must instead stop the batch before recording one.
                require_current_ca(config)
            if local_failure:
                return _network_down(limiter)
            if (check_certificates and not bound and 'ipv6_pin' not in target
                    and _outcome(sample, access.mode, target, tcp_failure)[0] == 'passed'):
                cert_forged = await _check_cert_forgery(
                    store, access, endpoint, config, limiter, address, latency_ms=sample.get('ms'))
            # Preserve the last completed evidence during an outage, even
            # when the reference service gave no explicit Retry-After.
            refusal = sample.get('proxy_status') or sample.get('status')
            if extra and refusal in (429, 503) and isinstance(limiter, engine.Rate):
                previous = limiter.backoff
                try:
                    limiter.defer(target, refusal, {}, require_pause=True)
                finally:
                    # Reference checks retain their existing pause policy.
                    # Attribute a new pause to the peer that sent the reply.
                    if sample.get('proxy_status') and limiter.backoff is not previous:
                        limiter.backoff['proxy_status'] = refusal
    except vaults.SecretError:
        return 'vault_locked', None, None, 'vault_locked', 0, None
    except engine.MeasurementDeferred:
        return _deferred(limiter)
    except (OSError, httpx.TransportError) as exc:
        if (local := engine.local_os_error(exc)) is not None:
            return _network_down(limiter, local)
        raise
    if isinstance(address, personal_dial.Route) and address.used_other and tcp_failure == 'proxy_error':
        # The first address could not be reached from this network. Do not
        # quarantine a whole account on a refusal from the other family.
        tcp_failure = 'unknown'
    status, observation = _outcome(sample, access.mode, target, tcp_failure)
    if status != 'passed':
        country = family = None
    evidence = country if isinstance(country, Evidence) else None
    if evidence:
        country = evidence.country
    measurement = _Measurement((status, sample.get('ms'), country, observation, sample.get('bytes') or 0, family))
    # A plain HTTP proxy can originate a gateway error itself. Count only
    # target replies inside verified TLS, never errors negotiating the tunnel.
    if observation == 'service_error' and target['url'].lower().startswith('https://'):
        measurement.target_refusal = http_outcomes.temporary_refusal(sample)
    # A refused TCP dial, rejected tunnel, TLS error or partial HTTP reply
    # must not contribute to a streak of silent endpoints.
    wire = sample.get('wire') or {}
    measurement.no_reply = (
        observation in ('proxy_timeout', 'unknown', 'dns_error')
        and not sample.get('bytes') and sample.get('status') is None
        and not sample.get('proxy_status') and not sample.get('socks5_rep')
        and not wire.get('status') and not wire.get('selection')
        and (tcp_failure in ('proxy_timeout', 'unknown', 'dns_error')
             or sample.get('error') in ('TimeoutError', 'ConnectTimeout', 'ReadTimeout', 'WriteTimeout'))
    )
    from ..checks.wire_report import private_sample
    # Only companion GETs in this same check may reuse the pinned address.
    if share_address and status == 'passed':
        measurement.proxy_address = address.address if isinstance(address, personal_dial.Route) else address
    measurement.lesson = private_sample(sample, endpoint.scheme, target['url'].partition(':')[0].lower())
    if (status == 'passed' and not bound and sample.get('tls_verified') is True
            and not sample.get('budget_limited') and sample.get('socks5_rep') is None
            and sample.get('error_stage') is None and access.mode != vaults.MODE_NONE):
        measurement.service_tls = sample.get('tls_binding')
    measurement.country_evidence = evidence
    measurement.reference_status = sample.get('reference_status')
    measurement.reference_encoding = encoding
    measurement.cert_forged = bool(cert_forged)
    # Only an actual HTTPS response through an HTTP proxy proves CONNECT.
    # A rejected proxy handshake does not have a target status.
    if (endpoint.scheme in ('http', 'https') and target['url'].lower().startswith('https://')
            and type(sample.get('status')) is int
            and (sample['status'] != 407 or observation == 'service_error')
            and sample.get('proxy_status') is None):
        measurement.https_connect = True
    return measurement
