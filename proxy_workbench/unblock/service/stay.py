"""Actions of the lasting helper: "Do not ask any more" for the whole computer, and its visible opposite.

Nothing is installed without a yes on the page and a second one in the window of the system. The offer appears only
for somebody who has used the whole-computer mode. Whoever does not take it is asked at every connection as before.
"""
from __future__ import annotations

from contextlib import suppress
from functools import lru_cache
import sys
import threading
import time

from ..connection import elevated, elevated_helper
from ..nodes.model import UnblockError
from .jobs import action, blocking, job
from .tools import agreed

#: Why a start of the whole computer with nobody in front of it has failed. Then the browser alone is protected, as without
#: a helper.
FAILED = frozenset('''binary_mismatch controller_unavailable core_start_failed device_busy device_failed device_folder_unavailable
device_lost device_unavailable helper_silent kill_switch_unavailable listener_unverified local_helper_needs_bypass other_vpn
tun_failed'''.split())


#: Seconds between two attempts to speak to a helper that the page shows and that has not answered.
AGAIN = 60.0
_asking, _asked = threading.Lock(), [float('-inf')]


def _away(service):
    """Whether nobody here could allow a helper: a command of the terminal, or the container of the home gateway."""
    return bool(service.extra.get('gateway')) or service.application is None


@lru_cache(1)
def _problem():
    """Why it cannot be offered on this computer. The answer does not change while the application runs."""
    return elevated_helper.problem()


def _speak():
    """Find out beside the page whether the helper answers. Until then nobody calls it ready."""
    if time.monotonic() - _asked[0] < AGAIN or not _asking.acquire(blocking=False):
        return

    def ask():
        try:
            elevated_helper.answers()
        finally:
            _asked[0] = time.monotonic()
            _asking.release()
    threading.Thread(target=ask, name='unblock-helper-look', daemon=True).start()


def view(service):
    """What the page shows. Asks nobody, and installs nothing."""
    if _away(service):
        return dict(state='absent', works=False, used=False, offered=False, problem='helper_not_needed', system=sys.platform)
    found, problem, known = elevated_helper.state(), _problem(), service.private.get('whole_used') is True
    if found['state'] == 'absent' and renews(service):
        found = dict(state='old', works=False)
    elif found['state'] in ('unsure', 'silent'):
        _speak()
        found = dict(state=found['state'], works=False)
    return dict(found, used=known, offered=known and found['state'] == 'absent' and problem is None, problem=problem,
                system=sys.platform)


def used(service, settings):
    """The whole computer has gone through the VPN once, so the person knows the question and may be offered an end to it."""
    if settings.get('device') and service.private.get('whole_used') is not True:
        with suppress(UnblockError):            # A full disk must not keep anybody from connecting.
            service.private.set(whole_used=True)
    if renews(service) and elevated_helper.state()['state'] == 'ready':
        forgotten(service)


def renews(service):
    """Whether the helper that the person has allowed was sent away because of a fault. One question brings it back."""
    return service.private.get('stay_renew') is True


def forgotten(service):
    """The permission is there again, or the person does not want it any more."""
    service.private.forget('stay_renew')


async def retire(service):
    """At the start of the application: a helper with a fault that this version knows about goes at once, without a question.
    Waiting for the next connection would leave it to every other program of this account until then."""
    if not _away(service) and await blocking(elevated_helper.outdated):
        with suppress(UnblockError):
            await blocking(lambda: service.private.set(stay_renew=True))
        await blocking(elevated_helper.retire)


def with_search(service, reply):
    """The reply to `start` with the search that it has begun, if the settings need one. It does not name it itself."""
    found = next((row['id'] for row in service.jobs.rows() if row['action'] == 'auto.start' and row['state'] == 'running'), None)
    return dict(reply, job=found) if reply.get('ok') and 'job' not in reply and found else reply


def card_failed(service, reply):
    """Whether no server carries anything, and it was the card and not the servers. A search ends with "nothing worked" then,
    or with the way without a server, because all others have failed. Only its steps tell why."""
    connection = service.connection
    codes = {reply.get('code'), connection.code, connection.reason}
    if 'job' in reply:
        codes |= {row['code'] for row in service.auto.steps if row['state'] == 'failed'}
    return (connection.session is None or connection.holding or bool(connection.settings.get('without_server'))) and bool(
        codes & FAILED)


def comes_back(service):
    """Whether the whole computer can be connected with nobody in front of it. The helper is started once to be sure.

    Tor runs on this computer. Where the system does not say which program has opened a connection, its own ones would come
    back into the card, see `Connection._fits`. Such a search would be in vain for as long as it goes on.
    """
    if service.extra.get('gateway') or service.options()['shield'] == 'tor' and not elevated.sees_programs():
        return False
    found = elevated_helper.state()
    return found['works'] and elevated_helper.answers()


@action('stay.look')
def stay_look(service):
    return view(service)


@job('stay.allow', key='stay', agree=(bool, False))
async def stay_allow(service, job, agree):
    """Install or renew the helper. The system asks its own question after ours."""
    agreed(agree, 'confirm_required')
    if elevated_helper.state()['state'] == 'other':
        raise UnblockError('helper_other')
    await blocking(elevated_helper.allow, job.stopped)
    forgotten(service)
    return view(service)


@job('stay.forget', key='stay')
async def stay_forget(service, job):
    """Take the permission away. Afterwards every connection of the whole computer asks as before."""
    await blocking(elevated_helper.forget, job.stopped)
    forgotten(service)
    return view(service)


__all__ = ['card_failed', 'comes_back', 'forgotten', 'renews', 'retire', 'used', 'view', 'with_search']
