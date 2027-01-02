import asyncio
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qsl, quote, urlsplit

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.ways import desync_strategy, tor_bridges
from proxy_workbench.unblock.diagnosis import field_data, field_report
from proxy_workbench.unblock.service import jobs as service_jobs
from proxy_workbench.unblock.sharing import share
from proxy_workbench.unblock.nodes import store
from proxy_workbench.unblock.diagnosis.field_data import Cell, Summary, merge, suggest
from proxy_workbench.unblock.diagnosis.field_report import Attempt, Line, Report, audit, build, collect
from proxy_workbench.unblock.nodes.model import Node, UnblockError


NOW = datetime(2026, 12, 22, 13, 40, tzinfo=timezone.utc)
WEEK = '2026-W52'
SECRETS = ('45.76.10.20', 'secret-uuid', 'secret-key', 'hidden.example', 'My server')
VLESS = {'type': 'vless', 'server': '45.76.10.20', 'port': 443, 'uuid': 'secret-uuid', 'tls': True, 'udp': True}
REALITY = {**VLESS, 'servername': 'hidden.example', 'reality-opts': {'public-key': 'secret-key', 'short-id': '01'}}
TEXT = '''Proxy Workbench field report 1
country = ru
region = ru-volga
operator = ru-mts
network = mobile
week = 2026-W52
whitelist = on
reality_tcp = works, fast
hysteria2 = fails
'''


def node(options=REALITY, source='personal', **changes):
    return Node.build({**options, **changes}, 'My server', source)


def report(*lines, operator='ru-mts', region=None, network='mobile', week=WEEK, whitelist='off'):
    rows = {name: (result, *rest) for name, result, *rest in lines or [('reality_tcp', 'works', 'fast')]}
    return Report(operator[:2], region, operator, network, week, whitelist,
                  tuple(Line(name, *rows[name]) for name in field_report.METHODS if name in rows))


def cell(method='reality_tcp', works=5, unstable=0, fails=0, *, operator='ru-mts', region=None, network='mobile',
         whitelist='off', first=WEEK, last=WEEK, country='ru', latency='fast', last_works=None):
    return Cell(country, operator, region, network, whitelist, method, works, unstable, fails, latency, first, last,
                (last_works or last) if works else None)


