"""Gateway bindings and revisioned configuration for the control API."""
from __future__ import annotations

import json
import socket
import sqlite3
import threading

from . import v1 as apiv1
from proxy_workbench.proxies.checks import engine as proxytool
from .collections import _close
from .service import _scope_values, is_loopback
from proxy_workbench.base.i18n import tr


_GATEWAY_CONFIG_LOCK = threading.Lock()


def _answers(host, port, transports):
    """Whether a proxy listens at this address of this computer now. No destination is sent."""
    host = {'0.0.0.0': '127.0.0.1', '::': '::1'}.get(str(host).strip('[]'), str(host).strip('[]'))
    try:
        with socket.create_connection((host, int(port)), timeout=.5) as sock:
            if 'socks5' not in transports:
                return True
            sock.sendall(b'\x05\x01\x00')
            return sock.recv(1) == b'\x05'
    except (OSError, ValueError, OverflowError):
        return False


class GatewayOperationsMixin:
    """Read gateway state and change bindings and saved settings."""

    def _op_gateway_bindings(self, call):
        items = self._gateway_bindings()
        allowed = _scope_values(call.principal, 'pools')
        if allowed is not None:
            items = [item for item in items if item.get('pool_id') in allowed]
        return {'items': items, 'stream_id': 'gateway', 'next_seq': None,
                'published': self._gateway_published()}

    def _gateway_bindings(self):
        """The bindings ``gateway.bind`` stored, one per listener.

        They are written as ``export_artifact`` rows of kind ``binding``; this
        listing used to describe the published snapshot only, so a binding
        that had just been accepted never appeared in it.
        """
        conn = self.connection()
        try:
            rows = conn.execute("SELECT manifest_json FROM export_artifact WHERE kind='binding' "
                                'ORDER BY id').fetchall() if conn is not None else []
        except sqlite3.Error:
            rows = []
        finally:
            _close(conn)
        items = []
        for row in rows:
            try:
                item = json.loads(row[0] or '{}')
            except (TypeError, ValueError):
                continue
            if isinstance(item, dict) and item.get('listener'):
                items.append(item)
        return items

    def _gateway_published(self):
        view = self.exports._view()
        rows, status = view.fresh, view.status
        return {'generation': status.get('generation'),
                'collection_id': status.get('collection_id'),
                'profile': status.get('profile'),
                'profile_revision': status.get('profile_revision'),
                'available': len(rows)}

    def _gateway_listeners(self):
        config = self._gateway_config()
        return [{'host': config['listen_host'], 'port': config['listen_port'],
                 'listen_host': config['listen_host'], 'listen_port': config['listen_port'],
                 'running': _answers(config['listen_host'], config['listen_port'], config['transports'])}]

    def _op_gateway_listeners(self, call):
        return {'items': self._gateway_listeners(), 'stream_id': 'gateway-listeners', 'next_seq': None}

    def _op_gateway_sessions(self, call):
        return {'items': [], 'stream_id': 'gateway-sessions', 'next_seq': None, 'total': 0,
                'note': tr('сессии живут в процессе шлюза, а не в файле', 'sessions live in the gateway process, not in a file')}

    #: Where the control API keeps the gateway configuration it is given.
    GATEWAY_CONFIG_FILE = 'api-gateway-config.json'
    GATEWAY_CONFIG_FIELDS = ('listen_host', 'listen_port', 'transports', 'max_per_proxy',
                             'connect_timeout_s', 'handshake_deadline_s', 'session_ttl_s')

    def _gateway_config(self):
        """The stored configuration over the gateway's own defaults, with its revision."""
        from proxy_workbench.gateway import server as gateway
        config = {'listen_host': gateway.DEFAULT_HOST, 'listen_port': gateway.DEFAULT_PORT,
                  'transports': ['http', 'socks5'], 'max_per_proxy': None,
                  'connect_timeout_s': 8, 'handshake_deadline_s': 30, 'session_ttl_s': 600,
                  'revision': 1}
        try:
            stored = json.loads((self.data / self.GATEWAY_CONFIG_FILE).read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError):
            stored = {}
        if isinstance(stored, dict):
            config.update({name: stored[name] for name in (*self.GATEWAY_CONFIG_FIELDS, 'revision')
                           if name in stored})
        config['revision'] = int(config.get('revision') or 1)
        return config

    def _op_gateway_config_get(self, call):
        config = self._gateway_config()
        loopback = is_loopback(str(config['listen_host']))
        return {**config, 'host': config['listen_host'], 'port': config['listen_port'],
                'bind': 'loopback' if loopback else 'network'}

    def _op_gateway_bind(self, call):
        """Record a binding of one listener; it does not start a process.

        A binding is a decision, and a decision that started a listener from an
        HTTP request would be a surprise the user never asked for.  One
        listener has one binding; its revision starts at 1 and moves by one on
        every change, and a stale ``If-Match`` is refused.
        """
        body = call.body or {}
        listener = str(body.get('listener') or 'default')
        conn = self.writable_connection()
        try:
            conn.execute('BEGIN IMMEDIATE')
            pool_id = str(body.get('pool_id') or '')
            row = conn.execute('SELECT id, collection_id, profile_id, profile_revision FROM pools WHERE id=?',
                               (pool_id,)).fetchone()
            if row is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'pool_id': pool_id})
            key = f'bind:{listener}'
            stored = conn.execute('SELECT manifest_json FROM export_artifact WHERE id=?',
                                  (key,)).fetchone()
            try:
                current = int(json.loads(stored[0] or '{}').get('revision') or 1) if stored else None
            except (TypeError, ValueError, AttributeError):
                current = 1
            expected = call.expected_revision
            if expected is not None and int(expected) != (current or 1):
                raise apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                                     details={'expected': int(expected), 'stored': current or 1},
                                     action=tr('перечитайте привязки и повторите',
                                               'read the bindings again and retry'))
            binding = {'listener': listener, 'pool_id': pool_id,
                       'collection_id': row['collection_id'],
                       'profile_id': body.get('profile_id') or row['profile_id'],
                       'profile_revision': row['profile_revision'],
                       'generation': body.get('generation'),
                       'session_ttl_s': body.get('session_ttl_s'),
                       'revision': 1 if current is None else current + 1,
                       'updated_at': self.clock()}
            conn.execute(
                'INSERT OR REPLACE INTO export_artifact(id, kind, collection_id, profile_id, '
                'profile_revision, generation, published_at, state, manifest_json) '
                'VALUES (?,?,?,?,?,?,?,?,?)',
                (key, 'binding', row['collection_id'], binding['profile_id'],
                 row['profile_revision'], body.get('generation') or '', self.clock(), 'ready',
                 json.dumps(binding, ensure_ascii=False)))
            conn.execute('COMMIT')
            return binding
        except sqlite3.Error as exc:
            raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503,
                                 message=type(exc).__name__) from None
        finally:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            _close(conn)

    def _op_gateway_config_set(self, call):
        """Store a new gateway configuration under its revision.

        The body used to be ignored and ``applied: false`` returned whatever it
        said, so a stale revision or an unknown transport was accepted.  The
        stored configuration is what ``GET /v1/gateway/config`` and the
        listener listing report; a running gateway keeps its settings until it
        is started again.
        """
        from proxy_workbench.gateway import server as gateway
        body = call.body or {}
        if call.expected_revision is None:
            raise apiv1.ApiError('E_VALIDATION_FIELD',
                                 details={'field': 'revision', 'required': 'If-Match'},
                                 message=tr('конфигурация шлюза меняется с ревизией',
                                            'gateway config changes carry a revision'))
        with _GATEWAY_CONFIG_LOCK:
            current = self._gateway_config()
            if int(call.expected_revision) != current['revision']:
                raise apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                                     details={'expected': int(call.expected_revision),
                                              'stored': current['revision']},
                                     action=tr('перечитайте конфигурацию и повторите',
                                               'read the configuration again and retry'))
            if 'transports' in body:
                transports = body['transports']
                if not isinstance(transports, list) or not transports or \
                        not all(isinstance(item, str) for item in transports):
                    raise apiv1.field_error('transports', tr('нужен непустой список',
                                                             'a non-empty list is required'))
                unknown = sorted({item for item in transports if item not in gateway.SUPPORTED})
                if unknown:
                    raise apiv1.ApiError(
                        'E_VALIDATION_FIELD', status=400,
                        details={'field': 'transports', 'reason': 'unknown transport',
                                 'unknown': unknown, 'supported': list(gateway.SUPPORTED)})
                body = dict(body, transports=list(dict.fromkeys(transports)))
            changed = {name: body[name] for name in self.GATEWAY_CONFIG_FIELDS if name in body}
            updated = {**current, **changed}
            if any(current.get(name) != value for name, value in changed.items()):
                updated['revision'] = current['revision'] + 1
                stored = {name: updated[name] for name in (*self.GATEWAY_CONFIG_FIELDS, 'revision')}
                proxytool.atomic(self.data / self.GATEWAY_CONFIG_FILE,
                            json.dumps(stored, ensure_ascii=False, indent=1))
        return {**updated, 'applied': True, 'restart_required': True}
