"""One ordinary-user Desktop observation at a time. Never run the helper."""
from __future__ import annotations

import os
import re
import secrets
import sys
import threading
import time

from proxy_workbench.desktop import host as desktop
from . import control, status
from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION
from proxy_workbench.desktop.updates.desktop_macos import _app_requirement
from ..exits import VpnError


def _ordinary_user():
    if sys.platform != 'darwin':
        raise VpnError('unsupported_platform')
    if not os.getuid() or os.getuid() != os.geteuid() or os.getgid() != os.getegid():
        raise VpnError('ordinary_user_required')


def _files():
    def stamp(path):
        info = path.lstat()
        return info.st_dev, info.st_ino, info.st_ctime_ns, info.st_size

    # Never open the approval record or the installed profile.
    marker = stamp(control.BASE / 'desktop.approved') if control._paired() else None
    return (stamp(control._BUNDLE / 'Contents' / 'MacOS' / PRODUCT_NAME),
            stamp(control.BASE / 'vpn-helper'), marker)


def _signed():
    # As in the signed updater, the disk report is only a hint. Bind the
    # publisher to our live process as well as both fixed installations.
    if not desktop.frozen() or desktop.macos_bundle() != control._BUNDLE:
        raise VpnError('desktop_signature_unverified')
    files = _files()
    code, report = status._read('/usr/bin/codesign', '--display', '--verbose=4', str(control._BUNDLE))
    teams = re.findall(r'^TeamIdentifier=([^\n]*)$', report, re.M)
    if code != 0 or len(teams) != 1 or not re.fullmatch('[A-Z0-9]{10}', teams[0]):
        raise VpnError('desktop_signature_unverified')
    team = teams[0]
    if status._read('/usr/bin/codesign', '--verify', '--strict', '--verbose=2', '--deep',
                    '-R', _app_requirement(team, PRODUCT_VERSION), str(os.getpid()))[0] != 0:
        raise VpnError('desktop_signature_unverified')
    return files, team, control._desktop(team), control._helper(team)


class Panel:
    """A fresh decision replaces any previous observation on this Desktop."""
    def __init__(self, host):
        self.host = host
        self.lock = threading.Lock()
        self.token = None
        self.reading = False

    def execute(self, payload):
        action = payload.get('action')
        with self.lock:
            if action == 'begin':
                if (set(payload) != {'action', 'confirm', 'mode'} or payload['confirm'] is not True
                        or payload['mode'] not in ('once', 'after_start', 'after_stop')):
                    raise VpnError('invalid_request')
                _ordinary_user()
                self.mode = payload['mode']
                self.token = secrets.token_hex(16)
                self.deadline = time.monotonic() + 30
                self.previous = None
                return dict(token=self.token)
            token = payload.get('token')
            if (action not in ('read', 'cancel') or set(payload) != {'action', 'token'}
                    or type(token) is not str or not re.fullmatch('[a-f0-9]{32}', token)):
                raise VpnError('invalid_request')
            if token != self.token:
                raise VpnError('interrupted')
            if action == 'cancel':
                self.token = self.previous = None
                return dict(cancelled=True)
            if self.reading:
                raise VpnError('busy')
            self.reading = True
        try:
            return self._sample(token)
        except Exception:
            with self.lock:
                if self.token == token:
                    self.token = self.previous = None
            raise
        finally:
            with self.lock:
                self.reading = False

    def _sample(self, token):
        preview = self.host.app.vpn_preview

        def check():
            if token != self.token or self.host._quitting or preview.closed:
                raise VpnError('interrupted')
            if time.monotonic() >= self.deadline:
                raise VpnError('timed_out')

        _ordinary_user()
        check()
        delivery = preview.delivery.state()
        if delivery['sleeping']:
            raise VpnError('interrupted')
        context = status._watch.set(check)
        try:
            signed = _signed()
            evidence = {}
            _, report = status._snapshot(evidence=evidence)
            if _files() != signed[0]:
                raise VpnError('changed_file')
        except PermissionError:
            raise VpnError('access_denied') from None
        except FileNotFoundError:
            raise VpnError('missing_installation') from None
        finally:
            status._watch.reset(context)
        with self.lock:
            check()
            if preview.delivery.state() != delivery:
                raise VpnError('interrupted')
            if self.previous and self.previous[0] != signed:
                raise VpnError('changed_file')
            binding = signed, delivery, evidence, report
            stopped = (report['service'] == 'stopped' and
                       all(report[key] in ('other', 'no_route') for key in ('ipv4', 'ipv6')))
            target = report['local_checks_match'] if self.mode == 'after_start' else stopped
            matched = self.mode != 'once' and target and self.previous == binding
            done = (self.mode == 'once' or matched or report['service'] in ('unexpected', 'missing')
                    or report['core'] == 'unexpected')
            if done:
                self.token = self.previous = None
            else:
                self.previous = binding
            return dict(report, desktop_approval_present=signed[0][2] is not None,
                        signatures_verified=True, installed_profile_verified=False,
                        matched_twice=matched, done=done)


def handler(app, payload):
    return app._macos_tun_panel.execute(payload)
