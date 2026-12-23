"""Recheck only private MTProto responders. Synthetic lists and loopback only."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import shutil
import stat
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.integrations.telegram import probe as telegram_probe
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.integrations.telegram import test_telegram225 as fixture
from tests.support import web_support
from tests.integrations.telegram.test_telegram_profile139 import Page


RECHECK = ('--check-mtproto', '--recheck-passed', '--confirm', '--confirm-network')


class Recheck(unittest.TestCase):
    setUp = fixture.MTProxy.setUp
    save = fixture.MTProxy.save
    prepare = fixture.MTProxy.prepare
    tokens = fixture.MTProxy.tokens
    cli = fixture.MTProxy.cli

    def command(self, *args, code=0, links=False):
        out, err = io.StringIO(), io.StringIO()
        source = '--mtproto-links' if links else '--mtproto'
        with redirect_stdout(out), redirect_stderr(err):
            actual = __main__.main(['telegram-profile', source, str(self.source), *args])
        self.assertEqual(actual, code, err.getvalue())
        for marker in ('PRIVATE', 'owned.invalid', 'tg://', 'https://', str(self.home),
                       *(s.secret.hex() for s in self.servers), *(a for a in args if a.startswith('mt-'))):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        self.assertEqual(out.getvalue() if code == 2 else err.getvalue(), '')
        return json.loads(err.getvalue() if code == 2 else out.getvalue())

    def export(self, tokens, **kwargs):
        return self.command(*RECHECK, '--select', *tokens, '--output', str(self.target),
                            '--confirm-credentials', **kwargs)

    def test_links_two_distinct_replies_and_partial_export(self):
        self.prepare('ok', 'ok', 'stale', 'ok', 'ok')
        links = [f'tg://proxy?server=owned.invalid&port={s.server_address[1]}&secret={s.secret.hex()}'
                 for s in self.servers]
        self.source.write_text('\n'.join(links).replace('tg://', 'https://t.me/'), encoding='ascii')
        raw = self.source.read_bytes()
        tokens = [r['token'] for r in self.command(links=True)['rows']]
        original = telegram_probe.check

        async def change_after_first(entries, current):
            results = await original(entries, current)
            self.servers[3].mode = 'drop'
            return results

        with patch.object(telegram_probe, 'check', change_after_first):
            report = self.export(tokens[:-1], links=True, code=1)
        self.assertEqual(self.source.read_bytes(), raw)
        self.assertEqual([len(s.calls) for s in self.servers], [2, 2, 1, 2, 0])
        self.assertEqual(len({nonce for s in self.servers for nonce in s.calls}), 7)
        self.assertEqual(self.resolve.await_count, 7)
        self.assertEqual([report[k] for k in ('checked', 'rechecked', 'passed', 'count')], [4, 3, 2, 2])
        self.assertTrue(report['written'])
        self.assertFalse(report['telegram_tested'])
        rows = report['rows']
        self.assertEqual([r['result'] for r in rows], ['response_received'] * 2 + ['invalid_reply', 'incomplete'])
        self.assertNotIn('first_check', rows[2])
        self.assertTrue(rows[3]['first_check']['tcp_connected'])
        self.assertNotIn('worst_latency_ms', rows[3])
        html = self.target.read_text(encoding='utf-8')
        for row in rows[:2]:
            self.assertEqual(row['worst_latency_ms'], max(row['latency_ms'], row['first_check']['latency_ms']))
            self.assertIn(f'Source row {row["file_row"]} · Worst latency {row["worst_latency_ms"]} ms', html)
        self.assertEqual(Page(self.target).links, [links[row['file_row'] - 1] for row in rows[:2]])
        for s in self.servers[2:]:
            self.assertNotIn(s.secret.hex(), html)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)

    @unittest.skipUnless(shutil.which('node'), 'requires Node for the bundled QR encoder')
    def test_rank_slower_of_two_then_input_row_and_decode_qrs(self):
        tokens = self.prepare('ok', 'ok', 'ok')
        original = telegram_probe.check
        delays = iter(([100, 10, 30], [1, 30, 20]))

        async def measured(entries, current):
            times = next(delays)
            return [(item, result, times[item.number - 1], meta)
                    for item, result, _, meta in await original(entries, current)]

        with patch.object(telegram_probe, 'check', measured):
            report = self.export(tokens[::-1])
        self.assertEqual([row['file_row'] for row in report['rows']], [2, 3, 1])
        self.assertEqual([row['worst_latency_ms'] for row in report['rows']], [30, 30, 100])
        page = Page(self.target)
        for link, index in zip(page.links, (1, 2, 0), strict=True):
            self.assertIn(self.servers[index].secret.hex(), link)
        script = 'const links = ' + json.dumps(page.links) + ';' + """
          const sections = links.map(href => ({
            qr: {}, querySelector(tag) { return tag === 'a' ? {getAttribute: () => href} : this.qr; }
          }));
          const document = {querySelectorAll: () => sections};
        """ + page.script + "\nprocess.stdout.write(JSON.stringify(sections.map(s => s.qr.innerHTML)));"
        self.assertEqual([web_support.decode_qr(svg) for svg in json.loads(web_support.node_ok(script))], page.links)

    def test_rate_limit_blocks_further_work_in_either_round(self):
        tokens = self.prepare('ok', 'ok', 'ok')
        for successes, rechecked in ((1, 0), (3, 1)):
            replies = ['response_received'] * successes + ['rate_limited']
            with patch.object(telegram_probe, '_exchange', side_effect=replies) as exchange:
                report = self.export(tokens, code=1)
            self.assertEqual(exchange.await_count, successes + 1)
            self.assertEqual(report['rechecked'], rechecked)
            self.assertEqual(report['passed'], 0)
            self.assertFalse(report['written'])
            self.assertCountEqual([r['result'] for r in report['rows']], ['not_started'] * 2 + ['rate_limited'])
            self.assertFalse(self.target.exists())

    def test_no_second_request_for_refused_or_failed_endpoints(self):
        tokens = self.prepare('ok', 'ok')
        with patch.object(telegram_probe, '_exchange', side_effect=['refused', 'timeout']) as exchange:
            report = self.command(*RECHECK, '--select', *tokens, code=1)
        self.assertEqual(exchange.await_count, 2)
        self.assertEqual((report['passed'], report['rechecked']), (0, 0))
        self.assertFalse(self.target.exists())

    def test_file_edit_between_rounds_or_before_publish_invalidates_all(self):
        self.prepare('ok', 'ok')
        original = telegram_probe.check
        write = workspace_transfer._write_exclusive

        def edit():
            self.source.write_bytes(self.source.read_bytes() + b' ')

        async def change_after_first(entries, current):
            results = await original(entries, current)
            edit()
            return results

        def change_at_publish(*args):
            write(*args)
            edit()

        with patch.object(telegram_probe, 'check', change_after_first):
            self.assertEqual(self.export(self.tokens()[:1], code=2), {'error': 'source_changed'})
        self.assertEqual(self.resolve.await_count, 1)
        with patch.object(workspace_transfer, '_write_exclusive', change_at_publish):
            self.assertEqual(self.export(self.tokens()[:1], code=2), {'error': 'source_changed'})
        self.assertEqual(self.resolve.await_count, 3)
        self.assertEqual(list(self.home.iterdir()), [self.source])

    def test_consent_and_mode_checks_precede_network(self):
        tokens = self.prepare('ok')
        self.cli('--recheck-passed', error='invalid_arguments', child=True)
        args = [*RECHECK, '--select', *tokens, '--output', str(self.target), '--confirm-credentials']
        for flag in ('--confirm', '--confirm-network', '--confirm-credentials'):
            self.cli(*(a for a in args if a != flag), error='confirmation_required')
        self.target.write_text('existing', encoding='ascii')
        self.cli(*args, error='output_exists')
        self.resolve.assert_not_awaited()
        report = self.command(*RECHECK, '--select', *tokens)
        self.assertEqual((report['passed'], report['rechecked'], report['written']), (1, 1, False))
        self.assertEqual(self.target.read_text(encoding='ascii'), 'existing')
