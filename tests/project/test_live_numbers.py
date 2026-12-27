"""Offline checks for the scheduled probes, downloads and anonymous issue sample."""
import asyncio
from collections import Counter
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from proxy_workbench.proxies.checks import ai_services
from proxy_workbench.unblock.nodes import opens, public_nodes, spread

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'packaging'))
try:
    import fresh_opens as probe
    import fresh_report as report
    import public_stats
    import weekly_issues as weekly
finally:
    sys.path.remove(str(ROOT / 'packaging'))

NOW = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
IDS = ('chatgpt', 'claude', 'gemini', 'copilot', 'instagram', 'reddit', 'google_search')


class CountryProbes(unittest.TestCase):
    def test_country_probe_cache_expires_on_read_and_bounds_distinct_results(self):
        from proxy_workbench.sites.regions import page_countries as pages
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with (patch.dict(pages._places, {'old': (0, 'FR')}, clear=True),
              patch.dict(pages._last, clear=True), patch.object(pages, 'Pool') as pool,
              patch.object(pages, 'MAX_PLACES', 2, create=True),
              patch.object(pages, 'MAX_CURSORS', 2, create=True),
              patch.object(pages, '_where', return_value='FR')):
            pool.return_value.refresh.return_value = []
            pages.collection(data)
            with self.subTest('expired'):
                self.assertFalse(pages._places)
            for n in range(3):
                with patch.object(pages, '_usable', return_value=[(f'proxy-{n}', '')]):
                    pages.available(data / str(n))
            self.assertEqual(list(pages._places), ['proxy-1', 'proxy-2'])
            self.assertEqual(list(pages._last), [data / '1', data / '2'])

    def test_socks_setup_failure_closes_the_stream_for_location_and_page(self):
        from proxy_workbench.sites.regions import page_countries as pages
        proxy = 'socks5://127.0.0.1:1080'

        async def exercise():
            for location in (True, False):
                client = pages.probe_transport.proxy_client(proxy, dict(timeout=2))
                backend = client._transport_for_url(httpx.URL(pages.WHERE))._pool._network_backend
                stream = SimpleNamespace(read=AsyncMock(return_value=b'\xff\xff'),
                                         write=AsyncMock(), aclose=AsyncMock())
                with (self.subTest(location=location),
                      patch.object(backend, 'connect_tcp', AsyncMock(return_value=stream)),
                      patch.object(pages.probe_transport, 'proxy_client', return_value=client),
                      patch.object(pages.probe_transport, 'check_cert_forgery_status', return_value='checked')):
                    if location:
                        self.assertEqual(await pages._where(proxy), '')
                    else:
                        result = await pages._country('FR', [proxy], 'https://shop.example/', '8.8.8.8')
                        self.assertEqual(result['reason'], 'failed')
                    stream.aclose.assert_awaited()

        asyncio.run(exercise())

    def test_invalid_country_list_cannot_start_network_discovery(self):
        from proxy_workbench.sites.regions import page_watch
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(page_watch.pages, 'available', return_value={}) as poll:
            for countries in ('US', ['invalid'], [None], ['FR'] * 21):
                with self.subTest(countries=countries), self.assertRaises(ValueError):
                    page_watch.action(data, dict(action='check', url='https://shop.example/', countries=countries))
            poll.assert_not_called()

    def test_waiting_list_falls_back_to_known_countries_if_a_poll_stalls(self):
        from proxy_workbench.sites.regions import page_countries as pages
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        waits = []
        pending = SimpleNamespace(wait=lambda timeout=None: waits.append(timeout))
        with patch.dict(pages._polls, {data: pending}), patch.object(pages, 'collection', return_value={}):
            self.assertEqual(pages.available(data), {})
        self.assertEqual(waits, [pages.TIMEOUT])


