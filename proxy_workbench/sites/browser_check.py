"""Optional Playwright browser readiness check for the operator's own HTTPS site.

Checks one JS-rendered page of a site the operator owns and explicitly confirms,
sequentially through 1..50 explicitly chosen ``127.0.0.1`` Workbench group ports.
Each port runs in a fresh isolated browser context with no personal profiles,
exact single-origin enforcement, blocked iframes/downloads/third-party requests/
third-party redirects/WebSockets, mandatory TLS verification, and immediate stop
on HTTP 429 or service refusal (401/403/407/451).

Playwright is optional and imported lazily only when executing a real browser
check. The default report records counts, HTTP status, JS DOM readiness,
latency and static reason codes. Opt-in redirect traces include same-origin
paths. Treat the resulting file as private.
"""
from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass, replace
import hmac
import json
import math
from pathlib import Path
import re
import secrets
import sys
import time
from urllib.parse import urljoin, urlsplit

from proxy_workbench.proxies.own import owned_chain
from proxy_workbench.proxies.checks import engine as proxytool
from .regions import qa as region_qa
from .regions.redirect_compare import write_new_file


SCHEMA = 'browser-check/1'
HOST = '127.0.0.1'
MIN_PORTS = 1
MAX_PORTS = 50
DEFAULT_TIMEOUT_S = 15.0
MIN_TIMEOUT_S = 1.0
MAX_TIMEOUT_S = 60.0
DEFAULT_TOTAL_TIMEOUT_S = 180.0
MIN_TOTAL_TIMEOUT_S = 5.0
MAX_TOTAL_TIMEOUT_S = 600.0
DEFAULT_MAX_REQUESTS = 40
MIN_MAX_REQUESTS = 1
MAX_MAX_REQUESTS = 100
MAX_REDIRECTS = 5
DEFAULT_DELAY_MS = 250
MIN_DELAY_MS = 0
MAX_DELAY_MS = 5000
CHANNELS = ('chrome', 'chromium')
VIEWPORTS = ('desktop', 'phone', 'mobile')
READY_STATES = ('visible', 'attached')

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_INPUT = 2

REFUSAL_STATUSES = frozenset({401, 403, 407, 451})
RATE_LIMIT_STATUS = 429
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})

PLAYWRIGHT_INSTRUCTIONS = (
    'Playwright is optional and not installed automatically. '
    'To run browser-check manually in your environment: '
    '1) python -m pip install playwright; '
    '2) either use installed Google Chrome with --channel chrome, '
    'or run python -m playwright install chromium and pass --channel chromium.'
)

_LABEL = re.compile(r'(?!-)[a-z0-9-]{1,63}(?<!-)')
_HEADER_ONLY_SELECTORS = frozenset({'title', 'head', 'meta', 'link', 'script', 'style', 'html', '*'})
_HEADER_ONLY_PREFIXES = ('head ', 'head>', 'head+', 'head~')

_REASONS = {
    # Input / environment errors
    'invalid_arguments': 'Invalid command-line arguments.',
    'invalid_owned_chain': 'Review the exact owned HTTPS pages and public IPv4 pins for all hosts including echo.',
    'chain_confirmation': 'Repeat --confirm-chain HOST=IP for every pinned hostname and confirm your echo and exits.',
    'invalid_domain': 'Domain must be a single bare domain name without scheme, port, path, wildcard or IP.',
    'invalid_url': 'Target URL must be a valid HTTPS URL without credentials or fragment.',
    'url_not_https': 'Target URL must use https://.',
    'domain_mismatch': 'Target URL host must match the single allowed domain exactly.',
    'ownership_confirmation_required': 'Explicit site ownership confirmation (--confirm-owner) is required.',
    'ownership_confirmation_mismatch': 'Ownership confirmation must match the allowed domain exactly.',
    'invalid_ports': f'Provide {MIN_PORTS}..{MAX_PORTS} local loopback port numbers.',
    'too_many_ports': f'At most {MAX_PORTS} ports are allowed per run.',
    'duplicate_port': 'Duplicate port numbers are not allowed.',
    'host_not_loopback': 'Only local loopback ports are allowed.',
    'remote_proxy_forbidden': 'Remote proxy URLs and credentials are forbidden; use local loopback ports only.',
    'ports_and_profile_conflict': 'Specify either --port or --profile, not both.',
    'profile_missing': 'Profile file is missing or not a regular file.',
    'invalid_profile': 'Profile JSON is invalid.',
    'group_ports_missing': 'group-ports.json was not found in the specified data folder.',
    'group_ports_invalid': 'group-ports.json in the specified data folder is invalid.',
    'port_not_in_group_ports': 'One or more ports are not present in group-ports.json.',
    'group_country_differs': 'A profile entry country does not match group-ports.json.',
    'invalid_selector': 'Ready selector must be a valid non-empty DOM selector.',
    'header_only_selector_forbidden': 'Page title/head/document-root selectors are forbidden; wait for a post-JS DOM element.',
    'invalid_ready_text': 'Ready text must be non-empty printable text up to 200 characters.',
    'invalid_owner_meta': 'Expected owner meta token must be non-empty printable text up to 128 characters.',
    'invalid_timeout': f'Per-port timeout must be {MIN_TIMEOUT_S}..{MAX_TIMEOUT_S} seconds.',
    'invalid_total_timeout': f'Total timeout must be {MIN_TOTAL_TIMEOUT_S}..{MAX_TOTAL_TIMEOUT_S} seconds.',
    'invalid_max_requests': f'Max requests per port must be {MIN_MAX_REQUESTS}..{MAX_MAX_REQUESTS}.',
    'invalid_delay': f'Delay between ports must be {MIN_DELAY_MS}..{MAX_DELAY_MS} ms.',
    'invalid_channel': 'Browser channel must be chrome or chromium.',
    'invalid_ready_state': 'Ready state must be visible or attached.',
    'invalid_output': 'Output path must be a new regular file in an existing directory.',
    'output_exists': 'Output file already exists; choose a new path.',
    'output_write_failed': 'Failed to write output file.',
    'playwright_missing': 'Playwright with WebSocket interception is required.',
    'browser_missing': 'Required Chrome or Chromium browser executable is not installed.',
    'browser_launch_failed': 'Browser failed to launch.',
    'browser_check_failed': 'The browser session failed. No further ports were checked.',
    # Per-port check results
    'ok': 'HTTPS response received and JS DOM readiness marker satisfied.',
    'port_closed': 'Nothing is listening on the local group port.',
    'proxy_failed': 'Local group port proxy connection failed.',
    'tunnel_failed': 'Local group port refused or failed the HTTPS CONNECT tunnel.',
    'proxy_auth_required': 'Local group port requested proxy authentication.',
    'tls_failed': 'TLS certificate or handshake verification failed.',
    'dns_failed': 'Target name resolution failed inside the browser route.',
    'connection_refused': 'Target connection was refused.',
    'connection_reset': 'Connection was reset or closed unexpectedly.',
    'network_error': 'Browser navigation failed due to a network error.',
    'navigation_timeout': 'Initial page navigation timed out.',
    'dom_timeout': 'HTTP succeeded, but the JS DOM readiness marker did not appear in time.',
    'third_party_redirect': 'Redirect to another origin was blocked.',
    'unapproved_redirect': 'The redirect did not match a reviewed HTTPS page.',
    'redirect_limit': f'Exceeded the same-origin redirect limit ({MAX_REDIRECTS}).',
    'download_blocked': 'File download response was blocked.',
    'request_limit': 'Exceeded the per-port same-origin request budget.',
    'navigation_blocked': 'Navigation was blocked by origin or frame policy.',
    'no_response': 'No HTTP response was received.',
    'http_error': 'Target returned an HTTP error status.',
    'unexpected_redirect': 'Target returned an unhandled redirect status.',
    'rate_limited': 'Target returned HTTP 429; remaining ports were stopped.',
    'service_refused': 'Target refused access (401/403/407/451); remaining ports were stopped.',
    'ownership_unverified': 'Expected owner meta tag was missing or mismatched; remaining ports were stopped.',
    'dom_check_failed': 'Waiting for the JS DOM readiness marker failed.',
    'stopped_after_rate_limit': 'Skipped because an earlier port received HTTP 429.',
    'stopped_after_refusal': 'Skipped because an earlier port was refused by the service.',
    'stopped_after_ownership_failure': 'Skipped because site ownership verification failed.',
    'stopped_after_selector_error': 'Skipped because the DOM ready selector was rejected by the browser.',
    'total_timeout': 'Skipped because the overall run timeout was reached.',
}


