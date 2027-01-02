"""Preview and import a WireGuard or AmneziaWG `.conf` file on the Internet tab.

Only sanitized public metadata (server name, endpoint address and country) ever
leaves this module. Keys stay inside the validated `Node` objects kept briefly
under a single-use confirmation token and are never echoed in errors or logs.
"""
from __future__ import annotations

from contextlib import suppress
import ipaddress
from pathlib import Path
import re

from ...nodes import formats, links, model, options, store
from ...nodes.model import Node, UnblockError
from .. import countries as service_countries
from ..jobs import action

MAX_CONF_BYTES = 256 * 1024
CONFIRM_ACTION = 'wireguard.add'
_SECTION_RE = re.compile(r'\[(\w+)\]')
_COUNTRY_RE = re.compile(r'^[A-Z]{2}$')
_AWG_KEY_RE = re.compile(r'^(?:j(?:c|min|max|\d)|[hsi]\d|itime)$')


def _clean_name(name: str) -> tuple[str, str]:
    """Validate an optional filename and return `(filename, label_stem)`.

    The name is only used as display metadata and never becomes a filesystem path.
    """
    if not name:
        return '', ''
    base = Path(name.replace('\\', '/')).name
    clean = ''.join(ch if ch.isprintable() else '' for ch in base).strip()
    if not clean or not clean.lower().endswith('.conf'):
        raise UnblockError('conf_extension_required')
    stem = store._label(clean[:-5])
    return clean, stem


def _scan_sections(text: str) -> list[tuple[str, dict[str, list[str]]]]:
    """Parse INI sections and keys following `formats._read_conf` syntax."""
    sections: list[tuple[str, dict[str, list[str]]]] = []
    for raw_line in text.split('\n'):
        line = raw_line.strip()
        if not line or line[:1] in ('#', ';'):
            continue
        head = _SECTION_RE.fullmatch(line)
        if head:
            sections.append((head[1].lower(), {}))
            continue
        if '=' in line and sections:
            key, _, value = line.partition('=')
            key = key.strip().lower()
            value = re.split(r'\s[#;]', value)[0].strip()
            sections[-1][1].setdefault(key, []).append(value)
    return sections


def _check_key32(value: str, code: str) -> None:
    if not value:
        raise UnblockError(code)
    try:
        options.key32(value, code)
    except UnblockError:
        raise UnblockError(code) from None


def _check_addresses(values: list[str]) -> None:
    raw = ','.join(values)
    parts = [part for part in re.split(r'[\s,]+', raw) if part]
    if not parts:
        raise UnblockError('invalid_address')
    for part in parts:
        if '%' in part:
            raise UnblockError('invalid_address')
        try:
            ipaddress.ip_interface(part)
        except ValueError:
            raise UnblockError('invalid_address') from None


def _check_allowed_ips(values: list[str]) -> None:
    raw = ','.join(values)
    parts = [part for part in re.split(r'[\s,]+', raw) if part]
    for part in parts:
        if '%' in part:
            raise UnblockError('invalid_address')
        try:
            ipaddress.ip_network(part, strict=False)
        except ValueError:
            raise UnblockError('invalid_address') from None


