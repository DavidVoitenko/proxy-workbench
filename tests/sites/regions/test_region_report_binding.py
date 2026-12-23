"""Offline producer/adapter/consumer contract. No raw proxy or remote connection."""
from dataclasses import replace
import io
import json
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.sites import browser_check as bc
from proxy_workbench.sites.regions import qa, report as rr
from tests.support.offline_guard import offline_network
from tests.sites.test_browser_check import _fake_ok


NOW = 1_800_000_000
PORTS = (49531, 49532)
NAMES = ('192.0.2.117', 'sec_' + 'a' * 32)
OPTIONS = dict(url='https://owner.invalid/private-page', domain='owner.invalid', confirm_owner='owner.invalid',
               ready_selector='#private-marker', ready_text='private-ready', owner_meta='private-proof',
               ports=PORTS[::-1], delay_ms=0)


def detached(doc):
    return json.loads(json.dumps(doc))


def measure(**changes):
    return bc.run(**dict(OPTIONS, **changes), now=NOW, runner=lambda port, *_:
                  _fake_ok() if port == PORTS[0] else _fake_ok(dom_ready=False, code='dom_timeout'))


class BindingTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        entries = qa.parse_profile(dict(schema=1, host=qa.HOST, ports=[
            dict(name=label, port=port, country=country)
            for label, port, country in zip(NAMES, PORTS, ('DE', 'US'))]))
        self.geo = qa.report([qa.RegionResult(e, qa.VERIFIED, 'ok', e.country, '203.0.113.88', 2)
                              for e in entries], now=NOW)
        self.browser = measure()
        self.cfg = bc.validate_config(**OPTIONS)
        self.adapter = rr.RunAdapter(now=NOW)
        self.adapter.bind_region_qa(self.geo)

    def bind(self):
        self.adapter.bind_browser_config(self.browser, self.cfg)
        return detached(self.adapter.link_manifest())

    def build(self, manifest):
        return rr.build_report(region_qa_doc=self.geo, browser_check_docs=[detached(self.browser)],
                               link_docs=[manifest], now=NOW)

    def test_only_opt_in_binding_changes_json_and_reversed_order_survives_reload(self):
        self.assertEqual(self.browser, measure())
        self.assertEqual(set(self.browser), {'schema', 'checked_at', 'config', 'totals', 'results',
                                             'stopped_early', 'stop_code', 'stop_reason'})
        standard = detached(self.browser)
        manifest = self.bind()
        self.assertEqual(set(self.browser) - set(standard), {'measurement_id'})
        self.assertEqual(self.browser['config'], standard['config'])
        result = self.build(manifest)
        self.assertTrue(result['sources']['linked'])
        self.assertEqual([(row['country'], row['verdict']) for row in result['countries']],
                         [('DE', 'open'), ('US', 'marker_failed')])
        public = json.dumps(self.browser) + json.dumps(result) + rr.render_text(result)
        for marker in (*NAMES, '203.0.113.88', 'private-', 'owner.invalid'):
            self.assertNotIn(marker, public)
        for port in PORTS:
            self.assertNotRegex(public, rf'\b{port}\b')
        self.assertFalse(any('port' in row for row in result['ports']))

    def test_swapped_slots_or_relabelled_geography_do_not_reassign_results(self):
        original = self.bind()
        altered = detached(original)
        for slot, port in zip(altered['browser_checks'][0]['slots'], PORTS):
            slot['port'] = port
        with self.assertRaisesRegex(rr.RegionReportError, 'slot_mapping_mismatch'):
            self.build(altered)
        for row, country in zip(self.geo['countries'], ('US', 'DE')):
            row.update(expected_country=country, observed_country=country)
        original['region_qa']['sha256'] = rr.canonical_digest(self.geo)
        with self.assertRaisesRegex(rr.RegionReportError, 'slot_mapping_mismatch'):
            self.build(original)

    def test_binding_detects_wrong_config_before_registration(self):
        for change in (dict(ports=PORTS), dict(ready_text=None), dict(owner_meta=None),
                       dict(ready_selector='#other'), dict(target_url=OPTIONS['url'] + '2')):
            with self.subTest(field=next(iter(change))), self.assertRaises(rr.RegionReportError):
                self.adapter.bind_browser_config(self.browser, replace(self.cfg, **change))
        self.assertNotIn('measurement_id', self.browser)
        self.bind()

    def test_detached_or_manually_declared_slots_do_not_prove_a_country(self):
        original = self.browser
        self.browser = detached(original)
        for manual in (False, True):
            with self.subTest(manual=manual):
                adapter = rr.RunAdapter(now=NOW)
                adapter.bind_region_qa(self.geo)
                if manual:
                    adapter.bind_browser_check(original, ports=PORTS, page_id=adapter.page_id_from_config(self.cfg))
                else:
                    adapter.bind_browser_config(self.browser, self.cfg)
                result = self.build(adapter.link_manifest())
                self.assertFalse(result['sources']['linked'])
                self.assertEqual(result['totals']['indeterminate'], 2)
                for row in result['ports']:
                    self.assertIn('browser_binding_unverified', row['reasons'])
                    self.assertIsNone(row['browser'])

    def test_same_second_and_same_counters_cannot_replace_a_bound_page(self):
        other = measure(url=OPTIONS['url'] + '2')
        self.assertEqual(self.browser, other)
        manifest = self.bind()
        self.browser = other
        with self.assertRaisesRegex(rr.RegionReportError, 'browser_check_digest_mismatch'):
            self.build(manifest)

    def test_only_the_original_unmodified_measurement_can_be_bound(self):
        self.browser['results'][1]['latency_ms'] += 1
        with self.assertRaises(rr.RegionReportError):
            self.bind()

    def test_false_readiness_is_rejected_even_with_matching_totals(self):
        for key, value in (('dom.checked', False), ('http.reached', False), ('http.status', None),
                           ('http.status', 429), ('http.status', 500), ('http.status', 204),
                           ('network_error', True), ('timed_out', True), ('latency_ms', 10**400)):
            doc = detached(self.browser)
            row = doc['results'][1]
            if '.' in key:
                part, field = key.split('.')
                row[part][field] = value
            else:
                row[key] = value
                if key != 'latency_ms':
                    doc['totals']['timeouts' if key == 'timed_out' else 'network_errors'] += 1
            with self.subTest(key=key, value=value), self.assertRaisesRegex(rr.RegionReportError,
                                                                          'invalid_browser_check'):
                rr.validate_browser_check(doc)

    def test_extreme_timeout_is_a_fixed_cli_error(self):
        self.browser['config']['timeout_s'] = 10**400
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        args = []
        for flag, doc in (('--region-qa', self.geo), ('--browser-check', self.browser)):
            path = folder / flag[2:]
            path.write_text(json.dumps(doc))
            args.extend((flag, str(path)))
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(rr.main(args, now=NOW, stdout=out, stderr=err), 2)
        self.assertFalse(out.getvalue())
        self.assertEqual(json.loads(err.getvalue())['error'], 'invalid_browser_check')
