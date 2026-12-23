"""Filter sealed site + echo results offline, including partial and uncertain rows."""
import time
import unittest
from unittest.mock import patch

from proxy_workbench.sites import ipv6_pair_checkpoint
from proxy_workbench.proxies.own import history_family as personal_history_family
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.proxies.own import test_family226 as saved, test_ipv6218 as site


class RequireEvidence(unittest.TestCase):
    setUp = saved.SiteExport.setUp
    args = saved.SiteExport.args
    cli = saved.SiteExport.cli
    private = saved.SiteExport.private
    export = saved.SiteExport.export

    def checkpoint(self, *cases):
        self.input.write_text(''.join(f'http://hidden-{i}:hidden-password@proxy.invalid:8041\n'
                                      for i in range(len(cases))))

        async def measure(checkpoint, rows, *_):
            # Exercise the CLI's real sealing and loading with no requests.
            checkpoint.started -= 1
            for row, (echo, target, *flags) in zip(rows, cases, strict=True):
                row['_path'] = 'fixture'
                row['_unverified'] = 'unverified' in flags
                if echo is not None:
                    status = 'passed' if isinstance(echo, int) else echo
                    peer = echo if isinstance(echo, int) else None
                    row['echo'] = personal_history_family.outcome(status, time.time(), peer)
                    if 'stale_peer' in flags:
                        row['echo']['exit_family'] = 6
                if target is not None:
                    stamp = checkpoint.started if 'reversed' in flags else time.time()
                    row['ipv6'] = personal_history_family.outcome(target, stamp)
            checkpoint.save()

        with patch.object(ipv6_pair_checkpoint._Checkpoint, 'measure', measure):
            self.cli(3, '--checkpoint')
        self.lookup.assert_not_called()

    def write(self, code, mode, *tokens):
        return self.export(code, '--require', mode, '--select', *tokens,
                           '--output', str(self.output), '--confirm-credentials')

    def test_modes_keep_actual_observations_and_scope_tokens(self):
        self.checkpoint((6, 'passed'), (4, 'passed'), (6, 'blocked'), ('passed', 'passed'), (6, None))
        sealed = self.path.read_bytes()
        both = self.export(0)
        self.assertEqual(both, self.export(0, '--require', 'both'))
        self.assertEqual(both['require'], 'both')
        common, = both['rows']
        self.assertEqual(common['line'], 1)
        by_exit = self.export(0, '--require', 'exit')['rows']
        self.assertEqual([r['line'] for r in by_exit], [1, 3, 5])
        self.assertEqual([r['warnings'] for r in by_exit], [[], ['site_failed'], ['site_incomplete']])
        for row in by_exit[1:]:
            self.assertEqual(row['exit_family'], 6)
            self.assertIsNone(row['target_family'])
            self.assertIsNone(row['checked_at'])
        by_site = self.export(0, '--require', 'site')['rows']
        self.assertEqual([r['line'] for r in by_site], [1, 2, 4])
        self.assertEqual([r['warnings'] for r in by_site], [[], ['exit_ipv4'], ['exit_unknown']])
        self.assertEqual([r['exit_family'] for r in by_site], [6, 4, None])
        self.assertTrue(all(r['target_family'] == 6 for r in by_site))
        self.assertEqual(len({r['token'] for r in (common, by_exit[0], by_site[0])}), 3)
        self.assertEqual(self.write(2, 'exit', by_site[0]['token'])['error'], 'selection_changed')
        self.assertEqual(saved.SiteExport.write(self, 2, by_exit[0]['token'])['error'], 'selection_changed')
        selected = ['--select', by_exit[2]['token'], '--output', str(self.output)]
        self.assertEqual(self.export(2, '--require', 'exit', *selected)['error'], 'confirmation_required')
        self.assertFalse(self.output.exists())
        final = self.write(0, 'exit', by_exit[2]['token'], by_exit[1]['token'])
        self.assertEqual((final['require'], final['exported']), ('exit', 2))
        self.assertEqual(self.output.read_text().splitlines(), self.input.read_text().splitlines()[4:1:-2])
        self.assertEqual(self.path.read_bytes(), sealed)

    def test_unconfirmed_interrupted_or_failed_sides_never_supply_evidence(self):
        self.checkpoint(('unconfirmed', 'passed', 'stale_peer'), (6, 'unconfirmed'), ('blocked', 'passed'),
                        (6, 'interrupted'), (None, None))
        both = self.export(3)
        self.assertEqual([r['reasons'] for r in both['excluded']],
                         [['echo_unconfirmed'], ['site_unconfirmed'], ['echo_failed'],
                          ['site_incomplete'], ['echo_incomplete', 'site_incomplete']])
        by_exit = self.export(0, '--require', 'exit')['rows']
        self.assertEqual([r['line'] for r in by_exit], [2, 4])
        self.assertEqual(by_exit[0]['warnings'], ['site_unconfirmed'])
        self.assertIsNone(by_exit[0]['checked_at'])
        by_site = self.export(0, '--require', 'site')['rows']
        self.assertEqual([r['line'] for r in by_site], [1, 3])
        self.assertEqual(by_site[0]['warnings'], ['echo_unconfirmed'])
        for row in by_site:
            self.assertIsNone(row['echo_at'])
            self.assertIsNone(row['exit_family'])
        self.write(0, 'site', by_site[0]['token'])
        self.assertEqual(self.output.read_text().splitlines(), self.input.read_text().splitlines()[:1])

    def test_network_time_policy_and_recheck_even_with_one_requirement(self):
        self.checkpoint((6, 'passed', 'unverified'), (6, 'passed', 'reversed'), (6, None))
        for mode in ('exit', 'site'):
            report = self.export(0 if mode == 'exit' else 3, '--require', mode)
            self.assertEqual([r['reasons'] for r in report['excluded'][:2]],
                             [['network_unverified'], ['inconsistent_times']])
        token = self.export(0, '--require', 'exit')['rows'][0]['token']
        original = workspace_transfer._write_exclusive

        def deny(*args):
            original(*args)
            (self.home / 'denylist.txt').write_text('http://proxy.invalid:8041')

        with patch.object(workspace_transfer, '_write_exclusive', deny):
            self.assertEqual(self.write(2, 'exit', token)['error'], 'selection_changed')
        self.assertFalse(self.output.exists())
        self.assertEqual(self.export(3, '--require', 'exit')['excluded'][-1]['reasons'], ['local_denied'])
        (self.home / 'denylist.txt').write_text(site.IP)
        self.assertEqual(self.export(2, '--require', 'exit')['error'], 'target_denied')

    def test_reject_unknown_ambiguous_and_vault_options(self):
        for flags in (('--require', 'any'), ('--require', 'exit', '--require', 'site'), ('--req', 'exit')):
            self.assertEqual(self.export(2, *flags)['error'], 'invalid_arguments')
        vault = ['ipv6-pair', 'export', '--data', str(self.home), '--target', site.SITE, '--ipv6', site.IP]
        self.assertEqual(self.cli(2, argv=vault + ['--require', 'both'])['error'], 'invalid_arguments')
