# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests for packaging/fresh_proxy_lists.py and its fresh_readme integration."""
from __future__ import annotations

import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest

from proxy_workbench.proxies.sources import catalog as source_catalog

ROOT = Path(__file__).resolve().parents[3]


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_proxies = _load('fresh_proxies', 'packaging/fresh_proxies.py')
fresh_proxy_lists = _load('fresh_proxy_lists', 'packaging/fresh_proxy_lists.py')
fresh_readme = _load('fresh_readme', 'packaging/fresh_readme.py')

NOW = '2026-12-26T10:00:00Z'


class GithubSourcesTests(unittest.TestCase):
    def test_extract_github_repo_validates_and_rejects_bad_urls(self):
        self.assertEqual(
            fresh_proxy_lists.extract_github_repo({'homepage': 'https://github.com/Owner-1/my_repo.git'}),
            'Owner-1/my_repo',
        )
        self.assertEqual(
            fresh_proxy_lists.extract_github_repo({
                'data_urls': ['https://raw.githubusercontent.com/alice/proxies/main/http.txt'],
            }),
            'alice/proxies',
        )
        for bad in (
            {'homepage': 'https://example.com/alice/proxies'},
            {'homepage': 'https://github.com/alice/../secret'},
            {'homepage': 'https://github.com/onlyowner'},
            {'homepage': 'ftp://github.com/alice/proxies'},
            {'data_urls': ['not a url']},
            {},
        ):
            with self.subTest(bad=bad):
                self.assertIsNone(fresh_proxy_lists.extract_github_repo(bad))

    def test_github_proxy_sources_dedups_and_excludes_self_non_gh_and_socks4(self):
        cat = source_catalog.load_bundled()
        grouped = fresh_proxy_lists.github_proxy_sources(cat)
        repos = [repo for repo, _ in grouped]
        self.assertGreater(len(repos), 40)
        self.assertEqual(len(repos), len({r.lower() for r in repos}))
        self.assertNotIn('davidvoitenko/proxy-workbench', {r.lower() for r in repos})
        for _, sources in grouped:
            for src in sources:
                protos = {str(p).lower() for p in (src.get('protocols') or ()) if p}
                self.assertFalse(protos and protos <= {'socks4'}, src['id'])
        # Multi-file repos are grouped into one entry.
        monosans = [sources for repo, sources in grouped if repo.lower() == 'monosans/proxy-list']
        self.assertEqual(len(monosans), 1)
        self.assertGreaterEqual(len(monosans[0]), 2)


