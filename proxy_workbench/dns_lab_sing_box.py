"""Offline export of a previously approved DNS Lab choice to a sing-box selector."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sys

from . import corporate_bundle, corporate_ca, device_bundle, device_bundle_check
from . import dns_lab as lab, dns_lab_profile, exportsvc, vpn_core
from .vpn_exits import VpnError


_MIN_TLS_VERSION = '1.2'


def _once(values):
    if not values or len(values) != 1:
        raise lab.LabInputError('invalid_option')
    return values[0]


def _checker(args, version):
    if bool(args.check_client) != args.confirm_client_check:
        raise lab.LabInputError('client_confirmation_required')
    if not args.check_client:
        return None
    target, path, digest = _once(args.check_client)
    if target != 'sing-box@' + version:
        raise lab.LabInputError('invalid_client_pin')
    try:
        return device_bundle_check.Pin(path, digest.lower())
    except VpnError as error:
        raise lab.LabInputError(error.code) from None


def _render(source, version, port, transport, ca, credentials):
    # Reuse the reviewed selector converter. It retains original exit IDs,
    # even when an omitted login would change a recomputed ID or default.
    if 'proxy-groups' not in source:
        raise lab.LabInputError('unsupported_sing_box_profile')
    try:
        pool, tags, policy = device_bundle._profile(vpn_core._encode(source).to_bytes(), 'clash')
        _, data = device_bundle._client('sing-box', version, pool, tags, policy, credentials)
        if data is None:
            raise ValueError
        document = json.loads(data)
    except (ValueError, KeyError, TypeError):
        raise lab.LabInputError('unsupported_sing_box_profile') from None
    try:
        # Only embed public CA certificates from the exact approved snapshot.
        _, pem = corporate_ca._inspect(ca.path, ca.sha256)
    except (OSError, ValueError):
        raise lab.LabInputError('invalid_ca') from None

    tag = 'dns-lab'
    server = dict(type={'dot': 'tls', 'doh': 'https'}[transport], tag=tag,
                  server=lab.HOST, server_port=port,
                  tls=dict(enabled=True, server_name=lab.HOST, min_version=_MIN_TLS_VERSION,
                           insecure=False, certificate=[pem]))
    if transport == 'doh':
        server['path'] = '/dns-query'
    # The DNS endpoint itself is numeric. Resolve outbound hostnames with
    # the same server as internal lookups, without a bootstrap resolver.
    document['dns'] = dict(servers=[server], final=tag)
    document['route']['default_domain_resolver'] = tag
    if not exportsvc.check_singbox(document, version)[0]:
        raise lab.LabInputError('incompatible_target')
    return vpn_core._encode(document).to_bytes()


def export(args):
    if not args.confirm_owner:
        raise lab.LabInputError('profile_confirmation_required')
    version = _once(args.client_version)
    try:
        # Typed DNS servers and route.default_domain_resolver require 1.12.
        if device_bundle_check.approved_minimum('sing-box', version) < device_bundle_check.TYPED_DNS_FROM:
            raise ValueError
    except ValueError:
        raise lab.LabInputError('incompatible_target') from None
    pin = _checker(args, version)
    if not args.binding_sha256 or not re.fullmatch('[a-fA-F0-9]{64}', _once(args.binding_sha256)):
        raise lab.LabInputError('lab_binding_required')
    binding = args.binding_sha256[0].lower()
    profile, ca_file = _once(args.profile), _once(args.ca_file)
    destination = _once(args.output)
    if os.name == 'nt' and sys.version_info < (3, 13):
        raise lab.LabInputError('private_storage_unavailable')
    try:
        target = corporate_bundle.local_path(destination)
        parent = target.parent.lstat()
    except (OSError, ValueError):
        raise lab.LabInputError('output_unwritable') from None
    lab.validate_output_path(destination)

    def approved():
        return dns_lab_profile._load_selection(
            profile, ca_file, confirm_credentials=args.confirm_credentials, expected_binding=binding)

    source, port, transport, ca = approved()
    content = _render(source, version, port, transport, ca, args.confirm_credentials)
    plan = dict(target='sing-box', client_version=version, transport=transport,
                trust='dns_server_ca', fallback=False, client_check='not_run',
                exits=len(source['proxies']), destination_restricted=source['rules'][-1] == 'MATCH,REJECT',
                credentials=any('username' in row for row in source['proxies']))
    if pin:
        check = device_bundle_check.check('sing-box', version, pin, content, typed_dns=True)
        plan.update(client_check=check['status'], client_check_details=check)
        if check['status'] != 'passed':
            plan.update(status='refused')
            return dict(version=lab.VERSION, verdict='fail', reason=check['status'], profile=plan)
    digest = hashlib.sha256(vpn_core._encode(plan).to_bytes())
    for value in (bytes.fromhex(binding), os.fsencode(target), content):
        digest.update(hashlib.sha256(value).digest())
    if pin:
        digest.update(hashlib.sha256(os.fsencode(pin.path)).digest())
        digest.update(bytes.fromhex(pin.sha256))
    preview = digest.hexdigest()
    if args.confirm_export is None:
        if pin:
            # A check may take several seconds. Never approve a stale selection.
            approved()
        plan.update(status='preview', preview_sha256=preview)
    else:
        confirmation = _once(args.confirm_export)
        if not re.fullmatch('[a-f0-9]{64}', confirmation) or not hmac.compare_digest(confirmation, preview):
            raise lab.LabInputError('plan_changed')
        # Revalidate the binding to the original bytes after rendering.
        approved()
        try:
            corporate_bundle.publish_private_file(target, content, expected_parent=parent)
        except FileExistsError:
            raise lab.LabInputError('output_exists') from None
        except (OSError, ValueError, NotImplementedError):
            raise lab.LabInputError('output_unwritable') from None
        plan.update(status='written')
    return dict(version=lab.VERSION, verdict='pass', profile=plan)
