"""Offline Kustomize, Kyverno and Docker Compose opt-in workload proxy helpers.

Generates, lints, and locally compares static JSON-compatible YAML 1.2
manifests for explicit, operator-approved internal Proxy Workbench endpoints.
Nothing in this module applies policies to a cluster, connects to a Docker
daemon, starts listeners, or handles proxy credentials.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import os
import re
import stat
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

SCHEMA = 2
MAX_BYTES = 256 * 1024
MAX_JSON_DEPTH = 16
MAX_TARGETS = 32
MAX_NO_PROXY_ENTRIES = 64

OPT_IN_KEY = 'proxy-workbench.local/workload-proxy'
OPT_IN_VALUE = 'enabled'
CONTAINERS_ANNOTATION = 'proxy-workbench.local/proxy-containers'
SCOPE_KEY = 'proxy-workbench.local/scope'

KYVERNO_API_VERSION = 'kyverno.io/v1'
KYVERNO_AUTOGEN_ANNOTATION = 'pod-policies.kyverno.io/autogen-controllers'

PROXY_ENV_VARS = ('HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY')
PROXY_ENV_PAIRS = (
    ('HTTP_PROXY', 'http_proxy'),
    ('HTTPS_PROXY', 'https_proxy'),
    ('NO_PROXY', 'no_proxy'),
)
RESERVED_WORKBENCH_SERVICES = frozenset({
    'preflight', 'check', 'api', 'gateway', 'workspace',
})
FORBIDDEN_K8S_NAMESPACES = frozenset({
    'default', 'kube-system', 'kube-public', 'kube-node-lease',
    'kyverno', 'kube-flannel', 'calico-system', 'istio-system', 'linkerd',
})
SYSTEM_EXCLUDE_NAMESPACES = (
    'kube-system', 'kube-public', 'kube-node-lease', 'kyverno',
)
FORBIDDEN_HOSTS = frozenset({
    'metadata', 'metadata.google.internal', 'metadata.goog',
    'metadata.azure.internal', 'metadata.azure.com', 'metadata.oraclecloud.com',
    'metadata.tencentyun.com', 'metadata.hetzner.cloud',
    'metadata.platformequinix.com', 'metadata.packet.net',
    'instance-data', 'instance-data.ec2.internal', 'host.docker.internal',
    'kubernetes', 'kubernetes.default', 'kubernetes.default.svc',
    'kubernetes.default.svc.cluster.local',
    '169.254.169.254', '168.63.129.16', '169.254.0.23', '169.254.42.42',
    '169.254.170.2', '100.100.100.200', '147.75.207.207',
})
BASE_LOOPBACK_NO_PROXY = ('localhost', '127.0.0.1', '::1')
BASE_K8S_NO_PROXY = (
    'localhost', '127.0.0.1', '::1',
    '.svc', '.svc.cluster.local', '.cluster.local', 'kubernetes.default.svc',
)

CREDENTIAL_MARKER_RE = re.compile(
    r'://[^/?#\s]*@|(?:^|[-_?&/;\s])(?:authorization|token|password|passwd|'
    r'secret|api[-_]?key|bearer|basic|proxy_workbench_[a-z0-9_]*_token)(?:[=:\s]|$)',
    re.IGNORECASE,
)
_RFC1123_LABEL_RE = re.compile(r'^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$')
_RFC1123_SUBDOMAIN_RE = re.compile(
    r'^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$'
)
_COMPOSE_SERVICE_RE = re.compile(r'^[a-z0-9](?:[a-z0-9._-]{0,61}[a-z0-9])?$')
_ALL_PROXY_ENV_NAMES = frozenset({
    'HTTP_PROXY', 'http_proxy', 'HTTPS_PROXY', 'https_proxy', 'NO_PROXY', 'no_proxy',
})


class WorkloadProxyError(ValueError):
    """Fail-closed validation or I/O refusal with a stable error code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

    def payload(self) -> dict[str, Any]:
        return {'ok': False, 'code': self.code, 'error': self.message}


def _real_directory(info: os.stat_result) -> bool:
    return stat.S_ISDIR(info.st_mode) and not (
        getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
    )


def local_path(value: str | Path, *, must_exist: bool = True) -> Path:
    """Validate a local regular file path without traversal, network paths, or symlinks."""
    if not isinstance(value, (str, Path)):
        raise WorkloadProxyError('invalid_path', 'Expected a local file path.')
    raw = str(value)
    if not raw or not raw.isprintable() or any(ch in raw for ch in ('\x00', '\r', '\n')):
        raise WorkloadProxyError('invalid_path', 'Path must be a non-empty printable local path.')
    if raw.startswith(('//', '\\\\')) or '://' in raw:
        raise WorkloadProxyError('invalid_path', 'Network paths and URIs are not allowed.')
    candidate = Path(raw)
    if '..' in candidate.parts:
        raise WorkloadProxyError('invalid_path', 'Path traversal is not allowed.')
    path = candidate.absolute()
    if sys.platform == 'darwin' and len(path.parts) > 1 and path.parts[1] in ('tmp', 'var'):
        path = Path('/private', *path.parts[1:])
    if str(path).startswith(('//', '\\\\')) or not path.name:
        raise WorkloadProxyError('invalid_path', 'Path must point to a local file.')

    for parent in reversed(path.parents):
        try:
            info = parent.lstat()
        except OSError:
            raise WorkloadProxyError('path_unavailable', 'Parent directory is unavailable.') from None
        if stat.S_ISLNK(info.st_mode) or not _real_directory(info):
            raise WorkloadProxyError('symlink_forbidden', 'Symlinks in parent directories are not allowed.')

    try:
        target_info = path.lstat()
    except FileNotFoundError:
        if must_exist:
            raise WorkloadProxyError('file_not_found', 'Target file does not exist.') from None
        return path
    except OSError:
        raise WorkloadProxyError('path_unavailable', 'Target path cannot be inspected.') from None

    if stat.S_ISLNK(target_info.st_mode):
        raise WorkloadProxyError('symlink_forbidden', 'Target path must not be a symlink.')
    if not stat.S_ISREG(target_info.st_mode):
        raise WorkloadProxyError('not_regular_file', 'Target path must be a regular file.')
    return path


def _check_depth(value: Any, depth: int = 0) -> None:
    if depth > MAX_JSON_DEPTH:
        raise WorkloadProxyError('json_too_deep', 'Document exceeds maximum nesting depth.')
    if isinstance(value, dict):
        for item in value.values():
            _check_depth(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            _check_depth(item, depth + 1)


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, val in pairs:
        if key in result:
            raise WorkloadProxyError('duplicate_key', 'Duplicate keys in JSON-YAML document are forbidden.')
        result[key] = val
    return result


def _reject_non_finite(constant: str) -> Any:
    raise WorkloadProxyError('invalid_json_constant', 'Non-finite JSON constants are not allowed.')


def load_json_yaml(path: str | Path) -> Any:
    """Safely load a bounded UTF-8 JSON-compatible YAML 1.2 document."""
    validated = local_path(path, must_exist=True)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    try:
        fd = os.open(validated, flags)
    except OSError:
        raise WorkloadProxyError('file_unreadable', 'Cannot open local file.') from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise WorkloadProxyError('not_regular_file', 'Input must be a regular file.')
        if info.st_size > MAX_BYTES:
            raise WorkloadProxyError('file_too_large', 'Input file exceeds size limit.')
        with os.fdopen(fd, 'rb') as handle:
            fd = -1
            raw = handle.read(MAX_BYTES + 1)
    finally:
        if fd >= 0:
            os.close(fd)
    if len(raw) > MAX_BYTES:
        raise WorkloadProxyError('file_too_large', 'Input file exceeds size limit.')
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise WorkloadProxyError('invalid_encoding', 'Input file must be valid UTF-8.') from None
    try:
        parsed = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_non_finite,
        )
    except WorkloadProxyError:
        raise
    except (ValueError, RecursionError):
        raise WorkloadProxyError(
            'invalid_json_yaml',
            'Document must be valid JSON (compatible YAML 1.2 subset).',
        ) from None
    _check_depth(parsed)
    return parsed


def render_yaml_json(document: Any) -> str:
    """Render deterministic UTF-8 JSON-compatible YAML 1.2."""
    return json.dumps(document, indent=2, ensure_ascii=False) + '\n'


def write_yaml_json(path: str | Path, document: Any) -> dict[str, Any]:
    """Atomically write a JSON-compatible YAML 1.2 document to a safe local path."""
    target = local_path(path, must_exist=False)
    rendered = render_yaml_json(document).encode('utf-8')
    if len(rendered) > MAX_BYTES:
        raise WorkloadProxyError('output_too_large', 'Generated output exceeds size limit.')
    with tempfile.NamedTemporaryFile(prefix='.workload-proxy-', dir=target.parent, delete=False) as handle:
        tmp_path = Path(handle.name)
        try:
            handle.write(rendered)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            os.link(tmp_path, target)
        except FileExistsError:
            raise WorkloadProxyError('output_exists', 'Output file already exists.') from None
        except OSError:
            raise WorkloadProxyError('write_failed', 'Failed to write output file.') from None
        finally:
            tmp_path.unlink(missing_ok=True)
    digest = hashlib.sha256(rendered).hexdigest()
    return {'sha256': digest, 'bytes': len(rendered)}


def _is_rfc1123_label(value: Any) -> bool:
    return isinstance(value, str) and bool(_RFC1123_LABEL_RE.fullmatch(value))


