"""Optional rollout in GitHub releases/latest, confirmed before installing a staged release."""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import re
import secrets
import threading
import time

from proxy_workbench.base import local_files, paths
from proxy_workbench.base.branding import PROJECT_URL
from proxy_workbench.base.held import patiently
from . import update_preflight as check


LOCAL = 'update-group'
_RESTRICTED = 'update-rollout.json'
_LOCK = threading.Lock()
_last_stop = object()
_LIMIT = 32
_UNSAVED = {}  # A full disk must not let another updater install a known withdrawal.
_UNSAVED_MADE = {}  # Same for the highest spare_note.made timestamp seen.
WINDOW = 48 * 3600
_MARKER = re.compile(r'<!-- pwb-rollout-v1 (v[0-9.]{5,29}) (stop|[1-9]|10) -->')


def _stable(release):
    tag = release.get('tag_name') if isinstance(release, dict) else None
    return (isinstance(tag, str) and tag.startswith('v') and check.VERSION.fullmatch(tag[1:])
            and release.get('draft') is False and release.get('prerelease') is False
            and release.get('html_url') == f'{PROJECT_URL}/releases/tag/{tag}')


def policy(release):
    """Only the first line of this project's stable release may restrict its availability."""
    if not _stable(release) or not isinstance(body := release.get('body'), str):
        return None
    match = _MARKER.fullmatch(body.partition('\n')[0].rstrip('\r'))
    if (not match or (match[2] != 'stop' and body.count('<!-- pwb-rollout-v1 ') != 1)
            or release['tag_name'] != match[1]):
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


def _read_state(data):
    """The original string means staged or redirected. It is not proof of a stop."""
    try:
        path = local_files.local_path(Path(data) / _RESTRICTED)
        _, record = patiently(lambda: check._read_pointer(path))
        if isinstance(record, str) and check.VERSION.fullmatch(record):
            return record, [], 0
        if isinstance(record, dict) and set(record) - {'spare_made'} == {'restricted', 'stopped'}:
            restricted, stops = record['restricted'], record['stopped']
            made = record.get('spare_made', 0)
            if (isinstance(restricted, str) and (not restricted or check.VERSION.fullmatch(restricted))
                    and isinstance(stops, list) and len(stops) <= _LIMIT
                    and all(isinstance(v, str) and check.VERSION.fullmatch(v) for v in stops)
                    and len(set(stops)) == len(stops)
                    and type(made) is int and 0 <= made <= (1 << 40)):
                return restricted, stops, made
    except (OSError, ValueError, check.Refusal):
        pass
    return '', [], 0


def _saved(data):
    """The original string means staged or redirected. It is not proof of a stop."""
    return _read_state(data)[:2]


def spare_made(data):
    """Highest `made` timestamp accepted from a signed spare note (monotonically non-decreasing)."""
    if data is None:
        return 0
    data = Path(data)
    with _LOCK:
        saved = _read_state(data)[2]
        return max(saved, _UNSAVED_MADE.get(data, 0))


def observe_spare_made(data, made):
    """Persist a higher `made` timestamp from a verified spare note so older notes cannot be replayed."""
    if data is None or type(made) is not int or not 0 < made <= (1 << 40):
        return
    data = Path(data)
    from proxy_workbench.desktop import host as desktop

    with _LOCK:
        previous, stops, saved_made = _read_state(data)
        stops = _with_unsaved(data, stops)
        target = max(saved_made, _UNSAVED_MADE.get(data, 0), made)
        if target <= saved_made and data not in _UNSAVED and data not in _UNSAVED_MADE:
            return
        record = dict(restricted=previous, stopped=stops, spare_made=target)
        try:
            desktop._write_json(local_files.local_path(data / _RESTRICTED), record)
        except (OSError, ValueError):
            if data not in _UNSAVED_MADE and len(_UNSAVED_MADE) >= _LIMIT:
                _UNSAVED_MADE.pop(next(iter(_UNSAVED_MADE)))
            _UNSAVED_MADE[data] = target
        else:
            _UNSAVED.pop(data, None)
            _UNSAVED_MADE.pop(data, None)


def _with_unsaved(data, stops):
    pending = _UNSAVED.get(Path(data), ())
    return ([v for v in stops if v not in pending] + list(pending))[-_LIMIT:]


def known_stops(data):
    if data is None:
        return ()
    data = Path(data)
    with _LOCK:
        return tuple(_with_unsaved(data, _saved(data)[1]))


def stopped(data, version):
    return bool(version and version in known_stops(data))


def stop_snapshot(data):
    """A repeated stop also invalidates requests already in flight."""
    return _last_stop, known_stops(data)


