"""Optional rollout in GitHub releases/latest, confirmed before installing a staged release."""
from __future__ import annotations

from contextlib import suppress
from datetime import datetime
import json
import re
import secrets
import time

from proxy_workbench.base import local_files, paths
from proxy_workbench.base.branding import PROJECT_URL
from . import update_preflight as check


LOCAL = 'update-group'
_RESTRICTED = 'update-rollout.json'
WINDOW = 48 * 3600
_MARKER = re.compile(r'<!-- pwb-rollout-v1 (v[0-9.]{5,29}) (stop|[1-9]|10) -->')


def policy(release):
    """Only the first line of this project's stable release may restrict its availability."""
    if not isinstance(release, dict) or not isinstance(body := release.get('body'), str):
        return None
    match = _MARKER.fullmatch(body.partition('\n')[0].rstrip('\r'))
    if (not match or (match[2] != 'stop' and body.count('<!-- pwb-rollout-v1 ') != 1)
            or release.get('tag_name') != match[1] or not check.VERSION.fullmatch(match[1][1:])
            or release.get('draft') is not False or release.get('prerelease') is not False
            or release.get('html_url') != f'{PROJECT_URL}/releases/tag/{match[1]}'):
        return None
    if match[2] == 'stop':
        return match[1][1:], 0, 0
    published = release.get('published_at')
    if not isinstance(published, str) or not re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', published):
        return None
    try:
        start = datetime.fromisoformat(published).timestamp()
    except (ValueError, OverflowError, OSError):
        return None
    return match[1][1:], int(match[2]), start


def read(raw):
    if not isinstance(raw, str) or len(raw) > 512 * 1024:
        return None
    try:
        return policy(json.loads(raw, object_pairs_hook=check._unique))
    except (check.Refusal, ValueError, RecursionError):
        return None


def _group(data):
    path = local_files.local_path((paths.default_data() if data is None else data) / LOCAL)
    try:
        before = check._stamp(path)
    except FileNotFoundError:
        try:
            local_files.publish_private_file(path, bytes([secrets.randbelow(100)]))
        except FileExistsError:  # Another instance published the local number first.
            pass
        before = check._stamp(path)
    with check._checked_open(path, before) as source:
        number = source.read(2)
    if len(number) != 1 or number[0] >= 100:
        raise ValueError('invalid update group')
    return number[0]


def allowed(rule, version, *, data=None, manual=False, clock=time.time):
    if rule is None or rule[0] != version:
        return True
    _, share, start = rule
    if not share:
        return False
    now = clock()
    if manual or now >= start + WINDOW or start > now + WINDOW:
        return True
    try:
        return _group(data) < share
    except (OSError, NotImplementedError, ValueError, check.Refusal):
        # A read-only profile can still check by hand or wait for general availability.
        return False


