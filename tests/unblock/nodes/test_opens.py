# SPDX-License-Identifier: GPL-3.0-only
"""Tests for desktop `opens.json` loading, verification, ordering, consent, CLI and texts."""
from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import httpx

from proxy_workbench.base import i18n
from proxy_workbench.proxies.checks import ai_services
from proxy_workbench.unblock.nodes import opens as opens_mod, public_nodes, signed_list
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import sites as service_sites
from proxy_workbench.unblock.terminal import cli, commands as service_commands
from tests.unblock.service import test_unblock_service as base
from tests.unblock.service.test_unblock_service import link


ROOT = Path(__file__).resolve().parents[3]
SAMPLE_PATH = Path('/private/tmp/claude-503/s/237261393012/scratchpad/home/opens-sample.json')
SECRET = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
PUBLIC = SECRET.public_key().public_bytes_raw().hex()


def _utc(ts: float) -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(ts))


def _make_doc(checked_at: str | None = None, countries: dict | None = None, services: list | None = None) -> dict:
    return {
        'schema': 1,
        'checked_at': checked_at or _utc(time.time() - 600),
        'services': services or [
            {'id': 'chatgpt', 'name': 'ChatGPT'},
            {'id': 'claude', 'name': 'Claude'},
            {'id': 'gemini', 'name': 'Gemini'},
            {'id': 'copilot', 'name': 'Copilot'},
        ],
        'countries': countries if countries is not None else {
            'DE': {
                'chatgpt': {'asked': 3, 'opened': 3, 'refused': 0},
                'claude': {'asked': 3, 'opened': 3, 'refused': 0},
                'gemini': {'asked': 3, 'opened': 1, 'refused': 0},
                'copilot': {'asked': 3, 'opened': 3, 'refused': 0},
            },
            'NL': {
                'chatgpt': {'asked': 3, 'opened': 3, 'refused': 0},
                'claude': {'asked': 3, 'opened': 3, 'refused': 0},
                'gemini': {'asked': 3, 'opened': 3, 'refused': 0},
                'copilot': {'asked': 3, 'opened': 3, 'refused': 0},
            },
            'HK': {
                'chatgpt': {'asked': 3, 'opened': 0, 'refused': 3},
                'claude': {'asked': 3, 'opened': 0, 'refused': 3},
                'gemini': {'asked': 3, 'opened': 3, 'refused': 0},
                'copilot': {'asked': 3, 'opened': 3, 'refused': 0},
            },
            'MD': {
                'chatgpt': {'asked': 3, 'opened': 3, 'refused': 0},
                'claude': {'asked': 3, 'opened': 3, 'refused': 0},
                'gemini': {'asked': 3, 'opened': 0, 'refused': 0},
                'copilot': {'asked': 3, 'opened': 3, 'refused': 0},
            },
        },
    }


def _sign_manifest(content: bytes, stamp: str | None = None, *, path: str = 'opens.json', key=SECRET) -> tuple[bytes, bytes]:
    ts = stamp or _utc(time.time() - 600)
    digest = hashlib.sha256(content).hexdigest()
    manifest = f'version 1\ntime {ts}\n{digest} {len(content)} {path}\n'.encode('utf-8')
    sig = (base64.b64encode(key.sign(manifest)).decode('ascii') + '\n').encode('ascii')
    return manifest, sig


