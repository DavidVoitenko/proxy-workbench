"""Explicit signed ceilings for a single protected CLI search."""
from __future__ import annotations

import hashlib
import math

from . import (
    branding,
    i18n,
    pipeline,
    region_options,
    region_presets,
    target_health_pause,
)
from .source_assessment import Refusal
from .workbench import WorkbenchError


def approval(args, data):
    """Keep warnings and the supplied public key out of the durable scope."""
    fields = args.region_preset, args.region_revision, args.region_key
    if args.confirm_region != 1 or any(len(field or ()) != 1 for field in fields):
        raise Refusal('region_confirmation_required')
    if not getattr(args, 'pause_on_interruption', False) and not hasattr(args, 'resume'):
        raise Refusal('region_protected_plan_required')
    if getattr(args, 'advance', None):
        raise Refusal('cannot_advance')
    country, revision, supplied = (field[0] for field in fields)
    if not supplied:
        raise Refusal('invalid_public_key')
    try:
        key = region_options._publisher(data, supplied)
        item = region_presets.desktop_selection(data, country, key, revision=revision)
    except region_presets.PresetError as exc:
        raise Refusal(exc.code) from None
    pin = {
        'country': item['country'], 'revision': revision, 'release_sha256': item['digest'],
        'publisher_sha256': hashlib.sha256(bytes.fromhex(key)).hexdigest(),
        'expires_at': item['expires_at'], 'options': item['options'],
    }
    return pin, item['warning'][i18n.LANG]


def restricted(config, pin):
    """Change only request ceilings. Preserve target objects for the recovery meter."""
    options = pin['options']
    profile = options['request_profile']
    if (config.get('request_profile') != profile
            or config.get('request_profile_digest') != branding.profile_digest(profile)):
        raise Refusal('region_request_profile_mismatch')
    timeout, size = config.get('timeout'), config.get('max_bytes')
    if (type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0
            or type(size) is not int or size <= 0):
        raise Refusal('invalid_profile')
    request = dict(config, timeout=min(timeout, options['timeout']), max_bytes=min(size, options['max_bytes']))
    if 'connect_timeout' in config:
        request['connect_timeout'] = min(config['connect_timeout'], request['timeout'])
    return request


def summary(approved, job, config):
    pin, warning = approved
    config = restricted(config, pin)
    limits = job.scope.budgets
    effective = {
        'workers': limits['workers'], 'rate': limits['rate'], 'timeout': config['timeout'],
        'max_bytes': config['max_bytes'], 'request_profile': config['request_profile'],
    }
    return {'region': dict(pin, warning=warning, effective=effective)}


class RegionalRun(target_health_pause.RecoveryRun):
    """Recheck approval after rate waits, before the next request can reserve budget."""

    def __init__(self, config, options, *, data, args, pin, **kwargs):
        self.request_config = restricted(config, pin)
        try:
            super().__init__(self.request_config, options, **kwargs)
        except WorkbenchError:
            raise Refusal('region_incompatible_profile') from None
        self.data, self.args, self.pin = data, args, pin
        self.refusal = None

    async def _wait_until_ready(self, budget):
        await super()._wait_until_ready(budget)
        try:
            if approval(self.args, self.data)[0] != self.pin:
                raise Refusal('region_policy_changed')
        except Refusal as exc:
            self.refusal = exc
            self.control.pause()
            self.want_reached()
            raise pipeline.MeasurementDeferred('E_CONFLICT_REVISION', 'Regional approval changed.') from None
