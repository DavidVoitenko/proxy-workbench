"""Opt-in notices for stable releases. No installer or artifact transport."""
from __future__ import annotations

import json
from pathlib import Path
import re
import threading
import time

from .. import artifacts, profile
from proxy_workbench.base.branding import PRODUCT_ID, PRODUCT_VERSION, PROJECT_URL
from proxy_workbench.base.held import patiently


LATEST_URL = 'https://api.github.com/repos/DavidVoitenko/proxy-workbench/releases/latest'
STATE_NAME = 'version-notice.json'
DAY = 24 * 60 * 60
MAX_RESPONSE = 512 * 1024
MAX_NOTES = 8192
# The release workflow checks that the tag is exactly v + PRODUCT_VERSION.
_VERSION = re.compile(r'(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}')
_CONTROLS = re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff]')


def _notes(body):
    if not isinstance(body, str):
        return ''
    text = _CONTROLS.sub('', body.replace('\r\n', '\n').replace('\r', '\n')).strip()
    return text if len(text) <= MAX_NOTES else text[:MAX_NOTES - 1] + '…'


def _latest_release(transport, *, tag=None, proxy=None):
    """Read only the fixed GitHub metadata resource, never URLs from its body."""
    if tag is not None and tag not in ('v3.1.0', 'v3.2.0'):
        raise ValueError('unknown release snapshot')
    import httpx
    url = LATEST_URL if tag is None else LATEST_URL.removesuffix('latest') + 'tags/' + tag
    headers = {'User-Agent': PRODUCT_ID, 'Accept': 'application/json', 'Accept-Encoding': 'identity'}
    deadline = time.monotonic() + 12
    with httpx.Client(transport=transport, headers=headers, trust_env=False, proxy=proxy,
                      timeout=5.0, follow_redirects=False) as client:
        with client.stream('GET', url) as response:
            if response.status_code != 200 or response.headers.get('content-encoding', 'identity') != 'identity':
                raise ValueError('release unavailable')
            if int(response.headers.get('content-length', 0)) > MAX_RESPONSE:
                raise ValueError('release too large')
            raw = bytearray()
            for chunk in response.iter_bytes():
                if len(raw) + len(chunk) > MAX_RESPONSE or time.monotonic() > deadline:
                    raise ValueError('release limit exceeded')
                raw.extend(chunk)
    try:
        release = json.loads(raw.decode('utf-8'), object_pairs_hook=artifacts._update_fields)
    except artifacts.UpdateError:
        raise ValueError('duplicate release field') from None
    if (not isinstance(release, dict) or release.get('draft') is not False
            or release.get('prerelease') is not False):
        raise ValueError('expected a published stable release')
    tag = release.get('tag_name')
    if not isinstance(tag, str) or not tag.startswith('v') or not _VERSION.fullmatch(tag[1:]):
        raise ValueError('unexpected release tag')
    return release


def _latest(transport, *, proxy=None):
    release = _latest_release(transport, proxy=proxy)
    return release, _notes(release.get('body'))


def _load(path):
    empty = dict(schema=1, enabled=False, checked_at=None, version='', notes='', skipped_version='')
    def _read():
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 128 * 1024:
            return None
        return path.read_text(encoding='utf-8')
    try:
        raw = patiently(_read)
        if raw is None:
            return empty
        data = json.loads(raw)
    except (OSError, ValueError, RecursionError):
        return empty
    if (not isinstance(data, dict) or data.keys() != empty.keys()
            or type(data['schema']) is not int or data['schema'] != 1
            or type(data['enabled']) is not bool or not isinstance(data['notes'], str)):
        return empty
    for key in ('version', 'skipped_version'):
        text = data.get(key)
        if not isinstance(text, str) or (text and not _VERSION.fullmatch(text)):
            return empty
    checked = data.get('checked_at')
    if checked is not None and (type(checked) is not int or not 0 <= checked < 10**12):
        return empty
    return dict(schema=1, enabled=data['enabled'], checked_at=checked, version=data['version'],
                notes=_notes(data.get('notes')), skipped_version=data['skipped_version'])


