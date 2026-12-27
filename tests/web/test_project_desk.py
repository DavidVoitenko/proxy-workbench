"""The page about the project: one invitation after real help, a report without anything private, names of the helpers."""
import json
from pathlib import Path
import re
import runpy
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from proxy_workbench.base import branding, project_sign
from proxy_workbench.reports import issue_report
from proxy_workbench.web import project_desk
from tests.support import web_support
from tests.support.offline_guard import offline_network


ROOT = web_support.ROOT
SCRIPT = (ROOT / 'frontend' / 'app' / 'github.js').read_text(encoding='utf-8')
PAGE = (ROOT / 'frontend' / 'index' / 'github.html').read_text(encoding='utf-8')


class Folder(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app = mock.Mock(data=self.data)

    def file(self):
        return json.loads((self.data / project_desk.STATE_NAME).read_text(encoding='utf-8'))

    def ask(self, action, **fields):
        return project_desk.handler(self.app, dict(action=action, **fields))


class InvitationTests(Folder):
    def test_it_waits_for_the_third_connection_and_the_second_day(self):
        worked = project_desk.worked
        for day, mark, invited in (('2026-12-20', '1', ''), ('2026-12-20', '2', ''), ('2026-12-20', '3', ''), ('2026-12-20', '4', ''),
                                   ('2026-12-21', '5', 'connection')):
            with self.subTest(mark=mark):
                self.assertEqual(worked(self.data, 'connection', mark, today=day)['invite'], invited)

    def test_a_second_day_without_three_connections_is_not_enough(self):
        project_desk.worked(self.data, 'connection', '1', today='2026-12-20')
        self.assertEqual(project_desk.worked(self.data, 'connection', '2', today='2026-12-23')['invite'], '')
        self.assertEqual(project_desk.status(self.data, today='2026-12-24')['invite'], '')
        self.assertEqual(project_desk.worked(self.data, 'connection', '3', today='2026-12-24')['invite'], 'connection')

    def test_the_same_connection_counts_once_however_often_the_page_opens(self):
        for _ in range(5):
            self.ask('worked', kind='connection', mark='1790000000')
        self.assertEqual(self.file()['helped']['connection'], 1)
        # A search in between does not make the old connection a new one.
        self.ask('worked', kind='search', mark='a')
        self.ask('worked', kind='connection', mark='1790000000')
        self.assertEqual((self.file()['helped']['connection'], self.file()['helped']['search']), (1, 1))

    def test_the_page_asks_nobody_whom_the_terminal_would_not_ask(self):
        """A star is public. One rule decides for both, and there nothing is counted either."""
        for clock, asked in (('Asia/Shanghai', ''), ('Asia/Tehran', ''), ('Europe/Berlin', 'search'), ('UTC', 'search')):
            with self.subTest(clock=clock), mock.patch.object(project_sign, '_clock', return_value=clock):
                (self.data / project_desk.STATE_NAME).unlink(missing_ok=True)
                self.ask('worked', kind='search', mark='a')
                self.assertEqual(self.ask('worked', kind='search', mark='b')['invite'], asked)
                self.assertEqual(self.ask('status')['invite'], asked)
                self.assertEqual(bool(asked), project_sign.invited(self.data))
        with mock.patch.object(project_sign, '_clock', return_value='Asia/Tehran'):
            (self.data / project_desk.STATE_NAME).write_text(json.dumps(dict(mode='on')), encoding='utf-8')
            self.ask('worked', kind='search', mark='a')
            self.assertEqual(self.ask('worked', kind='search', mark='b')['invite'], 'search', 'the choice of the person')

    def test_who_only_looks_for_proxies_is_asked_after_the_second_find(self):
        self.assertEqual(self.ask('worked', kind='search', mark='a')['invite'], '')
        self.assertEqual(self.ask('worked', kind='search', mark='b')['invite'], 'search')
        # Somebody who also connects belongs to the other rule.
        self.assertEqual(self.ask('worked', kind='connection', mark='1')['invite'], '')

    def test_one_answer_ends_it_for_good_and_deletes_the_counters(self):
        for number in range(2):
            self.ask('worked', kind='search', mark=str(number))
        self.assertEqual(self.ask('close', what='invite'), dict(ok=True))
        self.assertEqual(self.file(), dict(thanked=True))
        for number in range(9):
            self.assertEqual(self.ask('worked', kind='search', mark=f'n{number}')['invite'], '')
        self.assertEqual(self.ask('status')['invite'], '')
        self.assertEqual(self.file(), dict(thanked=True))

    def test_the_terminal_and_the_page_keep_one_promise(self):
        # `project_sign.thank` of the terminal writes this mark, and the switch of the sign says no to both.
        for state in (dict(thanked=True), dict(mode='off')):
            (self.data / project_desk.STATE_NAME).write_text(json.dumps(dict(state, helped=dict(search=5))), encoding='utf-8')
            self.assertEqual(self.ask('status')['invite'], '')

    def test_a_folder_that_cannot_be_written_never_asks(self):
        with mock.patch.object(project_desk, '_write_json', side_effect=OSError):
            for number in range(5):
                self.assertEqual(self.ask('worked', kind='search', mark=str(number))['invite'], '')

    def test_a_file_that_cannot_be_read_counts_as_a_no(self):
        # The answer may stand in it. The terminal reads it the same way.
        path = self.data / project_desk.STATE_NAME
        for text in ('', '[]', '{"thanked": tr', '\0'):
            with self.subTest(text=text):
                path.write_text(text, encoding='utf-8')
                project_desk.arrive(self.data)
                for number in range(5):
                    self.assertEqual(self.ask('worked', kind='search', mark=str(number))['invite'], '')
                self.assertEqual((self.file()['mode'], 'helped' in self.file()), ('off', False))
        path.unlink()
        path.mkdir()                    # Stands for every reason why the system does not give the file.
        self.assertEqual(self.ask('worked', kind='search', mark='9'), dict(ok=True, invite=''))

    def test_after_an_answer_in_the_terminal_the_counters_go_too(self):
        self.ask('worked', kind='search', mark='1')
        (self.data / project_desk.STATE_NAME).write_text(json.dumps(dict(self.file(), thanked=True)), encoding='utf-8')
        self.ask('status')
        self.assertEqual(self.file(), dict(thanked=True))

    def test_a_damaged_file_is_an_empty_one(self):
        path = self.data / project_desk.STATE_NAME
        for text in ('', '[]', '{"helped": 7}', '{"helped": {"connection": -4, "search": true, "days": "9", "day": 3, "last_search": null}}', '\0'):
            with self.subTest(text=text):
                path.write_text(text, encoding='utf-8')
                self.assertEqual(self.ask('status')['invite'], '')
                self.assertTrue(self.ask('worked', kind='search', mark='1')['ok'])


class UpdateTests(Folder):
    def news(self):
        project_desk.arrive(self.data)
        return self.ask('status')['updated']

    def test_a_new_folder_has_no_news(self):
        self.assertIs(self.news(), False)
        self.assertEqual(self.file()['version'], branding.PRODUCT_VERSION)

    def test_a_folder_of_the_terminal_has_no_news(self):
        (self.data / 'proxies.sqlite3').touch()
        self.assertIs(self.news(), False)

    def test_a_folder_of_an_earlier_version_tells_once(self):
        (self.data / 'gui-instance.lock').touch()
        self.assertIs(self.news(), True)
        self.assertIs(self.news(), True)            # Nobody has seen it yet.
        self.ask('close', what='update')
        self.assertIs(self.news(), False)

    def test_only_a_newer_version_is_news(self):
        for before, news in (('3.9.9', True), (branding.PRODUCT_VERSION, False), ('999.0.0', False), ('nonsense', False)):
            with self.subTest(before=before):
                (self.data / project_desk.STATE_NAME).write_text(json.dumps(dict(version=before, thanked=True)), encoding='utf-8')
                self.assertIs(self.news(), news)
                self.assertIs(self.file()['thanked'], True)

    def test_the_application_looks_before_it_makes_its_own_files(self):
        server = web_support.ServerFixture(self.data)
        self.addCleanup(server.close)
        reply = server.client.post('/api/project', json=dict(action='status')).json()
        self.assertEqual((reply['updated'], reply['invite'], reply['version']), (False, '', branding.PRODUCT_VERSION))
        self.assertEqual(server.client.post('/api/project', json=dict(action='status'), headers={'X-Workbench-Token': ''}).status_code, 403)


class ReportTests(Folder):
    def test_the_form_and_the_text_say_the_same_and_nothing_private(self):
        self.app._diagnostic_report.side_effect = AssertionError('a connection needs no counts of proxies')
        reply = self.ask('problem', area='main', codes=['no_working_nodes', 'timeout'])
        address = urlsplit(reply['url'])
        fields = {key: value for key, [value] in parse_qs(address.query, strict_parsing=True).items()}
        self.assertEqual((address.scheme, address.netloc, address.path), ('https', 'github.com', '/DavidVoitenko/proxy-workbench/issues/new'))
        self.assertEqual(fields['logs'], reply['text'])
        self.assertEqual(fields['title'], 'Connection: no_working_nodes')
        self.assertEqual(set(fields), {'template', 'title', 'version', 'system', 'logs'})
        lines = reply['text'].splitlines()
        self.assertEqual([line.partition(':')[0] for line in lines[:5]], [f'Proxy Workbench {branding.PRODUCT_VERSION}', 'System', 'Python', 'Place', 'Code'])
        self.assertNotIn(str(self.data), reply['text'])

    def test_every_filled_field_exists_in_the_form(self):
        form = (ROOT / '.github' / 'ISSUE_TEMPLATE' / issue_report.FORM).read_text(encoding='utf-8')
        ids = set(re.findall(r'^    id: (\w+)$', form, re.M))
        query = parse_qs(urlsplit(self.ask('problem', area='main', codes=['timeout'])['url']).query)
        self.assertLessEqual(set(query) - {'template', 'title'}, ids)
        for system, machine in (('darwin', 'arm64'), ('darwin', 'x86_64'), ('win32', 'AMD64'), ('win32', 'ARM64'), ('linux', 'x86_64'), ('sunos5', 'sparc')):
            with mock.patch.object(issue_report.sys, 'platform', system), mock.patch.object(issue_report.platform, 'machine', return_value=machine):
                self.assertIn(f'        - {issue_report._system()}\n', form)

    def test_text_that_is_no_code_is_refused(self):
        for codes in (['192.0.2.7'], ['host.example.org'], ['vless://key'], ['two words'], ['x' * 65], [7], 'timeout', ['a'] * 7, None):
            with self.subTest(codes=codes):
                self.assertEqual(self.ask('problem', area='main', codes=codes), dict(ok=False, code='invalid_request'))
        reply = self.ask('problem', area='https://192.0.2.7/', codes=[])
        self.assertIn('Place: Page', reply['text'])
        self.assertNotIn('192.0.2.7', json.dumps(reply))

    def test_requests_are_closed(self):
        for payload in (None, [], {}, dict(action='status', x=1), dict(action='worked', kind='star', mark='1'), dict(action='worked', kind='search', mark='a b'),
                        dict(action='close', what='thanked'), dict(action='about', url='x'), dict(action='star')):
            with self.subTest(payload=payload):
                self.assertEqual(project_desk.handler(self.app, payload), dict(ok=False, code='invalid_request'))


class PeopleTests(unittest.TestCase):
    def test_the_file_holds_names_only_and_belongs_to_this_version(self):
        found = json.loads(project_desk.PEOPLE.read_text(encoding='utf-8'))
        self.assertEqual(set(found), {'version', 'people', 'here'})
        self.assertEqual(found['version'], branding.PRODUCT_VERSION)
        self.assertEqual(found['people'], sorted(set(found['people']), key=str.lower))
        self.assertLessEqual(set(found['here']), set(found['people']))
        self.assertEqual(project_desk.people(), dict(people=found['people'], here=found['here']))
        self.assertIn('"contributors.json"', (ROOT / 'pyproject.toml').read_text(encoding='utf-8'))

    def test_names_of_another_version_are_not_thanked_for_this_one(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'contributors.json'
            path.write_text(json.dumps(dict(version='1.0.0', people=['ada', '<b>', 5], here=['ada'])), encoding='utf-8')
            with mock.patch.object(project_desk, 'PEOPLE', path):
                self.assertEqual(project_desk.people(), dict(people=['ada'], here=[]))
            with mock.patch.object(project_desk, 'PEOPLE', path.with_name('missing')):
                self.assertEqual(project_desk.people(), dict(people=[], here=[]))

    def test_robots_the_owner_and_old_work_are_left_out(self):
        tool = runpy.run_path(str(ROOT / 'packaging' / 'contributors.py'))
        user = lambda name, kind='User': dict(login=name, type=kind)                    # noqa: E731
        change = lambda who, day: dict(user=who, merged_at=day)                         # noqa: E731
        answers = {'releases?per_page=100': [dict(draft=False, prerelease=False, tag_name='v1.0.0', published_at='2026-01-02'),
                                             dict(draft=True, prerelease=False, tag_name='v9', published_at='2027-01-01')],
                   'contributors?per_page=100&page=1': [user('zoe'), user('DavidVoitenko'), user('claude'), user('dependabot[bot]', 'Bot')],
                   'pulls?state=closed&per_page=100&page=1': [change(user('Ada'), '2026-01-03'), change(user('bob'), '2026-01-01'),
                                                              change(user('eve'), None), change(None, '2026-01-03')]}
        self.assertEqual(tool['collect'](answers.__getitem__, lambda: (set(), set())), dict(version=branding.PRODUCT_VERSION, people=['Ada', 'bob', 'zoe'], here=['Ada']))
        # Somebody added by hand is named, and somebody who does not want it is named nowhere.
        self.assertEqual(tool['collect'](answers.__getitem__, lambda: ({'carl'}, {'ada'})), dict(version=branding.PRODUCT_VERSION, people=['bob', 'carl', 'zoe'], here=[]))


class PageTests(unittest.TestCase):
    def test_every_address_belongs_to_the_project(self):
        self.assertIn(f"const GITHUB_PROJECT = '{branding.PROJECT_URL}';", SCRIPT)
        self.assertEqual(set(re.findall(r'https?://[^\'"`\s<]+', SCRIPT + PAGE)), {branding.PROJECT_URL, 'https://github.com/', 'https://t.me/'})

    def test_every_form_that_is_opened_exists(self):
        folder = ROOT / '.github' / 'ISSUE_TEMPLATE'
        wanted = set(re.findall(r'template=([\w-]+\.yml)', SCRIPT))
        self.assertTrue((folder / issue_report.FORM).exists())
        if not (folder / 'list.yml').exists():
            self.skipTest('the short forms come with the branch quality/github-repo')
        self.assertEqual([name for name in wanted if not (folder / name).exists()], [])

    def test_nothing_votes_or_sends_by_itself(self):
        # The page opens addresses in the browser. It never talks to GitHub and never opens a window without a click.
        for word in ('fetch(', 'XMLHttpRequest', 'sendBeacon', 'window.open', 'api.github.com', 'WebSocket', 'localStorage', 'sessionStorage'):
            self.assertNotIn(word, SCRIPT)
        source = Path(project_desk.__file__).read_text(encoding='utf-8')
        for word in ('httpx', 'urllib', 'socket', 'http.client'):
            self.assertNotIn(word, source)

    def test_the_code_leads_to_github(self):
        from proxy_workbench.unblock.sharing import share
        self.assertEqual(project_desk.about()['qr_svg'], share.qr_svg(branding.PROJECT_URL))

    def test_every_word_exists_in_both_languages(self):
        catalogs = runpy.run_path(str(ROOT / 'packaging' / 'locale_coverage.py'))['catalogs'](ROOT / 'proxy_workbench' / 'ui')
        used = set(re.findall(r'data-i18n(?:-[a-z-]+)?="([\w.]+)"', PAGE)) | {'workspace.github.' + key for key in re.findall(r"projectWords\('(\w+)'", SCRIPT)}
        for language in ('en', 'ru'):
            words = catalogs[language][0]
            self.assertEqual([key for key in used if not words.get(key, '').strip()], [])
        self.assertIn('ё', catalogs['ru'][0]['workspace.github.inviteTell'])


if __name__ == '__main__':
    unittest.main()
