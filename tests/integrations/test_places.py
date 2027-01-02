"""Offline tests for OpenStreetMap Overpass places export (idea-204)."""
from __future__ import annotations

import contextlib
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import unittest.mock

import httpx

from proxy_workbench import __main__ as entry
from proxy_workbench.integrations import places
from tests.support.offline_guard import offline_network


class _FakeClock:
    def __init__(self, start: float = 1000.0):
        self.now = start
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


SAMPLE_PAYLOAD = {
    'elements': [
        {
            'type': 'node',
            'id': 101,
            'lat': 48.8566,
            'lon': 2.3522,
            'tags': {
                'name': 'Cafe\nCentral\t',
                'amenity': 'cafe',
                'addr:street': 'Main St',
                'addr:housenumber': '10',
                'addr:city': 'Exampleville',
                'addr:postcode': '12345',
                'phone': '+1 555 0100',
                'website': 'https://example.org/cafe',
                'opening_hours': 'Mo-Fr 08:00-18:00',
            },
        },
        {
            'type': 'node',
            'id': 101,
            'lat': 48.8566,
            'lon': 2.3522,
            'tags': {'name': 'Duplicate Cafe', 'amenity': 'cafe'},
        },
        {
            'type': 'way',
            'id': 202,
            'center': {'lat': 48.8570, 'lon': 2.3530},
            'tags': {'name:en': 'Corner Bakery', 'shop': 'bakery'},
        },
        {
            'type': 'relation',
            'id': 303,
            'center': {'lat': 48.8580, 'lon': 2.3540},
            'tags': {'name': 'Grand Hotel', 'tourism': 'hotel'},
        },
        {'type': 'node', 'id': True, 'lat': 48.85, 'lon': 2.35},
        {'type': 'area', 'id': 404, 'lat': 48.85, 'lon': 2.35},
    ]
}