def _packaged(updates):
    """Keep the host's scheduler, proxy choice, checksum checks and installation transaction."""
    import httpx

    class Published(updates.release.Release):
        manual = False
        restricted = ''
        rule = None

        def remember(self, version):
            # A redirect tells us the tag but cannot lift a restriction, even after restart.
            if version != self.restricted:
                self.restricted = version
                with suppress(OSError, ValueError):
                    updates.desktop._write_json(local_files.local_path(self.data / _RESTRICTED), version)

        def _from_page(self, client):
            version = super()._from_page(client)
            if version == self.restricted:
                raise updates.Problem('not_ready')
            self.redirected = True
            return version

        def _text(self, client, url, limit):
            raw = super()._text(client, url, limit)
            if url == self._api:
                self.rule = policy(json.loads(raw, object_pairs_hook=check._unique))
            return raw

        def latest(self, proxy=None):
            self.rule = None
            self.redirected = False
            version, notes = super().latest(proxy)
            self.route = proxy
            if self.rule or self.redirected:
                self.remember(version)
            elif self.restricted == version:
                self.remember('')
            if not allowed(self.rule, version, data=self.data, manual=self.manual, clock=self.clock):
                # The ordinary withdrawal path also drops a previously prepared installer.
                return self.current, ''
            if self.rule and self.rule[0] == version:
                notes = notes.partition('\n')[2].lstrip()
            return version, notes

        def confirm(self, version, proxy, manual):
            # At quit the tunnel still exists. Do not retry on a different route or a tag-only page.
            if getattr(self, 'route', proxy) != proxy:
                raise updates.Problem('offline')
            deadline = time.monotonic() + 4
            with self._client(proxy) as client, client.stream('GET', self._api, timeout=2) as response:
                if response.status_code != 200 or response.headers.get('content-encoding', 'identity') != 'identity':
                    raise updates.Problem('offline')
                raw = bytearray()
                for block in response.iter_bytes():
                    if len(raw) + len(block) > updates.version_notice.MAX_RESPONSE or time.monotonic() > deadline:
                        raise updates.Problem('bad_release')
                    raw.extend(block)
            release = json.loads(raw.decode('utf-8'), object_pairs_hook=check._unique)
            if (not isinstance(release, dict) or release.get('draft') is not False
                    or release.get('prerelease') is not False or release.get('tag_name') != 'v' + version):
                raise updates.Problem('bad_release')
            return allowed(policy(release), version, data=self.data, manual=manual, clock=self.clock)

    class PackagedUpdate(updates.SelfUpdate):
        _manual = False
        _approved = None

        def __init__(self, *args, source=None, **kwargs):
            super().__init__(*args, source=source if source is not None else Published(), **kwargs)
            if source is None:
                self.source.data, self.source.clock, self.source.current = self.data, self.clock, self.current
                with suppress(OSError, ValueError, check.Refusal):
                    _, version = check._read_pointer(local_files.local_path(self.data / _RESTRICTED))
                    if isinstance(version, str) and check.VERSION.fullmatch(version):
                        self.source.restricted = version
                ready = self._state['ready']
                if ready and ready.get('rollout') is True:
                    self.source.restricted = ready['version']

        def _tidy(self):
            ready = self._state['ready']
            if ready and (not check.VERSION.fullmatch(ready['version'])
                          or ready['file'] != self.place.file(ready['version'])
                          or not re.fullmatch('[a-f0-9]{64}', ready['digest'])
                          or type(ready.get('by_hand', False)) is not bool):
                self._state['ready'] = None
            super()._tidy()

        def _usable(self, ready):
            if not ready:
                return False
            try:
                path = local_files.local_path(self.folder / ready['file'])
                return check._stamp(path)[2] <= updates.release.MAX_FILE
            except (OSError, ValueError, check.Refusal):
                return False

        def _save(self, **changes):
            # Keep the restriction with the download even if the separate cache could not be written.
            if changes.get('ready') and isinstance(self.source, Published):
                ready = changes['ready'] = changes['ready'].copy()
                if self._restricted(ready):
                    ready['rollout'] = True
                else:
                    ready.pop('rollout', None)
            return super()._save(**changes)

        def _ask(self, what):
            with self._wake:
                if not self._closed and not self._busy:
                    self._manual = True
                super()._ask(what)

        def look(self, *, fetch=True):
            with self._wake:
                if isinstance(self.source, Published):
                    self.source.manual = self._manual or not fetch
                self._manual = False
            return super().look(fetch=fetch)

        def _restricted(self, ready):
            return bool(ready and isinstance(self.source, Published) and self.source.restricted == ready['version'])

        def _confirm(self, ready, *, manual):
            self._approved = None
            try:
                port = self.port()
                proxy = f'http://127.0.0.1:{port}' if port else None
                if not self.source.confirm(ready['version'], proxy, manual):
                    self._save(ready=None, version='', notes='', code='')
                    self._clear()
                    return False
            except (updates.Problem, httpx.HTTPError, OSError, ValueError, RecursionError, check.Refusal):
                self._save(code='offline')
                return False
            return True

        def _finish_or_open(self):
            with self._wake:
                ready = self._state['ready']
                if self._closed or self._busy or not ready:
                    return
                self._busy = 'looking'
            try:
                if self._restricted(ready) and not self._confirm(ready, manual=True):
                    return
                if ready.get('by_hand'):
                    # Handing a file to the OS skips the normal installer's checksum check.
                    try:
                        path = local_files.local_path(self.folder / ready['file'])
                        stamp = check._stamp(path)
                        with check._checked_open(path, stamp) as stream:
                            if stamp[2] > updates.release.MAX_FILE or check._digest(stream, stamp[2]) != ready['digest']:
                                raise check.Refusal('wrong_checksum')
                    except (OSError, ValueError, check.Refusal):
                        self._save(ready=None, code='wrong_checksum')
                        return
                with self._wake:
                    if self._closed or ready is not self._state['ready']:
                        return
                    self._approved = ready
                super()._finish_or_open()
            finally:
                if not self._now:
                    self._approved = None
                    self._step('')

        def close(self):
            with self._wake:
                if self._closed:
                    return
                super().close()
                ready = self._state['ready']
                if self._busy or not self._restricted(ready) or not super().wanted() or not hasattr(self.source, 'route'):
                    return
            if self._confirm(ready, manual=False):
                self._approved = ready

        def wanted(self):
            # Quiet login has no live route yet. Wait for the normal check instead.
            ready = self._state['ready']
            return (not self._restricted(ready) or self._approved is ready) and super().wanted()

        def _came_up(self, child):
            # Popen failed. No process can report a successful start.
            return child is not None and super()._came_up(child)

    return PackagedUpdate


def launch(route, args):
    """Use the rollout-aware updater in frozen GUI builds, including the Linux AppImage."""
    from proxy_workbench.desktop.updates import self_update

    # The host imports its updater at launch. Scope the build's choice to this invocation.
    original, port = self_update.SelfUpdate, self_update.connection_port

    def protected_port(app):
        chosen = port(app)
        service = getattr(getattr(app, '_unblock', None), 'service', None)
        if not chosen and service is not None and (
                service.promise.closed_wish() or not service.promise.disconnected or service.guard.holds
                or service.restoring or service.coming or service.returning or service.dns_recovery
                or service.marks.get('system_proxy')):
            raise self_update.Problem('offline')
        return chosen

    try:
        self_update.SelfUpdate = _packaged(self_update)
        self_update.connection_port = protected_port
        return route(args)
    finally:
        self_update.SelfUpdate = original
        self_update.connection_port = port