class BrowserCheckError(ValueError):
    """Configuration or prerequisite error with a fixed static code and reason."""

    def __init__(self, code, *, instruction=None):
        self.code = code
        self.reason = _REASONS[code]
        self.instruction = instruction
        super().__init__(code)


@dataclass(frozen=True)
class CheckedConfig:
    target_url: str
    domain: str
    origin: tuple[str, str, int]
    ports: tuple[int, ...]
    ready_selector: str
    ready_text: str | None
    ready_state: str
    owner_meta: str | None
    timeout: float
    total_timeout: float
    max_requests: int
    delay_ms: int
    channel: str
    allow_http_invalid: bool = False
    viewport: str = 'desktop'
    chain: owned_chain.OwnedChain | None = None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise BrowserCheckError('invalid_arguments')


def _has_control(text):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


def _is_finite_number(value, low, high):
    return (
        isinstance(value, (int, float))
        and type(value) is not bool
        and (type(value) is int or math.isfinite(value))
        and low <= value <= high
    )


def _is_int(value, low, high):
    return type(value) is int and low <= value <= high


def normalize_domain(value):
    """Validate and normalize a single bare domain name (no scheme, port, path, wildcard or IP)."""
    if not isinstance(value, str) or _has_control(value):
        raise BrowserCheckError('invalid_domain')
    text = value.strip().rstrip('.').lower()
    if not text or any(ch in text for ch in '/:@?#*[] \t'):
        raise BrowserCheckError('invalid_domain')
    try:
        ascii_host = text.encode('idna').decode('ascii').lower()
    except UnicodeError:
        raise BrowserCheckError('invalid_domain') from None
    if (proxytool._source_ip_literal(ascii_host) is not None
            or proxytool._is_blocked_source_hostname(ascii_host)
            or ascii_host.endswith(('.private', '.localdomain', '.corp', '.home', '.intranet', '.arpa', '.onion'))
            or not ascii_host.rsplit('.', 1)[-1][:1].isalpha()):
        raise BrowserCheckError('invalid_domain')
    labels = ascii_host.split('.')
    if len(ascii_host) > 253 or len(labels) < 2 or not all(_LABEL.fullmatch(label) for label in labels):
        raise BrowserCheckError('invalid_domain')
    return ascii_host


def _origin_of(url, *, allow_http_invalid=False):
    if not isinstance(url, str) or not url or _has_control(url) or '\\' in url:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if (parts.username is not None or parts.password is not None or not parts.hostname
            or parts.hostname.endswith('.') or not parts.hostname.isascii()):
        return None
    scheme = parts.scheme.lower()
    if scheme not in ('https', 'http'):
        return None
    try:
        host = normalize_domain(parts.hostname)
    except BrowserCheckError:
        return None
    if scheme == 'http' and not (allow_http_invalid and host.endswith('.invalid')):
        return None
    try:
        port = parts.port
    except ValueError:
        return None
    if port is not None and not 1 <= port <= 65535:
        return None
    effective_port = port if port is not None else (443 if scheme == 'https' else 80)
    return (scheme, host, effective_port)


def parse_target_url(url, domain, *, _allow_test_http_invalid=False):
    """Validate an explicit HTTPS URL matching ``domain`` strictly (exact host, no subdomains)."""
    if not isinstance(url, str) or not url or url != url.strip() or len(url) > 2048 or _has_control(url):
        raise BrowserCheckError('invalid_url')
    try:
        parts = urlsplit(url)
    except ValueError:
        raise BrowserCheckError('invalid_url') from None
    if (any(ch.isspace() for ch in url) or '\\' in url or '#' in url
            or parts.netloc.endswith(':') or not url.isprintable()):
        raise BrowserCheckError('invalid_url')
    scheme = parts.scheme.lower()
    if not scheme or not parts.hostname:
        raise BrowserCheckError('invalid_url')
    if parts.username is not None or parts.password is not None or parts.fragment:
        raise BrowserCheckError('invalid_url')
    try:
        raw_port = parts.port
    except ValueError:
        raise BrowserCheckError('invalid_url') from None
    if raw_port is not None and not 1 <= raw_port <= 65535:
        raise BrowserCheckError('invalid_url')
    try:
        url_host = normalize_domain(parts.hostname)
    except BrowserCheckError:
        raise BrowserCheckError('invalid_url') from None
    if scheme == 'https':
        pass
    elif _allow_test_http_invalid and scheme == 'http' and domain.endswith('.invalid') and url_host.endswith('.invalid'):
        pass
    else:
        raise BrowserCheckError('url_not_https')
    if url_host != domain:
        raise BrowserCheckError('domain_mismatch')
    effective_port = raw_port if raw_port is not None else (443 if scheme == 'https' else 80)
    # Navigate to the very same ASCII host that was approved. Browsers and
    # Python can otherwise apply different Unicode host mappings.
    authority = url_host if raw_port is None else f'{url_host}:{raw_port}'
    return parts._replace(netloc=authority).geturl(), (scheme, url_host, effective_port)


def validate_ownership(domain, confirm_owner, owner_meta=None):
    """Require explicit domain-matching ownership confirmation and optional owner meta token."""
    if not isinstance(confirm_owner, str) or not confirm_owner.strip():
        raise BrowserCheckError('ownership_confirmation_required')
    try:
        confirmed = normalize_domain(confirm_owner)
    except BrowserCheckError:
        raise BrowserCheckError('ownership_confirmation_mismatch') from None
    if confirmed != domain:
        raise BrowserCheckError('ownership_confirmation_mismatch')
    if owner_meta is not None:
        if (
            not isinstance(owner_meta, str)
            or not owner_meta.strip()
            or len(owner_meta) > 128
            or not owner_meta.isprintable()
        ):
            raise BrowserCheckError('invalid_owner_meta')
    return owner_meta


def validate_ready_spec(selector, ready_text=None, ready_state='visible'):
    """Require a meaningful post-JS DOM readiness selector (never a bare header/title)."""
    if not isinstance(selector, str) or _has_control(selector):
        raise BrowserCheckError('invalid_selector')
    cleaned = selector.strip()
    if not cleaned or len(cleaned) > 256 or not cleaned.isprintable():
        raise BrowserCheckError('invalid_selector')
    normalized = ' '.join(cleaned.lower().split())
    if normalized.startswith(('xpath=', 'text=', 'css=', '//', '..')) or '>>' in normalized:
        raise BrowserCheckError('invalid_selector')
    if normalized in _HEADER_ONLY_SELECTORS or normalized.startswith(_HEADER_ONLY_PREFIXES):
        raise BrowserCheckError('header_only_selector_forbidden')
    if ready_text is not None:
        if (
            not isinstance(ready_text, str)
            or not ready_text.strip()
            or len(ready_text) > 200
            or _has_control(ready_text)
            or not ready_text.isprintable()
        ):
            raise BrowserCheckError('invalid_ready_text')
    if ready_state not in READY_STATES:
        raise BrowserCheckError('invalid_ready_state')
    return cleaned, ready_text, ready_state


