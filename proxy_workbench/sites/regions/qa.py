"""Regional QA of the operator's own site through the operator's own group ports.

The module only *verifies* that a group port already configured by the operator
on ``127.0.0.1`` is reachable and that its exit address resolves, in the local
DB-IP database, to the country the operator expects.  The exit address is
learned from an HTTPS echo endpoint that the operator names explicitly and
owns.  Nothing here creates, discovers or scans proxies, changes time zones,
languages, headers or fingerprints, or retries a refused request.

A port that is not confirmed is reported as ``unverified`` with a reason code
and its regional tests are skipped, never run against an unknown country.

Opt-in pytest plugin (pytest is not a project dependency)::

    pytest -p proxy_workbench.region_qa \
        --region-qa-profile qa-ports.json \
        --region-qa-echo https://echo.example.test/ip \
        --region-qa-geoip ~/.../geoip/dbip-country-lite.csv.gz

A test receives a verified port by asking for the ``region_endpoint`` argument.
"""
from __future__ import annotations

from dataclasses import dataclass
import http.client
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
import time
from urllib.parse import urlsplit

from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.base import tls
from proxy_workbench.base.route_policy import unique_fields

HOST = '127.0.0.1'
SCHEMA = 1
VERIFIED = 'verified'
UNVERIFIED = 'unverified'
MAX_PORTS = 64
MAX_SAMPLES = 10
MAX_BODY = 4096
MAX_PROFILE_BYTES = 64 * 1024
USER_AGENT = 'proxy-workbench-region-qa'
_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,39}')
_TUNNEL = re.compile(r'Tunnel connection failed: (\d{3})')
# The echo or the site refused the request. Do not try again.
_BLOCKED = {401, 403, 407, 429, 451}


class RegionQAError(ValueError):
    """Invalid profile or echo configuration. ``code`` is stable for CI."""

    def __init__(self, code, detail=''):
        self.code = code
        super().__init__(f'{code}: {detail}' if detail else code)


class EchoFailure(Exception):
    """A single echo attempt failed. ``reason`` is a stable code."""

    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class PortEntry:
    name: str
    port: int
    country: str

    @property
    def proxy_url(self):
        return f'http://{HOST}:{self.port}'


@dataclass(frozen=True)
class RegionResult:
    entry: PortEntry
    status: str
    reason: str
    observed_country: str | None = None
    observed_ip: str | None = None
    samples: int = 0

    @property
    def verified(self):
        return self.status == VERIFIED

    def as_report(self):
        # The exit address stays out of CI artifacts.
        return dict(name=self.entry.name, port=self.entry.port, expected_country=self.entry.country,
                    observed_country=self.observed_country, status=self.status, reason=self.reason,
                    samples=self.samples)


@dataclass(frozen=True)
class RegionEndpoint:
    """The parameter handed to a regional test. Exists only for a verified port."""
    name: str
    country: str
    port: int
    proxy_url: str


# --------------------------------------------------------------------------- profile

def parse_profile(doc):
    """Strictly validate ``{"schema": 1, "host": "127.0.0.1", "ports": [...]}``."""
    if not isinstance(doc, dict) or set(doc) != {'schema', 'host', 'ports'}:
        raise RegionQAError('invalid_profile', 'expected keys schema, host, ports')
    if doc['schema'] != SCHEMA or type(doc['schema']) is not int:
        raise RegionQAError('invalid_profile', 'schema must be 1')
    if doc['host'] != HOST:
        raise RegionQAError('host_not_loopback', 'host must be exactly 127.0.0.1')
    ports = doc['ports']
    if not isinstance(ports, list) or not 0 < len(ports) <= MAX_PORTS:
        raise RegionQAError('invalid_profile', f'ports must list 1..{MAX_PORTS} entries')
    entries, names, numbers = [], set(), set()
    for item in ports:
        if not isinstance(item, dict) or set(item) != {'name', 'port', 'country'}:
            raise RegionQAError('invalid_entry', 'each port needs exactly name, port, country')
        name, port, country = item['name'], item['port'], item['country']
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise RegionQAError('invalid_entry', 'name: letters, digits, _ . - up to 40 characters')
        if type(port) is not int or not 1 <= port <= 65535:
            raise RegionQAError('invalid_entry', f'{name}: port must be 1..65535')
        if (not isinstance(country, str) or not geoip.COUNTRY_CODE.fullmatch(country)
                or country == 'ZZ'):
            raise RegionQAError('invalid_entry', f'{name}: country must be an upper-case ISO code')
        if name in names or port in numbers:
            raise RegionQAError('duplicate_entry', f'{name}:{port}')
        names.add(name)
        numbers.add(port)
        entries.append(PortEntry(name, port, country))
    return tuple(entries)