class PublishedSites(unittest.TestCase):
    def generate(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        source = tmp / 'fresh.txt'
        source.write_text(''.join(f'trojan://pw@45.1.{n}.5:443#🇳🇱%20Test%2080%20ms\n' for n in range(3)),
                          encoding='utf-8')
        calls = []

        def engine(cmd, *, input, timeout, **options):
            needs = json.loads(input)['needs']
            calls.append([rule['ID'] for rule in needs])
            self.assertLessEqual(timeout, 240)
            rows = []
            for at, reason in enumerate(('site_refused', 'site_rate_limited', 'site_captcha')):
                answers = dict.fromkeys(IDS, '')
                answers.update(google_search=reason, instagram=reason if at else '')
                rows.append(dict(at=at, country='NL', answers=answers))
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(rows))

        with redirect_stdout(io.StringIO()):
            code = probe.main(['--sites', '--engine', 'engine', '--list', str(source), '--least', '1',
                               '--out-dir', str(tmp)], runner=engine, clock=lambda: 300.007)
        self.assertEqual(code, 0)
        self.assertEqual(calls, [list(IDS)])
        return (tmp / 'opens.json').read_bytes()

    def test_desktop_reads_new_file_and_keeps_ai_counts(self):
        raw = self.generate()
        doc = opens.parse_opens(raw)
        self.assertEqual([s['id'] for s in doc['services']], list(IDS))
        values = doc['countries']['NL']
        self.assertEqual(values['instagram'], dict(asked=3, opened=1, refused=2))
        self.assertEqual(values['google_search'], dict(asked=3, opened=0, refused=3))
        self.assertEqual(values['reddit'], values['chatgpt'])
        self.assertEqual(opens.service_state(doc, 'google_search', 'NL'), 'refused')
        self.assertEqual(opens.suggest_countries(doc, ['chatgpt', 'instagram']), ['NL'])
        view = opens.build_view(doc)
        self.assertEqual(set(view['services']), set(IDS))
        self.assertEqual(view['services']['google_search']['refused'], ['NL'])
        self.assertEqual(view['services']['instagram']['good'], ['NL'])
        self.assertEqual(ai_services.country_place(ai_services.services(), 'NL', doc), 0)
        self.assertEqual(report.countries(doc, datetime.now(timezone.utc))['reddit'], 1)
        # Mirror Json.java strict limits: UTF-8, unique keys, integer numbers, depth <= 12.
        parsed = json.loads(raw.decode('utf-8'), object_pairs_hook=public_stats.unique)

        def check_json(node, depth):
            self.assertLessEqual(depth, 12)
            if isinstance(node, dict):
                for key, val in node.items():
                    self.assertIsInstance(key, str)
                    check_json(val, depth + 1)
            elif isinstance(node, list):
                for val in node:
                    check_json(val, depth + 1)
            elif isinstance(node, (int, float)) and not isinstance(node, bool):
                self.assertIs(type(node), int)

        check_json(parsed, 0)

    def test_engine_contract_rejects_challenges_before_success(self):
        _, rules, _ = probe.load_service_rules(IDS)
        self.assertEqual([r['ID'] for r in probe.load_service_rules()[1]], list(IDS[:4]))
        self.assertTrue(all(word == word.lower() for word in probe.CHALLENGES))
        for rule, brand in zip(rules[4:], ('Instagram', 'Reddit', '<title>Weather'), strict=True):
            page, = rule['Probes']
            self.assertEqual(page['Statuses'], [200])
            self.assertEqual(page['Method'], 'GET')
            self.assertIn(page['Contains'].lower(), brand.lower())
            self.assertLessEqual(len(rule['Refusals']), 16)
            # Desktop and services.go use the same marker and status contract.
            request = SimpleNamespace(contains=page['Contains'], statuses=page['Statuses'])
            refusals = [SimpleNamespace(marker=r['Marker'], code=r['Code']) for r in rule['Refusals']]
            preset = SimpleNamespace(probes=[request], access=SimpleNamespace(refusals=refusals))
            pattern = ai_services.pattern(preset, 0)

            def verdict(status, body):
                match = pattern.search(body)
                marker = next(filter(None, match.groups())) if match else ''
                return ai_services.verdict(preset, request, status, marker)

            self.assertIsNone(verdict(200, brand))
            self.assertEqual(verdict(403, brand), 'site_refused')
            self.assertEqual(verdict(429, brand), 'site_rate_limited')
            self.assertEqual(verdict(200, 'Unrelated page'), 'site_unclear')
            for challenge in ('Verify you are human', 'Verify that you are human', 'unusual traffic',
                              '/sorry/index', '<form id="captcha-form">', 'Докажите, что вы человек'):
                self.assertEqual(verdict(200, brand + ' ' + challenge), 'site_captcha')
            # services.go passes Location + "\n" + body to need.found().
            self.assertEqual(verdict(302, 'https://www.google.com/sorry/index?continue=x\n'), 'site_captcha')
        self.assertIn('/search?', page['URL'])
        workflow = (ROOT / '.github/workflows/fresh-servers.yml').read_text('utf-8')
        self.assertIn('fresh_opens.py --sites', workflow)
        self.assertIn('--budget 240', workflow)

    @unittest.skipUnless(shutil.which('node'), 'Node required for the actual site validator')
    def test_site_reads_new_file(self):
        js = (ROOT / 'docs/servers.js').read_text('utf-8')
        program = (js[js.index('const OPENS_MAX_AGE_MS'):js.index('const MAP_W')]
                   + js[js.index('const isPlainObj'):js.index('async function fetchWithTimeout')]
                   + """const file = JSON.parse(require('fs').readFileSync(0, 'utf8'));
                   console.log(JSON.stringify(validateOpens(file).services.map(s => [s.id, s.openCount])));""")
        result = subprocess.run(['node', '-e', program], input=self.generate(), capture_output=True,
                                timeout=30, check=True)
        self.assertEqual(json.loads(result.stdout), [[sid, int(sid != 'google_search')] for sid in IDS])

    @unittest.skipUnless(os.environ.get('JAVA_HOME'), 'JDK required for the Android JSON reader')
    def test_phone_json_reader_round_trip(self):
        # OpensScreen uses local checks. Exercise the real strict JSON codec in isolation.
        tools = Path(os.environ['JAVA_HOME']) / 'bin'
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        reader = ROOT / 'native/android-vpn/src/state/Json.java'
        stub = temp / 'OpenNodes.java'
        stub.write_text("""package org.proxyworkbench.vpn.servers;
            public class OpenNodes {
                public static class Failure extends IllegalArgumentException {
                    public Failure(String reason) { super(reason); }
                }
            }""", encoding='ascii')
        driver = temp / 'Read.java'
        driver.write_text("""import org.proxyworkbench.vpn.state.Json;
            public class Read {
                public static void main(String[] args) throws Exception {
                    var doc = Json.read(new String(System.in.readAllBytes(), "UTF-8"));
                    var row = Json.object(Json.object(doc.get("countries")).get("NL"));
                    for (Object service : Json.list(doc, "services")) {
                        var cell = Json.object(row.get(Json.string(Json.object(service), "id")));
                        for (String field : new String[]{"asked", "opened", "refused"}) Json.number(cell, field);
                    }
                    System.out.print(Json.text(doc));
                }
            }""", encoding='ascii')
        subprocess.run([tools / 'javac', '-proc:none', '-encoding', 'UTF-8', '-d', temp, stub, reader, driver],
                       cwd=temp, timeout=60, check=True)
        raw = self.generate()
        result = subprocess.run([tools / 'java', '-cp', temp, 'Read'], input=raw, cwd=temp, timeout=30,
                                capture_output=True, check=True)
        self.assertEqual(json.loads(result.stdout), json.loads(raw))