def _parse_single_port(item):
    if type(item) is int:
        port = item
    elif isinstance(item, str):
        text = item.strip()
        if not text or _has_control(text):
            raise BrowserCheckError('invalid_ports')
        if '://' in text or '@' in text:
            raise BrowserCheckError('remote_proxy_forbidden')
        if ':' in text:
            host_part, port_part = text.rsplit(':', 1)
            if host_part != HOST:
                raise BrowserCheckError('host_not_loopback')
            text = port_part
        if not (len(text) <= 5 and text.isascii() and text.isdecimal()):
            raise BrowserCheckError('invalid_ports')
        port = int(text)
    else:
        raise BrowserCheckError('invalid_ports')
    if not 1 <= port <= 65535:
        raise BrowserCheckError('invalid_ports')
    return port


def parse_ports(raw_ports=None, profile_path=None, data_dir=None):
    """Validate 1..50 explicit ``127.0.0.1`` ports (from ``--port`` or ``--profile``) and optional ``group-ports.json``."""
    has_ports = raw_ports is not None and (not isinstance(raw_ports, Sequence) or len(raw_ports) > 0)
    has_profile = profile_path is not None
    if has_ports and has_profile:
        raise BrowserCheckError('ports_and_profile_conflict')
    if not has_ports and not has_profile:
        raise BrowserCheckError('invalid_ports')

    entries = None
    if has_ports:
        if isinstance(raw_ports, (str, bytes)) or not isinstance(raw_ports, Sequence):
            raise BrowserCheckError('invalid_ports')
        if len(raw_ports) > MAX_PORTS:
            raise BrowserCheckError('too_many_ports')
        ports = []
        seen = set()
        for item in raw_ports:
            port = _parse_single_port(item)
            if port in seen:
                raise BrowserCheckError('duplicate_port')
            seen.add(port)
            ports.append(port)
        ports_tuple = tuple(ports)
    else:
        if not isinstance(profile_path, (str, Path)) or not str(profile_path).strip():
            raise BrowserCheckError('profile_missing')
        try:
            entries = region_qa.load_profile(Path(profile_path).expanduser())
        except region_qa.RegionQAError as exc:
            mapped = {
                'host_not_loopback': 'host_not_loopback',
                'profile_missing': 'profile_missing',
                'duplicate_entry': 'duplicate_port',
            }.get(exc.code, 'invalid_profile')
            raise BrowserCheckError(mapped) from None
        except (OSError, RuntimeError, ValueError):
            raise BrowserCheckError('invalid_profile') from None
        if len(entries) > MAX_PORTS:
            raise BrowserCheckError('too_many_ports')
        ports_tuple = tuple(entry.port for entry in entries)

    if data_dir is not None:
        if not isinstance(data_dir, (str, Path)) or not str(data_dir).strip():
            raise BrowserCheckError('group_ports_missing')
        try:
            groups = region_qa.configured_groups(Path(data_dir).expanduser())
        except region_qa.RegionQAError as exc:
            mapped = 'group_ports_missing' if exc.code == 'group_ports_missing' else 'group_ports_invalid'
            raise BrowserCheckError(mapped) from None
        except (OSError, RuntimeError, ValueError):
            raise BrowserCheckError('group_ports_invalid') from None
        if entries is not None:
            for entry in entries:
                if entry.port not in groups:
                    raise BrowserCheckError('port_not_in_group_ports')
                if groups[entry.port] != entry.country:
                    raise BrowserCheckError('group_country_differs')
        else:
            for port in ports_tuple:
                if port not in groups:
                    raise BrowserCheckError('port_not_in_group_ports')

    return ports_tuple


def validate_config(
    *,
    url,
    domain,
    confirm_owner,
    ready_selector,
    ports=None,
    profile=None,
    data=None,
    ready_text=None,
    ready_state='visible',
    owner_meta=None,
    timeout=DEFAULT_TIMEOUT_S,
    total_timeout=DEFAULT_TOTAL_TIMEOUT_S,
    max_requests=DEFAULT_MAX_REQUESTS,
    delay_ms=DEFAULT_DELAY_MS,
    channel='chrome',
    viewport='desktop',
    _chain=None,
    _confirm_chain=(),
    _allow_test_http_invalid=False,
):
    """Validate all inputs before touching Playwright or opening any socket."""
    norm_domain = normalize_domain(domain)
    target_url, origin = parse_target_url(
        url, norm_domain, _allow_test_http_invalid=_allow_test_http_invalid
    )
    meta_token = validate_ownership(norm_domain, confirm_owner, owner_meta)
    if _chain is not None and (
        _allow_test_http_invalid or not isinstance(_chain, owned_chain.OwnedChain)
        or not owned_chain.confirmed(_chain, target_url, _chain.echo, _confirm_chain)
    ):
        raise BrowserCheckError('chain_confirmation')
    selector, text, state = validate_ready_spec(ready_selector, ready_text, ready_state)
    port_list = parse_ports(ports, profile, data)
    if not _is_finite_number(timeout, MIN_TIMEOUT_S, MAX_TIMEOUT_S):
        raise BrowserCheckError('invalid_timeout')
    if not _is_finite_number(total_timeout, MIN_TOTAL_TIMEOUT_S, MAX_TOTAL_TIMEOUT_S):
        raise BrowserCheckError('invalid_total_timeout')
    if not _is_int(max_requests, MIN_MAX_REQUESTS, MAX_MAX_REQUESTS):
        raise BrowserCheckError('invalid_max_requests')
    if not _is_int(delay_ms, MIN_DELAY_MS, MAX_DELAY_MS):
        raise BrowserCheckError('invalid_delay')
    if channel not in CHANNELS:
        raise BrowserCheckError('invalid_channel')
    if viewport not in VIEWPORTS:
        raise BrowserCheckError('invalid_arguments')
    return CheckedConfig(
        target_url=target_url,
        domain=norm_domain,
        origin=origin,
        ports=port_list,
        ready_selector=selector,
        ready_text=text,
        ready_state=state,
        owner_meta=meta_token,
        timeout=float(timeout),
        total_timeout=float(total_timeout),
        max_requests=max_requests,
        delay_ms=delay_ms,
        channel=channel,
        viewport=viewport,
        chain=_chain,
        allow_http_invalid=bool(_allow_test_http_invalid and norm_domain.endswith('.invalid')),
    )


def _blank_blocked():
    return {
        'third_party': 0,
        'iframe': 0,
        'method': 0,
        'download': 0,
        'redirect': 0,
        'websocket': 0,
        'request_limit': 0,
    }


def _slot_result(
    slot,
    *,
    status,
    code,
    http_reached=False,
    http_ok=False,
    http_status=None,
    http_latency_ms=None,
    dom_checked=False,
    dom_ready=False,
    dom_latency_ms=None,
    latency_ms=None,
    network_error=False,
    timed_out=False,
    blocked=None,
):
    return {
        'slot': slot,
        'status': status,
        'code': code,
        'reason': _REASONS[code],
        'http': {
            'reached': http_reached,
            'ok': http_ok,
            'status': http_status,
            'latency_ms': http_latency_ms,
        },
        'dom': {
            'checked': dom_checked,
            'ready': dom_ready,
            'latency_ms': dom_latency_ms,
        },
        'latency_ms': latency_ms,
        'network_error': network_error,
        'timed_out': timed_out,
        'blocked': dict(blocked) if blocked is not None else _blank_blocked(),
    }