class ParsingAndValidation(unittest.TestCase):
    def test_parses_real_sample_if_available(self):
        if not SAMPLE_PATH.is_file():
            self.skipTest('sample file not present')
        doc = opens_mod.parse_opens(SAMPLE_PATH.read_bytes())
        self.assertIsNotNone(doc)
        self.assertEqual([item['id'] for item in doc['services']], ['chatgpt', 'claude', 'gemini', 'copilot'])
        self.assertGreater(len(doc['countries']), 40)
        view = opens_mod.build_view(doc)
        self.assertIsNotNone(view)
        self.assertEqual(view['services']['chatgpt']['total'], len(doc['countries']))

    def test_rejects_damaged_and_hostile_inputs(self):
        stamp = _utc(time.time())
        good_service = [{'id': 'chatgpt', 'name': 'ChatGPT'}]
        cases = [
            b'',
            b'{bad json',
            b'\xff\xfe',
            b'[]',
            b' ' * (opens_mod.MAX_BYTES + 1),
            {'schema': 2, 'checked_at': stamp, 'services': good_service, 'countries': {'DE': {'chatgpt': {'asked': 1, 'opened': 1, 'refused': 0}}}},
            {'schema': True, 'checked_at': stamp, 'services': good_service, 'countries': {'DE': {'chatgpt': {'asked': 1, 'opened': 1, 'refused': 0}}}},
            {'schema': 1, 'checked_at': 'not-a-date', 'services': good_service, 'countries': {'DE': {'chatgpt': {'asked': 1, 'opened': 1, 'refused': 0}}}},
            {'schema': 1, 'checked_at': stamp, 'services': [], 'countries': {'DE': {'chatgpt': {'asked': 1, 'opened': 1, 'refused': 0}}}},
            {'schema': 1, 'checked_at': stamp, 'services': [{'id': 'BAD ID', 'name': 'X'}], 'countries': {'DE': {'BAD ID': {'asked': 1, 'opened': 1, 'refused': 0}}}},
            {'schema': 1, 'checked_at': stamp, 'services': [{'id': 'chatgpt', 'name': 'Bad\nName'}], 'countries': {'DE': {'chatgpt': {'asked': 1, 'opened': 1, 'refused': 0}}}},
            {'schema': 1, 'checked_at': stamp, 'services': good_service * 2, 'countries': {'DE': {'chatgpt': {'asked': 1, 'opened': 1, 'refused': 0}}}},
            {'schema': 1, 'checked_at': stamp, 'services': good_service, 'countries': {}},
        ]
        for case in cases:
            with self.subTest(case=str(case)[:60]):
                self.assertIsNone(opens_mod.parse_opens(case))

    def test_strips_extra_fields_and_invalid_countries(self):
        stamp = _utc(time.time())
        raw = {
            'schema': 1,
            'checked_at': stamp,
            'evil': '198.51.100.1',
            'services': [{'id': 'chatgpt', 'name': ' ChatGPT ', 'url': 'https://evil.invalid'}],
            'countries': {
                'DE': {'chatgpt': {'asked': 3, 'opened': 2, 'refused': 1, 'ip': '1.2.3.4'}, 'other': {'asked': 1, 'opened': 1, 'refused': 0}},
                'XX': {'chatgpt': {'asked': 3, 'opened': 3, 'refused': 0}},
                'de': {'chatgpt': {'asked': 3, 'opened': 3, 'refused': 0}},
                '12': {'chatgpt': {'asked': 3, 'opened': 3, 'refused': 0}},
                'AP': {'chatgpt': {'asked': 3, 'opened': 3, 'refused': 0}},
                'NL': {'chatgpt': {'asked': 2, 'opened': 2, 'refused': 1}},
                'FR': {'chatgpt': {'asked': True, 'opened': 1, 'refused': 0}},
                'GB': {'chatgpt': {'asked': 0, 'opened': 0, 'refused': 0}},
                'US': {'chatgpt': {'asked': 10_001, 'opened': 1, 'refused': 0}},
            },
        }
        clean = opens_mod.parse_opens(raw)
        self.assertEqual(clean, {
            'schema': 1,
            'checked_at': stamp,
            'services': [{'id': 'chatgpt', 'name': 'ChatGPT'}],
            'countries': {'DE': {'chatgpt': {'asked': 3, 'opened': 2, 'refused': 1}}},
        })

    def test_age_limits(self):
        now = 1_800_000_000.0
        for age, expected in (
            (0, True),
            (24 * 3600 - 1, True),
            (24 * 3600 + 1, False),
            (-1800, True),
            (-3601, False),
        ):
            with self.subTest(age=age):
                doc = _make_doc(checked_at=_utc(now - age))
                self.assertIs(opens_mod.is_fresh(doc, now=now), expected)


