"""The application with an imitated VPN server, for a look at its menu on a real system.

    python -m tests.support.desk_app --data FOLDER --platform-tray --background

The desktop host, its control channel, the service, its rules and its texts are the real ones. Only the session is the one of
`test_unblock_service`: no core starts, nothing is connected and no setting of the system changes. Three servers answer, one in
each of three countries. What the system would show as a notice is written into FOLDER/notices.txt.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import time
from unittest import mock

SERVERS = {'Germany': 'DE', 'Netherlands': 'NL', 'Japan': 'JP'}


def imitate(data):
    from proxy_workbench.unblock.connection import controller
    from proxy_workbench.unblock.service import (
        auto as service_auto, exit as service_exit, guard as service_guard, service, truth as service_truth)
    from tests.unblock.service.test_unblock_service import Session, link

    Session.alive = set(SERVERS)

    def session(self, settings):
        found = Session(settings['kill_switch'], self._session_event)
        found.waits = lambda: self.auto.waits
        return found

    async def nothing(*args, **more):
        return None

    async def own(exits):
        return service_auto.Address('192.0.2.50')

    def proved(exits, ways, *more):
        for way in ways:
            exits.keep(way, service_auto.Address(f'198.51.100.{1 + len(way[-1].name)}'))

    def notice(kind, language=None):
        with (Path(data) / 'notices.txt').open('a', encoding='utf-8') as out:
            out.write(kind + '\n')
    for owner, name, value in (
            (service.Service, 'session', session), (service.Service, 'tor_available', lambda self: False),
            (service.Service, 'core', lambda self: dict(installed=True, version='v1', download_bytes=0, platform=None, archive=None)),
            (service_exit.Exits, '_apart', proved), (service_exit.Exits, 'own', own),
            (service_exit.Exits, '_beside', lambda exits, session, ways: proved(exits, ways)),
            (service_auto, 'exit_address', nothing), (service_guard, 'FIRST', 1e6), (service_truth, 'clock_wrong', nothing),
            (controller, 'check', lambda data, nodes, **more: [controller.Result(node, 20) for node in nodes]),
            (service_truth, 'datagrams', lambda *args, **more: None), (service_truth, '_other_vpn', lambda: False),
            (service_truth, '_notice', notice)):
        mock.patch.object(owner, name, value).start()
    found = service.Service(data)
    if not found.entries():
        found.store.add_text('\n'.join(link(name, 443 + number) for number, name in enumerate(SERVERS)))
        idents = {row['name']: row['id'] for _, row in found.entries()}
        found.private.set(seen={idents[name]: code for name, code in SERVERS.items()},
                          options=dict(system_proxy=False, device=False, kill_switch=False))
    found.close()
    skew = float(os.environ.get('PWB_PAUSE_SKEW', 0))
    if skew:                                    # A restart some time later, without waiting for it.
        from proxy_workbench.unblock.service.controls import pause
        init = pause.Pause.__init__
        mock.patch.object(pause.Pause, '__init__', lambda self, owner: init(self, owner, wall=lambda: time.time() + skew)).start()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    imitate(argv[argv.index('--data') + 1])
    from proxy_workbench.desktop import host
    return host.main(argv)


if __name__ == '__main__':
    raise SystemExit(main())
