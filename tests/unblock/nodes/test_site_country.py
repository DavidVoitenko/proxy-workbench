"""The country of one site is never a fallback for another site."""
from dataclasses import replace
import hashlib
import unittest

from proxy_workbench.unblock.nodes import profile, profile_singbox
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.unblock.connection.test_unblock_runtime import node


class Profiles(unittest.TestCase):
    def setUp(self):
        self.main, self.other = node('one'), node('two')

    def build(self, options):
        return profile.build([self.main, self.other], options, mixed_port=1234)

    def test_empty_is_the_original_document(self):
        # Captured from the three unmodified builds with these two fixture nodes.
        for mode, digest in (
                ('all', '61432424bc74afe8d8729bfb88a35eceffcc49b860e5b1425acb7b8876d634b1'),
                ('except', 'f46f7464ad90d93ac07890eb5e564f2698c7cef74e54186c79505526a2e572d7'),
                ('blocked', 'fb09b09503b0258081f415c853331576e925341d69044e779be56187a61d71d9')):
            options = profile.Options(mode=mode, domains=('abc.test',), direct_domains=('out.test',))
            before = profile.encode(self.build(options))
            self.assertEqual(hashlib.sha256(before).hexdigest(), digest)
            changed = replace(options, site_countries={'abc.test': 'DE'})
            self.assertNotEqual(profile.encode(self.build(changed)), before)
            self.assertEqual(profile.encode(self.build(replace(changed, site_countries={}))), before)

    def test_only_the_proved_exit_and_never_a_udp_fallthrough(self):
        opts = profile.Options(site_countries={'a.test': 'DE', 'b.a.test': 'PL', 'c.test': 'DE'},
                               country_exits=['DE>!' + self.other.key])
        doc = self.build(opts)
        self.assertTrue(doc['sniffer']['enable'])
        groups = {g['name']: g['proxies'] for g in doc['proxy-groups']}
        self.assertEqual(groups['From-DE'], ['two'])
        for group in ('Open', 'Auto'):
            self.assertNotIn('two', groups[group])
        rules = doc['rules']
        pos = rules.index('DOMAIN-SUFFIX,a.test,From-DE')
        self.assertEqual(rules[pos + 1], 'DOMAIN-SUFFIX,a.test,REJECT')
        self.assertLess(rules.index('DOMAIN-SUFFIX,b.a.test,REJECT'), pos)
        self.assertLess(rules.index('DOMAIN-SUFFIX,c.test,From-DE'), rules.index('MATCH,Open'))
        missing = profile.build([self.main], opts, mixed_port=1234)
        self.assertIn('DOMAIN-SUFFIX,a.test,REJECT', missing['rules'])
        self.assertFalse(any('From-' in line for line in missing['rules']))

    def test_validation_including_the_administrator_boundary(self):
        for bad in ([], {'a.test': 1}, {'a.test': 'x'}, {'a.test': 'DE,DIRECT'}, {'a.test': 'ſe'},
                    {'a.test,REJECT': 'DE'}, {'localhost': 'DE'}, {'a.local': 'DE'}, {'127.0.0.1': 'DE'},
                    {'a.test\n': 'DE'}, {'a' * 254: 'DE'}, {'a.test': 'DE', 'A.TEST': 'PL'},
                    {f'{i}.test': 'DE' for i in range(21)},
                    {f'{code}.test': code for code in ('DE', 'PL', 'BG', 'IT', 'AT')}):
            with self.subTest(bad=bad), self.assertRaises(UnblockError):
                profile.Options(site_countries=bad)
        for bad in (['DE>fake'], ['DE>' + self.main.key, 'PL>' + self.main.key]):
            with self.assertRaises(UnblockError):
                profile.Options(site_countries={'a.test': 'DE', 'b.test': 'PL'}, country_exits=bad)

    def test_list_exceptions_and_chain_take_priority(self):
        sites = {'a.test': 'DE', 'b.test': 'PL'}
        opts = profile.Options(mode='blocked', domains=['a.test'], site_countries=sites)
        rules = self.build(opts)['rules']
        self.assertLess(rules.index('DOMAIN-SUFFIX,a.test,REJECT'), rules.index('RULE-SET,tunnel-domains,Open'))
        self.assertFalse(any('b.test' in line for line in rules))
        opts = replace(opts, mode='except', direct_domains=['b.test'])
        self.assertFalse(any('b.test' in line for line in self.build(opts)['rules']))
        pair = [self.main.key, self.other.key]
        for stronger in (dict(chain=pair), dict(pairs=[':'.join(pair)]), dict(strategy='manual')):
            locked = replace(opts, **stronger)
            self.assertEqual(self.build(locked), self.build(replace(locked, site_countries={})))

    def test_public_plain_guard_and_group_name_collision(self):
        self.main = replace(self.main, name='From-DE')
        self.other = replace(self.other, source='public')
        opts = profile.Options(site_countries={'a.test': 'DE'}, country_exits=['DE>!' + self.other.key], allow_public=True)
        doc = self.build(opts)
        rules = doc['rules']
        target = next(g['name'] for g in doc['proxy-groups'] if g['proxies'] == ['two'])
        self.assertNotEqual(target, 'From-DE')
        self.assertLess(next(i for i, line in enumerate(rules) if 'DST-PORT' in line and 'a.test' in line),
                        rules.index('DOMAIN-SUFFIX,a.test,' + target))
        with self.assertRaises(UnblockError):
            self.build(replace(opts, allow_public=False))

    def test_export_rejects_a_missing_or_unsupported_exit(self):
        opts = profile.Options(site_countries={'a.test': 'DE', 'b.test': 'PL'}, country_exits=['DE>!' + self.other.key])
        config = profile_singbox.build([self.main, self.other], opts).config
        self.assertIn({'domain_suffix': ['a.test'], 'outbound': 'From-DE'}, config['route']['rules'])
        self.assertIn({'domain_suffix': ['b.test'], 'action': 'reject'}, config['route']['rules'])
        self.assertNotIn('two', config['outbounds'][0]['outbounds'])
        missing = profile_singbox.build([self.main], opts).config
        self.assertIn({'domain_suffix': ['a.test'], 'action': 'reject'}, missing['route']['rules'])

    def test_singbox_empty_is_unchanged(self):
        base = profile_singbox.build([self.main, self.other], profile.Options()).config
        empty = profile_singbox.build([self.main, self.other], profile.Options(site_countries={})).config
        self.assertEqual(base, empty)

    def test_inactive_extra_exit_is_dropped_from_proxies(self):
        opts = profile.Options(mode='blocked', domains=('a.test',),
                               site_countries={'a.test': 'DE', 'b.test': 'PL'},
                               country_exits=['PL>!' + self.other.key])
        doc = self.build(opts)
        names = [proxy['name'] for proxy in doc['proxies']]
        self.assertEqual(names, ['one'])
        self.assertNotIn('two', names)

    def test_elevated_host_accepts_site_countries_and_rejects_bad(self):
        from proxy_workbench.unblock.connection import elevated_host
        msg = {
            'port': 12345,
            'listen': 12345,
            'password': 'secret',
            'options': dict(tun=True, platform=elevated_host.PLATFORM,
                            site_countries={'a.test': 'DE'},
                            country_exits=['DE>!' + self.other.key]),
            'nodes': [
                dict(name='one', options=self.main.options, source='personal'),
                dict(name='two', options=self.other.options, source='personal'),
            ],
        }
        config, opts = elevated_host.configuration(msg)
        self.assertEqual(opts.site_countries, {'a.test': 'DE'})
        self.assertIn('DOMAIN-SUFFIX,a.test,From-DE', config['rules'])
        bad = dict(msg, options=dict(msg['options'], site_countries={'localhost': 'DE'}))
        with self.assertRaises(UnblockError):
            elevated_host.configuration(bad)
