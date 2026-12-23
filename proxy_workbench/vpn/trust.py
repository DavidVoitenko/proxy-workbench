"""Restrictions for the personal policy and its local, non-authorizing explanation."""
from __future__ import annotations

from urllib.parse import urlsplit

from proxy_workbench.base import route_policy
from .exits import Trust


def restrictions(trust, transport, *, udp=False):
    """Only an internal Trust member can pass this gate. Evidence is checked separately."""
    reasons = []
    if type(transport) is not str or not (transport == 'tcp' or
                                          (transport == 'udp' and trust is Trust.OWN and udp is True)):
        reasons.append('unsupported_transport')
    if trust is not Trust.OWN:
        reasons.append('unapproved_exit')
    return reasons


def when_unavailable():
    """The personal route never has an implicit direct or lower-trust alternative."""
    return dict(action='block', direct=False, downgrade=False)


def endpoint(target):
    # The policy parser already validated this exact target. A bare host or
    # IPv6 literal supplies no port. A URL scheme is never handshake evidence.
    scheme = None
    if '://' in target:
        parts = urlsplit(target)
        scheme = parts.scheme
        _, port = route_policy._authority(parts.netloc, 443 if scheme == 'https' else 80)
    elif target.count(':') == 1 or ']:' in target:
        _, port = route_policy._authority(target, 80)
    else:
        port = None
    return scheme, port


def _untrusted_target(target, transport):
    scheme, port = endpoint(target)
    reasons = []
    if port is None:
        reasons.append('port_unknown')
    if transport != 'tcp' or port != 443:
        reasons.append('tcp_443_required')
    if port == 53:
        reasons.append('plaintext_dns_forbidden')
    if scheme == 'http':
        reasons.append('cleartext_http')
    reasons.extend(('tls_unconfirmed', 'trusted_encrypted_dns_required'))
    return reasons


def explain_classes(target, *, transport, sensitive, reason):
    """Describe missing evidence and hard denials without creating an Exit or a check."""
    classes = {}
    pending = reason in ('verification_required', 'resolution_required', 'sensitive_profile_required')
    for trust in Trust:
        reasons = restrictions(trust, transport)
        if not pending:
            reasons.append(reason)
        if trust is Trust.OWN:
            if pending:
                if reason == 'sensitive_profile_required':
                    reasons.extend((reason, 'bound_resolution_required'))
                elif reason == 'resolution_required':
                    reasons.append(reason)
                reasons.append('verification_required')
        else:
            if sensitive is True:
                reasons.append('sensitive_owner_only')
            elif sensitive is None and reason != 'invalid_target':
                reasons.append('sensitivity_unknown')
            if trust is Trust.VERIFIED:
                reasons.extend(('node_admission_required', 'verified_tls_or_reality_required'))
            elif trust is Trust.UNTRUSTED:
                reasons.extend(('proxy_admission_required', 'application_identity_required'))
                if not pending or sensitive is None:
                    reasons.append('selected_site_required')
                if reason != 'invalid_target':
                    reasons.extend(_untrusted_target(target, transport))
        # A destination can fit a class without there being a single admitted exit.
        # In particular, even a perfect capture cannot identify an application.
        classes[trust.value] = dict(action='block', reasons=reasons,
                                    traffic_candidate=not review_denials(reasons))
    return classes


def review_denials(reasons):
    """Only these pending connection checks can wait for independent review."""
    pending = {
        'verification_required', 'resolution_required', 'sensitive_profile_required',
        'bound_resolution_required', 'unapproved_exit', 'node_admission_required',
        'verified_tls_or_reality_required', 'proxy_admission_required', 'application_identity_required',
        'tls_unconfirmed', 'trusted_encrypted_dns_required',
    }
    return [reason for reason in reasons if reason not in pending]
