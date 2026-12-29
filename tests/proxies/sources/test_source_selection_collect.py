import argparse
import asyncio
from contextlib import asynccontextmanager
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import httpx

from proxy_workbench.proxies.checks import engine as p
from proxy_workbench.proxies.sources import adapters as source_adapters
from proxy_workbench.proxies.sources import catalog as source_catalog
from proxy_workbench.proxies.sources import management as source_management
from proxy_workbench.web import app as gui

BUNDLED = p.bundled_sources_path()


def args_for(data, **overrides):
    values = dict(sources=BUNDLED, data=Path(data), no_sources=False)
    values.update(overrides)
    return argparse.Namespace(**values)


#: The 106 lists that every version up to 4.0 switched on.
FORMER_DEFAULT = {f'cur-{n:02d}' for n in range(1, 56)} | {f'new-{n:03d}' for n in range(8, 87)} - {
    f'new-{n:03d}' for n in (12, 13, 15, 17, 18, 19, 20, 27, 28, 30, 37, 46, 47, 49, 50, 53, 62, 64, 65, 68, 69, 70, 71, 72, 73, 82, 83, 84)}

#: The 32 lists that 4.0 to 4.6 read last.
WEAK_IN_4_0 = {*source_catalog.DEFAULT_LAST, 'new-076', 'cur-01', 'cur-17', 'new-026', 'new-038', 'new-039', 'new-081',
               'cur-05', 'cur-25', 'cur-26', 'cur-29', 'new-035', 'new-036', 'new-056'}


