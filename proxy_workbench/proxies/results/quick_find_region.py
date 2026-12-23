"""Explicit signed ceilings for a single protected search."""
from __future__ import annotations

import hashlib
import math

from proxy_workbench.base import branding, i18n
from ..checks import pipeline
from proxy_workbench.sites.regions import options as region_options, presets as region_presets
from ..health import pause as target_health_pause
from proxy_workbench.base.local_arguments import Refusal
from ..checks.workbench import WorkbenchError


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
    pin, warning = _selection(data, country, revision, supplied)
    return pin, warning[i18n.LANG]


def _selection(data, country, revision, supplied):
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
    return pin, item['warning']


def desktop_catalog(data):
    """Only offer the currently verifiable release. Never expose the publisher key."""
    try:
        path = region_presets._installed_path(data)
        if path is None:
            return {}
        key = region_options._publisher(data, '')
        payload = region_presets._stored(path, key)
        region_presets._current(payload, region_presets._clock(None))
        if path == region_presets._installed_path(data):
            return region_presets._summary(payload)
    except (OSError, region_presets.PresetError):
        pass
    return {'unavailable': True}


def desktop_selection(data, country, revision):
    # A worker may run in a different process or after a restart. Always
    # require the independently provisioned key, including on every request.
    try:
        return _selection(data, country, revision, '')
    except Refusal:
        raise Refusal('region_changed') from None


def require_current(data, pin):
    current = desktop_selection(data, pin['country'], pin['revision'])
    if current[0] != pin:
        raise Refusal('region_changed')
    return current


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


def review(approved, limits, config, named, minimum):
    """Compile the restricted response rules before requesting consent."""
    from ..health import outage_retry
    from ..checks import engine as proxytool

    if named or not outage_retry.permitted_targets(config, protected=True):
        raise Refusal('region_incompatible_profile')
    try:
        proxytool._CheckRun(limits['rate'], restricted(config, approved[0]), min_success=minimum)
    except WorkbenchError:
        raise Refusal('region_incompatible_profile') from None
    return describe(approved, limits, config)


def summary(approved, job, config):
    return {'region': describe(approved, job.scope.budgets, config)}


def describe(approved, limits, config):
    pin, warning = approved
    config = restricted(config, pin)
    effective = {
        'workers': limits['workers'], 'rate': limits['rate'], 'timeout': config['timeout'],
        'max_bytes': config['max_bytes'], 'request_profile': config['request_profile'],
    }
    return dict(pin, warning=warning, effective=effective)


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
        self.check_operator = None

    async def _wait_until_ready(self, budget):
        await super()._wait_until_ready(budget)
        try:
            if self.args is None:
                require_current(self.data, self.pin)
                if self.check_operator is not None:
                    self.check_operator()
            elif approval(self.args, self.data)[0] != self.pin:
                raise Refusal('region_policy_changed')
        except Refusal as exc:
            self.refusal = exc
            self.control.pause()
            self.want_reached()
            raise pipeline.MeasurementDeferred('E_CONFLICT_REVISION', 'Regional approval changed.') from None