class Case(unittest.TestCase):
    def fails(self, code, call, *args, **kwargs):
        with self.assertRaises(UnblockError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def folder(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        return Path(holder.name)


class Build(Case):
    def test_text_is_exact(self):
        made = build([Attempt('hysteria2', False), Attempt('reality_tcp', True, latency_ms=120)],
                     operator='ru-mts', region='ru-volga', network='mobile', whitelist=True, now=NOW)
        self.assertEqual(field_report.text_of(made, now=NOW), TEXT)
        self.assertEqual(field_report.parse(TEXT, now=NOW), made)

    def test_order_of_tests_is_not_recorded(self):
        rows = [Attempt(name, True) for name in field_report.METHODS]
        texts = {field_report.text_of(build(items, operator='ir-mci', network='home', now=NOW), now=NOW)
                 for items in (rows, rows[::-1])}
        self.assertEqual(len(texts), 1)

    def test_best_server_speaks_for_the_way(self):
        def line(*rows):
            return build(rows, operator='ru-t2', network='mobile', now=NOW).lines[0]

        dead, alive = Attempt('turn', 0, 3, target='a'), Attempt('turn', 3, 3, 500, 'b')
        self.assertEqual(line(dead, alive), Line('turn', 'works', 'medium'))
        self.assertEqual(line(dead), Line('turn', 'fails'))
        self.assertEqual(line(Attempt('turn', 1, 2, 2000, 'a'), dead), Line('turn', 'unstable', 'slow'))
        # Repeated tries of the same server add up; of one way without a server too.
        self.assertEqual(line(Attempt('turn', True, target='a'), Attempt('turn', False, target='a')).result, 'unstable')
        self.assertEqual(line(*[Attempt('turn', True)] * 4, Attempt('turn', False)).result, 'works')

    def test_speed_classes(self):
        for delay, name in ((0, 'fast'), (299.9, 'fast'), (300, 'medium'), (999, 'medium'), (1000, 'slow'),
                            (None, None)):
            made = build([Attempt('chain', True, latency_ms=delay)], operator='ru-t2', network='home', now=NOW)
            self.assertEqual(made.lines[0].latency, name)
        # The delay of a failed try is a timeout, not a speed.
        made = build([Attempt('chain', True, latency_ms=100, target='a'), Attempt('chain', False, latency_ms=9000,
                     target='b')], operator='ru-t2', network='home', now=NOW)
        self.assertEqual(made.lines[0].latency, 'fast')
        made = build([Attempt('chain', True, latency_ms=100), Attempt('chain', False, latency_ms=9000)],
                     operator='ru-t2', network='home', now=NOW)
        self.assertEqual(made.lines[0], Line('chain', 'unstable', 'fast'))

    def test_unmeasured_whitelist_is_unknown(self):
        states = [build([Attempt('turn', True)], operator='ru-t2', network='home', whitelist=value, now=NOW).whitelist
                  for value in (True, False, None)]
        self.assertEqual(states, ['on', 'off', 'unknown'])

    def test_only_the_week_in_utc_is_kept(self):
        moscow = timezone(timedelta(hours=3))
        self.assertEqual(field_report.week_of(datetime(2026, 12, 28, 2, 30, tzinfo=moscow)), '2026-W52')
        self.assertEqual(field_report.week_of(datetime(2026, 12, 28, 3, 30, tzinfo=moscow)), '2026-W53')
        self.assertEqual(field_report.week_of(datetime(2027, 1, 1, tzinfo=timezone.utc)), '2026-W53')

    def test_bad_input_is_refused(self):
        rows, good = [Attempt('turn', True)], dict(operator='ru-mts', network='mobile', now=NOW)
        for code, items, changes in (
                ('nothing_to_report', [], {}),
                ('invalid_operator', rows, {'operator': 'Home net of Ivan'}),
                ('invalid_operator', rows, {'operator': None}),
                ('invalid_region', rows, {'region': 'Kazan, Pushkina 1'}),
                ('invalid_region', rows, {'region': 'ir-1'}),
                ('invalid_network', rows, {'network': 'office'}),
                ('invalid_whitelist', rows, {'whitelist': 'off'}),
                ('invalid_method', [Attempt('vless://secret-uuid@45.76.10.20', True)], {}),
                ('invalid_attempt', [Attempt('turn', 2, 1)], {}),
                ('invalid_attempt', [Attempt('turn', 0, 0)], {})):
            with self.subTest(code=code, changes=changes):
                error = self.fails(code, build, items, **{**good, **changes})
                self.assertIsNone(error.detail)


class Collect(Case):
    def test_ways_of_nodes(self):
        ws = {**VLESS, 'network': 'ws', 'servername': 'hidden.example'}
        wireguard = {'type': 'wireguard', 'server': '45.76.10.20', 'port': 51820, 'private-key': 'secret-key',
                     'public-key': 'k', 'ip': '10.0.0.2'}
        amnezia = {**wireguard, 'amnezia-wg-option': {'jc': 4}}
        names = {'hidden.example': ['104.16.1.1'], 'own.example': ['45.76.10.20'],
                 'mixed.example': ['104.16.1.1', '45.76.10.20']}
        for expected, options in (
                (('reality_tcp', None), REALITY),
                ((None, 'not_in_list'), {**REALITY, 'network': 'xhttp'}),
                ((None, 'not_in_list'), {**VLESS, 'network': 'tcp'}),
                (('ws_cdn', None), {**ws, 'server': '104.16.1.1'}),
                (('ws_cdn', None), {**ws, 'server': 'hidden.example'}),
                ((None, 'not_in_list'), ws),
                ((None, 'not_in_list'), {**ws, 'server': 'own.example'}),
                ((None, 'not_in_list'), {**ws, 'server': 'mixed.example'}),
                ((None, 'cdn_unknown'), {**ws, 'server': 'nobody.example'}),
                (('hysteria2', None), {'type': 'hysteria2', 'server': 'own.example', 'port': 443, 'password': 'p'}),
                (('amneziawg', None), amnezia),
                ((None, 'not_in_list'), wireguard),
                ((None, 'not_in_list'), {**amnezia, 'server': 'engage.cloudflareclient.com'}),
                ((None, 'not_in_list'), {**amnezia, 'server': 'engage.cloudflareclient.com.'}),
                # These settings leave every packet of WireGuard as it was.
                ((None, 'not_in_list'), {**wireguard, 'amnezia-wg-option': {
                    'version': 2, 'jc': 0, 'jmin': 40, 'jmax': 70, 's1': 0, 's2': 0, 'h1': '1', 'h2': '2', 'h3': '3',
                    'h4': '4', 'rekey-timeout': '5'}}),
                (('amneziawg', None), {**wireguard, 'amnezia-wg-option': {'jc': 0, 'h1': '5-9'}}),
                ((None, 'not_in_list'), {**amnezia, 'server': '162.159.192.1'}),
                ((None, 'not_in_list'), {'type': 'ss', 'server': '45.76.10.20', 'port': 1, 'cipher': 'c',
                                         'password': 'p'})):
            with self.subTest(options=options):
                self.assertEqual(field_report.method_of(node(options), names), expected)

    def test_a_server_before_the_operator_proves_nothing(self):
        hysteria = {'type': 'hysteria2', 'server': 'own.example', 'port': 443, 'password': 'p'}
        amnezia = {'type': 'wireguard', 'server': 'x', 'port': 1, 'private-key': 'k', 'amnezia-wg-option': {'jc': 4}}
        # A relay through TURN or DNS leaves a node of the same kind on 127.0.0.1.
        for options in (REALITY, hysteria, amnezia, {**VLESS, 'network': 'ws'}):
            for server in ('127.0.0.1', 'localhost', '192.168.1.5', '100.100.1.1', '::1', '::ffff:127.0.0.1',
                           'nas.local', 'fake.example'):
                with self.subTest(kind=options['type'], server=server):
                    found = field_report.method_of(node({**options, 'server': server}),
                                                   {'fake.example': ['198.18.0.7']})
                    self.assertEqual(found, (None, 'local_server'))
        relay = controller.Result(node({**hysteria, 'server': '127.0.0.1'}), 70)
        self.assertEqual(collect([relay]).skipped, {'local_server': 1})
        self.assertEqual([item.method for item in collect([relay], method='turn').attempts], ['turn'])

    def test_only_blocking_counts_as_failure(self):
        def result(code, source='personal', **changes):
            return controller.Result(node(source=source, **changes), None if code else 90, code)

        rows = [result(code, port=number) for number, code in enumerate(
            ('refused', 'dns', 'auth', 'unknown', 'invalid', 'not_checked'), 1)]
        found = collect(rows)
        self.assertEqual((found.attempts, found.skipped), ((), {'server_problem': 5, 'not_checked': 1}))
        found = collect([result('timeout'), result('tls', port=1), result('timeout', 'public', port=2)])
        self.assertEqual([item.worked for item in found.attempts], [0, 0])
        self.assertEqual(found.skipped, {'public_node': 1})
        found = collect([result(None, 'public'), result('timeout', port=5)])
        made = build(found.attempts, operator='ru-mts', network='home', now=NOW)
        self.assertEqual(made.lines, (Line('reality_tcp', 'works', 'fast'),))

    def test_saved_checks(self):
        def entry(**changes):
            check = dict(ok=True, at=int(NOW.timestamp()), delay=400, code=None, success=1.0, network=None)
            return store.Entry(node(), True, True, (), 0, {**check, **changes})

        def line(row):
            return build(collect([row], now=NOW).attempts, operator='ru-mts', network='home', now=NOW).lines[0]

        self.assertEqual(line(entry()), Line('reality_tcp', 'works', 'medium'))
        self.assertEqual(line(entry(success=0.5)).result, 'unstable')
        # It worked nineteen times and is blocked now. Nobody knows when the good checks were made.
        for share in (0.95, 0.5, 0.0):
            self.assertEqual(line(entry(ok=False, code='timeout', success=share)), Line('reality_tcp', 'fails'))

    def test_only_checks_of_the_named_week_count(self):
        monday = int(datetime(2026, 12, 21, tzinfo=timezone.utc).timestamp())
        for at, counted in ((monday, 1), (monday - 1, 0), (monday + 7 * 86400 - 1, 1), (monday + 7 * 86400, 0),
                            (10 ** 20, 0), (-10 ** 20, 0)):
            check = dict(ok=True, at=at, delay=400, code=None, success=1.0, network=None)
            found = collect([store.Entry(node(), True, True, (), 0, check)], now=NOW)
            with self.subTest(at=at):
                self.assertEqual(len(found.attempts), counted)
                self.assertEqual(found.skipped, {} if counted else {'not_checked': 1})
        self.assertEqual(collect([store.Entry(node(), True, True, (), 0, None)], now=NOW).skipped, {'not_checked': 1})

    def test_checks_of_the_real_store(self):
        moment = NOW.timestamp()
        saved = store.Store(self.folder(), clock=lambda: moment)
        saved.add_text(json.dumps({'proxies': [node(uuid='6f9619ff-8b86-4011-b42d-00c04fc964ff', **{'reality-opts': {
            'public-key': 'A' * 43, 'short-id': '01'}}).outbound()]}))
        kept, = saved.nodes()

        def line(*codes, network='mobile'):
            for code in codes:
                saved.record([controller.Result(kept, None if code else 90, code)], network=network)
            found = collect(saved.entries(network=network), now=NOW)
            return build(found.attempts, operator='ru-mts', network='mobile', now=NOW).lines[0]

        self.assertEqual(line(None), Line('reality_tcp', 'works', 'fast'))
        self.assertEqual(line('timeout'), Line('reality_tcp', 'fails'))
        self.assertEqual(line(None), Line('reality_tcp', 'unstable', 'fast'))
        # Another network has a history of its own.
        self.assertEqual(line('timeout', network='home'), Line('reality_tcp', 'fails'))
        self.assertEqual(line(), Line('reality_tcp', 'unstable', 'fast'))

    def test_named_way_replaces_the_kind_of_the_node(self):
        found = collect([controller.Result(node(), 50)], method='chain')
        self.assertEqual([item.method for item in found.attempts], ['chain'])

    def test_nothing_of_the_node_survives(self):
        found = collect([controller.Result(node(), 90)], now=NOW)
        made = build(found.attempts, operator='ru-mts', region='ru-ural', network='mobile', now=NOW)
        shown = json.dumps(field_report.preview(made, now=NOW)) + repr(made) + repr(found)
        for secret in (*SECRETS, node().key, node().key[:16]):
            self.assertNotIn(secret, shown)

    def test_lists_follow_the_modules(self):
        for strategy in desync_strategy.DEFAULTS:
            self.assertEqual(field_report.desync_method(strategy), f'desync:{strategy.name}')
        # The same name with other settings is the person's own invention.
        self.assertIsNone(field_report.desync_method(desync_strategy.Strategy('split', segments=3)))
        for name in (*tor_bridges.TRANSPORTS, tor_bridges.VANILLA):
            self.assertIn(f'tor_{name}', field_report.METHODS)


class Str(str):
    """Compares equal to a listed value and prints another one."""

    def __format__(self, spec):
        return '45.76.10.20'

    __str__ = __repr__ = lambda self: '45.76.10.20'


class Smuggling(Case):
    def test_clean_report_is_accounted_for_completely(self):
        checked = audit(TEXT, now=NOW)
        self.assertTrue(checked.ok)
        self.assertEqual([f'{name} = {value}' for name, value, _ in checked.fields], TEXT.splitlines()[1:])
        self.assertTrue(all(count > 1 for _, _, count in checked.fields))
        self.assertEqual(audit(field_report.parse(TEXT, now=NOW), now=NOW), checked)

    def test_any_extra_character_is_found(self):
        for place in range(len(TEXT) + 1):
            for extra in (' ', '\n', '\t', '7', '\u200b'):
                changed = TEXT[:place] + extra + TEXT[place:]
                self.assertFalse(audit(changed, now=NOW).ok, repr(changed))
        for place in range(len(TEXT)):
            self.assertFalse(audit(TEXT[:place] + TEXT[place + 1:], now=NOW).ok, place)

    def test_values_outside_the_lists(self):
        good = report(('reality_tcp', 'works', 'fast'), ('turn', 'fails'), region='ru-ural')
        self.assertTrue(audit(good, now=NOW).ok)
        first, second = good.lines
        cases = [('country', '45.76.10.20'), ('country', 'ir'), ('country', None), ('region', '45.76.10.20'),
                 ('region', 'ir-1'), ('region', 'none'), ('region', ''), ('operator', 'ir-mci'),
                 ('operator', Str('ru-mts')), ('network', 'wifi hidden.example'), ('network', b'home'),
                 ('week', '2026-12-22T13:40'), ('week', '2025-W40'), ('week', '2027-W05'), ('whitelist', True),
                 ('lines', ()), ('lines', [first]), ('lines', (second, first)), ('lines', (first, first)),
                 ('lines', (Line('reality_tcp', 'works', '123 ms'),)), ('lines', (Line('turn', 'fails', 'slow'),)),
                 ('lines', (Line('vless://secret-uuid@45.76.10.20', 'works'),)),
                 ('lines', (Line(Str('turn'), 'works'),)), ('lines', (Line('turn', Str('works')),)),
                 ('lines', (Line('desync:hidden.example', 'works'),)), ('lines', (('turn', 'works', None),))]
        for name, value in cases:
            values = {item: getattr(good, item) for item in Report.__slots__}
            bad = Report(**{**values, name: value})
            with self.subTest(field=name, value=value):
                checked = audit(bad, now=NOW)
                self.assertFalse(checked.ok)
                self.assertEqual(checked.fields, ())
                for secret in SECRETS:
                    self.assertNotIn(secret, repr(checked))

    def test_other_objects(self):
        class More(Report):
            address = '45.76.10.20'

        good = report()
        more = More(*(getattr(good, item) for item in Report.__slots__))
        for item in (more, good.public(), Str(TEXT), None, TEXT.encode()):
            self.assertFalse(audit(item, now=NOW).ok)
        with self.assertRaises(AttributeError):
            object.__setattr__(good, 'address', '45.76.10.20')

    def test_no_way_out_for_a_bad_report(self):
        folder, bad = self.folder(), report(region='hidden.example')
        for item in (bad, TEXT + 'server = 45.76.10.20\n'):
            for call in (field_report.text_of, field_report.github_draft, field_report.qr_svg, field_report.preview):
                error = self.fails('report_rejected', call, item, now=NOW)
                self.assertIn(error.detail, ('region', 'line 10'))
            self.fails('report_rejected', field_report.save, item, folder, now=NOW)
        self.assertEqual(list(folder.iterdir()), [])


class Ways(Case):
    def biggest(self):
        rows = [Attempt(name, 1, 2, 5000) for name in field_report.METHODS]
        return build(rows, operator=max((item for item in field_report.OPERATORS if item[:2] == 'ru'), key=len),
                     region='ru-north-caucasus', network='mobile', now=NOW)

    def test_github_address_holds_the_shown_text_and_nothing_else(self):
        draft = field_report.github_draft(TEXT, now=NOW)
        address = urlsplit(draft.url)
        self.assertEqual(address[:3], ('https', 'github.com', '/DavidVoitenko/proxy-workbench/issues/new'))
        self.assertEqual(address.fragment, '')
        self.assertEqual(parse_qsl(address.query, strict_parsing=True),
                         [('title', 'Field report: ru-mts, mobile, 2026-W52'), ('body', TEXT)])
        self.assertEqual(draft.body, field_report.preview(TEXT, now=NOW)['text'])

    def test_longest_report_fits_everywhere(self):
        made = self.biggest()
        url = field_report.github_draft(made, now=NOW).url
        self.assertLess(len(url), field_report.MAX_LINK)
        # The login page of GitHub carries the address encoded once more.
        self.assertLess(len(quote(url, safe='')), 7500)
        self.assertTrue(share.qr_fits(field_report.text_of(made, now=NOW)))
        with mock.patch.object(field_report, 'MAX_LINK', 300):
            self.fails('link_too_long', field_report.github_draft, made, now=NOW)

    def test_qr_is_the_text(self):
        self.assertEqual(field_report.qr_svg(TEXT, now=NOW), share.qr_svg(TEXT))

    def test_preview_sends_nothing_and_warns(self):
        with mock.patch('socket.socket', side_effect=AssertionError), \
                mock.patch('socket.getaddrinfo', side_effect=AssertionError):
            shown = field_report.preview(TEXT, now=NOW)
        self.assertIs(shown['sent'], False)
        self.assertEqual((shown['text'], shown['file']['content'], shown['github']['body']), (TEXT, TEXT, TEXT))
        self.assertIn('public_for_everyone', shown['github']['warnings'])
        self.assertIn('linked_to_github_account', shown['github']['warnings'])
        # The text is in the address: GitHub has it before the person presses anything there.
        self.assertIn(quote('reality_tcp = works, fast', safe=''), shown['github']['url'])
        self.assertEqual(shown['github']['warnings'][0], 'opening_shows_text')
        self.assertEqual(shown['notes'], ['region_narrows_the_circle'])
        # The same table comes from a computer that is simply offline.
        failed = report(('reality_tcp', 'fails'), ('turn', 'fails'))
        self.assertEqual(field_report.preview(failed, now=NOW)['notes'], ['nothing_worked'])
        self.assertEqual(field_report.preview(report(), now=NOW)['notes'], [])
        json.dumps(shown)

    def test_saved_file(self):
        folder = self.folder()
        path = field_report.save(TEXT, folder, now=NOW)
        self.assertEqual(path.name, 'field-report-ru-mts-mobile-2026-W52.txt')
        self.assertEqual(path.read_bytes(), TEXT.encode())
        # The date of the file must not tell the day of the check.
        self.assertEqual(datetime.fromtimestamp(path.stat().st_mtime, timezone.utc),
                         datetime(2026, 12, 21, tzinfo=timezone.utc))
        if os.name != 'nt':
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        other = TEXT.replace('works, fast', 'fails')
        with mock.patch('os.replace', side_effect=OSError):
            self.fails('file_unwritable', field_report.save, other, path, now=NOW)
        self.assertEqual([item.read_bytes() for item in folder.iterdir()], [TEXT.encode()])
        self.fails('file_unwritable', field_report.save, TEXT, folder / 'missing' / 'x.txt', now=NOW)
        self.assertIn('file_unwritable', service_jobs.CODES)        # the interface has a text for it

    def test_reading_tolerates_only_line_ends(self):
        made = field_report.parse(TEXT, now=NOW)
        for text in (TEXT.replace('\n', '\r\n'), '\n' + TEXT + '\n\n', TEXT.strip(), TEXT.encode()):
            self.assertEqual(field_report.parse(text, now=NOW), made)
        for text in (TEXT + 'thanks!\n', TEXT.replace('=', ':'), '', None, 'я' * 9, TEXT.encode('utf-16'), 'x' * 9000,
                     TEXT.replace('hysteria2', 'reality_tcp'), TEXT.replace('2026-W52', '2031-W01')):
            self.fails('report_invalid', field_report.parse, text, now=NOW)

    def test_form_lists(self):
        offered = field_report.choices()
        self.assertEqual({row['id'] for row in offered['countries']}, set(field_report.COUNTRIES))
        self.assertEqual(sum(len(row['operators']) for row in offered['countries']), len(field_report.OPERATORS))
        for row in offered['countries']:            # "Other" alone would say nothing about any network.
            self.assertGreaterEqual(len(row['operators']), 2, row['id'])
        self.assertEqual(sum(len(row['regions']) for row in offered['countries']), len(field_report.REGIONS))
        for row in offered['countries']:
            self.assertIn(f"{row['id']}-other", [item['id'] for item in row['operators']])


class Loading(Case):
    key = Ed25519PrivateKey.from_private_bytes(b'k' * 32)
    public = key.public_key().public_bytes_raw()

    def summary(self, *cells, date='2026-12-22'):
        return Summary(date, cells or (cell(), cell('turn', 1, 2, 9, latency=None)))

    def changed(self, **changes):
        document = json.loads(field_data.dump(self.summary()))
        document['cells'][0].update(changes)
        return document

    def pinned(self, body):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        return field_data.load(body, sha256=hashlib.sha256(body).hexdigest(), now=NOW)

    def test_nothing_is_shipped_without_evidence(self):
        self.assertEqual(field_data.BUILTIN, Summary(None, ()))

    def test_an_anchor_is_required(self):
        body = field_data.dump(self.summary(), self.key)
        self.fails('summary_untrusted', field_data.load, body, now=NOW)
        self.assertEqual(field_data.load(body, public_key=self.public, now=NOW), self.summary())
        self.assertEqual(self.pinned(body), self.summary())
        self.fails('summary_mismatch', field_data.load, body + b' ', sha256=hashlib.sha256(body).hexdigest(), now=NOW)
        for wrong in ('', '\u0430' * 64, b'x', 0):
            self.fails('summary_mismatch', field_data.load, body, sha256=wrong, now=NOW)

    def test_forged_files(self):
        document = json.loads(field_data.dump(self.summary(), self.key))
        document['cells'][0]['works'] += 1
        forged = json.dumps(document).encode()
        other = Ed25519PrivateKey.from_private_bytes(b'x' * 32)
        for body in (forged, field_data.dump(self.summary()), field_data.dump(self.summary(), other)):
            self.fails('summary_untrusted', field_data.load, body, public_key=self.public, now=NOW)
        # With both anchors both must hold.
        self.fails('summary_untrusted', field_data.load, forged, public_key=self.public,
                   sha256=hashlib.sha256(forged).hexdigest(), now=NOW)

    def test_contents_are_checked_even_when_trusted(self):
        for changes in (dict(method='vless'), dict(operator='ir-mci'), dict(country='xx'), dict(works=4),
                        dict(works=5.0), dict(works=True, fails=9), dict(fails=-1), dict(latency='90 ms'),
                        dict(whitelist=None), dict(region='ru-ural', operator=None), dict(region='ir-1'),
                        dict(first='2026-W53'), dict(first='2026-W5'), dict(last='2027-W04'), dict(note='45.76.10.20'),
                        dict(last_works=None), dict(last_works='2026-W51'), dict(last_works='2026-W53'),
                        dict(works=0, fails=9), dict(last_works=5)):
            with self.subTest(changes=changes):
                self.fails('summary_invalid', self.pinned, self.changed(**changes))
        document = self.changed()
        document['cells'].append(document['cells'][0])
        for body in (document, [], b'{', b'\xff', b'[' * 100_000, {**self.changed(), 'schema': 'other/1'},
                     {**self.changed(), 'date': '2026-W52-1'}, {**self.changed(), 'date': '9999-12-31'},
                     field_data.dump(self.summary()).replace(b'"works": 5', b'"works": 5, "works": 50')):
            self.fails('summary_invalid', self.pinned, body)
        self.fails('summary_from_future', self.pinned, field_data.dump(self.summary(date='2027-01-20')))
        with mock.patch.object(field_data, 'MAX_BYTES', 10):
            self.fails('summary_invalid', self.pinned, field_data.dump(self.summary()))

    def refresh(self, answers, folder, **options):
        asked = []

        async def fetch(url):
            asked.append(url)
            answer = answers[len(asked) - 1]
            if isinstance(answer, Exception):
                raise answer
            return answer

        options = {'public_key': self.public, 'now': NOW, **options}
        try:
            return asyncio.run(field_data.refresh(fetch, folder, **options)), asked
        except UnblockError as error:
            return error.code, asked

    def test_refresh_keeps_a_verified_copy(self):
        folder = self.folder() / 'unblock'
        self.assertEqual(field_data.read(folder, public_key=self.public, now=NOW), field_data.BUILTIN)
        new = field_data.dump(self.summary(), self.key)
        result, asked = self.refresh([OSError('blocked'), new], folder)
        self.assertEqual((result, asked), (self.summary(), list(field_data.URLS)))
        self.assertEqual(field_data.read(folder, public_key=self.public, now=NOW), self.summary())

        older = field_data.dump(self.summary(cell(first='2026-W48', last='2026-W48'), date='2026-12-01'), self.key)
        for answers, code in (([older, OSError()], 'summary_outdated'), ([b'<html>', new[:-9]], 'summary_invalid'),
                              ([field_data.dump(self.summary())] * 2, 'summary_untrusted'),
                              ([OSError(), 'text'], 'summary_unavailable')):
            self.assertEqual(self.refresh(answers, folder)[0], code)
            self.assertEqual([item.read_bytes() for item in folder.iterdir()], [new])

        newest = field_data.dump(self.summary(cell(works=7)), self.key)
        self.assertEqual(self.refresh([older, newest], folder)[0], self.summary(cell(works=7)))
        self.assertEqual((folder / field_data.FILE).read_bytes(), newest)

        (folder / field_data.FILE).write_bytes(new.replace(b'"works": 5', b'"works": 6'))
        self.fails('summary_untrusted', field_data.read, folder, public_key=self.public, now=NOW)

    def test_no_request_without_an_anchor(self):
        self.assertEqual(self.refresh([], self.folder(), public_key=None), ('summary_untrusted', []))


class Suggest(Case):
    def ask(self, *cells, operator='ru-mts', region=None, network='mobile', date='2026-12-22', **options):
        return suggest(operator, region, network, summary=Summary(date, cells), now=NOW, **options)

    def test_no_data_is_said_plainly(self):
        answer = suggest('ru-mts', 'ru-volga', 'mobile', whitelist=False, now=NOW)
        self.assertEqual(answer.public(), dict(date=None, options=[], notes=['no_data']))
        for item in (cell(network='home'), cell(operator='ru-t2'), cell(country='ir', operator=None)):
            self.assertIn('no_data', self.ask(item).notes)

    def test_order_counts_and_date(self):
        answer = self.ask(cell('turn', 5), cell('reality_tcp', 90, 0, 10), cell('chain', 0, 30, 0),
                          cell('hysteria2', 0, 0, 40), whitelist=False)
        self.assertEqual(answer.methods, ('reality_tcp', 'turn', 'chain', 'hysteria2'))
        self.assertEqual((answer.date, answer.options[0].reports, answer.notes), ('2026-12-22', 100, ()))
        self.assertEqual([item['few'] for item in answer.public()['options']], [False, True, False, False])

    def test_notes(self):
        self.assertEqual(self.ask(cell(works=19), whitelist=False).notes, ('few_reports',))
        self.assertEqual(self.ask(cell(works=20), whitelist=False).notes, ())
        self.assertEqual(self.ask(cell(works=20)).notes, ('whitelist_unknown',))
        self.assertEqual(self.ask(cell(works=0, fails=20), whitelist=False).notes, ('nothing_works',))
        for week, notes in (('2026-W46', ()), ('2026-W45', ('old_data',))):
            self.assertEqual(self.ask(cell(works=20, first=week, last=week), whitelist=False).notes, notes)

    def test_the_date_of_a_success_is_not_the_date_of_a_failure(self):
        # It worked until W45. The reports of this week say that it does not.
        answer = self.ask(cell(works=40, fails=5, first='2026-W44', last_works='2026-W45'), whitelist=False)
        self.assertEqual(answer.notes, ('old_data',))
        shown = answer.public()['options'][0]
        self.assertEqual((shown['last'], shown['last_works']), (WEEK, '2026-W45'))
        mixed = self.ask(cell(works=5, last_works='2026-W51', first='2026-W50'), cell(fails=9, works=0,
                         whitelist='unknown'), whitelist=False).options[0]
        self.assertEqual((mixed.last, mixed.last_works), (WEEK, '2026-W51'))
        self.assertIsNone(self.ask(cell(works=0, fails=9)).options[0].last_works)

    def test_narrowest_place_wins_for_each_way(self):
        cells = (cell('reality_tcp', 0, 0, 20, region='ru-volga'), cell('reality_tcp', 90), cell('turn', 30),
                 cell('turn', 0, 0, 50, operator=None), cell('chain', 25, operator=None))
        answer = self.ask(*cells, region='ru-volga', whitelist=False)
        self.assertEqual([(item.method, item.scope, item.works) for item in answer.options],
                         [('turn', 'operator', 30), ('chain', 'country', 25), ('reality_tcp', 'region', 0)])
        self.assertIn('wider_area', answer.notes)
        self.assertEqual(self.ask(*cells, whitelist=False).options[0].works, 90)
        other = self.ask(*cells, operator='ru-other', region='ru-volga', whitelist=False)
        self.assertEqual((other.methods, other.notes), (('chain', 'turn'), ('wider_area',)))

    def test_whitelist_days_are_kept_apart(self):
        cells = (cell('reality_tcp', 90), cell('reality_tcp', 0, 0, 20, whitelist='on'),
                 cell('turn', 20, whitelist='on'), cell('reality_tcp', 0, 0, 10, whitelist='unknown'))
        self.assertEqual(self.ask(*cells, whitelist=True).methods, ('turn', 'reality_tcp'))
        ordinary = self.ask(*cells, whitelist=False)
        self.assertEqual([(item.method, item.works, item.fails) for item in ordinary.options],
                         [('reality_tcp', 90, 10)])
        # Ordinary days are no evidence for a whitelist.
        self.assertEqual(self.ask(cell('reality_tcp', 90), whitelist=True).notes, ('no_data',))

    def test_bad_questions(self):
        for code, args in (('invalid_operator', ('MTS', None, 'home')), ('invalid_region', ('ru-mts', 'ir-1', 'home')),
                           ('invalid_network', ('ru-mts', None, 'wifi'))):
            self.fails(code, suggest, *args)
        self.fails('invalid_whitelist', suggest, 'ru-mts', whitelist='off')


class Merge(Case):
    def people(self, count, *lines, start=0, **place):
        return [(report(*lines, **place), f'person {number}') for number in range(start, start + count)]

    def cells(self, merged):
        return {(item.operator, item.region, item.method): (item.works, item.unstable, item.fails)
                for item in merged.summary.cells}

    def test_no_cell_below_five(self):
        self.assertEqual(merge(self.people(4), now=NOW).summary.cells, ())
        merged = merge(self.people(5, region='ru-ural'), now=NOW)
        self.assertEqual(self.cells(merged), {(operator, region, 'reality_tcp'): (5, 0, 0) for operator, region in (
            (None, None), ('ru-mts', None), ('ru-mts', 'ru-ural'))})
        self.fails('threshold_too_low', merge, [], minimum=4)
        # Another way in only four of them stays out.
        mixed = self.people(4, ('turn', 'works')) + self.people(5, ('chain', 'fails'), start=10)
        self.assertEqual({key[2] for key in self.cells(merge(mixed, now=NOW))}, {'chain'})

    def test_states_networks_and_operators_are_separate(self):
        rows = (self.people(3) + self.people(3, start=5, whitelist='on') + self.people(3, start=10, network='home')
                + self.people(3, start=15, operator='ru-t2'))
        self.assertEqual(self.cells(merge(rows, now=NOW)), {(None, None, 'reality_tcp'): (6, 0, 0)})

    def test_equal_reports_without_a_sender_count_once(self):
        text = field_report.text_of(report(), now=NOW)
        merged = merge([text] * 50, now=NOW)
        self.assertEqual((merged.used, merged.skipped, merged.summary.cells), (1, {'copy': 49}, ()))
        # Another speed is not another person.
        slow = field_report.text_of(report(('reality_tcp', 'works', 'slow')), now=NOW)
        self.assertEqual(merge([text, slow], now=NOW).used, 1)
        # A file from somebody who also wrote an issue.
        self.assertEqual(merge([text, *self.people(5)], now=NOW).used, 5)

    def test_one_sender_counts_once(self):
        rows = [(report(('reality_tcp', 'works')), 'github:Mallory'), (report(('turn', 'works')), 'github:mallory'),
                (report(('reality_tcp', 'fails'), region='ru-ural'), 'github:mallory')]
        merged = merge(rows, now=NOW)
        self.assertEqual((merged.used, merged.skipped), (1, {'copy': 2}))
        with mock.patch.object(field_data, 'MIN_REPORTS', 1):       # the last one is a correction
            self.assertEqual(self.cells(merge(rows, now=NOW, minimum=1))[None, None, 'reality_tcp'], (0, 0, 1))
        operators = field_report.operators('ru')
        flood = merge([(report(operator=name), 'mallory') for name in operators], now=NOW)
        self.assertEqual((flood.used, flood.skipped), (4, {'flood': len(operators) - 4}))

    def test_five_weeks_of_one_person_are_one_person(self):
        weeks = field_report.weeks(NOW, back=4, ahead=0)
        for sender in ('github:mallory', None):
            rows = [(report(('reality_tcp', 'works'), region='ru-ural', week=week), sender) for week in weeks]
            merged = merge(rows, now=NOW)
            self.assertEqual((merged.used, merged.skipped, merged.summary.cells), (1, {'repeat': 4}, ()))
        # The newest week is the last word, whatever the order of the files.
        for order in (1, -1):
            rows = [(report(('turn', result), ('chain', 'works'), week=week), f'person {number}') for number in range(5)
                    for week, result in (('2026-W50', 'works'), (WEEK, 'fails'))][::order]
            merged = merge(rows, now=NOW)
            self.assertEqual(self.cells(merged)['ru-mts', None, 'turn'], (0, 0, 5))
            self.assertEqual((merged.used, merged.skipped), (5, {'repeat': 5}))
        # A way that was tried only in the older week is still that person's word about it.
        rows = [(report((way, 'works'), week=week), f'person {number}') for number in range(5)
                for week, way in (('2026-W50', 'turn'), (WEEK, 'chain'))]
        merged = merge(rows, now=NOW)
        self.assertEqual({(item.method, item.last) for item in merged.summary.cells},
                         {('turn', '2026-W50'), ('chain', WEEK)})
        self.assertEqual((merged.used, merged.skipped), (10, {}))

    def test_two_people_with_many_cards_are_two_people(self):
        rows = [(report(operator=operator), person) for person in ('one', 'two')
                for operator in ('ru-mts', 'ru-t2', 'ru-yota', 'ru-megafon')]
        merged = merge(rows, now=NOW)
        self.assertEqual((merged.used, merged.summary.cells), (8, ()))

    def test_issues_are_read_from_the_oldest(self):
        def issue(number, result, login='anna'):
            return dict(number=number, author=dict(login=login), body=field_report.text_of(report(('turn', result)),
                                                                                           now=NOW))

        # `gh` lists the newest first, and the newest one is the correction.
        rows = field_data.from_issues([issue(100, 'fails'), issue(20, 'works'), issue(9, 'works')])
        self.assertEqual([sender for _, sender in rows], ['github:anna'] * 3)
        with mock.patch.object(field_data, 'MIN_REPORTS', 1):
            self.assertEqual(self.cells(merge(rows, now=NOW, minimum=1))[None, None, 'turn'], (0, 0, 1))
        # Nobody can count the people behind deleted accounts.
        gone = [dict(issue(number, 'works'), author=author)
                for number, author in enumerate((None, {'login': ''}, {'login': 'ghost'}, {}))]
        self.assertEqual({sender for _, sender in field_data.from_issues(gone)}, {'github:ghost'})
        for rows in ([{'body': 'x', 'author': None}], [None], 5, [dict(issue(1, 'works'), author='anna')],
                     [issue(1, 'works'), issue('2', 'works')],
                     [dict(issue(1, 'works'), number=True)],
                     [dict(issue(1, 'works'), body=123)],
                     [dict(issue(1, 'works'), labels='invalid')],
                     [dict(issue(1, 'works'), labels=[{'name': 123}])]):
            self.fails('issues_invalid', field_data.from_issues, rows)

    def test_from_issues_filters_labels_dates_and_bounds(self):
        def make_issue(number, result, login='anna', labels=(), days_ago=1):
            created = (NOW - timedelta(days=days_ago)).isoformat().replace('+00:00', 'Z')
            return dict(number=number, author=dict(login=login),
                        labels=[dict(name=name) for name in labels],
                        createdAt=created,
                        body=field_report.text_of(report(('turn', result)), now=NOW))

        rows = [
            make_issue(1, 'works', 'good'),
            make_issue(2, 'fails', 'bad-label', labels=['invalid']),
            make_issue(3, 'fails', 'dup-label', labels=['duplicate']),
            make_issue(4, 'works', 'too-old', days_ago=90),
        ]
        found = field_data.from_issues(rows, now=NOW, weeks=8)
        self.assertEqual([sender for _, sender in found], ['github:good'])
        self.fails('too_many_reports', field_data.from_issues, [make_issue(1, 'works')] * (field_data.MAX_REPORTS + 1))

    def test_parse_rejects_oversized_inputs_before_normalizing(self):
        huge = 'x' * (field_report.MAX_TEXT * 2 + 1)
        self.fails('report_invalid', field_report.parse, huge, now=NOW)
        self.fails('report_invalid', field_report.parse, huge.encode('ascii'), now=NOW)

    def test_invalid_issue_dates_and_excessive_nesting_are_reported(self):
        with self.subTest('decoder recursion limit'):
            folder = self.folder()
            issues, output = folder / 'input.json', folder / 'report.json'
            issues.write_text('[]')
            with mock.patch.object(field_data.json, 'loads', side_effect=RecursionError), redirect_stdout(io.StringIO()) as shown:
                self.assertEqual(field_data.main([str(folder), str(output), '--issues', str(issues)]), 1)
            self.assertEqual(json.loads(shown.getvalue())['code'], 'issues_invalid')
            self.assertFalse(output.exists())
        with self.subTest('date'):
            row = dict(number=1, body='', createdAt='0001-01-01T00:00:00+01:00')
            self.fails('issues_invalid', field_data.from_issues, [row], now=NOW, weeks=8)
        with self.subTest('nesting'):
            folder = self.folder()
            issues, output = folder / 'issues.json', folder / 'output.json'
            issues.write_text('[' * 3000 + ']' * 3000)
            with redirect_stdout(io.StringIO()) as shown:
                self.assertEqual(field_data.main([str(folder), str(output), '--issues', str(issues)]), 1)
            self.assertEqual(json.loads(shown.getvalue())['code'], 'issues_invalid')
            self.assertFalse(output.exists())

    def test_cell_status_boundaries(self):
        self.assertEqual(field_data.cell_status(0, 0, 5), 'fails')
        self.assertEqual(field_data.cell_status(0, 0, 0), 'fails')
        self.assertEqual(field_data.cell_status(5, 0, 0), 'works')
        self.assertEqual(field_data.cell_status(5, 2, 3), 'works')       # 7/10 ok, 5/10 works
        self.assertEqual(field_data.cell_status(4, 3, 3), 'unstable')    # 7/10 ok, 4/10 works
        self.assertEqual(field_data.cell_status(5, 1, 4), 'unstable')    # 6/10 ok
        self.assertEqual(field_data.cell_status(0, 5, 0), 'unstable')

    def test_old_and_broken_reports(self):
        rows = [report(week='2026-W45'), report(week='2026-W44'), 'hello', None, b'\xff', Path('/no/such/file'),
                report(region='45.76.10.20'), {'body': TEXT}]
        merged = merge(rows, now=NOW)
        self.assertEqual((merged.used, merged.skipped), (1, {'expired': 1, 'invalid': 6}))

    def test_too_good_to_be_true(self):
        blocked = [('reality_tcp', 'fails'), ('hysteria2', 'fails'), ('turn', 'works')]
        perfect = [('reality_tcp', 'works'), ('hysteria2', 'works'), ('turn', 'works')]
        merged = merge(self.people(8, *blocked) + self.people(1, *perfect, start=20), now=NOW)
        self.assertEqual((merged.used, merged.skipped), (8, {'outlier': 1}))
        self.assertEqual(self.cells(merged)['ru-mts', None, 'reality_tcp'], (0, 0, 8))
        # One working server among dead ones is ordinary.
        single = merge(self.people(8, *blocked) + self.people(1, ('reality_tcp', 'works'), start=20), now=NOW)
        self.assertEqual(self.cells(single)['ru-mts', None, 'reality_tcp'], (1, 0, 8))

    def test_bad_news_is_never_dropped(self):
        good = self.people(8, ('reality_tcp', 'works'), ('hysteria2', 'works'), ('turn', 'works'))
        bad = self.people(1, ('reality_tcp', 'fails'), ('hysteria2', 'fails'), ('turn', 'fails'), start=20)
        merged = merge(good + bad, now=NOW)
        self.assertEqual((merged.skipped, self.cells(merged)['ru-mts', None, 'turn']), ({}, (8, 0, 1)))

    def test_small_rest_cannot_be_subtracted(self):
        rows = (self.people(9, region='ru-ural') + self.people(6, region='ru-volga', start=10)
                + self.people(2, region='ru-south', start=20))
        regions = {key[1]: value[0] for key, value in self.cells(merge(rows, now=NOW)).items() if key[0]}
        self.assertEqual(regions, {None: 17, 'ru-ural': 9})         # 17 - 9 - 6 would show the two in the south
        rows = self.people(9) + self.people(6, operator='ru-t2', region='ru-ural', start=10) \
            + self.people(1, operator='ru-other', start=20)
        self.assertEqual({key[:2] for key in self.cells(merge(rows, now=NOW))}, {(None, None), ('ru-mts', None)})
        exact = self.people(9, region='ru-ural') + self.people(6, region='ru-volga', start=10)
        self.assertEqual(len(merge(exact, now=NOW).summary.cells), 4)

    def test_a_new_block_keeps_the_week_of_the_last_success(self):
        rows = (self.people(6, ('turn', 'works'), week='2026-W50') + self.people(2, ('turn', 'works'), start=10,
                week='2026-W49') + self.people(3, ('turn', 'fails'), start=20))
        found = {(item.first, item.last_works, item.last) for item in merge(rows, now=NOW).summary.cells}
        self.assertEqual(found, {('2026-W49', '2026-W50', WEEK)})
        failed = merge(self.people(5, ('turn', 'unstable')), now=NOW).summary.cells[0]
        self.assertEqual((failed.unstable, failed.last_works), (5, None))

    def test_mixed_operator_counts_only_for_the_country(self):
        merged = merge(self.people(6, operator='ru-other', region='ru-ural'), now=NOW)
        self.assertEqual(self.cells(merged), {(None, None, 'reality_tcp'): (6, 0, 0)})

    def test_burst_is_shown_to_the_owner(self):
        usual = [row for number, week in enumerate(('2026-W49', '2026-W50', '2026-W51'))
                 for row in self.people(3, start=10 * number, week=week)]
        self.assertEqual(merge(usual + self.people(19, start=100), now=NOW).review, ())
        busy = [row for number, week in enumerate(field_report.weeks(NOW, back=7, ahead=0)[1:])
                for row in self.people(4, start=10 * number, week=week)]
        self.assertEqual(merge(busy + self.people(20, start=100), now=NOW).review, ())
        for rows, options in ((usual + self.people(20, start=100), {}), (self.people(20), dict(weeks=1))):
            self.assertEqual(merge(rows, now=NOW, **options).review,
                             (dict(code='burst', operator='ru-mts', network='mobile', week=WEEK, reports=20),))

    def test_result_reads_back_and_names_nobody(self):
        rows = (self.people(3, ('turn', 'works', 'slow'), week='2026-W50')
                + self.people(3, ('turn', 'unstable', 'medium'), start=10) + self.people(1, ('turn', 'fails'), start=20)
                + self.people(1, ('turn', 'works', 'medium'), start=30)
                + self.people(5, ('chain', 'works'), operator='ru-t2', start=40))
        merged = merge(rows, now=NOW)
        body = field_data.dump(merged.summary)
        read = field_data.load(body, sha256=hashlib.sha256(body).hexdigest(), now=NOW)
        self.assertEqual(read, merged.summary)
        self.assertIn(Cell('ru', 'ru-mts', None, 'mobile', 'off', 'turn', 4, 3, 1, 'medium', '2026-W50', WEEK, WEEK),
                      read.cells)
        self.assertNotIn('person', body.decode() + repr(merged) + json.dumps(merged.public()))
        self.assertEqual(field_data.dump(merge(rows[::-1], now=NOW).summary), body)

    def test_command_for_the_owner(self):
        folder, key = self.folder(), Loading.key
        now = datetime.now(timezone.utc)
        inbox, empty = folder / 'inbox', folder / 'empty'
        inbox.mkdir()
        empty.mkdir()
        text = field_report.text_of(report(week=field_report.week_of(now)))
        (inbox / 'a.txt').write_text(text)
        issues, output = folder / 'issues.json', folder / 'field-summary.json'
        issues.write_text(json.dumps([dict(number=number, author={'login': f'user{number}'},
                                           body=text.replace('\n', '\r\n')) for number in range(6)]))

        def run(*args, stdin=''):
            shown = io.StringIO()
            with redirect_stdout(shown), mock.patch('sys.stdin', io.StringIO(stdin)):
                code = field_data.main([str(item) for item in args])
            return code, json.loads(shown.getvalue())

        secret = (b'k' * 32).hex()
        code, shown = run(inbox, output, '--issues', issues, '--sign', stdin=secret + '\n')
        body = output.read_bytes()
        self.assertEqual((code, shown['used'], shown['skipped'], shown['signed']), (0, 6, {'copy': 1}, True))
        self.assertEqual(shown['sha256'], hashlib.sha256(body).hexdigest())
        self.assertNotIn(secret, json.dumps(shown) + body.decode())
        self.assertNotIn('user1', json.dumps(shown) + body.decode())
        self.assertEqual(shown['public_key'], key.public_key().public_bytes_raw().hex())
        self.assertEqual(field_data.load(body, public_key=bytes.fromhex(shown['public_key'])).cells[0].works, 6)
        # Files with the same name from people the owner knows: a subfolder for each.
        homes = folder / 'homes'
        for name in ('anna', 'boris', 'vera', 'gleb', 'dina'):
            (homes / name).mkdir(parents=True)
            field_report.save(text, homes / name)
        code, shown = run(homes, folder / 'homes.json')
        self.assertEqual((code, shown['used'], shown['cells'], shown['signed'], shown['public_key']),
                         (0, 5, 2, False, None))
        self.assertNotIn('anna', json.dumps(shown) + (folder / 'homes.json').read_text())

        for args, stdin, problem in (((folder / 'none', output), '', 'folder_missing'),
                                     ((empty, output), '', 'nothing_to_merge'),
                                     ((inbox, output, '--issues', inbox / 'a.txt'), '', 'issues_invalid'),
                                     ((inbox, output, '--sign'), 'zz', 'invalid_private_key')):
            self.assertEqual(run(*args, stdin=stdin), (1, {'ok': False, 'code': problem}))
            self.assertEqual(output.read_bytes(), body)
        # A file signed by another key would be refused by every application.
        with mock.patch.object(field_data, 'PUBLISHER', b'p' * 32):
            self.assertEqual(run(inbox, output, '--sign', stdin=secret)[1]['code'], 'invalid_private_key')
            self.assertEqual(output.read_bytes(), body)
        with mock.patch.object(field_data, 'PUBLISHER', key.public_key().public_bytes_raw()):
            self.assertEqual(run(inbox, output, '--sign', stdin=secret)[0], 0)


if __name__ == '__main__':
    unittest.main()
