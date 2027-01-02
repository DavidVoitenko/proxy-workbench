"""Commands for saved diagnostics, health reports and opt-in controls."""
from __future__ import annotations

import json
from pathlib import Path


def _diagnose_inputs(workbench, args):
    """The pieces every diagnostic reads: stored rows, export status, source reports."""
    from proxy_workbench.reports import diagnostic_read
    from proxy_workbench.proxies.checks.engine import _diagnose_status

    status = _diagnose_status(workbench)
    conn = workbench.conn
    profile = diagnostic_read.select_profile(conn, workbench.data, status)
    latest = diagnostic_read.iter_latest(conn, profile) if profile else ()
    rows = (row for row in latest if row is not None)
    sources = []
    report = Path(args.data) / 'sources-report.json'
    if report.is_file():
        try:
            sources.append(json.loads(report.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            sources = []
    return profile, rows, status or {}, sources


def _diagnose_status(workbench):
    """Return {} before publication and None when the publication is broken."""
    from proxy_workbench.proxies.checks.engine import export_file, export_manifest

    exports = Path(workbench.data) / 'exports'
    try:
        manifest = export_manifest(exports)
        if manifest:
            target = export_file(exports, 'status.json', generation=manifest['generation'])
        else:
            # A compatibility copy can belong to a different generation.
            if (exports / 'current.json').exists() or (exports / 'generations').is_dir():
                return None
            target = exports / 'status.json'
            if not target.is_file():
                return {}
        status = json.loads(target.read_text(encoding='utf-8'))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(status, dict):
        return None
    if manifest:
        profile = status.get('profile')
        if (not isinstance(profile, str) or not profile.strip()
                or status.get('generation') not in (None, manifest['generation'])
                or status.get('profile_id') not in (None, profile)
                or manifest.get('profile') not in (None, profile)
                or manifest.get('profile_id') not in (None, profile)):
            return None
    return status


def _cmd_diagnose(workbench, args, action):
    """Read local evidence or run the explicitly requested direct control."""
    from proxy_workbench.proxies.checks.engine import (
        Denylist, MIN_FRESHNESS_SECONDS, PRODUCT_NAME, PRODUCT_VERSION,
        WorkbenchError, _diagnose_inputs, atomic, cli_messages, emit, target_config, tr,
    )
    from proxy_workbench.base import diagnostics
    if action in ('', 'funnel', 'zero', 'bundle'):
        # Pin profile selection, ranking and all payload batches to one snapshot.
        with workbench.conn as conn:
            conn.execute('BEGIN')
            profile, rows, status, sources = _diagnose_inputs(workbench, args)
            sample = []

            def measurements():
                for row in rows:
                    if action == 'bundle' and len(sample) < diagnostics.DEFAULT_BUNDLE_SAMPLE:
                        sample.append(row)
                    yield row

            funnel = diagnostics.build_funnel(measurements(), status=status, sources=sources)
    if action in ('', 'funnel'):
        body = funnel.to_dict()
        text = '\n'.join(
            [tr(f'Профиль: {profile or "—"}; состояние: {body.get("set_state") or "—"}; '
                f'остановка: {body.get("stop_reason") or "—"}',
                f'profile: {profile or "—"}; state: {body.get("set_state") or "—"}; '
                f'stop: {body.get("stop_reason") or "—"}')]
            + [f'  {stage}: {json.dumps(value, ensure_ascii=False, default=str)}'
               for stage, value in (body.get('stages') or {}).items()])
        return emit(args, body, text)
    if action == 'zero':
        zero = diagnostics.explain_zero(funnel)
        # One shape either way: `zero` is the explanation or null, never a body
        # that changes type depending on the outcome.
        if zero is None:
            return emit(args, {'zero': None},
                        tr('Нулевой результат не объясняется: в воронке есть прошедшие строки.',
                           'the empty result is not explained: some rows passed the funnel'))
        return emit(args, {'zero': zero.to_dict()}, zero.render())
    if action == 'control':
        chosen = any(getattr(args, name, None) for name in ('url', 'config', 'service', 'check_bundle'))
        try:
            config = target_config(args, denylist=Denylist.empty()) if chosen else None
        except (ValueError, OSError) as exc:
            raise WorkbenchError(cli_messages.explain(exc, 'config'), 'E_VALIDATION_FIELD') from None
        targets = (config or {}).get('targets') or ()
        limits = diagnostics.ControlLimits(max_redirects=0, request_profile=(config or {}).get('request_profile'))
        started = workbench.clock()
        verdict = diagnostics.check_control(targets=targets, limits=limits)
        finished = workbench.clock()
        body = verdict.to_dict()
        if config:
            from proxy_workbench.proxies.health import history as target_health_history
            target_health_history.save_control(workbench.conn, config, args.profile_id, args.profile_revision,
                                               body, started, finished)
        return emit(args, body, tr(
            f'Контроль: {body.get("state")} ({body.get("checked")} проверок, {body.get("code")})',
            f'control: {body.get("state")} ({body.get("checked")} checks, {body.get("code")})'))
    if action == 'health':
        status = _diagnose_status(workbench) or {}
        # The scope of the published results, as the window reports it. Without
        # results there is no scope yet, and the report says so.
        scope = dict(collection_id=status.get('collection_id') or 'default', profile_id=status['profile'],
                     profile_revision=status.get('profile_revision') or 1) if status.get('profile') else None
        body = diagnostics.health_report(version=PRODUCT_VERSION,
                                         schema_version=workbench.conn.execute('PRAGMA user_version').fetchone()[0],
                                         scope=scope, max_age_seconds=MIN_FRESHNESS_SECONDS).to_dict()
        # `HealthCheck.to_dict()` answers with the boolean `ok`; there is no
        # `state` field, so asking for it made every check look like a problem
        # and a healthy database reported "5 checks, 5 problems".  `state` is
        # accepted as an alias so a check that grows one keeps working.
        problems = [item for item in body.get('checks', [])
                    if not (item.get('ok', item.get('state') == 'ok'))]
        return emit(args, body, '\n'.join([tr(
            f'Здоровье: проверок {len(body.get("checks", []))}, проблем {len(problems)}',
            f'health: {len(body.get("checks", []))} checks, {len(problems)} problems')]
            + [f'  {item["detail"]}. {item["action"]}' for item in problems]))
    if action == 'bundle':
        bundle = diagnostics.build_bundle(
            environment={'product': PRODUCT_NAME, 'version': PRODUCT_VERSION},
            status=status, rows=sample, row_total=funnel.entry(), sources=sources, funnel=funnel,
            zero=diagnostics.explain_zero(funnel))
        target = Path(args.data) / 'diagnostics' / 'bundle.json'
        atomic(target, bundle.to_json())
        return emit(args, {'path': str(target), 'redactions': bundle.redactions,
                           'schema_version': bundle.schema_version,
                           'sample_size': bundle.sample_size,
                           'total_size': bundle.total_size,
                           'truncated': bundle.truncated},
                    tr(f'Диагностический пакет: {target} (выводов {len(bundle.redactions)})',
                       f'diagnostic bundle: {target} ({len(bundle.redactions)} redactions)'))
    raise WorkbenchError(tr(f'Неизвестное действие diagnose: {action}',
                            f'unknown diagnose action: {action}'), 'E_VALIDATION_FIELD')