class FetchAndVerify(unittest.TestCase):
    def setUp(self):
        public_nodes.reset_http_state()
        self.addCleanup(public_nodes.reset_http_state)

    def test_only_uses_existing_fresh_hosts(self):
        expected_hosts = {httpx.URL(u).host for u in public_nodes._expanded_mirrors((public_nodes.FRESH.url, *public_nodes.FRESH.mirrors))}
        actual_hosts = {httpx.URL(u).host for u in opens_mod._urls_for('opens.json')}
        self.assertEqual(actual_hosts, expected_hosts)

    def test_consent_required(self):
        asked = []

        async def fetch(url):
            asked.append(url)
            return b''

        for bad_consent in (False, None, 1, 'yes'):
            with self.subTest(bad_consent), self.assertRaises(UnblockError) as ctx:
                asyncio.run(opens_mod.fetch_opens(fetch, consent=bad_consent))
            self.assertEqual(ctx.exception.code, 'public_nodes_need_consent')
        self.assertEqual(asked, [])

    def test_direct_github_accepted_without_manifest(self):
        now = time.time()
        doc = _make_doc(checked_at=_utc(now - 60))
        payload = json.dumps(doc).encode('utf-8')
        asked = []

        async def fetch(url):
            asked.append(url)
            if url.startswith('https://raw.githubusercontent.com/') and url.endswith('/opens.json'):
                return payload
            raise UnblockError('source_not_found', 404)

        got = asyncio.run(opens_mod.fetch_opens(fetch, consent=True, now=now, keys=(PUBLIC,)))
        self.assertEqual(got, doc)
        self.assertEqual(len(asked), 1)
        self.assertTrue(asked[0].endswith('/servers/opens.json'))

    def test_cut_or_stale_github_falls_back_to_signed_mirror(self):
        now = time.time()
        doc = _make_doc(checked_at=_utc(now - 120))
        payload = json.dumps(doc).encode('utf-8')
        stale_payload = json.dumps(_make_doc(checked_at=_utc(now - 25 * 3600))).encode('utf-8')
        manifest, sig = _sign_manifest(payload, _utc(now - 120))
        other_key = Ed25519PrivateKey.generate()
        bad_manifest, bad_sig = _sign_manifest(payload, _utc(now - 120), key=other_key)
        stale_manifest, stale_sig = _sign_manifest(payload, _utc(now - 25 * 3600))
        asked = []

        async def fetch(url):
            asked.append(url)
            if 'raw.githubusercontent.com' in url:
                cut = public_nodes.Fetched(payload)
                cut.cut = True
                return cut
            if 'raw.githack.com' in url:
                if url.endswith('opens.json'):
                    return payload
                if url.endswith('manifest.txt'):
                    return bad_manifest
                return bad_sig
            if 'cdn.jsdelivr.net' in url:
                if url.endswith('opens.json'):
                    return stale_payload
                if url.endswith('manifest.txt'):
                    return manifest
                return sig
            if 'fastly.jsdelivr.net' in url:
                if url.endswith('opens.json'):
                    return payload
                if url.endswith('manifest.txt'):
                    return stale_manifest
                return stale_sig
            if 'gcore.jsdelivr.net' in url:
                if url.endswith('opens.json'):
                    return payload
                if url.endswith('manifest.txt'):
                    return manifest
                return sig
            raise UnblockError('source_timeout')

        with mock.patch.object(public_nodes, 'NEXT_MIRROR', 0.05):
            got = asyncio.run(opens_mod.fetch_opens(fetch, consent=True, now=now, keys=(PUBLIC,)))
        self.assertEqual(got, doc)
        self.assertTrue(any('gcore.jsdelivr.net' in url and url.endswith('manifest.sig') for url in asked))

    def test_verify_manifest_rejects_mismatch_and_wrong_path(self):
        now = time.time()
        payload = json.dumps(_make_doc(checked_at=_utc(now - 60))).encode('utf-8')
        manifest, sig = _sign_manifest(payload, _utc(now - 60))
        self.assertTrue(opens_mod.verify_manifest_file('opens.json', payload, manifest, sig, keys=(PUBLIC,), now=now))
        self.assertFalse(opens_mod.verify_manifest_file('opens.json', payload + b' ', manifest, sig, keys=(PUBLIC,), now=now))
        self.assertFalse(opens_mod.verify_manifest_file('fresh.txt', payload, manifest, sig, keys=(PUBLIC,), now=now))
        self.assertFalse(opens_mod.verify_manifest_file('opens.json', payload, manifest, b'not-base64!', keys=(PUBLIC,), now=now))
        self.assertFalse(opens_mod.verify_manifest_file('opens.json', payload, manifest, sig, keys=signed_list.KEYS, now=now))


