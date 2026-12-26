"""Current result downloads, exact details and quick checks."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import re
import sqlite3
import time

from proxy_workbench.base import admission
from .result_pages import freshness_of, in_results
from proxy_workbench.base.i18n import tr


class CurrentResultsChanged(ValueError):
    """The requested file can no longer be produced from this result scope."""


class MeasurementChanged(ValueError):
    """The selected measurement no longer belongs to the current snapshot."""


class MeasurementsMixin:
    def current_results_file(self, payload):
        from proxy_workbench.proxies.export import service as exportsvc
        """A point-in-time download across the current Fresh tab, without publishing."""
        if not isinstance(payload, dict):
            raise ValueError('Ожидается запрос на скачивание.')
        fmt = payload.get('format')
        expected = payload.get('scope_digest')
        if fmt not in ('txt', 'csv', 'json'):
            raise ValueError('Выберите TXT, CSV или JSON.')
        if not isinstance(expected, str) or not expected.strip():
            raise ValueError('Обновите таблицу перед скачиванием.')
        query = self.query_of(payload.get('query'))
        if query.get('view') != ['fresh'] or any(len(values) != 1 for values in query.values()):
            raise ValueError('Скачивание доступно на вкладке свежих результатов.')
        plan = self.result_plan(query)
        if (expected != plan['digest'] or not plan['published'] or not plan['snapshot'].admitted):
            raise CurrentResultsChanged('Обновите таблицу и выберите свежие результаты.')
        include_region = payload.get('exit_region', False)
        if type(include_region) is not bool:
            raise ValueError('Invalid exit_region')
        plan['exit_region'] = include_region and fmt != 'txt'
        rows, _, _, _ = self.scoped_rows(plan, current_file=True)
        if not rows:
            raise CurrentResultsChanged('Нет актуальных замеров для этих условий.')
        options = {'exit_region': True} if plan['exit_region'] else {}
        content = exportsvc.render_current_results(rows, fmt, **options).encode('utf-8')
        # A long sort or serialization can outlive a publication or measurement.
        publication, _ = self._publication()
        if (publication.generation != plan['generation'] or publication.state != plan['snapshot'].state
                or publication.admitted != plan['snapshot'].admitted
                or self._network_changed(plan) or self._stability_changed(plan)
                or ('annotation_revision' in plan and self._annotation_snapshot()[2] != plan['annotation_revision'])
                or min(row['valid_until'] for row in rows) <= time.time()):
            raise CurrentResultsChanged('Срок действия или публикация изменились. Обновите результаты.')
        return fmt, content, len(rows)

    @staticmethod
    def recent_checks(conn, row):
        """Return only the timing and recorded outcome of comparable checks."""
        from proxy_workbench.proxies.results import quality
        return quality.check_history(conn, row, recent=True)['checks']

    @staticmethod
    def _detail_record(conn, profile, proxy):
        from proxy_workbench.base.storage import db as schema
        """Use the endpoint index for current databases and the legacy key otherwise."""
        from .app import _decode_measurement
        sql = 'SELECT payload FROM results WHERE profile=? AND proxy=?'
        params = [profile, proxy]
        if 'endpoint_id' in schema.columns(conn, 'results'):
            sql += ' AND endpoint_id=?'
            params.append(schema.endpoint_id(proxy))
        record = conn.execute(sql, params).fetchone()
        if record is None:
            return None
        row = _decode_measurement(record[0])
        if not isinstance(row, dict) or row.get('proxy') != proxy:
            raise ValueError('Сохранённый результат повреждён.')
        return row

    @staticmethod
    def _has_result_rowid(conn):
        source = conn.execute("SELECT type, sql FROM sqlite_master WHERE name='results'").fetchone()
        return bool(source and source[0] == 'table' and not re.search(r'WITHOUT\s+ROWID', source[1], re.I))

    @staticmethod
    def _detail_digest(payload):
        return hashlib.sha256(payload.encode('utf-8') if isinstance(payload, str) else payload).digest()

    @staticmethod
    def _detail_context(plan, cfg):
        # A change in the filters, clock, or personal notes does not change
        # which measurement the user selected. A single changed sample does.
        # A named profile can change its settings without changing its id.
        data = [plan['profile'], plan['generation'], plan['snapshot'].state,
                (plan.get('status') or {}).get('generated_at'), cfg]
        return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).digest()

    @staticmethod
    def _detail_identity_columns(columns):
        from proxy_workbench.base.storage import db as schema
        # Use fixed schema names. Older three-column databases have none of
        # the additional identity columns carried by current measurements.
        return ''.join(', ' + key for key in schema.RESULTS_NEW_KEY if key in columns)

    def _detail_token(self, context, proxy, rowid, digest, identity=()):
        record = json.dumps([proxy, rowid, *identity], separators=(',', ':')).encode()
        return hmac.digest(self._detail_key, context + record + digest, 'sha256').hex()

    def _verified_detail_record(self, conn, plan, cfg, proxy, token):
        from proxy_workbench.base.storage import db as schema
        from .app import _decode_measurement
        # The token is opaque. Check the indexed candidates for this one
        # address, without accepting a different revision as a fallback.
        if not re.fullmatch(r'[0-9a-f]{64}', token):
            return None
        context = self._detail_context(plan, cfg)
        columns = schema.columns(conn, 'results')
        by_rowid = self._has_result_rowid(conn)
        locator = 'rowid' if by_rowid else 'NULL'
        extra = self._detail_identity_columns(columns) if by_rowid else ''
        sql = f'SELECT {locator}, payload{extra} FROM results WHERE profile=? AND proxy=?'
        params = [plan['profile'], proxy]
        if 'endpoint_id' in columns:
            sql += ' AND endpoint_id=?'
            params.append(schema.endpoint_id(proxy))
        for rowid, raw, *identity in conn.execute(sql, params):
            expected = self._detail_token(context, proxy, rowid, self._detail_digest(raw), identity)
            if hmac.compare_digest(expected, token):
                row = _decode_measurement(raw)
                return row if isinstance(row, dict) and row.get('proxy') == proxy else None
        return None

    def exact_detail(self, payload, *, history_only=False):
        fields = {'proxy', 'detail_token'} if history_only else {'proxy', 'detail_token', 'query'}
        if not isinstance(payload, dict) or payload.keys() != fields:
            raise ValueError('Некорректный запрос результата.')
        proxy, token = payload['proxy'], payload['detail_token']
        if (not isinstance(proxy, str) or not proxy.strip() or len(proxy) > 512
                or not isinstance(token, str) or not token.strip()):
            raise ValueError('Укажите адрес и идентификатор измерения.')
        filters = None if history_only else self.parse_results_query(self._table_controls(payload['query']))
        try:
            return self.detail(proxy, detail_token=token, filters=filters, history_only=history_only)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, sqlite3.Error,
                OSError, RecursionError, OverflowError):
            raise MeasurementChanged('Измерение изменилось или недоступно. Обновите результаты.') from None

    def detail(self, proxy, *, detail_token=None, filters=None, history_only=False):
        from proxy_workbench.base.storage import db as schema
        from proxy_workbench.proxies.checks import engine as core
        from proxy_workbench.proxies.health import summary as target_health
        from proxy_workbench.proxies.results import quality
        """Full row with its samples.  Read-only, lock-free, and honest about age.

        Defect 5: the details pane must open during a scan or a watch, so no
        exclusive data lock is taken.  Defect 3: an expired row is described
        with its reason instead of being reported as "not found".
        """
        if not isinstance(proxy, str) or not proxy or len(proxy) > 512:
            raise ValueError('Некорректный адрес прокси.')
        plan = self.result_plan({})
        if filters is not None:
            # Selection controls (collection, tags, free text) can change
            # independently. Only the admission policy affects this verdict.
            plan.update(filters)
        if not plan['profile'] or not plan['available']:
            raise ValueError('Результаты не найдены.')
        conn = self.read_connection()
        if conn is None:
            raise ValueError('Результаты не найдены.')
        try:
            if plan['published'] and not in_results(conn, plan, [proxy]):
                raise ValueError('Детали прокси не найдены в текущем снимке.')
            cfg = self.profile_config(conn, plan['profile'], required=detail_token is not None)
            row = (self._detail_record(conn, plan['profile'], proxy) if detail_token is None
                   else self._verified_detail_record(conn, plan, cfg, proxy, detail_token))
            if row is None:
                raise ValueError('Детали прокси не найдены.')
            if history_only:
                # The signed measurement and its observations share this read transaction.
                return quality.check_history(conn, row)
            editable = self._annotation_visible(conn, plan, proxy)
            from proxy_workbench.proxies.results import result_stability
            recent, stability = result_stability.detail(
                conn, row, cfg, dict(plan.get('status') or {}, visible=plan['visible']),
                self.snapshot_access(), time.time())
            listed_at = None
            if (stability is not None and row.get('collection_id') == schema.PUBLIC_COLLECTION_ID
                    and row.get('access_id') == schema.PUBLIC_ACCESS_ID):
                # The endpoint can also be present in a private collection.
                # Never read an earlier timestamp belonging to that collection.
                try:
                    listed = conn.execute('SELECT added_at FROM membership WHERE collection_id=? AND endpoint_id=?',
                                          (schema.PUBLIC_COLLECTION_ID, schema.endpoint_id(proxy))).fetchone()
                except sqlite3.OperationalError as exc:
                    if not str(exc).startswith(('no such table:', 'no such column:')):
                        raise
                    listed = None
                if (listed and type(listed[0]) in (int, float)
                        and 0 < listed[0] <= row['checked_at']):
                    listed_at = listed[0]
        except (TypeError, json.JSONDecodeError):
            raise ValueError('Сохранённый результат повреждён.') from None
        except sqlite3.Error:
            raise ValueError('Не удалось прочитать результаты.') from None
        finally:
            conn.close()
        denylist = core.load_local_denylist(self.data)
        policy = self.result_policy(plan, cfg, denylist=denylist)
        verdict = admission.admit(row, self.snapshot_scope(plan.get('status') or {}),
                                  self.snapshot_access(), policy, time.time(),
                                  published_at=(plan.get('status') or {}).get('generated_at'))
        try:
            annotation = self._annotation_snapshot()[0].get(proxy) or {}
        except ValueError:
            # Keep diagnostics available when a damaged sidecar cannot be edited.
            annotation, editable = {}, False
        from proxy_workbench.proxies.checks.geography import exit_regions
        payload = dict(row)
        payload['exit_country'] = admission.row_exit_country(row, policy)
        payload.update(exit_regions.describe(payload['exit_country'], row.get('exit_city')))
        payload.pop('network_type', None)
        if 'network_lookup' in plan:
            payload['network_type'] = plan['network_lookup'](proxy)
        payload.update(verdict.as_dict())
        payload['freshness'] = freshness_of(verdict, row)
        fields = self._annotation_fields(annotation)
        payload.update(fields)
        payload['annotation_versions'] = self._annotation_versions(plan, proxy, fields) if editable else None
        payload['generation'] = plan['generation']
        payload['recent_checks'] = recent
        payload['stability'] = stability
        payload['first_seen_in_collection'] = listed_at
        if detail_token is not None:
            payload['detail_token'] = detail_token
            payload['attempt_outcomes'] = target_health.attempt_outcomes(row, cfg)
        return payload

    def test_proxy(self, payload):
        from proxy_workbench.proxies.checks import engine as core
        """A diagnostic row test that is signed with the volume it really used.

        Defect 23 and R18: the quick test must not bypass the shared policy, must
        not run forever, and must say what it did and did not measure.  It never
        replaces the stored observation, so a refresh of the row is offered as a
        separate action instead of being implied by this answer.
        """
        from .app import QUICK_TEST_DEADLINE_S, QUICK_TEST_MAX_BYTES, QUICK_TEST_TIMEOUT_CAP_S
        if not isinstance(payload, dict):
            raise ValueError('Ожидается JSON объект.')
        proxy = core.normalize(str(payload.get('proxy') or '').strip())
        if proxy is None:
            raise ValueError('Укажите публичный IP-адрес и порт прокси без credentials.')
        try:
            threshold = float(payload.get('min_success', 2/3))
        except (TypeError, ValueError):
            raise ValueError('Некорректный порог успешности.') from None
        if not 0 <= threshold <= 1:
            raise ValueError('Некорректный порог успешности.')

        plan = self.result_plan({'min_success': [str(threshold)]})
        profile = plan['profile']
        if not profile or not plan['available']:
            raise ValueError('Сначала выполните проверку: быстрый тест использует её targets.')
        conn = self.read_connection()
        try:
            profile_config = self.profile_config(conn, profile)
        finally:
            if conn is not None:
                conn.close()
        targets = profile_config.get('targets') if isinstance(profile_config, dict) else None
        if not isinstance(targets, list) or not targets:
            raise ValueError('В активном профиле нет targets для быстрого теста.')

        config = dict(profile_config)
        # A row test verifies service availability, not a second anonymity/speed
        # campaign. Keep the configured targets and threshold, but cap the
        # auxiliary request budget so one click cannot hang the GUI.
        config['anonymity'] = None
        config['speedtest'] = None
        config['timeout'] = min(max(float(config.get('timeout', 5)), .1), QUICK_TEST_TIMEOUT_CAP_S)
        config['max_bytes'] = min(max(int(config.get('max_bytes', 1024*1024)), 1024), QUICK_TEST_MAX_BYTES)
        attempts = max(1, int(config.get('attempts', 1) or 1))
        target_names = [str(item.get('name') or core.public_url(item.get('url', ''))) for item in targets
                        if isinstance(item, dict)]
        denylist = core.load_local_denylist(self.data)
        if denylist.error:
            raise ValueError('Не удалось прочитать локальный denylist.')
        required_anonymity = str(profile_config.get('min_anonymity') or 'any')
        reputation = profile_config.get('reputation') or {}
        strict = bool(reputation.get('strict', False))
        denied_by = denylist.match(proxy)
        # The volume this click can cost, stated before it is spent.
        planned_requests = attempts * max(1, len(target_names))
        deadline_s = QUICK_TEST_DEADLINE_S
        scope = dict(kind='quick_diagnostic', stored=False, targets=len(target_names),
                     attempts=attempts, planned_requests=planned_requests,
                     max_request_bytes=config['max_bytes'],
                     request_timeout_s=config['timeout'],
                     whole_deadline_s=deadline_s,
                     skipped=['reputation_pipeline', 'anonymity_judge', 'bandwidth'],
                     policy=dict(min_success=threshold, min_anonymity=required_anonymity,
                                 strict=strict, local_denylist=True),
                     recheck_action='recheck',
                     recheck_note=tr('Полная перепроверка обновит строку результата и её свежесть.',
                                     'A full re-check updates the stored row and its freshness.'))
        if denied_by:
            return dict(ok=False, latency_ms=None, status=None, error='E_SCOPE_DENYLIST',
                        targets=target_names, profile=profile, scope=scope, timed_out=False,
                        admission='E_SCOPE_DENYLIST', stored=False)

        async def _test():
            started = time.monotonic()
            try:
                rate = core.Rate(0)
                rate.check_certificates_allowed = False
                row = await asyncio.wait_for(core.check_proxy(proxy, config, rate), deadline_s)
            except asyncio.TimeoutError:
                return dict(ok=False, latency_ms=None, status=None, error='E_LIMIT_BUDGET',
                            targets=target_names, profile=profile, timed_out=True,
                            elapsed_s=round(time.monotonic() - started, 3), requests_made=planned_requests)
            errors = [sample.get('error') for sample in row.get('samples', [])
                      if isinstance(sample, dict) and sample.get('error')]
            made = len(row.get('samples') or [])
            reliability = row.get('min_target_reliability')
            ok = bool(reliability is not None and reliability + 1e-12 >= threshold and not row.get('error'))
            admission_code = None
            if row.get('error') or reliability is None or reliability + 1e-12 < threshold:
                admission_code = 'E_STATE_MEASUREMENT_FAILED' if (row.get('error') or not reliability) else 'E_STATE_MIN_SUCCESS'
            elif strict and core.reputation_status(row) not in ('clean',):
                admission_code = 'E_STATE_REPUTATION_UNKNOWN'
            elif required_anonymity != 'any':
                # The judge was not part of this test, so this axis is unknown,
                # never a pass: the shared policy is not bypassed silently.
                ok = False
                admission_code = 'E_STATE_ANONYMITY'
            elif denied_by:
                ok = False
                admission_code = 'E_SCOPE_DENYLIST'
            return dict(ok=ok, latency_ms=row.get('latency_ms'), status=reliability,
                        error=row.get('error') or (errors[0] if errors else ('CHECK_FAILED' if not ok else None)),
                        admission=admission_code, targets=target_names, profile=profile,
                        timed_out=False, elapsed_s=round(time.monotonic() - started, 3),
                        requests_made=made, anonymity_evaluated=False, reputation_evaluated=False,
                        bandwidth_evaluated=False, stored=False)

        try:
            result = asyncio.run(_test())
        except Exception as exc:
            return dict(ok=False, error=type(exc).__name__, latency_ms=None, targets=target_names,
                        profile=profile, scope=scope, timed_out=False, stored=False)
        result['scope'] = dict(scope, requests_made=result.get('requests_made', 0),
                               elapsed_s=result.get('elapsed_s'), timed_out=result.get('timed_out', False))
        return result
