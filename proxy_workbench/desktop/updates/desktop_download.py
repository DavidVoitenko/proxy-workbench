"""Fetch exactly one signed Desktop target and verify its GitHub Actions origin."""
from __future__ import annotations

from http.client import HTTPException
import os
from pathlib import Path
import tempfile
import time
from urllib.parse import urlsplit

from .. import host as desktop
from proxy_workbench.delivery import release_provenance as origin, rollout, update_preflight as check
from proxy_workbench.vpn import distribution as https


def _redirect(location):
    if (len(location) > 8192 or not location.isascii() or not location.isprintable()
            or any(ch in location for ch in (' ', '#', '\\'))):
        raise check.Refusal('download_refused')
    url = urlsplit(location)
    if (url.scheme != 'https' or url.netloc not in https._ASSET_HOSTS
            or not https._ASSET_PATH.fullmatch(url.path)):
        raise check.Refusal('download_refused')
    return url.netloc, url.path + ('?' + url.query if url.query else '')


def _fetch(path, tag, size, deadline, active):
    # Reuse the direct HTTPS transport and its wall-clock watchdog. Never use
    # a manifest URL or a GitHub API response field to build the initial GET.
    host = 'github.com'
    resource = f'/{origin.REPOSITORY}/releases/download/{tag}/{path.name}'
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags, 0o600), 'wb') as output:
        for attempt in range(2):
            active()
            with https._response(host, resource, deadline) as response:
                if not attempt and response.status in (301, 302, 303, 307, 308):
                    host, resource = _redirect(response.getheader('Location', ''))
                    continue
                if (response.status != 200 or response.getheader('Content-Encoding', 'identity').lower() != 'identity'
                        or response.getheader('Content-Length') not in (None, str(size))):
                    raise check.Refusal('download_refused')
                remaining = size
                while True:
                    block = response.read(min(remaining + 1, desktop.READ_CHUNK))
                    active()
                    https._remaining(deadline)
                    if len(block) > remaining or not block and remaining:
                        raise check.Refusal('artifact_mismatch')
                    if not block:
                        break
                    output.write(block)
                    remaining -= len(block)
                output.flush()
                os.fsync(output.fileno())
                return


def _published(tag, candidate, name, data, unchanged):
    commit, digests, release = origin.release_metadata(tag, data=data, active=unchanged)
    unchanged()
    if (release.get('tag_name') != tag or release.get('draft') is not False
            or release.get('prerelease') is not False or not release.get('published_at')):
        raise check.Refusal('unpublished_release')
    rollout.require_available(data, candidate.version)
    if digests[name] != candidate.sha256:
        raise check.Refusal('artifact_mismatch')
    return commit, digests


def download(destination, candidate, recheck, active, publish, verify_signature=None):
    """The worker alone owns staging. Publish with an exclusive hard link."""
    try:
        folder = https._local(destination.parent)
        original = folder.lstat()
        tag = 'v' + candidate.version
        name = destination.name
        if name != check._target(candidate.version):
            raise check.Refusal('download_refused')

        def unchanged():
            active()
            if not os.path.samestat(https._local(folder).lstat(), original):
                raise check.Refusal('changed_during_check')
            recheck()
            try:
                destination.lstat()
            except FileNotFoundError:
                return
            raise check.Refusal('output_exists')

        unchanged()
        commit, digests = _published(tag, candidate, name, folder.parent, unchanged)
        with tempfile.TemporaryDirectory(prefix='.download-', suffix='.part', dir=folder) as directory:
            staging = Path(directory)
            stage_info = staging.lstat()

            def ready():
                unchanged()
                check._require_release_dir(staging)
                if not os.path.samestat(staging.lstat(), stage_info):
                    raise check.Refusal('changed_during_check')

            staged = staging / name
            deadline = time.monotonic() + 600
            ready()
            _fetch(staging / origin.INDEX, tag, len(origin.checksum_bytes(digests)), deadline, active)
            ready()
            _fetch(staged, tag, candidate.size, deadline, active)
            ready()
            stamp = check._verify_package(staged, candidate)
            ready()
            origin.verify_files(staging, [origin.INDEX, name], digests, commit, ready)
            ready()
            check._require_unchanged(staged, stamp)
            signature = verify_signature(staged, stamp, ready) if verify_signature else None
            ready()
            check._require_unchanged(staged, stamp)
            publish(staged, destination)
        published = check._stamp(destination)
        if published[:4] != stamp[:4]:  # link count changes ctime
            raise check.Refusal('changed_during_check')
        if verify_signature:
            check._artifact_digest(destination, published, candidate.sha256)
        return published, signature
    except origin.VerificationError as exc:
        raise check.Refusal(exc.code) from None
    except FileExistsError:
        raise check.Refusal('output_exists') from None
    except (HTTPException, OSError, ValueError, RecursionError):
        raise check.Refusal('download_failed') from None