def _is_rfc1123_subdomain(value: Any) -> bool:
    return isinstance(value, str) and len(value) <= 253 and bool(_RFC1123_SUBDOMAIN_RE.fullmatch(value))


def validate_namespace(namespace: str) -> str:
    """Validate a single non-system Kubernetes namespace name."""
    if not _is_rfc1123_label(namespace):
        raise WorkloadProxyError('invalid_namespace', 'Namespace must be a lowercase RFC 1123 label.')
    if namespace in FORBIDDEN_K8S_NAMESPACES:
        raise WorkloadProxyError('forbidden_namespace', 'System and default namespaces are forbidden.')
    return namespace


def validate_container_names(containers: Sequence[str]) -> tuple[str, ...]:
    """Validate explicit non-empty Kubernetes container names."""
    if isinstance(containers, str) or not isinstance(containers, Sequence):
        raise WorkloadProxyError('invalid_containers', 'Containers must be a sequence of names.')
    cleaned: list[str] = []
    for raw in containers:
        if not isinstance(raw, str):
            raise WorkloadProxyError('invalid_containers', 'Container names must be strings.')
        for part in raw.split(','):
            name = part.strip()
            if not _is_rfc1123_label(name):
                raise WorkloadProxyError('invalid_container_name', 'Container name must be an RFC 1123 label.')
            if name not in cleaned:
                cleaned.append(name)
    if not cleaned or len(cleaned) > MAX_TARGETS:
        raise WorkloadProxyError('invalid_containers', 'Provide between 1 and 32 container names.')
    return tuple(cleaned)


def validate_compose_services(services: Sequence[str]) -> tuple[str, ...]:
    """Validate explicit Compose workload service names, excluding Workbench reserved services."""
    if isinstance(services, str) or not isinstance(services, Sequence):
        raise WorkloadProxyError('invalid_services', 'Services must be a sequence of names.')
    cleaned: list[str] = []
    for raw in services:
        if not isinstance(raw, str):
            raise WorkloadProxyError('invalid_services', 'Service names must be strings.')
        for part in raw.split(','):
            name = part.strip()
            if not _COMPOSE_SERVICE_RE.fullmatch(name):
                raise WorkloadProxyError('invalid_service_name', 'Service name must be lowercase alphanumeric/._-.')
            if name in RESERVED_WORKBENCH_SERVICES:
                raise WorkloadProxyError(
                    'reserved_workbench_service',
                    'Reserved Workbench services cannot be targeted by workload proxy injection.',
                )
            if name not in cleaned:
                cleaned.append(name)
    if not cleaned or len(cleaned) > MAX_TARGETS:
        raise WorkloadProxyError('invalid_services', 'Provide between 1 and 32 service names.')
    return tuple(cleaned)


def _check_clean_proxy_string(value: Any, code: str = 'invalid_proxy_url') -> str:
    if not isinstance(value, str) or not value or not value.isascii() or not value.isprintable():
        raise WorkloadProxyError(code, 'Value must be a non-empty printable ASCII string.')
    if any(ch.isspace() for ch in value) or any(ch in value for ch in ('$', '%', '?', '#')):
        raise WorkloadProxyError(code, 'Value contains forbidden characters or whitespace.')
    if '@' in value or CREDENTIAL_MARKER_RE.search(value):
        raise WorkloadProxyError('credentials_forbidden', 'Credentials and secret markers are forbidden.')
    return value


def validate_proxy_url(
    url: str,
    *,
    mode: Literal['k8s', 'compose'],
    namespace: str | None = None,
) -> tuple[str, str, int]:
    """Validate an operator-approved local HTTP proxy URL without credentials."""
    raw = _check_clean_proxy_string(url)
    try:
        parsed = urlsplit(raw)
    except ValueError:
        raise WorkloadProxyError('invalid_proxy_url', 'Malformed proxy URL.') from None
    if parsed.scheme.lower() != 'http':
        raise WorkloadProxyError('invalid_proxy_scheme', 'Only plain http:// local proxy URLs are allowed.')
    if parsed.username is not None or parsed.password is not None:
        raise WorkloadProxyError('credentials_forbidden', 'Credentials in proxy URLs are forbidden.')
    if parsed.path or parsed.query or parsed.fragment:
        raise WorkloadProxyError('invalid_proxy_url', 'Proxy URL must not contain a path, query, or fragment.')
    if not parsed.hostname:
        raise WorkloadProxyError('invalid_proxy_url', 'Proxy URL must include a host and explicit port.')
    try:
        port = parsed.port
    except ValueError:
        raise WorkloadProxyError('invalid_proxy_port', 'Proxy URL must specify a valid TCP port (1-65535).') from None
    if port is None or not 1 <= port <= 65535:
        raise WorkloadProxyError('invalid_proxy_port', 'Proxy URL must specify an explicit TCP port (1-65535).')

    host = parsed.hostname.lower()
    if host.endswith('.') or not host:
        raise WorkloadProxyError('invalid_proxy_host', 'Proxy host must not be empty or end with a dot.')
    if host in FORBIDDEN_HOSTS:
        raise WorkloadProxyError('forbidden_proxy_host', 'Metadata and cluster control-plane hosts are forbidden.')

    ip_obj = None
    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        pass

    if mode == 'k8s':
        if not namespace:
            raise WorkloadProxyError('invalid_namespace', 'Kubernetes proxy validation requires a namespace.')
        ns = validate_namespace(namespace)
        if ip_obj is not None or host == 'localhost':
            raise WorkloadProxyError(
                'k8s_proxy_must_be_same_namespace_service',
                'Kubernetes proxy URL must target a Service in the same namespace, never loopback or raw IP.',
            )
        parts = host.split('.')
        valid_same_ns = (
            (len(parts) == 3 and parts[2] == 'svc')
            or (len(parts) == 5 and parts[2:] == ['svc', 'cluster', 'local'])
        )
        if not valid_same_ns or not _is_rfc1123_label(parts[0]) or not _is_rfc1123_label(parts[1]):
            raise WorkloadProxyError(
                'k8s_proxy_must_be_same_namespace_service',
                'Kubernetes proxy host must be <service>.<namespace>.svc(.cluster.local).',
            )
        if parts[1] != ns:
            raise WorkloadProxyError(
                'cross_namespace_proxy_forbidden',
                'Cross-namespace proxy service URLs are forbidden.',
            )
        if parts[0] in ('kubernetes', 'metadata'):
            raise WorkloadProxyError('forbidden_proxy_host', 'Control-plane service names are forbidden.')
        canonical = f'http://{host}:{port}'
        return canonical, host, port

    if mode == 'compose':
        if ip_obj is not None:
            if str(ip_obj) not in BASE_LOOPBACK_NO_PROXY:
                raise WorkloadProxyError(
                    'compose_proxy_host_forbidden',
                    'Compose proxy IP must be loopback (127.0.0.1 or ::1).',
                )
            formatted_host = f'[{host}]' if ip_obj.version == 6 else host
            return f'http://{formatted_host}:{port}', host, port
        if host == 'localhost' or re.fullmatch(r'(?:[0-9]+|0x[0-9a-f]+)', host) or not _is_rfc1123_label(host):
            raise WorkloadProxyError(
                'compose_proxy_host_forbidden',
                'Compose proxy host must be a single-label service name or explicit loopback IP.',
            )
        return f'http://{host}:{port}', host, port

    raise WorkloadProxyError('invalid_mode', 'Unsupported workload proxy mode.')


def _validate_no_proxy_item(item: str) -> str:
    if not item or not item.isascii() or not item.isprintable():
        raise WorkloadProxyError('invalid_no_proxy', 'NO_PROXY entries must be printable ASCII.')
    if len(item) > 253 or any(ch.isspace() for ch in item):
        raise WorkloadProxyError('invalid_no_proxy', 'NO_PROXY entries must not contain whitespace or exceed 253 chars.')
    if any(ch in item for ch in ('*', '@', '$', ';', '"', "'", '://')):
        raise WorkloadProxyError('invalid_no_proxy', 'NO_PROXY entries must not contain wildcards, credentials, or $.')
    if '://' in item or CREDENTIAL_MARKER_RE.search(item):
        raise WorkloadProxyError('invalid_no_proxy', 'NO_PROXY entries must not contain URLs or credential markers.')

    host = item.removeprefix('.').split('/')[0]
    if host.count(':') == 1:
        host = host.partition(':')[0]
    if host in FORBIDDEN_HOSTS and host not in BASE_K8S_NO_PROXY:
        raise WorkloadProxyError('invalid_no_proxy', 'Metadata and control-plane hosts are forbidden.')

    # Allow IP or CIDR
    try:
        ipaddress.ip_address(item)
        return item
    except ValueError:
        pass
    try:
        ipaddress.ip_network(item, strict=False)
        return item
    except ValueError:
        pass

    candidate = item
    if candidate.startswith('.'):
        candidate = candidate[1:]
        if not candidate:
            raise WorkloadProxyError('invalid_no_proxy', 'Bare dot is not allowed in NO_PROXY.')
    if ':' in candidate and not candidate.startswith('['):
        host_part, _, port_part = candidate.rpartition(':')
        if not port_part.isdigit() or not 1 <= int(port_part) <= 65535:
            raise WorkloadProxyError('invalid_no_proxy', 'Invalid host:port entry in NO_PROXY.')
        candidate = host_part
    if not _is_rfc1123_subdomain(candidate):
        raise WorkloadProxyError('invalid_no_proxy', 'NO_PROXY entry must be a valid domain, suffix, IP, or CIDR.')
    return item


