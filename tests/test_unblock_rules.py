"""Programs without the VPN and the list of ads: what is saved, when it counts and how it reaches a connection."""
import os
import time
from unittest.mock import patch

from proxy_workbench.unblock import profile, service_rules
from proxy_workbench.unblock.model import UnblockError
from tests.test_unblock_service import Case, link, until


LIST = b"""! Title: a list
||ads.example^
||tracker.example^
||chatgpt.com^
||news.example^
0.0.0.0 one.example
"""


class ProgramTests(Case):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(service_rules, 'told_apart', lambda: True))
        self.program = self.data / 'bank'
        self.program.touch()
        self.path = str(self.program)

    def given(self):
        return self.sessions[-1].options.direct_apps

    def rules(self):
        return self.ok('state')['saved']['rules']

    def test_a_program_is_saved_and_reaches_a_running_connection_without_a_new_search(self):
        self.connect('One', 'Two')
        self.assertEqual(self.given(), ())
        self.ok('save_options', direct_apps=[self.path, ' ' + self.path])
        until(lambda: self.given() == (self.path,))
        self.assertEqual((len(self.sessions), self.view()['phase']), (1, 'connected'))
        self.assertEqual(self.rules()['programs'], [dict(path=self.path, name='bank', found=True)])
        self.program.unlink()
        self.assertFalse(self.rules()['programs'][0]['found'])
        self.ok('save_options', direct_apps=[])
        until(lambda: self.given() == ())

    def test_hiding_the_address_and_two_servers_come_first(self):
        self.ok('add', text='\n'.join([link('One'), link('Two', 444)]))
        self.ok('save_options', direct_apps=[self.path], system_proxy=False, hide_address=True)
        self.assertEqual((service_rules.given(self.service), self.rules()['waits']), ({}, 'hide'))
        self.ok('start')
        self.phase('connected')
        self.assertEqual(self.given(), ())
        self.ok('save_options', hide_address=False)
        until(lambda: self.given() == (self.path,))
        self.assertIsNone(self.rules()['waits'])
        self.ok('save_options', chain=[self.ident('One'), self.ident('Two')])
        self.assertEqual((service_rules.given(self.service), self.rules()['waits']), ({}, 'chain'))
        until(lambda: self.given() == ())

    def test_a_system_that_hides_the_programs_is_not_promised_anything(self):
        self.ok('save_options', direct_apps=[self.path])
        with patch.object(service_rules, 'told_apart', lambda: False):
            self.assertEqual((service_rules.given(self.service), self.rules()['waits']), ({}, 'system'))

    def test_a_stronger_protection_comes_first(self):
        options = dict(self.service.options(), direct_apps=[self.path])
        self.assertEqual([service_rules.waits({**options, 'shield': level}) for level in ('one', 'two', 'tor')], [None, 'shield', 'shield'])

    def test_only_whole_paths_are_taken(self):
        for wrong in ('bank.exe', '', self.path + ',DIRECT', self.path + '\n'  + 'x', '../bank'):
            self.assertEqual(self.act('save_options', direct_apps=[wrong])['code'], 'invalid_app', wrong)
        self.assertEqual(self.act('save_options', direct_apps=[f'{self.path}{n}' for n in range(51)])['code'], 'too_many_entries')
        self.assertEqual(self.ok('state')['options']['direct_apps'], [])
        if os.name != 'nt':
            (self.data / 'link').symlink_to(self.program)
            self.ok('save_options', direct_apps=[str(self.data / 'link'), str(self.data / 'My.app') + '/'])
            self.assertEqual(self.ok('state')['options']['direct_apps'], [self.path, str(self.data / 'My.app')])


