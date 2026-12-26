"""Strict JSON requests, validation and route-specific errors."""
from __future__ import annotations

import base64
import json
import re
import sqlite3
from contextlib import closing, nullcontext, suppress

from .annotations import AnnotationChanged, _INVALID_MARKS, _MARKS_CHANGED
from .documents import loaded_errors
from .http import MAX_BODY
from .panels import _OWNER_JSON_LIMITS, _OWNER_PANELS
from .settings import _valid_target_list
from .views import ViewManagementError, ViewsImportChanged


_PLAN_FIELDS = ('targets', 'attempts', 'timeout', 'connect_timeout', 'max_bytes', 'min_success',
                'fail_fast', 'min_anonymity', 'anonymity', 'request_profile')
_TARGET_FIELDS = ('url', 'method', 'statuses', 'headers', 'contains', 'sha256', 'name')
_PLAN_ERRORS = (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, OverflowError)


def _invalid_plan(field=None, target=None):
    return dict(code='invalid_plan', error='Проверьте настройки сервисов и ограничения.', target=target, field=field)


def _plan_error_location(payload, base):
    """Isolate an invalid input using the same validator, never its exception text."""
    from .app import validate

    def rejected(**updates):
        try:
            validate(dict(base, **updates))
        except _PLAN_ERRORS:
            return True
        return False

    if rejected():
        return _invalid_plan()
    for field in _PLAN_FIELDS:
        if field != 'targets' and rejected(**{field: payload[field]}):
            return _invalid_plan(field)
    for index, target in enumerate(payload['targets']):
        if rejected(targets=[target]):
            for field in _TARGET_FIELDS:
                if field in target and rejected(targets=[dict(base['targets'][0], **{field: target[field]})]):
                    return _invalid_plan(field, index)
            return _invalid_plan('targets', index)
    return _invalid_plan()


_ENCRYPTED_VIEWS = {'/api/views/encrypted-preview': False, '/api/views/encrypted-import': True}
_MARK_ROUTES = {'/api/results/marks-preview': False, '/api/results/marks-apply': True}
_SELECTION_ROUTES = {'/api/collections/from-selection-preview': False, '/api/collections/from-selection': True}
_INVALID_SELECTION = 'Проверьте название коллекции, выбранные измерения и число адресов.'
_INVALID_TARGET_QUERY = 'Проверьте параметры диагностики сервисов.'