def build_no_proxy(
    *,
    mode: Literal['k8s', 'compose'],
    proxy_host: str,
    extra: Sequence[str] = (),
) -> str:
    """Build deterministic NO_PROXY exclusions including loopback and cluster internals."""
    base = BASE_K8S_NO_PROXY if mode == 'k8s' else BASE_LOOPBACK_NO_PROXY
    entries: list[str] = []

    def _add(entry: str) -> None:
        cleaned = _validate_no_proxy_item(entry)
        if cleaned not in entries:
            entries.append(cleaned)

    for item in base:
        _add(item)
    _add(proxy_host)

    if isinstance(extra, str):
        extra = [extra]
    for raw in extra:
        if not isinstance(raw, str):
            raise WorkloadProxyError('invalid_no_proxy', 'NO_PROXY entries must be strings.')
        for part in raw.split(','):
            stripped = part.strip()
            if stripped:
                _add(stripped)
    if len(entries) > MAX_NO_PROXY_ENTRIES:
        raise WorkloadProxyError('too_many_no_proxy_entries', 'Too many NO_PROXY entries.')
    return ','.join(entries)


def _default_policy_name(namespace: str) -> str:
    raw = f'proxy-workbench-workload-proxy-{namespace}'
    if len(raw) > 63:
        raw = raw[:50].rstrip('-') + '-' + hashlib.sha256(namespace.encode()).hexdigest()[:12]
    if not _is_rfc1123_subdomain(raw):
        raise WorkloadProxyError('invalid_policy_name', 'Derived policy name is invalid.')
    return raw


def _validate_policy_name(name: str) -> str:
    if not isinstance(name, str) or len(name) > 63 or not _is_rfc1123_subdomain(name):
        raise WorkloadProxyError('invalid_policy_name', 'Policy name must be an RFC 1123 subdomain <= 63 chars.')
    return name


def _env_guards(name: str, legacy: bool) -> list[dict[str, Any]]:
    names = (name, name.lower())
    if legacy:
        return [{'key': key, 'operator': 'AllNotIn', 'value': '{{ element.env[].name || `[]` }}'}
                for key in names]
    # AllNotIn interprets "*" and "?" in unrelated env names as wildcards.
    return [{'key': "{{ contains(element.env[].name || `[]`, '" + key + "') }}",
             'operator': 'Equals', 'value': False} for key in names]


def _env_mutations(guards: list[dict[str, Any]], name: str, value: str, legacy: bool) -> list[dict[str, Any]]:
    entry = {'name': name, 'value': value}
    guards = guards + _env_guards(name, legacy)
    containers = 'request.object.spec.containers'
    if legacy:
        # Reconstruct v1 solely to compare an existing manifest in full during lint.
        return [{
            'list': containers, 'preconditions': {'all': guards},
            'patchStrategicMerge': {'spec': {'containers': [{'name': '{{ element.name }}', 'env': [entry]}]}},
        }]

    # Strategic merge can move the selected container to the front of the Pod.
    # Append by index, or initialize the array if absent, null or empty.
    mutations = []
    for empty in (False, True):
        size = {'key': '{{ length(element.env || `[]`) }}',
                'operator': 'Equals' if empty else 'GreaterThan', 'value': 0}
        patch = {'op': 'add', 'path': '/spec/containers/{{elementIndex}}/env' + ('' if empty else '/-'),
                 'value': [entry] if empty else entry}
        mutations.append({
            'list': containers, 'preconditions': {'all': guards + [size]},
            'patchesJson6902': json.dumps([patch], separators=(',', ':')),
        })
    return mutations


def _env_entry(fe: dict[str, Any]) -> dict[str, Any]:
    """Read the first patch. Full template comparison also verifies the second branch."""
    if 'patchStrategicMerge' in fe:
        container = fe['patchStrategicMerge']['spec']['containers'][0]
        if set(container) != {'name', 'env'} or container['name'] != '{{ element.name }}':
            raise WorkloadProxyError('forbidden_container_mutation', 'Only environment changes are supported.')
        return container['env'][0]
    try:
        patch, = json.loads(fe['patchesJson6902'])
        if patch['op'] == 'add' and patch['path'] == '/spec/containers/{{elementIndex}}/env/-':
            return patch['value']
    except (ValueError, KeyError, TypeError, RecursionError):
        pass
    raise WorkloadProxyError('forbidden_container_mutation', 'Only environment changes are supported.')


def generate_kyverno_policy(
    *,
    namespace: str,
    proxy_url: str,
    containers: Sequence[str],
    no_proxy: Sequence[str] = (),
    policy_name: str | None = None,
    gateway_selector: dict[str, str] | None = None,
    _legacy: bool = False,
) -> dict[str, Any]:
    """Generate an opt-in Kyverno ClusterPolicy limited to one labeled namespace and containers."""
    ns = validate_namespace(namespace)
    canonical_url, proxy_host, _port = validate_proxy_url(proxy_url, mode='k8s', namespace=ns)
    wide = gateway_selector is not None
    if wide:
        if containers or not isinstance(gateway_selector, dict) or not gateway_selector:
            raise WorkloadProxyError('invalid_scope', 'Namespace mode requires a gateway selector and no container list.')
        for key, value in gateway_selector.items():
            prefix, sep, label = key.rpartition('/') if isinstance(key, str) else ('', '', '')
            if ((sep and not _is_rfc1123_subdomain(prefix)) or
                    any(not isinstance(part, str) or not re.fullmatch(
                        r'[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,61}[A-Za-z0-9])?', part)
                        for part in (label, value))):
                raise WorkloadProxyError('invalid_gateway_selector', 'Expected exact Kubernetes gateway labels.')
    target_containers = () if wide else validate_container_names(containers)
    no_proxy_str = build_no_proxy(mode='k8s', proxy_host=proxy_host, extra=no_proxy)
    resolved_name = _validate_policy_name(policy_name) if policy_name is not None else _default_policy_name(
        'all-' + ns if wide else ns)

    rule_specs = (
        ('inject-http-proxy', 'HTTP_PROXY', canonical_url),
        ('inject-https-proxy', 'HTTPS_PROXY', canonical_url),
        ('inject-no-proxy', 'NO_PROXY', no_proxy_str),
    )

    rules: list[dict[str, Any]] = []
    for rule_name, upper_var, env_value in rule_specs:
        guards = []
        condition = ('contains(split(request.object.metadata.annotations."' + CONTAINERS_ANNOTATION
                     + "\" || '', ','), element.name)")
        if wide:
            condition = ("contains(keys(request.object.metadata.annotations || `{}`), '"
                         + CONTAINERS_ANNOTATION + "') == `false` || " + condition)
        else:
            guards.append({'key': '{{ element.name }}', 'operator': 'AnyIn', 'value': list(target_containers)})
        guards.extend([
            {'key': '{{ ' + condition + ' }}', 'operator': 'Equals', 'value': True},
            {'key': '{{ length(element.envFrom || `[]`) }}', 'operator': 'Equals', 'value': 0},
        ])
        rules.append({
            'name': rule_name,
            'skipBackgroundRequests': True,
            'match': {
                'any': [
                    {
                        'resources': {
                            'kinds': ['Pod'],
                            'operations': ['CREATE'],
                            'namespaces': [ns],
                            'namespaceSelector': {
                                'matchLabels': {OPT_IN_KEY: OPT_IN_VALUE},
                            },
                            'selector': {
                                'matchLabels': {OPT_IN_KEY: OPT_IN_VALUE},
                            },
                        },
                    },
                ],
            },
            'exclude': {
                'any': [
                    {'resources': {'namespaces': list(SYSTEM_EXCLUDE_NAMESPACES)}},
                    {'resources': {'annotations': {OPT_IN_KEY: 'disabled'}}},
                    {'resources': {'annotations': {OPT_IN_KEY: 'false'}}},
                    {'resources': {'selector': {'matchLabels': {OPT_IN_KEY: 'disabled'}}}},
                ],
            },
            'preconditions': {
                'all': [
                    {
                        'key': "{{ request.object.spec.hostNetwork || `false` }}",
                        'operator': 'Equals',
                        'value': False,
                    },
                    {
                        'key': (
                            '{{ request.object.metadata.annotations."'
                            + OPT_IN_KEY + '" || \'enabled\' }}'
                        ),
                        'operator': 'Equals',
                        'value': OPT_IN_VALUE,
                    },
                ],
            },
            'mutate': {'foreach': _env_mutations(guards, upper_var, env_value, _legacy)},
        })

    policy = {
        'apiVersion': KYVERNO_API_VERSION,
        'kind': 'ClusterPolicy',
        'metadata': {
            'name': resolved_name,
            'labels': {
                'app.kubernetes.io/managed-by': 'proxy-workbench',
                'proxy-workbench.local/component': 'workload-proxy',
                'proxy-workbench.local/schema': str(1 if _legacy else SCHEMA),
            },
            'annotations': {
                KYVERNO_AUTOGEN_ANNOTATION: 'none',
                'policies.kyverno.io/title': 'Optional Proxy Workbench Workload Proxy',
                'policies.kyverno.io/category': 'Proxy Workbench',
                'policies.kyverno.io/description': (
                    'Opt-in HTTP_PROXY/HTTPS_PROXY/NO_PROXY injection for explicitly '
                    'labeled containers in one labeled namespace without modifying existing env variables.'
                ),
            },
        },
        'spec': {
            'admission': True,
            'background': False,
            'mutateExistingOnPolicyUpdate': False,
            'failurePolicy': 'Ignore',
            'rules': rules,
        },
    }


    if wide:
        annotations = policy['metadata']['annotations']
        annotations[SCOPE_KEY] = 'namespace'
        annotations['policies.kyverno.io/description'] = (
            'Inject missing proxy variables in regular containers of new Pods in one labeled namespace.'
        )
        for rule in rules:
            resources = rule['match']['any'][0]['resources']
            del resources['selector']
            rule['exclude']['any'].append({'resources': {'selector': {'matchLabels': dict(gateway_selector)}}})
            # Respect Pod-level opt-outs and any narrower container allowlist already present.
            rule['preconditions']['all'].append({
                'key': '{{ request.object.metadata.labels."' + OPT_IN_KEY + '" || \'enabled\' }}',
                'operator': 'Equals', 'value': OPT_IN_VALUE,
            })
    return policy