class AdTests(Case):
    def setUp(self):
        super().setUp()
        self.reply, self.asked = LIST, []
        self.service.fetch = lambda: self.fetch

    async def fetch(self, url):
        self.asked.append(url)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply

    def given(self):
        options = self.sessions[-1].options
        return set(options.refused_domains), set(options.needed_domains)

    def on(self):
        return self.ok('state')['options']['block_ads']

    def test_the_switch_loads_the_list_and_a_running_connection_gets_it(self):
        self.connect(domains=['b.example'], direct_domains=['d.example'])
        self.assertEqual((self.on(), self.given()), (False, (set(), set())))
        self.assertEqual(self.job('ads.block', enabled=True)['result'], dict(names=5))
        self.assertTrue(self.on())
        self.ok('save_options', must_open=['news.example'])
        until(lambda: 'news.example' in self.given()[1])
        refused, needed = self.given()
        self.assertEqual(refused, {'+.ads.example', '+.tracker.example', '+.chatgpt.com', '+.news.example', 'one.example'})
        self.assertLessEqual({'news.example', 'b.example', 'd.example', 'chatgpt.com', 'claude.ai', 'github.com', 'www.gstatic.com',
                              'adguardteam.github.io'}, needed)
        self.assertEqual((len(self.sessions), self.ok('state')['saved']['rules']['names']), (1, 5))
        self.job('ads.block', enabled=False)
        until(lambda: not self.given()[0])
        self.job('ads.block', enabled=True)             # The list is still fresh.
        self.assertEqual((len(self.asked), self.on()), (1, True))
        self.assertTrue(self.asked[0].startswith('https://adguardteam.github.io/'))

    def test_without_a_list_the_switch_stays_off(self):
        for reply in (UnblockError('source_timeout'), b'', b'<html>Sign in</html>', b'\xff\xfe\0', b'! nothing\n'):
            self.reply = reply
            self.assertEqual(self.job('ads.block', enabled=True)['state'], 'failed', reply)
            self.assertFalse(self.on())
            self.assertFalse(self.service.names.path.exists())

    def test_a_damaged_list_blocks_nothing_and_a_huge_one_is_refused(self):
        self.job('ads.block', enabled=True)
        for text in ('ads.example, DIRECT\n', '', 'ä.example\n', 'x' * 1000):
            self.service.names.path.write_text(text, 'utf-8')
            self.assertEqual((self.service.names.rows(), service_rules.given(self.service)), ((), {}), text[:20])
        self.assertEqual(self.job('ads.block', enabled=True)['result'], dict(names=5))      # It is loaded again.
        with patch.object(service_rules, '_LARGEST', 10):
            self.service.names.path.write_text('ads.example\nb.example\n')
            self.assertEqual(self.service.names.rows(), ())
        self.service.names.path.unlink()
        self.reply = LIST + b'||more.example^\n'
        with patch.object(profile, 'MAX_TARGETS', 5):
            self.assertEqual(self.job('ads.block', enabled=True)['state'], 'failed')

    def test_an_old_list_is_renewed_in_silence_and_kept_when_that_fails(self):
        self.job('ads.block', enabled=True)
        old = time.time() - service_rules.FRESH - 5
        os.utime(self.service.names.path, (old, old))
        self.reply = UnblockError('source_timeout')
        self.connect()
        until(lambda: len(self.asked) == 2)
        until(lambda: len(self.given()[0]) == 5)
        time.sleep(.2)
        self.assertEqual((len(self.asked), self.codes().count('ads')), (2, 0))      # Not again at once.
        self.reply, self.service.names.retry = b'||new.example^\n', 0.0
        until(lambda: self.given()[0] == {'+.new.example'})
        self.assertEqual((len(self.sessions), self.view()['phase']), (1, 'connected'))
        self.job('ads.block', enabled=False)

    def test_an_old_list_is_better_than_none_when_the_switch_is_pressed(self):
        self.job('ads.block', enabled=True)
        os.utime(self.service.names.path, (0, 0))
        self.reply = UnblockError('source_timeout')
        self.assertEqual(self.job('ads.block', enabled=True)['state'], 'done')


class CompileTests(Case):
    def test_patterns_of_the_core(self):
        self.assertEqual(service_rules.compiled(b'||a.example^\n0.0.0.0 b.example\n'), ('+.a.example', 'b.example'))
        self.assertEqual(service_rules.compiled(b'*.c.example\n'), ('.c.example',))