def _remember(data, *, restricted=None, version=None, stop=False, snapshot=None):
    global _last_stop
    data = Path(data)
    from proxy_workbench.desktop import host as desktop

    # The catalog and the updater can both receive metadata in the same process.
    with _LOCK:
        if stop:
            _last_stop = object()
        elif version is not None and snapshot is not _last_stop:
            return
        previous, stops, saved_made = _read_state(data)
        stops = _with_unsaved(data, stops)
        saved_made = max(saved_made, _UNSAVED_MADE.get(data, 0))
        if version is not None:
            if stop == (version in stops) and data not in _UNSAVED:
                return
            restricted = previous
            if stop and version not in stops:
                stops = (stops + [version])[-_LIMIT:]
            elif not stop:
                stops = [v for v in stops if v != version]
        elif previous == restricted:
            return
        if saved_made:
            record = dict(restricted=restricted, stopped=stops, spare_made=saved_made)
        else:
            record = dict(restricted=restricted, stopped=stops) if stops else restricted
        try:
            desktop._write_json(local_files.local_path(data / _RESTRICTED), record)
        except (OSError, ValueError):
            if stop:
                if data not in _UNSAVED and len(_UNSAVED) >= _LIMIT:
                    _UNSAVED.pop(next(iter(_UNSAVED)))
                pending = _UNSAVED.get(data, [])
                _UNSAVED[data] = ([v for v in pending if v != version] + [version])[-_LIMIT:]
        else:
            _UNSAVED.pop(data, None)
            _UNSAVED_MADE.pop(data, None)


def withdraw(data, versions):
    """Remember what a signed note of a spare place takes back, also for a place that has stayed behind."""
    if data is not None:
        data = Path(data)
        for version in versions:
            if not stopped(data, version):
                _remember(data, version=version, stop=True)


def unrestricted(release):
    return (_stable(release) and isinstance(body := release.get('body'), str)
            and '<!-- pwb-rollout-v1 ' not in body)


def observe(data, release, *, prior=()):
    """Share a withdrawal only from an already authorized metadata request, never from a redirect."""
    if data is not None:
        data = Path(data)
    rule = policy(release)
    if data is not None and rule and not rule[1]:
        _remember(data, version=rule[0], stop=True)
    elif data is not None and prior and (rule or unrestricted(release)):
        # A late reply cannot lift a stop learned while this request was in flight.
        version = release['tag_name'][1:]
        if version in prior[1]:
            _remember(data, version=version, snapshot=prior[0])
    return rule


def require_available(data, version, *, release=None, prior=()):
    if data is not None:
        data = Path(data)
    rule = observe(data, release, prior=prior) if release is not None else None
    if (rule and not rule[1]) or stopped(data, version):
        raise check.Refusal('catalog_unpublished')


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
                _remember(self.data, restricted=version)

        def _from_page(self, client):
            version = super()._from_page(client)
            if version == self.restricted:
                raise updates.Problem('not_ready')
            self.redirected = True
            return version

        def latest(self, proxy=None):
            self.rule = None
            # A spare place does not know the rollout. What an earlier answer said about it does not count here.
            self.redirected = self.unrestricted = False
            version, notes = super().latest(proxy)
            self.route = proxy
            if self.rule or self.redirected:
                self.remember(self.rule[0] if self.rule else version)
            elif self.restricted == version and self.unrestricted:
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
            rule = observe(self.data, release)
            if not rule and not unrestricted(release):
                raise updates.Problem('bad_release')
            return (allowed(rule, version, data=self.data, manual=manual, clock=self.clock)
                    and not stopped(self.data, version))

    class PackagedUpdate(updates.SelfUpdate):
        _manual = False
        _approved = None

        def __init__(self, *args, source=None, **kwargs):
            super().__init__(*args, source=source if source is not None else Published(), **kwargs)
            if source is None:
                self.source.clock = self.clock
                self.source.restricted = _saved(self.data)[0]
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

        def _for_all(self, version):
            # The project signs a note of the spare places or a file for a USB stick only when the first group is over, see
            # `decide` in packaging/spare_places.py. Such a version must not wait for a GitHub that does not open here.
            if isinstance(self.source, Published) and self.source.restricted == version:
                self.source.remember('')

        def _save(self, **changes):
            # Keep the restriction with the download even if the separate cache could not be written.
            if changes.get('ready') and isinstance(self.source, Published):
                ready = changes['ready'] = changes['ready'].copy()
                if any(note.version == ready['version'] for note in self.source._notes.values()):
                    self._for_all(ready['version'])
                if self.source.restricted == ready['version']:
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
            # Another lookup can change the source before its result replaces the prepared file.
            return bool(ready and isinstance(self.source, Published)
                        and (ready.get('rollout') is True or self.source.restricted == ready['version']))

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
                if self._closed or self._busy or not ready or stopped(self.data, ready['version']):
                    return
                self._busy = 'looking'
            try:
                if self._restricted(ready) and not self._confirm(ready, manual=True):
                    return
                if ready.get('by_hand'):
                    # Handing a file to the OS skips the normal installer's checksum check.
                    target_file = self.folder / ready['file']
                    try:
                        if updates.release.file_digest(target_file) != ready['digest']:
                            raise check.Refusal('wrong_checksum')
                    except (OSError, ValueError, check.Refusal, updates.Problem):
                        with suppress(OSError):
                            target_file.unlink(missing_ok=True)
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

        def _came_up(self, child, *, abort=None):
            # Popen failed. No process can report a successful start.
            return child is not None and super()._came_up(child, abort=abort)

    return PackagedUpdate


def launch(route, args):
    """Use the rollout-aware updater in frozen GUI builds, including the Linux AppImage."""
    from proxy_workbench.desktop.updates import self_update

    # The host imports its updater at launch. Scope the build's choice to this invocation.
    original = self_update.SelfUpdate

    try:
        self_update.SelfUpdate = _packaged(self_update)
        return route(args)
    finally:
        self_update.SelfUpdate = original
