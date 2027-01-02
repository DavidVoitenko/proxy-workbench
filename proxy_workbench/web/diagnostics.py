"""Service diagnostics, run reports and support bundles."""
from __future__ import annotations

import dataclasses
import json
import re
import sqlite3
import time
from contextlib import closing, nullcontext, suppress

from proxy_workbench.base.branding import PRODUCT_VERSION
from .documents import _invalid_constant, atomic_write, dataclass_as_dict
from .publication import SNAPSHOT_BROKEN, SNAPSHOT_MISSING
from .result_pages import _DETAIL_ROW
from .source_scope import SCOPE_EXCLUSION_LIMIT
from .views import VIEW_FILTERS, ViewManagementError


class DiagnosticsMixin:
    def _comparison_exclusions(self, conn):
        """Mirror the table's exclusions without importing a sidecar on a read."""
        from proxy_workbench.base.storage import db as schema
        excluded = set()
        if schema.columns(conn, 'candidate_scope_exclusion'):
            excluded.update(row[0] for row in conn.execute(
                'SELECT proxy FROM candidate_scope_exclusion WHERE scope_digest=?', (schema.DEFAULT_SCOPE,)))
        if not self._scope_sidecar_imported:
            legacy = self.scope_exclusions_doc.read().get('exclusions') or []
            excluded.update(str(item['proxy']).strip() for item in legacy[:SCOPE_EXCLUSION_LIMIT]
                            if isinstance(item, dict) and item.get('proxy'))
        return excluded

    def _analysis_reader(self, conn, profile, now, *, hosting):
        from proxy_workbench.proxies.checks import engine as core
        """Pin the table's local inputs. Only a page needs the table's sort order."""
        cfg = self.profile_config(conn, profile, required=True)
        excluded = self._comparison_exclusions(conn)
        denylist = core.load_local_denylist(self.data)
        if denylist.error:
            raise ViewManagementError('snapshot_unavailable')
        country_of = self._result_country_lookup()
        provider = self.provider_resolver() if hosting else None

        def matches(plan, *, ordered=False, detail_tokens=False):
            policy = self.result_policy(plan, cfg, denylist=denylist if denylist.rules else None, country_of=country_of)
            if policy.exclude_hosting:
                policy = dataclasses.replace(policy, hosting_of=lambda proxy: core.is_hosting(proxy, provider))
            return self._result_matches(conn, plan, policy, None, now=now, excluded=excluded, ordered=ordered,
                                        detail_tokens=detail_tokens)

        return cfg, matches

    def _table_controls(self, raw):
        """Only table filters, never paging, auxiliary projections or UI state."""
        allowed = VIEW_FILTERS - {'filter_chip'} | {'note_q'}
        if (not isinstance(raw, dict) or raw.keys() - allowed
                or any(not isinstance(value, str) and not
                       (key in ('min_success', 'max_latency') and type(value) in (float, int))
                       for key, value in raw.items())):
            raise ValueError('Некорректные условия выборки.')
        return self.query_of(raw)

    def results_target_health(self, payload):
        from proxy_workbench.proxies.health import summary as target_health
        """Summarize saved target samples, pinned to the tab the user opened."""
        if (not isinstance(payload, dict) or payload.keys() - {'thresholds'} != {'query', 'scope_digest', 'mode'}
                or type(payload.get('thresholds', False)) is not bool):
            raise ValueError('Некорректные параметры диагностики.')
        return self._target_diagnostics(payload)

    def results_target_issues(self, payload):
        from proxy_workbench.proxies.health import summary as target_health
        """One page of saved measurements behind a service's issue counts."""
        return self._target_diagnostics(payload, target_health.issue_query(payload))

    def _target_diagnostics(self, payload, issues=None):
        from proxy_workbench.proxies.health import summary as target_health
        if (payload['mode'] not in ('all', 'view')
                or not isinstance(payload['scope_digest'], str) or not payload['scope_digest'].strip()):
            raise ValueError('Некорректные параметры диагностики.')
        query = self._table_controls(payload['query'])
        self.parse_results_query(query)
        now = time.time()
        try:
            conn = self.read_connection()
            if conn is None:
                raise ViewManagementError('snapshot_unavailable')
            with closing(conn):
                plan = self.result_plan(query, now=now, conn=conn)
                if not plan['profile'] or not plan['available']:
                    raise ViewManagementError('snapshot_unavailable')
                if payload['scope_digest'] != plan['digest']:
                    raise ViewManagementError('scope_changed')
                if payload['mode'] == 'all':
                    plan['view'] = 'all'
                cfg, matches = self._analysis_reader(conn, plan['profile'], now, hosting=plan['hide_hosting'])
                if not target_health.checks_transfer(cfg):
                    raise ViewManagementError('no_transfer')
                targets = cfg.get('targets')
                if (not isinstance(targets, list) or not targets
                        or any(not isinstance(t, dict) or not isinstance(t.get('url'), str)
                               or not t['url'].strip() for t in targets)):
                    raise ViewManagementError('snapshot_unavailable')
                if issues is not None:
                    if issues['target'] >= len(targets):
                        raise target_health.InvalidIssueQuery
                    return self._target_issue_page(conn, plan, cfg, matches(plan, detail_tokens=True),
                                                   payload['mode'], **issues)
                return target_health.summarize(
                    matches(plan), len(targets), payload['mode'], attempts=cfg.get('attempts'),
                    minimum=plan['min_success'] if payload.get('thresholds') else None)
        except (ViewManagementError, target_health.InvalidIssueQuery):
            raise
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, sqlite3.Error,
                OSError, RecursionError, OverflowError):
            raise ViewManagementError('snapshot_unavailable') from None

    def _target_issue_page(self, conn, plan, cfg, matches, mode, *, target, kind, reason, offset, limit):
        from proxy_workbench.proxies.health import summary as target_health
        import heapq

        total = 0
        size = len(cfg['targets'])

        def candidates():
            nonlocal total
            for row, _, _ in matches:
                item = target_health.issue(row, size, target, kind, reason)
                if item is not None:
                    total += 1
                    item[_DETAIL_ROW] = row[_DETAIL_ROW]
                    yield item

        def rank(item):
            revision = item['access_revision']
            return item['proxy'], revision is None, revision

        # A measurement contributes at most one hit for this service. As for
        # recommendation pages, bound a deep page from the nearer end. The
        # scan index preserves ties when reversing the suffix back to ascending.
        stop = offset + limit
        suffix = conn.execute('SELECT COUNT(*) FROM results').fetchone()[0] - offset if offset else stop
        if suffix < stop:
            tail = heapq.nlargest(max(1, suffix), enumerate(candidates()),
                                  key=lambda pair: (rank(pair[1]), pair[0]))
            rows = [item for _, item in reversed(tail[max(0, total-stop):max(0, total-offset)])]
        else:
            rows = heapq.nsmallest(stop, candidates(), key=rank)[offset:]
        self._finish_detail_page(conn, plan, cfg, rows, tokens=True, samples=False)
        return dict(mode=mode, target=target, kind=kind, reason=reason, offset=offset, limit=limit,
                    total=total, rows=rows)

    # --- diagnostics -------------------------------------------------
    #
    # `base/diagnostics.py` knows how to read a run as a funnel -- what entered
    # each stage, what was lost and whose fault it was -- and how to explain an
    # empty result with one code and one action.  None of it had a route, so
    # the page had a progress bar and a log tail and the words "0 results"
    # with nothing behind them.  The routes below are thin: the counting, the
    # codes and the redaction are the module's.

    #: How many result rows the funnel reads.  The counters only need one row
    #: per address, and a sweep of 100k payloads would block the page.
    DIAGNOSTIC_ROWS = 20000
    #: Where a saved bundle may go: inside the data folder, by name.
    BUNDLE_NAME = re.compile(r'^[A-Za-z0-9._-]{1,80}\.json$')

    def _diagnostic_status(self):
        """Use the generation's run counters, not the current number still fresh."""
        status = dict(self.export_status())
        if status.get('reader_state') == SNAPSHOT_MISSING:
            return {}
        for key in ('state', 'checked', 'passed'):
            if status.get('published_' + key) is not None:
                status[key] = status['published_' + key]
        return status

    def diagnostic_rows(self, limit=None):
        from proxy_workbench.reports import diagnostic_read
        """Latest usable measurements of the selected profile, bounded by address."""
        limit = self.DIAGNOSTIC_ROWS if limit is None else max(0, int(limit))
        if not limit:
            return []
        status = self._diagnostic_status()
        conn = self.read_connection()
        if conn is None:
            return []
        with closing(conn):
            profile = diagnostic_read.select_profile(conn, self.data, status)
            return [row for row in diagnostic_read.iter_latest(conn, profile, limit) if row is not None]

    def _diagnostic_report(self, lang=None, *, sample=0):
        from proxy_workbench.reports import diagnostic_read
        """Stream a single read snapshot into the funnel, retaining only bundle examples."""
        status = self._diagnostic_status()
        examples = []
        coverage = dict(rows_total=0, sampled=0, skipped_invalid=0, truncated=False,
                        diagnostic_scope='none')
        conn = self.read_connection()
        with closing(conn) if conn is not None else nullcontext():
            profile = diagnostic_read.select_profile(conn, self.data, status)
            if status.get('reader_state') == SNAPSHOT_BROKEN:
                coverage['diagnostic_scope'] = 'broken'
            elif profile:
                coverage['diagnostic_scope'] = 'published' if status.get('profile') else 'local'
                status['profile'] = profile
            elif conn is not None and conn.execute('SELECT 1 FROM results LIMIT 1').fetchone():
                coverage['diagnostic_scope'] = 'ambiguous'
            if conn is not None and profile:
                total, = conn.execute('SELECT COUNT(DISTINCT proxy) FROM results WHERE profile=?',
                                      (profile,)).fetchone()
                coverage.update(rows_total=total, truncated=total > self.DIAGNOSTIC_ROWS)

            def records():
                for row in diagnostic_read.iter_latest(conn, profile, self.DIAGNOSTIC_ROWS):
                    if row is None:
                        coverage['skipped_invalid'] += 1
                        continue
                    coverage['sampled'] += 1
                    if len(examples) < sample:
                        examples.append(row)
                    yield row

            funnel, zero, losses = self.diagnostic_funnel(records(), status, lang)
        if not profile or (not coverage['sampled'] and (coverage['rows_total'] or not status.get('published'))):
            zero = None
        return status, coverage, examples, funnel, zero, losses

    def diagnostic_funnel(self, rows=None, status=None, lang=None):
        """The run as counters, plus the one sentence that says what to do.

        `lang` reaches `explain_zero` as well as the loss list: without it the
        summary and the action came out in the *terminal* language while the
        line around them was in the page's, so a Russian page could read
        "The job ended with an error / Действие:".
        """
        from proxy_workbench.base import diagnostics as diag
        rows = self.diagnostic_rows() if rows is None else rows
        status = self._diagnostic_status() if status is None else status
        funnel = diag.build_funnel(rows, status=status)
        zero = diag.explain_zero(funnel, lang=lang)
        losses = [{'stage': stage, 'code': code, 'count': count,
                   'title': diag.code_title(code, lang), 'action': diag.code_action(code, lang)}
                  for stage, code, count in funnel.losses()[:12]]
        return funnel, zero, losses

    def diagnostics_view(self, query=None):
        """Counters of the last run, and an action for every lost address."""
        from proxy_workbench.base import diagnostics as diag
        query = query or {}
        lang = str((query.get('lang') or [''])[0] or '')[:2] or None
        status, coverage, _, funnel, zero, losses = self._diagnostic_report(lang)
        known = []
        for code in {item['code'] for item in losses} | ({zero.code} if zero else set()):
            if not code or not diag.is_known_code(code):
                continue
            known.append({'code': code, 'stage': diag.code_stage(code),
                          'title': diag.code_title(code, lang), 'action': diag.code_action(code, lang)})
        from proxy_workbench.delivery import fallback_sources
        return dict(
            stages=[{'stage': stage, **counters.to_dict()}
                    for stage, counters in funnel.stages.items()
                    if counters.entered or counters.lost],
            terminal=dict(funnel.terminal), verdicts=dict(funnel.verdicts),
            attribution=dict(funnel.attribution), totals=dict(funnel.totals),
            set_state=funnel.set_state, stop_reason=funnel.stop_reason,
            entry=funnel.entry(), lost=funnel.lost_total(),
            zero=zero.to_dict() if zero is not None else None,
            zero_text=zero.render(lang) if zero is not None else None,
            losses=losses, codes=known,
            **coverage,
            health=diag.health_report(
                version=PRODUCT_VERSION, schema_version=self.schema_version(),
                scope=dataclass_as_dict(self.snapshot_scope(status)),
                profile=status.get('profile'), max_age_seconds=status.get('max_age_seconds'),
                limits=diag.DEFAULT_CONTROL_LIMITS,
                control=self._diagnostic_control(status),
            ).to_dict(),
            download_sources=fallback_sources.diagnostic_snapshot(self.data),
            environment=diag.local_environment(),
        )

    def _diagnostic_control(self, status):
        """Read the latest saved control verdict for the active profile without probing."""
        from proxy_workbench.base import diagnostics as diag
        profile = status.get('profile')
        if not profile:
            return None
        conn = self.read_connection()
        if conn is None:
            return None
        try:
            collection = status.get('collection_id')
            params = [profile]
            where = 'c.name=? AND j.profile_id=?'
            if collection:
                where += ' AND j.collection_id=?'
                params.append(collection)
            row = conn.execute(
                f"""SELECT CASE WHEN length(CAST(c.state_json AS BLOB))<=1024
                           THEN CAST(c.state_json AS BLOB) END
                    FROM checkpoint c
                    JOIN job j ON j.id=c.job_id
                    WHERE {where}
                    ORDER BY c.at DESC LIMIT 1""",
                ('direct_http_v1', *params),
            ).fetchone()
            if not row or not row[0]:
                return None
            payload = json.loads(row[0].decode('utf-8'))
            facts = payload.get('facts') if isinstance(payload, dict) else None
            if not isinstance(facts, dict):
                return None
            state = facts.get('state')
            if state not in ('ok', 'device_network', 'target_outage'):
                return None
            probes = facts.get('probes')
            checked = len(probes) if isinstance(probes, list) else 0
            raw_code = facts.get('code')
            code = raw_code if isinstance(raw_code, str) and diag.is_known_code(raw_code) else None
            return diag.ControlVerdict(
                state=state, checked=checked, limit=checked, code=code, reason=code or '',
            )
        except (sqlite3.Error, UnicodeDecodeError, ValueError, TypeError, KeyError):
            return None
        finally:
            with suppress(sqlite3.Error):
                conn.close()

    def schema_version(self):
        """`user_version` of the local database, or None when there is none."""
        conn = self.read_connection()  # a scalar read needs no row factory
        if conn is None:
            return None
        try:
            row = conn.execute('PRAGMA user_version').fetchone()
        except sqlite3.Error:
            return None
        finally:
            with suppress(sqlite3.Error):
                conn.close()
        return int(row[0]) if row else None

    def diagnostic_needles(self):
        """Every live secret of this process, for the canary sweep.

        The bundle is built from stored rows, and the stored form of a
        credential is a vault reference, not the value -- but "the schema does
        not hold it" is not the same proof as "the package does not carry it",
        so the finished payload is swept for these strings and refused if any
        of them survives.  The check is mechanical and runs on every save.
        """
        needles = {str(self.token), *map(str, self.gateway_passwords())}
        conn = self.read_connection()
        if conn is not None:
            try:
                for (reference,) in conn.execute('SELECT secret_ref FROM accesses'):
                    if reference:
                        needles.add(str(reference))
            except sqlite3.Error:
                pass
            finally:
                with suppress(sqlite3.Error):
                    conn.close()
        return sorted(needles)

    def diagnostics_bundle(self, payload):
        """Save exactly the reviewed document, without rereading a changed profile."""
        from proxy_workbench.base import diagnostics as diag
        from proxy_workbench.proxies.sources import desk as sourcedesk
        payload = payload or {}
        action = str(payload.get('action') or 'preview')
        if action == 'save' and 'text' in payload:
            text = payload['text']
            if not isinstance(text, str) or not text.strip():
                raise ValueError('Пустой диагностический пакет. Обновите предпросмотр.')

            def unique_object(pairs):
                obj = dict(pairs)
                if len(obj) != len(pairs):
                    raise ValueError
                return obj

            try:
                document = json.loads(text, object_pairs_hook=unique_object, parse_constant=_invalid_constant)
            except (ValueError, RecursionError):
                raise ValueError('Проверьте JSON в предпросмотре пакета.') from None
            if not isinstance(document, dict):
                raise ValueError('Диагностический пакет должен быть объектом JSON.')
            if not text.endswith('\n'):
                text += '\n'
            rows = document.get('rows')
            items = rows.get('items') if isinstance(rows, dict) else None
            sampled = len(items) if isinstance(items, list) else 0
            total = rows.get('total') if isinstance(rows, dict) else None
            total = max(total, sampled) if type(total) is int else sampled
            notes = []
        else:
            from proxy_workbench.delivery import fallback_sources
            status, coverage, rows, funnel, zero, _ = self._diagnostic_report(sample=diag.DEFAULT_BUNDLE_SAMPLE)
            try:
                bundle = diag.build_bundle(status=status, rows=rows, row_total=coverage['rows_total'],
                                           funnel=funnel, zero=zero,
                                           download_sources=fallback_sources.diagnostic_snapshot(self.data))
            except (diag.ActionableError, ValueError, TypeError) as exc:
                raise ValueError('Не удалось собрать диагностический пакет: %s' % exc) from None
            document = bundle.payload
            text = bundle.to_json()
            sampled, total = bundle.sample_size, bundle.total_size
            notes = [note.to_dict() for note in bundle.redactions]

        # Edits and server-generated previews pass the same check before any write.
        needles = self.diagnostic_needles()
        if sourcedesk.find_secret_leaks(document, needles):
            raise ValueError('Пакет содержит секрет и не сохранён.')
        response = dict(redactions=notes, sample=sampled, total=total, truncated=sampled < total,
                        text=text, canary_clean=True, canary_checked=len(needles))
        if action != 'save':
            return dict(response, saved=False, preview=bundle.preview(), describe=bundle.describe())

        name = str(payload.get('name') or '').strip()
        if not self.BUNDLE_NAME.fullmatch(name):
            raise ValueError('Имя файла пакета: латиница, цифры, «-», «_» или «.», оканчивается на .json.')
        target = self.data/'diagnostics'/name
        try:
            with self.mutex:
                atomic_write(target, text)
        except OSError as exc:
            raise ValueError('Не удалось записать пакет: %s' % exc) from None
        return dict(response, saved=True, name=name, path=str(target), bytes=len(text.encode('utf-8')))
