"""Offline tests for API/RSS/sitemap discovery and Web Bot Auth helpers (idea-205)."""
from __future__ import annotations

import asyncio
import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import httpx

from proxy_workbench import __main__ as entry
from proxy_workbench.base.storage import db as schema
from proxy_workbench.proxies.sources import collection_run, polite_hints
from proxy_workbench.proxies.sources.polite import PolitePolicy
from proxy_workbench.sites import web_bot_auth, web_bot_keys
from tests.support.offline_guard import offline_network

AGENT = 'https://agent.example.test' + web_bot_auth.DIRECTORY_PATH
ORIGIN = 'https://service.example.test'


class _FakeClock:
    def __init__(self, start: float = 100.0):
        self.now = start
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def asleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


class PoliteHintsTests(unittest.TestCase):
    def setUp(self):
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])
        self.private = Ed25519PrivateKey.generate()
        self.directory = web_bot_keys.directory(self.private)
        self.now = 1_800_000_000.0
        self.signer = web_bot_auth.Signer(self.private, agent=AGENT, origin=ORIGIN, clock=lambda: self.now)
        self.verifier = web_bot_auth.Verifier(self.directory, agent=AGENT, origin=ORIGIN, clock=lambda: self.now)

    def _policy(self, clock: _FakeClock | None = None) -> PolitePolicy:
        clk = clock or _FakeClock()
        return PolitePolicy(min_interval_s=0.0, max_concurrent_per_host=1, respect_robots=True, clock=clk, wall=clk, sleep=clk.asleep)

    def test_parse_robots_sitemaps_and_filters_unsafe(self):
        text = (
            '\ufeffUser-agent: *\n'
            'Disallow: /admin/\n'
            'Sitemap: /sitemap.xml\n'
            'Sitemap: https://service.example.test/news-sitemap.xml # inline\n'
            'Sitemap: javascript:alert(1)\n'
            'Sitemap: file:///etc/passwd\n'
            'Sitemap: https://service.example.test/sitemap.xml\n'
        )
        found = polite_hints.parse_robots_sitemaps(text, ORIGIN)
        self.assertEqual([h.url for h in found], [
            f'{ORIGIN}/sitemap.xml',
            f'{ORIGIN}/news-sitemap.xml',
        ])
        self.assertTrue(all(h.kind == 'sitemap' and h.via == 'robots.txt' for h in found))

    def test_discover_from_headers_and_html_and_rejects_hostile_urls(self):
        headers = httpx.Headers([
            ('Link', '</api/openapi.json>; rel="service-desc"; type="application/openapi+json", </feed.xml>; rel="alternate"; type="application/rss+xml"'),
            ('Link', '<javascript:void(0)>; rel="service-desc", </sitemap.xml>; rel="sitemap"'),
        ])
        from_headers = polite_hints.discover_from_headers(headers, ORIGIN + '/')
        self.assertEqual([(h.kind, h.url) for h in from_headers], [
            ('api', f'{ORIGIN}/api/openapi.json'),
            ('feed', f'{ORIGIN}/feed.xml'),
            ('sitemap', f'{ORIGIN}/sitemap.xml'),
        ])

        html = (
            '<html><head>'
            '<link rel="alternate" type="application/atom+xml" title="News" href="/atom.xml">'
            '<link rel="alternate" type="application/feed+json" href="/feed.json">'
            '<link rel="https://api.w.org/" href="/wp-json/">'
            '<link rel="service-desc" type="application/json" href="/swagger.json">'
            '<link rel="sitemap" href="/map.xml">'
            '<link rel="alternate" type="application/rss+xml" href="data:text/xml,<rss/>">'
            '<link rel="stylesheet" href="/style.css">'
            '</head><body>'
            '<link rel="alternate" type="application/rss+xml" href="/ignored-in-body.xml">'
            '</body></html>'
        )
        from_html = polite_hints.discover_from_html(html, ORIGIN + '/')
        self.assertEqual([(h.kind, h.url) for h in from_html], [
            ('feed', f'{ORIGIN}/atom.xml'),
            ('feed', f'{ORIGIN}/feed.json'),
            ('api', f'{ORIGIN}/wp-json/'),
            ('api', f'{ORIGIN}/swagger.json'),
            ('sitemap', f'{ORIGIN}/map.xml'),
        ])

    def test_inspect_site_discovers_channels_signs_requests_and_skips_soft_404(self):
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            if request.url.path == '/robots.txt':
                return httpx.Response(200, text='User-agent: *\nAllow: /\nSitemap: /sitemap.xml\n')
            if request.url.path == '/':
                # Verify Web Bot Auth signature on signed page request.
                self.verifier.verify('GET', str(request.url), request.headers)
                return httpx.Response(
                    200,
                    headers={'Content-Type': 'text/html; charset=utf-8'},
                    text='<html><head><link rel="alternate" type="application/rss+xml" href="/updates.rss"></head></html>',
                )
            if request.url.path == '/openapi.json':
                self.verifier.verify('GET', str(request.url), request.headers)
                return httpx.Response(200, headers={'Content-Type': 'text/html'}, text='<html>not found</html>')
            if request.url.path == '/.well-known/openapi.json':
                self.verifier.verify('GET', str(request.url), request.headers)
                return httpx.Response(200, headers={'Content-Type': 'application/openapi+json'}, text='{"openapi":"3.1.0"}')
            return httpx.Response(404)

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await polite_hints.inspect_site(
                    ORIGIN + '/',
                    policy=self._policy(),
                    signer=self.signer,
                    client=client,
                )

        report = asyncio.run(run())
        self.assertTrue(report.robots_allowed)
        self.assertTrue(report.signed)
        self.assertEqual(report.bot_agent, AGENT)
        self.assertEqual([h.url for h in report.sitemaps], [f'{ORIGIN}/sitemap.xml'])
        self.assertEqual([h.url for h in report.feeds], [f'{ORIGIN}/updates.rss'])
        self.assertEqual([h.url for h in report.apis], [f'{ORIGIN}/.well-known/openapi.json'])
        # Should not probe /sitemap.xml or /feed.xml because robots/html already supplied them.
        paths = [r.url.path for r in seen]
        self.assertEqual(paths, ['/robots.txt', '/', '/openapi.json', '/.well-known/openapi.json'])

    def test_inspect_site_stops_on_robots_disallow_and_refusals(self):
        calls: list[str] = []

        def disallow_handler(request: httpx.Request) -> httpx.Response:
            calls.append(request.url.path)
            if request.url.path == '/robots.txt':
                return httpx.Response(200, text='User-agent: *\nDisallow: /private/\n')
            return httpx.Response(200, text='should not be reached')

        async def run_disallow():
            async with httpx.AsyncClient(transport=httpx.MockTransport(disallow_handler)) as client:
                return await polite_hints.inspect_site(ORIGIN + '/private/page', policy=self._policy(), client=client)

        report = asyncio.run(run_disallow())
        self.assertFalse(report.robots_allowed)
        self.assertEqual(report.stopped_reason, 'robots_disallowed')
        self.assertEqual(calls, ['/robots.txt'])

        # 403 on page stops immediately without probing well-known endpoints.
        calls_403: list[str] = []

        def refused_handler(request: httpx.Request) -> httpx.Response:
            calls_403.append(request.url.path)
            if request.url.path == '/robots.txt':
                return httpx.Response(404)
            return httpx.Response(403, text='forbidden')

        async def run_403():
            async with httpx.AsyncClient(transport=httpx.MockTransport(refused_handler)) as client:
                return await polite_hints.inspect_site(ORIGIN + '/', policy=self._policy(), client=client)

        report_403 = asyncio.run(run_403())
        self.assertEqual(report_403.stopped_reason, 'access_refused')
        self.assertEqual(calls_403, ['/robots.txt', '/'])

        # 429 stops immediately without probing.
        calls_429: list[str] = []

        def rate_handler(request: httpx.Request) -> httpx.Response:
            calls_429.append(request.url.path)
            if request.url.path == '/robots.txt':
                return httpx.Response(404)
            return httpx.Response(429, headers={'Retry-After': '60'})

        async def run_429():
            async with httpx.AsyncClient(transport=httpx.MockTransport(rate_handler)) as client:
                return await polite_hints.inspect_site(ORIGIN + '/', policy=self._policy(), client=client)

        report_429 = asyncio.run(run_429())
        self.assertEqual(report_429.stopped_reason, 'rate_limited')
        self.assertEqual(calls_429, ['/robots.txt', '/'])

    def inspect(self, pages, *, url=ORIGIN + '/', policy=None):
        calls = []

        def handler(request):
            calls.append(request.url.path)
            return pages.get(request.url.path) or httpx.Response(404)

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await polite_hints.inspect_site(url, policy=policy or self._policy(), client=client)

        return asyncio.run(run()), calls

    def test_crawl_delay_is_kept_and_not_only_shown(self):
        clock = _FakeClock()
        report, calls = self.inspect({
            '/robots.txt': httpx.Response(200, text='User-agent: *\nCrawl-delay: 4\nSitemap: /sitemap.xml\n'),
            '/': httpx.Response(200, text='<html></html>', headers={'Content-Type': 'text/html'}),
        }, policy=self._policy(clock))
        self.assertEqual(report.crawl_delay_s, 4.0)
        self.assertGreater(len(calls), 3)
        self.assertEqual(clock.slept, [4.0] * (len(calls) - 1))

    def test_a_refused_guess_ends_the_guessing(self):
        report, calls = self.inspect({
            '/': httpx.Response(200, text='<link rel="alternate" type="application/rss+xml" href="/news.rss">',
                                headers={'Content-Type': 'text/html'}),
            '/sitemap.xml': httpx.Response(403)})
        self.assertEqual(calls, ['/robots.txt', '/', '/sitemap.xml'])
        # What the page itself offered stays in the report.
        self.assertEqual([item.url for item in report.feeds], [f'{ORIGIN}/news.rss'])
        self.assertEqual(report.stopped_reason, '')

    def test_a_page_that_sends_on_names_the_address_to_check(self):
        report, calls = self.inspect({'/': httpx.Response(301, headers={'Location': 'https://www.example.test/start'})})
        self.assertEqual((report.stopped_reason, calls), ('redirected', ['/robots.txt', '/']))
        self.assertIn('https://www.example.test/start', report.recommendation)
        report, _ = self.inspect({'/': httpx.Response(302, headers={'Location': 'javascript:alert(1)'})})
        self.assertEqual(report.stopped_reason, 'redirected')
        self.assertNotIn('javascript', report.recommendation)

    def test_signer_origin_mismatch_fails_closed(self):
        with self.assertRaises(web_bot_auth.AuthError) as ctx:
            asyncio.run(polite_hints.inspect_site('https://other.example.test/', policy=self._policy(), signer=self.signer))
        self.assertEqual(ctx.exception.code, 'origin_mismatch')

        self.assertEqual(polite_hints.maybe_sign_headers(None, 'GET', ORIGIN + '/list.txt'), {})
        self.assertEqual(polite_hints.maybe_sign_headers(self.signer, 'GET', 'https://other.example.test/list.txt'), {})
        self.assertEqual(polite_hints.maybe_sign_headers(self.signer, 'GET', 'http://service.example.test/list.txt'), {})
        signed = polite_hints.maybe_sign_headers(self.signer, 'GET', ORIGIN + '/list.txt')
        self.assertEqual(self.verifier.verify('GET', ORIGIN + '/list.txt', signed), web_bot_keys.thumbprint(self.private.public_key()))

    def test_collection_run_bot_signer_opt_in_and_default_unchanged(self):
        seen_headers: list[tuple[bool, httpx.Headers]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            has_sig = 'signature' in request.headers
            seen_headers.append((has_sig, request.headers))
            if has_sig:
                self.verifier.verify('GET', str(request.url), request.headers)
            return httpx.Response(200, text='192.0.2.1:8080\n')

        orig_client = httpx.AsyncClient

        def fake_client(*args, **kwargs):
            kwargs['transport'] = httpx.MockTransport(handler)
            return orig_client(*args, **kwargs)

        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        conn, _ = schema.open_db(tmp / schema.DB_FILENAME)
        self.addCleanup(conn.close)

        from proxy_workbench.proxies.checks import engine

        async def fake_validate(url, allow_private):
            return url, 'service.example.test', 443, '93.184.216.34'

        with patch.object(httpx, 'AsyncClient', side_effect=fake_client), \
                patch.object(engine, '_validate_source_destination', side_effect=fake_validate):
            asyncio.run(collection_run.collect(conn, [ORIGIN + '/proxies-a.txt'], []))
            asyncio.run(collection_run.collect(conn, [ORIGIN + '/proxies-b.txt'], [], bot_signer=self.signer))

        self.assertEqual([item[0] for item in seen_headers], [False, True])

    def test_cli_polite_check_json_and_validation(self):
        fake_report = polite_hints.SiteReport(
            url=ORIGIN + '/',
            origin=ORIGIN,
            robots_allowed=True,
            crawl_delay_s=0.0,
            apis=(polite_hints.SiteHint(kind='api', url=ORIGIN + '/openapi.json', media_type='application/json', via='well-known'),),
            feeds=(),
            sitemaps=(),
            signed=False,
            bot_agent='',
            requests_made=2,
            stopped_reason='',
            recommendation='Found structured channels: API. Prefer them over scraping HTML pages.',
        )
        out, err = io.StringIO(), io.StringIO()
        with patch.object(polite_hints, 'inspect_site_sync', return_value=fake_report), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = entry.main(['polite-check', '--url', ORIGIN + '/', '--json'])
        self.assertEqual(code, 0, err.getvalue())
        body = json.loads(out.getvalue())
        self.assertEqual(body['apis'][0]['url'], ORIGIN + '/openapi.json')

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = entry.main(['polite-check', '--url', ORIGIN + '/', '--key', 'missing.pem'])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err.getvalue())['code'], 'key_and_agent_required')
