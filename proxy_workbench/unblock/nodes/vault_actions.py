"""Service actions for the opt-in OS-backed key lock (`proxy_workbench.base.vault`)."""
from __future__ import annotations

from contextlib import suppress

from proxy_workbench.base.vault import ProfileVault, VaultError, may_ask
from .model import UnblockError
from ..service.jobs import action
from ..service.tools import agreed


def _reset_store_cache(service):
    service.store._cache = None
    service.store._vault = None
    service._list = (None, ())


def _vault_of(service):
    return ProfileVault(service.data)


@action('vault.status')
def vault_status(service):
    return _vault_of(service).status(probe=True)


@action('vault.enable')
def vault_enable(service):
    pv = _vault_of(service)
    try:
        with may_ask():
            status = pv.enable()
    except VaultError as exc:
        raise UnblockError(exc.code) from None
    _reset_store_cache(service)
    return status


@action('vault.disable')
def vault_disable(service):
    pv = _vault_of(service)
    try:
        with may_ask():
            status = pv.disable()
    except VaultError as exc:
        raise UnblockError(exc.code) from None
    _reset_store_cache(service)
    return status


@action('vault.retry')
def vault_retry(service):
    _reset_store_cache(service)
    pv = _vault_of(service)
    with may_ask():
        status = pv.status(probe=True)
    if status['state'] == 'ok':
        service.store._vault = pv               # It has the key now, also when the person has allowed it only this once.
        with suppress(UnblockError):
            service.store.nodes(enabled=None)
    return status


@action('vault.reset', agree=(bool, False))
def vault_reset(service, agree):
    agreed(agree, 'confirm_required')
    pv = _vault_of(service)
    try:
        with may_ask():
            result = pv.reset()
    except VaultError as exc:
        raise UnblockError(exc.code) from None
    _reset_store_cache(service)
    return result


__all__ = ['vault_disable', 'vault_enable', 'vault_reset', 'vault_retry', 'vault_status']