class DailyCounts(unittest.TestCase):
    def test_file_only_finished_days_recomputed_ratio_and_outage(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        day = '2026-12-24'
        rows = [{'t': day + 'T21:00:00Z', 'servers': 8}, {'t': '2026-12-23T21:00:00Z', 'servers': 0}]
        (folder / 'history.json').write_text(json.dumps({'rows': rows}), encoding='ascii')
        stats = [{'name': '/fresh.txt', 'hits': {'dates': {day: 27, '2026-12-25': 24, '2026-12-23': 0}}},
                 {'name': '/report.json', 'hits': {'dates': {day: 123}}}]
        result = report.build_report(folder, folder, folder, folder, NOW, stats=stats, totals={day: 150})
        self.assertEqual(len(result), 3)
        self.assertIn('jsdelivr', result[0])
        self.assertIn('jsdelivr', result[1])
        self.assertNotIn('downloads_per_server', result[0]['jsdelivr'])
        self.assertNotIn('jsdelivr', result[-1])
        data = result[1]['jsdelivr']
        self.assertEqual((data['downloads'], data['downloads_per_server']), (27, 3.375))
        self.assertIn('Людей не считаем', data['label_ru'])
        data.update(label_en='untrusted', downloads_per_server=2222)
        (folder / 'report.json').write_text(json.dumps({'rows': result}), encoding='ascii')
        kept = report.build_report(folder, folder, folder, folder, NOW, stats=None)[1]['jsdelivr']
        self.assertEqual(kept['downloads_per_server'], 3.375)
        self.assertIn('People are not counted', kept['label_en'])
        self.assertFalse(report.downloads(stats, NOW, {day: 20}).get(day))
        self.assertFalse(report.downloads(stats * 2, NOW))
        for bad in (True, 0.0, '3', -1, 2**63, None):
            self.assertFalse(report.downloads([{'name': '/fresh.txt', 'hits': {'dates': {day: bad}}}], NOW))
        # 31 finished days plus the partial current UTC day (32 keys) must be accepted.
        month_dates = {(NOW.date() - timedelta(days=i)).isoformat(): 10 + i for i in range(32)}
        self.assertEqual(len(month_dates), 32)
        parsed_month = report.downloads([{'name': '/fresh.txt', 'hits': {'dates': month_dates}}], NOW)
        self.assertEqual(len(parsed_month), 31)
        self.assertNotIn(NOW.date().isoformat(), parsed_month)
        self.assertEqual(parsed_month[(NOW.date() - timedelta(days=31)).isoformat()], 41)

    def test_optional_service_fails_without_losing_report(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(report, 'get_json', AsyncMock(side_effect=TimeoutError)) as request:
            for enabled in ('0', '1'):
                with patch.dict(os.environ, REPORT_JSDELIVR=enabled):
                    report.main([arg for flag in ('--out-dir', '--new-dir', '--prev-dir', '--live')
                                 for arg in (flag, str(folder))])
                self.assertEqual(request.await_count, int(enabled) * 2)
                self.assertEqual(len(json.loads((folder / 'report.json').read_bytes())['rows']), 1)
            self.assertEqual({call.args[0] for call in request.await_args_list},
                             {report.PACKAGE_STATS, report.LIST_STATS})

    def test_spread_matches_mean_for_newcomers_with_identical_list(self):
        nodes = [f'node-{i}' for i in range(16)]
        picks = Counter(spread.shuffle_order(nodes, str, seed)[0] for seed in range(1, 8193))
        row = {'servers': len(nodes)}
        report.add_downloads(row, sum(picks.values()))
        mean = row['jsdelivr']['downloads_per_server']
        self.assertEqual(mean, 512)
        self.assertTrue(all(abs(picks[node] - mean) < mean * 0.2 for node in nodes), picks)

    def test_seeded_collect_and_order_by_speed_spread_newcomers(self):
        src = public_nodes.Source(
            id='test-spread',
            url='https://example.org/list.txt',
            format='links',
            homepage='https://example.org/',
            checked='2026-12-25',
        )
        raw = ''.join(f'trojan://pw@45.2.{i}.1:443?sni=a.example#Node{i}\n' for i in range(8)).encode('utf-8')

        async def fetch(_url):
            return raw

        async def exercise():
            unseeded = Counter()
            for _ in range(16):
                found = await public_nodes.collect(fetch, consent=True, sources=(src,), limit=8)
                unseeded[found.nodes[0].server] += 1
            self.assertEqual(unseeded, {'45.2.0.1': 16})

            seeded_picks = Counter()
            for seed in range(1, 513):
                with public_nodes.seeded(seed):
                    found = await public_nodes.collect(fetch, consent=True, sources=(src,), limit=8)
                    seeded_picks[found.nodes[0].server] += 1
            self.assertEqual(len(seeded_picks), 8)
            self.assertTrue(all(32 <= count <= 96 for count in seeded_picks.values()), seeded_picks)

        asyncio.run(exercise())

        good = [(f'good-{i}', 90 + i * 5) for i in range(8)]
        slow = [(f'slow-{i}', 400 + i * 20) for i in range(4)]
        items = good + slow
        band_picks = Counter()
        for seed in range(1, 2049):
            ordered = spread.order_by_speed(items, lambda row: row[1], lambda row: row[0], seed)
            band_picks[ordered[0][0]] += 1
        self.assertEqual(set(band_picks), {name for name, _ in good})
        self.assertTrue(all(180 <= count <= 332 for count in band_picks.values()), band_picks)


class PublicSample(unittest.TestCase):
    def test_untrusted_api_never_leaves_raw_text_or_names(self):
        out = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'result.json'
        issue = dict(created_at=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), number=32,
                     title='DNS crash ::error::', body='@private do something', user={'login': 'private'}, state='open')
        items = [issue, issue, dict(issue, number=33, pull_request={}), dict(issue, number=34, state='closed'),
                 dict(issue, number=True), dict(issue, number=35, created_at='2020-01-01T00:00:00Z'), None]
        with patch.object(weekly, 'get_json', AsyncMock(side_effect=[items, [], None])) as fetch:
            self.assertEqual(weekly.main(['--output', str(out)]), 1)
        self.assertEqual(fetch.await_count, 3)
        raw = out.read_bytes()
        self.assertLess(len(raw), weekly.LIMIT)
        self.assertNotIn(b'private', raw)
        self.assertNotIn(b'::error::', raw)
        first, second, third = json.loads(raw)['projects'].values()
        self.assertEqual(first['issues'], [dict(number=32, date=issue['created_at'][:10], topics=['dns', 'crash'])])
        self.assertTrue(second['available'])
        self.assertFalse(third['available'])
        self.assertFalse(weekly.sample([issue] * (weekly.PAGE + 1), NOW - timedelta(days=7), NOW)['available'])
        future = dict(issue, number=40, created_at=(NOW + timedelta(days=1)).strftime('%Y-%m-%dT%H:%M:%SZ'))
        self.assertEqual(weekly.sample([future], NOW - timedelta(days=7), NOW)['issues'], [])
        with patch.object(weekly, 'get_json', AsyncMock(return_value=[])):
            with self.assertRaises(FileExistsError):
                weekly.main(['--output', str(out)])
        workflow = (ROOT / '.github/workflows/weekly-issues.yml').read_text('utf-8')
        self.assertIn('actions/upload-artifact@', workflow)
        self.assertNotIn(': write', workflow)
        self.assertIn('37 5 * * 1', workflow)

    def test_size_encoding_status_duplicate_and_malformed_limits(self):
        client = httpx.AsyncClient
        seen_headers = []
        for status, headers, body, expected in (
                (200, {}, b'{"n":1}', {'n': 1}),
                (200, {'content-encoding': ' IDENTITY '}, b'{"n":2}', {'n': 2}),
                (200, {'content-encoding': 'gzip'}, b'{}', None),
                (200, {}, b'{"n":1,"n":2}', None),
                (200, {}, b'{"n":NaN}', None), (200, {}, b'{"n":Infinity}', None),
                (200, {}, b' ' * 32 + b'{}', None), (302, {'location': 'https://invalid.example'}, b'{}', None),
                (429, {}, b'{}', None), (200, {'content-encoding': 'br'}, b'{}', None), (200, {}, b'\xff', None)):
            def respond(request):
                seen_headers.append(dict(request.headers))
                return httpx.Response(status, headers=headers, stream=httpx.ByteStream(body))
            with patch.object(public_stats.httpx, 'AsyncClient',
                              side_effect=lambda **kw: client(transport=httpx.MockTransport(respond), **kw)):
                self.assertEqual(asyncio.run(public_stats.get_json('https://test.example', limit=32)), expected)
        self.assertTrue(all(h.get('user-agent') == 'proxy-workbench' and h.get('accept-encoding') == 'identity'
                            for h in seen_headers))
        for bad_limit in (0, -1):
            self.assertIsNone(asyncio.run(public_stats.get_bytes('https://test.example', limit=bad_limit)))
        self.assertIsNone(asyncio.run(public_stats.get_bytes('https://[::1', limit=32)))
