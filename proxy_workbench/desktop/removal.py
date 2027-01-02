"""Delete what the application has stored on this computer, and nothing else.

Two rules protect other people's files. A folder goes as a whole only when the application itself has chosen it:
the per-user folders and those of a portable copy. In a folder that a person has named, only the known names of
this application go, and the rest is listed as left. And nothing counts as deleted until a second look does not
find it.

The page cannot see the last step, because the program that serves it has to end first. `finish` therefore runs
after everything else has stopped, and then answers one question of that page on the same port: what is left.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time

from . import profile as desktop_profile
from .tray import TRAY_HELPER_NAME
from proxy_workbench.base import maintenance
from proxy_workbench.base.held import remove_tree


#: Files and folders of the application directly inside a data folder.
_NAMES = frozenset((*maintenance.RUNTIME_FILES, *maintenance.RUNTIME_DIRS, *'''
.exit-pauses .owner-fetch asset-mirrors.json asset-publisher.pub backups cache corporate-pac denylist.txt diagnostics
dns-lab dns-region region-presets schedule-runtime.lock signed-assets signed-bundles.json signed-core
signed-filter.json source-catalog.json source-catalog-state.json sources.json update-mirrors.json update-state.json
unblock vpn-core private-imports logs mcp-browser.blocked api-gateway-config.json version-notice.json
pool-alerts.json renewal-panel.json rotation-budget.json rotation-links.json grants.sqlite3 device_usage.sqlite3
history-cold.sqlite3 partition-manifest.json group-metrics-history.jsonl gateway-password.json export-templates.json
personal-ca-approval.json dbip-country-lite.csv.gz dbip-asn-lite.csv.gz proxy-workbench-portable.json
self-update.json update-publisher.pub region-publisher.pub signed-gallery .signed-country ip2proxy-px10.sha256
history-archive group-plan-backups group-ports.json invite-guides pace.bin pace.json vpn-grants vpn-peers vpn-policy vpn-reach
vpn-device-usage ssh-profiles.json mcp-robots.json mcp-robots.blocked
outage-pause.json trusted-networks.json network-snapshot.json pool-alerts.lock tailnet-exit.json migration-receipt.json
orphan-weekly-v1.json orphan-weekly.lock .android-usb.once .pwb-node project-sign.json vault-state.json fallback-sources.json
offline-pack update-group update-rollout.json update-handover.json page-check.lock run-inputs
'''.split()))
_FAMILIES = re.compile(r'\.?(?:gui|desktop|personal|proxies\.sqlite3|grants\.sqlite3|device_usage\.sqlite3)(?:[-.].*)?|'
                       r'\.pwb-.*|.*\.vault|'
                       r'export-(?:events|inbox)\.(?:lock|sqlite3(?:-wal|-shm|-journal)?)|'
                       r'(?:export-(?:archive|receiver|local-repo)|pac)-[0-9a-f]{12,64}\.json|'
                       r'(?:ipv6-site|ssh-batch|ssh-host)-[a-z][a-z0-9_-]{0,31}\.json|ipv6-site\.latest\.json')
#: Any one of these shows that a folder has been the data folder of this application.
_MARKS = ('unblock', 'proxies.sqlite3', 'desktop-preferences.json', 'desktop-journal.jsonl', 'gui-instance.lock',
          'gui-settings.json', 'vpn-core')
_BUNDLE = 'org.proxyworkbench.app'
WAIT = 75.0                         # seconds for the page to ask what is left


@dataclass(frozen=True)
class Place:
    path: Path
    whole: bool                     # the application made this folder for itself

    def items(self):
        """What goes from here: the folder itself or the known names in it."""
        if self.path.is_symlink() or not self.path.exists():
            return []
        if self.whole or not self.path.is_dir():
            return [self.path]
        found = [item for item in self.path.iterdir() if item.name in _NAMES or _FAMILIES.fullmatch(item.name)]
        copies = self.path / 'backups'          # A word that people use too: there only our own copies go.
        if copies in found and copies.is_dir() and not copies.is_symlink():
            inside = list(copies.iterdir())
            ours = [item for item in inside if item.name.startswith('proxies.sqlite3')]
            if len(ours) < len(inside):
                found = [item for item in found if item != copies] + ours
        return sorted(found)

    def strange(self):
        """What stays in a folder that somebody else has chosen."""
        if self.whole or not self.path.is_dir() or self.path.is_symlink():
            return []
        mine = set(self.items())
        return sorted(item for item in self.path.iterdir() if item not in mine)


def _safe(path, home):
    """Never a disk, a home folder or a folder around it, whatever a setting says."""
    path, home = Path(os.path.abspath(path)), Path(os.path.abspath(home))
    return len(path.parts) > 2 and path != home and path not in home.parents


def layout_of(data=None):
    """The folders of this installation. An explicit data folder that is the usual one counts as the usual one."""
    from . import host as desktop
    layout = desktop.resolve_layout()
    if data is not None and Path(data).resolve() != Path(layout.data).resolve():
        data = Path(data).resolve()
        return desktop_profile.Layout(data, data / 'cache', data / 'logs', 'environment', data, '')
    return layout


def places(layout, *, home=None, environ=None, platform=None, waiting=()):
    """Every place with something of the application. `waiting` names records that are still needed: `dns`, `proxy`."""
    environ, platform = os.environ if environ is None else environ, platform or sys.platform
    # Windows recovery uses Path.home(). A shell can set HOME to a different profile.
    home = Path(home or environ.get('USERPROFILE' if platform == 'win32' else 'HOME') or Path.home())
    usual = {Path(os.path.abspath(path)) for path in desktop_profile._per_user_bases(environ, home, platform)}
    result, seen = [], set()

    def add(path, whole):
        path = Path(os.path.abspath(path))
        if path not in seen and _safe(path, home):
            seen.add(path)
            result.append(Place(path, whole))

    for path in (layout.cache, layout.logs, layout.data):
        whole = layout.portable or Path(os.path.abspath(path)) in usual
        if whole or path == layout.data or layout.data not in path.parents:     # Inside the data they are known names.
            add(path, whole)
    if platform == 'win32' and Path(os.path.abspath(layout.logs)) in usual:
        add(layout.logs.parent, True)           # %APPDATA%\proxy-workbench holds only the logs.
    notes = home / '.proxy-workbench'
    for name, need in (('system-proxy', 'proxy'), ('system-dns', 'dns')):
        if need not in waiting:                 # The only record of how the settings were before.
            add(notes / name, True)
    if not layout.portable:
        add(home / '.proxy-workbench-webshare', True)
    if platform == 'darwin' and not layout.portable:
        library = home / 'Library'
        for path in (library / 'Saved Application State' / f'{_BUNDLE}.savedState', library / 'Caches' / _BUNDLE,
                     library / 'HTTPStorages' / _BUNDLE, library / 'Preferences' / f'{_BUNDLE}.plist',
                     library / 'Preferences' / f'{TRAY_HELPER_NAME}.plist'):     # The place of the icon in the menu bar.
            add(path, True)
    return result


def _size(path):
    if path.is_symlink() or path.is_file():
        with suppress(OSError):
            return path.lstat().st_size
        return 0
    total = 0
    for folder, _, names in os.walk(path):
        for name in names:
            with suppress(OSError):
                total += os.lstat(os.path.join(folder, name)).st_size
    return total


def plan(found):
    """What would go and what would stay, for the question before the deletion."""
    rows = [dict(path=str(item), size=_size(item)) for place in found for item in place.items()]
    return dict(items=rows, size=sum(row['size'] for row in rows),
                strange=[str(item) for place in found for item in place.strange()][:50])


def _marked(folder):
    return any((folder / name).exists() for name in _MARKS)


def recognized(layout):
    """Whether the data folder has ever been one of this application. A wrong `--data` deletes nothing."""
    return _marked(layout.data)


def older(layout):
    """Data folders of early versions. They are only named: another copy of the application may still use them."""
    with suppress(OSError):
        return [str(folder) for folder in desktop_profile.legacy_data_roots(layout) if _marked(folder)]
    return []


def _delete(path):
    for attempt in range(6):
        with suppress(OSError):
            if path.is_dir() and not path.is_symlink():
                remove_tree(path, ignore_errors=attempt < 5)
            else:                               # Also the socket that a crash has left behind.
                path.unlink()
        if not os.path.lexists(path):
            return True
        time.sleep(.2)                          # An antivirus on Windows holds a new file for a moment.
    return False


def wipe(found):
    """Delete the places and return the paths that are still there after a second look."""
    items = [item for place in found for item in place.items()]
    for item in items:
        _delete(item)
    for place in found:                         # An empty folder of somebody's choice, and the one around the notes.
        for folder in (place.path, place.path.parent if place.path.parent.name == '.proxy-workbench' else place.path):
            with suppress(OSError):
                folder.rmdir()
    return [str(item) for item in items if os.path.lexists(item)]


def busy(layout):
    """Whether another process still works in the data folder."""
    for name in ('unblock/service.lock', 'workbench.lock', 'desktop-instance.lock'):
        if not (layout.data / name).exists():
            continue
        try:
            with maintenance.exclusive_lock(layout.data / name):
                pass
        except (maintenance.DataBusy, OSError):
            return True
    return False


# Outside of the folders -------------------------------------------------------

#: What the application may have written into the system itself: a line at the sign-in, a registration for server links. The
#: function `left_over` of each module takes its own thing out and returns the names of what is still there. The first word
#: is the record that it belongs to, see `waiting` in `places`.
OUTSIDE = (('proxy', 'return_proxy'), ('links', 'link_handler'))


def outside(waiting=()):
    """Take these things out as well. One that a waiting record still needs stays with it."""
    left = []
    for record, name in OUTSIDE:
        module = f'{__package__}.{name}'
        if record in waiting or importlib.util.find_spec(module) is None:
            continue
        try:
            left += importlib.import_module(module).left_over()
        except Exception:                       # The others go all the same, and the person hears about this one.
            left.append(record)
    return left


# After the application has ended ----------------------------------------------

@dataclass
class Farewell:
    """The wish to delete everything, given to the desktop host. `finish` fulfils it after the last lock is free."""

    layout: object
    waiting: tuple = ()
    left: list = field(default_factory=list)        # what could not be deleted before: a password, a profile
    address: tuple | None = None                    # where the page waits
    nonce: str = field(default_factory=lambda: secrets.token_urlsafe(24))

    def finish(self, *, home=None, wait=WAIT):
        result = self.erase(home=home)
        if self.address is not None:
            answer_once(self.address, self.nonce, result, wait)
        return result

    def erase(self, *, home=None):
        end = time.monotonic() + 20
        while busy(self.layout) and time.monotonic() < end:
            time.sleep(.2)
        if busy(self.layout):
            return dict(done=False, code='session_busy', left=[str(self.layout.data)], strange=[])
        from proxy_workbench.unblock.connection import elevated_helper
        if elevated_helper.busy() or elevated_helper.state()['state'] not in ('absent', 'other'):
            return dict(done=False, code='helper_left', left=[str(self.layout.data)], strange=[])
        found = places(self.layout, home=home, waiting=self.waiting)
        strange = [str(item) for place in found for item in place.strange()][:50] + older(self.layout)
        left = wipe(found) + outside(self.waiting)
        return dict(done=not left, code=None if not left else 'file_unwritable', left=left, strange=strange)


def answer_once(address, nonce, result, wait=WAIT):
    """Tell the page that is still open what a second look has found. One answer, this computer only, then the end."""
    body, state = json.dumps(result, ensure_ascii=False).encode(), dict(told=False)

    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def do_GET(self):
            right = secrets.compare_digest(self.path.encode(), f'/removed/{nonce}'.encode())
            self.send_response(200 if right else 404)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Length', str(len(body) if right else 2))
            self.end_headers()
            self.wfile.write(body if right else b'{}')
            state['told'] = state['told'] or right

        def log_message(self, *_):
            pass

    end, server = time.monotonic() + wait, None
    while server is None and time.monotonic() < end:
        try:
            server = HTTPServer(address, Handler)
        except OSError:                         # The system may keep the port for a moment.
            time.sleep(.2)
    if server is None:
        return False
    with server:
        server.timeout = .5
        while not state['told'] and time.monotonic() < end:
            with suppress(OSError):
                server.handle_request()
    return state['told']
