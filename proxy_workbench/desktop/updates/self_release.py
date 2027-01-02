"""Read the newest release of the project and fetch one of its files.

The version comes from GitHub, the file from the same release over HTTPS, and the file counts only when its
SHA-256 is the one in `SHA256SUMS` of that release. A download that was cut goes on from where it stopped.

Spare places are asked only after a yes and only while GitHub is silent. There the version and the SHA-256 come
from the note with the Ed25519 signature of the project, see delivery/spare_note.py. A large file comes in pieces, and
each of them is checked, so a cut download goes on with the next piece.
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
from types import SimpleNamespace
from urllib.parse import urljoin, urlsplit

from .. import host as desktop
from . import version_notice
from proxy_workbench.base import local_files, paths
from proxy_workbench.base.branding import PRODUCT_ID, PRODUCT_VERSION, PROJECT_URL
from proxy_workbench.delivery import rollout, spare_note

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

    def __init__(self, *, api=version_notice.LATEST_URL, site=PROJECT_URL, hosts=HOSTS, scheme='https',
                 fallback_origins=(), public_key=None):
        self._api, self._site, self._hosts, self._scheme = api, site, hosts, scheme
        self._fallback_origins = tuple(fallback_origins or ())
        self._public_key = public_key
        self._mirror_catalog = None
        self._notes = {}                # The signed note of each spare place that has answered.
        self._proved = None             # The version, file and digest whose signature was checked, see `signed`.
        self.last_source = ('', '')
        self.last_verified = ''
        self.data, self.current, self.port = None, PRODUCT_VERSION, None

    def _publisher_key(self):
        from proxy_workbench.delivery import update_preflight as check
        from . import desktop as desktop_updates
        if self._public_key:
            return self._public_key
        if check._BUILTIN_PUBLISHER is not None:
            return check._BUILTIN_PUBLISHER.hex()
        if self.data is not None:
            try:
                key_path = Path(self.data) / desktop_updates.PUBLIC_KEY
                if key_path.is_file() and not key_path.is_symlink():
                    return desktop_updates._read_key(key_path)[1]
            except (OSError, ValueError, desktop.UpdateError):
                return None
        return None

    def _spare_ready(self):
        return spare_note.configured() or bool(self._publisher_key())

    def _open_mirror(self, client, url, expected_host, headers=None):
        """Strict fetch from one mirror host. Never follows cross-host redirects."""
        parts = urlsplit(url)
        if parts.scheme != self._scheme or parts.netloc != expected_host:
            raise Problem('unsafe_address')
        response = client.send(client.build_request('GET', url, headers=headers), stream=True)
        if response.status_code in (301, 302, 303, 307, 308):
            response.close()
            raise Problem('unsafe_address')
        return response

    def _mirror_text(self, client, url, expected_host, limit):
        deadline = time.monotonic() + 30
        response = self._open_mirror(client, url, expected_host)
        try:
            if response.status_code == 404:
                raise Problem('not_ready')
            if response.status_code != 200:
                raise Problem('offline')
            if response.headers.get('content-encoding', 'identity').lower() != 'identity':
                raise Problem('bad_release')
            raw = bytearray()
            for chunk in response.iter_bytes():
                if len(raw) + len(chunk) > limit or time.monotonic() > deadline:
                    raise Problem('bad_release')
                raw.extend(chunk)
            return raw.decode('utf-8')
        except UnicodeDecodeError:          # One broken place must not end the question to the others.
            raise Problem('bad_release') from None
        finally:
            response.close()

    def _parse_sums(self, text):
        rows = [_LINE.fullmatch(line) for line in text.splitlines()]
        found = {row[2]: row[1] for row in rows if row}
        if not rows or not all(rows) or len(found) != len(rows):
            raise Problem('bad_release')
        return found

    def _catalog_from_mirror(self, client, kind, base_url, *, version=None):
        """Fetch and Ed25519-verify updates.json from one fallback mirror: the note of the project or an older catalog."""
        from proxy_workbench.delivery import update_preflight as check
        base = base_url.rstrip('/')
        parsed = urlsplit(base)
        if parsed.scheme != self._scheme or not parsed.netloc:
            raise Problem('unsafe_address')
        candidates_urls = ([f'{base}/v{version}/updates.json', f'{base}/updates.json']
                           if version else [f'{base}/updates.json'])
        text, used_base = None, base
        last_err = Problem('offline')
        for url in candidates_urls:
            try:
                text = self._mirror_text(client, url, parsed.netloc, check.MAX_MANIFEST)
                used_base = url.rsplit('/', 1)[0]
                break
            except Problem as exc:
                last_err = exc
                if exc.code == 'not_ready':
                    continue
                raise
        if text is None:
            raise last_err
        if spare_note.ours(text):
            note = self._read_note(text)
            self._notes[kind, base] = note
            if note.made < rollout.spare_made(self.data):
                if version is not None:
                    raise Problem('not_ready')
                return self.current, {}, base
            if version is not None and note.version != version:
                raise Problem('not_ready')
            if not note.version or rollout.stopped(self.data, note.version):
                return self.current, {}, base
            return note.version, {name: SimpleNamespace(version=file.version, sha256=file.sha256)
                                  for name, file in note.files.items()}, base
        key_hex = self._publisher_key()
        if not key_hex:
            raise Problem('offline')        # This copy knows no publisher of a catalog, so nothing was wrong either.
        try:
            payload = json.loads(text, object_pairs_hook=check._unique)
            verified = check._verify_catalog(payload, key_hex, require_newer=False)
        except (check.Refusal, desktop.UpdateError, ValueError, KeyError, TypeError, RecursionError):
            raise Problem('not_signed') from None
        found_version = payload.get('version')
        if not isinstance(found_version, str) or not VERSION.fullmatch(found_version):
            raise Problem('not_signed')
        if version is not None and found_version != version:
            raise Problem('not_ready')      # The signature is right. This place is behind or ahead.
        if rollout.stopped(self.data, found_version):
            return self.current, {}, used_base
        return found_version, verified, used_base

    def _read_note(self, text):
        """A note that counts. What it takes back is remembered at once, whatever else it says."""
        if not spare_note.configured():
            raise Problem('offline')
        try:
            note = spare_note.read(text)
        except spare_note.Refused as exc:
            raise Problem('offline' if exc.code == 'unavailable' else 'not_signed') from None
        rollout.withdraw(self.data, note.withdrawn)
        return note

    def _pieces(self, client, version, name, digest):
        """Who has this very file in pieces: (kind, host, addresses) for each place, and the pieces themselves.

        One place can tell about the files of another, so the note of jsDelivr is enough while the branch is still old.
        """
        import httpx
        spare_ready = self._spare_ready()
        for kind, base_url in self._fallback_origins:
            if kind in spare_note.HOLDERS and not spare_ready:
                continue
            key = kind, base_url.rstrip('/')
            if key not in self._notes:
                try:
                    text = self._mirror_text(client, key[1] + '/' + spare_note.NAME, urlsplit(key[1]).netloc, spare_note.MAX_NOTE)
                    if spare_note.ours(text):
                        self._notes[key] = self._read_note(text)
                except (Problem, httpx.HTTPError, OSError, UnicodeError):
                    pass
        floor = max(rollout.spare_made(self.data), max((note.made for note in self._notes.values()), default=0))
        if floor > 0:
            rollout.observe_spare_made(self.data, floor)
        found, pieces = [], ()
        for note in self._notes.values():
            file = note.files.get(name)
            if (note.made < floor or note.version != version or file is None or file.sha256 != digest
                    or rollout.stopped(self.data, version)):
                continue
            pieces = file.pieces
            for kind, base_url in self._fallback_origins:
                ref = '' if kind == 'custom' else note.places.get(kind)
                if kind == 'custom' or (ref and len(ref) == 40):
                    folder = spare_note.folder(kind, base_url, ref)
                    row = kind, urlsplit(folder).netloc, tuple(f'{folder}/{piece.path}' for piece in pieces)
                    if row not in found:
                        found.append(row)
        return found, pieces

    def _collect(self, places, pieces, spare, proxy, active, progress):
        """Put the pieces together in `spare` and return the place of the last one. What is there already and right stays."""
        import httpx
        total, have, done, last = sum(piece.size for piece in pieces), 0, 0, places[0]
        previous = _cached(spare)
        flags = os.O_RDWR | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        if previous is None:
            flags |= os.O_CREAT | os.O_EXCL
        part = spare.with_name(spare.name + '.part')
        with os.fdopen(os.open(spare, flags, 0o600), 'r+b') as output:
            opened = os.fstat(output.fileno())
            if (not paths.regular_file(opened) or opened.st_nlink != 1
                    or (previous is not None and (not os.path.samestat(previous, opened) or previous.st_size != opened.st_size))):
                raise Problem('not_writable')
            while done < len(pieces) and _is(output.read(pieces[done].size), pieces[done]):
                have, done = have + pieces[done].size, done + 1
            output.seek(have)
            output.truncate()
            if shutil.disk_usage(spare.parent).free < 3 * total - have + RESERVE:
                raise Problem('no_space')
            for number in range(done, len(pieces)):
                piece, failure, wrong = pieces[number], None, False
                for at, (_, host, urls) in enumerate(places):
                    part.unlink(missing_ok=True)
                    try:
                        self._receive(urls[number], part, proxy, active,
                                      lambda share: progress((have + share * piece.size) / total),
                                      mirror_host=host, max_bytes=piece.size)
                        active()
                        part_info = _cached(part)
                        if part_info is None or part_info.st_size != piece.size:
                            wrong = True
                            continue
                        pflags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
                        with os.fdopen(os.open(part, pflags), 'rb') as pin:
                            pstat = os.fstat(pin.fileno())
                            if not paths.regular_file(pstat) or pstat.st_nlink != 1 or not os.path.samestat(part_info, pstat):
                                raise Problem('not_writable')
                            raw = pin.read(piece.size + 1)
                        if _is(raw, piece):
                            output.write(raw)
                            output.flush()
                            have, last = have + piece.size, places[at]
                            places = places[at:] + places[:at]      # The next piece comes from the place that works.
                            break
                        wrong = True
                    except Problem as exc:
                        if exc.code in ('stopped', 'no_space', 'not_writable'):
                            raise
                        failure = failure or exc
                    except httpx.HTTPError:
                        failure = failure or Problem('offline')
                    finally:
                        part.unlink(missing_ok=True)
                else:
                    raise Problem('wrong_checksum' if wrong else 'cut' if have else failure.code)
            os.fsync(output.fileno())
        return last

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
        self._notes = {}
        try:
            with self._client(proxy) as client:
                try:
                    result = self._from_api(client)
                except (Problem, httpx.HTTPError):
                    # GitHub answers the API only a number of times per hour and address, and a shared exit uses
                    # that up. The page of the releases has no such limit and leads to the same version.
                    result = self._from_page(client), ''
                self.last_source = ('github', 'github.com')
                self.last_verified = 'tls'
                self._mirror_catalog = None
                return result
        except (ValueError, RecursionError, desktop.UpdateError):
            if not self._fallback_origins:
                raise Problem('bad_release') from None
        except (Problem, httpx.HTTPError, OSError) as primary_err:
            if isinstance(primary_err, Problem) and primary_err.code == 'not_ready':
                raise
            if not self._fallback_origins:
                if isinstance(primary_err, Problem):
                    raise
                raise Problem('offline') from None
        # A place that is behind has a right signature as well. So all of them are asked, and the newest one counts,
        # unless another place says that this version was taken back.
        saw_bad, answers = False, []
        spare_ready = self._spare_ready()
        try:
            with self._client(proxy) as client:
                for kind, base_url in self._fallback_origins:
                    if kind in spare_note.HOLDERS and not spare_ready:
                        continue
                    try:
                        version, verified, used_base = self._catalog_from_mirror(client, kind, base_url)
                    except Problem as exc:
                        if exc.code in ('not_signed', 'bad_release'):
                            saw_bad = True
                        continue
                    except (httpx.HTTPError, OSError):
                        continue
                    answers.append((version, verified, kind, (urlsplit(base_url).hostname or kind).lower(), used_base))
        except (httpx.HTTPError, OSError):
            pass
        if not answers:
            raise Problem('not_signed' if saw_bad else 'offline')
        gone = {version for note in self._notes.values() for version in note.withdrawn}
        floor = max(rollout.spare_made(self.data), max((note.made for note in self._notes.values()), default=0))
        if floor > 0:
            rollout.observe_spare_made(self.data, floor)
        best = None
        for answer in answers:
            note = self._notes.get((answer[2], answer[4].rstrip('/')))
            if (answer[0] in gone or rollout.stopped(self.data, answer[0])
                    or (note is not None and note.made < floor)):
                answer = (self.current, {}, *answer[2:])
            if best is None or desktop.compare_versions(answer[0], best[0]) > 0:
                best = answer
        self._mirror_catalog = best
        self.last_source, self.last_verified = best[2:4], 'ed25519'
        return best[0], ''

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
        primary_err = None
        try:
            with self._client(proxy) as client:
                text = self._text(client, self._url(version, INDEX), MAX_INDEX)
            found = self._parse_sums(text)
            self.last_source = ('github', 'github.com')
            self.last_verified = 'tls'
            return found
        except Problem as exc:
            primary_err = exc
            if exc.code == 'bad_release' or not self._fallback_origins:
                raise
        except (httpx.HTTPError, OSError):
            primary_err = Problem('offline')
            if not self._fallback_origins:
                raise primary_err from None
        except ValueError:
            raise Problem('bad_release') from None
        saw_checksum = saw_bad = False
        collected = []
        spare_ready = self._spare_ready()
        try:
            with self._client(proxy) as client:
                for kind, base_url in self._fallback_origins:
                    if kind in spare_note.HOLDERS and not spare_ready:
                        continue
                    base_key = base_url.rstrip('/')
                    try:
                        cached = self._mirror_catalog
                        known_note = self._notes.get((kind, base_key))
                        if cached and cached[0] == version and cached[2] == kind:
                            _, verified, _, host, used_base = cached
                        elif known_note is not None:
                            host = (urlsplit(base_url).hostname or kind).lower()
                            used_base = base_key
                            verified = ({name: SimpleNamespace(version=f.version, sha256=f.sha256)
                                         for name, f in known_note.files.items()}
                                        if known_note.version == version and known_note.files else {})
                        else:
                            _, verified, used_base = self._catalog_from_mirror(client, kind, base_url, version=version)
                            host = (urlsplit(base_url).hostname or kind).lower()
                        if not verified:
                            continue
                        # If SHA256SUMS exists on the same mirror, it must agree with the Ed25519-signed catalog.
                        # The note has them under its signature, so there is nothing to compare.
                        parsed = urlsplit(used_base)
                        try:
                            sums_text = None if (kind, base_key) in self._notes else self._mirror_text(
                                client, f'{used_base}/{INDEX}', parsed.netloc, MAX_INDEX)
                        except Problem as exc:
                            if exc.code == 'not_ready':
                                sums_text = None
                            else:
                                raise
                        if sums_text is not None:
                            mirror_sums = self._parse_sums(sums_text)
                            for name, candidate in verified.items():
                                if name in mirror_sums and mirror_sums[name] != candidate.sha256:
                                    raise Problem('wrong_checksum')
                        collected.append((kind, base_key, verified, host, used_base))
                    except Problem as exc:
                        if exc.code == 'wrong_checksum':
                            saw_checksum = True
                        elif exc.code in ('not_signed', 'bad_release'):
                            saw_bad = True
                        continue
                    except (httpx.HTTPError, OSError):
                        continue
        except (httpx.HTTPError, OSError):
            pass
        floor = max(rollout.spare_made(self.data), max((note.made for note in self._notes.values()), default=0))
        if floor > 0:
            rollout.observe_spare_made(self.data, floor)
        if rollout.stopped(self.data, version):
            raise Problem('not_ready')
        for kind, base_key, verified, host, used_base in collected:
            note = self._notes.get((kind, base_key))
            if note is not None and note.made < floor:
                continue
            self._mirror_catalog = (version, verified, kind, host, used_base)
            self.last_source = (kind, host)
            self.last_verified = 'ed25519'
            return {name: candidate.sha256 for name, candidate in verified.items()}
        if saw_checksum:
            raise Problem('wrong_checksum')
        if saw_bad:
            raise Problem('not_signed')
        raise primary_err or Problem('offline')

    def signed(self, version, name, digest, proxy=None):
        """A build with a built-in publisher key wants the signature of that key as well."""
        import httpx
        from proxy_workbench.delivery import update_preflight as check
        if rollout.stopped(self.data, version):
            raise Problem('not_ready')
        if check._BUILTIN_PUBLISHER is None and not (self._fallback_origins and self._mirror_catalog and self._mirror_catalog[0] == version):
            return
        if self._mirror_catalog and self._mirror_catalog[0] == version:
            candidate = self._mirror_catalog[1].get(name)
            if candidate is None or (candidate.version, candidate.sha256) != (version, digest):
                raise Problem('not_signed')
            self._proved = version, name, digest
            return
        try:
            with self._client(proxy) as client:
                catalog = json.loads(self._text(client, self._url(version, 'updates.json'), check.MAX_MANIFEST),
                                     object_pairs_hook=check._unique)
            found, candidate = check._select_catalog(catalog, None, require_newer=False)
        except Problem as exc:
            if exc.code not in ('offline', 'not_ready') or not self._fallback_origins:
                raise
            primary_err = exc
        except (httpx.HTTPError, OSError):
            if not self._fallback_origins:
                raise Problem('offline') from None
            primary_err = Problem('offline')
        except (check.Refusal, desktop.UpdateError, ValueError, KeyError, TypeError, RecursionError):
            raise Problem('not_signed') from None
        else:
            if (found, candidate.version, candidate.sha256) != (name, version, digest):
                raise Problem('not_signed')
            self._proved = version, name, digest
            return
        saw_bad = False
        collected = []
        spare_ready = self._spare_ready()
        with self._client(proxy) as client:
            for kind, base_url in self._fallback_origins:
                if kind in spare_note.HOLDERS and not spare_ready:
                    continue
                try:
                    _, verified, used_base = self._catalog_from_mirror(client, kind, base_url, version=version)
                except Problem as exc:
                    if exc.code in ('not_signed', 'bad_release'):
                        saw_bad = True
                    continue
                except (httpx.HTTPError, OSError):
                    continue
                candidate = verified.get(name)
                if candidate is not None and (candidate.version, candidate.sha256) == (version, digest):
                    host = (urlsplit(base_url).hostname or kind).lower()
                    collected.append((kind, base_url.rstrip('/'), verified, host, used_base))
                else:
                    saw_bad = True
        floor = max(rollout.spare_made(self.data), max((note.made for note in self._notes.values()), default=0))
        if floor > 0:
            rollout.observe_spare_made(self.data, floor)
        if rollout.stopped(self.data, version):
            raise Problem('not_ready')
        for kind, base_key, verified, host, used_base in collected:
            note = self._notes.get((kind, base_key))
            if note is not None and note.made < floor:
                continue
            self._mirror_catalog = (version, verified, kind, host, used_base)
            self._proved = version, name, digest
            return
        raise Problem('not_signed') if saw_bad else primary_err

    def fetch(self, version, name, digest, folder, *, proxy=None, active=lambda: None, progress=lambda share: None):
        """The checked file in `folder`. `active` raises to stop the download, `progress` gets 0..1."""
        import httpx
        folder = Path(folder)
        target, part = folder / name, folder / (name + '.part')
        verified = 'ed25519+sha256' if self._proved == (version, name, digest) else 'sha256'
        try:
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            if _cached(target) is not None:
                if file_digest(target) == digest:
                    return target
                target.unlink()
            try:
                self._receive(self._url(version, name), part, proxy, active, progress)
                active()
                if file_digest(part) != digest:
                    part.unlink()           # Wrong bytes never become a file that somebody could open.
                    raise Problem('wrong_checksum')
                os.replace(part, target)
                self.last_source = ('github', 'github.com')
                self.last_verified = verified
                return target
            except Problem as primary_err:
                if not self._fallback_origins or primary_err.code not in ('offline', 'cut', 'not_ready'):
                    raise
                fallback_err = primary_err
            except httpx.HTTPError:
                if not self._fallback_origins:
                    raise Problem('cut' if part.is_file() and part.stat().st_size else 'offline') from None
                fallback_err = Problem('offline')
            # What GitHub has sent stays: the next try goes on from there when no spare place has the file.
            saw_bad, spare = False, folder / (name + '.spare')
            with self._client(proxy) as client:
                places, pieces = self._pieces(client, version, name, digest)
            if rollout.stopped(self.data, version):
                raise Problem('not_ready')
            if places:
                try:
                    kind, host, _ = self._collect(places, pieces, spare, proxy, active, progress)
                    if file_digest(spare) != digest:
                        spare.unlink(missing_ok=True)
                        raise Problem('wrong_checksum')
                    os.replace(spare, target)
                    self.last_source, self.last_verified = (kind, host.lower()), 'ed25519+sha256'
                    part.unlink(missing_ok=True)
                    return target
                except Problem as exc:
                    if _cached(spare) is not None and not spare.stat().st_size:
                        spare.unlink()
                    if exc.code in ('stopped', 'no_space', 'not_writable', 'cut'):
                        raise                   # The pieces that have come stay for the next try.
                    saw_bad, fallback_err = exc.code == 'wrong_checksum', fallback_err if exc.code == 'not_ready' else exc
            for kind, base_url in self._fallback_origins:
                base = base_url.rstrip('/')
                parsed = urlsplit(base)
                if (parsed.scheme != self._scheme or not parsed.netloc
                        or (kind in spare_note.HOLDERS and (self._notes or not self._publisher_key()))):
                    continue                    # Built-in spare places serve signed notes and commit pieces only.
                for url in (f'{base}/v{version}/{name}', f'{base}/{name}'):
                    spare.unlink(missing_ok=True)
                    try:
                        self._receive(url, spare, proxy, active, progress,
                                      mirror_host=parsed.netloc, max_bytes=spare_note.MAX_FILE)
                        active()
                        if file_digest(spare) != digest:
                            spare.unlink(missing_ok=True)
                            saw_bad = True
                            break
                        os.replace(spare, target)
                        host = (parsed.hostname or kind).lower()
                        self.last_source = (kind, host)
                        self.last_verified = verified
                        part.unlink(missing_ok=True)
                        return target
                    except Problem as exc:
                        spare.unlink(missing_ok=True)
                        if exc.code == 'stopped':
                            raise
                        if exc.code == 'wrong_checksum':
                            saw_bad = True
                        if exc.code == 'not_ready':
                            continue        # What GitHub has said is the news, not that a spare place has no file.
                        fallback_err = exc
                        break
                    except httpx.HTTPError:
                        spare.unlink(missing_ok=True)
                        fallback_err = Problem('offline')
                        break
            raise Problem('wrong_checksum') if saw_bad else fallback_err
        except httpx.HTTPError:
            raise Problem('cut' if part.is_file() and part.stat().st_size else 'offline') from None
        except OSError as exc:
            if _full(exc):
                part.unlink(missing_ok=True)
                raise Problem('no_space') from None
            raise Problem('not_writable') from None

    def _receive(self, url, part, proxy, active, progress, *, mirror_host=None, max_bytes=MAX_FILE):
        previous = _cached(part)
        have = previous.st_size if previous else 0
        deadline = time.monotonic() + LONGEST
        with self._client(proxy) as client:
            headers = {'Range': f'bytes={have}-'} if have else None
            response = (self._open_mirror(client, url, mirror_host, headers) if mirror_host
                        else self._open(client, url, headers))
            try:
                if response.status_code == 416:     # Everything was there already, the checksum decides.
                    return
                if response.status_code == 404:
                    raise Problem('not_ready')
                if response.status_code not in (200, 206):
                    raise Problem('offline')
                if response.headers.get('content-encoding', 'identity').lower() != 'identity':
                    raise Problem('bad_release')
                if response.status_code == 200:
                    have = 0
                elif have == 0 or not response.headers.get('content-range', '').startswith(f'bytes {have}-'):
                    raise Problem('bad_release')
                length = response.headers.get('content-length', '')
                if length:
                    if not (length.isascii() and length.isdigit() and len(length) <= 12):
                        raise Problem('bad_release')
                    total = have + int(length)
                else:
                    total = 0
                if total > max_bytes or have > max_bytes:
                    raise Problem('bad_release')
                needed = 3 * total - have + RESERVE if total else max_bytes + RESERVE
                if shutil.disk_usage(part.parent).free < needed:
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
                        if have > max_bytes:
                            raise Problem('bad_release')
                        if time.monotonic() > deadline:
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


def _is(raw, piece):
    return len(raw) == piece.size and hashlib.sha256(raw).hexdigest() == piece.sha256


def file_digest(path, *, limit=MAX_FILE):
    try:
        checked = local_files.local_path(path)
        info = checked.lstat()
    except (OSError, ValueError):
        raise Problem('not_writable') from None
    if not paths.regular_file(info) or info.st_nlink != 1:
        raise Problem('not_writable')
    if info.st_size > limit:
        raise Problem('wrong_checksum')
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    try:
        fd = os.open(checked, flags)
    except OSError:
        raise Problem('not_writable') from None
    digest, total = hashlib.sha256(), 0
    with os.fdopen(fd, 'rb') as stream:
        opened = os.fstat(stream.fileno())
        if not paths.regular_file(opened) or opened.st_nlink != 1 or not os.path.samestat(info, opened):
            raise Problem('not_writable')
        while block := stream.read(desktop.READ_CHUNK):
            total += len(block)
            if total > limit:
                raise Problem('wrong_checksum')
            digest.update(block)
    return digest.hexdigest()