def _classify_navigation_error(message):
    upper = (message or '').upper()
    if any(token in upper for token in ('ERR_CERT_', 'ERR_SSL_', 'ERR_BAD_SSL_', 'SSL_')):
        return 'tls_failed'
    if 'ERR_PROXY_AUTH_' in upper or 'ERR_INVALID_AUTH_CREDENTIALS' in upper or 'HTTP 407' in upper:
        return 'proxy_auth_required'
    if 'ERR_TUNNEL_CONNECTION_FAILED' in upper:
        return 'tunnel_failed'
    if any(token in upper for token in ('ERR_PROXY_', 'ERR_NO_SUPPORTED_PROXIES', 'PROXY')):
        return 'proxy_failed'
    if any(token in upper for token in ('ERR_NAME_NOT_RESOLVED', 'ERR_NAME_RESOLUTION_FAILED')):
        return 'dns_failed'
    if 'ERR_CONNECTION_REFUSED' in upper:
        return 'connection_refused'
    if any(token in upper for token in ('ERR_CONNECTION_RESET', 'ERR_CONNECTION_CLOSED', 'ERR_CONNECTION_ABORTED')):
        return 'connection_reset'
    if 'ERR_BLOCKED_BY_CLIENT' in upper:
        return 'navigation_blocked'
    return 'network_error'


def _load_playwright():
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise BrowserCheckError('playwright_missing', instruction=PLAYWRIGHT_INSTRUCTIONS) from None
    return sync_playwright, PlaywrightError, PlaywrightTimeoutError


def _launch_browser(playwright, channel, timeout_s):
    options = {
        'headless': True,
        'timeout': max(1, int(timeout_s * 1000)),
        'proxy': {'server': 'http://per-context'},
        'args': [
            '--disable-background-networking',
            '--disable-sync',
            '--disable-quic',
            '--force-webrtc-ip-handling-policy=disable_non_proxied_udp',
            '--disable-component-update',
            '--no-first-run',
            '--no-default-browser-check',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
        ],
    }
    if channel == 'chrome':
        options['channel'] = 'chrome'
    try:
        return playwright.chromium.launch(**options)
    except Exception as exc:
        text = str(exc).lower()
        if any(marker in text for marker in ('executable', 'not found', 'doesn\'t exist', 'does not exist', 'channel')):
            raise BrowserCheckError('browser_missing', instruction=PLAYWRIGHT_INSTRUCTIONS) from None
        raise BrowserCheckError('browser_launch_failed') from None


_HIDDEN_PATH = '/[redacted]'
_TRACE_PART = re.compile(r'[A-Za-z0-9._~-]{1,32}')
_PRIVATE_PART = re.compile(
    r'(?:token|secret|password|passwd|session|bearer|auth|private|api[_-]?key|sig(nature)?|'
    r'reset|invite|credential|pwg_|pwk_|ghp_|sk-|[0-9]{6,}|[0-9a-f]{12,})', re.I)


def _safe_path(path):
    if (type(path) is not str or len(path) > 160 or not path.startswith('/') or '//' in path):
        return _HIDDEN_PATH
    parts = path.strip('/').split('/') if path != '/' else ()
    if any(not _TRACE_PART.fullmatch(part) or _PRIVATE_PART.search(part) or part in ('.','..')
           or len(part) >= 16 and any(c.isdigit() for c in part) for part in parts):
        return _HIDDEN_PATH
    return path


def _trace_path(url, config):
    if _origin_of(url, allow_http_invalid=config.allow_http_invalid) != config.origin:
        return None
    return _safe_path(urlsplit(url).path or '/')


def valid_redirect_trace(steps, *, chain_start=None):
    """Only import bounded, consistently ordered observations from the main document."""
    if type(steps) is not list or len(steps) > MAX_REDIRECTS + 1:
        return False
    fields = {'status', 'path', 'location'}
    if chain_start is not None:
        if chain_start != _safe_path(chain_start):
            return False
        fields.update(('page', 'next_page'))
        expected = owned_chain.START
        paths = {expected: chain_start}
    for i, step in enumerate(steps):
        if type(step) is not dict or set(step) != fields:
            return False
        code, path, location = step['status'], step['path'], step['location']
        if type(code) is not int or code not in REDIRECT_STATUSES or path != _safe_path(path):
            return False
        if location is not None and location != _safe_path(location):
            return False
        if i and steps[i-1]['location'] != path:
            return False
        if chain_start is not None:
            page, dest = step['page'], step['next_page']
            if (page != expected or path != paths.get(page)
                    or (dest is None) != (location is None)):
                return False
            if dest is not None and (
                type(dest) is not str or not owned_chain.PAGE_ID.fullmatch(dest)
                or paths.setdefault(dest, location) != location
            ):
                return False
            expected = dest
    return True


@dataclass
class _PageBudget:
    requests: int = 0
    redirects: int = 0
    next_page: str | None = None


def _check_one_port(browser, port, slot, config: CheckedConfig, timeout_s, PlaywrightError, PlaywrightTimeoutError, trace):
    """Run one isolated browser context check on a single ``127.0.0.1:port``."""
    start = time.monotonic()
    deadline = start + timeout_s
    blocked = _blank_blocked()
    if not region_qa.port_open(port, min(timeout_s, 2.0)):
        return _slot_result(slot, status='failed', code='port_closed', network_error=True, blocked=blocked)

    if config.origin[0] == 'https':
        from proxy_workbench.base.browser_origin import confirmed_origin
        if config.chain is not None:
            budget = _PageBudget()
            pins = dict(config.chain.pins)
            while True:
                # The previous context and its single-host listener are gone
                # before the next page is opened, even for sibling domains.
                with confirmed_origin(port, config.domain, 443, deadline, pin=pins[config.domain]) as local_port:
                    result = _browser_context(browser, local_port, slot, config, start, deadline, blocked,
                                              PlaywrightError, PlaywrightTimeoutError, trace, budget)
                target = budget.next_page
                if target is None or result['code'] != 'navigation_blocked':
                    return result
                if time.monotonic() >= deadline:
                    return _slot_result(slot, status='failed', code='navigation_timeout', timed_out=True, blocked=blocked)
                budget.next_page = None
                host = urlsplit(target).hostname
                config = replace(config, target_url=target, domain=host, origin=('https', host, 443))
        with confirmed_origin(port, config.origin[1], config.origin[2], deadline) as local_port:
            return _browser_context(browser, local_port, slot, config, start, deadline, blocked,
                                    PlaywrightError, PlaywrightTimeoutError, trace)
    # Only the internal loopback fixtures allow plaintext .invalid pages.
    return _browser_context(browser, port, slot, config, start, deadline, blocked,
                            PlaywrightError, PlaywrightTimeoutError, trace)


def _display_options(viewport):
    # Keep historical phone reports reproducible. Mobile is a different
    # input device class and must not be merged with a narrow desktop window.
    if viewport == 'phone':
        return {'viewport': {'width': 390, 'height': 844}}
    if viewport == 'mobile':
        size = {'width': 390, 'height': 844}
        return dict(viewport=size, screen=dict(size), is_mobile=True, has_touch=True, device_scale_factor=3)
    return {}


