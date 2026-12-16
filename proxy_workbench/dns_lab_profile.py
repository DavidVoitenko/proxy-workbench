"""Opt-in export from a live loopback comparison to a private Mihomo profile."""
from __future__ import annotations

from . import corporate_bundle, device_policy_review, dns_lab as lab, router_profile, vpn_core, vpn_distribution
from .dns_lab_baseline import MIN_COMPARISON_SAMPLES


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
    return document


def compare_for_profile(args, cases, **options):
    """Bind the winner to this exact tuple. Never accept a saved report or an index from the caller."""
    if not args.apply_to_clash or len(args.apply_to_clash) != 1 or not args.confirm_owner:
        raise lab.LabInputError('profile_confirmation_required')
    if args.transport not in lab.TRANSPORTS:
        # A standalone client profile cannot carry the lab's private TLS trust context.
        raise lab.LabInputError('unsupported_profile_transport')
    source, destination = args.apply_to_clash[0]
    document = _profile(source, args.confirm_credentials)
    try:
        target = corporate_bundle.local_path(destination)
        parent = target.parent.lstat()
    except (OSError, ValueError):
        raise lab.LabInputError('output_unwritable') from None
    lab.validate_output_path(destination, disallow=(args.output, args.cases))

    servers = tuple(args.server)
    report = lab.compare_servers(servers, cases, transport=args.transport, ca_file=args.ca_file, **options)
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
    transport = 'tcp' if args.transport == 'tcp' else 'udp'
    upstream = f'{transport}://{endpoint}'
    document['dns'] = {
        'enable': True, 'ipv6': False, 'enhanced-mode': 'normal',
        'use-hosts': False, 'use-system-hosts': False,
        'nameserver': [upstream], 'proxy-server-nameserver': [upstream],
        'default-nameserver': [upstream], 'fallback': [],
    }
    try:
        corporate_bundle.publish_private_file(target, vpn_core._encode(document).to_bytes(),
                                              expected_parent=parent)
    except FileExistsError:
        raise lab.LabInputError('output_exists') from None
    except (OSError, ValueError, NotImplementedError):
        raise lab.LabInputError('output_unwritable') from None
    report['profile'] = dict(status='written', server=winner, transport=transport)
    return report