class ServiceIntegration(base.Case):
    def look(self, answers, seen=None):
        def fake(found, nodes, sites, options, stopped, want, in_order=False):
            if seen is not None:
                seen.extend(node.name for node in nodes)
            for node in nodes:
                found.keep(node, answers[node.name])
                found._show(answers[node.name])
            return [node for node in nodes if not any(answers[node.name].values())]
        return mock.patch.object(service_sites.Sites, '_look', fake)

    def keys(self, **countries):
        base.Session.alive = set(countries)
        self.ok('add', text='\n'.join(link(name, 444 + index) for index, name in enumerate(countries)))
        ids = {row['name']: row['id'] for row in self.ok('state')['nodes']}
        self.service.private.set(countries={ids[name]: code for name, code in countries.items() if code})

    def test_opens_disk_cache_age_symlink_and_rate_limit(self):
        now = time.time()
        doc = _make_doc(checked_at=_utc(now - 600))
        self.assertIsNone(self.service.opens.current(now=now))
        self.assertTrue(self.service.opens.due(now=now))

        self.service.opens.save(doc, attempted_at=now)
        self.assertEqual(self.service.opens.current(now=now), doc)
        # Rate limited for 3 hours, persisted across reload.
        self.assertFalse(self.service.opens.due(now=now + 3 * 3600 - 1))
        other = opens_mod.Opens(self.service)
        self.assertFalse(other.due(now=now + 3 * 3600 - 1))
        self.assertTrue(other.due(now=now + 3 * 3600))
        # Stale after 24 hours.
        self.assertIsNone(self.service.opens.current(now=now + 24 * 3600))

        # Damaged file ignored.
        self.service.opens.path.write_text('{broken', encoding='utf-8')
        self.assertIsNone(self.service.opens.current(now=now))

        # Symlink ignored.
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp) / 'opens.json'
            real.write_text(json.dumps(doc), encoding='utf-8')
            self.service.opens.path.unlink()
            self.service.opens.path.symlink_to(real)
            self.assertIsNone(self.service.opens.current(now=now))

    def test_refresh_consent_and_no_extra_requests_on_status(self):
        with self.assertRaises(UnblockError) as ctx:
            asyncio.run(self.service.opens.refresh())
        self.assertEqual(ctx.exception.code, 'public_nodes_need_consent')

        called = []

        def boom_fetch(*args, **kwargs):
            called.append((args, kwargs))
            raise AssertionError('unexpected network request')

        with mock.patch.object(self.service, 'fetch', boom_fetch):
            reply = self.ok('ai.services')
            self.assertIsNone(reply['opens'])
        self.assertEqual(called, [])

    def test_collect_loads_opens_once_in_three_hours(self):
        now = time.time()
        doc = _make_doc(checked_at=_utc(now - 60))
        payload = json.dumps(doc).encode('utf-8')
        opens_calls = []

        async def fetch(url):
            if url.endswith('/opens.json'):
                opens_calls.append(url)
                return payload
            return b'trojan://word@srv.example:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%2050%20ms\n'

        with opens_mod.with_opens(self.service.opens), mock.patch.object(public_nodes, 'parse') as parse_mock:
            parse_mock.return_value = mock.Mock(nodes=[], skipped=[])
            with contextlib.suppress(UnblockError):
                asyncio.run(public_nodes.collect(fetch, consent=True, sources=[public_nodes.FRESH]))
            with contextlib.suppress(UnblockError):
                asyncio.run(public_nodes.collect(fetch, consent=True, sources=[public_nodes.FRESH]))
        self.assertEqual(len(opens_calls), 1)
        self.assertEqual(self.service.opens.current(), doc)

    def test_no_server_waits_for_a_silent_opens_file(self):
        asked = []

        async def fetch(url):
            if url.endswith('/opens.json'):
                asked.append(url)
                await asyncio.sleep(30)
            return b'trojan://word@srv.example:443#x\n'

        with opens_mod.with_opens(self.service.opens), mock.patch.object(public_nodes, 'parse') as parse_mock, \
                mock.patch.object(public_nodes, 'OPENS_GRACE', .05):
            parse_mock.return_value = mock.Mock(nodes=[], skipped=[])
            begun = time.monotonic()
            with contextlib.suppress(UnblockError):
                asyncio.run(public_nodes.collect(fetch, consent=True, sources=[public_nodes.FRESH]))
        self.assertTrue(asked)
        self.assertLess(time.monotonic() - begun, 5)

    def test_ordering_uses_opens_and_chosen_country_always_wins(self):
        doc = _make_doc()
        self.service.opens.save(doc)
        # HK refuses ChatGPT, MD is unknown for Gemini, NL opens all 4.
        self.keys(Refused='HK', Unknown='MD', Good='NL', NoCountry='')
        all_names = ('Refused', 'Unknown', 'Good', 'NoCountry')
        works = dict.fromkeys(all_names, {'chatgpt.com': None, 'gemini.google.com': None})
        seen = []
        with self.look(works, seen):
            self.ok('start', must_open=['chatgpt', 'gemini'], system_proxy=False)
            self.phase('connected')
        self.assertEqual(seen[0], 'Good')
        self.assertEqual(seen[-1], 'Refused')
        self.assertEqual(set(seen[1:3]), {'Unknown', 'NoCountry'})
        # Every server is still passed to _look (it is only an order).
        self.assertEqual(len(seen), 4)

        # Single service where HK opens (Gemini) must NOT put HK last.
        self.ok('stop')
        self.phase('stopped')
        seen_gemini = []
        with self.look(dict.fromkeys(all_names, {'gemini.google.com': None}), seen_gemini):
            self.ok('start', must_open=['gemini'], system_proxy=False)
            self.phase('connected')
        self.assertEqual(set(seen_gemini[:2]), {'Good', 'Refused'})

        # A country chosen by the person ALWAYS wins, even if opens.json says it refuses.
        self.ok('stop')
        self.phase('stopped')
        seen_chosen = []
        with self.look(works, seen_chosen):
            self.ok('start', must_open=['chatgpt'], country='HK', system_proxy=False)
            self.phase('connected')
        self.assertEqual(seen_chosen, ['Refused'])

    def test_suggest_countries_and_view(self):
        doc = _make_doc()
        self.assertEqual(
            opens_mod.suggest_countries(doc, ('chatgpt', 'claude'), counts={'NL': 5, 'DE': 20}, exclude='HK'),
            ['DE', 'NL'],
        )
        self.assertEqual(
            opens_mod.suggest_countries(doc, ('chatgpt', 'claude'), counts={'NL': 5, 'DE': 20}, avoid=('DE',), exclude='HK'),
            ['NL', 'MD'],
        )
        self.service.opens.save(doc)
        reply = self.ok('ai.services')
        self.assertEqual(reply['opens']['services']['chatgpt'], {
            'opened': 3,
            'total': 4,
            'refused': ['HK'],
            'good': ['DE', 'NL', 'MD'],
        })


