"""Offline unit tests for proxy_workbench.sites.regions.report."""
import io
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import unittest

from proxy_workbench.sites import browser_check
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.sites.regions import qa as region_qa, report as region_report, projects as regional_projects
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
ECHO_URL = 'https://echo.site-owner.example/ip'
TARGET_URL = 'https://app.site-owner.example/checkout'
TARGET_DOMAIN = 'app.site-owner.example'
READY_SELECTOR = '#checkout-ready-token'
READY_TEXT = 'Checkout Loaded'
OWNER_META = 'owner-secret-token-42'

# Synthetic ISO codes and non-routed documentation/test IP ranges only.
COUNTRIES_20 = (
    'DE', 'FR', 'US', 'GB', 'JP', 'CA', 'AU', 'NL', 'SE', 'CH',
    'ES', 'IT', 'PL', 'BR', 'KR', 'SG', 'IN', 'MX', 'NO', 'FI',
)


def _geoip_db_for(country_ips):
    import ipaddress
    seen = set()
    rows = []
    for country, ip_text in country_ips:
        if ip_text in seen:
            continue
        seen.add(ip_text)
        addr = ipaddress.ip_address(ip_text)
        rows.append((addr, addr, country))
    return geoip.CountryDB(rows)


def _make_region_qa(entries, outcomes, *, now=NOW):
    """Run real RegionVerifier with injected synthetic transport and connect."""
    country_ips = []
    answers = {}
    open_ports = set()
    for entry in entries:
        port = entry.port
        spec = outcomes[port]
        if spec.get('open', True):
            open_ports.add(port)
        if 'echo' in spec:
            answers[port] = spec['echo']
        if 'geoip_ip' in spec:
            country_ips.append((spec['geoip_country'], spec['geoip_ip']))
    db = _geoip_db_for(country_ips)

    def fake_fetch(port, url, timeout):
        return answers[port]

    verifier = region_qa.RegionVerifier(
        entries,
        echo_url=ECHO_URL,
        country_db=db,
        samples=1,
        fetch=fake_fetch,
        connect=lambda port, timeout: port in open_ports,
    )
    results = verifier.run()
    return results, region_qa.report(results, now=now)


def _make_browser_check(ports, slot_specs, *, now=NOW, url=TARGET_URL, domain=TARGET_DOMAIN,
                        ready_selector=READY_SELECTOR, ready_text=READY_TEXT,
                        owner_meta=OWNER_META, total_timeout=180.0):
    """Run real browser_check.run() with a synthetic offline runner."""
    config = browser_check.validate_config(
        url=url,
        domain=domain,
        confirm_owner=domain,
        ready_selector=ready_selector,
        ready_text=ready_text,
        owner_meta=owner_meta,
        ports=ports,
        delay_ms=0,
        total_timeout=total_timeout,
    )

    def fake_runner(port, slot, cfg, timeout_s):
        return slot_specs[port]

    report = browser_check.run(
        url=url,
        domain=domain,
        confirm_owner=domain,
        ready_selector=ready_selector,
        ready_text=ready_text,
        owner_meta=owner_meta,
        ports=ports,
        delay_ms=0,
        total_timeout=total_timeout,
        now=now,
        runner=fake_runner,
    )
    return config, report


def _ok_slot(latency_ms=420, http_latency_ms=140, dom_latency_ms=280):
    return {
        'status': 'ok',
        'code': 'ok',
        'http': {'reached': True, 'ok': True, 'status': 200, 'latency_ms': http_latency_ms},
        'dom': {'checked': True, 'ready': True, 'latency_ms': dom_latency_ms},
        'latency_ms': latency_ms,
        'network_error': False,
        'timed_out': False,
    }


class BaseCase(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(self.guard, []))
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def write_json(self, name, doc):
        path = self.tmp / name
        path.write_text(json.dumps(doc), encoding='utf-8')
        return path