class MeasureAndSanitizeTests(unittest.TestCase):
    def test_measure_repo_lists_runs_per_repo_validates_stderr_and_respects_budget(self):
        by_repo = {
            'alice/list': [
                fresh_proxies.ProxyCandidate('45.10.1.1:8080', '45.10.1.1', 8080, ('http',)),
                fresh_proxies.ProxyCandidate('45.10.1.2:1080', '45.10.1.2', 1080, ('socks5',)),
            ],
            'bob/bad-stderr': [
                fresh_proxies.ProxyCandidate('45.20.1.1:8080', '45.20.1.1', 8080, ('http',)),
            ],
            'carol/inconsistent': [
                fresh_proxies.ProxyCandidate('45.30.1.1:8080', '45.30.1.1', 8080, ('http',)),
            ],
            'dave/over-budget': [
                fresh_proxies.ProxyCandidate('45.40.1.1:8080', '45.40.1.1', 8080, ('http',)),
            ],
        }
        clock = [0.0]
        calls = []

        def runner(cmd, *, input, capture_output, text, timeout, check):
            batch = json.loads(input)
            addr = batch[0]['address']
            calls.append((cmd, len(batch), addr))
            if addr.startswith('45.10.'):
                return types.SimpleNamespace(
                    stdout=json.dumps([{'at': 0, 'kind': 'http', 'address': addr, 'delay': 80, 'country': 'DE'}]),
                    stderr='tested=2 forged=1\n',
                )
            if addr.startswith('45.20.'):
                return types.SimpleNamespace(stdout='[]', stderr='unknown format\n')
            if addr.startswith('45.30.'):
                clock[0] += 55.0
                return types.SimpleNamespace(
                    stdout=json.dumps([{'at': 0, 'kind': 'http', 'address': addr, 'delay': 90, 'country': 'NL'}]),
                    stderr='tested=1 forged=1\n',
                )
            raise AssertionError('Should not probe after budget is exhausted')

        rows = fresh_proxy_lists.measure_repo_lists(
            Path('/fake/engine'),
            by_repo,
            sample=5,
            budget=60.0,
            runner=runner,
            clock=lambda: clock[0],
            checked_at=NOW,
        )
        self.assertEqual(len(calls), 3)
        self.assertEqual(rows, [{
            'repo': 'alice/list',
            'listed': 2,
            'checked': 2,
            'alive': 1,
            'forged': 1,
            'checked_at': NOW,
            'fingerprint': hashlib.sha256(b'45.10.1.1:8080\n45.10.1.2:1080').hexdigest(),
            'last_changed': '2026-12-26',
        }])

    def test_fingerprint_covers_the_unique_list_beyond_the_sample_without_publishing_addresses(self):
        first = fresh_proxies.ProxyCandidate('45.10.1.1:8080', '45.10.1.1', 8080, ('http',))
        second = fresh_proxies.ProxyCandidate('45.10.1.2:1080', '45.10.1.2', 1080, ('socks5',))
        rows = fresh_proxy_lists.measure_repo_lists(
            Path('/fake/engine'), {'alice/list': [second, first, second]}, sample=1,
            runner=lambda *args, **kwargs: types.SimpleNamespace(stdout='[]', stderr='tested=1 forged=0'),
            checked_at=NOW,
        )
        self.assertEqual(rows[0]['fingerprint'], hashlib.sha256(b'45.10.1.1:8080\n45.10.1.2:1080').hexdigest())
        self.assertEqual(rows[0]['last_changed'], NOW[:10])
        for candidate in (first, second):
            self.assertNotIn(candidate.ip, json.dumps(rows))

    def test_measure_repo_lists_keeps_going_after_subprocess_error(self):
        by_repo = {
            'alice/fail': [fresh_proxies.ProxyCandidate('45.10.1.1:8080', '45.10.1.1', 8080, ('http',))],
            'bob/ok': [fresh_proxies.ProxyCandidate('45.20.1.1:8080', '45.20.1.1', 8080, ('http',))],
        }

        def runner(cmd, *, input, **kwargs):
            batch = json.loads(input)
            if batch[0]['address'].startswith('45.10.'):
                raise subprocess.TimeoutExpired(cmd, 1)
            return types.SimpleNamespace(stdout='[]', stderr='tested=1 forged=0\n')

        rows = fresh_proxy_lists.measure_repo_lists(
            Path('/fake/engine'), by_repo, runner=runner, clock=lambda: 0.0, checked_at=NOW,
        )
        self.assertEqual([r['repo'] for r in rows], ['bob/ok'])

    def test_sanitize_proxy_lists_rejects_hostile_and_invalid_rows(self):
        doc = {
            'schema': 1,
            'checked_at': NOW,
            'extra_top': 'drop-me',
            'lists': [
                {'repo': 'alice/ok', 'listed': 50, 'checked': 10, 'alive': 3, 'forged': 2, 'checked_at': NOW, 'rating': 'bad'},
                {'repo': 'alice/OK', 'listed': 60, 'checked': 10, 'alive': 4, 'forged': 1, 'checked_at': '2026-12-26T10:01:00Z'},
                {'repo': '../evil', 'listed': 5, 'checked': 5, 'alive': 1, 'forged': 0, 'checked_at': NOW},
                {'repo': '<script>/x', 'listed': 5, 'checked': 5, 'alive': 1, 'forged': 0, 'checked_at': NOW},
                {'repo': 'bob/bool', 'listed': True, 'checked': 5, 'alive': 1, 'forged': 0, 'checked_at': NOW},
                {'repo': 'bob/over', 'listed': 5, 'checked': 5, 'alive': 4, 'forged': 2, 'checked_at': NOW},
                {'repo': 'bob/future', 'listed': 5, 'checked': 5, 'alive': 1, 'forged': 0, 'checked_at': '2026-12-27T10:00:00Z'},
                {'repo': 'bob/not-allowed', 'listed': 5, 'checked': 5, 'alive': 1, 'forged': 0, 'checked_at': NOW},
            ],
        }
        clean = fresh_proxy_lists.sanitize_proxy_lists(doc, allowed_repos={'alice/ok'}, now=NOW)
        self.assertEqual(clean, {
            'schema': 1,
            'checked_at': NOW,
            'lists': [{
                'repo': 'alice/ok',
                'listed': 60,
                'checked': 10,
                'alive': 4,
                'forged': 1,
                'checked_at': '2026-12-26T10:01:00Z',
            }],
        })
        self.assertIsNone(fresh_proxy_lists.sanitize_proxy_lists({'schema': 2, 'checked_at': NOW, 'lists': []}))
        self.assertIsNone(fresh_proxy_lists.sanitize_proxy_lists({'schema': 1, 'checked_at': 'bad', 'lists': []}))
        self.assertIsNone(fresh_proxy_lists.sanitize_proxy_lists({'schema': 1, 'checked_at': NOW, 'lists': 'no'}))

    def test_optional_freshness_fields_require_valid_hash_and_bounded_calendar_day(self):
        row = dict(repo='alice/list', listed=10, checked=5, alive=2, forged=1, checked_at=NOW)
        now = fresh_proxy_lists._parse_utc(NOW)

        def clean(**fields):
            return fresh_proxy_lists._sanitize_row(dict(row, **fields), allowed_map=None, max_dt=now)

        self.assertEqual(clean(), row)
        self.assertEqual(clean(fingerprint='A' * 16, last_changed='2026-12-27'),
                         dict(row, fingerprint='a' * 16, last_changed='2026-12-27'))
        for value in (None, 42, 'a' * 15, 'b' * 65, 'x' * 32, 'f' * 32 + '\n'):
            with self.subTest(fingerprint=value):
                self.assertIsNone(clean(fingerprint=value))
        for value in (None, 42, '2026-02-29', '20261226', '2026-1-01', '2026-12-28'):
            with self.subTest(last_changed=value):
                self.assertIsNone(clean(last_changed=value))

    def test_merge_tracks_content_across_checks_independently_of_counts(self):
        def snapshot(stamp, **fields):
            row = dict(repo='alice/list', listed=10, checked=5, alive=2, forged=1, checked_at=stamp)
            return {'schema': 1, 'checked_at': stamp, 'lists': [dict(row, **fields)]}

        previous = snapshot('2026-11-01T10:00:00Z', fingerprint='a' * 64, last_changed='2026-10-25')
        new = snapshot(NOW, repo='Alice/List', fingerprint='a' * 64, last_changed=NOW[:10], alive=1)
        same = fresh_proxy_lists.merge_proxy_lists(new, previous, now=NOW)
        self.assertEqual(same['lists'], [dict(new['lists'][0], last_changed='2026-10-25')])
        self.assertEqual(new['lists'][0]['last_changed'], NOW[:10])
        older = snapshot(NOW, repo='Alice/List', fingerprint='a' * 64, last_changed='2026-09-01', alive=1)
        self.assertEqual(fresh_proxy_lists.merge_proxy_lists(older, previous, now=NOW)['lists'][0]['last_changed'], '2026-09-01')
        changed = snapshot('2026-12-27T10:00:00Z', fingerprint='b' * 64)
        updated = fresh_proxy_lists.merge_proxy_lists(changed, same)
        self.assertEqual(updated['lists'], [dict(changed['lists'][0], last_changed='2026-12-27')])
        legacy = snapshot(NOW)
        self.assertEqual(fresh_proxy_lists.merge_proxy_lists(legacy, previous), legacy)

    def test_merge_keeps_only_latest_and_drops_old_entries(self):
        old_dt = (datetime.datetime(2026, 12, 26, 10, 0, tzinfo=datetime.timezone.utc)
                  - datetime.timedelta(days=8)).strftime('%Y-%m-%dT%H:%M:%SZ')
        recent_dt = '2026-12-25T10:00:00Z'
        prev_doc = {
            'schema': 1,
            'checked_at': recent_dt,
            'lists': [
                {'repo': 'alice/list', 'listed': 10, 'checked': 10, 'alive': 1, 'forged': 0, 'checked_at': recent_dt},
                {'repo': 'bob/recent', 'listed': 20, 'checked': 10, 'alive': 2, 'forged': 0, 'checked_at': recent_dt},
                {'repo': 'carol/stale', 'listed': 30, 'checked': 10, 'alive': 3, 'forged': 0, 'checked_at': old_dt},
            ],
        }
        new_doc = {
            'schema': 1,
            'checked_at': NOW,
            'lists': [
                {'repo': 'alice/list', 'listed': 15, 'checked': 12, 'alive': 5, 'forged': 1, 'checked_at': NOW},
            ],
        }
        merged = fresh_proxy_lists.merge_proxy_lists(
            new_doc,
            prev_doc,
            allowed_repos={'alice/list', 'bob/recent', 'carol/stale'},
            now=NOW,
            max_age_days=7,
        )
        self.assertEqual(merged['checked_at'], NOW)
        self.assertEqual([r['repo'] for r in merged['lists']], ['alice/list', 'bob/recent'])
        self.assertEqual(merged['lists'][0]['alive'], 5)

    def test_sync_and_fresh_readme_integration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_dir, prev_dir, out_dir = root / 'new', root / 'prev', root / 'out'
            new_dir.mkdir(); prev_dir.mkdir()
            (new_dir / 'fresh.txt').write_text(
                'vless://u@198.51.100.1:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%2080%20ms\n',
                encoding='utf-8',
            )
            (new_dir / 'fresh.json').write_text(json.dumps({
                'schema': 1, 'checked_at': NOW, 'asked': 1, 'opened': 1, 'answered': 1, 'published': 1,
                'countries': {'DE': 1},
            }), encoding='utf-8')

            # Without proxy-lists.json, nothing extra is created.
            info = fresh_readme.build_branch_files(new_dir, prev_dir, out_dir, now=NOW)
            self.assertFalse(info['has_proxy_lists'])
            self.assertFalse((out_dir / 'proxy-lists.json').exists())

            # With a valid repo from the bundled catalog, proxy-lists.json is sanitized and written.
            repo = fresh_proxy_lists.github_proxy_sources()[0][0]
            (new_dir / 'proxy-lists.json').write_text(json.dumps({
                'schema': 1,
                'checked_at': NOW,
                'lists': [
                    {'repo': repo, 'listed': 40, 'checked': 20, 'alive': 6, 'forged': 1, 'checked_at': NOW, 'note': 'bad'},
                    {'repo': 'evil/unlisted', 'listed': 5, 'checked': 5, 'alive': 5, 'forged': 0, 'checked_at': NOW},
                ],
            }), encoding='utf-8')
            out2 = root / 'out2'
            info2 = fresh_readme.build_branch_files(new_dir, prev_dir, out2, now=NOW)
            self.assertTrue(info2['has_proxy_lists'])
            saved = json.loads((out2 / 'proxy-lists.json').read_text(encoding='utf-8'))
            self.assertEqual([r['repo'] for r in saved['lists']], [repo])
            self.assertNotIn('note', saved['lists'][0])

            # Oversized files are ignored safely.
            (new_dir / 'proxy-lists.json').write_bytes(b' ' * (fresh_proxy_lists.MAX_FILE_BYTES + 1))
            out3 = root / 'out3'
            info3 = fresh_readme.build_branch_files(new_dir, prev_dir, out3, now=NOW)
            self.assertFalse(info3['has_proxy_lists'])
            self.assertFalse((out3 / 'proxy-lists.json').exists())

    def test_main_exit_codes(self):
        repo = fresh_proxy_lists.github_proxy_sources()[0][0]

        async def empty_collector():
            return {}

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            self.assertEqual(fresh_proxy_lists.main(['--engine', '/fake', '--out-dir', str(out)], collector=empty_collector), 2)
            self.assertFalse(out.exists())

        async def ok_collector():
            return {repo: [fresh_proxies.ProxyCandidate('45.50.1.1:8080', '45.50.1.1', 8080, ('http',))]}

        def ok_runner(cmd, *, input, **kwargs):
            return types.SimpleNamespace(
                stdout=json.dumps([{'at': 0, 'kind': 'http', 'address': '45.50.1.1:8080', 'delay': 70, 'country': 'DE'}]),
                stderr='tested=1 forged=0\n',
            )

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            rc = fresh_proxy_lists.main(
                ['--engine', '/fake', '--out-dir', str(out)],
                collector=ok_collector, runner=ok_runner, now=NOW,
                read=lambda url: '<feed><updated>2026-12-26T01:00:00Z</updated><entry><updated>2026-10-05T01:00:00Z',
            )
            self.assertEqual(rc, 0)
            saved = json.loads((out / 'proxy-lists.json').read_text(encoding='utf-8'))
            self.assertEqual(saved['lists'][0]['repo'], repo)
            self.assertEqual(saved['lists'][0]['last_changed'], '2026-10-05')

    def test_the_day_of_a_list_comes_from_its_last_commit(self):
        raw = 'https://raw.githubusercontent.com/alice/list/'
        feeds = {'https://github.com/alice/list/commits/main/http.txt.atom': '2026-11-02',
                 'https://github.com/alice/list/commits/main/a%20b/socks5.txt.atom': '2026-11-20'}

        def read(url):
            if url not in feeds:
                raise OSError(url)
            return f'<feed><updated>2026-12-26T00:00:00Z</updated>\n<entry>\n<updated>{feeds[url]}T00:00:00Z</updated>'

        def day(*urls):
            return fresh_proxy_lists.commit_day([{'data_urls': [url]} for url in urls], read=read)

        self.assertEqual(day(raw + 'main/http.txt'), '2026-11-02')
        self.assertEqual(day(raw + 'refs/heads/main/http.txt', raw + 'main/a b/socks5.txt'), '2026-11-20')
        # One file without an answer, another site or a wiki: nothing is claimed.
        for urls in ((raw + 'main/http.txt', raw + 'main/gone.txt'), (raw + 'main/http.txt', 'https://cdn.example/x/y/z/a'),
                     ('https://raw.githubusercontent.com/wiki/alice/list/http.txt',), (raw + 'main',), ()):
            with self.subTest(urls=urls):
                self.assertIsNone(day(*urls))
        self.assertIsNone(fresh_proxy_lists.commit_day([{'data_urls': [raw + 'main/http.txt']}],
                                                       read=lambda url: '<html>Too many requests</html>'))
        rows = [{'repo': 'Alice/List', 'last_changed': '2026-12-26'}, {'repo': 'bob/other', 'last_changed': '2026-12-26'}]
        sources = [('alice/list', [{'data_urls': [raw + 'main/http.txt']}])]
        late = iter((0.0, 1.0, 1e9))
        fresh_proxy_lists.date_rows(rows, sources, clock=lambda: next(late), read=read)
        self.assertEqual([row['last_changed'] for row in rows], ['2026-11-02', '2026-12-26'])


if __name__ == '__main__':
    unittest.main()