class SelectionDrivesCollectionTest(unittest.TestCase):
    """What the user chose is what the collector fetches.

    This is the link the catalog, the sets and the adapters all depend on: a
    selection that the collector ignores would make the whole catalog a
    read-only display.
    """

    def setUp(self):
        # Not in tearDown: that comes before the cleanups, and Windows keeps the files of an open application.
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.catalog = source_catalog.load_bundled()
        quick = [row for row in self.catalog['sets'] if row['id'] == 'quick']
        self.quick = set(quick[0]['members']) if quick else set()
        self.assertTrue(self.quick, 'в каталоге должен быть базовый набор')

    def _select_quick(self):
        settings = source_management.read_settings(self.data) or {'settings_version': 3}
        source_management.write_settings(self.data, source_management.apply_set(settings, 'quick'))

    def test_a_fresh_install_collects_the_sources_that_are_on(self):
        values = p.resolve_collect_sources(args_for(self.data))
        self.assertEqual({value['id'] for value in values},
                         {source['id'] for source in self.catalog['sources']
                          if source_catalog.collectable_source(source) and source['enabled_by_default']})
        self.assertGreater(len(values), 60)
        for value in values:
            self.assertTrue(value['endpoints'])
            self.assertNotEqual(value['adapter']['kind'], 'unsupported')

    def test_fresh_gui_and_cli_show_the_same_selected_catalog(self):
        settings = gui.defaults()
        cli = p.source_catalog_for(self.data)
        self.assertEqual(cli['source_selection'], settings['source_selection'])
        view = source_management.build_view(self.catalog, cli, {}, {'limit': 200})
        self.assertEqual(len(view['sources']), len(self.catalog['sources']))
        self.assertEqual(next(group['count'] for group in view['access_groups']
                              if group['id'] == 'public_free'), 134)
        all_set = next(item for item in view['sets'] if item['id'] == 'all-supported')
        self.assertEqual((all_set['members'], len(settings['source_selection']['selected_ids'])), (93, 93))

    def test_the_simple_page_counts_only_what_the_app_reads(self):
        count = lambda state: source_management.build_view(self.catalog, gui.defaults(), {}, {'state': state, 'limit': 200})
        read, rest = count('collectable'), count('unreadable')
        self.assertEqual((read['total'], read['selection']['selected'], len(read['sources'])), (118, 93, 118))
        self.assertEqual((rest['total'], rest['selection']['selected']), (50, 0))

    def test_the_weak_lists_are_on_and_read_last(self):
        selected = gui.defaults()['source_selection']['selected_ids']
        self.assertEqual(tuple(selected[:14]), source_catalog.DEFAULT_QUICK)
        self.assertEqual(tuple(selected[-18:]), source_catalog.DEFAULT_LAST)
        plans = [item['id'] for item in p.resolve_collect_sources(args_for(self.data))]
        self.assertEqual(plans, selected, 'the order in which they are really read')

    def test_the_former_default_becomes_the_new_one_only_if_nobody_changed_it(self):
        gone = {'new-021', 'new-045'}
        former = [source['id'] for source in self.catalog['sources']
                  if source['id'] in FORMER_DEFAULT]
        new = gui.defaults()['source_selection']['selected_ids']
        late = {f'new-{number}' for number in range(115, 120)}
        last = [source_id for source_id in (*new, *source_catalog.DEFAULT_STOPPED) if source_id not in late]
        prior = [source_id for source_id in last if source_id != source_catalog.FRESH_PROXIES_ID]
        beta = [source_id for source_id in prior if source_id not in WEAK_IN_4_0]
        for paused, selected, upgraded in (([], former, True), (['cur-02'], former, False), ([], former[1:], False),
                                           ([], beta, True), (['cur-02'], beta, False), ([], beta[1:], False),
                                           ([], prior, True), (['cur-02'], prior, False), ([], prior[1:], False),
                                           ([], last, True), (['cur-02'], last, False), ([], last[:-1], False)):
            with self.subTest(paused=paused, selected=len(selected)):
                settings = gui.defaults()
                settings['source_selection'] = dict(
                    selected_ids=list(selected), download_disabled_ids=paused, custom_sources=[],
                    sets=[dict(id='default' if len(selected) < 100 else 'all-supported', members=list(selected))],
                    catalog_revision=2026092701)
                read = source_catalog.migrate_settings(settings, self.catalog)['source_selection']['selected_ids']
                self.assertEqual(read, new if upgraded else selected)
        self.assertEqual((len(former), len(beta), len(prior), len(last), len(new), gone & set(new)),
                         (106, 80, 112, 113, 93, set()))

    def test_a_list_that_stopped_is_still_read_when_a_person_chose_it(self):
        settings = gui.defaults()
        settings['source_selection'] = dict(selected_ids=['cur-12', 'cur-22'], download_disabled_ids=[], custom_sources=[], sets=[])
        settings['sources'] = [source_catalog.source_by_id(self.catalog, name)['legacy_specs'][0] for name in ('cur-12', 'cur-22')]
        source_management.write_settings(self.data, settings)
        self.assertEqual([plan['id'] for plan in p.resolve_collect_sources(args_for(self.data))], ['cur-12', 'cur-22'])

    def test_the_page_upgrades_the_file_of_an_earlier_version_too(self):
        # The terminal read the new lists while the page went on with the 106 old ones.
        former = [source['id'] for source in self.catalog['sources'] if source['id'] in FORMER_DEFAULT]
        stored = gui.defaults()
        stored['source_selection'] = dict(
            schema_version=1, selected_ids=former, download_disabled_ids=[], custom_sources=[],
            sets=[dict(id='all-supported', members=former)], catalog_revision=2026092701)
        stored['sources'] = [spec for source in self.catalog['sources'] if source['id'] in FORMER_DEFAULT
                             for spec in source['legacy_specs'][:1]]
        path = self.data / 'gui-settings.json'
        path.write_text(json.dumps(stored), encoding='utf-8')
        app = gui.App(self.data)
        self.addCleanup(app.close)
        new = gui.defaults()
        for settings in (app.settings(), json.loads(path.read_text(encoding='utf-8'))):
            self.assertEqual(settings['source_selection']['selected_ids'], new['source_selection']['selected_ids'])
            self.assertEqual(settings['sources'], new['sources'])

    def test_the_default_selection_does_not_announce_the_lists_that_are_off_as_new(self):
        view = source_management.build_view(self.catalog, gui.defaults(), {}, {'limit': 1})
        self.assertEqual([item['id'] for item in view['sets'] if item['applied'] or item['new_members']], [])

    def test_unchanged_legacy_default_upgrades_once_and_keeps_pauses(self):
        settings = gui.defaults()
        settings['sources'] = json.loads(BUNDLED.read_text(encoding='utf-8'))
        settings['use_sources'] = False
        settings['source_selection'] = {
            'selected_ids': [f'cur-{index:02d}' for index in range(1, 56)],
            'download_disabled_ids': ['cur-02'], 'custom_sources': [], 'sets': [],
        }
        saved = source_management.write_settings(self.data, settings)
        self.assertIn('new-057', saved['source_selection']['selected_ids'])
        self.assertEqual(saved['source_selection']['download_disabled_ids'], ['cur-02'])
        self.assertFalse(saved['use_sources'])
        self.assertEqual(saved, source_management.read_settings(self.data))
        plans = p.resolve_collect_sources(args_for(self.data))
        self.assertNotIn('cur-02', [item['id'] for item in plans])

    def test_text_edits_reach_collection_without_losing_adapter_or_pauses(self):
        settings = source_catalog.set_disabled(gui.defaults(), ['cur-03'])
        removed = source_catalog.source_by_id(self.catalog, 'cur-04')['legacy_specs'][0]
        settings['sources'].remove(removed)
        settings['sources'].append('socks5 https://mine.example/list.txt')
        settings['sources_edited'] = True
        saved = source_management.write_settings(self.data, settings)
        plans = p.resolve_collect_sources(args_for(self.data))
        by_id = {item['id']: item for item in plans}
        self.assertNotIn('cur-03', by_id)
        self.assertNotIn('cur-04', by_id)
        self.assertIn('cur-03', saved['source_selection']['selected_ids'])
        self.assertEqual(saved['source_selection']['download_disabled_ids'], ['cur-03'])
        self.assertEqual(by_id['new-055']['adapter'],
                         source_catalog.source_by_id(self.catalog, 'new-055')['adapter'])
        own = [item for item in plans if item['id'].startswith('custom-')]
        self.assertEqual(len(own), 1)
        self.assertEqual(own[0]['endpoints'][0]['url'], 'https://mine.example/list.txt')

    def test_the_page_and_the_catalog_read_a_list_the_same_way(self):
        # The page hands the worker one line of text per list. Seven lists lost their reader on the way
        # and silently gave nothing.
        saved = source_management.write_settings(self.data, gui.defaults())
        plans = p._collection_specs(saved['sources'], None)
        catalog = {source['id']: source for source in self.catalog['sources']}
        self.assertEqual({plan.source_id for _, _, plan in plans}, set(saved['source_selection']['selected_ids']))
        for _, url, plan in plans:
            with self.subTest(plan.source_id):
                self.assertEqual(url, catalog[plan.source_id]['data_urls'][0])

    def test_an_older_cached_catalog_does_not_hide_new_bundled_sources(self):
        old = json.loads(source_catalog.bundled_path().read_text(encoding='utf-8'))
        old['revision'] -= 1
        old['sets'] = [item for item in old['sets'] if item['id'] != 'all-supported']
        (self.data / 'source-catalog.json').write_text(json.dumps(old), encoding='utf-8')
        self.assertEqual(p.sources_catalog(self.data)['revision'], self.catalog['revision'])
        app = gui.App.__new__(gui.App)
        app.data = self.data
        app._catalog_cache = None
        self.assertEqual(app.source_document()['revision'], self.catalog['revision'])

    def test_literal_source_profiles_collect_without_executing_code_or_extra_pages(self):
        bodies = {
            'new-011': b'<table id="tbl_proxy_list"><tr><th>IP</th><th>Port</th></tr>'
                       b'<tr><td><script>document.write("11.1.".concat("1.1"))</script></td>'
                       b'<td>8080</td></tr></table>',
            'new-052': b'<ul><li class="proxy"><script>Proxy(\'MTEuMi4yLjI6ODA=\')</script></li>'
                       b'<li class="https">HTTP</li></ul>',
            'new-057': json.dumps({'data': [{'ip': '"11.3.".concat("3.3")', 'port': 80}]}).encode(),
        }
        plans = [source_catalog.source_by_id(self.catalog, source_id) for source_id in bodies]
        by_url = {plan['endpoints'][0]['url']: bodies[plan['id']] for plan in plans}

        @asynccontextmanager
        async def response(client, url, *args, **kwargs):
            yield httpx.Response(200, content=by_url[url], request=httpx.Request('GET', url))

        db = p.open_db(self.data / 'literal.sqlite3')
        try:
            with mock.patch.object(p, '_source_stream', response):
                report = asyncio.run(p.collect(db, plans, [], quiet=True))
            self.assertEqual(len(report['sources']), 3)
            for row in report['sources']:
                self.assertEqual(row['accepted'], 1, row)
                self.assertFalse(row.get('error'), row)
                self.assertEqual(row['pages'], 1)
        finally:
            db.close()

    def test_a_selection_resolves_to_the_chosen_catalog_sources(self):
        self._select_quick()
        values = p.resolve_collect_sources(args_for(self.data))
        self.assertTrue(values, 'выбранный набор обязан дать источники')
        ids = {value.get('id') for value in values if isinstance(value, dict)}
        self.assertEqual(ids, self.quick)
        for value in values:
            self.assertTrue(value['endpoints'], 'у источника должен быть endpoint')
            self.assertNotEqual(value['adapter']['kind'], 'unsupported')

    def test_an_explicit_sources_file_wins_over_the_selection(self):
        self._select_quick()  # noqa: F841 - the point is that the file still wins
        own = self.data / 'mine.json'
        own.write_text(json.dumps(['https://example.invalid/list.txt']), encoding='utf-8')
        values = p.resolve_collect_sources(args_for(self.data, sources=own))
        self.assertEqual(values, ['https://example.invalid/list.txt'])

    def test_no_sources_flag_yields_nothing(self):
        self._select_quick()
        self.assertEqual(p.resolve_collect_sources(args_for(self.data, no_sources=True)), [])

    def test_collect_reports_the_selected_sources(self):
        self._select_quick()
        values = p.resolve_collect_sources(args_for(self.data))

        seen = []
        by_url = {value['endpoints'][0]['url']: value for value in values}

        @asynccontextmanager
        async def source_response(client, url, *args, **kwargs):
            source = by_url[url]
            seen.append(source['id'])
            kind = source['adapter']['kind']
            rows = [{'ip': '11.1.1.1', 'port': 8080, 'protocol': 'http', 'protocols': ['http']}]
            if source['adapter']['config'].get('map_url_keys'):
                rows = {'http': ['11.1.1.1:8080']}
            body = (b'11.1.1.1:8080:Country\n' if source['adapter'].get('legacy_kind') == 'http-fields' else
                    b'11.1.1.1:8080\n' if kind == 'line' else
                    json.dumps({'data': rows, 'page': 1, 'total': 1} if kind == 'page-json' else rows).encode())
            yield httpx.Response(200, content=body, request=httpx.Request('GET', url))

        db = p.open_db(self.data / 'test.sqlite3')
        try:
            with mock.patch.object(p, '_source_stream', source_response):
                report = asyncio.run(p.collect(db, values, [], on_progress=None, quiet=True))
            self.assertEqual([row['source_id'] for row in report['sources'] if not row['accepted']], [])
            self.assertEqual({row[0] for row in db.execute('SELECT DISTINCT source FROM candidate_seen')},
                             self.quick)
        finally:
            db.close()
        self.assertEqual(set(seen), self.quick)
        self.assertEqual({item['source_id'] for item in report['sources']}, self.quick)

    def test_an_explicitly_empty_selection_fetches_nothing(self):
        settings = source_management.read_settings(self.data)
        selection = settings['source_selection']
        selection['selected_ids'] = []
        source_management.write_settings(self.data, settings)
        self.assertEqual(p.resolve_collect_sources(args_for(self.data)), [])

    def test_custom_format_and_name_survive_collection_resolution(self):
        descriptor = source_catalog.custom_source('https://mine.example/list.json', 'json-records')
        settings = source_catalog.migrate_settings({'sources': []})
        settings['source_selection'].update(selected_ids=[descriptor['id']],
                                            custom_sources=[dict(descriptor, name='My list')])
        source_management.write_settings(self.data, settings)
        values = p.resolve_collect_sources(args_for(self.data))
        self.assertEqual(len(values), 1)
        self.assertEqual(values[0]['id'], descriptor['id'])
        self.assertEqual(values[0]['adapter']['kind'], 'json-records')
        self.assertEqual(values[0]['endpoints'][0]['url'], descriptor['url'])
        self.assertEqual(values[0]['name'], 'My list')