def _browser_context(browser, port, slot, config, start, deadline, blocked, PlaywrightError, PlaywrightTimeoutError,
                     trace, budget=None):
    if budget is None:
        budget = _PageBudget()
    main_block_reason = None
    main_block_status = None
    main_http_status = None
    refusal = None
    navigation_started = False

    context = browser.new_context(
        **_display_options(config.viewport),
        proxy={'server': f'http://{HOST}:{port}'},
        ignore_https_errors=False,
        accept_downloads=False,
        service_workers='block',
        permissions=[],
    )
    try:
        def on_websocket(ws):
            # Playwright 1.58 runs this callback on its dispatcher. A sync
            # close there waits for the very loop it blocks. Give close its
            # own greenlet, as Playwright does for HTTP route callbacks.
            from asyncio import Event
            from greenlet import greenlet

            blocked['websocket'] += 1
            closed = Event()

            def close():
                try:
                    ws.close()
                except PlaywrightError:
                    pass  # Context already closed.
                finally:
                    closed.set()

            greenlet(close).switch()
            # Playwright awaits the returned coroutine before simulating an
            # open connection. The page must only observe the close event.
            return closed.wait()

        if not hasattr(context, 'route_web_socket'):
            raise BrowserCheckError('playwright_missing', instruction=PLAYWRIGHT_INSTRUCTIONS)
        context.route_web_socket('**/*', on_websocket)

        def on_route(route):
            nonlocal main_block_reason, navigation_started
            if refusal or budget.next_page is not None or time.monotonic() >= deadline:
                route.abort('blockedbyclient')
                return
            request = route.request
            try:
                has_parent = request.frame != page.main_frame
            except PlaywrightError:
                has_parent = True
            if has_parent or request.resource_type in ('iframe', 'frame'):
                blocked['iframe'] += 1
                route.abort('blockedbyclient')
                return
            if request.method not in ('GET', 'HEAD') or request.post_data_buffer is not None:
                blocked['method'] += 1
                route.abort('blockedbyclient')
                return
            if request.resource_type == 'websocket':
                blocked['websocket'] += 1
                route.abort('blockedbyclient')
                return
            if _origin_of(request.url, allow_http_invalid=config.allow_http_invalid) != config.origin:
                blocked['third_party'] += 1
                if request.is_navigation_request() and main_block_reason is None:
                    main_block_reason = 'third_party_redirect'
                route.abort('blockedbyclient')
                return
            if request.is_navigation_request():
                if config.chain and (request.url != config.target_url or navigation_started):
                    main_block_reason = 'navigation_blocked'
                    route.abort('blockedbyclient')
                    return
                if navigation_started and request.redirected_from is None:
                    main_block_reason = 'navigation_blocked'
                    route.abort('blockedbyclient')
                    return
                navigation_started = True
            if budget.requests >= config.max_requests:
                blocked['request_limit'] += 1
                if request.is_navigation_request() and main_block_reason is None:
                    main_block_reason = 'request_limit'
                route.abort('blockedbyclient')
                return
            budget.requests += 1
            route.continue_()

        context.route('**/*', on_route)
        page = context.new_page()

        def on_popup(popup):
            if popup is not page:
                try:
                    popup.close()
                except Exception:
                    pass

        context.on('page', on_popup)

        def on_download(download):
            blocked['download'] += 1
            try:
                download.cancel()
            except Exception:
                pass

        page.on('download', on_download)

        cdp = context.new_cdp_session(page)
        frame_id = cdp.send('Page.getFrameTree')['frameTree']['frame']['id'] if trace is not None else None
        cdp.send('Fetch.enable', {'patterns': [{'urlPattern': '*', 'requestStage': 'Response'}]})

        def on_paused(event):
            nonlocal main_block_reason, main_block_status, main_http_status, refusal
            rid = event['requestId']
            if event.get('responseErrorReason'):
                try:
                    cdp.send('Fetch.continueResponse', {'requestId': rid})
                except Exception:
                    pass
                return
            status_code = event.get('responseStatusCode') or 0
            headers = {
                str(item.get('name', '')).lower(): str(item.get('value', ''))
                for item in event.get('responseHeaders', ())
            }
            is_doc = event.get('resourceType') == 'Document'
            step = None
            if (trace is not None and is_doc and event.get('frameId') == frame_id
                    and status_code in REDIRECT_STATUSES and len(trace) <= MAX_REDIRECTS):
                path = _trace_path(event['request']['url'], config)
                if path is not None and (not trace or trace[-1]['location'] == path):
                    step = dict(status=status_code, path=path, location=None)
                    if config.chain:
                        step.update(page=config.chain.page_id(config.target_url), next_page=None)
                    trace.append(step)
            if is_doc and status_code > 0:
                main_http_status = status_code
            if status_code in REFUSAL_STATUSES or status_code == RATE_LIMIT_STATUS:
                refusal = refusal or status_code
            if refusal:
                # A refusal from a subresource is final too. Do not execute
                # any response scripts or send follow-up requests.
                try:
                    cdp.send('Fetch.failRequest', {'requestId': rid, 'errorReason': 'BlockedByClient'})
                    page.close()
                except PlaywrightError:
                    pass
                return
            if status_code in REDIRECT_STATUSES:
                location = headers.get('location', '')
                try:
                    next_url = urljoin(event['request']['url'], location) if location else ''
                except ValueError:
                    next_url = ''
                if ('\\' in location or location.startswith('///') or _has_control(location)
                        or location != location.strip() or not location.isascii()
                        or sum(h['name'].lower() == 'location' for h in event['responseHeaders']) != 1):
                    next_url = ''
                next_origin = _origin_of(next_url, allow_http_invalid=config.allow_http_invalid)
                handoff = bool(config.chain and is_doc and step is not None and navigation_started
                               and main_block_reason is None and event['request']['url'] == config.target_url
                               and next_url in config.chain.pages
                               and headers.get('content-disposition', '').split(';', 1)[0].strip().lower() != 'attachment')
                if (not location or (config.chain and not handoff)
                        or (not handoff and next_origin != config.origin)):
                    blocked['redirect'] += 1
                    if is_doc and main_block_reason is None:
                        attached = headers.get('content-disposition', '').split(';', 1)[0].strip().lower() == 'attachment'
                        main_block_reason = ('download_blocked' if config.chain and attached else
                                             'unapproved_redirect' if config.chain else 'third_party_redirect')
                        main_block_status = status_code
                    try:
                        cdp.send('Fetch.failRequest', {'requestId': rid, 'errorReason': 'BlockedByClient'})
                    except Exception:
                        pass
                    return
                if step is not None:
                    if handoff:
                        step.update(location=_safe_path(urlsplit(next_url).path), next_page=config.chain.page_id(next_url))
                    else:
                        step['location'] = _trace_path(next_url, config)
                # Playwright's context route only sees the first request
                # of a redirect chain. Reserve the next hop before releasing it.
                if budget.requests >= config.max_requests:
                    blocked['request_limit'] += 1
                    if is_doc:
                        main_block_reason, main_block_status = 'request_limit', status_code
                    cdp.send('Fetch.failRequest', {'requestId': rid, 'errorReason': 'BlockedByClient'})
                    return
                budget.redirects += 1
                if budget.redirects > MAX_REDIRECTS:
                    blocked['redirect'] += 1
                    if is_doc and main_block_reason is None:
                        main_block_reason = 'redirect_limit'
                        main_block_status = status_code
                    try:
                        cdp.send('Fetch.failRequest', {'requestId': rid, 'errorReason': 'BlockedByClient'})
                    except Exception:
                        pass
                    return
                if handoff:
                    # Do not let Chromium follow the response. A fresh goto
                    # charges the next request, without cookies or a referrer.
                    main_block_reason, main_block_status = 'navigation_blocked', status_code
                    budget.next_page = next_url
                    cdp.send('Fetch.failRequest', {'requestId': rid, 'errorReason': 'BlockedByClient'})
                    return
                budget.requests += 1
            disposition = headers.get('content-disposition', '').split(';', 1)[0].strip().lower()
            if disposition == 'attachment':
                blocked['download'] += 1
                if is_doc and main_block_reason is None:
                    main_block_reason = 'download_blocked'
                    main_block_status = status_code
                try:
                    cdp.send('Fetch.failRequest', {'requestId': rid, 'errorReason': 'BlockedByClient'})
                except Exception:
                    pass
                return
            try:
                cdp.send('Fetch.continueResponse', {'requestId': rid})
            except Exception:
                pass

        cdp.on('Fetch.requestPaused', on_paused)

        timeout_ms = max(1, int((deadline - time.monotonic()) * 1000))
        if time.monotonic() >= deadline:
            return _slot_result(slot, status='failed', code='navigation_timeout', timed_out=True)
        try:
            response = page.goto(config.target_url, wait_until='domcontentloaded', timeout=timeout_ms)
        except PlaywrightTimeoutError:
            total_ms = int(round((time.monotonic() - start) * 1000))
            return _slot_result(
                slot, status='failed', code='navigation_timeout',
                latency_ms=total_ms, timed_out=True, blocked=blocked,
            )
        except PlaywrightError as exc:
            total_ms = int(round((time.monotonic() - start) * 1000))
            if main_block_reason is not None:
                is_net = main_block_reason not in ('third_party_redirect', 'unapproved_redirect', 'redirect_limit',
                                                   'download_blocked', 'request_limit', 'navigation_blocked')
                return _slot_result(
                    slot, status='failed', code=main_block_reason,
                    http_reached=main_block_status is not None,
                    http_ok=False, http_status=main_block_status,
                    http_latency_ms=total_ms if main_block_status is not None else None,
                    latency_ms=total_ms, network_error=is_net, blocked=blocked,
                )
            if main_http_status is not None and main_http_status >= 400:
                if main_http_status == RATE_LIMIT_STATUS:
                    return _slot_result(
                        slot, status='refused', code='rate_limited',
                        http_reached=True, http_ok=False, http_status=main_http_status,
                        http_latency_ms=total_ms, latency_ms=total_ms, blocked=blocked,
                    )
                if main_http_status in REFUSAL_STATUSES:
                    return _slot_result(
                        slot, status='refused', code='service_refused',
                        http_reached=True, http_ok=False, http_status=main_http_status,
                        http_latency_ms=total_ms, latency_ms=total_ms, blocked=blocked,
                    )
                return _slot_result(
                    slot, status='failed', code='http_error',
                    http_reached=True, http_ok=False, http_status=main_http_status,
                    http_latency_ms=total_ms, latency_ms=total_ms, blocked=blocked,
                )
            code = _classify_navigation_error(str(exc))
            return _slot_result(
                slot, status='failed', code=code,
                latency_ms=total_ms, network_error=(code != 'navigation_blocked'), blocked=blocked,
            )

        http_ms = int(round((time.monotonic() - start) * 1000))
        if response is None:
            return _slot_result(slot, status='failed', code='no_response', latency_ms=http_ms, network_error=True, blocked=blocked)

        http_status = response.status
        if http_status == RATE_LIMIT_STATUS:
            return _slot_result(
                slot, status='refused', code='rate_limited',
                http_reached=True, http_ok=False, http_status=http_status, http_latency_ms=http_ms,
                latency_ms=http_ms, blocked=blocked,
            )
        if http_status in REFUSAL_STATUSES:
            return _slot_result(
                slot, status='refused', code='service_refused',
                http_reached=True, http_ok=False, http_status=http_status, http_latency_ms=http_ms,
                latency_ms=http_ms, blocked=blocked,
            )
        if not 200 <= http_status < 300:
            code = 'unexpected_redirect' if 300 <= http_status < 400 else 'http_error'
            return _slot_result(
                slot, status='failed', code=code,
                http_reached=True, http_ok=False, http_status=http_status, http_latency_ms=http_ms,
                latency_ms=http_ms, blocked=blocked,
            )

        if _origin_of(page.url, allow_http_invalid=config.allow_http_invalid) != config.origin:
            return _slot_result(
                slot, status='failed', code='third_party_redirect',
                http_reached=True, http_ok=False, http_status=http_status, http_latency_ms=http_ms,
                latency_ms=http_ms, blocked=blocked,
            )

        if config.owner_meta is not None:
            meta_start = time.monotonic()
            remaining_ms = max(1, int((deadline - meta_start) * 1000))
            meta_locator = page.locator('meta[name="proxy-workbench-owner"]').first
            actual_meta = None
            try:
                if meta_locator.count() > 0:
                    actual_meta = meta_locator.get_attribute('content', timeout=min(remaining_ms, 2000))
            except PlaywrightError:
                actual_meta = None
            if not isinstance(actual_meta, str) or not hmac.compare_digest(
                    actual_meta.encode('utf-8'), config.owner_meta.encode('utf-8')):
                now_ms = int(round((time.monotonic() - start) * 1000))
                dom_ms = int(round((time.monotonic() - meta_start) * 1000))
                return _slot_result(
                    slot, status='failed', code='ownership_unverified',
                    http_reached=True, http_ok=True, http_status=http_status, http_latency_ms=http_ms,
                    dom_checked=True, dom_ready=False, dom_latency_ms=dom_ms,
                    latency_ms=now_ms, blocked=blocked,
                )

        dom_start = time.monotonic()
        remaining_ms = max(1, int((deadline - dom_start) * 1000))
        locator = page.locator('css=' + config.ready_selector)
        if config.ready_text is not None:
            locator = locator.filter(has_text=config.ready_text)
        locator = locator.first
        try:
            locator.wait_for(state=config.ready_state, timeout=remaining_ms)
            if not locator.evaluate(
                '''el => el.ownerDocument.body?.contains(el) && el !== el.ownerDocument.body
                    && !el.closest('title,meta,link,script,style,template,noscript')''',
                timeout=max(1, int((deadline - time.monotonic()) * 1000)),
            ):
                return _slot_result(slot, status='failed', code='invalid_selector',
                                    http_reached=True, http_ok=True, http_status=http_status, dom_checked=True)
        except PlaywrightTimeoutError:
            end_t = time.monotonic()
            if main_block_reason is not None:
                return _slot_result(
                    slot, status='failed', code=main_block_reason,
                    http_reached=True, http_ok=False, http_status=main_block_status or http_status,
                    http_latency_ms=http_ms, dom_checked=True, dom_ready=False,
                    dom_latency_ms=int(round((end_t - dom_start) * 1000)),
                    latency_ms=int(round((end_t - start) * 1000)), blocked=blocked,
                )
            return _slot_result(
                slot, status='failed', code='dom_timeout',
                http_reached=True, http_ok=True, http_status=http_status, http_latency_ms=http_ms,
                dom_checked=True, dom_ready=False, dom_latency_ms=int(round((end_t - dom_start) * 1000)),
                latency_ms=int(round((end_t - start) * 1000)), timed_out=True, blocked=blocked,
            )
        except PlaywrightError as exc:
            end_t = time.monotonic()
            text = str(exc).lower()
            code = 'invalid_selector' if any(w in text for w in ('selector', 'syntax', 'invalid', 'parse')) else 'dom_check_failed'
            return _slot_result(
                slot, status='failed', code=code,
                http_reached=True, http_ok=True, http_status=http_status, http_latency_ms=http_ms,
                dom_checked=True, dom_ready=False, dom_latency_ms=int(round((end_t - dom_start) * 1000)),
                latency_ms=int(round((end_t - start) * 1000)), blocked=blocked,
            )

        if main_block_reason:
            return _slot_result(slot, status='failed', code=main_block_reason, blocked=blocked)
        end_t = time.monotonic()
        if _origin_of(page.url, allow_http_invalid=config.allow_http_invalid) != config.origin:
            return _slot_result(
                slot, status='failed', code='third_party_redirect',
                http_reached=True, http_ok=False, http_status=http_status, http_latency_ms=http_ms,
                dom_checked=True, dom_ready=False, dom_latency_ms=int(round((end_t - dom_start) * 1000)),
                latency_ms=int(round((end_t - start) * 1000)), blocked=blocked,
            )

        return _slot_result(
            slot, status='ok', code='ok',
            http_reached=True, http_ok=True, http_status=http_status, http_latency_ms=http_ms,
            dom_checked=True, dom_ready=True, dom_latency_ms=int(round((end_t - dom_start) * 1000)),
            latency_ms=int(round((end_t - start) * 1000)), blocked=blocked,
        )
    finally:
        try:
            context.close()
        except Exception:
            pass
        if refusal:
            raise _Refused(refusal, blocked, int((time.monotonic() - start) * 1000))