class StrictPostMixin:
    def _check_plan(self, payload):
        from proxy_workbench.proxies.checks import check_plan
        from .app import defaults, validate
        # Accept only the unsaved settings needed for a review. No access to
        # the user's source catalog, list of addresses or current job.
        if not isinstance(payload, dict) or payload.keys() - _PLAN_FIELDS:
            return self.respond(400, _invalid_plan())
        for field in _PLAN_FIELDS:
            if field not in payload:
                return self.respond(400, _invalid_plan(field))
        judge = payload['anonymity']
        if (not isinstance(judge, dict) or judge.keys() != {'judge_url'}
                or not isinstance(judge['judge_url'], str)):
            return self.respond(400, _invalid_plan('anonymity'))
        targets = payload['targets']
        if not _valid_target_list(targets):
            return self.respond(400, _invalid_plan('targets'))
        for index, target in enumerate(targets):
            if not isinstance(target, dict) or target.keys() - _TARGET_FIELDS:
                return self.respond(400, _invalid_plan('targets', index))
            if 'url' not in target:
                return self.respond(400, _invalid_plan('url', index))
        try:
            base = defaults()
            try:
                normalized = validate(dict(base, **payload))
            except _PLAN_ERRORS:
                return self.respond(400, _plan_error_location(payload, base))
            result = check_plan.review(normalized)
        except _PLAN_ERRORS:
            return self.respond(400, _invalid_plan())
        return self.respond(200, result)

    def _target_response(self, reader, payload):
        try:
            result = reader(payload)
        except ViewManagementError as exc:
            return self.respond(409, dict(code=exc.code, error=str(exc)))
        except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError):
            return self.respond(400, dict(error=_INVALID_TARGET_QUERY))
        return self.respond(200, result)

    def _encrypted_views(self, path, payload):
        from proxy_workbench.workspace import settings_transfer as transfer
        apply = _ENCRYPTED_VIEWS[path]
        fields = {'encrypted', 'password', 'selected'}
        if apply:
            fields.update(('preview_token', 'confirm'))
        invalid = dict(code='invalid_transfer', error='Invalid encrypted transfer.')
        if (self.path != path or type(payload) is not dict or set(payload) != fields
                or type(payload.get('encrypted')) is not str or type(payload.get('password')) is not str
                or not 12 <= len(payload['password']) <= 1024
                or apply and (payload['confirm'] is not True or type(payload['preview_token']) is not str)):
            return self.respond(400, invalid)
        encoded = payload['encrypted']
        if not 0 < len(encoded) <= 4 * ((transfer.MAX_JSON + transfer.OVERHEAD + 2) // 3):
            return self.respond(400, invalid)
        if not self.app._view_transfer.acquire(blocking=False):
            return self.respond(409, dict(code='transfer_busy', error='Transfer in progress.'))
        try:
            raw = base64.b64decode(encoded, validate=True)
            if base64.b64encode(raw).decode('ascii') != encoded:
                raise ValueError
            result = transfer.merge_views(self.app, raw, payload['password'], selected=payload['selected'],
                                          preview_token=payload.get('preview_token'), confirm=apply)
        except ViewsImportChanged:
            code, result = 409, dict(code='stale_preview', error='Review the selection again.')
        except (transfer.TransferError, ValueError, UnicodeError, TypeError, RecursionError, OverflowError):
            code, result = 400, invalid
        except (OSError, RuntimeError):
            code, result = 500, dict(code='transfer_failed', error='Could not import saved views.')
        else:
            code = 200
        finally:
            self.app._view_transfer.release()
        return self.respond(code, result)

    def _strict_post(self, path):
        # A duplicate field must never silently change the requested scope or edit.
        def unique_object(pairs):
            obj = dict(pairs)
            if len(obj) != len(pairs):
                raise ValueError
            return obj

        if path in _OWNER_JSON_LIMITS and (self.path != path or 'Transfer-Encoding' in self.headers
                or len(self.headers.get_all('Content-Length', [])) != 1
                or len(self.headers.get_all('Content-Type', [])) != 1
                or not re.fullmatch('[0-9]{1,10}', self.headers.get('Content-Length', ''))
                or self.headers.get_content_type() != 'application/json'):
            self.close_connection = True
            return self.respond(400, dict(code='invalid_request'))
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if path in _OWNER_JSON_LIMITS and length > _OWNER_JSON_LIMITS[path]:
                self.close_connection = True
                return self.respond(413, dict(code='invalid_request'))
            if length > (1024 if path in ('/api/gateway/connections', '/api/results/local-failures', '/api/results/local-explanation') else MAX_BODY):
                self.close_connection = True
                return self.respond(413, dict(error='Слишком большой запрос.'))
            if length <= 0:
                raise ValueError
            payload = json.loads(self.rfile.read(length), object_pairs_hook=unique_object)
            if (path == '/api/developer-export' and length > 16384
                    and (not isinstance(payload, dict) or payload.get('action') not in
                         ('omega-merge-plan', 'omega-merge-download'))):
                return self.respond(413, dict(code='invalid_request'))
        except (ValueError, RecursionError, OverflowError):
            self.close_connection = True
            if path in _OWNER_JSON_LIMITS or path in ('/api/source-proposal', '/api/redirect-review') or path in _ENCRYPTED_VIEWS:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            if path == '/api/check-plan':
                return self.respond(400, _invalid_plan())
            if path == '/api/results/target-issues':
                return self.respond(400, dict(error=_INVALID_TARGET_QUERY))
            if path in _MARK_ROUTES:
                return self.respond(400, dict(error=_INVALID_MARKS))
            if path in _SELECTION_ROUTES:
                return self.respond(400, dict(error=_INVALID_SELECTION))
            return self.respond(400, dict(error='Проверьте период и коллекцию.'))
        if path in _OWNER_PANELS:
            return self._owner_panel(path, payload)
        if path == '/api/page-from-countries':
            from proxy_workbench.base.maintenance import DataBusy
            from proxy_workbench.sites.regions import page_watch
            try:
                result = page_watch.action(self.app.data, payload)
            except DataBusy:
                return self.respond(409, dict(code='busy'))
            except (ValueError, TimeoutError) as exc:
                return self.respond(400, dict(code=str(exc) if str(exc) in ('watch_limit', 'lookup') else 'invalid_page'))
            except (OSError, sqlite3.Error, RuntimeError,
                    *loaded_errors(('proxy_workbench.base.storage.db', 'DbError'))):
                return self.respond(503, dict(code='unavailable'))
            return self.respond(200, result)
        if path == '/api/owner-archive':
            from proxy_workbench.sites import owner_fetch_har_series
            try:
                if type(payload) is dict and payload.get('mode') == 'replay':
                    response = owner_fetch_har_series.desktop_replay(payload)
                    media = response.headers['content-type']
                    name = {'application/json': 'response.json', 'text/plain': 'response.txt'}[media]
                    return self.respond(response.status_code, response.content, media, attachment=name, result_count=1)
                report = owner_fetch_har_series.desktop(payload)
            except Exception:
                # Decoding and validation errors can contain parts of a private recording.
                return self.respond(400, dict(code='invalid_archive'))
            return self.respond(200, report)
        if path == '/api/proposal-sample':
            try:
                reply = self.app.proposal_samples.action(self.app, payload)
            except Exception:
                return self.respond(409, dict(code='sample_unavailable'))
            return self.respond(200, reply)
        if path == '/api/network-trust':
            from proxy_workbench.network import trust_panel as network_trust_panel
            from proxy_workbench.vpn.exits import VpnError
            if self.app.vpn_preview is None:
                return self.respond(404, dict(code='disabled'))
            try:
                reply = network_trust_panel.action(self.app, payload)
            except VpnError as exc:
                return self.respond(400 if exc.code == 'invalid_request' else 409, dict(code=exc.code))
            except Exception:
                return self.respond(503, dict(code='unavailable'))
            return self.respond(200, reply)
        if path in ('/api/allowlist-from-usage', '/api/attempt-report'):
            from proxy_workbench.gateway.allowlist import from_usage as allowlist_from_usage
            from proxy_workbench.reports import attempt_report
            service = allowlist_from_usage if path == '/api/allowlist-from-usage' else attempt_report
            try:
                reply = service.action(self.app, payload)
            except (allowlist_from_usage.UsageError, attempt_report.ReportError) as exc:
                status = 409 if exc.code in ('gateway_changed', 'gateway_unavailable', 'measurement_unavailable') else 400
                return self.respond(status, dict(code=exc.code))
            except Exception:
                return self.respond(503, dict(code='unavailable'))
            return self.respond(200, reply)
        if path in ('/api/region-options', '/api/developer-export'):
            from proxy_workbench.integrations.dev import export as developer_export
            from proxy_workbench.sites.regions import options as region_options
            service = region_options if path == '/api/region-options' else developer_export
            try:
                reply = service.action(self.app, payload)
            except (region_options.PresetError, developer_export.DeveloperExportError) as exc:
                status = 409 if exc.code in ('revision_changed', 'gateway_unavailable') else 400
                return self.respond(status, dict(code=exc.code))
            except Exception:
                return self.respond(503, dict(code='unavailable'))
            return self.respond(200, reply)
        if path == '/api/vpn-lab':
            from proxy_workbench.vpn.lab_runtime import Busy
            lab = getattr(self.app, 'vpn_lab', None)
            if lab is None:
                return self.respond(404, dict(code='disabled'))
            try:
                reply = lab.action(payload)
            except ValueError:
                return self.respond(400, dict(code='invalid_request'))
            except Busy:
                return self.respond(409, dict(code='invalid_transition'))
            except Exception:
                return self.respond(503, dict(code='guest_unconfirmed'))
            return self.respond(200, reply)
        if path == '/api/system-proxy':
            from proxy_workbench.network.system_proxy import ProxyError
            if getattr(self.app, 'system_proxy', None) is None:
                return self.respond(404, dict(code='disabled'))
            try:
                reply = self.app.system_proxy_action(payload)
            except ValueError:
                return self.respond(400, dict(code='invalid_request'))
            except ProxyError as exc:
                return self.respond(409, dict(code=str(exc)))
            except Exception:
                return self.respond(503, dict(code='switch_failed'))
            return self.respond(200, reply)
        if path == '/api/fetch':
            from proxy_workbench.sites.owner_fetch import OwnerFetchError
            if self.app.owner_fetch is None:
                return self.respond(404, dict(code='disabled'))
            try:
                reply, retry_after = self.app.owner_fetch.submit_http(payload, self.app.groups)
            except OwnerFetchError as exc:
                status = {'invalid_request':400, 'scope_refused':403, 'busy':409,
                          'group_changed':409, 'group_unavailable':409, 'service_pause':429,
                          'timeout':504, 'signer_unavailable':503, 'pause_unavailable':503}.get(exc.code, 502)
                error = dict(code=exc.code)
                if exc.attempts is not None:
                    error['attempts'] = exc.attempts
                if exc.failover_used is not None:
                    error['failover_used'] = exc.failover_used
                return self.respond(status, error, retry_after=exc.retry_after)
            except Exception:
                return self.respond(502, dict(code='fetch_failed'))
            route = None
            if payload.get('route_headers') is True and 'observed_proxy' in reply:
                # The tunnel and the peer IP have already been normalized by
                # the signed-fetch handler before creating this receipt.
                route = reply.pop('observed_proxy'), reply.get('exit_ip')
            return self.respond(200, reply, retry_after=retry_after, fetch_route=route)
        if path in ('/api/browser-groups', '/api/group-network-lab'):
            from proxy_workbench.gateway import browser_groups, group_network_lab, group_ports
            if self.path != path or type(payload) is not dict:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            try:
                if path == '/api/group-network-lab':
                    result = self.app.group_network_lab().desktop(payload)
                elif payload == {'action': 'list'}:
                    result = dict(groups=browser_groups.selections(self.app.groups(), labels=True))
                elif (payload.get('action') == 'export' and 'selection' in payload
                      and not set(payload) - {'action', 'selection', 'include_exit'}
                      and type(payload.get('include_exit', False)) is bool):
                    result = browser_groups.document(self.app.groups(), payload['selection'],
                                                     include_exit=payload.get('include_exit', False))
                else:
                    return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            except (browser_groups.BrowserGroupsError, group_ports.GroupPortError,
                    group_network_lab.GroupNetworkLabError) as exc:
                return self.respond(400, dict(code=exc.code, error='Group operation unavailable.'))
            except (OSError, sqlite3.Error, RuntimeError, TypeError, ValueError, OverflowError):
                return self.respond(409, dict(code='unavailable', error='Refresh the selected group.'))
            return self.respond(200, result)
        if path == '/api/redirect-review':
            from proxy_workbench.sites.regions import redirect_report
            if self.path != path or not self.app._redirect_review.acquire(blocking=False):
                return self.respond(400, dict(code='invalid_request', error='Cannot compare these files.'))
            try:
                result = redirect_report.desktop(payload)
            except (TypeError, ValueError, RecursionError, OverflowError) as exc:
                # The input may contain private cookies and URLs. Only fixed
                # parser codes may leave this process, never exception text.
                code = exc.args[0] if exc.args and type(exc.args[0]) is str else None
                if code not in redirect_report.DESKTOP_ERRORS:
                    code = 'invalid_request'
                status, result = 400, dict(code=code, error='Cannot compare these files.')
            else:
                status = 200
            finally:
                # A client can submit the next comparison as soon as it
                # receives the response, including after an invalid file.
                self.app._redirect_review.release()
            return self.respond(status, result)
        if path in _ENCRYPTED_VIEWS:
            return self._encrypted_views(path, payload)
        if path == '/api/results/service-evidence':
            from proxy_workbench.proxies.health import local_failures, combined as target_health_combined
            try:
                conn = self.app.read_connection()
                with closing(conn) if conn is not None else nullcontext():
                    result = target_health_combined.desktop(conn, payload)
            except local_failures.LocalFailureError as exc:
                return self.respond(400 if exc.code in ('invalid_request', 'invalid_evidence') else 409,
                                    dict(code=exc.code))
            except Exception:
                # Never return a parser message, file content or database path.
                return self.respond(409, dict(code='job_unavailable'))
            return self.respond(200, result)
        if path == '/api/results/direct-control':
            from proxy_workbench.proxies.health.local_failures import LocalFailureError
            try:
                if type(payload) is dict and payload.get('action') in ('preview_private', 'run_private'):
                    from proxy_workbench.proxies.own.search import service_control as private_service_control
                    reply = private_service_control.desktop(self.app, payload, self._private_control_owner)
                else:
                    reply = self.app.direct_control.action(self.app, payload)
            except LocalFailureError as exc:
                if exc.code == 'session_required':
                    return self.respond(403, dict(code=exc.code))
                return self.respond(400 if exc.code == 'invalid_request' else 409, dict(code=exc.code))
            except Exception:
                return self.respond(503, dict(code='control_unavailable'))
            return self.respond(200, reply)
        if path == '/api/results/local-explanation':
            from proxy_workbench.reports import local_explanation
            from proxy_workbench.proxies.health import local_failures
            # This route accepts only an existing saved attempt. It cannot
            # choose a binary, supply a prompt or include a free-form reason.
            if (self.path != path or type(payload) is not dict
                    or set(payload) not in ({'job_id', 'item', 'attempt', 'lang'},
                                            {'job_id', 'item', 'attempt', 'lang', 'backend', 'model'})
                    or ('backend' in payload and (payload['backend'] != 'ollama'
                        or not isinstance(payload['model'], str)
                        or not local_explanation.valid_ollama_model(payload['model'])))
                    or payload['lang'] not in ('en', 'ru')):
                return self.respond(400, dict(code='invalid_request', error='Invalid request.'))
            if not self.app._local_explanation.acquire(blocking=False):
                return self.respond(409, dict(code='explanation_busy', error='An explanation is in progress.'))
            try:
                lang = payload.pop('lang')
                engine = {k: payload.pop(k) for k in ('backend', 'model') if k in payload}
                conn = self.app.read_connection()
                with closing(conn) if conn is not None else nullcontext():
                    attempt = local_failures.explain(conn, payload)
                # The read snapshot is closed before any model can start.
                evidence = local_explanation.from_saved_attempt(attempt)
                if evidence is None:
                    status, result = 409, dict(code='attempt_unavailable', error='No supported failure.')
                else:
                    code, category = evidence
                    result = local_explanation.desktop(
                        dict(action='explain', code=code, category=category, lang=lang, **engine)
                    )
                    status = 200
            except local_failures.LocalFailureError as exc:
                status = 400 if exc.code == 'invalid_request' else 409
                result = dict(code=exc.code, error='Check result unavailable.')
            except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError, OverflowError):
                status, result = 409, dict(code='explanation_unavailable', error='Explanation unavailable.')
            finally:
                self.app._local_explanation.release()
            return self.respond(status, result)
        if path == '/api/results/local-failures':
            from proxy_workbench.proxies.health import local_failures
            if self.path != path or type(payload) is not dict:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            try:
                if 'digest' in payload:
                    from proxy_workbench.proxies.own.search import service_control as private_service_control
                    from proxy_workbench.proxies.health import digest as target_health_digest
                    owner = self._private_control_owner()
                    if not owner:
                        return self.respond(200, target_health_digest.desktop(self.app.data, payload, owner=False))
                    private_service_control.forget_preview(self.app, owner)
                    return self.respond(200, target_health_digest.desktop(self.app.data, payload))
                conn = self.app.read_connection()
                with closing(conn) if conn is not None else nullcontext():
                    if 'batch' in payload:
                        from proxy_workbench.proxies.health import batch as target_health_batch
                        data = target_health_batch.desktop(conn, payload)
                    elif 'recovery' in payload:
                        data = local_failures.recovery(conn, payload)
                    elif 'item' in payload or 'attempt' in payload:
                        data = local_failures.explain(conn, payload)
                    elif payload:
                        data = local_failures.build(conn, payload)
                    else:
                        data = local_failures.recent(conn)
            except local_failures.LocalFailureError as exc:
                return self.respond(400 if exc.code == 'invalid_request' else 409,
                                    dict(error='Check results unavailable.', code=exc.code))
            except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError, OverflowError):
                return self.respond(409, dict(error='Check results unavailable.', code='job_unavailable'))
            return self.respond(200, data)
        if path == '/api/gateway/connections':
            if self.path != path or type(payload) is not dict:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            try:
                result = self.app.gateway_connections(payload)
            except ValueError:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            except (OSError, RuntimeError):
                return self.respond(503, dict(error='Gateway unavailable.', code='unavailable'))
            return self.respond(200, result)
        if path in ('/api/issue-report', '/api/source-proposal', '/api/version-notice', '/api/eco', '/api/profile-gallery', '/api/gallery-bundle', '/api/group-ports'):
            if self.path != path or type(payload) is not dict:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            if path == '/api/source-proposal':
                from proxy_workbench.reports import issue_report
                try:
                    result = issue_report.source_proposal(self.app, payload)
                except ValueError:
                    return self.respond(400, dict(error='Invalid public source.', code='invalid_source'))
                except Exception:
                    # The transport exception can carry a private URL or a path.
                    return self.respond(503, dict(error='Preview unavailable.', code='unavailable'))
                return self.respond(200, result)
            if path in ('/api/profile-gallery', '/api/gallery-bundle'):
                from proxy_workbench.integrations.gallery import bundle as gallery_bundle, profiles as profile_gallery
                try:
                    service = gallery_bundle if path == '/api/gallery-bundle' else profile_gallery
                    result = service.desktop(self.app, payload)
                except profile_gallery.GalleryError as exc:
                    code = {profile_gallery.E_GALLERY_CONFIRM: 'changed',
                            profile_gallery.E_GALLERY_SHADOW: 'conflict'}.get(exc.code, 'invalid_request')
                    return self.respond(400 if code == 'invalid_request' else 409,
                                        dict(error='Profile not installed.', code=code))
                except (ValueError, sqlite3.Error, RuntimeError, OSError,
                        *loaded_errors(('proxy_workbench.base.storage.db', 'DbError'))):
                    return self.respond(409, dict(error='Profile unavailable.', code='unavailable'))
                return self.respond(200, result)
            if path == '/api/group-ports':
                from proxy_workbench.gateway import group_ports
                try:
                    result = self.app.groups().action(payload, include_dns=True)
                except group_ports.GroupPortError as exc:
                    return self.respond(400, dict(error='Group port request failed.', code=exc.code))
                return self.respond(200, result)
            if path == '/api/eco':
                from proxy_workbench.proxies.jobs import eco
                try:
                    result = eco.action(self.app, payload)
                except ValueError:
                    return self.respond(400, dict(error='Invalid power settings.', code='invalid_request'))
                return self.respond(200, result)
            if path == '/api/issue-report':
                from proxy_workbench.reports import issue_report
                if payload:
                    return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
                return self.respond(200, issue_report.preview(self.app))
            try:
                reply = self.app.version_notice.action(payload)
            except ValueError:
                return self.respond(400, dict(error='Invalid update settings.', code='invalid_request'))
            return self.respond(200, reply)
        if path.startswith('/api/personal/'):
            if self.path != path:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            from proxy_workbench.proxies.own import desk as personal
            try:
                if path == '/api/personal/vpn-session':
                    if (self.server.server_address[0] != '127.0.0.1'
                            or not self._browser_request() or 'X-Workbench-Session' not in self.headers):
                        return self.respond(403, dict(code='session_required'))
                    if (not isinstance(payload, dict) or set(payload) != {'action', 'confirm'}
                            or payload['action'] != 'enable' or payload['confirm'] is not True):
                        return self.respond(400, dict(code='invalid_request'))
                    with self.app._vpn_session_lock:
                        enable = self.app._vpn_session_start
                        if enable is None:
                            return self.respond(404, dict(code='disabled'))
                        if not enable():
                            return self.respond(409, dict(code='unavailable'))
                    return self.respond(200, dict(enabled=True, tunnel=False))
                if path == '/api/personal/vpn-preview':
                    if (type(payload) is dict and payload.get('action') == 'check-mac-apps'
                            and (self.server.server_address[0] != '127.0.0.1' or not self._browser_request()
                                 or 'X-Workbench-Session' not in self.headers)):
                        return self.respond(403, dict(code='session_required'))
                    if self.app.vpn_preview is None:
                        return self.respond(404, dict(code='unavailable'))
                    result = self.app.vpn_preview.action(payload)
                elif path == '/api/personal/corporate-pac':
                    if self.server.server_address[0] != '127.0.0.1':
                        return self.respond(404, dict(code='disabled'))
                    from proxy_workbench.network.corporate import pac_port as corporate_pac_port
                    result = corporate_pac_port.action(self.app.personal, payload)
                elif path == '/api/personal/dns-gateway':
                    if self.server.server_address[0] != '127.0.0.1':
                        return self.respond(404, dict(code='disabled'))
                    from proxy_workbench.network.dns import gateway_desktop as dns_gateway_desktop
                    result = dns_gateway_desktop.action(self.app.personal, payload)
                elif path == '/api/personal/provider-allowlist':
                    if self.server.server_address[0] != '127.0.0.1':
                        return self.respond(404, dict(code='disabled'))
                    result = self.app.home_maintenance.action(payload)
                elif path == '/api/personal/provider-replacement':
                    from proxy_workbench.proxies.providers import replacement as provider_replacement
                    result = provider_replacement.desktop(self.app.data, payload)
                    if payload.get('action') in ('schedule-save', 'schedule-stop', 'schedule-run'):
                        self.app.replacement_schedule.refresh()
                elif (path == '/api/personal/purchase-history' and type(payload) is dict
                      and (payload.get('network_type') or payload.get('public_overlap') is True)):
                    asn = self.app.asn() if payload.get('network_type') else None
                    conn = None
                    if payload.get('public_overlap') is True:
                        with suppress(sqlite3.Error, OSError):
                            conn = self.app.read_connection()
                    with closing(conn) if conn is not None else nullcontext():
                        result = self.app.personal.handle('purchase-history', payload, public_conn=conn,
                                                          asn_lookup=asn.lookup if asn else None)
                elif path == '/api/personal/network-inventory':
                    # Use one private inventory snapshot. The ordinary list and
                    # the aggregate networks report do not expose these rows.
                    from proxy_workbench.network import overlap as network_overlap
                    if type(payload) is not dict or payload:
                        raise personal.PersonalError('invalid_request')
                    result = self.app.personal.handle('list', {})
                    items = result['items']
                    report = network_overlap.inventory(items, self.app.asn())
                    rows = report['rows']
                    if report['truncated'] or len(rows) != len(items):
                        raise personal.PersonalError('unavailable')
                    for item, network in zip(items, rows):
                        if any(item[k] != network[k] for k in ('id', 'revision', 'storage')):
                            raise personal.PersonalError('unavailable')
                        item['network'] = {k: network[k] for k in ('prefix', 'asn', 'shared', 'passed', 'checks')}
                    result['network_inventory'] = True
                elif path == '/api/personal/networks':
                    from proxy_workbench.network import overlap as network_overlap
                    if type(payload) is not dict or set(payload) - {'outcomes'} or type(payload.get('outcomes', False)) is not bool:
                        raise personal.PersonalError('invalid_request')
                    items = self.app.personal.handle('list', {})['items']
                    result = network_overlap.report(items, self.app.asn(), outcomes=payload.get('outcomes', False))
                else:
                    result = self.app.personal.handle(path.removeprefix('/api/personal/'), payload)
                    if path == '/api/personal/vault-lock' and self.app.vpn_preview is not None:
                        from proxy_workbench.vpn.wake import interrupt
                        interrupt(self.app, 'vault-lock')
            except personal.PersonalError as exc:
                reply = dict(error='Cannot complete this operation.', code=exc.code)
                retry = getattr(exc, 'retry_at', None)
                if exc.code == 'provider_rate' and type(retry) in (int, float) and 0 < retry <= 253402300799:
                    reply['retry_at'] = retry
                return self.respond(409 if exc.code in ('busy', 'preview_expired', 'stale_trial') else 400, reply)
            except Exception:
                # Vault, transport and parser exceptions may contain credentials.
                return self.respond(409, dict(error='Private list unavailable.', code='unavailable'))
            return self.respond(200, result)
        if path == '/api/check-plan':
            return self._check_plan(payload)
        if path == '/api/results/target-issues':
            return self._target_response(self.app.results_target_issues, payload)
        if path in _SELECTION_ROUTES:
            from proxy_workbench.proxies.own.search import selection_collection
            try:
                result = self.app.collection_from_selection(payload, apply=_SELECTION_ROUTES[path])
            except selection_collection.InvalidSelection:
                return self.respond(400, dict(error=_INVALID_SELECTION))
            except selection_collection.Conflict as exc:
                return self.respond(409, dict(code=exc.code, error=str(exc)))
            except (ViewManagementError, json.JSONDecodeError, UnicodeError, KeyError, TypeError,
                    AttributeError, IndexError, OverflowError, RecursionError):
                error = selection_collection.Conflict()
                return self.respond(409, dict(code=error.code, error=str(error)))
            except (ValueError, RuntimeError, sqlite3.Error, OSError,
                    *loaded_errors(('proxy_workbench.base.storage.db', 'DbError'))):
                return self.respond(500, dict(error='Не удалось прочитать базу или сохранить коллекцию. '
                                                    'Проверьте доступ к базе и повторите попытку.'))
            return self.respond(200, result)
        if path in _MARK_ROUTES:
            try:
                result = self.app.results_marks(payload, apply=_MARK_ROUTES[path])
            except (AnnotationChanged,
                    *loaded_errors(('proxy_workbench.proxies.results.mark_scope', 'ScopeChanged'))):
                return self.respond(409, dict(code='marks_changed', error=_MARKS_CHANGED))
            except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, OverflowError):
                return self.respond(400, dict(error=_INVALID_MARKS))
            except (OSError, sqlite3.Error,
                    *loaded_errors(('proxy_workbench.base.storage.db', 'DbError'))):
                return self.respond(500, dict(error='Не удалось прочитать результаты или сохранить пометки и историю.'))
            return self.respond(200, result)
        from proxy_workbench.proxies.results import quality
        try:
            result = quality.changes(self.app, payload)
        except quality.InvalidSelection as exc:
            return self.respond(400, dict(error=str(exc)))
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, sqlite3.Error,
                OSError, RecursionError, OverflowError):
            error = ViewManagementError('snapshot_unavailable')
            return self.respond(409, dict(code=error.code, error=str(error)))
        return self.respond(200, result)