class VersionNotice:
    """One local GUI instance owns the cache and at most one scheduled worker."""

    def __init__(self, data, *, transport=None, clock=time.time, current_version=PRODUCT_VERSION,
                 state_name=STATE_NAME, load_state=_load):
        self._path = Path(data) / state_name
        self._state = load_state(self._path)
        self._clock = clock
        self._transport = transport
        self._port = None
        self._current = current_version
        self._condition = threading.Condition()
        self._started = self._closed = self._checking = False
        self._worker = None
        self._generation = 0

    def _remaining(self):
        checked = self._state['checked_at']
        age = self._clock() - checked if checked is not None else -1
        return DAY - age if 0 <= age < DAY else 0

    def status(self):
        """Read the local snapshot. This never initiates a request."""
        with self._condition:
            state = self._state
            version = state['version']
            if version:
                from proxy_workbench.delivery import rollout
                if rollout.stopped(self._path.parent, version):
                    version = self._current
            skipped = state['skipped_version']
            available = bool(version and self._remaining()
                             and artifacts.compare_versions(version, self._current) > 0
                             and (not skipped or artifacts.compare_versions(version, skipped) > 0))
            return dict(enabled=state['enabled'], current_version=self._current,
                        checked_at=state['checked_at'], checking=self._checking,
                        available=available, skipped_version=skipped, version=version,
                        notes=state['notes'] if available else '',
                        url=f'{PROJECT_URL}/releases/tag/v{version}' if available else '',
                        error='unavailable' if state['checked_at'] is not None and not version else '')

    def start(self):
        with self._condition:
            if not self._closed:
                self._started = True
                self._schedule()

    def _schedule(self):
        if self._started and self._state['enabled'] and self._worker is None:
            self._worker = threading.Thread(target=self._loop, name='release-notice', daemon=True)
            self._worker.start()
        self._condition.notify_all()

    def _loop(self):
        while True:
            with self._condition:
                if self._closed or not self._state['enabled']:
                    self._worker = None
                    return
                remaining = self._remaining()
                if remaining or self._checking:
                    # Re-evaluate the wall clock after sleep or clock changes.
                    self._condition.wait(timeout=min(remaining or 60, 60))
                    continue
                self._checking = True
                generation = self._generation
            self._fetch(generation)

    def close(self):
        with self._condition:
            self._closed = True
            self._condition.notify_all()
            worker = self._worker
        if worker:
            worker.join(timeout=0.25)

    def _fetch(self, generation):
        import httpx
        from proxy_workbench.delivery import rollout
        from .self_release import Problem

        prior = rollout.stop_snapshot(self._path.parent)
        try:
            port = self._port() if self._port else None
            release, notes = _latest(self._transport, proxy=f'http://127.0.0.1:{port}' if port else None)
        except (Problem, httpx.HTTPError, OSError, ValueError, RecursionError):
            release, notes = None, ''
        with self._condition:
            self._checking = False
            self._condition.notify_all()
            if not self._closed and generation == self._generation:
                version = release['tag_name'][1:] if release else ''
                if release:
                    rule = rollout.observe(self._path.parent, release, prior=prior)
                    if (rule and not rule[1]) or rollout.stopped(self._path.parent, version):
                        version, notes = self._current, ''
                # A failed check also consumes the daily slot. Keep it in memory
                # even if the data directory became read-only during the request.
                self._state.update(version=version, notes=notes, checked_at=int(self._clock()))
                try:
                    profile._write_json(self._path, self._state)
                except OSError:
                    pass
            return self.status()

    def action(self, payload):
        """Handle a session-protected local POST. A refresh never grants consent."""
        if not isinstance(payload, dict):
            raise ValueError('invalid version notice action')
        with self._condition:
            if self._closed:
                raise ValueError('version notices are closed')
            if payload == {'action': 'refresh'}:
                if self._checking:
                    return self.status()
                self._checking = True
                generation = self._generation
            else:
                return self._change_settings(payload)
        return self._fetch(generation)

    def _change_settings(self, payload):
        if (set(payload) == {'action', 'enabled'} and payload['action'] == 'configure'
                and type(payload['enabled']) is bool):
            state = dict(self._state, enabled=payload['enabled'])
            if not state['enabled']:
                state.update(checked_at=None, version='', notes='')
                # Stop immediately even if the preference cannot be persisted.
                self._generation += 1
                self._state = state
                self._condition.notify_all()
        elif (set(payload) == {'action', 'version'} and payload['action'] == 'skip'
              and self.status()['available'] and payload['version'] == self._state['version']):
            state = dict(self._state, skipped_version=payload['version'])
        else:
            raise ValueError('invalid version notice action')
        try:
            profile._write_json(self._path, state)
        except OSError:
            raise ValueError('cannot save version notice preferences') from None
        self._state = state
        self._schedule()
        return self.status()
