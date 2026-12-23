"""Exercise service-evidence through stored jobs and the native TLS exception mapper."""
import json
import os
import ssl
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import history
from proxy_workbench.base.diagnostics import check_control
from tests.proxies.jobs import test_history207 as native


def _reply(value):
    if value in ('cert', 'tls'):
        cause = ssl.SSLCertVerificationError if value == 'cert' else ssl.SSLError
        raise httpx.ConnectError('PRIVATE') from cause('PRIVATE')
    if value == 'connect':
        raise httpx.ConnectError('PRIVATE TLS_CERT_INVALID')
    return value


class HttpsComparison(unittest.TestCase):
    cli = native.SavedDNS.cli
    batch = native.SavedDNS.batch
    edit = native.SavedDNS.edit

    def setUp(self):
        native.SavedDNS.setUp(self)
        native.SavedDNS.prepare(self)
        self.at = native._START

    def job(self, first, direct, *, sibling=200, delay=5, tcp=True):
        at = self.at
        self.at += 90
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, self.profile, 1, budgets={'workers': 1})
        items = jobrunner.queue_items(self.workbench, db.PUBLIC_COLLECTION_ID)
        paths = {f'http://192.0.2.{i}:8080': outcome for i, outcome in enumerate(first, 1)}

        def client(proxy, config):
            def reply(request):
                value = paths[proxy] if request.url.host == 'one.invalid' else sibling
                return httpx.Response(_reply(value), content=b'PRIVATE')
            return httpx.AsyncClient(transport=httpx.MockTransport(reply), trust_env=False)

        with (patch('time.time', return_value=at), patch.object(jobs.JobStore, '_now', return_value=at),
              patch.object(proxytool, 'proxy_client', client)):
            job = self.workbench.jobs().submit('check', scope, items)
            result, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(result['state'], 'succeeded', result)

        def probe(item, limits):
            if item.kind == 'http':
                return diagnostics._control_http_status(_reply(direct))
            if item.kind == 'connect' and not tcp:
                return dict(ok=False, code='DEVICE_NETWORK_DOWN')
            return dict(ok=True)

        if direct:
            control = check_control(targets=self.config['targets'], checker=probe).to_dict()
            history.save_control(self.conn, self.config, self.profile, 1, control, at+2, at+delay)
        return job.id

    def review(self, key=None):
        result = self.batch(key)['https_comparison']
        self.assertNotIn('ConnectError', json.dumps(result))
        self.assertNotIn(self.config['request_profile_digest'], json.dumps(result))
        return result

    def test_one_path_and_successful_native_connect(self):
        key = self.job([200, 'cert', 200], 200)
        result = self.review()
        self.assertEqual((result['finding'], result['stage']), ('path', 'certificate_verification'), result)
        self.assertEqual((result['passed_paths'], result['direct_status']), (2, 200))
        self.assertIn('trust chain', result['recommendation'])
        self.assertFalse(result['latest_window_fresh'])
        item = self.conn.execute('SELECT endpoint_id FROM job_item WHERE job_id=? ORDER BY rowid LIMIT 1 OFFSET ?',
                                 (key, result['failed_item'] - 1)).fetchone()
        self.assertEqual(item[0], db.endpoint_id('http://192.0.2.2:8080'))
        self.conn.execute("""UPDATE observations SET verdict=json_set(verdict,
            '$.samples[0].wire', json('{"connect":true,"status":200}'),
            '$.samples[2].wire', json('{"connect":true,"status":200}')) WHERE endpoint_id=?""", item)
        self.conn.commit()
        self.assertEqual(self.review(), result)
        self.conn.execute("""UPDATE observations SET verdict=json_set(verdict,
            '$.samples[2].wire.status', 503) WHERE endpoint_id=?""", item)
        self.conn.commit()
        self.assertEqual(self.review()['finding'], 'unknown')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_desktop_displays_saved_tls_evidence_without_a_new_check(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        self.job([200, 'cert', 200], 200)
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        page.locator('#compare-local-job').click()
        detail = page.locator('#local-attempt-detail [data-https-comparison="path"]')
        expect(detail).to_contain_text('Certificate verification failed')
        expect(detail).to_contain_text('Only proxy path')
        expect(detail).to_contain_text('Keep verification enabled')
        expect(detail).to_contain_text('saved checks have expired')
        expect(detail).not_to_contain_text('workspace.')
        expect(detail).not_to_contain_text('192.0.2.')

    def test_shared_direct_and_proxy_scope(self):
        for value, stage in (('tls', 'tls_negotiation'), ('cert', 'certificate_verification'),
                             (500, 'http'), (403, 'http')):
            for proxied, direct, finding in ((value, value, 'shared'), (value, 200, 'proxy_paths'),
                                             (200, value, 'direct_only')):
                with self.subTest(value=value, finding=finding):
                    result = self.review(self.job([proxied]*3, direct))
                    self.assertEqual((result['finding'], result['stage']), (finding, stage), result)
                    self.assertEqual(result['http_status'], value if stage == 'http' else None)
                    self.assertEqual(result['direct_stage'], 'none' if direct == 200 else stage)
                    self.assertNotIn('failed_item', result)

    def test_ambiguous_controls_siblings_and_paths(self):
        for paths, direct, options in (
                (['tls']*3, 'cert', {}), (['tls']*3, 500, {}), (['connect']*3, 200, {}),
                (['cert']*3, 200, {'sibling': 'tls'}), (['cert']*3, 200, {'tcp': False}),
                (['tls', 200, 'cert'], 200, {}), ([200, 'tls', 200], 'tls', {}),
                ([200]*3, None, {}), (['cert']*3, 200, {'delay': 61}),
                ([500, 503, 500], 500, {}), ([200]*3, 429, {})):
            with self.subTest(paths=paths, direct=direct, options=options):
                result = self.review(self.job(paths, direct, **options))
                self.assertEqual((result['finding'], result['stage']), ('unknown', 'unknown'), result)
                self.assertNotIn('failed_item', result)

    def test_control_binding_and_time(self):
        old = self.job(['tls']*3, 'tls', delay=60)
        new = self.job([200]*3, 200)
        self.assertEqual(self.review(old)['finding'], 'shared')
        self.assertEqual(self.review()['finding'], 'passed')
        self.conn.execute('UPDATE checkpoint SET state_json=(SELECT state_json FROM checkpoint WHERE job_id=? '
                          'AND name=?) WHERE job_id=? AND name=?', (old, history._CONTROL, new, history._CONTROL))
        self.conn.commit()
        self.assertEqual(self.review()['reason'], 'control_unusable')
        self.edit(old, lambda r: r.update(valid_until=native._START+60))
        self.assertEqual(self.review(old)['finding'], 'unknown')

    def test_inconsistent_saved_fields(self):
        for change in (lambda r: r['samples'][0].update(error_code='TLS_ERROR'),
                       lambda r: r['samples'][0].update(headers_sent=True),
                       lambda r: r['samples'][0].update(proxy_status=502),
                       lambda r: r['samples'][0].update(error='PRIVATE'),
                       lambda r: r['samples'][0].update(tls_verified=True),
                       lambda r: r['samples'][1].update(method='HEAD'),
                       lambda r: r['samples'][1].update(tls_binding='PRIVATE'),
                       lambda r: r['probe_targets'][0].update(code='TLS_ERROR'),
                       lambda r: r['probe_targets'][0].update(tls_verified=True),
                       lambda r: r.update(stage='tcp'),
                       lambda r: r['samples'].pop()):
            key = self.job(['cert']*3, 200)
            self.edit(key, change)
            self.assertEqual(self.review(key)['finding'], 'unknown')