class HappyPathAndVerdictTests(BaseCase):
    def test_all_six_verdicts_across_six_countries_and_text_render(self):
        entries = (
            region_qa.PortEntry('de-main', 8901, 'DE'),
            region_qa.PortEntry('fr-slow', 8902, 'FR'),
            region_qa.PortEntry('us-dom', 8903, 'US'),
            region_qa.PortEntry('gb-down', 8904, 'GB'),
            region_qa.PortEntry('jp-unver', 8905, 'JP'),
            region_qa.PortEntry('ca-miss', 8906, 'CA'),
        )
        qa_outcomes = {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.2'), 'geoip_ip': '5.9.10.2', 'geoip_country': 'FR'},
            8903: {'echo': (200, b'5.9.10.3'), 'geoip_ip': '5.9.10.3', 'geoip_country': 'US'},
            8904: {'echo': (200, b'5.9.10.4'), 'geoip_ip': '5.9.10.4', 'geoip_country': 'GB'},
            8905: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},  # mismatch
            8906: {'echo': (200, b'5.9.10.6'), 'geoip_ip': '5.9.10.6', 'geoip_country': 'CA'},
        }
        _results, qa_doc = _make_region_qa(entries, qa_outcomes, now=NOW)
        # Check ports 8901..8904 in browser_check (omit 8905 unverified and 8906 missing).
        bc_ports = [8901, 8902, 8903, 8904]
        bc_specs = {
            8901: _ok_slot(latency_ms=420),
            8902: _ok_slot(latency_ms=3450),  # slow (>= 3000)
            8903: {
                'status': 'failed',
                'code': 'dom_timeout',
                'http': {'reached': True, 'ok': True, 'status': 200, 'latency_ms': 250},
                'dom': {'checked': True, 'ready': False, 'latency_ms': 15000},
                'latency_ms': 15250,
                'network_error': False,
                'timed_out': True,
            },
            8904: {
                'status': 'failed',
                'code': 'connection_reset',
                'http': {'reached': False, 'ok': False, 'status': None, 'latency_ms': None},
                'dom': {'checked': False, 'ready': False, 'latency_ms': None},
                'latency_ms': 180,
                'network_error': True,
                'timed_out': False,
            },
        }
        config, bc_doc = _make_browser_check(bc_ports, bc_specs, now=NOW + 15)

        adapter = region_report.RunAdapter(now=NOW + 20)
        adapter.bind_region_qa(qa_doc)
        adapter.bind_browser_config(bc_doc, config)
        link_doc = adapter.link_manifest()

        rq_path = self.write_json('region-qa.json', qa_doc)
        bc_path = self.write_json('browser-check.json', bc_doc)
        link_path = self.write_json('link.json', link_doc)
        out_json = self.tmp / 'report.json'

        stdout = io.StringIO()
        stderr = io.StringIO()
        rc = region_report.main(
            [
                '--region-qa', str(rq_path),
                '--browser-check', str(bc_path),
                '--link', str(link_path),
                '--slow-ms', '3000',
                '--output', str(out_json),
            ],
            now=NOW + 60,
            stdout=stdout,
            stderr=stderr,
        )
        self.assertEqual(rc, region_report.EXIT_PROBLEMS)
        self.assertEqual(stderr.getvalue(), '')
        self.assertEqual(stdout.getvalue(), '')
        self.assertEqual(stat.S_IMODE(out_json.stat().st_mode), 0o666 if os.name == 'nt' else 0o600)

        raw_json = out_json.read_text(encoding='utf-8')
        # Compact JSON (single line, no pretty indent).
        self.assertEqual(len(raw_json.splitlines()), 1)
        rep = json.loads(raw_json)
        self.assertEqual(rep['schema'], 'region-report/1')
        self.assertEqual(rep['run_id'], link_doc['run_id'])
        self.assertEqual(rep['page_id'], link_doc['page_id'])
        self.assertTrue(rep['freshness']['fresh'])
        self.assertEqual(rep['totals'], {
            'countries': 6,
            'ports': 6,
            'open': 1,
            'slow': 1,
            'marker_failed': 1,
            'unavailable': 1,
            'country_unverified': 1,
            'indeterminate': 1,
        })
        self.assertEqual(rep['comparison'], {
            'fastest_ok_country': 'DE',
            'fastest_ok_ms': 420,
            'slowest_ok_country': 'FR',
            'slowest_ok_ms': 3450,
            'median_ok_ms': 1935,
            'by_verdict': {
                'open': ['DE'],
                'slow': ['FR'],
                'marker_failed': ['US'],
                'unavailable': ['GB'],
                'country_unverified': ['JP'],
                'indeterminate': ['CA'],
            },
        })
        by_country = {row['country']: row for row in rep['countries']}
        self.assertEqual(by_country['JP']['reasons'], ['country_mismatch'])
        self.assertEqual(by_country['CA']['reasons'], ['browser_result_missing'])
        self.assertEqual(by_country['US']['reasons'], ['dom_timeout'])
        self.assertEqual(by_country['GB']['reasons'], ['connection_reset'])

        text_out = io.StringIO()
        rc_text = region_report.main(
            [
                '--region-qa', str(rq_path),
                '--browser-check', str(bc_path),
                '--link', str(link_path),
                '--format', 'text',
            ],
            now=NOW + 60,
            stdout=text_out,
            stderr=io.StringIO(),
        )
        self.assertEqual(rc_text, region_report.EXIT_PROBLEMS)
        text = text_out.getvalue()
        self.assertIn('region-report: 6 countries (6 ports)', text)
        self.assertIn('fastest DE 420ms, median 1935ms, slowest FR 3450ms', text)
        self.assertIn('de-main', text)
        self.assertIn('country_mismatch', text)
        self.assertIn('browser_result_missing', text)

    def test_clean_two_and_twenty_country_boundaries(self):
        # 2 countries -> OK (exit 0)
        entries_2 = (
            region_qa.PortEntry('de', 8901, 'DE'),
            region_qa.PortEntry('us', 8902, 'US'),
        )
        _, qa_2 = _make_region_qa(entries_2, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.2'), 'geoip_ip': '5.9.10.2', 'geoip_country': 'US'},
        })
        cfg_2, bc_2 = _make_browser_check([8901, 8902], {8901: _ok_slot(300), 8902: _ok_slot(500)})
        ad_2 = region_report.RunAdapter(now=NOW)
        ad_2.bind_region_qa(qa_2)
        ad_2.bind_browser_config(bc_2, cfg_2)
        rc = region_report.main(
            [
                '--region-qa', str(self.write_json('rq2.json', qa_2)),
                '--browser-check', str(self.write_json('bc2.json', bc_2)),
                '--link', str(self.write_json('lk2.json', ad_2.link_manifest())),
            ],
            now=NOW + 10,
            stdout=io.StringIO(),
            stderr=io.StringIO(),
        )
        self.assertEqual(rc, region_report.EXIT_OK)

        # 20 countries -> OK (exit 0)
        entries_20 = tuple(
            region_qa.PortEntry(f'c-{i}', 8901 + i, code)
            for i, code in enumerate(COUNTRIES_20)
        )
        outcomes_20 = {
            8901 + i: {
                'echo': (200, f'5.9.10.{10 + i}'.encode()),
                'geoip_ip': f'5.9.10.{10 + i}',
                'geoip_country': code,
            }
            for i, code in enumerate(COUNTRIES_20)
        }
        _, qa_20 = _make_region_qa(entries_20, outcomes_20)
        ports_20 = [8901 + i for i in range(20)]
        specs_20 = {8901 + i: _ok_slot(200 + i * 20) for i in range(20)}
        cfg_20, bc_20 = _make_browser_check(ports_20, specs_20)
        ad_20 = region_report.RunAdapter(now=NOW)
        ad_20.bind_region_qa(qa_20)
        ad_20.bind_browser_config(bc_20, cfg_20)
        rep_20 = region_report.build_report(
            region_qa_doc=qa_20,
            browser_check_docs=[bc_20],
            link_docs=[ad_20.link_manifest()],
            now=NOW + 5,
        )
        self.assertEqual(rep_20['totals']['countries'], 20)
        self.assertEqual(rep_20['totals']['open'], 20)
        self.assertFalse(region_report.has_problems(rep_20))

    def test_country_count_below_two_or_above_twenty_rejected(self):
        # 1 country -> rejected
        entries_1 = (region_qa.PortEntry('de', 8901, 'DE'),)
        _, qa_1 = _make_region_qa(entries_1, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
        })
        with self.assertRaises(region_report.RegionReportError) as ctx1:
            region_report.build_report(region_qa_doc=qa_1, now=NOW)
        self.assertEqual(ctx1.exception.code, 'too_few_countries')

        # 21 countries -> rejected
        codes_21 = COUNTRIES_20 + ('DK',)
        entries_21 = tuple(
            region_qa.PortEntry(f'c-{i}', 8901 + i, code)
            for i, code in enumerate(codes_21)
        )
        outcomes_21 = {
            8901 + i: {
                'echo': (200, f'5.9.10.{10 + i}'.encode()),
                'geoip_ip': f'5.9.10.{10 + i}',
                'geoip_country': code,
            }
            for i, code in enumerate(codes_21)
        }
        _, qa_21 = _make_region_qa(entries_21, outcomes_21)
        with self.assertRaises(region_report.RegionReportError) as ctx21:
            region_report.build_report(region_qa_doc=qa_21, now=NOW)
        self.assertEqual(ctx21.exception.code, 'too_many_countries')

    def test_multi_port_same_country_aggregation(self):
        entries = (
            region_qa.PortEntry('de-1', 8901, 'DE'),
            region_qa.PortEntry('de-2', 8902, 'DE'),
            region_qa.PortEntry('us-1', 8903, 'US'),
            region_qa.PortEntry('us-2', 8904, 'US'),
        )
        _, qa_doc = _make_region_qa(entries, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.2'), 'geoip_ip': '5.9.10.2', 'geoip_country': 'DE'},
            8903: {'echo': (200, b'5.9.10.3'), 'geoip_ip': '5.9.10.3', 'geoip_country': 'US'},
            8904: {'echo': (200, b'5.9.10.4'), 'geoip_ip': '5.9.10.4', 'geoip_country': 'US'},
        })
        cfg, bc_doc = _make_browser_check([8901, 8902, 8903, 8904], {
            8901: _ok_slot(250),
            8902: _ok_slot(3500),  # open + slow => slow
            8903: _ok_slot(200),
            8904: {
                'status': 'failed',
                'code': 'tls_failed',
                'http': {'reached': False, 'ok': False, 'status': None, 'latency_ms': None},
                'dom': {'checked': False, 'ready': False, 'latency_ms': None},
                'latency_ms': 90,
                'network_error': True,
                'timed_out': False,
            },  # open + unavailable => indeterminate (mixed_port_verdicts)
        })
        adapter = region_report.RunAdapter(now=NOW)
        adapter.bind_region_qa(qa_doc)
        adapter.bind_browser_config(bc_doc, cfg)
        rep = region_report.build_report(
            region_qa_doc=qa_doc,
            browser_check_docs=[bc_doc],
            link_docs=[adapter.link_manifest()],
            now=NOW + 10,
        )
        by_country = {c['country']: c for c in rep['countries']}
        self.assertEqual(by_country['DE']['verdict'], 'slow')
        self.assertEqual(by_country['DE']['latency_ms'], 3500)
        self.assertEqual(by_country['US']['verdict'], 'indeterminate')
        self.assertIsNone(by_country['US']['latency_ms'])
        self.assertIn('mixed_port_verdicts', by_country['US']['reasons'])


