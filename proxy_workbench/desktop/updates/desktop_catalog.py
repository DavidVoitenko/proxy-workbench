"""Anonymous GitHub lookup for one signed catalog. Never follow metadata URLs."""
from __future__ import annotations

import hashlib
from http.client import HTTPException
import io
import json
import time

import httpx

from .. import host as desktop
from . import desktop_download as desktop_updates_download
from proxy_workbench.delivery import release_provenance as origin, rollout
from proxy_workbench.delivery import update_preflight as check, update_preflight_mirrors
from . import version_notice
from proxy_workbench.vpn import distribution as https
from proxy_workbench.vpn.exits import VpnError


def _bytes(tag, active):
    deadline = time.monotonic() + 15
    host = 'github.com'
    resource = f'/{origin.REPOSITORY}/releases/download/{tag}/{origin.CATALOG}'
    for attempt in range(2):
        active()
        with https._response(host, resource, deadline) as response:
            if not attempt and response.status in (301, 302, 303, 307, 308):
                host, resource = desktop_updates_download._redirect(response.getheader('Location', ''))
                continue
            output = io.BytesIO()
            update_preflight_mirrors._transfer(response, output, None, deadline)
            active()
            return output.getvalue()


def publication(transport, current, highest, active, *, data=None):
    """Check release provenance metadata here. The caller authenticates all signatures."""
    try:
        active()
        prior = rollout.stop_snapshot(data)
        release = version_notice._latest_release(transport)
        active()
        tag = release['tag_name']
        version = tag[1:]
        if (desktop.compare_versions(version, current) < 0
                or highest and desktop.compare_versions(version, highest) < 0):
            # A rollback can withdraw an older download, but cannot lift a hold.
            rollout.observe(data, release)
            raise check.Refusal('catalog_rollback')
        rollout.require_available(data, version, release=release, prior=prior)
        digests, digest = origin._release_digests(tag, release, data=data)
        if not digest:
            raise check.Refusal('catalog_unpublished')
        return tag, digests, digest, version_notice._notes(release.get('body'))
    except origin.VerificationError as error:
        raise check.Refusal(error.code) from None
    except (httpx.HTTPError, HTTPException, VpnError, OSError, ValueError, RecursionError):
        raise check.Refusal('github_unavailable') from None


def latest(transport, current, highest, active, *, data=None):
    tag, digests, digest, notes = publication(transport, current, highest, active, data=data)
    try:
        raw = _bytes(tag, active)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise check.Refusal('catalog_mismatch')
    except (httpx.HTTPError, HTTPException, VpnError, OSError, ValueError, RecursionError):
        raise check.Refusal('github_unavailable') from None
    catalog = json.loads(raw.decode('utf-8'), object_pairs_hook=check._unique)
    if not isinstance(catalog, dict) or catalog.get('version') != tag[1:]:
        raise check.Refusal('version_mismatch')
    return catalog, digests, notes