def load_profile(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise RegionQAError('profile_missing', str(path))
    raw = path.read_bytes()
    if len(raw) > MAX_PROFILE_BYTES:
        raise RegionQAError('invalid_profile', 'profile file is too large')
    try:
        doc = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        raise RegionQAError('invalid_profile', 'not valid UTF-8 JSON') from None
    return parse_profile(doc)


def configured_groups(data):
    """Port -> country of the groups saved in ``group-ports.json``. Read only."""
    path = Path(data) / 'group-ports.json'
    try:
        if path.is_symlink():
            raise ValueError
        doc = json.loads(path.read_text(encoding='utf-8'))
        groups = doc['groups'] if isinstance(doc, dict) and doc.get('schema') == 1 else None
        if not isinstance(groups, list):
            raise ValueError
        result = {}
        for group in groups:
            port, country = group['port'], group['country']
            if type(port) is not int or not isinstance(country, str) or port in result:
                raise ValueError
            result[port] = country
        return result
    except FileNotFoundError:
        raise RegionQAError('group_ports_missing', str(path)) from None
    except (OSError, ValueError, TypeError, KeyError):
        raise RegionQAError('group_ports_invalid', str(path)) from None


def validate_echo_url(url):
    """Only an explicit HTTPS URL without credentials. Returns (host, port, target)."""
    if not isinstance(url, str) or not url or url != url.strip():
        raise RegionQAError('echo_required', 'name your own HTTPS echo URL explicitly')
    parts = urlsplit(url)
    if parts.scheme != 'https' or not parts.hostname:
        raise RegionQAError('echo_not_https', 'the echo URL must use https://')
    if parts.username is not None or parts.password is not None or parts.fragment:
        raise RegionQAError('echo_invalid', 'no credentials or fragment in the echo URL')
    try:
        port = parts.port or 443
    except ValueError:
        raise RegionQAError('echo_invalid', 'bad port') from None
    target = (parts.path or '/') + (f'?{parts.query}' if parts.query else '')
    return parts.hostname, port, target


# --------------------------------------------------------------------------- network

def port_open(port, timeout):
    """TCP connect to the local group port only. Sends nothing."""
    try:
        with socket.create_connection((HOST, port), timeout=timeout):
            return True
    except OSError:
        return False


def https_echo(port, echo_url, timeout, *, cafile=None):
    """One GET to the echo through the local group port. Returns (status, body)."""
    host, echo_port, target = validate_echo_url(echo_url)
    conn = http.client.HTTPSConnection(HOST, port, timeout=timeout, context=tls.default_context(cafile))
    conn.set_tunnel(host, echo_port)
    try:
        conn.request('GET', target, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json, text/plain'})
        response = conn.getresponse()
        body = response.read(MAX_BODY + 1)
        return response.status, body
    except OSError as error:
        match = _TUNNEL.search(str(error))
        if match:
            code = int(match.group(1))
            raise EchoFailure({502: 'group_unavailable', 429: 'budget_exhausted'}.get(code, f'tunnel_{code}')) from None
        if isinstance(error, (socket.timeout, TimeoutError)):
            raise EchoFailure('echo_timeout') from None
        if isinstance(error, ConnectionRefusedError):
            raise EchoFailure('port_closed') from None
        if isinstance(error, ssl.SSLError):
            raise EchoFailure('echo_tls_failed') from None
        raise EchoFailure('echo_failed') from None
    except http.client.HTTPException:
        raise EchoFailure('echo_failed') from None
    finally:
        conn.close()


def parse_echo(body):
    """The client address from a plain-text or ``{"ip": ...}`` JSON body."""
    if not isinstance(body, (bytes, bytearray)) or len(body) > MAX_BODY:
        raise EchoFailure('echo_body_invalid')
    try:
        text = bytes(body).decode('utf-8').strip()
    except UnicodeDecodeError:
        raise EchoFailure('echo_body_invalid') from None
    if text.startswith('{'):
        try:
            doc = json.loads(text, object_pairs_hook=unique_fields)
        except (ValueError, RecursionError):
            raise EchoFailure('echo_body_invalid') from None
        text = doc.get('ip') if isinstance(doc, dict) and 'origin' not in doc else None
        if not isinstance(text, str):
            raise EchoFailure('echo_body_invalid')
    if '%' in text:
        raise EchoFailure('echo_body_invalid')
    try:
        address = ipaddress.ip_address(text.strip())
    except ValueError:
        raise EchoFailure('echo_body_invalid') from None
    if address.version == 6 and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    if not address.is_global or address.is_multicast or address.is_reserved:
        raise EchoFailure('echo_ip_not_public')
    return str(address)


# --------------------------------------------------------------------------- verification

class RegionVerifier:
    """Check every profile entry once. ``fetch`` and ``connect`` are injectable for tests."""

    def __init__(self, entries, *, echo_url, country_db, groups=None, samples=1, timeout=10.0,
                 cafile=None, fetch=None, connect=None):
        self.entries = tuple(entries)
        self.echo_url = echo_url
        self.country_db = country_db
        self.groups = groups
        if type(samples) is not int or not 1 <= samples <= MAX_SAMPLES:
            raise RegionQAError('invalid_samples', f'samples must be 1..{MAX_SAMPLES}')
        if not (isinstance(timeout, (int, float)) and 0 < timeout <= 120):
            raise RegionQAError('invalid_timeout', 'timeout must be 0..120 seconds')
        self.samples = samples
        self.timeout = float(timeout)
        self.fetch = fetch or (lambda port, url, timeout: https_echo(port, url, timeout, cafile=cafile))
        self.connect = connect or port_open

    def _unverified(self, entry, reason, **extra):
        return RegionResult(entry, UNVERIFIED, reason, **extra)

    def check(self, entry):
        try:
            validate_echo_url(self.echo_url)
        except RegionQAError as error:
            return self._unverified(entry, error.code)
        if self.country_db is None or not getattr(self.country_db, 'size', 0):
            return self._unverified(entry, 'geoip_missing')
        if self.groups is not None:
            if entry.port not in self.groups:
                return self._unverified(entry, 'port_not_in_group_ports')
            if self.groups[entry.port] != entry.country:
                return self._unverified(entry, 'group_country_differs')
        if not self.connect(entry.port, self.timeout):
            return self._unverified(entry, 'port_closed')
        observed = None
        for index in range(self.samples):
            # Every sample must match. The first failure ends the check: a
            # refused or blocked request is never repeated.
            try:
                status, body = self.fetch(entry.port, self.echo_url, self.timeout)
                if status != 200:
                    reason = 'echo_blocked' if status in _BLOCKED else f'echo_status_{status}'
                    return self._unverified(entry, reason, samples=index)
                address = parse_echo(body)
            except EchoFailure as failure:
                return self._unverified(entry, failure.reason, samples=index)
            country = self.country_db.lookup(address)
            if country is None:
                return self._unverified(entry, 'country_unknown', observed_ip=address, samples=index + 1)
            if country != entry.country:
                return self._unverified(entry, 'country_mismatch', observed_country=country,
                                        observed_ip=address, samples=index + 1)
            observed = (country, address)
        return RegionResult(entry, VERIFIED, 'ok', observed_country=observed[0], observed_ip=observed[1],
                            samples=self.samples)

    def run(self):
        return tuple(self.check(entry) for entry in self.entries)


def endpoint(result):
    """The test parameter for a verified result. Refuses anything else."""
    if not isinstance(result, RegionResult) or not result.verified:
        raise RegionQAError('unverified', 'a regional test needs a verified port')
    entry = result.entry
    return RegionEndpoint(entry.name, entry.country, entry.port, entry.proxy_url)


def report(results, *, now=None):
    """An honest per-country summary for CI. Unverified entries are listed, not hidden."""
    rows = [result.as_report() for result in results]
    verified = sum(row['status'] == VERIFIED for row in rows)
    return dict(schema=SCHEMA, generated_at=int(time.time() if now is None else now),
                attribution=geoip.ATTRIBUTION,
                totals=dict(ports=len(rows), verified=verified, unverified=len(rows) - verified),
                countries=rows)


def summary_lines(doc):
    totals = doc['totals']
    lines = [f"region QA: {totals['verified']} verified, {totals['unverified']} unverified "
             f"of {totals['ports']} ports"]
    for row in doc['countries']:
        observed = row['observed_country'] or '-'
        lines.append(f"  {row['name']} 127.0.0.1:{row['port']} expected {row['expected_country']} "
                     f"observed {observed}: {row['status']} ({row['reason']})")
    return lines


# --------------------------------------------------------------------------- pytest plugin

_STATE = '_region_qa_state'


def pytest_addoption(parser):
    group = parser.getgroup('region-qa', 'regional QA through your own group ports')
    group.addoption('--region-qa-profile', default=None, help='JSON profile of your 127.0.0.1 group ports')
    group.addoption('--region-qa-echo', default=None, help='your own HTTPS echo URL returning the client IP')
    group.addoption('--region-qa-geoip', default=None, help='local DB-IP country CSV(.gz) file')
    group.addoption('--region-qa-data', default=None,
                    help='Proxy Workbench data folder; ports must match group-ports.json')
    group.addoption('--region-qa-samples', type=int, default=1, help='echo samples per port, 1..10')
    group.addoption('--region-qa-timeout', type=float, default=10.0, help='seconds per request')
    group.addoption('--region-qa-cafile', default=None, help='CA file for a private echo certificate')
    group.addoption('--region-qa-report', default=None, help='write the JSON country report here')
    group.addoption('--region-qa-strict', action='store_true', default=False,
                    help='fail the run when any port is unverified')


def _verify(config):
    state = getattr(config, _STATE, None)
    if state is not None:
        return state
    option = config.getoption
    profile = option('--region-qa-profile')
    if not profile:
        state = dict(configured=False, error='not_configured', results=())
    else:
        try:
            entries = load_profile(profile)
            path = option('--region-qa-geoip')
            database = geoip.CountryDB.load_optional(Path(path).expanduser()) if path else None
            data = option('--region-qa-data')
            groups = configured_groups(Path(data).expanduser()) if data else None
            verifier = RegionVerifier(entries, echo_url=option('--region-qa-echo'), country_db=database,
                                      groups=groups, samples=option('--region-qa-samples'),
                                      timeout=option('--region-qa-timeout'),
                                      cafile=option('--region-qa-cafile'))
            state = dict(configured=True, error=None, results=verifier.run())
        except RegionQAError as error:
            state = dict(configured=True, error=error.code, results=())
    setattr(config, _STATE, state)
    return state


def pytest_generate_tests(metafunc):
    if 'region_endpoint' not in metafunc.fixturenames:
        return
    import pytest
    state = _verify(metafunc.config)
    params = []
    for result in state['results']:
        ident = f'{result.entry.name}-{result.entry.country}'
        if result.verified:
            params.append(pytest.param(endpoint(result), id=ident))
        else:
            params.append(pytest.param(None, id=ident, marks=pytest.mark.skip(
                reason=f'region QA unverified: {result.reason}')))
    if not params:
        params.append(pytest.param(None, id='region-qa', marks=pytest.mark.skip(
            reason=f"region QA unverified: {state['error'] or 'no_ports'}")))
    metafunc.parametrize('region_endpoint', params)


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    state = getattr(config, _STATE, None)
    if not state or not state['configured']:
        return
    terminalreporter.section('region QA')
    if state['error']:
        terminalreporter.write_line(f"region QA unverified: {state['error']}")
    for line in summary_lines(report(state['results'])):
        terminalreporter.write_line(line)


def pytest_sessionfinish(session, exitstatus):
    config = session.config
    if not config.getoption('--region-qa-profile'):
        return
    state = _verify(config)
    doc = report(state['results'])
    if state['error']:
        doc['error'] = state['error']
    destination = config.getoption('--region-qa-report')
    if destination:
        Path(destination).write_text(json.dumps(doc, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    if config.getoption('--region-qa-strict') and (state['error'] or doc['totals']['unverified']):
        session.exitstatus = 1