def _diagnose_failure(sections: list[tuple[str, dict[str, list[str]]]], exc: UnblockError) -> UnblockError:
    """Return a specific, secret-free error code describing what is wrong with the file."""
    starts = [idx for idx, (kind, _) in enumerate(sections) if kind == 'interface']
    peers_any = any(kind == 'peer' for kind, _ in sections)
    if not starts and not peers_any:
        return UnblockError('wg_not_conf')
    if not starts:
        return UnblockError('wg_missing_interface')
    if not peers_any:
        return UnblockError('wg_missing_peer')

    start = starts[0]
    end = starts[1] if len(starts) > 1 else len(sections)
    interface = sections[start][1]
    peers = [values for kind, values in sections[start + 1:end] if kind == 'peer']
    if not peers:
        return UnblockError('wg_missing_peer')

    try:
        priv = interface.get('privatekey', [''])[0]
        _check_key32(priv, 'invalid_private_key')
        if 'address' not in interface:
            raise UnblockError('invalid_address')
        _check_addresses(interface['address'])
        for peer in peers:
            pub = peer.get('publickey', [''])[0]
            _check_key32(pub, 'invalid_public_key')
            psk_values = peer.get('presharedkey')
            if psk_values is not None:
                psk = psk_values[0]
                if psk:
                    _check_key32(psk, 'wg_invalid_preshared_key')
            endpoint_val = peer.get('endpoint', [''])[0].strip()
            if not endpoint_val:
                raise UnblockError('wg_missing_endpoint')
            host_raw, port_raw = links.endpoint(endpoint_val, 51820)
            model.host(host_raw)
            model.port(port_raw)
            if 'allowedips' in peer:
                _check_allowed_ips(peer['allowedips'])
    except UnblockError as specific:
        return UnblockError(specific.code)

    detail = (exc.detail or '').strip().lower()
    if detail == 'dns':
        return UnblockError('invalid_dns')
    if detail == 'mtu':
        return UnblockError('invalid_mtu')
    if detail == 'unsupported_amnezia' or exc.code == 'unsupported_amnezia':
        return UnblockError('unsupported_amnezia')
    if detail == 'invalid_dns':
        return UnblockError('invalid_dns')
    if detail == 'invalid_mtu':
        return UnblockError('invalid_mtu')
    if exc.code == 'invalid_credentials':
        return UnblockError('invalid_credentials')
    if exc.code in ('invalid_port', 'invalid_server', 'invalid_address', 'invalid_dns', 'invalid_mtu',
                    'invalid_private_key', 'invalid_public_key', 'unsupported_field', 'too_large',
                    'too_many_nodes'):
        return UnblockError(exc.code)
    if detail in ('invalid_port', 'invalid_server', 'invalid_address', 'invalid_credentials',
                  'invalid_private_key', 'invalid_public_key', 'unsupported_amnezia',
                  'unsupported_field', 'too_large', 'too_many_nodes'):
        return UnblockError(detail)
    if any(_AWG_KEY_RE.fullmatch(key) for key in interface) and 'amnezia' in detail:
        return UnblockError('unsupported_amnezia')
    return UnblockError('invalid_field')


def _parse_conf(text: str, stem: str):
    """Validate and parse a WireGuard or AmneziaWG `.conf` payload."""
    if not isinstance(text, str):
        raise UnblockError('wg_not_conf')
    if len(text.encode('utf-8', errors='surrogatepass')) > MAX_CONF_BYTES:
        raise UnblockError('file_too_large')
    if '\x00' in text:
        raise UnblockError('wg_not_conf')
    normalized = re.sub(r'\r\n?', '\n', text.lstrip('\ufeff'))
    if not normalized.strip():
        raise UnblockError('empty_file')
    sections = _scan_sections(normalized)
    kinds = {kind for kind, _ in sections}
    if 'interface' not in kinds and 'peer' not in kinds:
        raise UnblockError('wg_not_conf')
    if 'interface' not in kinds:
        raise UnblockError('wg_missing_interface')
    if 'peer' not in kinds:
        raise UnblockError('wg_missing_peer')

    try:
        parsed = formats.parse(normalized, source='personal')
    except UnblockError as exc:
        raise _diagnose_failure(sections, exc) from None

    if parsed.kind not in ('wireguard', 'amneziawg') or not parsed.nodes:
        raise UnblockError('wg_not_conf')

    total = len(parsed.nodes)
    renamed = []
    for idx, node in enumerate(parsed.nodes, 1):
        default_name = f'{node.kind} {node.server}'
        if stem and node.name == default_name:
            label = stem if total == 1 else f'{stem} {idx}'
            renamed.append(Node.build(node.options, label, 'personal'))
        else:
            renamed.append(node)
    sanitized = []
    for idx, node in enumerate(renamed, 1):
        secrets_in_node = tuple(
            val for field in ('private-key', 'public-key', 'pre-shared-key')
            if isinstance(val := node.options.get(field), str) and val
        )
        if secrets_in_node and any(secret in node.name for secret in secrets_in_node):
            safe_label = (stem if total == 1 else f'{stem} {idx}') if stem else f'{node.kind} {node.server}'
            if any(secret in safe_label for secret in secrets_in_node):
                safe_label = f'{node.kind} {node.server}'
            sanitized.append(Node.build(node.options, safe_label, 'personal'))
        else:
            sanitized.append(node)
    return parsed, tuple(model.unique(sanitized))