class LinkingAndAntiMixingTests(BaseCase):
    def test_sharded_multi_stage_links_and_reversed_port_order(self):
        entries = (
            region_qa.PortEntry('de', 8901, 'DE'),
            region_qa.PortEntry('fr', 8902, 'FR'),
            region_qa.PortEntry('us', 8903, 'US'),
        )
        _, qa_doc = _make_region_qa(entries, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.2'), 'geoip_ip': '5.9.10.2', 'geoip_country': 'FR'},
            8903: {'echo': (200, b'5.9.10.3'), 'geoip_ip': '5.9.10.3', 'geoip_country': 'US'},
        })
        # Run browser_check in two batches with reversed/non-sequential port order.
        cfg_a, bc_a = _make_browser_check([8903, 8901], {
            8903: _ok_slot(latency_ms=700),
            8901: _ok_slot(latency_ms=300),
        }, now=NOW + 5)
        cfg_b, bc_b = _make_browser_check([8902], {
            8902: _ok_slot(latency_ms=3200),
        }, now=NOW + 8)

        adapter = region_report.RunAdapter(now=NOW)
        link_geo = adapter.bind_region_qa(qa_doc)
        link_a = adapter.bind_browser_config(bc_a, cfg_a, now=NOW + 5)
        link_b = adapter.bind_browser_config(bc_b, cfg_b, now=NOW + 8)

        # Pass browser checks and links in arbitrary order.
        rep = region_report.build_report(
            region_qa_doc=qa_doc,
            browser_check_docs=[bc_b, bc_a],
            link_docs=[link_b, link_geo, link_a],
            now=NOW + 20,
        )
        by_country = {row['country']: row for row in rep['countries']}
        self.assertEqual(by_country['DE']['verdict'], 'open')
        self.assertEqual(by_country['DE']['latency_ms'], 300)
        self.assertEqual(by_country['US']['verdict'], 'open')
        self.assertEqual(by_country['US']['latency_ms'], 700)
        self.assertEqual(by_country['FR']['verdict'], 'slow')
        self.assertEqual(by_country['FR']['latency_ms'], 3200)

    def test_refuses_joining_browser_check_without_link_no_guessing(self):
        entries = (
            region_qa.PortEntry('de', 8901, 'DE'),
            region_qa.PortEntry('us', 8902, 'US'),
        )
        _, qa_doc = _make_region_qa(entries, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.2'), 'geoip_ip': '5.9.10.2', 'geoip_country': 'US'},
        })
        _, bc_doc = _make_browser_check([8901, 8902], {8901: _ok_slot(200), 8902: _ok_slot(300)})
        with self.assertRaises(region_report.RegionReportError) as ctx:
            region_report.build_report(region_qa_doc=qa_doc, browser_check_docs=[bc_doc], now=NOW + 5)
        self.assertEqual(ctx.exception.code, 'link_required')

    def test_rejects_run_mixing_page_mixing_and_swapped_artifacts(self):
        entries = (
            region_qa.PortEntry('de', 8901, 'DE'),
            region_qa.PortEntry('us', 8902, 'US'),
        )
        _, qa_1 = _make_region_qa(entries, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.2'), 'geoip_ip': '5.9.10.2', 'geoip_country': 'US'},
        }, now=NOW)
        cfg_1, bc_1 = _make_browser_check([8901, 8902], {8901: _ok_slot(200), 8902: _ok_slot(300)}, now=NOW)
        cfg_other_page, bc_other_page = _make_browser_check(
            [8901, 8902],
            {8901: _ok_slot(201), 8902: _ok_slot(301)},
            url='https://app.site-owner.example/pricing',
            ready_selector='#pricing-ready',
            now=NOW,
        )

        # Page mismatch inside RunAdapter
        ad = region_report.RunAdapter(now=NOW)
        ad.bind_region_qa(qa_1)
        ad.bind_browser_config(bc_1, cfg_1)
        with self.assertRaises(region_report.RegionReportError) as ctx_page:
            ad.bind_browser_config(bc_other_page, cfg_other_page)
        self.assertEqual(ctx_page.exception.code, 'page_id_mismatch')

        # Swapped browser_check file -> digest mismatch
        manifest_1 = ad.link_manifest()
        with self.assertRaises(region_report.RegionReportError) as ctx_digest:
            region_report.build_report(
                region_qa_doc=qa_1,
                browser_check_docs=[bc_other_page],
                link_docs=[manifest_1],
                now=NOW + 5,
            )
        self.assertEqual(ctx_digest.exception.code, 'browser_check_digest_mismatch')

        # Different run_id between two link files
        ad_2 = region_report.RunAdapter(now=NOW)
        link_geo_1 = region_report.RunAdapter(now=NOW).bind_region_qa(qa_1)
        link_bc_2 = ad_2.bind_browser_config(bc_1, cfg_1)
        with self.assertRaises(region_report.RegionReportError) as ctx_run:
            region_report.build_report(
                region_qa_doc=qa_1,
                browser_check_docs=[bc_1],
                link_docs=[link_geo_1, link_bc_2],
                now=NOW + 5,
            )
        self.assertEqual(ctx_run.exception.code, 'run_id_mismatch')

        # Page mismatch across two link files with same run_id
        same_run = region_report.generate_run_id()
        ad_p1 = region_report.RunAdapter(run_id=same_run, now=NOW)
        ad_p2 = region_report.RunAdapter(run_id=same_run, now=NOW)
        lk_a = ad_p1.bind_browser_config(bc_1, cfg_1)
        lk_b = ad_p2.bind_browser_config(bc_other_page, cfg_other_page)
        with self.assertRaises(region_report.RegionReportError) as ctx_link_page:
            region_report.merge_links([lk_a, lk_b])
        self.assertEqual(ctx_link_page.exception.code, 'page_id_mismatch')

    def test_rejects_duplicate_port_unknown_port_and_missing_bound_artifact(self):
        entries = (
            region_qa.PortEntry('de', 8901, 'DE'),
            region_qa.PortEntry('us', 8902, 'US'),
        )
        _, qa_doc = _make_region_qa(entries, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.2'), 'geoip_ip': '5.9.10.2', 'geoip_country': 'US'},
        })
        cfg_a, bc_a = _make_browser_check([8901], {8901: _ok_slot(200)})
        cfg_b, bc_b = _make_browser_check([8901], {8901: _ok_slot(210)})

        ad = region_report.RunAdapter(now=NOW)
        ad.bind_region_qa(qa_doc)
        ad.bind_browser_config(bc_a, cfg_a)
        with self.assertRaises(region_report.RegionReportError) as ctx_dup:
            ad.bind_browser_config(bc_b, cfg_b)
        self.assertEqual(ctx_dup.exception.code, 'duplicate_browser_port')

        # Port not in geo source
        cfg_unknown, bc_unknown = _make_browser_check([8999], {8999: _ok_slot(200)})
        ad_unknown = region_report.RunAdapter(now=NOW)
        ad_unknown.bind_region_qa(qa_doc)
        ad_unknown.bind_browser_config(bc_unknown, cfg_unknown)
        with self.assertRaises(region_report.RegionReportError) as ctx_unknown:
            region_report.build_report(
                region_qa_doc=qa_doc,
                browser_check_docs=[bc_unknown],
                link_docs=[ad_unknown.link_manifest()],
                now=NOW + 5,
            )
        self.assertEqual(ctx_unknown.exception.code, 'browser_port_not_in_geo_source')

        # Missing bound browser check
        cfg_1, bc_1 = _make_browser_check([8901, 8902], {8901: _ok_slot(200), 8902: _ok_slot(220)})
        ad_miss = region_report.RunAdapter(now=NOW)
        ad_miss.bind_region_qa(qa_doc)
        ad_miss.bind_browser_config(bc_1, cfg_1)
        with self.assertRaises(region_report.RegionReportError) as ctx_miss:
            region_report.build_report(
                region_qa_doc=qa_doc,
                browser_check_docs=[],
                link_docs=[ad_miss.link_manifest()],
                now=NOW + 5,
            )
        self.assertEqual(ctx_miss.exception.code, 'missing_bound_browser_check')