class _Refused(Exception):
    pass


def _default_runner(config: CheckedConfig, check_fn, traces=None):
    sync_playwright, PlaywrightError, PlaywrightTimeoutError = _load_playwright()
    with sync_playwright() as pw:
        browser = _launch_browser(pw, config.channel, config.total_timeout)
        try:
            return check_fn(lambda port, slot, timeout_s: _check_one_port(
                browser, port, slot, config, timeout_s, PlaywrightError, PlaywrightTimeoutError,
                traces[slot-1] if traces is not None else None,
            ))
        finally:
            try:
                browser.close()
            except Exception:
                pass


def _build_report(config: CheckedConfig, results, *, stopped_early, stop_code, now):
    attempted = sum(1 for row in results if row['status'] != 'skipped')
    passed = sum(1 for row in results if row['status'] == 'ok')
    skipped = sum(1 for row in results if row['status'] == 'skipped')
    failed = sum(1 for row in results if row['status'] in ('failed', 'refused'))
    http_ok = sum(1 for row in results if row['http']['ok'])
    dom_ready = sum(1 for row in results if row['dom']['ready'])
    network_errors = sum(1 for row in results if row['network_error'])
    timeouts = sum(1 for row in results if row['timed_out'])
    refused = sum(1 for row in results if row['status'] == 'refused')

    return {
        'schema': SCHEMA,
        'checked_at': int(time.time() if now is None else now),
        'config': {
            'ports': len(config.ports),
            'channel': config.channel,
            **({'viewport': config.viewport} if config.viewport != 'desktop' else {}),
            'ready_state': config.ready_state,
            'ready_text_required': config.ready_text is not None,
            'owner_meta_required': config.owner_meta is not None,
            'timeout_s': config.timeout,
            'total_timeout_s': config.total_timeout,
            'max_requests': config.max_requests,
            'delay_ms': config.delay_ms,
            'tls_verified': config.origin[0] == 'https',
            'isolated_context_per_port': True,
        },
        'stopped_early': stopped_early,
        'stop_code': stop_code,
        'stop_reason': _REASONS[stop_code] if stop_code is not None else None,
        'totals': {
            'requested': len(config.ports),
            'attempted': attempted,
            'passed': passed,
            'failed': failed,
            'skipped': skipped,
            'http_ok': http_ok,
            'dom_ready': dom_ready,
            'network_errors': network_errors,
            'timeouts': timeouts,
            'refused': refused,
        },
        'results': results,
    }


