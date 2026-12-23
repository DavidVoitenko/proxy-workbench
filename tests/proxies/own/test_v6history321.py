"""Read saved IPv6 profile history through the CLI without any network calls."""
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import (
    desk as personal, history as personal_history, history_family as personal_history_family,
    profiles as personal_profiles,
)
from tests.proxies.own import test_ipv6gateway208 as vault


class ProfileIdentity(unittest.TestCase):
    def test_short_code_collision_requires_full_id(self):
        entries = [dict(id='12345678' + n * 16, spec=vault.SPEC) for n in ('0', '1')]
        with self.assertRaisesRegex(personal.PersonalError, 'ambiguous_profile'):
            personal_history_family._ipv6_profile(entries, '12345678')
        full = entries[1]['id']
        self.assertEqual(personal_history_family._ipv6_profile(entries, full), full)

    def test_no_fallback_to_unpinned_or_mapped_destination(self):
        for url in (vault.URL, 'https://[::ffff:8.8.8.8]/health'):
            with self.assertRaisesRegex(personal.PersonalError, 'invalid_target'):
                personal_history_family._ipv6_profile([dict(id='1' * 24, spec=dict(target=url))], '1' * 8)


@unittest.skipUnless(file_vault.supported(), 'Encrypted file support required')
class SavedHistory(unittest.TestCase):
    command = vault.IPv6Selection.command
    observe = vault.IPv6Selection.observe

    def setUp(self):
        vault.IPv6Selection.setUp(self)
        url = vault.URL + '/health'
        spec = dict(target=url, ipv6_pin=dict(address=vault.PIN, confirm_owned=dict(target=url, address=vault.PIN)))
        self.desk.handle('profile-save', dict(spec, name='test health', storage='file'))
        self.site, config, _ = personal_profiles.validate(spec)
        self.page = config['targets'][0]
        self.echo = personal_history.profile_id(self.rule)
        self.args = ['ipv6-pair', 'history', '--data', str(self.data), '--passphrase-stdin',
                     '--site-profile', self.site[:8], '--echo-profile', self.echo]

    def test_independent_sides_latest_only_and_no_credentials(self):
        self.observe(0, 40, family=None, rule=self.page)
        self.observe(0, 30)
        self.observe(1, 50)
        self.observe(1, 10, family=4)
        self.observe(1, 30, rule=self.page)  # Its exit must never replace the echo.
        self.observe(2, 60, rule=self.page)
        self.observe(2, 30, status='blocked', rule=self.page)
        self.observe(2, 20)
        self.desk._save_file()
        sealed = (self.data / file_vault.FILENAME).read_bytes()
        report = self.command()
        self.assertFalse(report['same_profile'])
        self.assertEqual(report['counts'], dict(all=3, both=1, exit=2, site=2, ipv4=1, missing=0,
                                                apart=0, **{'exit-unknown': 0, 'site-unknown': 0}))
        self.assertEqual(report['rows'][2]['site']['result'], 'site_failure')
        self.assertIsNone(report['rows'][2]['site']['target_family'])
        for mode, expected in [('site', [1, 2]), ('exit', [1, 3]), ('both', [1]), ('ipv4', [2])]:
            result = self.command('--require', mode)
            self.assertEqual([r['file_row'] for r in result['rows']], expected)
            self.assertEqual(result['counts'], report['counts'])
        self.assertEqual((self.data / file_vault.FILENAME).read_bytes(), sealed)
        self.assertNotIn('token', str(report))
        self.assertNotIn(self.echo, str(report))

    def test_boundaries_stale_missing_and_unknown(self):
        day = personal_history.DAY
        self.observe(0, day)
        self.observe(0, day - 3600, family=None, rule=self.page)
        self.observe(1, day + 1)
        self.observe(1, day, family=None, rule=self.page)
        self.observe(2, personal_history.WEEK + 1)
        self.observe(2, -1, rule=self.page)
        report = self.command()
        a, b, c = report['rows']
        self.assertEqual((a['gap_s'], report['counts']['both']), (3600, 1))
        self.assertEqual(b['echo']['result'], 'stale')
        self.assertFalse(b['echo']['fresh'])
        self.assertIsNone(b['echo']['exit_family'])
        self.assertEqual(c['site']['result'], 'missing')
        self.assertIsNone(c['site']['fresh'])
        self.assertIsNone(c['echo']['checked_at'])
        self.assertEqual(self.command('--require', 'missing')['rows'], [c])
        self.assertEqual(self.command('--require', 'exit-unknown')['rows'], [b, c])
        self.assertEqual(self.command('--window', '7d')['counts']['both'], 2)
        self.observe(1, day - 3600, family=None, rule=self.page)
        apart, = self.command('--window', '7d', '--require', 'apart')['rows']
        self.assertEqual(apart['gap_s'], 3601)
        self.assertNotIn('both', apart['matches'])

    def test_single_profile_inconclusive_missing_echo_and_split_history(self):
        self.args = self.args[:-2]
        self.observe(0, 60, rule=self.page)
        self.observe(0, 10, family=None, rule=self.page)
        self.observe(1, 60, rule=self.page)
        self.observe(1, 10, status='timeout', rule=self.page)
        self.observe(2, 10, rule=self.page)
        self.conn.execute('UPDATE personal_history SET trimmed_at=? WHERE id=?', (self.now - 10, self.items[2]['id']))
        report = self.command('--require', 'both', code=3)
        self.assertTrue(report['same_profile'])
        self.assertEqual(report['rows'], [])
        self.assertEqual(report['counts']['site'], 1)
        self.assertEqual(report['counts']['exit-unknown'], 3)
        b, c = self.command('--require', 'site-unknown')['rows']
        self.assertEqual((b['site']['result'], c['site']['result']), ('inconclusive', 'ambiguous'))
        self.assertTrue(c['truncated'])
        self.observe(0, 1, rule=self.page)
        row, = self.command('--require', 'both')['rows']
        self.assertEqual((row['file_row'], row['gap_s']), (1, 0))

    def test_exact_profile_and_current_access_revision(self):
        index = next(i for i, item in enumerate(self.items) if item['auth'])
        self.observe(index, 20, rule=self.page)
        self.observe(index, 10)
        self.observe((index + 1) % len(self.items), 10, rule=vault.URL)
        self.desk.handle('rotate', dict(ids=[self.items[index]['id']], password='differentPassword'))
        self.assertEqual(self.command()['counts']['missing'], 3)
        for option in (['--site-profile', 'a'], ['--require', 'any'], ['--output', str(self.output)]):
            self.assertEqual(self.command(*option, code=2)['error'], 'invalid_arguments')
        self.assertEqual(self.command('--site-profile', '0' * 24, code=2)['error'], 'profile_not_found')
        with patch.object(file_vault.FileVault, 'require_current', side_effect=file_vault.VaultError('vault_changed')):
            self.assertEqual(self.command(code=2)['error'], 'vault_changed')
