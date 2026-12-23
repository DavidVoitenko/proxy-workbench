"""Save a measured loopback choice in Mihomo or in a TLS-bound DNS Lab selection."""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
import json
import os
import re

from proxy_workbench.base import local_files as corporate_bundle
from ..corporate import ca as corporate_ca
from proxy_workbench.vpn.clients import policy_review as device_policy_review
from . import lab
from .. import router_profile
from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from .lab_baseline import MIN_COMPARISON_SAMPLES
from .servers import _build_exchange


_WINDOWS = os.name == 'nt'


def _profile(source, confirm_credentials):
    try:
        path = lab._local_path(source)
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
        if not isinstance(ca_file, (str, os.PathLike)):
            raise ValueError
        path = lab._local_path(ca_file)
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
        path = lab._local_path(selection)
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
    from proxy_workbench.sites.regions import presets as region_presets

    try:
        data = lab._local_path(args.data)
    except (OSError, ValueError):
        raise lab.LabInputError('unsafe_storage') from None
    try:
        preset = region_presets.select(data, args.region_preset, args.region_key,
                                       confirmed=args.confirm_region, release_sha256=args.region_sha256)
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
    return profile, binding, ref


def run_profile(args, cases, *, rounds, timeout, qps, review_only=False, publication_guard=None):
    """Measure a saved selection. Only an explicit regional export may write a pair."""
    options = dict(rounds=rounds, timeout=timeout, qps=qps, review_only=review_only,
                   publication_guard=publication_guard)
    if _WINDOWS and args.command == 'run-region' and (args.refresh_desktop_pair or args.save_desktop_pair):
        from . import lab_windows as dns_lab_windows

        try:
            paths = [path for _, source, selection, _ in args.local_profile for path in (source, selection)]
            inputs = [args.ca_file, *paths] if args.ca_file is not None else paths
            with dns_lab_windows.storage(args.data, inputs=inputs):
                return _run_profile(args, cases, windows=True, **options)
        except lab.LabInputError:
            raise
        except (ValueError, OSError):
            raise lab.LabInputError('unsafe_storage') from None
    return _run_profile(args, cases, windows=False, **options)


