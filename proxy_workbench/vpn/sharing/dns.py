"""Reproduce the exact measured Desktop pair for a local device subscription."""
from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
import json

from ..devices import bundle as device_bundle, bundle_check as device_bundle_check
from proxy_workbench.network.dns import lab_sing_box as dns_lab_sing_box
from proxy_workbench.network.dns import gateway_region as dns_gateway_region, lab_profile as dns_lab_profile
from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.network import router_profile
from . import grants as vpn_grants
from ..exits import VpnError


@dataclass(frozen=True, repr=False)
class Binding:
    measured: dns_gateway_region.Measured
    sing_box_version: str | None


def approve(kind, measured, approval):
    """A sing-box grant also needs explicit consent to embed this public CA."""
    expected = measured.approval()
    version = None
    if kind == 'sing-box':
        version = approval.get('client_version')
        if device_bundle_check.approved_minimum(kind, version) < device_bundle_check.TYPED_DNS_FROM:
            raise VpnError('incompatible_target')
        expected.update(client_version=version, ca_sha256=measured.ca_sha256)
    if type(approval.get('revision')) is not int or approval != expected:
        raise VpnError('confirmation_required')
    return Binding(measured, version)


def batch_choices(devices, approval):
    """Expand only explicitly named grants. Never inherit another client's CA consent."""
    if (type(devices) is not list or not 2 <= len(devices) <= vpn_grants.MAX_ACTIVE
            or type(approval) is not dict
            or set(approval) != {'country', 'revision', 'publisher_sha256', 'binding_sha256', 'release_sha256'}):
        raise VpnError('invalid_request')
    choices = {}
    for item in devices:
        if type(item) is not dict or item.get('confirm') is not True or type(item.get('credentials')) is not bool:
            raise VpnError('confirmation_required')
        kind = item.get('format')
        extra = {'ca_sha256', 'client_version'} if kind == 'sing-box' else set()
        if kind not in ('clash', 'sing-box') or set(item) != {'id', 'format', 'confirm', 'credentials'} | extra:
            raise VpnError('invalid_request')
        key = vpn_grants._grant_id(item['id'])
        if key in choices:
            raise VpnError('invalid_request')
        choices[key] = (kind, item['credentials'], {**approval, **{k: item[k] for k in extra}})
    return choices


def lock_publication(desk, publication, *, desktop_dns=True):
    """Hold one release lock for all profiles, including through the final grant check."""
    data = desk.path.parent
    try:
        if dns_lab_profile._WINDOWS:
            from proxy_workbench.network.dns import lab_windows as dns_lab_windows
            publication.enter_context(dns_lab_windows.storage(data, desktop=desktop_dns))
        folder = region_presets._directory(data)
        publication.enter_context(region_presets._install_lock(folder, blocking=False))
    except (OSError, ValueError, RuntimeError):
        raise VpnError('invalid_lab_profile') from None


def _check_release(data, measured):
    preset = region_presets.select(data, measured.country, measured.public_key, confirmed=True,
                                   release_sha256=measured.release_sha256)
    if (preset['revision'] != measured.revision
            or preset.get('dns_lab') != dict(profile=measured.profile, transport=measured.transport)):
        raise ValueError


def check_current(desk, measured):
    """Under the desk and publication locks, including immediately before switching grants."""
    try:
        _check_release(desk.path.parent, measured)
        if (desk._file is None or measured.unlock != desk._file.unlock_id
                or measured != getattr(desk, '_dns_measured', None)
                or dns_gateway_region._snapshot(desk.path.parent) != measured.stamp):
            raise ValueError
    except (OSError, ValueError, RuntimeError):
        raise VpnError('invalid_lab_profile') from None


def current_measurement(desk, revision=None):
    """Recheck once per batch without rendering, querying DNS or opening credentials."""
    if not desk.lock.acquire(blocking=False):
        raise VpnError('busy')
    try:
        measured = getattr(desk, '_dns_measured', None)
        if not measured or revision is not None and measured.revision != revision:
            return None
        with ExitStack() as publication:
            try:
                lock_publication(desk, publication)
            except VpnError:
                raise VpnError('busy') from None
            try:
                check_current(desk, measured)
            except VpnError:
                return None
            return measured
    finally:
        desk.lock.release()


def render(desk, binding, body, publication, *, credentials):
    """Caller owns the desk lock. Keep the release locked through handoff."""
    lock_publication(desk, publication)
    return render_locked(desk, binding, body, credentials=credentials)


def render_locked(desk, binding, body, *, credentials):
    measured, version = binding.measured, binding.sing_box_version
    data = desk.path.parent
    try:
        if (desk._file is None or measured.unlock != desk._file.unlock_id
                or measured != getattr(desk, '_dns_measured', None)):
            raise ValueError
        if dns_gateway_region._snapshot(data) != measured.stamp:
            raise ValueError

        # Compare *all* redacted exits and rules with the reviewed input.
        # Neither the on-disk client nor the publisher supplies wire bytes.
        target = data / 'dns-lab'
        if version is not None:
            # Preserve the grant's exact tags even when its login was omitted.
            # Reject unknown fields before projecting onto Desktop's Clash input.
            pool, tags, policy = device_bundle._profile(body, 'sing-box')
            if device_bundle._render('sing-box', version, pool, tags, policy, credentials) != body:
                raise ValueError
            source = device_bundle._render('clash', None, pool, tags, policy, False)
        else:
            source = body
        document = router_profile._review(source)
        ca = dns_lab_profile._pin(target / 'lab-ca.pem')
        if ca.sha256 != measured.ca_sha256:
            raise ValueError
        inputs = dns_lab_profile._desktop_inputs(document, ca)
        redacted = router_profile._review(inputs['device.yaml'])
        endpoint, transport = measured.server, measured.transport
        client = dns_lab_profile._client_bytes(redacted, endpoint, transport)
        expected = dns_lab_profile._pair_files(client, endpoint, transport, ca, inputs)
        for name, content in expected.items():
            if dns_gateway_region._read(target / name, len(content)) != content:
                raise ValueError
        _, port, saved_transport, _ = dns_lab_profile._load_selection(
            (target / 'device.yaml', target / 'gateway.json'), target / 'lab-ca.pem',
            confirm_credentials=False, expected_binding=measured.binding_sha256)
        if saved_transport != transport:
            raise ValueError
        check_current(desk, measured)
        if version is not None:
            return dns_lab_sing_box.with_dns(json.loads(body), version, port, transport, ca)
        return dns_lab_profile._client_bytes(document, endpoint, transport)
    except (OSError, ValueError, RuntimeError):
        raise VpnError('invalid_lab_profile') from None