class RegionalProjectsIntegrationTests(BaseCase):
    def test_regional_projects_only_and_consistent_pair_and_conflict(self):
        entries = (
            region_qa.PortEntry('de', 8901, 'DE'),
            region_qa.PortEntry('us', 8902, 'US'),
            region_qa.PortEntry('fr', 8903, 'FR'),
        )
        results, qa_doc = _make_region_qa(entries, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.2'), 'geoip_ip': '5.9.10.2', 'geoip_country': 'US'},
            8903: {'open': False},
        })
        rp_doc = regional_projects.build(results, max_age=120, now=NOW)
        cfg, bc_doc = _make_browser_check([8901, 8902], {8901: _ok_slot(200), 8902: _ok_slot(300)})

        # regional_projects alone + browser_check
        ad_rp = region_report.RunAdapter(now=NOW)
        ad_rp.bind_regional_projects(rp_doc)
        ad_rp.bind_browser_config(bc_doc, cfg)
        rep_rp = region_report.build_report(
            regional_projects_doc=rp_doc,
            browser_check_docs=[bc_doc],
            link_docs=[ad_rp.link_manifest()],
            now=NOW + 60,
        )
        self.assertEqual(rep_rp['thresholds']['max_age_seconds'], 120)
        self.assertTrue(rep_rp['freshness']['fresh'])
        self.assertEqual(rep_rp['totals']['open'], 2)
        self.assertEqual(rep_rp['totals']['country_unverified'], 1)

        # Both consistent artifacts together
        ad_both = region_report.RunAdapter(now=NOW)
        ad_both.bind_region_qa(qa_doc)
        ad_both.bind_regional_projects(rp_doc)
        ad_both.bind_browser_config(bc_doc, cfg)
        rep_both = region_report.build_report(
            region_qa_doc=qa_doc,
            regional_projects_doc=rp_doc,
            browser_check_docs=[bc_doc],
            link_docs=[ad_both.link_manifest()],
            now=NOW + 60,
        )
        self.assertEqual(rep_both['totals']['open'], 2)

        # Conflicting regional_projects vs region_qa
        _, qa_conflict = _make_region_qa(entries, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'open': False},
            8903: {'open': False},
        })
        with self.assertRaises(region_report.RegionReportError) as ctx_conflict:
            region_report.build_report(
                region_qa_doc=qa_conflict,
                regional_projects_doc=rp_doc,
                now=NOW + 10,
            )
        self.assertEqual(ctx_conflict.exception.code, 'geo_sources_conflict')