class RecordLimitIsReportedAsPartialTest(unittest.TestCase):
    """A list larger than the cap is read up to the cap, and says so."""

    limits = {'max_records': 10, 'max_bytes': 4 * 1024 * 1024, 'max_depth': 8,
              'max_string': 65536, 'max_columns': 32, 'max_nodes': 200000}

    def test_a_long_json_list_is_truncated_not_refused(self):
        body = json.dumps([{'ip': f'11.0.0.{index}', 'port': 8080} for index in range(50)]).encode()
        profile = {'kind': 'json-records', 'profile': 'ip-port-v1', 'config': {'default_protocol': 'http'}}
        parsed = source_adapters.parse_page(body, profile, {'page': 1, 'url': 'https://x.invalid/'},
                                            self.limits)
        self.assertEqual(len(parsed['records']), 10)
        self.assertTrue(parsed.get('truncated'))
        self.assertEqual(parsed.get('reason'), 'SOURCE_RECORD_LIMIT')
        self.assertEqual(parsed['state'], 'partial')

    def test_a_long_text_list_is_truncated_not_refused(self):
        body = '\n'.join(f'11.0.0.{index}:8080' for index in range(50)).encode()
        profile = {'kind': 'line', 'profile': 'http-v1', 'config': {'default_protocol': 'http'}}
        parsed = source_adapters.parse_page(body, profile, {'page': 1, 'url': 'https://x.invalid/'},
                                            self.limits)
        self.assertEqual(len(parsed['records']), 10)
        self.assertTrue(parsed.get('truncated'))

    def test_a_list_under_the_cap_is_complete(self):
        body = json.dumps([{'ip': f'11.0.0.{index}', 'port': 8080} for index in range(3)]).encode()
        profile = {'kind': 'json-records', 'profile': 'ip-port-v1', 'config': {'default_protocol': 'http'}}
        parsed = source_adapters.parse_page(body, profile, {'page': 1, 'url': 'https://x.invalid/'},
                                            self.limits)
        self.assertEqual(parsed['state'], 'complete')
        self.assertIsNone(parsed.get('truncated'))