def _run_profile(args, cases, *, rounds, timeout, qps, review_only, publication_guard, windows):
    if not args.confirm_owner:
        raise lab.LabInputError('profile_confirmation_required')
    regional = args.command == 'run-region'
    choice = _region_choice(args) if regional else (args.profile, None, None)
    profile, binding, reference = choice

    def load():
        return _load_selection(profile, args.ca_file, confirm_credentials=args.confirm_credentials,
                               expected_binding=binding)

    document, port, transport, ca = load()
    if regional and reference['transport'] != transport:
        raise lab.LabInputError('dns_transport_mismatch')
    refresh = regional and args.refresh_desktop_pair
    desktop = regional and (args.save_desktop_pair or refresh)
    previous = None
    if desktop:
        if len(desktop) != 1:
            raise lab.LabInputError('profile_confirmation_required')
        if refresh and args.save_desktop_pair:
            raise lab.LabInputError('invalid_option')
        if not refresh and desktop[0] != [profile[0], args.data]:
            raise lab.LabInputError('invalid_local_profile')
        _require_mihomo_trust(args.confirm_mihomo_ca_sha256, ca)
        target, parent = _output_target(args, args.data, desktop=True, existing=bool(refresh))
        inputs = _desktop_inputs(document, ca)
        if refresh:
            from . import lab_refresh as dns_lab_refresh
            reviewer = dns_lab_refresh
            if windows:
                from . import lab_windows as reviewer
            previous = reviewer.review(args, target, document, inputs, ca, (port, transport))
        elif windows:
            from . import lab_windows as dns_lab_windows
            if dns_lab_windows.pending(target):
                raise lab.LabInputError('invalid_previous_pair')
    elif regional and args.confirm_mihomo_ca_sha256:
        raise lab.LabInputError('invalid_option')

    cases = lab._validate(cases, rounds, timeout, qps, 1)
    exchange = _build_exchange(transport, ca)
    # The watcher can publish a new revision during file review or TLS setup.
    if regional and _region_choice(args) != choice:
        raise lab.LabInputError('revision_changed')
    if review_only:
        # Desktop must show the binding of the *published* gateway export.
        # Its canonical encoding may differ from that of the source file.
        if not desktop or not _enough_samples(len(cases) * rounds, cases):
            raise lab.LabInputError('insufficient_data')
        digest = hashlib.sha256(inputs['device.yaml']).hexdigest()
        return _selection(f'{lab.HOST}:{port}', transport, digest, ca)
    report = lab._run_single(port, exchange, transport, cases, rounds, timeout, qps)
    if not desktop:
        return report
    summary = report['summary']
    if (report['verdict'] != 'pass' or summary['tcp_fallbacks']
            or summary['sent'] != summary['matched'] or summary['matched'] != len(cases) * rounds):
        report['profile'] = dict(status='refused', reason='no_eligible_server')
        return report
    if not _enough_samples(summary['matched'], cases):
        report['profile'] = dict(status='refused', reason='insufficient_data')
        return report

    from proxy_workbench.sites.regions import presets as region_presets

    def recheck():
        # The independent binding covers the original source bytes, CA,
        # endpoint and transport. Check the signed reference last for expiry.
        load()
        if previous:
            dns_lab_refresh.check_history(args, previous.release)
        if _region_choice(args) != choice:
            raise lab.LabInputError('revision_changed')

    recheck()
    with ExitStack() as publication:
        def before_publish():
            if publication_guard is not None:
                publication.enter_context(publication_guard())
            # Hold the install lock from the staged check through the rename,
            # never during TLS queries. A busy updater invalidates this attempt.
            try:
                folder = region_presets._directory(args.data)
                publication.enter_context(region_presets._install_lock(folder, blocking=False))
            except region_presets.PresetError as error:
                raise lab.LabInputError(error.code) from None
            except (OSError, RuntimeError):
                raise lab.LabInputError('storage_error') from None
            recheck()

        report['profile'] = _write_profile(target, parent, document, f'{lab.HOST}:{port}', transport, ca,
                                           before_publish, desktop_inputs=inputs, previous=previous,
                                           windows=windows)
        if previous:
            if previous.already_current:
                report['profile'].update(status='unchanged', revision=args.region_revision)
            else:
                report['profile'].update(status='updated', previous_revision=previous.revision,
                                         revision=args.region_revision)
    return report


def _desktop_inputs(document, ca):
    # Re-encode the reviewed snapshot. A private login is eligible only
    # for the separately approved client, never the gateway input file.
    from proxy_workbench.proxies.checks import engine as proxytool
    from proxy_workbench.base import route_policy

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


def _enough_samples(samples, cases):
    return samples >= MIN_COMPARISON_SAMPLES and any(case.qtype == 'A' and case.addresses for case in cases)


def _require_mihomo_trust(approved, ca):
    if not approved:
        raise lab.LabInputError('unsupported_profile_transport')
    if len(approved) != 1 or approved[0].lower() != ca.sha256:
        raise lab.LabInputError('mihomo_ca_mismatch')