class FreshnessAndSafetyInvariantsTests(BaseCase):
    def test_stale_artifacts_and_time_gap_become_indeterminate(self):
        entries = (
            region_qa.PortEntry('de', 8901, 'DE'),
            region_qa.PortEntry('us', 8902, 'US'),
        )
        _, qa_doc = _make_region_qa(entries, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.2'), 'geoip_ip': '5.9.10.2', 'geoip_country': 'US'},
        }, now=NOW)
        cfg, bc_doc = _make_browser_check([8901, 8902], {8901: _ok_slot(200), 8902: _ok_slot(250)}, now=NOW + 900)
        ad = region_report.RunAdapter(now=NOW + 900)
        ad.bind_region_qa(qa_doc)
        ad.bind_browser_config(bc_doc, cfg)
        link_doc = ad.link_manifest()

        # Exceeds max_gap (600s < 900s) -> indeterminate
        rep_gap = region_report.build_report(
            region_qa_doc=qa_doc,
            browser_check_docs=[bc_doc],
            link_docs=[link_doc],
            max_gap_seconds=600,
            now=NOW + 910,
        )
        self.assertFalse(rep_gap['freshness']['fresh'])
        self.assertIn('run_time_gap_exceeded', rep_gap['freshness']['issues'])
        self.assertEqual(rep_gap['totals']['indeterminate'], 2)
        self.assertTrue(region_report.has_problems(rep_gap))

        # Exceeds max_age -> indeterminate
        rep_stale = region_report.build_report(
            region_qa_doc=qa_doc,
            browser_check_docs=[bc_doc],
            link_docs=[link_doc],
            max_age_seconds=1800,
            max_gap_seconds=1800,
            now=NOW + 2000,
        )
        self.assertFalse(rep_stale['freshness']['fresh'])
        self.assertIn('region_qa_stale', rep_stale['freshness']['issues'])
        self.assertEqual(rep_stale['totals']['indeterminate'], 2)

    def test_future_timestamp_rejected(self):
        entries = (
            region_qa.PortEntry('de', 8901, 'DE'),
            region_qa.PortEntry('us', 8902, 'US'),
        )
        _, qa_doc = _make_region_qa(entries, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.2'), 'geoip_ip': '5.9.10.2', 'geoip_country': 'US'},
        }, now=NOW + 120)
        with self.assertRaises(region_report.RegionReportError) as ctx:
            region_report.build_report(region_qa_doc=qa_doc, now=NOW)
        self.assertEqual(ctx.exception.code, 'artifact_from_future')

    def test_unverified_port_never_becomes_open_even_if_browser_succeeded(self):
        entries = (
            region_qa.PortEntry('de', 8901, 'DE'),
            region_qa.PortEntry('us', 8902, 'US'),
        )
        _, qa_doc = _make_region_qa(entries, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},  # US unverified
        })
        cfg, bc_doc = _make_browser_check([8901, 8902], {8901: _ok_slot(200), 8902: _ok_slot(210)})
        ad = region_report.RunAdapter(now=NOW)
        ad.bind_region_qa(qa_doc)
        ad.bind_browser_config(bc_doc, cfg)
        rep = region_report.build_report(
            region_qa_doc=qa_doc,
            browser_check_docs=[bc_doc],
            link_docs=[ad.link_manifest()],
            now=NOW + 5,
        )
        by_country = {row['country']: row for row in rep['countries']}
        self.assertEqual(by_country['DE']['verdict'], 'open')
        self.assertEqual(by_country['US']['verdict'], 'country_unverified')
        self.assertEqual(by_country['US']['reasons'], ['country_mismatch', 'browser_ignored_unverified_country'])

    def test_early_stop_refusal_and_skipped_ports_and_tls_unverified(self):
        entries = (
            region_qa.PortEntry('de', 8901, 'DE'),
            region_qa.PortEntry('fr', 8902, 'FR'),
            region_qa.PortEntry('us', 8903, 'US'),
        )
        _, qa_doc = _make_region_qa(entries, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.2'), 'geoip_ip': '5.9.10.2', 'geoip_country': 'FR'},
            8903: {'echo': (200, b'5.9.10.3'), 'geoip_ip': '5.9.10.3', 'geoip_country': 'US'},
        })
        cfg, bc_doc = _make_browser_check([8901, 8902, 8903], {
            8901: _ok_slot(220),
            8902: {
                'status': 'refused',
                'code': 'service_refused',
                'http': {'reached': True, 'ok': False, 'status': 403, 'latency_ms': 110},
                'dom': {'checked': False, 'ready': False, 'latency_ms': None},
                'latency_ms': 110,
                'network_error': False,
                'timed_out': False,
            },
            8903: _ok_slot(250),  # skipped by browser_check.run due to 403 stop!
        })
        ad = region_report.RunAdapter(now=NOW)
        ad.bind_region_qa(qa_doc)
        ad.bind_browser_config(bc_doc, cfg)
        rep = region_report.build_report(
            region_qa_doc=qa_doc,
            browser_check_docs=[bc_doc],
            link_docs=[ad.link_manifest()],
            now=NOW + 5,
        )
        by_country = {row['country']: row for row in rep['countries']}
        self.assertEqual(by_country['DE']['verdict'], 'open')
        self.assertEqual(by_country['FR']['verdict'], 'unavailable')
        self.assertEqual(by_country['FR']['reasons'], ['service_refused'])
        self.assertEqual(by_country['US']['verdict'], 'indeterminate')
        self.assertEqual(by_country['US']['reasons'], ['browser_check_skipped', 'stopped_after_refusal'])
        self.assertTrue(rep['sources']['stopped_early'])
        self.assertEqual(rep['sources']['stop_codes'], ['service_refused'])

        # Unverified TLS in browser_check -> indeterminate
        bc_no_tls = json.loads(json.dumps(bc_doc))
        bc_no_tls['config']['tls_verified'] = False
        ad_tls = region_report.RunAdapter(now=NOW)
        ad_tls.bind_region_qa(qa_doc)
        ad_tls.bind_browser_check(bc_no_tls, ports=[8901, 8902, 8903], page_id=ad_tls.page_id_from_config(cfg))
        rep_tls = region_report.build_report(
            region_qa_doc=qa_doc,
            browser_check_docs=[bc_no_tls],
            link_docs=[ad_tls.link_manifest()],
            now=NOW + 5,
        )
        for row in rep_tls['countries']:
            self.assertEqual(row['verdict'], 'indeterminate')
            self.assertIn('browser_tls_unverified', row['reasons'])

    def test_geo_only_all_unverified_reports_cleanly(self):
        entries = (
            region_qa.PortEntry('de', 8901, 'DE'),
            region_qa.PortEntry('us', 8902, 'US'),
        )
        _, qa_doc = _make_region_qa(entries, {
            8901: {'open': False},
            8902: {'echo': (403, b'')},
        })
        rep = region_report.build_report(region_qa_doc=qa_doc, now=NOW)
        self.assertEqual(rep['totals']['country_unverified'], 2)
        self.assertTrue(region_report.has_problems(rep))


