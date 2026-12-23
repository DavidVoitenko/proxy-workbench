"""Each private API read recomputes its own proof and reloads its current grants."""
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, keys as apikeys, v1 as apiv1
from tests.proxies.checks import test_private_api162 as search
from tests.web.api.test_apiv1_service import get


class RequestValidation(unittest.TestCase):
    now = search.PrivateJobMatches.now

    def setUp(self):
        search.PrivateJobMatches.setUp(self)
        search.PrivateJobMatches.prepare(self, 130, reused_from=128)
        manager = self.manager = api.key_manager(self.work.data)
        self.addCleanup(manager.conn.close)
        self.addCleanup(self.client.service._progress_version.close)
        self.addCleanup(self.client.service._close_stream_reader)
        manager._now = lambda: self.now
        admin = manager.bootstrap_admin(local_trusted=True, name='Temporary admin')
        self.admin = manager.authenticate(admin.secret)
        self.key = manager.create(actor=self.admin, name='Job reader',
                                  permissions=['jobs.read', 'read.results', 'read.results.detail'],
                                  scope={'collections': [self.group]})
        self.client.keys = apiv1.ApiKeyStore(manager)

    def read(self, *, key=None, tag='', wait=''):
        return get(self.client, '/v1/jobs/' + self.job.id, key=self.key.secret if key is None else key,
                   headers={'If-None-Match': tag}, query='matches=true&progress=true' + wait)

    def test_one_derivation_per_request_including_poll_and_fresh_grants_on_each_pass(self):
        with patch.object(apikeys, '_hash_secret', wraps=apikeys._hash_secret) as derive, \
                patch.object(self.manager, '_row_by_prefix', wraps=self.manager._row_by_prefix) as read:
            first = self.read()
            self.assertEqual(first.status_code, 200)
            self.assertEqual(derive.call_count, 1)
            self.assertGreaterEqual(read.call_count, 2)
            read.reset_mock()
            second = self.read(tag=dict(first.headers)['ETag'], wait='&wait_s=0.01')
            self.assertEqual(second.status_code, 304)
            self.assertEqual(derive.call_count, 2)
            self.assertGreaterEqual(read.call_count, 3)
            self.assertEqual(self.read().status_code, 200)
            self.assertEqual(derive.call_count, 3)
        self.assertFalse(vars(apikeys._verification))

    def changed(self, action):
        invoke = self.client.service.invoke

        def after(*args, **kwargs):
            body = invoke(*args, **kwargs)
            action()
            return body

        with patch.object(self.client.service, 'invoke', after):
            response = self.read()
        self.assertNotIn('ETag', dict(response.headers))
        self.assertNotIn(b'192.0.2.', response.body)
        self.assertFalse(vars(apikeys._verification))
        return response

    def test_revoke_after_scan(self):
        result = self.changed(lambda: self.manager.revoke(self.key.info.id, actor=self.admin))
        self.assertEqual(result.status_code, 401)

    def test_rotation_after_scan(self):
        result = self.changed(lambda: self.manager.rotate(self.key.info.id, actor=self.admin))
        self.assertEqual(result.status_code, 401)

    def test_new_verifier_with_same_salt_is_compared_again(self):
        def replace():
            self.manager.conn.execute("UPDATE api_keys SET verifier=? WHERE id=?",
                                      (apikeys._b64encode(bytes(32)), self.key.info.id))
            self.manager.conn.commit()
        self.assertEqual(self.changed(replace).status_code, 401)

    def test_nested_scope_and_changed_secret_never_share_authorization(self):
        with patch.object(apikeys, '_hash_secret', wraps=apikeys._hash_secret) as derive:
            with apikeys.request_verification():
                self.manager.authenticate(self.key.secret)
                self.manager.authenticate(self.key.secret)
                self.assertEqual(derive.call_count, 1)
                self.assertEqual(self.read().status_code, 200)
                self.assertEqual(derive.call_count, 2)
                self.manager.authenticate(self.key.secret)
                self.assertEqual(derive.call_count, 2)
                with self.assertRaises(apikeys.ApiKeyError):
                    self.manager.authenticate(self.key.secret[:-1] + ('A' if self.key.secret[-1] != 'A' else 'B'))
                self.assertGreaterEqual(derive.call_count, 3)
        self.assertFalse(vars(apikeys._verification))