def _output_target(args, destination, *, desktop, existing=False):
    try:
        target = lab._local_path(destination)
        if desktop:
            target = lab._local_path(target / 'dns-lab')
        parent = target.parent.lstat()
        if desktop and os.name == 'posix' and (parent.st_uid != os.geteuid() or parent.st_mode & 0o022):
            raise ValueError
    except (OSError, ValueError):
        raise lab.LabInputError('output_unwritable') from None
    if not existing:
        lab.validate_output_path(target, disallow=(args.output, args.cases))
    return target, parent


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
    if (lab_only or pair or desktop) and not encrypted:
        raise lab.LabInputError('unsupported_profile_transport')
    source, destination = exports[0]
    document, source_hash = _profile(source, args.confirm_credentials)
    ca = _pin(args.ca_file) if encrypted else args.ca_file
    if encrypted and not lab_only:
        _require_mihomo_trust(approved, ca)
    target, parent = _output_target(args, destination, desktop=desktop)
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
    if not _enough_samples(selection['common_samples'], cases):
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
    report['profile'] = _write_profile(target, parent, document, endpoint, transport, ca, recheck,
                                       source_hash=source_hash, lab_only=lab_only, pair=pair,
                                       desktop_inputs=desktop_inputs)
    report['profile']['server'] = winner
    return report


def _client_bytes(document, endpoint, transport):
    upstream = {
        'udp': f'udp://{endpoint}', 'tcp': f'tcp://{endpoint}',
        'dot': f'tls://{endpoint}', 'doh': f'https://{endpoint}/dns-query',
    }[transport]
    dns = {
        'enable': True, 'ipv6': False, 'enhanced-mode': 'normal',
        'use-hosts': False, 'use-system-hosts': False,
        'nameserver': [upstream], 'proxy-server-nameserver': [upstream],
        'default-nameserver': [upstream], 'fallback': [],
    }
    return vpn_core._encode(dict(document, dns=dns)).to_bytes()


def _pair_files(content, endpoint, transport, ca, desktop_inputs, source_hash=None):
    binding = hashlib.sha256(desktop_inputs['device.yaml']).hexdigest() if desktop_inputs else source_hash
    selection = _selection(endpoint, transport, binding, ca)
    return {
        'mihomo.json': content, 'gateway.json': vpn_core._encode(selection).to_bytes(),
        **(desktop_inputs or {}),
    }


def _write_profile(target, parent, document, endpoint, transport, ca, recheck, *,
                   source_hash=None, lab_only=False, pair=False, desktop_inputs=None, previous=None, windows=False):
    desktop = bool(desktop_inputs)
    if transport == 'auto':
        transport = 'udp'
    warnings = []
    try:
        if lab_only:
            content = vpn_core._encode(_selection(endpoint, transport, source_hash, ca)).to_bytes()
        else:
            content = _client_bytes(document, endpoint, transport)
        if pair or desktop:
            files = _pair_files(content, endpoint, transport, ca, desktop_inputs, source_hash)
            if windows:
                from . import lab_windows as dns_lab_windows
                warnings = dns_lab_windows.publish(target, parent, files, recheck, previous)
            elif previous:
                from . import lab_refresh as dns_lab_refresh
                warnings = dns_lab_refresh.replace(target, parent, files, recheck, previous)
            elif os.name == 'nt':
                from . import lab_windows as dns_lab_windows
                dns_lab_windows.publish_bundle(target, parent, files, recheck)
            else:
                from proxy_workbench.vpn.devices import bundle as device_bundle
                device_bundle._publish(target, parent, files, recheck)
        elif os.name == 'nt':
            from . import lab_windows as dns_lab_windows
            dns_lab_windows.publish_file(target, parent, content, recheck)
        else:
            corporate_bundle.publish_private_file(target, content, expected_parent=parent)
    except lab.LabInputError:
        raise
    except FileExistsError:
        raise lab.LabInputError('output_exists') from None
    except (OSError, ValueError, NotImplementedError):
        raise lab.LabInputError('output_unwritable') from None
    result = dict(status='written', transport=transport)
    if warnings:
        result['warnings'] = warnings
    if pair or desktop:
        result.update(target='mihomo_and_desktop' if desktop else 'mihomo_and_gateway',
                      trust='client_store_and_pinned_ca')
    elif lab_only:
        result['target'] = 'dns_lab'
    elif transport in ('dot', 'doh'):
        result.update(target='mihomo', trust='client_store')
    return result