def _offline_db(service):
    """Load the offline GeoIP database without touching the network."""
    if service_countries._database(service) is not None:
        return None
    from proxy_workbench.proxies.checks.geography import geoip
    path = geoip.default_path(service.data)
    with suppress(Exception):
        if path.is_file():
            return geoip.CountryDB.from_file(path)
    return None


def _valid_country(code) -> str | None:
    if isinstance(code, str):
        upper = code.upper()
        if _COUNTRY_RE.fullmatch(upper) and upper not in service_countries.NOWHERE:
            return upper
    return None


def _country_of(service, node: Node, stem: str, db) -> str | None:
    if db is not None:
        if found := _valid_country(db.lookup(node.server)):
            return found
    if found := _valid_country(service_countries.of(service, node)):
        return found
    if stem:
        if found := _valid_country(service_countries.from_title(stem)):
            return found
    return None


def _display_address(node: Node) -> str:
    return f'[{node.server}]:{node.port}' if ':' in node.server else f'{node.server}:{node.port}'


@action('wireguard.preview', local=True, text=str, name=(str, ''))
def wireguard_preview(service, text, name):
    """Validate a `.conf` file and return non-secret preview metadata plus a single-use token."""
    try:
        _, stem = _clean_name(name)
        parsed, nodes = _parse_conf(text, stem)
    except UnblockError:
        service.confirm.discard(CONFIRM_ACTION)
        raise

    service_countries.known_places(service)
    db = _offline_db(service)
    existing = {node.key for node in service.store.nodes(enabled=None)}
    servers = [
        dict(
            name=node.name,
            server=node.server,
            port=node.port,
            address=_display_address(node),
            country=_country_of(service, node, stem, db),
            amnezia=bool(node.options.get('amnezia-wg-option')),
            duplicate=node.key in existing,
        )
        for node in nodes
    ]
    token = service.confirm.issue(CONFIRM_ACTION, {'nodes': nodes})
    return dict(
        confirm=token,
        kind=parsed.kind,
        servers=servers,
        skipped=[dict(line=item.line, code=item.code) for item in parsed.skipped],
    )


@action('wireguard.add', local=True, confirm=str)
def wireguard_add(service, confirm):
    """Save the previously previewed WireGuard server(s) into the regular node store."""
    plan = service.confirm.take(CONFIRM_ACTION, confirm)
    nodes = plan['nodes']
    known = {node.key for node in service.store.nodes(enabled=None)}
    ids = service.save_nodes(nodes)
    wanted = set(ids)
    disabled = [
        entry.node.key[:16]
        for entry in service.store.entries(enabled=False)
        if entry.node.key[:16] in wanted
    ]
    if disabled:
        service.store.enable(*disabled, enabled=True)
    service.connection.renew()
    added = len({node.key for node in nodes} - known)
    return dict(added=added, duplicates=len(ids) - added, ids=ids)


@action('wireguard.cancel', local=True, confirm=(str, ''))
def wireguard_cancel(service, confirm):
    """Discard any staged `.conf` preview confirmation token."""
    service.confirm.discard(CONFIRM_ACTION, confirm or None)
    return {}
