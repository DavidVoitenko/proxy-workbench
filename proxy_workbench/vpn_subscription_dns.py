"""Reproduce the exact measured Desktop pair for a local Mihomo subscription."""
from __future__ import annotations

from . import dns_gateway_region, dns_lab_profile, region_presets, router_profile
from .vpn_exits import VpnError


def render(desk, measured, body, publication):
    """Caller owns the desk lock. Keep the release locked through handoff."""
    data = desk.path.parent
    try:
        if (desk._file is None or measured.unlock != desk._file.unlock_id
                or measured != getattr(desk, '_dns_measured', None)):
            raise ValueError
        if dns_lab_profile._WINDOWS:
            from . import dns_lab_windows
            publication.enter_context(dns_lab_windows.storage(data, desktop=True))
        folder = region_presets._directory(data)
        publication.enter_context(region_presets._install_lock(folder, blocking=False))
        if dns_gateway_region._snapshot(data) != measured.stamp:
            raise ValueError

        # Compare *all* redacted exits and rules with the reviewed input.
        # Neither the on-disk client nor the publisher supplies wire bytes.
        target = data / 'dns-lab'
        document = router_profile._review(body)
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
        _, _, saved_transport, _ = dns_lab_profile._load_selection(
            (target / 'device.yaml', target / 'gateway.json'), target / 'lab-ca.pem',
            confirm_credentials=False, expected_binding=measured.binding_sha256)
        if saved_transport != transport or dns_gateway_region._snapshot(data) != measured.stamp:
            raise ValueError
        preset = region_presets.select(data, measured.country, measured.public_key, confirmed=True,
                                       release_sha256=measured.release_sha256)
        if (preset['revision'] != measured.revision
                or preset.get('dns_lab') != dict(profile=measured.profile, transport=transport)):
            raise ValueError
        return dns_lab_profile._client_bytes(document, endpoint, transport)
    except (OSError, ValueError, RuntimeError):
        raise VpnError('invalid_lab_profile') from None