class PlacesTests(unittest.TestCase):
    def setUp(self):
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])

    def test_parse_and_validate_bbox(self):
        box = places.parse_bbox('48.85, 2.34, 48.86, 2.36')
        self.assertEqual(box, places.BBox(48.85, 2.34, 48.86, 2.36))
        area = places.bbox_area_km2(box)
        self.assertTrue(1.0 < area < 2.5, area)
        parsed, checked_area = places.validate_bbox(box)
        self.assertEqual(parsed, box)
        self.assertAlmostEqual(checked_area, area)

        for bad in (
            '48.86,2.34,48.85,2.36',
            '48.85,2.36,48.86,2.34',
            '48.85,2.34,48.86',
            'nan,2.34,48.86,2.36',
            '48.85,inf,48.86,2.36',
            '91,2.34,92,2.36',
            '48.85,-181,48.86,2.36',
            '48.85,2.34\n,48.86,2.36',
            (True, 2.34, 48.86, 2.36),
            '',
        ):
            with self.subTest(bad=bad), self.assertRaises(places.PlacesError) as ctx:
                places.parse_bbox(bad)
            self.assertEqual(ctx.exception.code, 'invalid_bbox')

    def test_area_limit_enforced(self):
        with self.assertRaises(places.PlacesError) as ctx:
            places.validate_bbox('48.0,2.0,48.5,2.5')
        self.assertEqual(ctx.exception.code, 'area_too_large')

        with self.assertRaises(places.PlacesError) as ctx:
            places.validate_bbox('48.85,2.34,48.86,2.36', max_area_km2=0.5)
        self.assertEqual(ctx.exception.code, 'area_too_large')

        with self.assertRaises(places.PlacesError) as ctx:
            places.validate_bbox('48.85,2.34,48.86,2.36', max_area_km2=100.0)
        self.assertEqual(ctx.exception.code, 'invalid_bbox')

    def test_overpass_query_and_injection_rejection(self):
        box = places.parse_bbox('48.85,2.34,48.86,2.36')
        query = places.build_overpass_query(box, 'cafe', timeout_s=15, max_bytes=1024 * 1024)
        self.assertIn('[out:json][timeout:15][maxsize:1048576];', query)
        self.assertIn('nwr["amenity"="cafe"](48.850000,2.340000,48.860000,2.360000);', query)
        self.assertIn(f'out center qt {places.MAX_ELEMENTS + 1};', query)

        custom = places.build_overpass_query(box, 'shop=bakery')
        self.assertIn('nwr["shop"="bakery"]', custom)

        for bad_cat in (
            'amenity="cafe"]);out;(',
            'exec=whoami',
            'amenity=cafe;drop',
            'amenity=CAFE-BAD',
            '',
            'amenity=' + 'a' * 60,
        ):
            with self.subTest(bad_cat=bad_cat), self.assertRaises(places.PlacesError) as ctx:
                places.build_overpass_query(box, bad_cat)
            self.assertEqual(ctx.exception.code, 'invalid_category')

    def test_request_limiter_spacing_window_and_retry_after(self):
        clock = _FakeClock()
        limiter = places.RequestLimiter(
            min_interval_s=5.0,
            max_requests=2,
            window_s=60.0,
            clock=clock,
            wall=clock,
            sleep=clock.sleep,
        )
        endpoint = 'https://overpass-api.de/api/interpreter'
        limiter.acquire(endpoint)
        limiter.acquire(endpoint)
        self.assertEqual(clock.slept, [5.0])

        with self.assertRaises(places.PlacesError) as ctx:
            limiter.acquire(endpoint)
        self.assertEqual(ctx.exception.code, 'request_limit_reached')

        clock.now += 61.0
        limiter.observe_response(endpoint, 429, {'Retry-After': '120'})
        with self.assertRaises(places.PlacesError) as ctx:
            limiter.acquire(endpoint)
        self.assertEqual(ctx.exception.code, 'rate_limited')

        clock.now += 121.0
        limiter.acquire(endpoint)

    def test_normalize_csv_and_json_include_odbl_license(self):
        rows = places.normalize_elements(SAMPLE_PAYLOAD)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]['name'], 'Cafe Central')
        self.assertEqual(rows[0]['address'], 'Main St 10, Exampleville, 12345')
        self.assertEqual(rows[1]['name'], 'Corner Bakery')
        self.assertEqual(rows[1]['lat'], 48.857)
        self.assertEqual(rows[2]['osm_type'], 'relation')
        for row in rows:
            self.assertIn('OpenStreetMap', row['source'])
            self.assertIn('OpenStreetMap', row['attribution'])
            self.assertIn('ODbL-1.0', row['license'])

        result = {
            'source': places.OSM_SOURCE,
            'attribution': places.OSM_ATTRIBUTION,
            'license': places.OSM_LICENSE,
            'license_url': places.OSM_LICENSE_URL,
            'bbox': [48.85, 2.34, 48.86, 2.36],
            'area_km2': 1.6,
            'category': 'all',
            'count': len(rows),
            'truncated': False,
            'places': rows,
        }
        csv_text = places.format_csv(result)
        parsed_rows = list(csv.DictReader(io.StringIO(csv_text)))
        self.assertEqual(len(parsed_rows), 3)
        self.assertEqual(tuple(parsed_rows[0].keys()), places.CSV_COLUMNS)
        self.assertIn('ODbL-1.0', parsed_rows[0]['license'])
        self.assertIn('openstreetmap.org/copyright', parsed_rows[0]['attribution'])

        parsed_json = json.loads(places.format_json(result))
        self.assertEqual(parsed_json['license'], 'ODbL-1.0')
        self.assertIn('opendatacommons.org/licenses/odbl/', parsed_json['license_url'])
        self.assertEqual(parsed_json['count'], 3)

    def test_fetch_places_mock_transport_and_errors(self):
        seen_requests: list[httpx.Request] = []

        def ok_handler(request: httpx.Request) -> httpx.Response:
            seen_requests.append(request)
            return httpx.Response(200, json=SAMPLE_PAYLOAD)

        clock = _FakeClock()
        limiter = places.RequestLimiter(min_interval_s=0, max_requests=10, window_s=60, clock=clock, wall=clock, sleep=clock.sleep)
        with httpx.Client(transport=httpx.MockTransport(ok_handler)) as client:
            result = places.fetch_places('48.85,2.34,48.86,2.36', category='cafe', limiter=limiter, client=client)
        self.assertEqual(len(seen_requests), 1)
        self.assertEqual(seen_requests[0].method, 'POST')
        self.assertEqual(result['count'], 3)
        self.assertEqual(result['license'], 'ODbL-1.0')

        # 429 must stop without retry and trigger cooldown.
        calls = 0

        def rate_handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(429, headers={'Retry-After': '30'}, text='too many')

        limiter_429 = places.RequestLimiter(min_interval_s=0, max_requests=10, window_s=60, clock=clock, wall=clock, sleep=clock.sleep)
        with httpx.Client(transport=httpx.MockTransport(rate_handler)) as client:
            with self.assertRaises(places.PlacesError) as ctx:
                places.fetch_places('48.85,2.34,48.86,2.36', limiter=limiter_429, client=client)
            self.assertEqual(ctx.exception.code, 'rate_limited')
            self.assertEqual(calls, 1)
            with self.assertRaises(places.PlacesError) as ctx2:
                places.fetch_places('48.85,2.34,48.86,2.36', limiter=limiter_429, client=client)
            self.assertEqual(ctx2.exception.code, 'rate_limited')
            self.assertEqual(calls, 1)

        # Oversized body is rejected.
        def big_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b'{' + b' ' * 4096 + b'}')

        limiter_big = places.RequestLimiter(min_interval_s=0, max_requests=10, window_s=60, clock=clock, wall=clock, sleep=clock.sleep)
        with httpx.Client(transport=httpx.MockTransport(big_handler)) as client:
            with self.assertRaises(places.PlacesError) as ctx:
                places.fetch_places('48.85,2.34,48.86,2.36', max_bytes=1024, limiter=limiter_big, client=client)
            self.assertEqual(ctx.exception.code, 'response_too_large')

        # 403 fails closed without retry.
        def refuse_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(403, text='forbidden')

        limiter_403 = places.RequestLimiter(min_interval_s=0, max_requests=10, window_s=60, clock=clock, wall=clock, sleep=clock.sleep)
        with httpx.Client(transport=httpx.MockTransport(refuse_handler)) as client:
            with self.assertRaises(places.PlacesError) as ctx:
                places.fetch_places('48.85,2.34,48.86,2.36', limiter=limiter_403, client=client)
            self.assertEqual(ctx.exception.code, 'http_error')

        # Non-HTTPS endpoint rejected by default.
        with self.assertRaises(places.PlacesError) as ctx:
            places.fetch_places('48.85,2.34,48.86,2.36', endpoint='http://example.org/api')
        self.assertEqual(ctx.exception.code, 'invalid_endpoint')

        # Invalid proxy scheme rejected.
        with self.assertRaises(places.PlacesError) as ctx:
            places.fetch_places('48.85,2.34,48.86,2.36', proxy='ftp://127.0.0.1:8899')
        self.assertEqual(ctx.exception.code, 'invalid_proxy')

    def test_a_cut_or_unfinished_list_is_not_taken_for_a_full_one(self):
        def rows(count):
            return [{'type': 'node', 'id': number, 'lat': 1, 'lon': 1} for number in range(count)]
        late = 'runtime error: Query timed out in "query" at line 3 after 21 seconds.'
        for payload, count, cut in (({'elements': rows(places.MAX_ELEMENTS)}, places.MAX_ELEMENTS, False),
                                    ({'elements': rows(places.MAX_ELEMENTS + 1)}, places.MAX_ELEMENTS, True),
                                    ({'elements': rows(3), 'remark': late}, 3, True),
                                    ({'elements': [], 'remark': late}, None, None)):
            out, err = io.StringIO(), io.StringIO()
            with self.subTest(count=count, cut=cut), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                    unittest.mock.patch.object(places, '_DEFAULT_LIMITER', places.RequestLimiter()), \
                    unittest.mock.patch.object(places.httpx, 'Client', lambda client=httpx.Client, payload=payload, **options: client(
                        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload)))):
                code = places.main(['--bbox', '48.85,2.34,48.86,2.36', '--format', 'json'])
                self.assertEqual(code, 1 if count is None else 0, err.getvalue())
                if count is not None:
                    body = json.loads(out.getvalue())
                    self.assertEqual([body['count'], body['truncated']], [count, cut])
                self.assertEqual(bool(err.getvalue()), cut is not False)

    def test_write_table_atomic_and_refuses_symlink(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        result = {
            'source': places.OSM_SOURCE,
            'attribution': places.OSM_ATTRIBUTION,
            'license': places.OSM_LICENSE,
            'license_url': places.OSM_LICENSE_URL,
            'bbox': [48.85, 2.34, 48.86, 2.36],
            'area_km2': 1.6,
            'category': 'cafe',
            'count': 1,
            'truncated': False,
            'places': places.normalize_elements(SAMPLE_PAYLOAD)[:1],
        }
        out_csv = tmp / 'places.csv'
        places.write_table(result, out_csv, fmt='csv')
        self.assertIn('ODbL-1.0', out_csv.read_text(encoding='utf-8'))

        if sys.platform != 'win32':
            target = tmp / 'real.txt'
            target.write_text('keep', encoding='utf-8')
            link = tmp / 'link.csv'
            link.symlink_to(target)
            with self.assertRaises(places.PlacesError) as ctx:
                places.write_table(result, link, fmt='csv')
            self.assertEqual(ctx.exception.code, 'unsafe_output')
            self.assertEqual(target.read_text(encoding='utf-8'), 'keep')

    def test_cli_dry_run_and_area_rejection(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = entry.main(['places', '--bbox', '48.85,2.34,48.86,2.36', '--category', 'cafe', '--dry-run'])
        self.assertEqual(code, 0, err.getvalue())
        data = json.loads(out.getvalue())
        self.assertEqual(data['license'], 'ODbL-1.0')
        self.assertIn('nwr["amenity"="cafe"]', data['query'])

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = entry.main(['places', '--bbox', '48.0,2.0,49.0,3.0', '--dry-run'])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err.getvalue())['code'], 'area_too_large')
