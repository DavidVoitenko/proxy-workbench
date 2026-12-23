"""Tests for team guest read-only access CLI and live /v1 HTTP isolation."""
from __future__ import annotations

from contextlib import closing, redirect_stderr, redirect_stdout
import http.client
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from proxy_workbench.web.api import server as api, keys as apikeys, v1 as apiv1, team_access
from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import service as es
from proxy_workbench.gateway.rotation import pools
from tests.support.offline_guard import offline_network


def _run_cli(*argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = None
    with redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            code = team_access.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    out_text = stdout.getvalue()
    err_text = stderr.getvalue()
    parsed = None
    for candidate in (out_text.strip(), err_text.strip()):
        if candidate.startswith('{'):
            parsed = json.loads(candidate)
            break
    return code, out_text, err_text, parsed


def _http_json(port: int, method: str, path: str, *, token: str | None = None, body: dict | None = None,
               idem_key: str | None = None):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        headers = {'Host': f'127.0.0.1:{port}'}
        if token is not None:
            headers['Authorization'] = f'Bearer {token}'
        raw = b''
        if body is not None:
            raw = json.dumps(body).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        if method != 'GET':
            headers['Idempotency-Key'] = idem_key or f'idem-{method}-{path}-{time.monotonic_ns()}'
        conn.request(method, path, body=raw, headers=headers)
        resp = conn.getresponse()
        data = resp.read()
        try:
            decoded = json.loads(data.decode('utf-8')) if data else None
        except ValueError:
            decoded = data.decode('utf-8', 'replace')
        return resp.status, decoded, dict(resp.getheaders())
    finally:
        conn.close()


class TeamAccessTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.data = self.root / 'data'
        self.data.mkdir(mode=0o700)
        self.secrets_dir = self.root / 'secrets'
        self.secrets_dir.mkdir(mode=0o700)
        self.db_path = self.data / db.DB_FILENAME
        self.now = time.time()

        db.migrate(self.db_path)
        conn = sqlite3.connect(str(self.db_path), isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            apikeys.ensure_schema(conn)
            with conn:
                db.create_collection(conn, 'Public A', kind='public', collection_id='col-pub-a', now=self.now)
                db.create_collection(conn, 'Public B', kind='public', collection_id='col-pub-b', now=self.now)
                db.create_collection(conn, 'Private Vault', kind='private', collection_id='col-priv', now=self.now)
                db.create_collection(conn, 'Archived Public', kind='public', collection_id='col-arch', now=self.now)
                db.archive_collection(conn, 'col-arch', now=self.now)

                # Synthetic RFC 5737 addresses only; never dialed.
                self.ep_a = db.endpoint_id('http://192.0.2.10:8080')
                self.ep_b = db.endpoint_id('http://198.51.100.20:8080')
                self.ep_priv = db.endpoint_id('http://203.0.113.30:8080')
                for eid, canonical, country in (
                    (self.ep_a, 'http://192.0.2.10:8080', 'DE'),
                    (self.ep_b, 'http://198.51.100.20:8080', 'NL'),
                    (self.ep_priv, 'http://203.0.113.30:8080', 'US'),
                ):
                    conn.execute(
                        'INSERT INTO endpoints(id, canonical, first_seen_at, last_seen_at, country, country_at) '
                        'VALUES (?,?,?,?,?,?)',
                        (eid, canonical, self.now, self.now, country, self.now),
                    )
                conn.execute(
                    'INSERT INTO membership(collection_id, endpoint_id, added_at, origin) VALUES (?,?,?,?)',
                    ('col-pub-a', self.ep_a, self.now, 'public'),
                )
                conn.execute(
                    'INSERT INTO membership(collection_id, endpoint_id, added_at, origin) VALUES (?,?,?,?)',
                    ('col-pub-b', self.ep_b, self.now, 'public'),
                )
                conn.execute(
                    'INSERT INTO membership(collection_id, endpoint_id, added_at, origin) VALUES (?,?,?,?)',
                    ('col-priv', self.ep_priv, self.now, 'manual'),
                )
                conn.execute(
                    'INSERT INTO accesses(id, endpoint_id, mode, secret_ref, access_revision, created_at) '
                    'VALUES (?,?,?,?,?,?)',
                    ('acc-priv-1', self.ep_priv, 'basic', 'vault://private/acc-priv-1', 1, self.now),
                )
                conn.execute(
                    'INSERT INTO observations(id, job_id, endpoint_id, access_id, access_revision, '
                    'profile_id, profile_revision, started_at, finished_at, verdict) VALUES (?,?,?,?,?,?,?,?,?,?)',
                    ('obs-priv-1', 'job-priv-1', self.ep_priv, 'acc-priv-1', 1, 'prof-1', 1,
                     self.now - 20, self.now - 10, 'pass'),
                )
                conn.execute(
                    'INSERT INTO observations(id, job_id, endpoint_id, access_id, access_revision, '
                    'profile_id, profile_revision, started_at, finished_at, verdict) VALUES (?,?,?,?,?,?,?,?,?,?)',
                    ('obs-pub-1', 'job-pub-1', self.ep_a, db.PUBLIC_ACCESS_ID, 1, 'prof-1', 1,
                     self.now - 20, self.now - 10, 'pass'),
                )

            pool_store = pools.PoolStore(conn)
            policy = {
                'max_age_seconds': 7200,
                'cooldown_seconds': 300,
                'retry_interval_seconds': 60,
                'interval_seconds': 300,
                'refill_budget': 10,
            }
            pool_store.create('pool-pub-a', collection_id='col-pub-a', profile_id='prof-1',
                              profile_revision=1, desired=2, minimum=1, reserve=0, policy=policy)
            pool_store.create('pool-pub-b', collection_id='col-pub-b', profile_id='prof-1',
                              profile_revision=1, desired=2, minimum=1, reserve=0, policy=policy)
            pool_store.create('pool-priv', collection_id='col-priv', profile_id='prof-1',
                              profile_revision=1, desired=1, minimum=1, reserve=0, policy=policy)
            with conn:
                conn.execute(
                    "INSERT INTO pool_member(pool_id, endpoint_id, state, admitted_at) VALUES (?,?, 'active', ?)",
                    ('pool-pub-a', self.ep_a, self.now),
                )
                conn.execute(
                    "INSERT INTO pool_member(pool_id, endpoint_id, state, admitted_at) VALUES (?,?, 'active', ?)",
                    ('pool-pub-b', self.ep_b, self.now),
                )
                conn.execute(
                    "INSERT INTO pool_member(pool_id, endpoint_id, state, admitted_at) VALUES (?,?, 'active', ?)",
                    ('pool-priv', self.ep_priv, self.now),
                )

            mgr = apikeys.ApiKeyManager(conn, now=lambda: self.now)
            self.owner_issued = mgr.bootstrap_admin(
                local_trusted=True,
                name='owner-admin',
                permissions=sorted(apikeys.PERMISSIONS),
            )
            owner_actor = mgr.authenticate(self.owner_issued.secret)
            self.sub_issued = mgr.create(
                actor=owner_actor,
                name='sub-only',
                purpose=apiv1.SUBSCRIPTION_PURPOSE,
                permissions=sorted(apiv1.SUBSCRIPTION_PERMISSIONS),
                scope={'collections': ['col-pub-a']},
            )
            self.manual_issued = mgr.create(
                actor=owner_actor,
                name='manual-reader',
                purpose='manual integration',
                permissions=['collections.read', 'read.results'],
                scope={'collections': ['col-pub-a']},
            )
        finally:
            conn.close()

        # Publish a real snapshot carrying rows from all three collections.
        rows = [
            {
                'proxy': 'http://192.0.2.10:8080',
                'endpoint_id': self.ep_a,
                'collection_id': 'col-pub-a',
                'profile_id': 'prof-1',
                'profile_revision': 1,
                'country': 'DE',
                'latency_ms': 42.0,
                'score': 95.0,
                'reliability': 1.0,
                'min_target_reliability': 1.0,
                'successes': 3,
                'requests': 3,
                'checked_at': self.now - 30,
                'valid_until': self.now + 3600,
                'admission_reason': 'OK',
            },
            {
                'proxy': 'http://198.51.100.20:8080',
                'endpoint_id': self.ep_b,
                'collection_id': 'col-pub-b',
                'profile_id': 'prof-1',
                'profile_revision': 1,
                'country': 'NL',
                'latency_ms': 55.0,
                'score': 90.0,
                'reliability': 1.0,
                'min_target_reliability': 1.0,
                'successes': 3,
                'requests': 3,
                'checked_at': self.now - 30,
                'valid_until': self.now + 3600,
                'admission_reason': 'OK',
            },
            {
                'proxy': 'http://203.0.113.30:8080',
                'endpoint_id': self.ep_priv,
                'collection_id': 'col-priv',
                'profile_id': 'prof-1',
                'profile_revision': 1,
                'country': 'US',
                'latency_ms': 80.0,
                'score': 85.0,
                'reliability': 1.0,
                'min_target_reliability': 1.0,
                'successes': 3,
                'requests': 3,
                'checked_at': self.now - 30,
                'valid_until': self.now + 3600,
                'admission_reason': 'OK',
            },
        ]
        exports_dir = self.data / 'exports'
        artifact = es.write_snapshot(
            exports_dir,
            rows,
            scope=es.ExportScope(identity=core.Scope('col-pub-a', 'prof-1', 1)),
            options=es.ExportOptions(published_at=self.now),
            kind='published',
            now=self.now,
        )
        es.publish(artifact, exports_dir, confirm=True)

    def _preview(self, *extra):
        return _run_cli('preview', '--data', str(self.data), *extra)

    def _issue(self, *extra):
        return _run_cli('issue', '--data', str(self.data), *extra)

    # ------------------------------------------------------------------
    # 1. Preview & strict validation
    # ------------------------------------------------------------------

    def test_preview_is_read_only_and_leaves_database_and_audit_unchanged(self):
        with closing(sqlite3.connect(str(self.db_path))) as conn:
            keys_before = conn.execute('SELECT count(*) FROM api_keys').fetchone()[0]
            audit_before = conn.execute('SELECT count(*) FROM audit_log').fetchone()[0]
        code, out, err, body = self._preview(
            '--guest', 'Alice', '--collection', 'col-pub-a', '--pool', 'pool-pub-a',
        )
        self.assertEqual(code, 0, err or out)
        self.assertTrue(body['ok'])
        self.assertEqual(body['mode'], 'preview_only')
        self.assertEqual(body['permissions'], ['collections.read', 'pools.read', 'read.results'])
        self.assertNotIn('pwk_', out)
        with closing(sqlite3.connect(str(self.db_path))) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM api_keys').fetchone()[0], keys_before)
            self.assertEqual(conn.execute('SELECT count(*) FROM audit_log').fetchone()[0], audit_before)

    def test_rejects_empty_wildcard_private_archived_and_credentialed_targets(self):
        # Empty scope
        code, _, _, body = self._preview('--guest', 'Alice')
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'empty_scope')

        # Wildcard / all / unknown
        for bad in ('*', '**', 'all', '../other'):
            code, _, _, body = self._preview('--guest', 'Alice', '--collection', bad)
            self.assertEqual(code, 1, bad)
            self.assertIn(body['code'], ('wildcard_scope_forbidden', 'invalid_scope'))

        # Private & archived & unknown collections
        for cid, expected in (
            ('col-priv', 'collection_not_public'),
            ('col-arch', 'collection_archived'),
            ('col-missing', 'unknown_collection'),
        ):
            code, _, _, body = self._preview('--guest', 'Alice', '--collection', cid)
            self.assertEqual(code, 1, cid)
            self.assertEqual(body['code'], expected)

        # Private pool & pool whose backing collection is omitted from non-empty --collection
        code, _, _, body = self._preview('--guest', 'Alice', '--pool', 'pool-priv')
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'pool_not_public')

        code, _, _, body = self._preview('--guest', 'Alice', '--collection', 'col-pub-a', '--pool', 'pool-pub-b')
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'pool_collection_not_in_scope')

        # Public collection with personal access or credentialed URI is refused
        with closing(sqlite3.connect(str(self.db_path), isolation_level=None)) as conn:
            db.create_collection(conn, 'Public With Access', kind='public', collection_id='col-pub-acc', now=self.now)
            eid_acc = db.endpoint_id('http://192.0.2.99:8080')
            conn.execute('INSERT INTO endpoints(id, canonical) VALUES (?,?)', (eid_acc, 'http://192.0.2.99:8080'))
            conn.execute('INSERT INTO membership(collection_id, endpoint_id, added_at, origin) VALUES (?,?,?,?)',
                         ('col-pub-acc', eid_acc, self.now, 'public'))
            conn.execute(
                'INSERT INTO accesses(id, endpoint_id, mode, secret_ref, access_revision, created_at) '
                'VALUES (?,?,?,?,?,?)',
                ('acc-leak-1', eid_acc, 'basic', 'vault://leak', 1, self.now),
            )
            db.create_collection(conn, 'Public With URI Cred', kind='public', collection_id='col-pub-uri', now=self.now)
            conn.execute('INSERT INTO endpoints(id, canonical) VALUES (?,?)', ('ep-uri-1', 'http://user:pass@192.0.2.77:8080'))
            conn.execute('INSERT INTO membership(collection_id, endpoint_id, added_at, origin) VALUES (?,?,?,?)',
                         ('col-pub-uri', 'ep-uri-1', self.now, 'public'))

        code, _, _, body = self._preview('--guest', 'Alice', '--collection', 'col-pub-acc')
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'collection_has_personal_access')

        code, _, _, body = self._preview('--guest', 'Alice', '--collection', 'col-pub-uri')
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'collection_has_credentials')

    def test_rejects_bad_guest_names_limits_and_symlink_data_dir(self):
        for bad_guest in ('', '   ', 'pwk_abc123', 'alice@host', 'secret_token', 'x' * 49):
            code, _, _, body = self._preview('--guest', bad_guest, '--collection', 'col-pub-a')
            self.assertEqual(code, 1, bad_guest)
            self.assertEqual(body['code'], 'invalid_guest_name')

        for bad_ttl in ('59', str(30 * 86400 + 1), '0', '-10'):
            code, _, _, body = self._preview('--guest', 'Alice', '--collection', 'col-pub-a', '--ttl-seconds', bad_ttl)
            self.assertEqual(code, 1, bad_ttl)
            self.assertEqual(body['code'], 'invalid_ttl')

        code, _, _, body = self._preview('--guest', 'Alice', '--collection', 'col-pub-a', '--rate-limit-requests', '0')
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'invalid_rate_limit')

        code, _, _, body = self._preview('--guest', 'Alice', '--collection', 'col-pub-a', '--max-concurrency', '0')
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'invalid_concurrency')

        link_dir = self.root / 'data-link'
        os.symlink(self.data, link_dir)
        code, _, _, body = _run_cli('preview', '--data', str(link_dir), '--guest', 'Alice', '--collection', 'col-pub-a')
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'invalid_data_dir')

    # ------------------------------------------------------------------
    # 2. Confirmation binding
    # ------------------------------------------------------------------

    def test_confirmation_is_bound_to_folder_selection_limits_and_revisions(self):
        _, _, _, prev = self._preview(
            '--guest', 'Alice', '--collection', 'col-pub-a', '--pool', 'pool-pub-a', '--ttl-seconds', '3600',
        )
        confirm = prev['confirm']

        # Wrong confirm
        secret_file = self.secrets_dir / 'alice-bad.json'
        code, _, _, body = self._issue(
            '--guest', 'Alice', '--collection', 'col-pub-a', '--pool', 'pool-pub-a',
            '--ttl-seconds', '3600', '--confirm', '0' * 64, '--secret-out', str(secret_file),
        )
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'confirmation_mismatch')
        self.assertFalse(secret_file.exists())

        # Changed guest / TTL / collection / limit
        for args in (
            ('--guest', 'Bob', '--collection', 'col-pub-a', '--pool', 'pool-pub-a', '--ttl-seconds', '3600'),
            ('--guest', 'Alice', '--collection', 'col-pub-a', '--pool', 'pool-pub-a', '--ttl-seconds', '7200'),
            ('--guest', 'Alice', '--collection', 'col-pub-a', '--ttl-seconds', '3600'),
            ('--guest', 'Alice', '--collection', 'col-pub-a', '--pool', 'pool-pub-a', '--ttl-seconds', '3600',
             '--rate-limit-requests', '10'),
        ):
            code, _, _, body = self._issue(*args, '--confirm', confirm, '--secret-out', str(secret_file))
            self.assertEqual(code, 1, args)
            self.assertEqual(body['code'], 'confirmation_mismatch')

        # Different data directory copy
        copy_dir = self.root / 'data-copy'
        shutil.copytree(self.data, copy_dir)
        code, _, _, body = _run_cli(
            'issue', '--data', str(copy_dir), '--guest', 'Alice',
            '--collection', 'col-pub-a', '--pool', 'pool-pub-a', '--ttl-seconds', '3600',
            '--confirm', confirm, '--secret-out', str(secret_file),
        )
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'confirmation_mismatch')

        # Revision bump on collection invalidates preview confirmation
        with closing(sqlite3.connect(str(self.db_path), isolation_level=None)) as conn:
            db.rename_collection(conn, 'col-pub-a', 'Public A Renamed')
        code, _, _, body = self._issue(
            '--guest', 'Alice', '--collection', 'col-pub-a', '--pool', 'pool-pub-a',
            '--ttl-seconds', '3600', '--confirm', confirm, '--secret-out', str(secret_file),
        )
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'confirmation_mismatch')

    # ------------------------------------------------------------------
    # 3. Secret file 0600, rollback on failure & idempotency
    # ------------------------------------------------------------------

    def test_secret_file_0600_no_stdout_leak_and_idempotency(self):
        _, _, _, prev = self._preview('--guest', 'Alice', '--collection', 'col-pub-a')
        confirm = prev['confirm']

        # Refuse existing file before creating any key
        existing = self.secrets_dir / 'already.json'
        existing.write_text('keep', encoding='utf-8')
        code, _, _, body = self._issue(
            '--guest', 'Alice', '--collection', 'col-pub-a',
            '--confirm', confirm, '--secret-out', str(existing),
        )
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'secret_file_exists')
        self.assertEqual(existing.read_text(encoding='utf-8'), 'keep')

        # Refuse /dev/stdout
        code, _, _, body = self._issue(
            '--guest', 'Alice', '--collection', 'col-pub-a',
            '--confirm', confirm, '--secret-out', '/dev/stdout',
        )
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'invalid_secret_path')

        # Successful issue writes 0600 file, never prints secret to stdout/stderr
        alice_file = self.secrets_dir / 'alice.json'
        code, out, err, body = self._issue(
            '--guest', 'Alice', '--collection', 'col-pub-a',
            '--confirm', confirm, '--secret-out', str(alice_file),
        )
        self.assertEqual(code, 0, err or out)
        self.assertTrue(body['created'])
        self.assertFalse(body['already_issued'])
        self.assertNotIn('pwk_', out)
        self.assertNotIn('pwk_', err)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(alice_file.stat().st_mode), 0o600)

        payload = json.loads(alice_file.read_text(encoding='utf-8'))
        self.assertEqual(payload['format'], team_access.SECRET_FILE_FORMAT)
        self.assertEqual(payload['guest'], 'Alice')
        self.assertTrue(payload['secret'].startswith('pwk_'))
        self.assertNotIn(payload['secret'], out)

        # Repeat command with same confirm is idempotent and does not recreate/overwrite file
        alice_file.unlink()
        code2, out2, _, body2 = self._issue(
            '--guest', 'Alice', '--collection', 'col-pub-a',
            '--confirm', confirm, '--secret-out', str(alice_file),
        )
        self.assertEqual(code2, 0)
        self.assertFalse(body2['created'])
        self.assertTrue(body2['already_issued'])
        self.assertTrue(body2['secret_already_shown'])
        self.assertFalse(alice_file.exists())
        self.assertNotIn('pwk_', out2)

        # Active guest cannot get another concurrent key
        code3, _, _, body3 = self._preview('--guest', 'alice', '--collection', 'col-pub-a')
        self.assertEqual(code3, 1)
        self.assertEqual(body3['code'], 'active_guest_key_exists')

    def test_write_failure_rolls_back_key_and_audit(self):
        _, _, _, prev = self._preview('--guest', 'Alice', '--collection', 'col-pub-a')
        confirm = prev['confirm']
        target = self.secrets_dir / 'alice-fail.json'

        with closing(sqlite3.connect(str(self.db_path))) as conn:
            before_ids = {r[0] for r in conn.execute('SELECT id FROM api_keys').fetchall()}
            before_audit = conn.execute('SELECT * FROM audit_log ORDER BY rowid').fetchall()

        with mock.patch.object(team_access, '_write_secret_fd', side_effect=OSError('disk full')):
            code, out, _, body = self._issue(
                '--guest', 'Alice', '--collection', 'col-pub-a',
                '--confirm', confirm, '--secret-out', str(target),
            )
        self.assertEqual(code, 1)
        self.assertEqual(body['code'], 'secret_write_failed')
        self.assertFalse(target.exists())
        self.assertNotIn('pwk_', out)

        with closing(sqlite3.connect(str(self.db_path))) as conn:
            after_ids = {r[0] for r in conn.execute('SELECT id FROM api_keys').fetchall()}
            self.assertEqual(after_ids, before_ids)
            self.assertEqual(conn.execute('SELECT * FROM audit_log ORDER BY rowid').fetchall(), before_audit)

        # Retrying after rollback with the same confirmation succeeds cleanly
        code2, _, _, body2 = self._issue(
            '--guest', 'Alice', '--collection', 'col-pub-a',
            '--confirm', confirm, '--secret-out', str(target),
        )
        self.assertEqual(code2, 0)
        self.assertTrue(body2['created'])
        self.assertTrue(target.is_file())

    # ------------------------------------------------------------------
    # 4. List & revoke isolation
    # ------------------------------------------------------------------

    def test_list_and_revoke_only_touch_team_guest_keys(self):
        _, _, _, p_a = self._preview('--guest', 'Alice', '--collection', 'col-pub-a')
        self._issue('--guest', 'Alice', '--collection', 'col-pub-a',
                    '--confirm', p_a['confirm'], '--secret-out', str(self.secrets_dir / 'a.json'))
        _, _, _, p_b = self._preview('--guest', 'Bob', '--collection', 'col-pub-b')
        _, _, _, i_b = self._issue('--guest', 'Bob', '--collection', 'col-pub-b',
                                   '--confirm', p_b['confirm'], '--secret-out', str(self.secrets_dir / 'b.json'))

        code, _, _, listed = _run_cli('list', '--data', str(self.data))
        self.assertEqual(code, 0)
        self.assertEqual(listed['count'], 2)
        listed_ids = {item['id'] for item in listed['items']}
        self.assertNotIn(self.owner_issued.key_id, listed_ids)
        self.assertNotIn(self.sub_issued.key_id, listed_ids)
        self.assertNotIn(self.manual_issued.key_id, listed_ids)

        # Refuses to revoke owner, subscription, or manual keys
        for non_guest in (self.owner_issued, self.sub_issued, self.manual_issued):
            code, _, _, body = _run_cli('revoke', '--data', str(self.data), '--key-id', non_guest.key_id)
            self.assertEqual(code, 1)
            self.assertEqual(body['code'], 'not_team_guest_key')

        # Revokes guest key idempotently and refuses reuse of old confirmation
        bob_id = i_b['key']['id']
        code, _, _, rev1 = _run_cli('revoke', '--data', str(self.data), '--key-id', bob_id)
        self.assertEqual(code, 0)
        self.assertFalse(rev1['already_revoked'])
        self.assertEqual(rev1['key']['state'], 'revoked')

        code, _, _, rev2 = _run_cli('revoke', '--data', str(self.data), '--key-id', bob_id)
        self.assertEqual(code, 0)
        self.assertTrue(rev2['already_revoked'])

        code, _, _, reuse = self._issue(
            '--guest', 'Bob', '--collection', 'col-pub-b',
            '--confirm', p_b['confirm'], '--secret-out', str(self.secrets_dir / 'b2.json'),
        )
        self.assertEqual(code, 1)
        self.assertEqual(reuse['code'], 'confirmation_already_used')

        # Fresh preview + issue works after revocation
        code, _, _, p_b2 = self._preview('--guest', 'Bob', '--collection', 'col-pub-b')
        self.assertEqual(code, 0)
        code, _, _, i_b2 = self._issue(
            '--guest', 'Bob', '--collection', 'col-pub-b',
            '--confirm', p_b2['confirm'], '--secret-out', str(self.secrets_dir / 'b2.json'),
        )
        self.assertEqual(code, 0)
        self.assertNotEqual(i_b2['key']['id'], bob_id)

    # ------------------------------------------------------------------
    # 5. Live HTTP v1 end-to-end scenario (2+ guests & owner on 127.0.0.1)
    # ------------------------------------------------------------------

    def test_end_to_end_live_http_server_isolation_limits_and_revocation(self):
        # Issue Alice (col-pub-a + pool-pub-a, rate limit 20/60s)
        _, _, _, prev_a = self._preview(
            '--guest', 'Alice', '--collection', 'col-pub-a', '--pool', 'pool-pub-a',
            '--rate-limit-requests', '20', '--rate-limit-window', '60', '--max-concurrency', '2',
        )
        self._issue(
            '--guest', 'Alice', '--collection', 'col-pub-a', '--pool', 'pool-pub-a',
            '--rate-limit-requests', '20', '--rate-limit-window', '60', '--max-concurrency', '2',
            '--confirm', prev_a['confirm'], '--secret-out', str(self.secrets_dir / 'alice.json'),
        )
        alice_doc = json.loads((self.secrets_dir / 'alice.json').read_text(encoding='utf-8'))
        alice_secret = alice_doc['secret']
        alice_id = alice_doc['key_id']

        # Issue Bob (col-pub-b + pool-pub-b, tight rate limit 3/60s)
        _, _, _, prev_b = self._preview(
            '--guest', 'Bob', '--collection', 'col-pub-b', '--pool', 'pool-pub-b',
            '--rate-limit-requests', '3', '--rate-limit-window', '60', '--max-concurrency', '1',
        )
        self._issue(
            '--guest', 'Bob', '--collection', 'col-pub-b', '--pool', 'pool-pub-b',
            '--rate-limit-requests', '3', '--rate-limit-window', '60', '--max-concurrency', '1',
            '--confirm', prev_b['confirm'], '--secret-out', str(self.secrets_dir / 'bob.json'),
        )
        bob_secret = json.loads((self.secrets_dir / 'bob.json').read_text(encoding='utf-8'))['secret']

        # Issue Charlie (pool-only: pool-pub-a) & Dora (collection-only: col-pub-a)
        _, _, _, prev_c = self._preview('--guest', 'Charlie', '--pool', 'pool-pub-a')
        self._issue('--guest', 'Charlie', '--pool', 'pool-pub-a',
                    '--confirm', prev_c['confirm'], '--secret-out', str(self.secrets_dir / 'charlie.json'))
        charlie_secret = json.loads((self.secrets_dir / 'charlie.json').read_text(encoding='utf-8'))['secret']

        _, _, _, prev_d = self._preview('--guest', 'Dora', '--collection', 'col-pub-a')
        self._issue('--guest', 'Dora', '--collection', 'col-pub-a',
                    '--confirm', prev_d['confirm'], '--secret-out', str(self.secrets_dir / 'dora.json'))
        dora_secret = json.loads((self.secrets_dir / 'dora.json').read_text(encoding='utf-8'))['secret']

        with offline_network():
            server = api.make_control_api(self.data, host='127.0.0.1', port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def stop():
                server.shutdown()
                server.server_close()
                thread.join(5)

            self.addCleanup(stop)
            port = server.server_port

            # --- Alice: sees ONLY col-pub-a and pool-pub-a ---
            st, body, _ = _http_json(port, 'GET', '/v1/collections', token=alice_secret)
            self.assertEqual(st, 200)
            self.assertEqual([item['id'] for item in body['items']], ['col-pub-a'])

            st, body, _ = _http_json(port, 'GET', '/v1/collections/col-pub-a/members', token=alice_secret)
            self.assertEqual(st, 200)
            self.assertEqual([item['canonical'] for item in body['items']], ['http://192.0.2.10:8080'])

            st, body, _ = _http_json(port, 'GET', '/v1/results', token=alice_secret)
            self.assertEqual(st, 200)
            self.assertEqual([item['collection_id'] for item in body['items']], ['col-pub-a'])
            self.assertNotIn('203.0.113.30', json.dumps(body))
            self.assertNotIn('198.51.100.20', json.dumps(body))

            st, body, _ = _http_json(port, 'GET', '/v1/pools', token=alice_secret)
            self.assertEqual(st, 200)
            self.assertEqual([item['id'] for item in body['items']], ['pool-pub-a'])

            st, body, _ = _http_json(port, 'GET', '/v1/pools/pool-pub-a/status', token=alice_secret)
            self.assertEqual(st, 200)
            self.assertEqual(body['pool_id'], 'pool-pub-a')

            # Alice is blocked (404) on Bob's and private collections/pools
            for foreign_path in (
                '/v1/collections/col-pub-b',
                '/v1/collections/col-pub-b/members',
                '/v1/collections/col-priv',
                '/v1/collections/col-priv/members',
                '/v1/pools/pool-pub-b',
                '/v1/pools/pool-pub-b/status',
                '/v1/pools/pool-pub-b/members',
                '/v1/pools/pool-priv',
            ):
                st, _, _ = _http_json(port, 'GET', foreign_path, token=alice_secret)
                self.assertEqual(st, 404, foreign_path)

            # Alice is blocked (403) on sensitive, admin, and write routes
            for forbidden_get in (
                '/v1/service',
                f'/v1/results/{self.ep_a}',
                f'/v1/results/{self.ep_priv}',
                f'/v1/results/{self.ep_a}/observations',
                f'/v1/results/{self.ep_priv}/observations',
                '/v1/keys',
                '/v1/audit',
                '/v1/sources',
                '/v1/profiles',
                '/v1/jobs',
                '/v1/schedules',
                '/v1/gateway/config',
            ):
                st, _, _ = _http_json(port, 'GET', forbidden_get, token=alice_secret)
                self.assertEqual(st, 403, forbidden_get)

            for method, write_path, payload in (
                ('POST', '/v1/collections', {'name': 'hacked', 'kind': 'own'}),
                ('POST', '/v1/collections/col-pub-a/members', {'endpoint': 'http://192.0.2.222:8080'}),
                ('POST', '/v1/checks/check', {'collection_id': 'col-pub-a', 'mode': 'basic'}),
                ('POST', '/v1/exports', {'collection_id': 'col-pub-a', 'include_secrets': True}),
                ('POST', '/v1/pools/pool-pub-a/pause', {}),
                ('POST', '/v1/reservations/feedback', {'pool_id': 'pool-pub-a', 'endpoint_id': self.ep_a, 'ok': False}),
            ):
                st, _, _ = _http_json(port, method, write_path, token=alice_secret, body=payload)
                self.assertEqual(st, 403, f'{method} {write_path}')

            # --- Charlie (pool-only) & Dora (collection-only) have NO global fallback ---
            st, body, _ = _http_json(port, 'GET', '/v1/pools', token=charlie_secret)
            self.assertEqual(st, 200)
            self.assertEqual([item['id'] for item in body['items']], ['pool-pub-a'])
            self.assertEqual(_http_json(port, 'GET', '/v1/collections', token=charlie_secret)[0], 403)
            self.assertEqual(_http_json(port, 'GET', '/v1/results', token=charlie_secret)[0], 403)

            st, body, _ = _http_json(port, 'GET', '/v1/collections', token=dora_secret)
            self.assertEqual(st, 200)
            self.assertEqual([item['id'] for item in body['items']], ['col-pub-a'])
            self.assertEqual(_http_json(port, 'GET', '/v1/pools', token=dora_secret)[0], 403)
            self.assertEqual(
                _http_json(port, 'POST', '/v1/reservations/acquire', token=dora_secret,
                           body={'pool_id': 'pool-pub-a', 'count': 1, 'ttl_s': 60})[0],
                403,
            )

            # --- Bob: sees ONLY col-pub-b & pool-pub-b, and hits rate limit (3/60s) ---
            st, body, _ = _http_json(port, 'GET', '/v1/collections', token=bob_secret)
            self.assertEqual(st, 200)
            self.assertEqual([item['id'] for item in body['items']], ['col-pub-b'])
            self.assertEqual(_http_json(port, 'GET', '/v1/collections/col-pub-a', token=bob_secret)[0], 404)
            st, body, _ = _http_json(port, 'GET', '/v1/collections', token=bob_secret)
            self.assertEqual(st, 200)
            st, body, _ = _http_json(port, 'GET', '/v1/collections', token=bob_secret)
            self.assertEqual(st, 429)
            self.assertEqual(body['error']['code'], 'E_AUTH_RATE_LIMITED')

            # --- Revoke Alice live: Alice fails with 401 E_AUTH_REVOKED, Owner & Bob unaffected ---
            code, _, _, rev = _run_cli('revoke', '--data', str(self.data), '--key-id', alice_id)
            self.assertEqual(code, 0)
            self.assertEqual(rev['key']['state'], 'revoked')

            st, body, _ = _http_json(port, 'GET', '/v1/collections', token=alice_secret)
            self.assertEqual(st, 401)
            self.assertEqual(body['error']['code'], 'E_AUTH_REVOKED')

            st, body, _ = _http_json(port, 'GET', '/v1/pools', token=bob_secret)
            self.assertEqual(st, 200)
            self.assertEqual([item['id'] for item in body['items']], ['pool-pub-b'])

            # --- Owner sees all collections, pools and audit without plaintext secrets ---
            st, owner_cols, _ = _http_json(port, 'GET', '/v1/collections', token=self.owner_issued.secret)
            self.assertEqual(st, 200)
            self.assertIn('col-priv', {item['id'] for item in owner_cols['items']})

            st, owner_audit, _ = _http_json(port, 'GET', '/v1/audit', token=self.owner_issued.secret)
            self.assertEqual(st, 200)
            audit_dump = json.dumps(owner_audit)
            self.assertNotIn(alice_secret, audit_dump)
            self.assertNotIn(bob_secret, audit_dump)
            self.assertTrue(any(row['operation'] == 'key.revoke' and row['object_id'] == alice_id
                                for row in owner_audit['items']))

    def test_guest_key_expires_according_to_ttl(self):
        base = 1_700_000_000.0
        prev = team_access.preview(
            self.data, guest='ExpiringGuest', collections=['col-pub-a'], ttl_seconds=60, now=lambda: base,
        )
        target = self.secrets_dir / 'expiring.json'
        team_access.issue(
            self.data, guest='ExpiringGuest', collections=['col-pub-a'], ttl_seconds=60,
            confirm=prev['confirm'], secret_out=target, now=lambda: base,
        )
        secret = json.loads(target.read_text(encoding='utf-8'))['secret']
        with closing(sqlite3.connect(str(self.db_path))) as conn:
            mgr = apikeys.ApiKeyManager(conn, now=lambda: base + 61)
            with self.assertRaises(apikeys.ApiKeyError) as caught:
                mgr.authenticate(secret)
            self.assertEqual(caught.exception.code, apikeys.E_EXPIRED)

    # ------------------------------------------------------------------
    # 6. Server scope violation guard
    # ------------------------------------------------------------------

    def test_guest_route_contract_is_validated_without_dispatch(self):
        with mock.patch.object(api.WorkbenchService, 'invoke', side_effect=AssertionError):
            _, _, _, prev = self._preview('--guest', 'Alice', '--collection', 'col-pub-a')
            target = self.secrets_dir / 'blocked.json'
            extra = apiv1.TEAM_GUEST_OPERATIONS | {'reservations.acquire'}
            with mock.patch.object(apiv1, 'TEAM_GUEST_OPERATIONS', extra):
                code, _, _, body = self._preview('--guest', 'Alice', '--collection', 'col-pub-a')
                self.assertEqual(code, 1)
                self.assertEqual(body['code'], 'server_scope_violation')
                code, _, _, body = self._issue(
                    '--guest', 'Alice', '--collection', 'col-pub-a',
                    '--confirm', prev['confirm'], '--secret-out', str(target),
                )
                self.assertEqual(code, 1)
                self.assertEqual(body['code'], 'server_scope_violation')
                self.assertFalse(target.exists())

    def test_simultaneous_confirmation_issues_once_and_audits_local_owner(self):
        from concurrent.futures import ThreadPoolExecutor
        args = dict(guest='One', collections=['col-pub-a'])
        confirm = team_access.preview(self.data, **args)['confirm']
        barrier = threading.Barrier(2)

        def create(n):
            barrier.wait(timeout=10)
            target = self.secrets_dir / f'{n}.json'
            return team_access.issue(self.data, **args, confirm=confirm, secret_out=target)

        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(create, (1, 2))
        self.assertNotEqual(first['created'], second['created'])
        self.assertEqual(len(list(self.secrets_dir.iterdir())), 1)
        key_id = first['key']['id']
        self.assertEqual(second['key']['id'], key_id)
        self.assertEqual(team_access.list_guests(self.data)['count'], 1)
        team_access.revoke(self.data, key_id=key_id)
        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute('SELECT key_id, operation FROM audit_log WHERE object_id=? ORDER BY rowid',
                                (key_id,)).fetchall()
        self.assertEqual(rows, [('local-owner', 'key.create'), ('local-owner', 'key.revoke')])

    def test_no_key_visible_before_verified_delivery_or_after_failed_commit(self):
        args = dict(guest='One', collections=['col-pub-a'])
        confirm = team_access.preview(self.data, **args)['confirm']
        target = self.secrets_dir / 'recipient.json'
        writer = team_access._write_secret_fd

        def corrupt(fd, payload):
            self.assertEqual(team_access.list_guests(self.data)['count'], 0)
            writer(fd, payload[:-1])

        for patch in (
            mock.patch.object(team_access, '_write_secret_fd', side_effect=corrupt),
            mock.patch.object(team_access._GuestTransaction, 'publish', side_effect=sqlite3.OperationalError),
            mock.patch.object(team_access.os, 'fsync', side_effect=OSError),
        ):
            with patch, self.assertRaises(team_access.TeamAccessError):
                team_access.issue(self.data, **args, confirm=confirm, secret_out=target)
            self.assertFalse(target.exists())
            self.assertEqual(team_access.list_guests(self.data)['count'], 0)

    @unittest.skipUnless(os.name == 'posix', 'POSIX descriptor and mode checks')
    def test_replaced_secret_file_is_preserved_and_key_rolled_back(self):
        args = dict(guest='One', collections=['col-pub-a'])
        confirm = team_access.preview(self.data, **args)['confirm']
        target = self.secrets_dir / 'recipient.json'
        writer = team_access._write_secret_fd

        def replace(fd, payload):
            writer(fd, payload)
            target.rename(self.secrets_dir / 'moved.json')
            target.write_bytes(b'preserve')

        with mock.patch.object(team_access, '_write_secret_fd', side_effect=replace):
            with self.assertRaises(team_access.TeamAccessError):
                team_access.issue(self.data, **args, confirm=confirm, secret_out=target)
        self.assertEqual(target.read_bytes(), b'preserve')
        self.assertEqual(team_access.list_guests(self.data)['count'], 0)

    def test_private_paths_and_sanitized_preview(self):
        marker = 'pwk_fixture_private_marker'
        with closing(sqlite3.connect(self.db_path, isolation_level=None)) as conn:
            db.rename_collection(conn, 'col-pub-a', marker)
            conn.execute('UPDATE pools SET policy_json=? WHERE id=?', (json.dumps({'note': marker}), 'pool-pub-a'))
        args = ('--guest', 'О' * 48, '--collection', 'col-pub-a', '--pool', 'pool-pub-a')
        code, out, err, preview = self._preview(*args)
        self.assertEqual(code, 0)
        self.assertNotIn(marker, out + err)
        for folder in (self.data, self.data / 'exports'):
            code, out, err, result = self._issue(*args, '--confirm', preview['confirm'],
                                                 '--secret-out', str(folder / 'new.json'))
            self.assertEqual(code, 1)
            self.assertEqual(result['code'], 'invalid_secret_path')
            self.assertFalse((folder / 'new.json').exists())
        code, out, err, result = self._issue(*args, '--confirm', preview['confirm'],
                                             '--secret-out', str(self.secrets_dir / (marker + '.json')))
        self.assertEqual(code, 0)
        self.assertNotIn(marker, out + err)
        self.assertEqual(team_access.list_guests(self.data)['count'], 1)
        self.assertNotIn(marker, _run_cli('list', '--data', str(self.data), marker)[2])

    def test_live_grant_is_read_only_and_invalid_after_membership_change(self):
        args = dict(guest='One', collections=['col-pub-a'], pools_ids=['pool-pub-a'])
        confirm = team_access.preview(self.data, **args)['confirm']
        target = self.secrets_dir / 'one.json'
        team_access.issue(self.data, **args, confirm=confirm, secret_out=target)
        secret = json.loads(target.read_text(encoding='utf-8'))['secret']
        with offline_network() as problems:
            server = api.make_control_api(self.data, host='127.0.0.1', port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def check(path, status, method='GET', body=None):
                    actual, result, _ = _http_json(server.server_port, method, '/v1/' + path,
                                                   token=secret, body=body)
                    self.assertEqual(actual, status, path)
                    for marker in (self.ep_priv, self.ep_b, '203.0.113.30', '198.51.100.20'):
                        self.assertNotIn(marker, json.dumps(result))

                for route in ('pools/pool-pub-a/members', 'collections/col-pub-a/members',
                              'results', 'results/top', 'results/random'):
                    check(route, 200)
                check('results/selection?endpoint_ids=' + self.ep_a, 403)
                for op, body in (('acquire', dict(count=1, ttl_s=60)),
                                 ('lease', dict(lease_id='nonexistent', ttl_s=60)),
                                 ('release', dict(lease_id='nonexistent'))):
                    check('reservations/' + op, 403, 'POST', dict(pool_id='pool-pub-a', **body))
                check('collections/col-pub-a', 403, 'PATCH', {'name': 'changed'})
                check('collections/col-pub-a', 403, 'DELETE', {})
                with closing(sqlite3.connect(self.db_path, isolation_level=None)) as conn:
                    for member in (self.ep_b, self.ep_priv):
                        conn.execute("INSERT INTO membership(collection_id,endpoint_id,added_at,origin) "
                                     "VALUES ('col-pub-a',?,?,'manual')", (member, self.now))
                        check('collections/col-pub-a/members', 403)
                        check('results', 403)
                        conn.execute("DELETE FROM membership WHERE collection_id='col-pub-a' AND endpoint_id=?",
                                     (member,))
                    conn.execute("INSERT INTO pool_member(pool_id,endpoint_id,state,admitted_at) "
                                 "VALUES ('pool-pub-a',?,'active',?)", (self.ep_b, self.now))
                    check('pools/pool-pub-a/members', 403)
                    conn.execute("DELETE FROM pool_member WHERE pool_id='pool-pub-a' AND endpoint_id=?",
                                 (self.ep_b,))
                    check('collections', 200)
                    conn.execute("UPDATE collections SET kind='private' WHERE id='col-pub-a'")
                    check('collections', 403)
                    check('pools', 403)
                    check('results', 403)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(5)
            problems.collect_children()
            self.assertFalse(problems)

    def test_never_grants_leaky_or_privileged_permissions(self):
        for forbidden in ('read.status', 'read.results.detail', 'read.export.artifact',
                          'admin.keys', 'collections.write', 'pools.write', 'export.secret'):
            self.assertNotIn(forbidden, team_access.GUEST_ALLOWED_PERMISSIONS)


if __name__ == '__main__':  # pragma: no cover
    unittest.main()