def _normalize_slot_result(slot, raw):
    if not isinstance(raw, dict):
        return _slot_result(slot, status='failed', code='network_error', network_error=True)
    code = raw.get('code', 'network_error')
    if not isinstance(code, str) or code not in _REASONS:
        code = 'network_error'
    status = raw.get('status')
    if status not in ('ok', 'failed', 'refused', 'skipped'):
        status = 'ok' if code == 'ok' else 'failed'
    http_info = raw.get('http') if isinstance(raw.get('http'), dict) else {}
    dom_info = raw.get('dom') if isinstance(raw.get('dom'), dict) else {}
    if http_info.get('status') in (401, 403, 407, 429, 451):
        code = 'rate_limited' if http_info['status'] == RATE_LIMIT_STATUS else 'service_refused'
        return _slot_result(slot, status='refused', code=code, http_reached=True,
                            http_status=http_info['status'])
    if status == 'ok' and (code != 'ok' or not http_info.get('ok') or not dom_info.get('ready')):
        status, code = 'failed', 'dom_check_failed'
    blocked_info = _blank_blocked()
    if isinstance(raw.get('blocked'), dict):
        for key in blocked_info:
            val = raw['blocked'].get(key, 0)
            if type(val) is int and val >= 0:
                blocked_info[key] = val
    return _slot_result(
        slot,
        status=status,
        code=code,
        http_reached=bool(http_info.get('reached', False)),
        http_ok=bool(http_info.get('ok', False)),
        http_status=http_info.get('status') if type(http_info.get('status')) is int else None,
        http_latency_ms=http_info.get('latency_ms') if type(http_info.get('latency_ms')) is int else None,
        dom_checked=bool(dom_info.get('checked', False)),
        dom_ready=bool(dom_info.get('ready', False)),
        dom_latency_ms=dom_info.get('latency_ms') if type(dom_info.get('latency_ms')) is int else None,
        latency_ms=raw.get('latency_ms') if type(raw.get('latency_ms')) is int else None,
        network_error=bool(raw.get('network_error', False)),
        timed_out=bool(raw.get('timed_out', False)),
        blocked=blocked_info,
    )


class _MeasuredReport(dict):
    """Keep the live config/result association without retaining any site data.

    The private receipt is lost on serialization. Ordinary JSON and CLI output
    are unchanged. Only the regional adapter requests a public measurement ID.
    """
    __slots__ = ('_nonce', '_receipt')

    def __init__(self, report, config):
        super().__init__(report)
        self._nonce = secrets.token_bytes(32)
        self._receipt = self._fingerprint(config)

    def _fingerprint(self, config):
        fields = {k: v for k, v in self.items() if k != 'measurement_id'}
        packed = json.dumps([vars(config), fields], sort_keys=True, separators=(',', ':'), allow_nan=False)
        return hmac.digest(self._nonce, packed.encode('ascii'), 'sha256')

    def measurement_id_for(self, config):
        if not hmac.compare_digest(self._receipt, self._fingerprint(config)):
            return None
        return self._receipt.hex()

    def __reduce__(self):
        # A detached or copied report cannot be rebound through this receipt.
        return dict, (dict(self),)


def run(
    *,
    url,
    domain,
    confirm_owner,
    ready_selector,
    ports=None,
    profile=None,
    data=None,
    ready_text=None,
    ready_state='visible',
    owner_meta=None,
    timeout=DEFAULT_TIMEOUT_S,
    total_timeout=DEFAULT_TOTAL_TIMEOUT_S,
    max_requests=DEFAULT_MAX_REQUESTS,
    delay_ms=DEFAULT_DELAY_MS,
    channel='chrome',
    now=None,
    runner=None,
    trace_redirects=False,
    viewport='desktop',
    _chain=None,
    _confirm_chain=(),
    sleep=time.sleep,
    monotonic=time.monotonic,
    _allow_test_http_invalid=False,
):
    """Run the sequential isolated browser check across 1..50 validated ``127.0.0.1`` ports."""
    config = validate_config(
        url=url,
        domain=domain,
        confirm_owner=confirm_owner,
        ready_selector=ready_selector,
        ports=ports,
        profile=profile,
        data=data,
        ready_text=ready_text,
        ready_state=ready_state,
        owner_meta=owner_meta,
        timeout=timeout,
        total_timeout=total_timeout,
        max_requests=max_requests,
        delay_ms=delay_ms,
        channel=channel,
        viewport=viewport,
        _chain=_chain,
        _confirm_chain=_confirm_chain,
        _allow_test_http_invalid=_allow_test_http_invalid,
    )

    if type(trace_redirects) is not bool:
        raise BrowserCheckError('invalid_arguments')
    traces = [[] for _ in config.ports] if trace_redirects or config.chain else None
    results = []
    stopped_early = False
    stop_code = None

    deadline = monotonic() + config.total_timeout

    def execute_loop(check_port):
        nonlocal stopped_early, stop_code
        total_ports = len(config.ports)
        stop_skip_map = {
            'rate_limited': 'stopped_after_rate_limit',
            'service_refused': 'stopped_after_refusal',
            'proxy_auth_required': 'stopped_after_refusal',
            'tunnel_failed': 'stopped_after_refusal',
            'ownership_unverified': 'stopped_after_ownership_failure',
            'invalid_selector': 'stopped_after_selector_error',
        }
        for index, port in enumerate(config.ports):
            slot = index + 1
            if stopped_early:
                skip_code = stop_skip_map.get(stop_code, stop_code)
                results.append(_slot_result(
                    slot, status='skipped', code=skip_code, timed_out=(stop_code == 'total_timeout')
                ))
                continue
            remaining = deadline - monotonic()
            if remaining <= 0:
                stopped_early = True
                stop_code = 'total_timeout'
                results.append(_slot_result(slot, status='skipped', code='total_timeout', timed_out=True))
                continue
            effective_timeout = min(config.timeout, remaining)
            try:
                row = _normalize_slot_result(slot, check_port(port, slot, effective_timeout))
            except _Refused as exc:
                status, blocked, elapsed = exc.args
                row = _slot_result(slot, status='refused',
                                   code='rate_limited' if status == RATE_LIMIT_STATUS else 'service_refused',
                                   http_reached=True, http_status=status, http_latency_ms=elapsed,
                                   latency_ms=elapsed, blocked=blocked)
            results.append(row)
            if row['code'] in stop_skip_map:
                stopped_early = True
                stop_code = row['code']
                continue
            if index + 1 < total_ports and config.delay_ms > 0:
                pause = min(config.delay_ms / 1000.0, max(0.0, deadline - monotonic()))
                if pause > 0:
                    sleep(pause)

    if runner is not None:
        execute_loop(lambda port, slot, timeout_s: runner(port, slot, config, timeout_s))
    else:
        try:
            _default_runner(config, execute_loop, traces)
        except BrowserCheckError:
            raise
        except Exception:
            # Browser exceptions commonly include URLs and private filesystem paths.
            raise BrowserCheckError('browser_check_failed') from None

    report = _build_report(config, results, stopped_early=stopped_early, stop_code=stop_code, now=now)
    if traces is not None:
        for index, row in enumerate(results):
            row['redirects'] = traces[index]
            if config.chain:
                row['chain_start'] = _safe_path(urlsplit(config.target_url).path)
    return _MeasuredReport(report, config)