def _parse_kv_mapping(raw: Any, *, field_name: str) -> dict[str, str]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        result: dict[str, str] = {}
        for key, val in raw.items():
            if not isinstance(key, str):
                raise WorkloadProxyError('invalid_base_compose', f'{field_name} keys must be strings.')
            result[key] = '' if val is None else str(val)
        return result
    if isinstance(raw, list):
        result = {}
        for item in raw:
            if not isinstance(item, str):
                raise WorkloadProxyError('invalid_base_compose', f'{field_name} list entries must be strings.')
            k, _, v = item.partition('=')
            if k in result:
                raise WorkloadProxyError('duplicate_entry', 'Duplicate environment or label names are forbidden.')
            result[k] = v
        return result
    raise WorkloadProxyError('invalid_base_compose', f'{field_name} must be a mapping or list.')


def _validate_base_compose(base_compose: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(base_compose, dict) or not isinstance(base_compose.get('services'), dict):
        raise WorkloadProxyError('invalid_base_compose', 'Base Compose file must contain a services mapping.')
    if 'include' in base_compose:
        raise WorkloadProxyError('opaque_base_compose', 'Resolve Compose includes before generating an override.')
    services = base_compose['services']
    for svc_name, svc_def in services.items():
        if not isinstance(svc_name, str) or not isinstance(svc_def, dict):
            raise WorkloadProxyError('invalid_base_compose', 'Each service in base Compose must be a mapping.')
        # Even a non-target service could inherit our patch via extends.
        if 'extends' in svc_def:
            raise WorkloadProxyError('opaque_base_compose', 'Resolve service inheritance before generating an override.')
    return services


def _opaque_service(svc_def: dict[str, Any]) -> bool:
    if 'env_file' in svc_def or 'label_file' in svc_def:
        return True
    for field in ('environment', 'labels'):
        mapping = _parse_kv_mapping(svc_def.get(field), field_name=field)
        if any('$' in name or name.strip() != name for name in mapping):
            return True
        if field == 'labels' and '$' in mapping.get(OPT_IN_KEY, ''):
            return True
    return False


def _service_opted_out(svc_def: dict[str, Any]) -> bool:
    labels = _parse_kv_mapping(svc_def.get('labels'), field_name='labels')
    return OPT_IN_KEY in labels and labels[OPT_IN_KEY] != OPT_IN_VALUE


def generate_compose_override(
    *,
    proxy_url: str,
    services: Sequence[str],
    no_proxy: Sequence[str] = (),
    base_compose: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate an environment-only Docker Compose override for named workload services."""
    canonical_url, proxy_host, _port = validate_proxy_url(proxy_url, mode='compose')
    target_services = validate_compose_services(services)
    no_proxy_str = build_no_proxy(mode='compose', proxy_host=proxy_host, extra=no_proxy)
    desired_values = {
        'HTTP_PROXY': canonical_url,
        'HTTPS_PROXY': canonical_url,
        'NO_PROXY': no_proxy_str,
    }

    if base_compose is None:
        raise WorkloadProxyError('missing_base_compose', 'Provide a base Compose file.')

    base_services = _validate_base_compose(base_compose)
    override_services: dict[str, dict[str, dict[str, str]]] = {}
    for name in target_services:
        if name not in base_services:
            raise WorkloadProxyError('unknown_base_service', 'Requested service is missing from base Compose file.')
        svc_def = base_services[name]
        if name == proxy_host:
            raise WorkloadProxyError('gateway_target', 'A Compose gateway cannot proxy itself.')
        if _opaque_service(svc_def) or _service_opted_out(svc_def):
            continue
        existing_env = _parse_kv_mapping(svc_def.get('environment'), field_name='environment')
        injected: dict[str, str] = {}
        for upper, lower in PROXY_ENV_PAIRS:
            if upper not in existing_env and lower not in existing_env:
                injected[upper] = desired_values[upper]
        if injected:
            override_services[name] = {'environment': injected}

    if not override_services:
        raise WorkloadProxyError(
            'no_effective_services',
            'No eligible services remain after checking opt-outs, opaque sources and existing variables.',
        )
    return {'services': override_services}


def _scan_secrets(value: Any, path: str, errors: list[dict[str, str]]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key == 'valueFrom':
                errors.append({
                    'code': 'value_from_forbidden',
                    'path': f'{path}.{key}',
                    'message': 'valueFrom references are not allowed in workload proxy manifests.',
                })
            _scan_secrets(item, f'{path}.*', errors)
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            _scan_secrets(item, f'{path}[{idx}]', errors)
    elif isinstance(value, str):
        if '$' in value:
            errors.append({
                'code': 'interpolation_forbidden',
                'path': path,
                'message': 'Variable interpolation ($) is forbidden.',
            })
        elif '@' in value or CREDENTIAL_MARKER_RE.search(value):
            errors.append({
                'code': 'credentials_forbidden',
                'path': path,
                'message': 'Credentials or secret markers are forbidden in static manifests.',
            })


def _add_issue(bucket: list[dict[str, str]], code: str, path: str, message: str) -> None:
    bucket.append({'code': code, 'path': path, 'message': message})


def lint_kyverno_policy(doc: Any) -> dict[str, Any]:
    """Autonomously validate all safety and scoping invariants of a Kyverno ClusterPolicy."""
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    if not isinstance(doc, dict):
        _add_issue(errors, 'invalid_document', '$', 'Policy document must be a JSON/YAML object.')
        return {'ok': False, 'kind': 'kyverno', 'errors': errors, 'warnings': warnings, 'summary': {}}

    _scan_secrets(doc, '$', errors)

    if doc.get('apiVersion') != KYVERNO_API_VERSION:
        _add_issue(errors, 'invalid_api_version', '$.apiVersion', 'apiVersion must be kyverno.io/v1.')
    if doc.get('kind') != 'ClusterPolicy':
        _add_issue(errors, 'invalid_kind', '$.kind', 'kind must be ClusterPolicy.')

    metadata = doc.get('metadata')
    policy_name = None
    if not isinstance(metadata, dict):
        _add_issue(errors, 'missing_metadata', '$.metadata', 'metadata must be an object.')
    else:
        policy_name = metadata.get('name')
        if not isinstance(policy_name, str) or len(policy_name) > 63 or not _is_rfc1123_subdomain(policy_name):
            _add_issue(errors, 'invalid_policy_name', '$.metadata.name', 'Policy name must be an RFC 1123 subdomain <= 63 chars.')
        annotations = metadata.get('annotations')
        if not isinstance(annotations, dict) or annotations.get(KYVERNO_AUTOGEN_ANNOTATION) != 'none':
            _add_issue(
                errors,
                'autogen_not_disabled',
                '$.metadata.annotations',
                'autogen-controllers annotation must be set to "none".',
            )

    spec = doc.get('spec')
    if not isinstance(spec, dict):
        _add_issue(errors, 'missing_spec', '$.spec', 'spec must be an object.')
        return {'ok': False, 'kind': 'kyverno', 'errors': errors, 'warnings': warnings, 'summary': {}}

    if spec.get('background') is not False:
        _add_issue(errors, 'background_must_be_false', '$.spec.background', 'spec.background must be false.')
    if spec.get('mutateExistingOnPolicyUpdate') is not False:
        _add_issue(
            errors,
            'mutate_existing_must_be_false',
            '$.spec.mutateExistingOnPolicyUpdate',
            'spec.mutateExistingOnPolicyUpdate must be false.',
        )

    rules = spec.get('rules')
    if not isinstance(rules, list) or not rules:
        _add_issue(errors, 'missing_rules', '$.spec.rules', 'spec.rules must be a non-empty list.')
        return {'ok': False, 'kind': 'kyverno', 'errors': errors, 'warnings': warnings, 'summary': {}}

    # Extract the supported parameters and regenerate the whole policy. Checking
    # only substrings of JMESPath leaves room for altered guards or extra rules.
    summary: dict[str, Any] = {}
    try:
        if len(rules) != 3:
            code = 'missing_no_proxy_rule' if len(rules) < 3 else 'unexpected_rules'
            raise WorkloadProxyError(code, 'Expected exactly three proxy environment rules.')
        wide = metadata.get('annotations', {}).get(SCOPE_KEY) == 'namespace'
        legacy = metadata.get('labels', {}).get('proxy-workbench.local/schema') == '1'
        for rule in rules:
            if any(key in rule for key in ('validate', 'generate', 'verifyImages', 'context')):
                raise WorkloadProxyError('forbidden_rule_type', 'Only generated mutate rules are supported.')
            resources = rule['match']['any'][0]['resources']
            ns = resources['namespaces'][0]
            if isinstance(ns, str) and ('*' in ns or '?' in ns):
                raise WorkloadProxyError('wildcard_namespace_forbidden', 'Wildcards in namespaces are forbidden.')
            validate_namespace(ns)
            for selector, code in (('namespaceSelector', 'missing_namespace_selector'), ('selector', 'missing_pod_selector')):
                if wide and selector == 'selector':
                    continue
                if resources.get(selector) != {'matchLabels': {OPT_IN_KEY: OPT_IN_VALUE}}:
                    raise WorkloadProxyError(code, 'Namespace and Pod opt-in labels are required.')
            fe = rule['mutate']['foreach'][0]
            if fe['list'] != 'request.object.spec.containers':
                raise WorkloadProxyError('forbidden_foreach_list', 'Only regular containers may be targeted.')
            entry = _env_entry(fe)
            name = entry['name']
            if name not in PROXY_ENV_VARS or not isinstance(entry['value'], str):
                raise WorkloadProxyError('invalid_env_entry', 'Only static proxy environment entries are supported.')
            if name == 'NO_PROXY':
                if not set(BASE_K8S_NO_PROXY).issubset(entry['value'].split(',')):
                    raise WorkloadProxyError('missing_mandatory_no_proxy', 'Missing required NO_PROXY entries.')
            else:
                validate_proxy_url(entry['value'], mode='k8s', namespace=ns)
            if any(guard not in fe['preconditions']['all'] for guard in _env_guards(name, legacy)):
                raise WorkloadProxyError('missing_existing_env_guard', 'Upper and lowercase guards are required.')

        params = _extract_k8s_policy_spec(doc)
        expected = generate_kyverno_policy(
            namespace=params['namespace'],
            proxy_url=params['vars']['HTTP_PROXY'],
            no_proxy=params['vars']['NO_PROXY'].split(','),
            containers=params['containers'],
            policy_name=policy_name,
            gateway_selector=params['gateway_selector'], _legacy=legacy,
        )
        # JSON comparison also distinguishes true/false from 1/0.
        if json.dumps(doc, sort_keys=True) != json.dumps(expected, sort_keys=True):
            raise WorkloadProxyError('unexpected_policy', 'Policy differs from the supported scoped template.')
        if legacy:
            _add_issue(warnings, 'legacy_policy', '$.metadata.labels',
                       'Schema 1 can reorder containers. Regenerate the policy with workload-proxy k8s.')
        summary = {
            'policy_name': policy_name,
            'namespaces': [params['namespace']],
            'containers': params['containers'],
            'injected_vars': sorted(params['vars']),
        }
        if wide:
            summary['scope'] = 'namespace'
            summary['excluded_gateway'] = params['gateway_selector']
    except WorkloadProxyError as exc:
        _add_issue(errors, exc.code, '$.spec.rules', exc.message)
    except (AttributeError, IndexError, KeyError, TypeError):
        _add_issue(errors, 'invalid_structure', '$.spec.rules', 'Incomplete or invalid policy structure.')
    return {'ok': not errors, 'kind': 'kyverno', 'errors': errors, 'warnings': warnings, 'summary': summary}


def lint_compose_override(doc: Any, *, base_compose: dict[str, Any] | None = None) -> dict[str, Any]:
    """Autonomously validate safety and non-interference of a Compose override file."""
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    if not isinstance(doc, dict):
        _add_issue(errors, 'invalid_document', '$', 'Compose override must be a JSON/YAML object.')
        return {'ok': False, 'kind': 'compose', 'errors': errors, 'warnings': warnings, 'summary': {}}

    _scan_secrets(doc, '$', errors)

    if set(doc.keys()) != {'services'}:
        _add_issue(errors, 'unexpected_top_level_keys', '$', 'Compose override must contain only top-level "services".')

    services = doc.get('services')
    if not isinstance(services, dict) or not services:
        _add_issue(errors, 'invalid_services', '$.services', 'Compose override services must be a non-empty mapping.')
        return {'ok': False, 'kind': 'compose', 'errors': errors, 'warnings': warnings, 'summary': {}}

    base_services: dict[str, dict[str, Any]] | None = None
    if base_compose is None:
        _add_issue(errors, 'missing_base_compose', '$', 'Provide a base Compose file to check service scope.')
    else:
        try:
            base_services = _validate_base_compose(base_compose)
        except WorkloadProxyError as exc:
            _add_issue(errors, exc.code, '$.base_compose', exc.message)
            base_services = None

    if len(services) > MAX_TARGETS:
        _add_issue(errors, 'invalid_services', '$.services', 'Too many Compose override services.')
    service_names: list[str] = []
    for index, (svc_name, svc_def) in enumerate(services.items()):
        s_path = f'$.services[{index}]'
        if not isinstance(svc_name, str) or not _COMPOSE_SERVICE_RE.fullmatch(svc_name):
            _add_issue(errors, 'invalid_service_name', s_path, 'Service name must be lowercase alphanumeric/._-.')
            continue
        if svc_name in RESERVED_WORKBENCH_SERVICES:
            _add_issue(
                errors,
                'reserved_workbench_service',
                s_path,
                'Reserved Workbench services cannot be modified by workload proxy overrides.',
            )
            continue
        service_names.append(svc_name)

        if not isinstance(svc_def, dict) or set(svc_def.keys()) != {'environment'}:
            _add_issue(
                errors,
                'forbidden_service_keys',
                s_path,
                'Override service entry must contain only "environment" (no ports, volumes, networks, or commands).',
            )
            continue

        env_map = svc_def.get('environment')
        if not isinstance(env_map, dict) or not env_map:
            _add_issue(errors, 'invalid_environment', f'{s_path}.environment', 'environment must be a non-empty mapping.')
            continue

        proxy_hosts: set[str] = set()
        no_proxy_parts: list[str] = []
        for var_name, var_value in env_map.items():
            v_path = f'{s_path}.environment'
            if var_name not in PROXY_ENV_VARS:
                _add_issue(errors, 'forbidden_env_var', v_path, 'Only HTTP_PROXY, HTTPS_PROXY, and NO_PROXY are allowed.')
                continue
            if not isinstance(var_value, str) or not var_value:
                _add_issue(errors, 'invalid_env_value', v_path, 'Environment variable value must be a non-empty string.')
                continue
            if var_name in ('HTTP_PROXY', 'HTTPS_PROXY'):
                try:
                    _canon, host, _port = validate_proxy_url(var_value, mode='compose')
                    proxy_hosts.add(host)
                except WorkloadProxyError as exc:
                    _add_issue(errors, exc.code, v_path, exc.message)
            else:
                parts = [p.strip() for p in var_value.split(',') if p.strip()]
                if not parts:
                    _add_issue(errors, 'invalid_no_proxy', v_path, 'NO_PROXY must not be empty.')
                else:
                    for part in parts:
                        try:
                            cleaned = _validate_no_proxy_item(part)
                            if cleaned not in no_proxy_parts:
                                no_proxy_parts.append(cleaned)
                        except WorkloadProxyError as exc:
                            _add_issue(errors, exc.code, v_path, exc.message)
                    for base_entry in BASE_LOOPBACK_NO_PROXY:
                        if base_entry not in parts:
                            _add_issue(
                                errors,
                                'missing_mandatory_no_proxy',
                                v_path,
                                f'NO_PROXY must include {base_entry}.',
                            )

        if svc_name in proxy_hosts:
            _add_issue(errors, 'gateway_target', s_path, 'A Compose gateway cannot proxy itself.')
        if proxy_hosts and no_proxy_parts:
            for host in proxy_hosts:
                if host not in no_proxy_parts:
                    _add_issue(errors, 'proxy_host_missing_from_no_proxy', s_path, 'NO_PROXY must exclude the proxy host.')

        if base_services is not None:
            if svc_name not in base_services:
                _add_issue(errors, 'unknown_base_service', s_path, 'Service does not exist in base Compose file.')
                continue
            base_svc = base_services[svc_name]
            if _opaque_service(base_svc):
                _add_issue(errors, 'opaque_service', s_path, 'Service has external or indeterminate environment or labels.')
            if _service_opted_out(base_svc):
                _add_issue(errors, 'opted_out_service_targeted', s_path, 'Override must not target an opted-out service.')
            base_env = _parse_kv_mapping(base_svc.get('environment'), field_name='environment')
            for upper, lower in PROXY_ENV_PAIRS:
                if upper in env_map and (upper in base_env or lower in base_env):
                    _add_issue(
                        errors,
                        'overwrites_existing_env',
                        f'{s_path}.environment.{upper}',
                        f'Override would overwrite user-defined {upper}/{lower} in base Compose.',
                    )
            if ('HTTP_PROXY' in env_map or 'HTTPS_PROXY' in env_map) and (
                'NO_PROXY' not in env_map and 'NO_PROXY' not in base_env and 'no_proxy' not in base_env
            ):
                _add_issue(
                    errors,
                    'missing_effective_no_proxy',
                    s_path,
                    'Neither base Compose nor override defines NO_PROXY for proxied service.',
                )

    summary = {'services': service_names} if not errors else {}
    return {'ok': not errors, 'kind': 'compose', 'errors': errors, 'warnings': warnings, 'summary': summary}


def _extract_k8s_policy_spec(policy_doc: dict[str, Any]) -> dict[str, Any]:
    rules = policy_doc['spec']['rules']
    ns = rules[0]['match']['any'][0]['resources']['namespaces'][0]
    containers: list[str] = []
    vars_map: dict[str, str] = {}
    for rule in rules:
        fe = rule['mutate']['foreach'][0]
        for cond in fe['preconditions']['all']:
            if cond.get('key') == '{{ element.name }}' and isinstance(cond.get('value'), list):
                for cname in cond['value']:
                    if cname not in containers:
                        containers.append(cname)
        env_item = _env_entry(fe)
        vars_map[env_item['name']] = env_item['value']
    return {
        'policy_name': policy_doc['metadata']['name'],
        'gateway_selector': (rules[0]['exclude']['any'][-1]['resources']['selector']['matchLabels']
                             if policy_doc['metadata']['annotations'].get(SCOPE_KEY) == 'namespace' else None),
        'namespace': ns,
        'containers': containers,
        'vars': vars_map,
    }


def _collect_k8s_manifests(
    doc: Any,
    *,
    namespaces_map: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    pods: list[dict[str, Any]] = []
    ns_map = dict(namespaces_map or {})
    items = doc.get('items') if isinstance(doc, dict) and doc.get('kind') == 'List' else [doc]
    if not isinstance(items, list):
        raise WorkloadProxyError('invalid_manifest_list', 'Kubernetes manifests must be a Pod or List of resources.')
    for item in items:
        if not isinstance(item, dict):
            raise WorkloadProxyError('invalid_manifest', 'Each Kubernetes item must be an object.')
        kind = item.get('kind')
        if kind == 'Pod':
            pods.append(item)
        elif kind == 'Namespace':
            meta = item.get('metadata')
            if isinstance(meta, dict) and isinstance(meta.get('name'), str):
                if meta['name'] in ns_map:
                    raise WorkloadProxyError('duplicate_namespace', 'Namespace was supplied more than once.')
                ns_map[meta['name']] = item
        else:
            raise WorkloadProxyError('unsupported_k8s_kind', 'Only Pod, Namespace, and List manifests are supported.')
    return pods, ns_map


def evaluate_kyverno_pods(
    policy_doc: dict[str, Any],
    pods_doc: Any,
    *,
    namespaces_map: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Statically evaluate a linted Kyverno ClusterPolicy against fixed local Pod manifests."""
    lint_report = lint_kyverno_policy(policy_doc)
    if not lint_report['ok']:
        raise WorkloadProxyError('invalid_kyverno_policy', 'Kyverno policy failed lint checks before evaluation.')

    extracted = _extract_k8s_policy_spec(policy_doc)
    target_ns = extracted['namespace']
    allowed_containers = set(extracted['containers'])
    gateway_selector = extracted['gateway_selector']
    wide = gateway_selector is not None
    vars_map = extracted['vars']

    pods, ns_map = _collect_k8s_manifests(pods_doc, namespaces_map=namespaces_map)
    ns_obj = ns_map.get(target_ns)
    if ns_obj is not None:
        ns_labels = (ns_obj.get('metadata') or {}).get('labels') or {}
        target_ns_enabled = isinstance(ns_labels, dict) and ns_labels.get(OPT_IN_KEY) == OPT_IN_VALUE
    else:
        target_ns_enabled = False

    results: list[dict[str, Any]] = []
    counts: dict[str, int] = {}

    for pod in pods:
        meta = pod.get('metadata') if isinstance(pod.get('metadata'), dict) else {}
        pod_name = str(meta.get('name') or '<unnamed>')
        pod_ns = str(meta.get('namespace') or 'default')
        pod_labels = meta.get('labels') if isinstance(meta.get('labels'), dict) else {}
        pod_annotations = meta.get('annotations') if isinstance(meta.get('annotations'), dict) else {}
        spec = pod.get('spec') if isinstance(pod.get('spec'), dict) else {}
        host_network = bool(spec.get('hostNetwork', False))
        containers = spec.get('containers') if isinstance(spec.get('containers'), list) else []

        opt_out_pod = (pod_annotations.get(OPT_IN_KEY) or OPT_IN_VALUE) != OPT_IN_VALUE
        pod_opted_in = pod_labels.get(OPT_IN_KEY) == OPT_IN_VALUE
        if wide:
            pod_opted_in = (pod_labels.get(OPT_IN_KEY) or OPT_IN_VALUE) == OPT_IN_VALUE
        annotation = pod_annotations.get(CONTAINERS_ANNOTATION, '')
        ann_containers = annotation.split(',') if isinstance(annotation, str) else []

        for container in containers:
            if not isinstance(container, dict):
                continue
            cname = str(container.get('name') or '<unnamed>')
            raw_env = container.get('env') if isinstance(container.get('env'), list) else []
            existing_names: set[str] = set()
            existing_display: dict[str, str] = {}
            for entry in raw_env:
                if isinstance(entry, dict) and isinstance(entry.get('name'), str):
                    ename = entry['name']
                    if ename not in _ALL_PROXY_ENV_NAMES:
                        continue
                    existing_names.add(ename)
                    if 'valueFrom' in entry:
                        existing_display[ename] = '<valueFrom>'
                    else:
                        existing_display[ename] = '<defined>'

            injected: dict[str, str] = {}
            preserved: dict[str, str] = {}
            classification: str

            if pod_ns != target_ns or not target_ns_enabled:
                classification = 'unmatched_namespace'
            elif wide and all(pod_labels.get(k) == v for k, v in gateway_selector.items()):
                classification = 'gateway_skipped'
            elif opt_out_pod or not pod_opted_in:
                classification = 'opt_out'
            elif host_network:
                classification = 'host_network_skipped'
            elif ((not wide and cname not in allowed_containers) or
                  ((not wide or CONTAINERS_ANNOTATION in pod_annotations) and cname not in ann_containers)):
                classification = 'unmatched_container'
            elif container.get('envFrom'):
                classification = 'env_from_skipped'
            else:
                for upper, lower in PROXY_ENV_PAIRS:
                    if upper not in vars_map:
                        continue
                    if upper in existing_names:
                        preserved[upper] = existing_display[upper]
                    elif lower in existing_names:
                        preserved[lower] = existing_display[lower]
                    else:
                        injected[upper] = vars_map[upper]

                if injected and preserved:
                    classification = 'partial_already_set'
                elif injected:
                    classification = 'clean'
                else:
                    classification = 'already_set'

            effective = dict(existing_display)
            effective.update(injected)
            counts[classification] = counts.get(classification, 0) + 1
            results.append({
                'pod': pod_name,
                'namespace': pod_ns,
                'container': cname,
                'classification': classification,
                'injected': injected,
                'preserved': preserved,
                'unchanged': not injected,
                'effective_env': effective,
            })

    return {
        'ok': True,
        'kind': 'kyverno',
        'policy_name': extracted['policy_name'],
        'target_namespace': target_ns,
        'warnings': lint_report['warnings'],
        'namespace_label_assumed': False,
        'namespace_manifest_present': ns_obj is not None,
        'summary_counts': counts,
        'results': results,
        'engine_verification': {
            'kyverno_cli_executed': False,
            'cluster_applied': False,
            'note': 'Local static evaluation only; real Kyverno engine interpretation and cluster admission are not executed.',
        },
    }


def evaluate_compose(override_doc: dict[str, Any], base_compose_doc: dict[str, Any]) -> dict[str, Any]:
    """Statically evaluate a linted Compose override against a fixed local base Compose file."""
    lint_report = lint_compose_override(override_doc, base_compose=base_compose_doc)
    if not lint_report['ok']:
        raise WorkloadProxyError('invalid_compose_override', 'Compose override failed lint checks before evaluation.')

    base_services = _validate_base_compose(base_compose_doc)
    override_services = override_doc['services']

    results: list[dict[str, Any]] = []
    counts: dict[str, int] = {}

    for svc_name, svc_def in base_services.items():
        base_env = _parse_kv_mapping(svc_def.get('environment'), field_name='environment')
        over_env = override_services.get(svc_name, {}).get('environment', {})
        preserved = {k: '<defined>' for k in base_env if k in _ALL_PROXY_ENV_NAMES}
        injected = dict(over_env)

        if svc_name in RESERVED_WORKBENCH_SERVICES:
            classification = 'reserved_workbench_service'
        elif _opaque_service(svc_def):
            classification = 'opaque_service'
        elif _service_opted_out(svc_def):
            classification = 'opt_out'
        elif injected and preserved:
            classification = 'partial_already_set'
        elif injected:
            classification = 'clean'
        elif preserved:
            classification = 'already_set'
        else:
            classification = 'unmatched_service'

        effective = dict(preserved)
        effective.update(injected)
        counts[classification] = counts.get(classification, 0) + 1
        results.append({
            'service': svc_name,
            'classification': classification,
            'injected': injected,
            'preserved': preserved,
            'unchanged': not injected,
            'effective_env': effective,
        })

    return {
        'ok': True,
        'kind': 'compose',
        'summary_counts': counts,
        'results': results,
    }


KUSTOMIZE_API = 'kustomize.config.k8s.io/v1beta1'
# Paths lead to Pod templates, never to the controller's own container-like fields.
_TEMPLATES = {
    'Deployment': ('apps/v1', ('spec', 'template')),
    'StatefulSet': ('apps/v1', ('spec', 'template')),
    'DaemonSet': ('apps/v1', ('spec', 'template')),
    'Job': ('batch/v1', ('spec', 'template')),
    'CronJob': ('batch/v1', ('spec', 'jobTemplate', 'spec', 'template')),
    'Pod': ('v1', ()),
}


def _mapping(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise WorkloadProxyError('invalid_manifest', 'Expected a Kubernetes object.')
    return value


def _kustomize_base(path: Path) -> dict[tuple[str, str, str], dict[str, Any]]:
    """Only direct local resources. Do not follow nested bases or generator references."""
    if (path.name not in ('kustomization.yaml', 'kustomization.yml', 'Kustomization')
            or not _is_rfc1123_label(path.parent.name)
            or CREDENTIAL_MARKER_RE.search(path.parent.name)):
        raise WorkloadProxyError('invalid_base', 'Use a local Kustomization in a simple named directory.')
    doc = _mapping(load_json_yaml(path))
    resources = doc.get('resources')
    if (set(doc) != {'apiVersion', 'kind', 'resources'} or doc['apiVersion'] != KUSTOMIZE_API
            or doc['kind'] != 'Kustomization' or not isinstance(resources, list)
            or not 1 <= len(resources) <= MAX_TARGETS + 2):
        raise WorkloadProxyError('invalid_base', 'Expected a resources-only local Kustomization.')
    objects = {}
    versions = {kind: version for kind, (version, _) in _TEMPLATES.items()}
    versions.update(Namespace='v1', Service='v1')
    for filename in resources:
        if (not isinstance(filename, str)
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,126}\.(?:json|ya?ml)', filename)):
            raise WorkloadProxyError('invalid_resource', 'Use a simple local resource file name.')
        obj = _mapping(load_json_yaml(path.parent / filename))
        meta = _mapping(obj.get('metadata'))
        kind, name = obj.get('kind'), meta.get('name')
        namespace = meta.get('namespace', '')
        if (not isinstance(kind, str) or kind not in versions or obj.get('apiVersion') != versions[kind]
                or not _is_rfc1123_subdomain(name)
                or (namespace != '' if kind == 'Namespace' else not _is_rfc1123_label(namespace))):
            raise WorkloadProxyError('invalid_resource', 'Unsupported resource or incomplete resource identity.')
        key = (kind, namespace, name)
        if key in objects:
            raise WorkloadProxyError('duplicate_resource', 'A Kubernetes identity occurs more than once.')
        objects[key] = obj
    return objects


def _check_proxy_service(service: dict[str, Any], port: int) -> None:
    spec = _mapping(service.get('spec'))
    ports = spec.get('ports')
    selector = spec.get('selector')
    if (spec.get('type', 'ClusterIP') != 'ClusterIP' or spec.get('clusterIP') == 'None'
            or 'externalName' in spec or 'externalIPs' in spec
            or not isinstance(selector, dict) or not selector
            or not all(isinstance(k, str) and k and isinstance(v, str) and v for k, v in selector.items())
            or not isinstance(ports, list)
            or not any(isinstance(item, dict) and type(item.get('port')) is int
                       and item['port'] == port and item.get('protocol', 'TCP') == 'TCP' for item in ports)):
        raise WorkloadProxyError('invalid_gateway_service', 'Expected a selected internal ClusterIP Service and TCP port.')


def _overlay_patch(workload, namespace, ns_obj, policy, selector):
    kind, meta = workload['kind'], workload['metadata']
    version, path = _TEMPLATES[kind]
    template = workload
    for part in path:
        template = _mapping(template.get(part))
    pod_meta = _mapping(template.get('metadata'))
    labels = _mapping(pod_meta.get('labels'))
    annotations = _mapping(pod_meta.get('annotations'))
    if (pod_meta.get('namespace', namespace) != namespace
            or labels.get(OPT_IN_KEY) != OPT_IN_VALUE or annotations.get(OPT_IN_KEY, OPT_IN_VALUE) != OPT_IN_VALUE
            or _mapping(meta.get('annotations', {})).get(OPT_IN_KEY, OPT_IN_VALUE) != OPT_IN_VALUE
            or _mapping(meta.get('labels', {})).get(OPT_IN_KEY, OPT_IN_VALUE) != OPT_IN_VALUE):
        raise WorkloadProxyError('opt_in_required', 'The selected workload must opt in on its Pod template.')
    if all(labels.get(key) == value for key, value in selector.items()):
        raise WorkloadProxyError('gateway_target', 'A workload backing the gateway cannot proxy itself.')
    spec = _mapping(template.get('spec'))
    regular = spec.get('containers')
    if spec.get('hostNetwork', False) is not False or not isinstance(regular, list) or not regular:
        raise WorkloadProxyError('invalid_pod_spec', 'Expected regular containers without host networking.')
    names = set()
    for item in regular:
        name = _mapping(item).get('name')
        if not _is_rfc1123_label(name) or name in names:
            raise WorkloadProxyError('invalid_container_name', 'Container names must be distinct labels.')
        names.add(name)
        env = item.get('env', [])
        if (not isinstance(env, list) or not isinstance(item.get('envFrom', []), list)
                or any(not isinstance(row, dict) or not isinstance(row.get('name'), str)
                       or not row['name'] for row in env)):
            raise WorkloadProxyError('invalid_environment', 'Cannot determine existing environment names.')
    # Use the same annotation intersection, envFrom guard and uppercase/lowercase
    # handling as the admission-policy preview. Never serialize the source Pod.
    pod = {'apiVersion': 'v1', 'kind': 'Pod', 'metadata': dict(pod_meta, namespace=namespace), 'spec': spec}
    report = evaluate_kyverno_pods(policy, pod, namespaces_map={namespace: ns_obj})
    changes = []
    matched = set()
    for row in report['results']:
        if row['classification'] in ('clean', 'partial_already_set', 'already_set'):
            matched.add(row['container'])
        if row['injected']:
            changes.append({'name': row['container'],
                            'env': [{'name': key, 'value': value} for key, value in row['injected'].items()]})
    if not matched:
        raise WorkloadProxyError('no_eligible_container', 'No explicitly approved regular container can be selected.')
    if not changes:
        return None, matched
    patch = {'apiVersion': version, 'kind': kind, 'metadata': {'name': meta['name'], 'namespace': namespace}}
    target = patch
    for part in path:
        target[part] = {}
        target = target[part]
    target['spec'] = {'containers': changes}
    return patch, matched


def generate_kustomize_overlay(*, base: str | Path, namespace: str, kind: str, names: Sequence[str],
                               containers: Sequence[str], proxy_url: str) -> dict[str, Any]:
    """Generate an environment-only sibling overlay for an explicit list of exact resource IDs."""
    ns = validate_namespace(namespace)
    if (not isinstance(kind, str) or kind not in _TEMPLATES or isinstance(names, str) or not isinstance(names, Sequence)
            or not 1 <= len(names) <= MAX_TARGETS
            or any(not _is_rfc1123_subdomain(name) or CREDENTIAL_MARKER_RE.search(name) for name in names)
            or len(set(names)) != len(names)):
        raise WorkloadProxyError('invalid_workload', 'Select distinct workload names of one supported kind.')
    selected = validate_container_names(containers)
    if any(CREDENTIAL_MARKER_RE.search(name) for name in (*selected, ns)):
        raise WorkloadProxyError('credentials_forbidden', 'Credential markers are forbidden.')
    url, host, port = validate_proxy_url(proxy_url, mode='k8s', namespace=ns)
    if CREDENTIAL_MARKER_RE.search(host.split('.')[0]):
        raise WorkloadProxyError('credentials_forbidden', 'Credential markers are forbidden.')
    path = local_path(base)
    objects = _kustomize_base(path)
    ns_obj = objects.get(('Namespace', '', ns))
    if (not ns_obj or _mapping(ns_obj['metadata'].get('labels', {})).get(OPT_IN_KEY) != OPT_IN_VALUE
            or _mapping(ns_obj['metadata'].get('annotations', {})).get(OPT_IN_KEY, OPT_IN_VALUE) != OPT_IN_VALUE):
        raise WorkloadProxyError('namespace_opt_in_required', 'The base must include the opted-in Namespace.')
    service = objects.get(('Service', ns, host.split('.')[0]))
    if not service:
        raise WorkloadProxyError('missing_gateway_service', 'The base must declare the selected gateway Service.')
    _check_proxy_service(service, port)
    policy = generate_kyverno_policy(namespace=ns, proxy_url=url, containers=selected)
    patches, approved = [], set()
    for name in names:
        obj = objects.get((kind, ns, name))
        if not obj:
            raise WorkloadProxyError('unknown_workload', 'Selected workload not found in the requested namespace.')
        patch, matched = _overlay_patch(obj, ns, ns_obj, policy, service['spec']['selector'])
        approved.update(matched)
        if patch:
            # With no regex target Kustomize uses the exact strategic-merge identity.
            patches.append({'patch': render_yaml_json(patch)})
    if set(selected) != approved or not patches:
        raise WorkloadProxyError('no_changes', 'Check container opt-in, envFrom and existing proxy variables.')
    return {'apiVersion': KUSTOMIZE_API, 'kind': 'Kustomization',
            'resources': ['../' + path.parent.name], 'patches': patches}


def write_kustomize_overlay(base: str | Path, output: str | Path, document: dict[str, Any]) -> dict[str, Any]:
    """Create one new sibling directory. Never replace an overlay or copy its base."""
    path = local_path(base)
    folder = local_path(output, must_exist=False)
    if (folder.parent != path.parent.parent or not _is_rfc1123_label(folder.name)
            or folder.name == path.parent.name):
        raise WorkloadProxyError('invalid_overlay_path', 'Use a new sibling of the base directory.')
    if len(render_yaml_json(document).encode('utf-8')) > MAX_BYTES:
        raise WorkloadProxyError('output_too_large', 'Generated overlay exceeds size limit.')
    try:
        folder.mkdir(mode=0o700)
    except FileExistsError:
        raise WorkloadProxyError('output_exists', 'Overlay already exists.') from None
    return write_yaml_json(folder / 'kustomization.yaml', document)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # Never echo raw CLI inputs that may contain paths or sensitive strings.
        self.exit(2, json.dumps({'ok': False, 'code': 'invalid_arguments'}) + '\n')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog='proxy-workbench workload-proxy',
        allow_abbrev=False,
        description=(
            'Generate Kustomize overlays, Kyverno policies and Docker Compose '
            'overrides using JSON-compatible YAML 1.2.'
        ),
    )
    sub = parser.add_subparsers(dest='command', required=True)

    k8s = sub.add_parser(
        'k8s',
        allow_abbrev=False,
        help='Generate an opt-in Kyverno ClusterPolicy for one labeled namespace and containers',
    )
    k8s.add_argument('--namespace', required=True, help='Single non-system Kubernetes namespace')
    k8s.add_argument('--proxy-url', required=True, help='Same-namespace internal HTTP proxy Service URL')
    scope = k8s.add_mutually_exclusive_group(required=True)
    scope.add_argument('--container', action='append', help='Explicit container name (repeatable)')
    scope.add_argument('--namespace-wide', action='store_true',
                       help='Include unlabeled Pods in the selected labeled namespace. Requires --gateway-service.')
    k8s.add_argument('--gateway-service', type=Path, help='Local Service JSON for excluding the gateway Pods')
    k8s.add_argument('--no-proxy', action='append', default=[], help='Additional NO_PROXY entries (repeatable)')
    k8s.add_argument('--policy-name', default=None, help='Optional ClusterPolicy metadata.name')
    k8s.add_argument('--output', type=Path, default=None, help='Optional output file path')

    overlay = sub.add_parser('kustomize', allow_abbrev=False,
                             help='Generate a sibling Kustomize overlay for opted-in workloads')
    overlay.add_argument('--base', required=True, type=Path, help='Local base kustomization.yaml')
    overlay.add_argument('--namespace', required=True, help='Single non-system namespace')
    overlay.add_argument('--kind', required=True, choices=tuple(_TEMPLATES))
    overlay.add_argument('--name', action='append', required=True, help='Exact workload name (repeatable)')
    overlay.add_argument('--container', action='append', required=True, help='Regular container name (repeatable)')
    overlay.add_argument('--proxy-url', required=True, help='HTTP address of the gateway Service from the base')
    overlay.add_argument('--output', type=Path, help='New overlay directory beside the base')

    comp = sub.add_parser(
        'compose',
        allow_abbrev=False,
        help='Generate an environment-only Docker Compose override for named services',
    )
    comp.add_argument('--proxy-url', required=True, help='Local Compose service or loopback HTTP proxy URL')
    comp.add_argument('--service', action='append', required=True, help='Target Compose workload service (repeatable)')
    comp.add_argument('--no-proxy', action='append', default=[], help='Additional NO_PROXY entries (repeatable)')
    comp.add_argument('--base-compose', type=Path, required=True, help='Base Compose file containing the selected services')
    comp.add_argument('--output', type=Path, default=None, help='Optional output file path')

    lint = sub.add_parser(
        'lint',
        allow_abbrev=False,
        help='Autonomously lint Kyverno ClusterPolicy and/or Compose override files',
    )
    lint.add_argument('--kyverno', type=Path, default=None, help='Path to Kyverno ClusterPolicy JSON-YAML file')
    lint.add_argument('--compose', type=Path, default=None, help='Path to Compose override JSON-YAML file')
    lint.add_argument('--base-compose', type=Path, default=None, help='Required with --compose for interference checks')
    lint.add_argument('--strict', action='store_true', help='Treat warnings as lint failures')

    ev = sub.add_parser(
        'evaluate',
        allow_abbrev=False,
        help='Statically compare clean, opt-out, and already-set cases on local manifests',
    )
    ev.add_argument('--kyverno', type=Path, default=None, help='Path to Kyverno ClusterPolicy JSON-YAML file')
    ev.add_argument('--pods', type=Path, action='append', default=[], help='Path to Pod or List JSON-YAML manifest (repeatable)')
    ev.add_argument('--namespace-manifest', type=Path, default=None, help='Namespace manifest (unless provided in --pods List)')
    ev.add_argument('--compose', type=Path, default=None, help='Path to Compose override JSON-YAML file')
    ev.add_argument('--base-compose', type=Path, default=None, help='Path to base Compose JSON-YAML file')

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == 'kustomize':
            doc = generate_kustomize_overlay(base=args.base, namespace=args.namespace, kind=args.kind,
                                             names=args.name, containers=args.container, proxy_url=args.proxy_url)
            if args.output is None:
                sys.stdout.write(render_yaml_json(doc))
            else:
                receipt = write_kustomize_overlay(args.base, args.output, doc)
                print(json.dumps({'ok': True, 'kind': 'kustomize', 'patches': len(doc['patches']), **receipt}))
            return 0

        if args.command == 'k8s':
            selector = None
            if args.namespace_wide != (args.gateway_service is not None):
                raise WorkloadProxyError('invalid_scope', 'Use --namespace-wide and --gateway-service together.')
            if args.namespace_wide:
                service = _mapping(load_json_yaml(args.gateway_service))
                meta = _mapping(service.get('metadata'))
                _, host, port = validate_proxy_url(args.proxy_url, mode='k8s', namespace=args.namespace)
                if (service.get('apiVersion') != 'v1' or service.get('kind') != 'Service'
                        or meta.get('namespace') != args.namespace or meta.get('name') != host.split('.')[0]):
                    raise WorkloadProxyError('invalid_gateway_service', 'Service must match proxy URL and namespace.')
                _check_proxy_service(service, port)
                selector = service['spec']['selector']
            doc = generate_kyverno_policy(
                namespace=args.namespace,
                proxy_url=args.proxy_url,
                containers=args.container or (),
                gateway_selector=selector,
                no_proxy=args.no_proxy,
                policy_name=args.policy_name,
            )
            if args.namespace_wide and not lint_kyverno_policy(doc)['ok']:
                raise WorkloadProxyError('invalid_policy', 'Generated policy failed lint. Check gateway labels and URL.')
            if args.output is not None:
                receipt = write_yaml_json(args.output, doc)
                print(json.dumps({'ok': True, 'kind': 'kyverno', **receipt}, ensure_ascii=False, indent=2))
            else:
                sys.stdout.write(render_yaml_json(doc))
            return 0

        if args.command == 'compose':
            base_doc = load_json_yaml(args.base_compose)
            doc = generate_compose_override(
                proxy_url=args.proxy_url,
                services=args.service,
                no_proxy=args.no_proxy,
                base_compose=base_doc,
            )
            if args.output is not None:
                receipt = write_yaml_json(args.output, doc)
                print(json.dumps({'ok': True, 'kind': 'compose', **receipt}, ensure_ascii=False, indent=2))
            else:
                sys.stdout.write(render_yaml_json(doc))
            return 0

        if args.command == 'lint':
            if args.kyverno is None and args.compose is None:
                raise WorkloadProxyError('missing_target', 'Specify --kyverno and/or --compose to lint.')
            reports: list[dict[str, Any]] = []
            if args.kyverno is not None:
                reports.append(lint_kyverno_policy(load_json_yaml(args.kyverno)))
            if args.compose is not None:
                base_doc = load_json_yaml(args.base_compose) if args.base_compose is not None else None
                reports.append(lint_compose_override(load_json_yaml(args.compose), base_compose=base_doc))
            has_errors = any(not rep['ok'] for rep in reports)
            has_warnings = any(rep['warnings'] for rep in reports)
            ok = not has_errors and not (args.strict and has_warnings)
            payload: dict[str, Any]
            if len(reports) == 1:
                payload = dict(reports[0])
                payload['ok'] = ok
            else:
                payload = {'ok': ok, 'reports': reports}
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0 if ok else 1

        if args.command == 'evaluate':
            if args.kyverno is None and args.compose is None:
                raise WorkloadProxyError('missing_target', 'Specify --kyverno with --pods and/or --compose with --base-compose.')
            eval_reports: list[dict[str, Any]] = []
            if args.kyverno is not None:
                if not args.pods:
                    raise WorkloadProxyError('missing_pods', 'Provide at least one --pods manifest with --kyverno.')
                policy_doc = load_json_yaml(args.kyverno)
                ns_map: dict[str, dict[str, Any]] = {}
                if args.namespace_manifest is not None:
                    ns_doc = load_json_yaml(args.namespace_manifest)
                    _, ns_map = _collect_k8s_manifests(ns_doc, namespaces_map=ns_map)
                all_pods: list[dict[str, Any]] = []
                for pod_path in args.pods:
                    pods_item, ns_map = _collect_k8s_manifests(load_json_yaml(pod_path), namespaces_map=ns_map)
                    all_pods.extend(pods_item)
                eval_reports.append(
                    evaluate_kyverno_pods(policy_doc, {'apiVersion': 'v1', 'kind': 'List', 'items': all_pods}, namespaces_map=ns_map)
                )
            if args.compose is not None:
                if args.base_compose is None:
                    raise WorkloadProxyError('missing_base_compose', 'Provide --base-compose when evaluating --compose.')
                eval_reports.append(
                    evaluate_compose(load_json_yaml(args.compose), load_json_yaml(args.base_compose))
                )
            output = eval_reports[0] if len(eval_reports) == 1 else {'ok': True, 'reports': eval_reports}
            print(json.dumps(output, ensure_ascii=False, indent=2))
            return 0

        raise WorkloadProxyError('invalid_command', 'Unknown subcommand.')
    except WorkloadProxyError as exc:
        print(json.dumps(exc.payload(), ensure_ascii=False), file=sys.stderr)
        return 2
    except OSError:
        print(json.dumps({'ok': False, 'code': 'io_error', 'error': 'Local file operation failed.'}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
