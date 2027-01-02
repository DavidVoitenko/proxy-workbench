"""Actions of the lasting helper: "Do not ask any more" for the whole computer, and its visible opposite.

Nothing is installed without a yes on the page and a second one in the window of the system. The offer appears only
for somebody who has used the whole-computer mode. Whoever does not take it is asked at every connection as before.
"""
from __future__ import annotations

from functools import lru_cache
import sys

from ..connection import elevated_helper
from ..nodes.model import UnblockError
from .jobs import action, blocking, job
from .tools import agreed

#: Why a start of the whole computer with nobody in front of it has failed. Then the browser alone is protected, as without
#: a helper.
FAILED = frozenset('''binary_mismatch device_busy device_failed device_folder_unavailable device_lost device_unavailable helper_silent
kill_switch_unavailable other_vpn tun_failed'''.split())


@lru_cache(1)
def _problem():
    """Why it cannot be offered on this computer. The answer does not change while the application runs."""
    return elevated_helper.problem()


def view(service):
    """What the page shows. Asks nobody and starts nothing."""
    if service.extra.get('gateway') or service.application is None:
        return dict(state='absent', works=False, used=False, offered=False, problem='helper_not_needed', system=sys.platform)
    found, problem, known = elevated_helper.state(), _problem(), service.private.get('whole_used') is True
    return dict(found, used=known, offered=known and found['state'] == 'absent' and problem is None, problem=problem,
                system=sys.platform)


def used(service, settings):
    """The whole computer has gone through the VPN once, so the person knows the question and may be offered an end to it."""
    if settings.get('device') and service.private.get('whole_used') is not True:
        service.private.set(whole_used=True)


def comes_back(service):
    """Whether the whole computer can be connected with nobody in front of it. The helper is started once to be sure."""
    if service.extra.get('gateway'):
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
    return view(service)


@job('stay.forget', key='stay')
async def stay_forget(service, job):
    """Take the permission away. Afterwards every connection of the whole computer asks as before."""
    await blocking(elevated_helper.forget, job.stopped)
    return view(service)


__all__ = ['comes_back', 'used', 'view']
