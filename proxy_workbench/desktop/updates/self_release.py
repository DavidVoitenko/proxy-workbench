"""Read the newest release of the project and fetch one of its files.

The version comes from GitHub, the file from the same release over HTTPS, and the file counts only when its
SHA-256 is the one in `SHA256SUMS` of that release. Mirrors take no part. A download that was cut goes on from
where it stopped.
"""
from __future__ import annotations

import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import time
from urllib.parse import urljoin, urlsplit

from .. import host as desktop
from . import version_notice
from proxy_workbench.base import local_files, paths
from proxy_workbench.base.branding import PRODUCT_ID, PRODUCT_VERSION, PROJECT_URL
from proxy_workbench.delivery import rollout

INDEX = 'SHA256SUMS'
HOSTS = frozenset(('github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'))
VERSION = version_notice._VERSION
MAX_INDEX = 256 * 1024
MAX_FILE = 1024 ** 3
RESERVE = 64 * 1024 ** 2                # what must stay free beside the download and its unpacked copy
LONGEST = 2 * 60 * 60                   # seconds for one try, a slow connection continues in the next one
_LINE = re.compile(r'([0-9a-f]{64}) [ *]([A-Za-z0-9_][A-Za-z0-9._-]{0,199})')


class Problem(Exception):
    """Nothing was changed. The text is a code that the page translates."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _full(exc):
    return exc.errno in (errno.ENOSPC, getattr(errno, 'EDQUOT', errno.ENOSPC)) or getattr(exc, 'winerror', None) in (39, 112)


def _cached(path):
    try:
        info = local_files.local_path(path).lstat()
    except FileNotFoundError:
        return None
    except ValueError:
        raise Problem('not_writable') from None
    if not paths.regular_file(info) or info.st_nlink != 1 or info.st_size > MAX_FILE:
        raise Problem('not_writable')
    return info


class Release:
    """The published release. Tests give the addresses of a server of their own."""

    def __init__(self, *, api=version_notice.LATEST_URL, site=PROJECT_URL, hosts=HOSTS, scheme='https'):
        self._api, self._site, self._hosts, self._scheme = api, site, hosts, scheme
        self.data, self.current, self.port = None, PRODUCT_VERSION, None

    def _client(self, proxy):
        import httpx
        def check_route(request):
            # A redirect, fallback or download can outlive the route chosen at lookup.
            if self.port is not None:
                port = self.port()
                if proxy != (f'http://127.0.0.1:{port}' if port else None):
                    raise Problem('offline')

        return httpx.Client(proxy=proxy, trust_env=False, follow_redirects=False, timeout=30.0,
                            event_hooks={'request': [check_route]},
                            headers={'User-Agent': PRODUCT_ID, 'Accept-Encoding': 'identity'})

    def _open(self, client, url, headers=None):
        """A response of GitHub or of its own storage of files. Every hop is checked."""
        for _ in range(5):
            response = client.send(client.build_request('GET', url, headers=headers), stream=True)
            if response.status_code not in (301, 302, 303, 307, 308):
                return response
            response.close()
            url = urljoin(url, response.headers.get('location', ''))
            parts = urlsplit(url)
            if parts.scheme != self._scheme or parts.netloc not in self._hosts:
                raise Problem('unsafe_address')
        raise Problem('unsafe_address')

    def _text(self, client, url, limit):
        deadline = time.monotonic() + 30
        response = self._open(client, url)
        try:
            if response.status_code == 404:
                raise Problem('not_ready')
            if response.status_code != 200:
                raise Problem('offline')
            # The decoder can expand a single chunk past the limit before yielding it.
            if response.headers.get('content-encoding', 'identity').lower() != 'identity':
                raise Problem('bad_release')
            raw = bytearray()
            for chunk in response.iter_bytes():
                if len(raw) + len(chunk) > limit or time.monotonic() > deadline:
                    raise Problem('bad_release')
                raw.extend(chunk)
            return raw.decode('utf-8')
        finally:
            response.close()

    def latest(self, proxy=None):
        """The version and the notes of the newest stable release."""
        import httpx
        try:
            with self._client(proxy) as client:
                try:
                    return self._from_api(client)
                except (Problem, httpx.HTTPError):
                    # GitHub answers the API only a number of times per hour and address, and a shared exit uses
                    # that up. The page of the releases has no such limit and leads to the same version.
                    return self._from_page(client), ''
        except (httpx.HTTPError, OSError):
            raise Problem('offline') from None
        except (ValueError, RecursionError, desktop.UpdateError):
            raise Problem('bad_release') from None

    def _from_api(self, client):
        prior = rollout.stop_snapshot(self.data)
        release = json.loads(self._text(client, self._api, version_notice.MAX_RESPONSE),
                             object_pairs_hook=desktop._update_fields)
        tag = release.get('tag_name') if isinstance(release, dict) else None
        if (not isinstance(tag, str) or not VERSION.fullmatch(tag[1:]) or tag[0] != 'v'
                or release.get('draft') is not False or release.get('prerelease') is not False):
            raise Problem('bad_release')
        self.rule = rollout.observe(self.data, release, prior=prior)
        self.unrestricted = rollout.unrestricted(release)
        if (self.rule and not self.rule[1]) or rollout.stopped(self.data, tag[1:]):
            return self.current, ''
        return tag[1:], version_notice._notes(release.get('body'))

    def _from_page(self, client):
        url = f'{self._site}/releases/latest'
        with client.stream('GET', url) as response:
            location = urljoin(url, response.headers.get('location', ''))
        prefix = f'{self._site}/releases/tag/v'
        version = location.removeprefix(prefix)
        if response.status_code not in (301, 302) or not VERSION.fullmatch(version):
            raise Problem('offline')
        if rollout.stopped(self.data, version):
            raise Problem('not_ready')
        return version

    def _url(self, version, name):
        return f'{self._site}/releases/download/v{version}/{name}'

    def digests(self, version, proxy=None):
        """`SHA256SUMS` of this release as a dictionary. It is published last, so before that nothing is ready."""
        import httpx
        try:
            with self._client(proxy) as client:
                text = self._text(client, self._url(version, INDEX), MAX_INDEX)
        except (httpx.HTTPError, OSError):
            raise Problem('offline') from None
        except ValueError:
            raise Problem('bad_release') from None
        rows = [_LINE.fullmatch(line) for line in text.splitlines()]
        found = {row[2]: row[1] for row in rows if row}
        if not rows or not all(rows) or len(found) != len(rows):
            raise Problem('bad_release')
        return found

    def signed(self, version, name, digest, proxy=None):
        """A build with a built-in publisher key wants the signature of that key as well."""
        import httpx
        from proxy_workbench.delivery import update_preflight as check
        if check._BUILTIN_PUBLISHER is None:
            return
        try:
            with self._client(proxy) as client:
                catalog = json.loads(self._text(client, self._url(version, 'updates.json'), check.MAX_MANIFEST),
                                     object_pairs_hook=check._unique)
            found, candidate = check._select_catalog(catalog, None, require_newer=False)
        except (httpx.HTTPError, OSError):
            raise Problem('offline') from None
        except (check.Refusal, desktop.UpdateError, ValueError, KeyError, TypeError, RecursionError):
            raise Problem('not_signed') from None
        if (found, candidate.version, candidate.sha256) != (name, version, digest):
            raise Problem('not_signed')

    def fetch(self, version, name, digest, folder, *, proxy=None, active=lambda: None, progress=lambda share: None):
        """The checked file in `folder`. `active` raises to stop the download, `progress` gets 0..1."""
        import httpx
        folder = Path(folder)
        target, part = folder / name, folder / (name + '.part')
        try:
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            if _cached(target) is not None:
                if file_digest(target) == digest:
                    return target
                target.unlink()
            self._receive(self._url(version, name), part, proxy, active, progress)
            active()
            if file_digest(part) != digest:
                part.unlink()           # Wrong bytes never become a file that somebody could open.
                raise Problem('wrong_checksum')
            os.replace(part, target)
            return target
        except httpx.HTTPError:
            raise Problem('cut' if part.is_file() and part.stat().st_size else 'offline') from None
        except OSError as exc:
            if _full(exc):
                part.unlink(missing_ok=True)
                raise Problem('no_space') from None
            raise Problem('not_writable') from None

    def _receive(self, url, part, proxy, active, progress):
        previous = _cached(part)
        have = previous.st_size if previous else 0
        deadline = time.monotonic() + LONGEST
        with self._client(proxy) as client:
            response = self._open(client, url, {'Range': f'bytes={have}-'} if have else None)
            try:
                if response.status_code == 416:     # Everything was there already, the checksum decides.
                    return
                if response.status_code == 404:
                    raise Problem('not_ready')
                if response.status_code not in (200, 206):
                    raise Problem('offline')
                if response.status_code == 200:
                    have = 0
                elif not response.headers.get('content-range', '').startswith(f'bytes {have}-'):
                    raise Problem('bad_release')
                length = response.headers.get('content-length', '')
                total = have + int(length) if length.isdecimal() else 0
                if total > MAX_FILE:
                    raise Problem('bad_release')
                if shutil.disk_usage(part.parent).free < 3 * total - have + RESERVE:
                    raise Problem('no_space')
                # Check the open file before truncating a previous partial download.
                flags = os.O_WRONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
                if previous is None:
                    flags |= os.O_CREAT | os.O_EXCL
                with os.fdopen(os.open(part, flags, 0o600), 'wb') as output:
                    opened = os.fstat(output.fileno())
                    if (not paths.regular_file(opened) or opened.st_nlink != 1
                            or previous and (not os.path.samestat(previous, opened) or previous.st_size != opened.st_size)):
                        raise Problem('not_writable')
                    output.seek(have)
                    output.truncate()
                    for chunk in response.iter_raw():      # Each piece at once: a cut keeps what has come.
                        active()
                        have += len(chunk)
                        if have > MAX_FILE or time.monotonic() > deadline:
                            raise Problem('cut')
                        output.write(chunk)
                        if total:
                            progress(have / total)
                    output.flush()
                    os.fsync(output.fileno())
                if total and have != total:
                    raise Problem('cut')
            finally:
                response.close()


def file_digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()
