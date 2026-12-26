"""Optional rollout in the existing HTTPS response from GitHub releases/latest."""
from __future__ import annotations

from datetime import datetime
import json
import re
import secrets
import time

from proxy_workbench.base import local_files, paths
from proxy_workbench.base.branding import PROJECT_URL
from . import update_preflight as check


LOCAL = 'update-group'
WINDOW = 48 * 3600
_MARKER = re.compile(r'<!-- pwb-rollout-v1 (v[0-9.]{5,29}) (stop|[1-9]|10) -->')


def policy(release):
    """Only the first line of this project's stable release may restrict its availability."""
    if not isinstance(release, dict) or not isinstance(body := release.get('body'), str):
        return None
    match = _MARKER.fullmatch(body.partition('\n')[0].rstrip('\r'))
    if (not match or body.count('<!-- pwb-rollout-v1 ') != 1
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
    if manual or clock() >= start + WINDOW:
        return True
    try:
        return _group(data) < share
    except (OSError, NotImplementedError, ValueError, check.Refusal):
        # A read-only profile can still check by hand or wait for general availability.
        return False


def _packaged(updates):
    """Keep the host's scheduler, proxy choice, checksum checks and installation transaction."""

    class Published(updates.release.Release):
        manual = False

        def _text(self, client, url, limit):
            raw = super()._text(client, url, limit)
            if url == self._api:
                self.rule = read(raw)
            return raw

        def latest(self, proxy=None):
            self.rule = None
            version, notes = super().latest(proxy)
            if not allowed(self.rule, version, data=self.data, manual=self.manual, clock=self.clock):
                # The ordinary withdrawal path also drops a previously prepared installer.
                return self.current, ''
            if self.rule and self.rule[0] == version:
                notes = notes.partition('\n')[2].lstrip()
            return version, notes

    class PackagedUpdate(updates.SelfUpdate):
        _manual = False

        def __init__(self, *args, source=None, **kwargs):
            super().__init__(*args, source=source if source is not None else Published(), **kwargs)
            if source is None:
                self.source.data, self.source.clock, self.source.current = self.data, self.clock, self.current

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

        def _came_up(self, child):
            # Popen failed. No process can report a successful start.
            return child is not None and super()._came_up(child)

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
