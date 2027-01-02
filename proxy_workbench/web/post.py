"""Desktop POST authentication, routing and response handling."""
from __future__ import annotations

import json
import sqlite3
from hmac import compare_digest
from urllib.parse import urlsplit

from .documents import loaded_errors
from .annotations import AnnotationChanged
from .collections import ImportPreviewChanged
from .http import MAX_BODY
from .measurements import CurrentResultsChanged, MeasurementChanged
from .panels import _OWNER_JSON_LIMITS
from .settings import SettingsImportChanged
from .strict_post import _ENCRYPTED_VIEWS, _MARK_ROUTES, _SELECTION_ROUTES
from .views import ViewManagementError, ViewsImportChanged, _MISSING
from proxy_workbench.base.maintenance import DataBusy


class PostRoutesMixin:
    def _private_control_owner(self):
        """Only after allowed(). Bind an approval to one tab on the primary GUI."""
        session = self.headers.get('X-Workbench-Session')
        if not session or 'Authorization' in self.headers or not self._browser_request():
            return None
        app, server = self.app, self.server
        host = getattr(app, '_desktop_host', None)
        if (server.server_address != ('127.0.0.1', getattr(app, '_gui_port', None))
                or server.server_port != app._gui_port or app.instance_lock.closed
                or getattr(app, '_gateway_closing', False)
                or host is not None and (host.server is not server or host.app is not app or host._quitting)):
            return None
        if compare_digest(session, self._browser_pass(session[:32])):
            return session[:32]  # The tab nonce, never the reusable session proof.

    def _manage_views(self, payload=_MISSING):
        try:
            result = self.app.manage_views(payload)
        except ViewManagementError as exc:
            return self.respond(400 if exc.code == 'unsafe_view' else 409, dict(code=exc.code, error=str(exc)))
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
            return self.respond(400, dict(error='Проверьте параметры и сохранённый список представлений.'))
        except OSError:
            return self.respond(500, dict(error='Не удалось прочитать или сохранить представления.'))
        return self.respond(200, result)

    def do_POST(self):
        from .app import secrets
        bootstrap = self.path == '/api/session'
        if not self.allowed(auth=not bootstrap):
            self.discard_body()
            return
        if bootstrap:
            self.discard_body()
            if not self._browser_request():
                return self.respond(403, dict(error='Обновите страницу приложения.'))
            return self.respond(200, dict(session=self._browser_pass(secrets.token_hex(16))))
        try:
            path = urlsplit(self.path).path
            self.wait_for_start(path)
            if (path.startswith('/api/personal/') or path in _OWNER_JSON_LIMITS or path in ('/api/issue-report', '/api/source-proposal', '/api/redirect-review',
                    '/api/browser-groups', '/api/group-network-lab',
                    '/api/version-notice', '/api/eco', '/api/profile-gallery', '/api/group-ports',
                    '/api/gateway/connections', '/api/results/local-failures', '/api/results/local-explanation', '/api/quality/changes', '/api/check-plan', '/api/results/target-issues') or path in _MARK_ROUTES
                    or path in _SELECTION_ROUTES or path in _ENCRYPTED_VIEWS):
                return self._strict_post(path)
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= MAX_BODY:
                self.close_connection = True
                return self.respond(413, dict(error='Слишком большой запрос.'))
            payload = json.loads(self.rfile.read(length))
            if path == '/api/settings':
                return self.respond(200, self.app.save(payload))
            if path == '/api/settings/export':
                return self.respond(200, self.app.export_settings(payload))
            if path == '/api/settings/import-preview':
                return self.respond(200, self.app.settings_import(payload))
            if path == '/api/settings/import':
                try:
                    settings = self.app.settings_import(payload, apply=True)
                except SettingsImportChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
                return self.respond(200, settings)
            if path == '/api/start':
                return self.respond(200, self.app.start(payload))
            if path == '/api/sources/prune':
                return self.respond(200, self.app.prune_sources(payload))
            if path == '/api/collections':
                return self.respond(200, self.app.create_collection(payload))
            if path == '/api/collections/members':
                return self.respond(200, self.app.add_collection_members(payload))
            if path == '/api/collections/member-remove':
                return self.respond(200, self.app.remove_collection_member(payload))
            if path == '/api/service-catalog/apply':
                return self.respond(200, self.app.apply_service_set(payload))
            if path == '/api/service-catalog/save':
                return self.respond(200, self.app.save_service_set(payload))
            if path == '/api/service-catalog/delete':
                return self.respond(200, self.app.delete_service_set(payload))
            if path == '/api/service-catalog/update':
                return self.respond(200, self.app.update_service_set(payload))
            if path == '/api/sources/update':
                return self.respond(200, self.app.update_sources(payload))
            if path == '/api/sources/set':
                return self.respond(200, self.app.apply_set(payload))
            if path == '/api/sources/toggle':
                return self.respond(200, self.app.toggle_source(payload))
            if path == '/api/sources/select':
                return self.respond(200, self.app.select_source(payload))
            if path == '/api/sources/remove':
                return self.respond(200, self.app.remove_source(payload))
            if path == '/api/sources/recover':
                return self.respond(200, self.app.recover_source(payload))
            if path == '/api/sources/add':
                return self.respond(200, self.app.add_source_url(payload))
            if path in ('/api/sources/preview', '/api/sources/check'):
                return self.respond(200, self.app.preview_source(payload))
            if path == '/api/sources/exclude-scope':
                return self.respond(200, self.app.exclude_source_scope(payload))
            if path == '/api/sources/scope/clear':
                return self.respond(200, self.app.clear_scope_exclusions(payload))
            if path == '/api/sources/refresh':
                return self.respond(200, self.app.refresh_catalog(payload))
            if path == '/api/geoip/update':
                return self.respond(200, self.app.update_geo())
            if path == '/api/clear-data':
                return self.respond(200, self.app.clear_data())
            if path == '/api/stop':
                return self.respond(200, self.app.stop())
            if path == '/api/test-proxy':
                return self.respond(200, self.app.test_proxy(payload))
            if path == '/api/denylist/add':
                return self.respond(200, self.app.add_denylist(payload))
            if path == '/api/results/fresh-download':
                try:
                    fmt, content, count = self.app.current_results_file(payload)
                except CurrentResultsChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
                mime = {'txt': 'text/plain', 'csv': 'text/csv', 'json': 'application/json'}[fmt]
                return self.respond(200, content, mime + '; charset=utf-8',
                                    attachment=f'fresh-results.{fmt}', result_count=count)
            if path == '/api/results/recheck-queue':
                return self.respond(200, self.app.defer_recheck(payload))
            if path == '/api/results/bulk':
                return self.respond(200, self.app.bulk(payload))
            if path == '/api/annotations/export':
                return self.respond(200, self.app.export_annotations(payload))
            if path in ('/api/annotations/import-preview', '/api/annotations/import'):
                try:
                    value = self.app.import_annotations(payload, apply=path == '/api/annotations/import')
                except AnnotationChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
                except OSError:
                    return self.respond(500, dict(error='Не удалось сохранить пометки и историю.'))
                return self.respond(200, value)
            if path == '/api/annotations/edit':
                try:
                    return self.respond(200, self.app.edit_annotation(payload))
                except AnnotationChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
            if path == '/api/results/query':
                if not isinstance(payload, dict) or not isinstance(payload.get('query'), dict):
                    raise ValueError('Некорректные условия выборки.')
                return self.respond(200, self.app.results(self.app.query_of(payload['query'])))
            if path in ('/api/result-detail', '/api/result-history'):
                try:
                    result = self.app.exact_detail(payload, history_only=path == '/api/result-history')
                except MeasurementChanged as exc:
                    return self.respond(409, dict(code='measurement_changed', error=str(exc)))
                except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError):
                    return self.respond(400, dict(error='Проверьте параметры выбранного измерения.'))
                return self.respond(200, result)
            if path == '/api/results/target-health':
                return self._target_response(self.app.results_target_health, payload)
            if path == '/api/views':
                return self.respond(200, self.app.store_view(payload))
            if path == '/api/views/manage':
                return self._manage_views(payload)
            if path == '/api/views/compare':
                try:
                    result = self.app.compare_views(payload)
                except ViewManagementError as exc:
                    return self.respond(400 if exc.code == 'unsafe_view' else 409, dict(code=exc.code, error=str(exc)))
                except (ValueError, KeyError, TypeError, RecursionError, OverflowError, OSError):
                    return self.respond(400, dict(error='Проверьте выбранные представления.'))
                return self.respond(200, result)
            if path == '/api/views/export':
                return self.respond(200, self.app.export_views())
            if path in ('/api/views/import-preview', '/api/views/import'):
                try:
                    result = self.app.views_import(payload, apply=path == '/api/views/import')
                except ViewsImportChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
                except OSError:
                    return self.respond(500, dict(error='Не удалось записать представления. Проверьте доступ к папке data.'))
                return self.respond(200, result)
            if path == '/api/views/delete':
                return self.respond(200, self.app.delete_view(payload))
            if path in ('/api/history/undo-preview', '/api/history/undo'):
                try:
                    result = self.app.undo_history(payload, preview=path == '/api/history/undo-preview')
                except AnnotationChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
                return self.respond(200, result)
            if path == '/api/gateway/lan/preview':
                return self.respond(200, self.app.preview_gateway_lan())
            if path == '/api/gateway/lan':
                return self.respond(200, self.app.toggle_gateway_lan(payload))
            if path == '/api/gateway/profile':
                return self.respond(200, self.app.local_gateway_profile(payload))
            if path == '/api/gateway/recover':
                return self.respond(200, self.app.recover_gateway(payload))
            if path == '/api/gateway/start':
                return self.respond(200, self.app.start_gateway())
            if path == '/api/gateway/stop':
                return self.respond(200, self.app.stop_gateway())
            if path == '/api/gateway/password':
                return self.respond(200, self.app.new_gateway_password())
            if path == '/api/gateway/config':
                return self.respond(200, self.app.gateway_configure(payload))
            if path == '/api/api-keys':
                return self.respond(200, self.app.key_create(payload))
            if path == '/api/api-keys/list':
                return self.respond(200, self.app.keys_view(
                    {'admin_secret': str((payload or {}).get('admin_secret') or '')}))
            if path == '/api/api-keys/bootstrap':
                return self.respond(200, self.app.key_bootstrap(payload))
            if path == '/api/api-keys/action':
                return self.respond(200, self.app.key_action(payload))
            if path in ('/api/import/history/recovery-preview', '/api/import/history/recover'):
                from proxy_workbench.base.storage import db as schema
                from proxy_workbench.proxies.sources import import_history
                try:
                    result = self.app.recover_import(payload, apply=path.endswith('/recover'))
                except import_history.RecoveryConflict as exc:
                    return self.respond(409, dict(code=exc.code, error=str(exc)))
                except import_history.RecoveryInput as exc:
                    return self.respond(400, dict(error=str(exc)))
                except (ValueError, TypeError, KeyError, AttributeError, IndexError, RuntimeError,
                        OverflowError, sqlite3.Error, schema.DbError, OSError):
                    return self.respond(400, dict(error='Не удалось восстановить адреса. Проверьте отчёт импорта.'))
                return self.respond(200, result)
            if path == '/api/import/preview':
                from proxy_workbench.proxies.sources import importer
                try:
                    return self.respond(200, self.app.import_preview(payload))
                except importer.ImportProblem as exc:
                    if not payload.get('compact') and 'corrections' not in payload:
                        raise
                    # Parser messages can include a source name or a raw cell.
                    # Expose only a stable code and the adapter's own line number.
                    line = exc.detail.get('line')
                    message = 'Проверьте формат файла и сопоставление колонок.'
                    if exc.code == importer.CODE_SIZE:
                        message = 'Превышен допустимый размер импорта.'
                    elif exc.code == importer.CODE_FIELD:
                        message = 'Проверьте параметры импорта и исправленные адреса.'
                    error = dict(code=exc.code, error=message)
                    if type(line) is int and line > 0:
                        error.update(line=line, error=f'Строка {line}. Проверьте номер строки и новый адрес.')
                    return self.respond(400, error)
            if path in ('/api/import/issues', '/api/import/commit'):
                try:
                    result = (self.app.import_issues(payload) if path == '/api/import/issues'
                              else self.app.import_commit(payload))
                except ImportPreviewChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
                return self.respond(200, result)
            if path == '/api/pools/create':
                return self.respond(200, self.app.pool_create(payload))
            if path == '/api/pools/action':
                return self.respond(200, self.app.pool_action(payload))
            if path == '/api/schedules/action':
                return self.respond(200, self.app.schedule_action(payload))
            if path == '/api/diagnostics/bundle':
                return self.respond(200, self.app.diagnostics_bundle(payload))
            if path == '/api/jobs/action':
                return self.respond(200, self.app.job_action(payload))
            if path == '/api/desktop/action':
                return self.respond(200, self.app.desktop_action(payload))
            if path == '/api/maintenance/cleanup':
                return self.respond(200, self.app.cleanup_apply(payload))
            if path == '/api/maintenance/retention-preview':
                return self.respond(200, self.app.retention_preview_view(payload))
            if path == '/api/maintenance/retention':
                return self.respond(200, self.app.retention_apply(payload))
            if path == '/api/maintenance/backups':
                return self.respond(200, self.app.backups_view(payload))
            if path == '/api/maintenance/backup':
                return self.respond(200, self.app.backup_create())
            if path == '/api/maintenance/restore-preview':
                return self.respond(200, self.app.restore_preview_view(payload))
            if path == '/api/maintenance/restore':
                return self.respond(200, self.app.restore_apply(payload))
            if path == '/api/maintenance/data-path':
                return self.respond(200, self.app.data_path_migrate(payload))
            self.respond(404, dict(error='Не найдено.'))
        except (ValueError, KeyError, TypeError, AttributeError, IndexError,
                RecursionError, OverflowError) as exc:
            message = str(exc) if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError) else 'Проверьте поля настроек.'
            self.respond(400, dict(error=message))
        except DataBusy as exc:
            # A schedule or a finishing check holds the folder for a moment.
            self.respond(409, dict(code='busy', error=str(exc)))
        except loaded_errors(
                ('proxy_workbench.proxies.sources.importer', 'ImportProblem'),
                ('proxy_workbench.web.api.keys', 'ApiKeyError'),
                ('proxy_workbench.base.storage.db', 'DbError')) as exc:
            # The modules speak in stable codes; the page needs the sentence,
            # not the code, but it must never see a bare exception class.
            self.respond(400, dict(error=str(exc) or getattr(exc, 'code', '') or
                                   'Операция отклонена.'))
        except sqlite3.Error as exc:
            self.respond(400, dict(error='База данных занята другой операцией: %s' % exc))
        except OSError:
            self.respond(500, dict(error='Не удалось записать настройки. Проверьте доступ к папке data.'))
