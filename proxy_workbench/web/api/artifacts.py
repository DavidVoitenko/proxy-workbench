"""Create and serve export artifacts from a permitted, recorded generation."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from . import v1 as apiv1
from proxy_workbench.proxies.export import programs, service as exportsvc
from .collections import _close, _endpoint_values, schema_public_collection
from proxy_workbench.base.i18n import tr


#: The file of a snapshot artifact that answers a requested ``format``.  The
#: artifact always carries the whole set; the format only names the one the
#: caller will download, so an unknown name is a refusal rather than a silent
#: "here is something else".
EXPORT_FORMAT_FILES = {
    'json': 'ranked.json',
    'txt': 'proxies.txt',
    'csv': 'ranked.csv',
    'pac': 'proxy.pac',
    'clash': 'clash.yaml',
    'singbox': 'singbox.json',
    **{key: programs.resolve_program(key).filename for key in programs.PROGRAM_FORMAT_KEYS},
}


#: The content type each file of an artifact is served with.  The download route
#: is a raw body, and a redaction rule that cannot tell JSON from text cannot be
#: applied to it, so the file names its own type here.
ARTIFACT_CONTENT_TYPES = {
    'ranked.json': 'application/json; charset=utf-8',
    'singbox.json': 'application/json; charset=utf-8',
    'ranked.csv': 'text/csv; charset=utf-8',
    'proxy.pac': 'application/x-ns-proxy-autoconfig; charset=utf-8',
    'clash.yaml': 'text/yaml; charset=utf-8',
    **{spec.filename: spec.content_type for spec in programs.PROGRAM_SPECS},
}


def _program_rows(directory, *, recorded=None):
    """Derive program files only from the generation's own ranked rows."""
    target = directory / 'ranked.json'
    try:
        if not target.is_file() or target.resolve().parent != directory.resolve():
            raise ValueError
        data = target.read_bytes()
        if recorded is not None:
            entry = recorded.get('ranked.json')
            if not isinstance(entry, dict) or hashlib.sha256(data).hexdigest() != entry.get('sha256'):
                raise ValueError
        rows = json.loads(data)
        if not isinstance(rows, list):
            raise ValueError
        return rows
    except (OSError, ValueError):
        raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'name': 'ranked.json'}) from None


def _artifact_content_type(name):
    return ARTIFACT_CONTENT_TYPES.get(name, 'text/plain; charset=utf-8')


def _artifact_is_secret(directory, name):
    """Whether this generation was cut with credential references in it.

    ``status.json`` of the *generation* is the artifact's own record, not the
    mutable convenience copy in the exports root, so a later publication cannot
    change the answer for an artifact that is already on disk.
    """
    try:
        status = json.loads((directory / 'status.json').read_text(encoding='utf-8'))
    except (OSError, ValueError, UnicodeError):
        return False
    return str(status.get('credentials') or 'redact') != exportsvc.CREDENTIALS_REDACT