class PrivacyAndHardeningTests(BaseCase):
    def test_zero_secret_leakage_across_link_report_text_and_errors(self):
        entries = (
            region_qa.PortEntry('de', 8901, 'DE'),
            region_qa.PortEntry('us', 8902, 'US'),
        )
        _, qa_doc = _make_region_qa(entries, {
            8901: {'echo': (200, b'5.9.10.77'), 'geoip_ip': '5.9.10.77', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.88'), 'geoip_ip': '5.9.10.88', 'geoip_country': 'US'},
        })
        cfg, bc_doc = _make_browser_check([8901, 8902], {8901: _ok_slot(250), 8902: _ok_slot(350)})
        ad = region_report.RunAdapter(now=NOW)
        ad.bind_region_qa(qa_doc)
        ad.bind_browser_config(bc_doc, cfg)
        link_doc = ad.link_manifest()

        rep = region_report.build_report(
            region_qa_doc=qa_doc,
            browser_check_docs=[bc_doc],
            link_docs=[link_doc],
            now=NOW + 5,
        )
        serialized = '\n'.join([
            json.dumps(link_doc, sort_keys=True),
            json.dumps(rep, sort_keys=True),
            region_report.render_text(rep),
        ])
        for forbidden in (
            '5.9.10.77',
            '5.9.10.88',
            '127.0.0.1',
            ECHO_URL,
            TARGET_URL,
            TARGET_DOMAIN,
            'checkout',
            READY_SELECTOR,
            READY_TEXT,
            OWNER_META,
            'db-ip.com',
            str(self.tmp),
        ):
            self.assertNotIn(forbidden, serialized)

    def test_page_id_sensitive_to_spec_and_random_across_adapters(self):
        key = b'0' * 32
        p1 = region_report.compute_page_id(
            url=TARGET_URL, domain=TARGET_DOMAIN, ready_selector=READY_SELECTOR,
            ready_text=READY_TEXT, owner_meta=OWNER_META, key=key,
        )
        p2 = region_report.compute_page_id(
            url=TARGET_URL, domain=TARGET_DOMAIN, ready_selector=READY_SELECTOR,
            ready_text='Other', owner_meta=OWNER_META, key=key,
        )
        p3 = region_report.compute_page_id(
            url='https://app.site-owner.example/other', domain=TARGET_DOMAIN,
            ready_selector=READY_SELECTOR, ready_text=READY_TEXT, owner_meta=OWNER_META, key=key,
        )
        self.assertNotEqual(p1, p2)
        self.assertNotEqual(p1, p3)
        # Distinct ephemeral keys per RunAdapter prevent cross-run correlation.
        ad1 = region_report.RunAdapter(now=NOW)
        ad2 = region_report.RunAdapter(now=NOW)
        self.assertNotEqual(
            ad1.page_id_for(url=TARGET_URL, domain=TARGET_DOMAIN, ready_selector=READY_SELECTOR),
            ad2.page_id_for(url=TARGET_URL, domain=TARGET_DOMAIN, ready_selector=READY_SELECTOR),
        )

    def test_rejects_symlinks_duplicate_json_keys_nan_extra_fields_and_bad_cli(self):
        entries = (
            region_qa.PortEntry('de', 8901, 'DE'),
            region_qa.PortEntry('us', 8902, 'US'),
        )
        _, qa_doc = _make_region_qa(entries, {
            8901: {'echo': (200, b'5.9.10.1'), 'geoip_ip': '5.9.10.1', 'geoip_country': 'DE'},
            8902: {'echo': (200, b'5.9.10.2'), 'geoip_ip': '5.9.10.2', 'geoip_country': 'US'},
        })
        real_rq = self.write_json('real-rq.json', qa_doc)
        sym_rq = self.tmp / 'sym-rq.json'
        sym_rq.symlink_to(real_rq)

        err = io.StringIO()
        rc_sym = region_report.main(['--region-qa', str(sym_rq)], now=NOW, stdout=io.StringIO(), stderr=err)
        self.assertEqual(rc_sym, region_report.EXIT_INPUT)
        self.assertEqual(json.loads(err.getvalue())['error'], 'input_symlink')

        # Existing output path refused
        existing = self.tmp / 'exists.json'
        existing.write_text('keep', encoding='utf-8')
        err_out = io.StringIO()
        rc_exists = region_report.main(
            ['--region-qa', str(real_rq), '--output', str(existing)],
            now=NOW,
            stdout=io.StringIO(),
            stderr=err_out,
        )
        self.assertEqual(rc_exists, region_report.EXIT_INPUT)
        self.assertEqual(json.loads(err_out.getvalue())['error'], 'output_exists')
        self.assertEqual(existing.read_text(encoding='utf-8'), 'keep')

        # Duplicate JSON keys rejected
        dup_path = self.tmp / 'dup.json'
        dup_path.write_text('{"schema":1,"schema":1}', encoding='utf-8')
        err_dup = io.StringIO()
        rc_dup = region_report.main(['--region-qa', str(dup_path)], now=NOW, stdout=io.StringIO(), stderr=err_dup)
        self.assertEqual(rc_dup, region_report.EXIT_INPUT)
        self.assertEqual(json.loads(err_dup.getvalue())['error'], 'invalid_region_qa')

        # Extra field (e.g. observed_ip) rejected
        bad_qa = json.loads(json.dumps(qa_doc))
        bad_qa['countries'][0]['observed_ip'] = '198.51.100.1'
        with self.assertRaises(region_report.RegionReportError) as ctx_extra:
            region_report.validate_region_qa(bad_qa)
        self.assertEqual(ctx_extra.exception.code, 'invalid_region_qa')

        # Missing geo source rejected
        err_nogeo = io.StringIO()
        rc_nogeo = region_report.main([], now=NOW, stdout=io.StringIO(), stderr=err_nogeo)
        self.assertEqual(rc_nogeo, region_report.EXIT_INPUT)
        self.assertEqual(json.loads(err_nogeo.getvalue())['error'], 'geo_source_required')

        # Unknown CLI flag rejected cleanly with EXIT_INPUT
        err_arg = io.StringIO()
        rc_arg = region_report.main(['--unknown-flag'], now=NOW, stdout=io.StringIO(), stderr=err_arg)
        self.assertEqual(rc_arg, region_report.EXIT_INPUT)
        self.assertEqual(json.loads(err_arg.getvalue())['error'], 'invalid_arguments')

    def test_parser_compatible_with_shell_completion_rules(self):
        parser = region_report._parser()
        for action in parser._actions:
            for flag in action.option_strings:
                self.assertRegex(flag, r'^[\w-]+$')
                self.assertNotIn(flag, ('--status', '--confirm', '--archive', '--local'))
            if action.choices:
                for choice in action.choices:
                    self.assertRegex(str(choice), r'^[\w-]+$')


if __name__ == '__main__':
    unittest.main()
