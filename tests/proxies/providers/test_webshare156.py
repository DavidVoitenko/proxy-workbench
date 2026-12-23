"""One explicit address, with and without Webshare's optional selector count."""
import unittest

from proxy_workbench.proxies.providers import replacement_webshare as online
from tests.proxies.providers import test_provider_preview176 as preview, test_queuedesk322 as queue
from tests.proxies.own import test_provider_sync as fixture


def compact(record):
    selector = record['to_replace'].copy()
    assert selector.pop('count') == 1
    return dict(record, to_replace=selector)


class EchoForms(queue.Queue, unittest.TestCase):
    setUp = queue.Actions.setUp
    start_server = queue.Actions.start_server

    def test_explicit_approval_stays_bound_through_compact_replies(self):
        self.estimate = compact(self.estimate)
        submit = self.prepare()
        self.assertEqual(self.live, [])
        self.queue.extend([self.plan, self.inventory, compact(self.job), fixture.page(self.pair)])
        result = self.post(submit)
        self.assertTrue(result['provider_confirmed'])
        self.assertEqual(self.live, [preview.IP])
        self.post(submit, 'queue_out_of_order')
        self.assertEqual(self.live, [preview.IP])

    def test_lost_preview_can_be_found_and_verified_without_another_post(self):
        self.interrupted()
        self.detail = compact(self.detail)
        saved = self.lookup()
        self.queue.extend([self.plan, self.inventory, self.detail])
        self.assertEqual(self.post(saved)['state'], 'validated')
        self.assertTrue(all(call[0] == 'GET' for call in self.calls))
        self.assertEqual(self.live, [])

    def test_never_infer_a_different_scope_or_a_replacement_count(self):
        base = compact(preview.job('validated'))
        selector = base['to_replace']
        for fields in [dict(to_replace=dict(selector, count=n)) for n in (False, True, 0, 1.0, 2, None, '1')] + [
                dict(to_replace=dict(selector, ip_addresses=[])),
                dict(to_replace=dict(selector, ip_addresses=[preview.IP, preview.IP])),
                dict(to_replace=dict(selector, ip_addresses=['192.0.2.2'])),
                dict(to_replace=dict(selector, country='US')),
                dict(to_replace=dict(selector, type='ip_range')),
                dict(replace_with=[dict(type='any')]), dict(replace_with=[dict(type='any', count=True)]),
                dict(proxies_added=2), dict(proxies_removed=2), dict(dry_run=False)]:
            with self.subTest(fields=fields), self.assertRaisesRegex(online._Refused, 'preview_mismatch'):
                online._validate(dict(base, **fields), preview.BODY, preview.JOB, preview.PLAN)