def _validate_output_path(value):
    if (
        not isinstance(value, str)
        or not value.strip()
        or _has_control(value)
        or '://' in value
        or value.replace('\\', '/').startswith('//')
    ):
        raise BrowserCheckError('invalid_output')
    path = Path(value)
    if path.is_symlink() or path.is_dir() or not path.parent.is_dir():
        raise BrowserCheckError('invalid_output')
    if path.exists():
        raise BrowserCheckError('output_exists')
    return path


def _parser():
    parser = _Parser(
        prog='proxy-workbench browser-check',
        description=(
            'Optional Playwright browser check of one JS-rendered page on your own HTTPS site '
            'through 1..50 explicitly chosen 127.0.0.1 Workbench group ports.'
        ),
        allow_abbrev=False,
    )
    parser.add_argument('--url', required=True, help='Full HTTPS URL of your own page to check')
    parser.add_argument('--domain', required=True, help='Single allowed domain (exact host match)')
    parser.add_argument(
        '--confirm-owner',
        required=True,
        help='Repeat the exact owned domain to confirm permission to test this site',
    )
    parser.add_argument(
        '--ready-selector',
        required=True,
        help='CSS selector awaited in the DOM after JS renders (header/title selectors are refused)',
    )
    parser.add_argument('--ready-text', default=None, help='Optional non-empty text required inside --ready-selector')
    parser.add_argument(
        '--ready-state',
        choices=READY_STATES,
        default='visible',
        help='DOM state to wait for (visible or attached, default visible)',
    )
    parser.add_argument(
        '--owner-meta',
        default=None,
        help='Optional expected <meta name="proxy-workbench-owner"> content value',
    )
    parser.add_argument(
        '--port',
        action='append',
        default=None,
        help=f'Explicit 127.0.0.1 group port (PORT or 127.0.0.1:PORT); repeat {MIN_PORTS}..{MAX_PORTS} times',
    )
    parser.add_argument(
        '--profile',
        default=None,
        help=f'JSON profile of {MIN_PORTS}..{MAX_PORTS} 127.0.0.1 group ports (alternative to --port)',
    )
    parser.add_argument(
        '--data',
        default=None,
        help='Optional Proxy Workbench data folder; verifies ports against group-ports.json',
    )
    parser.add_argument(
        '--timeout',
        type=float,
        default=DEFAULT_TIMEOUT_S,
        help=f'Per-port timeout in seconds ({int(MIN_TIMEOUT_S)}..{int(MAX_TIMEOUT_S)}, default {int(DEFAULT_TIMEOUT_S)})',
    )
    parser.add_argument(
        '--total-timeout',
        type=float,
        default=DEFAULT_TOTAL_TIMEOUT_S,
        help=(
            f'Total run timeout in seconds ({int(MIN_TOTAL_TIMEOUT_S)}..{int(MAX_TOTAL_TIMEOUT_S)}, '
            f'default {int(DEFAULT_TOTAL_TIMEOUT_S)})'
        ),
    )
    parser.add_argument(
        '--max-requests',
        type=int,
        default=DEFAULT_MAX_REQUESTS,
        help=(
            f'Max same-origin requests per port ({MIN_MAX_REQUESTS}..{MAX_MAX_REQUESTS}, '
            f'default {DEFAULT_MAX_REQUESTS})'
        ),
    )
    parser.add_argument(
        '--delay-ms',
        type=int,
        default=DEFAULT_DELAY_MS,
        help=f'Pause between ports in milliseconds ({MIN_DELAY_MS}..{MAX_DELAY_MS}, default {DEFAULT_DELAY_MS})',
    )
    parser.add_argument(
        '--channel',
        choices=CHANNELS,
        default='chrome',
        help='Playwright browser channel (chrome or chromium, default chrome)',
    )
    parser.add_argument('--viewport', choices=VIEWPORTS, default='desktop',
                        help='Choose desktop, narrow phone layout, or touch-enabled mobile emulation')
    parser.add_argument('--trace-redirects', action='store_true',
                        help='Include main page statuses and same-origin paths. Keep the report private.')
    parser.add_argument(
        '--output',
        default=None,
        help='Write the JSON report to a new local file instead of stdout',
    )
    return parser


def main(argv=None, *, runner=None, now=None, stdout=None, stderr=None):
    out_stream = stdout if stdout is not None else sys.stdout
    err_stream = stderr if stderr is not None else sys.stderr
    try:
        args = _parser().parse_args(argv)
        output_path = _validate_output_path(args.output) if args.output is not None else None
        report = run(
            url=args.url,
            domain=args.domain,
            confirm_owner=args.confirm_owner,
            ready_selector=args.ready_selector,
            ports=args.port,
            profile=args.profile,
            data=args.data,
            ready_text=args.ready_text,
            ready_state=args.ready_state,
            owner_meta=args.owner_meta,
            timeout=args.timeout,
            total_timeout=args.total_timeout,
            max_requests=args.max_requests,
            delay_ms=args.delay_ms,
            channel=args.channel,
            trace_redirects=args.trace_redirects,
            viewport=args.viewport,
            now=now,
            runner=runner,
        )
        payload = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + '\n'
        if output_path is not None:
            try:
                write_new_file(output_path, payload)
            except FileExistsError:
                raise BrowserCheckError('output_exists') from None
            except OSError:
                raise BrowserCheckError('output_write_failed') from None
        else:
            out_stream.write(payload)
        totals = report['totals']
        if totals['passed'] == totals['requested'] and not report['stopped_early']:
            return EXIT_OK
        return EXIT_FAILED
    except BrowserCheckError as exc:
        err_doc = {'error': exc.code, 'reason': exc.reason}
        if exc.instruction:
            err_doc['instruction'] = exc.instruction
        err_stream.write(json.dumps(err_doc, sort_keys=True, allow_nan=False) + '\n')
        return EXIT_INPUT


if __name__ == '__main__':
    raise SystemExit(main())
