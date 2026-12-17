"""Save a measured loopback choice in Mihomo or in a TLS-bound DNS Lab selection."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys

from . import corporate_bundle, corporate_ca, device_policy_review, dns_lab as lab, router_profile
from . import vpn_core, vpn_distribution
from .dns_lab_baseline import MIN_COMPARISON_SAMPLES
from .dns_servers import _build_exchange


def _profile(source, confirm_credentials):
    try:
        path = corporate_bundle.local_path(source)
        with vpn_distribution._read(path, private=confirm_credentials) as (stream, info):
            if not 0 < info.st_size <= device_policy_review._MAX_BYTES:
                raise ValueError
            content = stream.read(info.st_size + 1)
            if len(content) != info.st_size:
                raise ValueError
        document = router_profile._review(content)
    except (OSError, ValueError):
        raise lab.LabInputError('invalid_profile') from None
    if not confirm_credentials and any('username' in row for row in document['proxies']):
        raise lab.LabInputError('credentials_confirmation_required')
    return document, hashlib.sha256(content).hexdigest()


def _pin(ca_file):
    try:
        path = corporate_bundle.local_path(ca_file)
        return lab._PinnedCA(path, corporate_ca.preview(path)['sha256'])
    except (OSError, ValueError):
        raise lab.LabInputError('invalid_ca') from None


def _selection(endpoint, transport, source_hash, ca):
    # Detect accidental edits to either the endpoint or its inputs. This is
    # a local consistency check, not a signature on an untrusted file.
    fields = dict(schema=1, server=endpoint, transport=transport)
    binding = vpn_core._encode(dict(**fields, source=source_hash, ca=ca.sha256)).to_bytes()
    return dict(**fields, binding_sha256=hashlib.sha256(binding).hexdigest())


def _load_selection(profile, ca_file, *, confirm_credentials, expected_binding=None):
    """Review both inputs and verify the binding before allowing TLS setup."""
    source, selection = profile
    document, source_hash = _profile(source, confirm_credentials)
    ca = _pin(ca_file)
    try:
        path = corporate_bundle.local_path(selection)
        with vpn_distribution._read(path) as (stream, info):
            if not 0 < info.st_size <= 1024:
                raise ValueError
            raw = stream.read(info.st_size + 1)
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=lab._unique)
        if (type(data) is not dict or type(data.get('schema')) is not int
                or data.get('transport') not in ('dot', 'doh') or len(raw) != info.st_size):
            raise ValueError
        endpoint, transport = data.get('server'), data['transport']
        _, port = lab.parse_server(endpoint)
        if data != _selection(endpoint, transport, source_hash, ca):
            raise ValueError
    except (OSError, ValueError, RecursionError):
        raise lab.LabInputError('invalid_lab_profile') from None

    if expected_binding is not None and data['binding_sha256'] != expected_binding:
        raise lab.LabInputError('lab_binding_mismatch')
    return document, port, transport, ca


def _region_choice(args):
    """Only the owner maps a signed name to paths and a previously approved binding."""
    from . import region_presets

    try:
        preset = region_presets.select(args.data, args.region_preset, args.region_key,
                                       confirmed=args.confirm_region)
    except region_presets.PresetError as error:
        raise lab.LabInputError(error.code) from None
    if preset['revision'] != args.region_revision:
        raise lab.LabInputError('revision_changed')
    if 'dns_lab' not in preset:
        raise lab.LabInputError('dns_reference_unavailable')
    ref = preset['dns_lab']
    allowed = {}
    for name, source, selection, binding in args.local_profile:
        if (name in allowed or not region_presets.DNS_PROFILE_ID.fullmatch(name)
                or not re.fullmatch('[a-fA-F0-9]{64}', binding)):
            raise lab.LabInputError('invalid_local_profile')
        allowed[name] = ((source, selection), binding.lower())
    if ref['profile'] not in allowed:
        raise lab.LabInputError('dns_profile_unapproved')
    profile, binding = allowed[ref['profile']]
    return profile, binding, ref['transport']


def run_profile(args, cases, *, rounds, timeout, qps):
    """Apply a saved selection to this DNS Lab run only."""
    if not args.confirm_owner:
        raise lab.LabInputError('profile_confirmation_required')
    regional = args.command == 'run-region'
    profile, binding, required_transport = _region_choice(args) if regional else (args.profile, None, None)
    _, port, transport, ca = _load_selection(
        profile, args.ca_file, confirm_credentials=args.confirm_credentials, expected_binding=binding)
    if regional and required_transport != transport:
        raise lab.LabInputError('dns_transport_mismatch')
    cases = lab._validate(cases, rounds, timeout, qps, 1)
    exchange = _build_exchange(transport, ca)
    # The watcher can publish a new revision during file review or TLS setup.
    if regional and _region_choice(args) != (profile, binding, transport):
        raise lab.LabInputError('revision_changed')
    return lab._run_single(port, exchange, transport, cases, rounds, timeout, qps)


def _desktop_inputs(document, ca):
    # Re-encode the reviewed snapshot. A private login is eligible only
    # for the separately approved client, never the gateway input file.
    from . import proxytool, route_policy

    rows = [{k: v for k, v in row.items() if k not in ('username', 'password')}
            for row in document['proxies']]
    try:
        if not any('.' in row['server'] and route_policy._host(row['server']) == row['server']
                   and not proxytool._is_blocked_source_hostname(row['server']) for row in rows):
            raise lab.LabInputError('unsupported_dns_upstream')
        source = vpn_core._encode(dict(document, proxies=rows)).to_bytes()
        if len(source) > device_policy_review._MAX_BYTES:
            raise lab.LabInputError('invalid_profile')
        pem = corporate_ca._read(ca.path)
        if hashlib.sha256(pem).hexdigest() != ca.sha256:
            raise lab.LabInputError('profile_input_changed')
    except lab.LabInputError:
        raise
    except (OSError, ValueError):
        raise lab.LabInputError('invalid_lab_profile') from None
    return {'device.yaml': source, 'lab-ca.pem': pem}


def compare_for_profile(args, cases, **options):
    """Bind the winner to this exact tuple. Never accept a saved report or an index from the caller."""
    pair = getattr(args, 'save_client_pair', None)
    desktop = getattr(args, 'save_desktop_pair', None)
    exports = (args.apply_to_clash or []) + (args.save_lab_profile or []) + (pair or []) + (desktop or [])
    if len(exports) != 1 or not args.confirm_owner:
        raise lab.LabInputError('profile_confirmation_required')
    lab_only = bool(args.save_lab_profile)
    transport = args.transport
    encrypted = transport in ('dot', 'doh')
    # A profile cannot restrict the client's roots to the lab connection.
    # Require explicit approval of the client's existing trust for this PEM.
    approved = args.confirm_mihomo_ca_sha256
    if approved and (lab_only or not encrypted):
        raise lab.LabInputError('invalid_option')
    if ((lab_only or pair or desktop) and not encrypted) or (encrypted and not lab_only and not approved):
        raise lab.LabInputError('unsupported_profile_transport')
    source, destination = exports[0]
    document, source_hash = _profile(source, args.confirm_credentials)
    ca = _pin(args.ca_file) if encrypted else args.ca_file
    if approved and (len(approved) != 1 or approved[0].lower() != ca.sha256):
        raise lab.LabInputError('mihomo_ca_mismatch')
    try:
        target = corporate_bundle.local_path(destination)
        if desktop:
            target = corporate_bundle.local_path(target / 'dns-lab')
        parent = target.parent.lstat()
        if desktop and ((os.name == 'posix' and (parent.st_uid != os.geteuid() or parent.st_mode & 0o022))
                        or (os.name == 'nt' and sys.version_info < (3, 13))):
            raise ValueError
    except (OSError, ValueError):
        raise lab.LabInputError('output_unwritable') from None
    lab.validate_output_path(target, disallow=(args.output, args.cases))
    desktop_inputs = _desktop_inputs(document, ca) if desktop else {}

    servers = tuple(args.server)
    report = lab.compare_servers(servers, cases, transport=transport, ca_file=ca, **options)
    if report['verdict'] == 'invalid_input':
        return report

    selection = report['selection']
    if selection['status'] != 'selected':
        report['profile'] = dict(status='refused', reason=selection['status'])
        return report
    # A sole eligible server can win a one-query run. For an IPv4 client
    # require enough evidence and at least one actual IPv4 answer.
    if (selection['common_samples'] < MIN_COMPARISON_SAMPLES
            or not any(case.qtype == 'A' and case.addresses for case in cases)):
        report['profile'] = dict(status='refused', reason='insufficient_data')
        return report

    winner = selection['best_server']
    measured = report['servers'][winner]
    if measured['summary']['tcp_fallbacks']:
        report['profile'] = dict(status='refused', reason='mixed_transport')
        return report
    endpoint = servers[measured['index']]
    def recheck():
        if encrypted and (_pin(args.ca_file) != ca or _profile(source, args.confirm_credentials)[1] != source_hash):
            raise lab.LabInputError('profile_input_changed')

    recheck()
    if lab_only:
        document = _selection(endpoint, transport, source_hash, ca)
    else:
        if transport == 'auto':
            transport = 'udp'
        upstream = {
            'udp': f'udp://{endpoint}', 'tcp': f'tcp://{endpoint}',
            'dot': f'tls://{endpoint}', 'doh': f'https://{endpoint}/dns-query',
        }[transport]
        document['dns'] = {
            'enable': True, 'ipv6': False, 'enhanced-mode': 'normal',
            'use-hosts': False, 'use-system-hosts': False,
            'nameserver': [upstream], 'proxy-server-nameserver': [upstream],
            'default-nameserver': [upstream], 'fallback': [],
        }
    try:
        content = vpn_core._encode(document).to_bytes()
        if pair or desktop:
            from . import device_bundle
            binding = hashlib.sha256(desktop_inputs['device.yaml']).hexdigest() if desktop else source_hash
            selection = _selection(endpoint, transport, binding, ca)
            device_bundle._publish(target, parent, {
                'mihomo.json': content, 'gateway.json': vpn_core._encode(selection).to_bytes(),
                **desktop_inputs,
            }, recheck)
        else:
            corporate_bundle.publish_private_file(target, content, expected_parent=parent)
    except lab.LabInputError:
        raise
    except FileExistsError:
        raise lab.LabInputError('output_exists') from None
    except (OSError, ValueError, NotImplementedError):
        raise lab.LabInputError('output_unwritable') from None
    report['profile'] = dict(status='written', server=winner, transport=transport)
    if pair or desktop:
        report['profile'].update(target='mihomo_and_desktop' if desktop else 'mihomo_and_gateway',
                                 trust='client_store_and_pinned_ca')
    elif lab_only:
        report['profile']['target'] = 'dns_lab'
    elif encrypted:
        report['profile'].update(target='mihomo', trust='client_store')
    return report
