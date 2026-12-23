"""Offline Docker CLI defaults for a reviewed, internal Compose proxy service."""
import hashlib
import json
import os
from pathlib import Path
import re

from . import profile as dev_profile
from .. import workload_proxy


OPT_IN = 'proxy-workbench.local/docker-proxy'


def _private_path(path):
    # Reject the ambient client configuration before inspecting any files.
    if not path or '..' in Path(path).parts:
        raise ValueError
    candidate = Path(path).absolute()
    if '.docker' in (part.casefold() for part in candidate.parts):
        raise ValueError
    if os.environ.get('DOCKER_CONFIG'):
        directory = os.path.abspath(os.environ['DOCKER_CONFIG'])
        if Path(str(candidate).casefold()).is_relative_to(Path(directory.casefold())):
            raise ValueError
    return candidate


def _defaults(service, network, port):
    if (not isinstance(service, str) or not isinstance(network, str)
            or not re.fullmatch('[a-z][a-z0-9_-]{0,62}', network)):
        raise ValueError
    url, host, _ = workload_proxy.validate_proxy_url(f'http://{service}:{port}', mode='compose')
    if host != service or host in workload_proxy.BASE_LOOPBACK_NO_PROXY or url != f'http://{service}:{port}':
        raise ValueError
    bypass = workload_proxy.build_no_proxy(mode='compose', proxy_host=host)
    return dict(httpProxy=url, httpsProxy=url, noProxy=bypass)


def _review(source, service, network, port):
    _defaults(service, network, port)
    doc = workload_proxy.load_json_yaml(source)
    if (not isinstance(doc, dict) or 'include' in doc or not isinstance(doc.get('services'), dict)
            or not isinstance(doc.get('networks'), dict)):
        raise ValueError
    bridge = doc['networks'].get(network)
    if (not isinstance(bridge, dict) or bridge.get('internal') is not True
            or bridge.get('driver', 'bridge') != 'bridge' or set(bridge) - {'internal', 'driver'}):
        raise ValueError
    proxy = doc['services'].get(service)
    if (not isinstance(proxy, dict) or not isinstance(proxy.get('labels'), dict)
            or proxy['labels'].get(OPT_IN) != 'enabled' or 'ports' in proxy
            or not isinstance(proxy.get('expose'), list)
            or not any(str(entry) in (str(port), f'{port}/tcp') for entry in proxy['expose'])):
        raise ValueError
    for name, spec in doc['services'].items():
        if (not isinstance(spec, dict) or 'extends' in spec
                or (name != service and name.casefold() == service)):
            raise ValueError
        attachments = spec.get('networks', ['default'])
        if isinstance(attachments, list) and all(isinstance(item, str) for item in attachments):
            attachments = dict.fromkeys(attachments)
        if not isinstance(attachments, dict):
            raise ValueError
        if name == service and set(attachments) != {network}:
            raise ValueError
        if network in attachments:
            # No alternate name resolution, aliases or networking modes.
            if (attachments[network] not in (None, {})
                    or set(spec) & {'container_name', 'hostname', 'extra_hosts', 'network_mode', 'links',
                                 'external_links', 'dns', 'dns_search', 'dns_opt'}):
                raise ValueError
    # A different image under the same DNS name needs a fresh review.
    return hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()


def files(record, binding):
    """Only deterministic proxy defaults. No registry auth, helpers or contexts."""
    if (not isinstance(binding, dict) or set(binding) != {'service', 'network', 'compose', 'digest'}
            or not all(isinstance(value, str) for value in binding.values())
            or not re.fullmatch('[a-f0-9]{64}', binding['digest'])):
        raise ValueError
    defaults = _defaults(binding['service'], binding['network'], record['port'])
    marker = dict(record, format='workbench-docker-1', docker=binding)
    return {'profile.json': json.dumps(marker, sort_keys=True) + '\n',
            'config.json': json.dumps({'proxies': {'default': defaults}}, sort_keys=True, indent=2) + '\n'}


def review_binding(project, base_compose, service, network, port):
    """Only approve the declaration at the root of the selected project."""
    source = _private_path(base_compose)
    if source.parent != _private_path(project):
        raise ValueError
    digest = _review(source, service, network, port)
    return dict(service=service, network=network, compose=source.name, digest=digest)


def manage(action, directory, *, confirm=False, project=None, base_compose=None,
           service=None, network=None, port=None):
    root = _private_path(directory)
    binding = None
    if action != 'rollback':
        source = _private_path(base_compose)
        project = source.parent
        if action == 'create':
            binding = review_binding(project, source, service, network, port)
    else:
        project = _private_path(project)
    port, saved = dev_profile.manage(action, root, project, confirm=confirm, port=port,
                                     kind='docker', binding=binding)
    if action == 'rollback':
        return dict(action='rollback', removed=True)
    binding = json.loads(saved['profile.json'])['docker']
    if action == 'check':
        if binding['compose'] != source.name:
            raise ValueError
        if _review(source, binding['service'], binding['network'], port) != binding['digest']:
            raise ValueError
    defaults = json.loads(saved['config.json'])['proxies']['default']
    return dict(action=action, directory=str(root), network=binding['network'],
                effective=defaults, daemon_contacted=False, daemon_pull_configured=False,
                connectivity_verified=False)
