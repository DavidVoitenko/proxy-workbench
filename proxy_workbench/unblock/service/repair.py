"""Reviewed local repairs share the connection's protection and one-use confirmation."""
from __future__ import annotations

from .jobs import blocking, job
from .promise import DIRECT, may_be_open


def _busy(service):
    connection = service.connection
    if (service.restoring or service.coming or service.returning or service.dns_recovery
            or service.marks.get('system_proxy') or service.guard.holds or not service.promise.disconnected
            or not may_be_open(service.promise.options(), DIRECT, False)
            or connection.session is not None or connection.starting or connection.stopping
            or service.auto.active or service.tools):
        return True
    if service.manager is not None:
        status = service.manager.status()
        return status['state'] != 'off' or status.get('code') == 'session_busy'
    return False


@job('repair.inspect', key='repair', wait=True, port=(int, 8899))
async def inspect(service, job, port):
    from proxy_workbench.repair.host import Host
    from proxy_workbench.repair.plan import review

    result, plan = await blocking(review, Host(port=port, stopped=job.stopped), lambda: _busy(service))
    job.answer = dict(**result, confirm=service.confirm.issue('repair', plan) if plan[1] else '')


@job('repair.change', key='repair', wait=True, selected=list, confirm=str, undo=bool, agree=bool)
async def change(service, job, selected, confirm, undo, agree):
    from proxy_workbench.repair.host import Host
    from proxy_workbench.repair.plan import change as apply

    plan = service.confirm.take('repair', confirm)
    await blocking(apply, Host(port=plan[0], stopped=job.stopped), plan, selected, undo=undo, confirmed=agree,
                   busy=lambda: _busy(service))
    return dict(count=len(selected))