class CliAndTexts(unittest.TestCase):
    def _run_check(self, lang: str, *, opens_view: dict | None, country: str = '', as_json: bool = False) -> str:
        args = cli._parser().parse_args(['check', *(['--json'] if as_json else []), 'chatgpt', 'gemini'])
        fake_client = mock.MagicMock()
        fake_client.json = as_json
        fake_client.__enter__.return_value = fake_client
        fake_client.__exit__.return_value = False
        fake_client.job.return_value = {
            'through': False,
            'country': 'PL',
            'checks': [
                {'site': 'chatgpt.com', 'ok': True, 'code': None, 'service': 'chatgpt'},
                {'site': 'gemini.google.com', 'ok': True, 'code': None, 'service': 'gemini'},
            ],
        }
        fake_client.act.side_effect = lambda action, **_: (
            {'opens': opens_view} if action == 'ai.services'
            else {'options': {'country': country, 'avoid_countries': []}}
        )
        printed = []
        fake_client.show.side_effect = lambda data, *lines: printed.append((data, lines))
        with mock.patch.object(service_commands, 'Client', return_value=fake_client), \
                mock.patch.object(i18n, 'LANG', lang):
            rc = service_commands._check(args)
        self.assertEqual(rc, 0)
        return printed[0]

    def test_cli_check_shows_opens_and_suggestion_in_en_and_ru(self):
        doc = _make_doc()
        view = opens_mod.build_view(doc, counts={'DE': 10, 'NL': 8})
        data_en, lines_en = self._run_check('en', opens_view=view, country='HK')
        text_en = '\n'.join(lines_en)
        self.assertIn('opens in 3 of 4 countries', text_en)
        self.assertIn('Not in the chosen country. Try: Germany, Netherlands', text_en)
        self.assertEqual(data_en['opens'], view)

        _, lines_ru = self._run_check('ru', opens_view=view, country='HK')
        text_ru = '\n'.join(lines_ru)
        self.assertIn('открывается в 3 из 4 стран', text_ru)
        self.assertIn('Не работает в выбранной стране. Попробуйте: Германия, Нидерланды', text_ru)

        # Quiet when no fresh opens.json.
        data_quiet, lines_quiet = self._run_check('en', opens_view=None, country='HK')
        self.assertNotIn('opens', data_quiet)
        self.assertNotIn('Not in the chosen country', '\n'.join(lines_quiet))

    def test_new_i18n_keys_placeholders_and_style(self):
        keys = (
            'workspace.unblock.ai.opensIn',
            'workspace.unblock.ai.notInCountryTry',
            'workspace.unblock.ai.notInCountry',
            'workspace.unblock.ai.tryCountry',
        )
        en = (ROOT / 'frontend/app/en.mjs').read_text(encoding='utf-8')
        ru = (ROOT / 'frontend/app/ru.mjs').read_text(encoding='utf-8')
        built = (ROOT / 'proxy_workbench/ui/app.js').read_text(encoding='utf-8')
        for key in keys:
            pattern = re.compile(rf"'{re.escape(key)}':\s*\"([^\"]+)\"")
            en_match = pattern.search(en)
            ru_match = pattern.search(ru)
            self.assertIsNotNone(en_match, f'missing in en.mjs: {key}')
            self.assertIsNotNone(ru_match, f'missing in ru.mjs: {key}')
            self.assertIn(key, built)
            self.assertEqual(set(re.findall(r'\{[a-z]+\}', en_match[1])), set(re.findall(r'\{[a-z]+\}', ru_match[1])))
            self.assertNotIn('—', en_match[1])
            self.assertNotIn('—', ru_match[1])


if __name__ == '__main__':
    unittest.main()
