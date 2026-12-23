"""Review both owner plans and prepare verified local caches without installing anything."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext, suppress
from dataclasses import asdict
import os
from pathlib import Path
from threading import Event
from types import SimpleNamespace

from . import releases as catalog, bundles, core
from . import panel
from proxy_workbench.desktop import host as desktop
from .. import update_preflight as check
from .. import update_preflight_mirrors as installers
from proxy_workbench.vpn import distribution as dist
from .geoip import _stamp
from ..pipx_update import _json, _require, _sha
from proxy_workbench.vpn.exits import VpnError


def add_parser(commands):
    parser = commands.add_parser('prepare', allow_abbrev=False,
                                 help='review and cache several signed components together')
    parser.add_argument('--data', type=Path, required=True, help='workspace with local mirror plans and publisher keys')
    parser.add_argument('--desktop', action='store_true', help='include the installer for this Mac or Windows host')
    parser.add_argument('--core', action='store_true', help='include the pinned Mihomo archive for this host')
    parser.add_argument('--data-set', action='store_true', help='include source and check bundles and GeoIP')
    parser.add_argument('--with-filter', action='store_true', help='also require the domain filter with --data-set')
    parser.add_argument('--parallel', action='store_true',
                        help='plan and download Desktop alongside --data-set or --core')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--download', action='append', metavar='SHA256',
                      help='allow requests for the exact reviewed plan, resuming interrupted transfers')
    mode.add_argument('--verify-cache', action='store_true', help='verify every selected component offline')


def _plan(args):
    _require(args.desktop or args.core or args.data_set, 'component_required')
    _require(not args.with_filter or args.data_set, 'data_set_required')
    _require(not args.parallel or args.desktop and (args.core or args.data_set), 'parallel_components_required')
    data = dist._local(args.data)
    identity = _stamp(data, folder=True)
    _require(identity, 'data_required')
    plan = {}
    if args.core or args.data_set:
        assets, folder = panel._mirror_source(data)
        _require(folder == identity, 'changed_file')
        plan['assets'] = assets
        if args.data_set:
            plan['data_set'] = list(bundles._KINDS) + ['geoip'] + (['filter'] if args.with_filter else [])
        if args.core:
            pin, _ = core._selection(data)
            plan['core'] = asdict(pin)
    if args.desktop:
        plan['desktop'], _ = installers._desktop_plan(data)
    if args.parallel:
        plan['parallel'] = True
    # The public summary omits local paths. Bind the approval to the
    # actual workspace, Desktop cache and all selected publishers.
    storage = str(installers._desktop_cache()) if args.desktop else None
    digest = _sha(_json(['prepare-signed-caches-v1', str(data), identity, storage, plan]))
    return plan, digest


def _asset_progress(data, plan):
    """Read only the unfinished release matching this exact plan. Do not create a lock or cache."""
    assets = plan['assets']
    cache, key, _ = bundles._locations(data, allow_missing_cache=True)
    root = dist._local(cache / ('.pwb-resume-' + assets['catalog_sha256']))
    if not os.path.lexists(root) or os.path.lexists(cache / f"v{assets['version']}"):
        return None
    original = root.lstat()
    dist._safe(original, directory=True)
    public = catalog._key(cache, key)
    _require(_sha(public) == assets['publisher'], 'publisher_changed')
    catalog._history(cache, public, assets['version'])
    required = list(plan.get('data_set', ()))
    if 'core' in plan:
        required.append('mihomo')
    pins = SimpleNamespace(version=assets['version'], confirm_sha256=assets['catalog_sha256'])
    doc = catalog._manifest(root, public, pins, required)
    saved, _, _, _ = catalog._saved_assets(root, doc, repair='filter' in required)
    _require(os.path.samestat(original, dist._local(root).lstat())
             and catalog._manifest(root, public, pins, required) == doc, 'changed_file')
    return dict(saved=sorted(saved), remaining=sorted(doc['assets'].keys() - set(saved)))


def _desktop(data, plan, *, download, guard):
    guard()
    cache = installers._desktop_cache()
    if download and not os.path.lexists(cache / ('v' + plan['version'])):
        result = installers.desktop_download(data, plan, guard)
        if 'code' in result:
            raise VpnError(result['code'])
    else:
        result = installers._inspect_cache(data)
    _require(all(result[k] == plan[k] for k in ('version', 'key_id', 'artifact', 'catalog_sha256')),
             'desktop_cache_mismatch')
    return result


def _assets(data, plan, kind, *, download, guard):
    guard()
    assets = plan['assets']
    args = SimpleNamespace(data=data, version=assets['version'], confirm_sha256=assets['catalog_sha256'],
                           preview=True, mirror=assets['mirrors'] if download else None, resume=download)
    if kind == 'core':
        args.command = 'update-core'
        args.install_core = None
        result = core.update(args, check=guard)
        _require(result['core'] == plan['core'], 'core_pin_mismatch')
        report = dict(archive=result['core']['archive'], sha256=result['core']['archive_sha256'],
                      install_sha256=result['install_sha256'])
    else:
        args.command = 'update-set'
        args.with_filter = 'filter' in plan['data_set']
        args.recover_set = args.apply_set = None
        result = bundles.update(args, check=guard)
        report = dict(assets={k: result['assets'][k] for k in plan['data_set']})
        if 'set_sha256' in result:
            report['set_sha256'] = result['set_sha256']
    _require(result['publisher'] == assets['publisher'] and result['catalog_sha256'] == assets['catalog_sha256'],
             'catalog_mismatch')
    return dict(report, code=result['code'], expires_at=result['expires_at'])


@contextmanager
def _parallel_desktop(data, plan, guard):
    stopped = Event()

    def active():
        _require(not stopped.is_set(), 'download_cancelled')
        guard()

    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(_desktop, data, plan, download=True, guard=active)
        try:
            yield pending
        except BaseException:
            # Stop at the next request guard and drain the worker before returning
            # the foreground error. Interrupts in either branch must propagate.
            stopped.set()
            with suppress(Exception):
                pending.result()
            raise


def run(args, *, active=None):
    """A failed preparation never releases a partial set of installation approvals."""
    phase = 'plan'
    kind = None
    try:
        plan, digest = _plan(args)
        if not args.download and not args.verify_cache:
            result = dict(ok=True, code='preparation_planned', applied=False, plan=plan, download_sha256=digest)
            progress = _asset_progress(args.data, plan) if 'assets' in plan else None
            if progress:
                _require(_plan(args)[1] == digest, 'download_plan_mismatch')
                result['asset_progress'] = progress
            return result
        if args.download is not None:
            _require(len(args.download) == 1 and args.download[0] == digest, 'download_plan_mismatch')

        def guard():
            _require(_plan(args)[1] == digest, 'download_plan_mismatch')
            if active is not None:
                active()

        def asset_guard():
            nonlocal kind
            # Stop before another asset request if the installer was refused.
            if pending is not None and pending.done() and pending.exception() is not None:
                kind = 'desktop'
                pending.result()
            guard()

        selected = [name for name in ('data_set', 'core', 'desktop') if name in plan]
        # Data and core share a cache and must keep their original order.
        # Join the separate Desktop writer before the offline pass.
        for download in ([True, False] if args.download else [False]):
            phase = 'download' if download else 'verify'
            reports = {}
            job = (_parallel_desktop(args.data, plan['desktop'], guard)
                   if download and args.parallel else nullcontext())
            with job as pending:
                for kind in selected:
                    if kind == 'desktop' and pending is not None:
                        report = pending.result()
                    elif kind == 'desktop':
                        report = _desktop(args.data, plan[kind], download=download, guard=guard)
                    else:
                        report = _assets(args.data, plan, kind, download=download, guard=asset_guard)
                    reports[kind] = report
            guard()
        return dict(ok=True, code='updates_cached', applied=False, plan=plan, verified=reports)
    except (check.Refusal, VpnError) as exc:
        code = str(exc)
    except desktop.UpdateError:
        code = 'invalid_manifest'
    except FileNotFoundError:
        code = 'file_unavailable'
    except (OSError, ValueError, TypeError, RuntimeError):
        code = 'storage_error'
    return dict(ok=False, code=code, applied=False, phase=phase, component=kind)
