"""Offline domain blocklist import, matching, exceptions and policy compilation. Synthetic names only."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import domain_blocklist as dbl
from proxy_workbench.base import route_policy
from proxy_workbench.vpn.policy import policy as vpn_policy
from tests.support.offline_guard import offline_network


HOSTS = """# synthetic hosts file
127.0.0.1 localhost
::1 ip6-localhost ip6-loopback
0.0.0.0\tads.example.test tracker.example.test  # inline comment
0.0.0.0 ads.example.test
192.0.2.10 redirect.example.test
0.0.0.0 printer.local
"""

ADBLOCK = """[Adblock Plus 2.0]
! Title: synthetic
||Metrics.Example.TEST.^
||deep.metrics.example.test^
||banner.example.test^$third-party
@@||ok.metrics.example.test^
example.test##.advert
/ad[0-9]+/
|https://pixel.example.test/p
||com^
"""

DOMAINS = """plain.example.test
*.cdn.example.test
pixel.cdn.example.test
пример.test
"""


class LineParserTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())

    def tearDown(self):
        self.guard.collect_children()
        self.assertEqual(self.guard, [])

    def test_supported_subset_and_explicit_refusals(self):
        for line, expected in (
            ('0.0.0.0\ta.example.test b.example.test # c',
             [('block', ('a.example.test',)), ('block', ('b.example.test',))]),
            (':: a.example.test', [('block', ('a.example.test',))]),
            ('127.0.0.1 localhost', [('boilerplate', None)]),
            ('192.0.2.5 a.example.test', [('unsupported', 'redirect')]),
            ('192.0.2.5', [('unsupported', 'ip_address')]),
            ('||A.Example.TEST.^', [('block', ('a.example.test', '*.a.example.test'))]),
            ('||a.example.test', [('unsupported', 'url_pattern')]),
            ('||a.example.test^|', [('unsupported', 'url_pattern')]),
            ('||*.example.test^', [('unsupported', 'url_pattern')]),
            ('||a.example.test^$important', [('unsupported', 'modifier')]),
            ('@@||a.example.test^', [('unsupported', 'list_exception_ignored')]),
            ('a.example.test##.ad', [('unsupported', 'cosmetic')]),
            ('##.banner', [('unsupported', 'cosmetic')]),
            ('#@#.banner', [('unsupported', 'cosmetic')]),
            ('## Section header', [('comment', None)]),
            ('! comment', [('comment', None)]),
            ('/ads[0-9]/', [('unsupported', 'regex')]),
            ('a.example.test', [('block', ('a.example.test',))]),
            ('*.a.example.test', [('block', ('*.a.example.test',))]),
            ('.a.example.test', [('unsupported', 'ambiguous_pattern')]),
            ('a*.example.test', [('unsupported', 'wildcard_pattern')]),
            ('https://a.example.test/', [('unsupported', 'url_pattern')]),
            ('test', [('unsupported', 'single_label')]),
            ('||test^', [('unsupported', 'single_label')]),
            ('*.test', [('unsupported', 'single_label')]),
            ('nas.home.arpa', [('unsupported', 'local_name')]),
            ('a.example.123', [('unsupported', 'invalid_name')]),
            ('a..example.test', [('unsupported', 'invalid_name')]),
            ('a_b.example.test', [('unsupported', 'invalid_name')]),
            ('пример.test', [('unsupported', 'non_ascii_name')]),
            ('xn--e1afmkfd.test', [('block', ('xn--e1afmkfd.test',))]),
            ('a.example.test\x1b', [('unsupported', 'control_characters')]),
            ('a' * 5000, [('unsupported', 'line_too_long')]),
        ):
            with self.subTest(line=line[:40]):
                self.assertEqual(dbl.parse_line(line), expected)

    def test_explicit_format_and_plain_mode(self):
        self.assertEqual(dbl.parse_line('a.example.test', plain='subdomains'),
                         [('block', ('a.example.test', '*.a.example.test'))])
        self.assertEqual(dbl.parse_line('||a.example.test^', 'domains'), [('unsupported', 'wrong_format')])
        self.assertEqual(dbl.parse_line('0.0.0.0 a.example.test', 'domains'), [('unsupported', 'wrong_format')])
        self.assertEqual(dbl.parse_line('a.example.test', 'hosts'), [('unsupported', 'malformed')])
        self.assertEqual(dbl.parse_line('a.example.test', 'adblock'), [('unsupported', 'url_pattern')])
        self.assertEqual(dbl.parse_line('##.x', 'hosts'), [('comment', None)])
        with self.assertRaisesRegex(dbl.BlocklistError, 'invalid_arguments'):
            dbl.parse_text('', fmt='pac')


class LoadTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def tearDown(self):
        self.guard.collect_children()
        self.assertEqual(self.guard, [])

    def write(self, name, text, encoding='utf-8'):
        path = self.home / name
        path.write_bytes(text.encode(encoding) if isinstance(text, str) else text)
        return path

    def test_coverage_report_normalisation_duplicates_and_redundancy(self):
        sources = [self.write('hosts', HOSTS), self.write('list.txt', ADBLOCK), self.write('domains.txt', DOMAINS)]
        blocklist, report = dbl.load(sources)
        self.assertEqual(blocklist.patterns(), [
            'ads.example.test', 'metrics.example.test', 'plain.example.test', 'tracker.example.test',
            '*.cdn.example.test', '*.metrics.example.test'])
        hosts, adblock, domains = report['sources']
        self.assertEqual((hosts['source'], hosts['name'], hosts['lines']), (1, 'hosts', 7))
        self.assertEqual((hosts['comments'], hosts['boilerplate'], hosts['accepted']), (1, 3, 3))
        self.assertEqual(hosts['unsupported'], {'redirect': {'count': 1, 'lines': [6]},
                                                'local_name': {'count': 1, 'lines': [7]}})
        self.assertEqual(adblock['accepted'], 2)
        self.assertEqual(set(adblock['unsupported']), {'modifier', 'list_exception_ignored', 'cosmetic', 'regex',
                                                       'url_pattern', 'single_label'})
        self.assertEqual(domains['unsupported'], {'non_ascii_name': {'count': 1, 'lines': [4]}})
        # ads twice, and deep.metrics plus pixel.cdn under broader subdomain patterns.
        self.assertEqual(report['result'], dict(patterns=6, exact=4, subdomain_patterns=2, duplicates=1,
                                                redundant=3, excepted=0))
        self.assertEqual(report['coverage'], dict(supported_rules=8, unsupported_rules=9, ratio=0.4706))
        self.assertNotIn('192.0.2.10', json.dumps(report))
        self.assertNotIn(str(self.home), json.dumps(report))

    def test_exact_name_and_subdomains_are_distinct(self):
        blocklist = dbl.Blocklist(['exact.example.test', '*.wild.example.test', 'both.example.test',
                                   '*.both.example.test'])
        for target, blocked, rule in (
            ('exact.example.test', True, 'exact.example.test'),
            ('EXACT.example.test.', True, 'exact.example.test'),
            ('sub.exact.example.test', False, None),
            ('wild.example.test', False, None),
            ('a.wild.example.test', True, '*.wild.example.test'),
            ('a.b.wild.example.test', True, '*.wild.example.test'),
            ('notwild.example.test', False, None),
            ('wild.example.test.other', False, None),
            ('both.example.test', True, 'both.example.test'),
            ('https://x.both.example.test:8443/path', True, '*.both.example.test'),
            ('192.0.2.1', False, None),
        ):
            with self.subTest(target=target):
                result = blocklist.match(target)
                self.assertEqual((result['blocked'], result['rule']), (blocked, rule))
        self.assertEqual(blocklist.match('[2001:db8::1]:443')['reason'], 'ip_literal')
        for bad in ('https://user:pw@a.example.test/', 'a.example.test?q=1', 'ftp://a.example.test', ''):
            with self.subTest(bad=bad), self.assertRaisesRegex(dbl.BlocklistError, 'invalid_target'):
                blocklist.match(bad)
            self.assertFalse(blocklist.blocks(bad))

    def test_only_user_exceptions_apply(self):
        source = self.write('list.txt', '||ads.example.test^\n@@||ok.ads.example.test^\n'
                                        'single.example.test\n||gone.example.test^\n')
        blocklist, report = dbl.load([source])
        self.assertTrue(blocklist.blocks('ok.ads.example.test'))  # @@ from the list is not applied
        mine = self.write('mine.txt', 'ok.ads.example.test\n||gone.example.test^\nnever.example.test\n')
        blocklist, report = dbl.load([source], exceptions=[mine], except_names=['single.example.test'])
        self.assertEqual(blocklist.patterns(), ['ads.example.test', '*.ads.example.test'])
        self.assertEqual(blocklist.exceptions(), ['ok.ads.example.test'])
        result = blocklist.match('ok.ads.example.test')
        self.assertEqual((result['blocked'], result['reason'], result['exception']),
                         (False, 'user_exception', 'ok.ads.example.test'))
        self.assertTrue(blocklist.blocks('x.ok.ads.example.test'))
        self.assertFalse(blocklist.blocks('gone.example.test'))
        self.assertFalse(blocklist.blocks('single.example.test'))
        exceptions = report['exceptions']
        self.assertEqual((exceptions['patterns'], exceptions['removed_blocks'],
                          exceptions['kept_inside_subdomain_blocks'], exceptions['unused']), (5, 3, 1, 1))
        for bad in ('##.x', '@@||a.example.test^', 'localhost.test$x', 'test'):
            with self.subTest(bad=bad), self.assertRaisesRegex(dbl.BlocklistError, 'invalid_exception'):
                dbl.load([source], except_names=[bad])

    def test_untrusted_files_are_refused_in_full(self):
        good = self.write('good.txt', '﻿a.example.test\r\nb.example.test\r\n')
        self.assertEqual(dbl.load([good])[0].patterns(), ['a.example.test', 'b.example.test'])
        link = self.home / 'link.txt'
        os.symlink(good, link)
        cases = [
            ([link], 'invalid_file'), ([self.home], 'invalid_file'),
            ([self.home / 'missing.txt'], 'file_error'),
            ([self.write('bin', b'a.example.test\n\x00\x01')], 'binary_file'),
            ([self.write('latin', b'caf\xe9.example.test\n')], 'invalid_encoding'),
            ([], 'invalid_sources'), ([good] * (dbl.MAX_SOURCES + 1), 'invalid_sources'),
        ]
        for sources, code in cases:
            with self.subTest(code=code), self.assertRaisesRegex(dbl.BlocklistError, code):
                dbl.load(sources)
        with patch.object(dbl, 'MAX_SOURCE_BYTES', 10), self.assertRaisesRegex(dbl.BlocklistError, 'file_too_large'):
            dbl.load([good])
        with patch.object(dbl, 'MAX_ENTRIES', 1), self.assertRaisesRegex(dbl.BlocklistError, 'too_many_entries'):
            dbl.load([good])


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())

    def tearDown(self):
        self.guard.collect_children()
        self.assertEqual(self.guard, [])

    def test_round_trip_and_canonical_form_only(self):
        blocklist = dbl.Blocklist(['b.example.test', '*.a.example.test', 'x.a.example.test'],
                                  ['ok.a.example.test'])
        document = blocklist.document()
        self.assertEqual(document, dict(schema=1, kind=dbl.KIND, block=['b.example.test', '*.a.example.test'],
                                        exceptions=['ok.a.example.test']))
        again = dbl.Blocklist.from_document(json.dumps(document))
        self.assertEqual(again.document(), document)
        for bad in (
            dict(document, extra=True), dict(document, schema=2), dict(document, kind='other'),
            dict(document, block=['*.a.example.test', 'b.example.test']),
            dict(document, block=['b.example.test', 'b.example.test', '*.a.example.test']),
            dict(document, block=['B.example.test', '*.a.example.test']),
            dict(document, block=['b.example.test', 'x.a.example.test', '*.a.example.test']),
            dict(document, block=['||b.example.test^']), dict(document, block=['192.0.2.1']),
            dict(document, block=['localhost.test.local']), dict(document, block=[1]),
            '{"schema":1,"schema":1,"kind":"x","block":[],"exceptions":[]}', '[]', 'not json',
        ):
            with self.subTest(bad=str(bad)[:60]), self.assertRaisesRegex(dbl.BlocklistError, 'invalid_blocklist'):
                dbl.Blocklist.from_document(bad)


ROUTE = dict(schema=1, rules=[
    dict(match='private.example.test', action='block'),
    dict(match='*.example.test', action='allow'),
    dict(match='example.test', action='allow'),
    dict(match='api.other.test', action='allow'),
    dict(match='192.0.2.0/24', action='allow'),
])


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())

    def tearDown(self):
        self.guard.collect_children()
        self.assertEqual(self.guard, [])

    def test_route_policy_keeps_base_decisions_except_listed_names(self):
        blocklist = dbl.Blocklist([
            'ads.example.test', '*.ads.example.test', 'private.example.test', 'unrelated.test',
            '*.elsewhere.test', 'api.other.test', 'example.test',
        ])
        document, report = dbl.merge_policy(blocklist, json.dumps(ROUTE))
        self.assertEqual(document['rules'][:4], [
            dict(match='ads.example.test', action='block'),
            dict(match='api.other.test', action='block'),
            dict(match='example.test', action='block'),
            dict(match='*.ads.example.test', action='block'),
        ])
        self.assertEqual(report, dict(policy='route_policy', emitted_blocks=4, already_blocked_by_default=2,
                                      already_blocked_by_base=1, base_blocks_subsumed=0,
                                      allow_rules_fully_blocked=2, rule_count=7))
        self.assertNotIn(dict(match='api.other.test', action='allow'), document['rules'])
        base, merged = route_policy.Policy(ROUTE), route_policy.Policy(document)
        for target in ('ads.example.test', 'x.ads.example.test', 'news.example.test', 'example.test',
                       'private.example.test', 'api.other.test', 'unrelated.test', 'a.elsewhere.test',
                       'notads.example.test', '192.0.2.7', 'other.test'):
            with self.subTest(target=target):
                expected = 'block' if blocklist.blocks(target) else route_policy.dry_run(base, target)['action']
                self.assertEqual(route_policy.dry_run(merged, target)['action'], expected)

    def test_vpn_policy_document_stays_valid_and_never_gains_an_allow(self):
        base = dict(schema=1, app='ci-build', exit_ids=['a' * 64], rules=[
            dict(match='private.example.test', action='block'),
            dict(match='old.tracker.example.test', action='block'),
            dict(match='*.example.test', action='allow'),
            dict(match='api.vendor.test', action='allow'),
            dict(match='93.184.216.0/24', action='allow'),
        ])
        blocklist = dbl.Blocklist(['*.tracker.example.test', 'tracker.example.test', 'api.vendor.test',
                                   'private.example.test'])
        document, report = dbl.merge_policy(blocklist, base)
        vpn_policy.Policy(document)
        self.assertEqual((document['app'], document['exit_ids']), ('ci-build', ['a' * 64]))
        self.assertEqual(report['policy'], 'vpn_policy')
        self.assertEqual((report['base_blocks_subsumed'], report['allow_rules_fully_blocked'],
                          report['already_blocked_by_base']), (1, 1, 1))
        allows = [r['match'] for r in document['rules'] if r['action'] == 'allow']
        self.assertEqual(allows, ['*.example.test', '93.184.216.0/24'])

    def test_refusals_are_explicit(self):
        blocklist = dbl.Blocklist(['*.ads.example.test'], ['ok.ads.example.test'])
        with self.assertRaisesRegex(dbl.BlocklistError, 'exception_inside_subdomain_block'):
            dbl.merge_policy(blocklist, ROUTE)
        # The same exception is irrelevant when the base never allows that name.
        narrow = dict(schema=1, rules=[dict(match='x.ads.example.test', action='allow')])
        self.assertEqual(dbl.merge_policy(blocklist, narrow)[1]['emitted_blocks'], 1)
        many = dbl.Blocklist([f'n{i}.example.test' for i in range(route_policy.MAX_RULES)])
        with self.assertRaises(dbl.BlocklistError) as caught:
            dbl.merge_policy(many, ROUTE)
        self.assertEqual((caught.exception.code, caught.exception.details['limit']),
                         ('too_many_rules', route_policy.MAX_RULES))
        for bad in ('{', dict(ROUTE, extra=1), dict(schema=1, app='x', exit_ids=['bad'], rules=[]), []):
            with self.subTest(bad=str(bad)[:40]), self.assertRaisesRegex(dbl.BlocklistError, 'invalid_base'):
                dbl.merge_policy(dbl.Blocklist(['a.example.test']), bad)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def tearDown(self):
        self.guard.collect_children()
        self.assertEqual(self.guard, [])

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = dbl.main([str(a) for a in argv])
        return status, out.getvalue(), err.getvalue()

    def test_inspect_compile_check_and_policy(self):
        source = self.home / 'list.txt'
        source.write_text('||ads.example.test^\n0.0.0.0 track.example.test\n@@||x.example.test^\n')
        status, out, _ = self.run_cli('inspect', source)
        self.assertEqual((status, json.loads(out)['coverage']['unsupported_rules']), (0, 1))
        compiled = self.home / 'blocklist.json'
        status, _, err = self.run_cli('compile', source, '--output', compiled, '--strict')
        self.assertEqual((status, json.loads(err)['error']), (2, 'unsupported_rules'))
        self.assertFalse(compiled.exists())
        status, out, _ = self.run_cli('compile', source, '--output', compiled,
                                      '--except-name', 'ok.ads.example.test')
        self.assertEqual((status, json.loads(out)['written']), (0, True))
        status, _, err = self.run_cli('compile', source, '--output', compiled)
        self.assertEqual((status, json.loads(err)), (2, dict(error='output_exists')))
        status, out, _ = self.run_cli('check', 'https://a.ads.example.test/x', '--list', compiled)
        self.assertEqual((status, json.loads(out)['blocked']), (0, True))
        status, out, _ = self.run_cli('check', 'ok.ads.example.test', '--list', compiled)
        self.assertEqual(json.loads(out)['reason'], 'user_exception')
        base = self.home / 'rules.json'
        base.write_text(json.dumps(dict(schema=1, rules=[dict(match='track.example.test', action='allow'),
                                                         dict(match='other.test', action='allow')])))
        merged = self.home / 'merged.json'
        status, out, _ = self.run_cli('policy', '--list', compiled, '--base', base, '--output', merged)
        self.assertEqual((status, json.loads(out)['emitted_blocks']), (0, 1))
        policy = route_policy.Policy(merged.read_text())
        self.assertEqual(route_policy.dry_run(policy, 'track.example.test')['action'], 'block')
        self.assertEqual(route_policy.dry_run(policy, 'other.test')['action'], 'allow')
        for argv, code in ((('check', 'a.example.test', '--list', source), 'invalid_blocklist'),
                           (('inspect', self.home / 'missing'), 'file_error'),
                           (('inspect',), 'invalid_arguments'),
                           (('compile', source, '--output', self.home / 'o.json', '--format', 'pac'),
                            'invalid_arguments')):
            with self.subTest(argv=argv[0]):
                status, _, err = self.run_cli(*argv)
                self.assertEqual((status, json.loads(err)['error']), (2, code))


if __name__ == '__main__':
    unittest.main()