class ArtifactOperationsMixin:
    """Export creation, metadata and scope-checked downloads."""

    def _guarded_artifact(self, call, artifact_id):
        """The artifact, but only when the key's scope names its collection.

        The three artifact reads declared no ``scope=`` on their routes and looked
        the row up by primary key alone, so a key restricted to collection A read
        and downloaded the artifact of collection B.  The backstop guard could not
        catch it: it inspects the top level of the answer, and these operations
        return ``{"item": {...}}`` (F29, acceptance 5).
        """
        artifact = self._artifact(artifact_id)
        if not self._guard_objects([artifact], call, 'collection_id', 'collections'):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': artifact_id},
                                 action=apiv1.tr('объект вне scope ключа',
                                                  'the object is outside the key scope'))
        return artifact

    def _op_exports_status(self, call):
        return {'item': self._guarded_artifact(call, call.params.get('id'))}

    def _op_exports_compatibility(self, call):
        artifact = self._guarded_artifact(call, call.params.get('id'))
        return {'item': dict(artifact, compat=self._compat_of(artifact))}

    def _compat_of(self, artifact):
        """The report that the export wrote into the status of its own generation."""
        generation = str(artifact.get('generation') or '')
        if not exportsvc.GENERATION_PATTERN.fullmatch(generation):
            return {}
        try:
            status = json.loads((self.exports.directory / 'generations' / generation / 'status.json')
                                .read_text(encoding='utf-8'))
            return dict(status.get('compat') or {})
        except (OSError, ValueError, TypeError, AttributeError):
            return {}

    def _op_exports_download(self, call):
        """Serve one file of a recorded artifact, and only that file.

        ``export_artifact`` (migration 11) records the *generation*, not a
        directory, so the directory is derived from the generation the export
        published.  Reading ``artifact['directory']`` here raised a ``KeyError``
        and the download answered 500 for every artifact the API had just
        written. Only recorded files and program views of a verified
        recorded ranking are available.
        """
        artifact = self._guarded_artifact(call, call.params.get('id'))
        generation = str(artifact.get('generation') or '')
        if not generation or not exportsvc.GENERATION_PATTERN.fullmatch(generation):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                 details={'id': call.params.get('id'), 'reason': 'no generation'})
        directory = self.exports.directory / 'generations' / generation
        name = str(call.params.get('name') or '')
        recorded = (artifact.get('manifest_json') or {})
        if name not in recorded:
            if name in programs.PROGRAM_FILENAMES and 'ranked.json' in recorded:
                rows = _program_rows(directory, recorded=recorded)
                res = programs.render_program_by_filename(name, rows)
                return {'data': res.content.encode('utf-8'), 'filename': res.filename,
                        'content_type': res.content_type, 'secrets': _artifact_is_secret(directory, name)}
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                 details={'name': name, 'files': sorted(recorded)})
        target = directory / name
        if not target.is_file() or target.resolve().parent != directory.resolve():
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'name': name})
        return {'data': target.read_bytes(), 'filename': target.name,
                'content_type': _artifact_content_type(name),
                # The generation's own status records whether the artifact was
                # cut with credential references in it.  A redacted identity (a
                # subscription, the legacy token) is refused such an artifact by
                # ``apiv1`` instead of receiving bytes it may not read.
                'secrets': _artifact_is_secret(directory, name)}

    def _op_exports_create(self, call):
        """Create an export artifact, through the engine's own export path.

        This route used to answer 409 and tell the caller to use the GUI or the
        CLI, which left the key the bootstrap hands out unable to finish a
        check without a manual step.  An administrator with a key must be able
        to import, check, read and export without leaving the API.

        Only ``proxytool.export`` builds a generation, and only it decides
        whether the active pointer moves: ``kind='published'`` publishes,
        ``kind='selection'`` and ``kind='diagnostic'`` are separate artifacts
        that never touch the active pool.
        """
        from proxy_workbench.proxies.checks import engine

        def action(workbench):
            body = call.body or {}
            kind = str(body.get('kind') or 'published')
            if kind not in exportsvc.ARTIFACT_KINDS:
                raise apiv1.field_error('kind', tr(
                    f'вид артефакта: {", ".join(exportsvc.ARTIFACT_KINDS)}',
                    f'artifact kind: {", ".join(exportsvc.ARTIFACT_KINDS)}'))
            conn = workbench.conn
            profile = str(body.get('profile_id') or self.published_profile_id())
            if not conn.execute('SELECT 1 FROM profiles WHERE id=?', (profile,)).fetchone():
                if body.get('profile_id'):
                    # Results of another profile are not what was asked for.
                    raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                         details={'field': 'profile_id', 'profile_id': profile})
                row = conn.execute('SELECT id FROM profiles ORDER BY created_at DESC LIMIT 1').fetchone()
                if row is None:
                    raise apiv1.ApiError(
                        'E_STATE_NO_SNAPSHOT', status=409,
                        details={'reason': 'no check profile has been measured yet'},
                        action=tr('запустите проверку, затем повторите экспорт',
                                  'run a check, then export again'))
                profile = str(row[0])
            collection = str(body.get('collection_id') or schema_public_collection())
            apiv1.require_scope(call.principal, 'collection', collection)
            # ``endpoint_ids`` is the selection: named endpoints become a
            # ``kind='selection'`` artifact that never moves the active pool.
            chosen = _endpoint_values(body)
            if chosen and kind == 'published':
                kind = 'selection'
            selection = self._canonical_selection(workbench, chosen) if chosen else None
            if kind == 'selection' and selection is None:
                # It used to publish the whole list and replace the active one.
                raise apiv1.field_error(
                    'endpoint_ids', tr('для выборки нужны адреса', 'a selection needs addresses'),
                    action=tr('назовите до 1000 адресов или укажите kind=published для всего списка',
                              'name up to 1000 addresses, or send kind=published for the whole list'))
            client_target = str(body.get('format') or '') or None
            # `include_secrets` asks for credential *references*, never values: the
            # mode name is `reference`, and it was `include` -- a value outside
            # `CREDENTIALS_MODES`, so `ExportOptions` refused the request after the
            # `export.secret` check had already passed and the caller saw a 500
            # instead of an artifact.
            wants_secrets = bool(body.get('include_secrets'))
            report = engine.export(
                conn, profile, workbench.data / 'exports',
                collection_id=collection,
                profile_revision=int(body.get('profile_revision') or 1),
                allowed_proxies=selection,
                diagnostic=kind == 'diagnostic',
                credentials=(exportsvc.CREDENTIALS_REFERENCE if wants_secrets
                             else exportsvc.CREDENTIALS_REDACT),
                secret_grant=exportsvc.SecretGrant(
                    allowed=wants_secrets, issued_by=call.principal.key_id
                    if call.principal is not None else None) if wants_secrets else None,
                active_profile_path=None if kind == 'selection' else workbench.data / 'last-profile.txt')
            written = list(report.get('files') or ())
            spec = programs.resolve_program(client_target)
            if client_target and spec is None:
                wanted = EXPORT_FORMAT_FILES.get(client_target)
                if wanted is None or wanted not in written:
                    raise apiv1.ApiError(
                        'E_VALIDATION_FIELD', status=400,
                        details={'format': client_target, 'file': wanted, 'files': written},
                        action=tr('выберите формат из написанных в артефакте',
                                   'choose a format that the artifact carries'))
            answer = {key: report[key] for key in ('kind', 'generation', 'state', 'stop_reason',
                                                   'state_detail', 'exported', 'valid_until',
                                                   'expires_at', 'max_age_seconds', 'complete',
                                                   'files', 'directory', 'collection_id',
                                                   'profile', 'profile_revision', 'compat')
                      if key in report}
            answer['format'] = client_target or 'txt'
            answer['file'] = EXPORT_FORMAT_FILES.get(client_target or 'txt')
            if spec is not None:
                rows = _program_rows(Path(report['directory']))
                answer['program_export'] = programs.render_program(client_target, rows).meta()
            answer['artifact_id'] = self._artifact_id_of(report)
            answer['job_id'] = self._record_job(workbench, f'export:{kind}', collection,
                                                int(report.get('exported') or 0))
            return answer
        return self._with_workbench(action)

    def _canonical_selection(self, workbench, values):
        """Endpoint ids or canonical addresses as canonical addresses.

        Object-level scope is checked by the route guard before this runs, so a
        caller cannot name an endpoint outside its collections and get it
        exported under someone else's scope.
        """
        conn = workbench.conn
        resolved = []
        for value in values:
            row = conn.execute('SELECT canonical FROM endpoints WHERE id=? OR canonical=?',
                               (value, value)).fetchone()
            if row is not None:
                resolved.append(str(row[0]))
        if not resolved:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                 details={'endpoint_ids': values[:20]},
                                 action=tr('укажите существующие адреса', 'name existing endpoints'))
        return resolved

    def _artifact_id_of(self, report):
        """The ``export_artifact`` row the export just recorded, if it is there."""
        conn = self.connection()
        try:
            row = conn.execute('SELECT id FROM export_artifact WHERE generation=? ORDER BY published_at DESC '
                               'LIMIT 1', (report.get('generation'),)).fetchone() if conn is not None else None
        except sqlite3.Error:
            row = None
        finally:
            _close(conn)
        return str(row[0]) if row is not None else None

    def _artifact(self, artifact_id):
        conn = self.connection()
        try:
            row = conn.execute('SELECT * FROM export_artifact WHERE id=?',
                               (artifact_id,)).fetchone() if conn is not None else None
        except sqlite3.Error:
            row = None
        finally:
            if conn is not None:
                conn.close()
        if row is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': artifact_id})
        item = dict(row)
        try:
            item['manifest_json'] = json.loads(item.get('manifest_json') or '{}')
        except (TypeError, ValueError):
            item['manifest_json'] = {}
        return item