class NotModifiedServesTheStoredSetTest(unittest.TestCase):
    """304 is not an empty answer: the stored set is still what the source offers."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data = Path(self.temp.name)
        self.hits = 0
        self.body = b'11.0.0.1:8080\n11.0.0.2:3128\n'

    def tearDown(self):
        self.temp.cleanup()

    async def _server(self, reader, writer):
        self.hits += 1
        request = await reader.read(2048)
        if b'If-None-Match' in request or b'If-Modified-Since' in request:
            writer.write(b'HTTP/1.1 304 Not Modified\r\nETag: "abc"\r\n\r\n')
        else:
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nETag: "abc"\r\n'
                         b'Content-Length: %d\r\n\r\n' % len(self.body) + self.body)
        await writer.drain()
        writer.close()

    def test_a_second_run_reports_the_stored_rows_not_zero(self):
        async def scenario():
            server = await asyncio.start_server(self._server, '127.0.0.1', 0)
            url = 'http://127.0.0.1:%d/list.txt' % server.sockets[0].getsockname()[1]
            db = p.open_db(self.data / 't.sqlite3')
            try:
                first = await p.collect(db, [url], [], 30, allow_private_sources=True)
                second = await p.collect(db, [url], [], 30, allow_private_sources=True)
            finally:
                server.close()
                db.close()
            return first['sources'][0], second['sources'][0]

        first, second = asyncio.run(scenario())
        self.assertEqual(first['rows'], 2)
        self.assertEqual(first['http_state'], 'http_2xx_nonempty')
        self.assertFalse(first.get('served_from_cache'))
        self.assertEqual(second['http_state'], 'not_modified')
        self.assertEqual(second['rows'], 2, '304 не должен обнулять данные источника')
        self.assertTrue(second.get('served_from_cache'))
        self.assertIsNotNone(second.get('cache_age_seconds'))
        self.assertEqual(self.hits, 2, 'условный запрос должен уходить ровно один раз за прогон')

if __name__ == '__main__':
    unittest.main()
