"""The page of the project on GitHub: reports of networks, first tasks, opening posts, thanks and settings."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
from runpy import run_path
import unittest
from unittest import mock

from proxy_workbench.unblock.diagnosis import field_report


ROOT = Path(__file__).resolve().parents[3]
COMMUNITY = ROOT / 'packaging' / 'community'
FORMS = ROOT / '.github' / 'ISSUE_TEMPLATE'
WORKFLOWS = ROOT / '.github' / 'workflows'
WORKS = run_path(str(COMMUNITY / 'where_it_works.py'))
SETUP = run_path(str(COMMUNITY / 'setup_github.py'))
THANKS = run_path(str(COMMUNITY / 'thanks.py'))
NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
QUESTIONS = WORKS['questions']()
#: The labels that every repository on GitHub has from the start.
USUAL = {'bug', 'enhancement', 'question', 'invalid', 'duplicate', 'wontfix'}


def answer(country='Kenya', network='Mobile internet', result='Yes', way='Without a server'):
    """The page as GitHub writes it from the filled form."""
    given = dict(country=country, network=network, result=result, way=way)
    parts = [f'### {label}\n\n{next(choice for choice in choices if choice.partition(" / ")[0] == given[name])}'
             for name, (label, choices) in QUESTIONS.items()]
    return '\n\n'.join([*parts, '### Before you send / Перед отправкой\n\n- [X] I know …'])


def issue(number, body, person=None, days=1, labels=()):
    return dict(number=number, body=body, author=dict(login=person or f'person{number}'), labels=[dict(name=name) for name in labels],
                createdAt=(NOW - timedelta(days=days)).isoformat().replace('+00:00', 'Z'))


def count(issues):
    return WORKS['count'](issues, now=NOW)


class NetworkReports(unittest.TestCase):
    def test_a_number_needs_five_people(self):
        four = [issue(number, answer()) for number in range(4)]
        self.assertEqual(count(four)[0], dict(updated=None, rows=[]))
        table, summary = count([*four, issue(9, answer(result='No', way='Nothing'))])
        # Four people name a way, so the way itself stays hidden.
        self.assertEqual(table, dict(updated='2026-12-23', rows=[dict(country='Kenya', mobile=[4, 5], way=None)]))
        self.assertEqual(summary['people'], 5)
        table, _ = count([issue(number, answer(way='Free proxy')) for number in range(6)])
        self.assertEqual(table['rows'], [dict(country='Kenya', mobile=[6, 6], way='server')])

    def test_one_person_is_one_voice_and_the_newest_answer_counts(self):
        many = [issue(number, answer(), 'Same') for number in range(20)]
        self.assertEqual(count(many)[0]['rows'], [])
        others = [issue(100 + number, answer()) for number in range(4)]
        changed = issue(200, answer(result='No', way='Nothing'), 'same')
        self.assertEqual(count([changed, *many, *others])[0]['rows'][0]['mobile'], [4, 5])

    def test_what_does_not_count(self):
        good = [issue(number, answer()) for number in range(4)]
        for bad in (issue(9, answer(), labels=['invalid']), issue(9, answer(), days=57), issue(9, answer(country='Another country')),
                    issue(9, answer().replace('Kenya / Кения', 'Atlantis')), issue(9, 'It works, trust me'), issue(9, ''),
                    issue(9, answer(network='Work, school or a public network'))):
            with self.subTest(body=bad['body'][:80], labels=bad['labels']):
                self.assertEqual(count([*good, bad])[0]['rows'], [])

    def test_the_text_of_the_app_is_read_too(self):
        tries = [field_report.Attempt('desync:split', 1, 1), field_report.Attempt('hysteria2', 1, 1)]
        for operator, country in (('kz-kcell', 'Kazakhstan'), ('vn-other', 'Vietnam')):
            body = field_report.text_of(field_report.build(tries, operator=operator, network='home', now=NOW), now=NOW)
            rows = count([issue(number, body.replace('\n', '\r\n')) for number in range(5)])[0]['rows']
            self.assertEqual(rows, [dict(country=country, home=[5, 5], way='direct')])

    def test_nothing_of_a_person_reaches_the_table(self):
        marked = answer() + '\n\n### Extra\n\nmy address is 203.0.113.7'
        table, summary = count([issue(number, marked, f'secret-name-{number}') for number in range(5)])
        self.assertEqual(table['rows'][0]['mobile'], [5, 5])
        self.assertNotRegex(json.dumps([table, summary]), r'secret-name|203\.0')

    def test_the_form_and_the_counter_know_the_same_answers(self):
        self.assertEqual(list(QUESTIONS), ['country', 'network', 'result', 'way'])
        halves = {name: {choice.partition(' / ')[0] for choice in choices} for name, (_, choices) in QUESTIONS.items()}
        self.assertEqual((halves['network'], halves['result'], halves['way']), (set(WORKS['NETWORKS']), set(WORKS['RESULTS']), set(WORKS['WAYS'])))
        self.assertLessEqual(set(field_report.COUNTRIES.values()), halves['country'])
        self.assertIn(WORKS['NOWHERE'], halves['country'])
        names = list(run_path(str(COMMUNITY / 'report_form.py'))['countries']().items())
        self.assertEqual(len({name for name, _ in names}), len({name for _, name in names}))
        text = (FORMS / 'where-it-works.yml').read_text(encoding='utf-8')
        # Choices only: there is no field in which somebody could write an address.
        self.assertNotRegex(text, r'type: (input|textarea)')
        self.assertIn('required: true', text.split('id: public')[1])

    def test_site_payload_and_write_enforce_five_people(self):
        import tempfile

        raw_table = {
            'updated': '2026-12-23',
            'rows': [
                {'country': 'Kenya', 'mobile': [4, 5], 'way': 'direct'},
                {'country': 'Peru', 'mobile': [2, 4], 'home': [3, 4], 'way': 'server'},
                {'country': 'Germany', 'mobile': [True, 6], 'way': 'server'},
                {'country': 'Japan', 'home': [5, 7], 'way': 'bogus'},
            ],
        }
        payload = WORKS['site_payload'](raw_table)
        self.assertEqual(payload['updated'], '2026-12-23')
        self.assertEqual(payload['rows'], [
            {'country': 'Kenya', 'country_ru': 'Кения', 'mobile': [4, 5], 'way': 'direct'},
            {'country': 'Japan', 'country_ru': 'Япония', 'home': [5, 7], 'way': None},
        ])
        self.assertEqual(WORKS['site_payload']({'updated': '2026-12-23', 'rows': []}), {'updated': None, 'rows': []})

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reports = root / 'reports.json'
            out_readme = root / 'readme-works.json'
            out_site = root / 'site-works.json'
            issues = [issue(number, answer(country='Kenya', way='Free proxy')) for number in range(5)]
            reports.write_text(json.dumps(issues), encoding='utf-8')
            WORKS['main']([str(reports), '--write', '--out', str(out_readme), '--site-out', str(out_site)])
            site_doc = json.loads(out_site.read_text(encoding='utf-8'))
            self.assertEqual(len(site_doc['rows']), 1)
            self.assertEqual(site_doc['rows'][0]['country_ru'], 'Кения')
            self.assertEqual(site_doc['rows'][0]['mobile'], [5, 5])
            self.assertEqual(site_doc['rows'][0]['way'], 'server')

            # A new run with identical rows leaves existing files untouched.
            out_site.write_text(json.dumps({'updated': '2026-01-01', 'rows': site_doc['rows']}), encoding='utf-8')
            WORKS['main']([str(reports), '--write', '--out', str(out_readme), '--site-out', str(out_site)])
            self.assertEqual(json.loads(out_site.read_text(encoding='utf-8'))['updated'], '2026-01-01')

        works_wf = (WORKFLOWS / 'where-it-works.yml').read_text(encoding='utf-8')
        self.assertIn('docs/works.json', works_wf)
        self.assertIn('docs/networks.json', works_wf)

    def test_count_operators_thresholds_dedup_and_safety(self):
        def app_issue(number, *lines, operator='ru-mts', region=None, network='mobile',
                      person=None, days=1, labels=(), extra=''):
            tries = [field_report.Attempt(m, w, t, lat, f's{idx}') for idx, (m, w, t, lat) in enumerate(lines)]
            body = field_report.text_of(
                field_report.build(tries, operator=operator, region=region, network=network, whitelist=False, now=NOW),
                now=NOW,
            ) + extra
            return issue(number, body, person=person or f'user{number}', days=days, labels=labels)

        # Fewer than 5 people -> empty.
        four = [app_issue(n, ('reality_tcp', 1, 1, 120)) for n in range(4)]
        payload, op_summary = WORKS['count_operators'](four, now=NOW)
        self.assertEqual(payload['rows'], [])
        self.assertIsNone(payload['updated'])
        self.assertEqual(op_summary['cells'], 0)

        # 5 people with duplicate from one sender (newest overrides older).
        five_plus_dup = [
            *four,
            app_issue(10, ('reality_tcp', 1, 1, 120), person='dup-person'),
            app_issue(11, ('reality_tcp', 0, 1, None), person='DUP-PERSON'),  # overrides #10
            issue(12, answer(), person='short-form-person'),
            app_issue(13, ('reality_tcp', 1, 1, 120), labels=['invalid']),
            app_issue(14, ('reality_tcp', 1, 1, 120), days=90),
            app_issue(15, ('reality_tcp', 1, 1, 120), extra='secret 203.0.113.5 <script>alert(1)</script>'),
        ]
        payload, op_summary = WORKS['count_operators'](five_plus_dup, now=NOW)
        self.assertEqual(payload['updated'], '2026-12-23')
        self.assertEqual(len(payload['rows']), 2)  # country-wide + ru-mts
        mts_row = next(r for r in payload['rows'] if r['operator'] == 'ru-mts')
        self.assertEqual(mts_row['works'], 4)
        self.assertEqual(mts_row['fails'], 1)
        self.assertEqual(mts_row['reports'], 5)
        self.assertEqual(mts_row['status'], 'works')
        self.assertTrue(mts_row['few'])
        serialized = json.dumps([payload, op_summary])
        self.assertNotRegex(serialized, r'dup-person|203\.0\.113\.5|<script>|user10|short-form-person')

        # 20 people -> few=False.
        twenty = [app_issue(100 + n, ('hysteria2', 1, 1, 80), operator='kz-kcell', network='home') for n in range(20)]
        payload20, _ = WORKS['count_operators'](twenty, now=NOW)
        kcell = next(r for r in payload20['rows'] if r['operator'] == 'kz-kcell')
        self.assertEqual(kcell['reports'], 20)
        self.assertFalse(kcell['few'])

    def test_count_operators_keeps_last_works_and_drops_outliers(self):
        old_week = field_report.week_of(NOW - timedelta(weeks=2))
        now_week = field_report.week_of(NOW)
        issues = []
        for n in range(6):
            r = field_report.build([field_report.Attempt('turn', 0, 1), field_report.Attempt('hysteria2', 0, 1),
                                    field_report.Attempt('reality_tcp', 0, 1)],
                                   operator='tr-turkcell', network='mobile', now=NOW - timedelta(weeks=0))
            issues.append(issue(n, field_report.text_of(r, now=NOW), person=f'fail{n}'))
        # One outlier claiming everything works should be dropped.
        outlier_r = field_report.build([field_report.Attempt('turn', 1, 1), field_report.Attempt('hysteria2', 1, 1),
                                        field_report.Attempt('reality_tcp', 1, 1)],
                                       operator='tr-turkcell', network='mobile', now=NOW)
        issues.append(issue(50, field_report.text_of(outlier_r, now=NOW), person='outlier'))
        # Another operator with earlier success and newer failure.
        for n in range(5):
            r = field_report.build([field_report.Attempt('ws_cdn', 1, 1, 150)],
                                   operator='ir-irancell', network='mobile', now=NOW - timedelta(weeks=2))
            issues.append(issue(100 + n, field_report.text_of(r, now=NOW - timedelta(weeks=2)), person=f'early{n}', days=14))
        for n in range(2):
            r = field_report.build([field_report.Attempt('ws_cdn', 0, 1)],
                                   operator='ir-irancell', network='mobile', now=NOW)
            issues.append(issue(200 + n, field_report.text_of(r, now=NOW), person=f'late{n}', days=1))

        payload, op_summary = WORKS['count_operators'](issues, now=NOW)
        self.assertEqual(op_summary['skipped'].get('outlier'), 1)
        turk = next(r for r in payload['rows'] if r['operator'] == 'tr-turkcell' and r['method'] == 'turn')
        self.assertEqual((turk['works'], turk['fails'], turk['status']), (0, 6, 'fails'))
        ws = next(r for r in payload['rows'] if r['operator'] == 'ir-irancell' and r['method'] == 'ws_cdn')
        self.assertEqual((ws['first'], ws['last_works'], ws['last']), (old_week, old_week, now_week))

    def test_networks_payload_rejects_hostile_rows_and_caps(self):
        base = dict(country='ru', operator='ru-mts', region=None, network='mobile', whitelist='off',
                    method='reality_tcp', works=5, unstable=0, fails=0, latency='fast',
                    first='2026-W50', last='2026-W52', last_works='2026-W52')
        bad_rows = [
            'not-a-dict',
            {**base, 'country': 'xx'},
            {**base, 'operator': 'ru-other'},
            {**base, 'operator': 'ir-irancell'},
            {**base, 'operator': None, 'region': 'ru-volga'},
            {**base, 'region': 'ir-1'},
            {**base, 'network': 'wifi'},
            {**base, 'whitelist': 'maybe'},
            {**base, 'method': 'custom'},
            {**base, 'works': True},
            {**base, 'works': 4},
            {**base, 'latency': 'turbo'},
            {**base, 'first': '2026-W53', 'last': '2026-W52'},
            {**base, 'works': 0, 'fails': 5, 'last_works': '2026-W52'},
            {**base, 'last_works': None},
        ]
        payload = WORKS['networks_payload']({'updated': '2026-12-23', 'rows': [base, *bad_rows]})
        self.assertEqual(len(payload['rows']), 1)
        self.assertEqual(payload['rows'][0]['operator'], 'ru-mts')

        many_rows = [
            {**base, 'method': method}
            for method in field_report.METHODS[:4]
        ]
        capped = WORKS['networks_payload']({'updated': '2026-12-23', 'rows': many_rows}, max_rows=2)
        self.assertEqual(len(capped['rows']), 2)

    def test_main_writes_networks_out_and_skips_date_only_churn(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reports = root / 'reports.json'
            out_readme = root / 'readme-works.json'
            out_site = root / 'site-works.json'
            out_net = root / 'networks.json'
            now_dt = datetime.now(timezone.utc)
            items = []
            for n in range(5):
                r = field_report.build([field_report.Attempt('reality_tcp', 1, 1, 100)],
                                       operator='ru-mts', network='mobile', now=now_dt)
                items.append(dict(
                    number=n + 1,
                    author=dict(login=f'person{n}'),
                    labels=[dict(name='network report')],
                    createdAt=(now_dt - timedelta(days=1)).isoformat().replace('+00:00', 'Z'),
                    body=field_report.text_of(r, now=now_dt),
                ))
            reports.write_text(json.dumps(items), encoding='utf-8')
            WORKS['main']([str(reports), '--write', '--out', str(out_readme),
                           '--site-out', str(out_site), '--networks-out', str(out_net)])
            net_doc = json.loads(out_net.read_text(encoding='utf-8'))
            self.assertEqual(net_doc['schema'], 1)
            self.assertEqual(len(net_doc['rows']), 2)

            # A new run with identical rows leaves existing updated date untouched.
            net_doc['updated'] = '2026-01-01'
            out_net.write_text(json.dumps(net_doc), encoding='utf-8')
            WORKS['main']([str(reports), '--write', '--out', str(out_readme),
                           '--site-out', str(out_site), '--networks-out', str(out_net)])
            self.assertEqual(json.loads(out_net.read_text(encoding='utf-8'))['updated'], '2026-01-01')

            # Oversized input file is rejected before parsing.
            with mock.patch.dict(WORKS['main'].__globals__, MAX_INPUT_BYTES=16):
                with self.assertRaises(ValueError):
                    WORKS['main']([str(reports), '--write', '--out', str(out_readme),
                                   '--site-out', str(out_site), '--networks-out', str(out_net)])


class Page(unittest.TestCase):
    def test_first_tasks_are_complete_and_name_real_files(self):
        tasks = SETUP['tasks']()
        self.assertEqual(len({task['title'] for task in tasks}), len(tasks))
        self.assertGreaterEqual(len(tasks), 25)
        labels = set(SETUP['table']('labels.json'))
        for task in tasks:
            with self.subTest(task=task['title']):
                self.assertLessEqual(set(task['labels']), labels)
                for part in ('**File', '**Steps**\n1. ', '**Check:**', 'CONTRIBUTING.md'):
                    self.assertIn(part, task['body'])
                files = next(line for line in task['body'].split('\n') if line.startswith('**File'))
                if 'a new' not in files and 'packaging/nix' not in files:
                    for name in re.findall(r'`((?:docs|proxy_workbench|tests|native|packaging)/[\w./-]+)`', files):
                        self.assertTrue((ROOT / name).exists() or 'corporate' in name or 'gallery' in name, name)

    def test_opening_posts_stand_in_known_categories_and_in_two_languages(self):
        categories = SETUP['table']('categories.json')
        for slug, title, text in SETUP['posts']():
            with self.subTest(title=title):
                self.assertIn(slug, categories)
                self.assertIn('\n---\n', text)
                self.assertRegex(text.split('\n---\n')[-1], r'[а-яё]{4}')
        for path in (ROOT / '.github/DISCUSSION_TEMPLATE').glob('*.yml'):
            self.assertIn(path.stem, categories)

    def test_labels_of_the_forms_exist_and_fit(self):
        labels = SETUP['table']('labels.json')
        for path in FORMS.glob('*.yml'):
            for group in re.findall(r'^labels: \[(.+)\]$', path.read_text(encoding='utf-8'), re.MULTILINE):
                self.assertLessEqual(set(json.loads(f'[{group}]')), {*labels, *USUAL}, path.name)
        for name, (color, words) in labels.items():
            self.assertRegex(color, r'^[0-9a-f]{6}$', name)
            self.assertLessEqual(len(words), 100, name)

    def test_nothing_is_offered_for_a_star(self):
        texts = [*COMMUNITY.glob('*.md'), *FORMS.glob('*.yml'), *(ROOT / '.github/DISCUSSION_TEMPLATE').glob('*.yml'),
                 ROOT / 'packaging/readme/en.yml', ROOT / 'packaging/readme/ru.yml']
        for path in texts:
            for line in path.read_text(encoding='utf-8').splitlines():
                if re.search(r'\bstar\b|звезд', line, re.IGNORECASE):
                    self.assertNotRegex(line.lower(), r'reward|unlock|bonus|prize|in return|награ|бонус|приз|взамен|откро[ею]т функц', path.name)

    def test_showing_what_is_missing_writes_nothing(self):
        calls = []

        def gh(*args, body=None):
            calls.append((args, body))
            if args[0] == 'graphql':
                return json.dumps(dict(data=dict(repository=dict(id='R', discussionCategories=dict(nodes=[]), discussions=dict(nodes=[])))))
            return ''

        main = SETUP['main']
        with mock.patch.dict(main.__globals__, gh=gh), mock.patch('builtins.print'):
            self.assertEqual(main([]), 0)
        self.assertTrue(calls)
        for args, body in calls:
            self.assertNotIn('-X', args)
            self.assertNotIn('mutation', json.dumps(body))

    def test_the_card_and_the_settings_say_the_same(self):
        card = run_path(str(ROOT / 'packaging/readme/build.py'))['load']('repository.yml')
        settings = json.loads((ROOT / '.github/repo-settings.json').read_text(encoding='utf-8'))
        self.assertEqual((settings['description'], settings['topics']), (card['description'], card['topics']))

    def test_the_two_quiet_workflows_run_nothing_that_a_stranger_wrote(self):
        welcome = (WORKFLOWS / 'welcome.yml').read_text(encoding='utf-8')
        self.assertNotRegex(welcome, r'checkout|contents: write|\.title|\.body|head\.ref')
        works = (WORKFLOWS / 'where-it-works.yml').read_text(encoding='utf-8')
        receive = works[works.index('  receive:'):works.index('  count:')]
        self.assertNotRegex(receive, r'checkout|contents: write|issue\.body')
        # The form has promised that the page closes by itself, whatever title a person gives it.
        self.assertIn("contains(github.event.issue.labels.*.name, 'network report')", receive)
        self.assertIn('labels: ["network report"]', (FORMS / 'where-it-works.yml').read_text(encoding='utf-8'))
        for text in (welcome, works):
            for command in text.split('run: |')[1:]:
                self.assertNotIn('${{', command.split('\n      - ')[0].split('\n  count:')[0])

    @unittest.skipIf(os.name == 'nt', 'the workflow runs on Linux')
    def test_a_merge_during_the_weekly_count_does_not_lose_it(self):
        import subprocess
        import tempfile
        from textwrap import dedent

        works = (WORKFLOWS / 'where-it-works.yml').read_text(encoding='utf-8')
        step = dedent(works.split('- name: Commit when something has changed\n', 1)[1].split('run: |\n', 1)[1])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            env = {**os.environ, 'HOME': folder, 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1',
                   **{f'GIT_{who}_{what}': 'demo@example.org' for who in ('AUTHOR', 'COMMITTER') for what in ('NAME', 'EMAIL')}}

            def git(*args, cwd=root / 'person'):
                return subprocess.run(['git', *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout

            git('init', '-q', '--bare', '-b', 'main', 'origin', cwd=root)
            git('clone', '-q', 'origin', 'person', cwd=root)
            git('checkout', '-q', '-B', 'main')
            table = root / 'person/docs/works.json'
            for path in ('README.md', 'docs/works.json', 'docs/networks.json', 'docs/readme/README.ru.md',
                         'packaging/readme/works.json', 'packaging/readme/people.json', 'program.py'):
                (root / 'person' / path).parent.mkdir(parents=True, exist_ok=True)
                (root / 'person' / path).write_text('old\n', encoding='utf-8')
            git('add', '.')
            git('commit', '-qm', 'base')
            git('push', '-q', 'origin', 'main')
            for number, (path, code) in enumerate((('program.py', 0), ('docs/works.json', 1))):
                with self.subTest(merged=path):
                    robot = root / f'robot{number}'
                    git('clone', '-q', '--depth', '1', (root / 'origin').as_uri(), robot.name, cwd=root)
                    (robot / 'docs/works.json').write_text(f'counted {number}\n', encoding='utf-8')
                    (root / 'person' / path).write_text(f'merged {number}\n', encoding='utf-8')
                    git('commit', '-qam', 'merged in the meantime')
                    git('push', '-q', 'origin', 'main')
                    done = subprocess.run(['bash', '-e', '-c', step], cwd=robot, env=env, capture_output=True, text=True)
                    self.assertEqual(done.returncode != 0, bool(code), done.stderr)
                    git('pull', '-q', 'origin', 'main')
                    # Two changes of the same lines are left to a person, and nothing of the merge is lost.
                    self.assertEqual(table.read_text(encoding='utf-8'), 'merged 1\n' if code else 'counted 0\n')
                    self.assertEqual((root / 'person/program.py').read_text(encoding='utf-8'), 'merged 0\n')

    @unittest.skipIf(os.name == 'nt', 'the workflow runs on Linux, and Windows starts no script without an ending')
    def test_welcome_runs_on_schedule_and_comments_only_once_for_first_time_people(self):
        import os
        import subprocess
        import tempfile
        from textwrap import dedent

        welcome = (WORKFLOWS / 'welcome.yml').read_text(encoding='utf-8')
        self.assertNotIn('pull_request_target', welcome)
        self.assertIn('\n  schedule:\n', welcome)
        self.assertIn('pull-requests: write', welcome)
        script = dedent(welcome.split('        shell: python\n        run: |\n', 1)[1])

        pulls = [
            dict(number=10, user=dict(login='newcomer', type='User'), author_association='FIRST_TIME_CONTRIBUTOR'),
            dict(number=11, user=dict(login='bot[bot]', type='Bot'), author_association='FIRST_TIME_CONTRIBUTOR'),
            dict(number=12, user=dict(login='owner', type='User'), author_association='OWNER'),
            dict(number=13, user=dict(login='already', type='User'), author_association='FIRST_TIMER'),
            dict(number=14, user=dict(login='second', type='User'), author_association='NONE'),
        ]
        comments = {
            '10': [],
            '13': [dict(user=dict(login='github-actions[bot]'))],
            '14': [],
        }
        authored = {
            'newcomer': [dict(number=10)],
            'already': [dict(number=13)],
            'second': [dict(number=14), dict(number=2)],
        }
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / 'state.json'
            posted = Path(folder) / 'posted.json'
            state.write_text(json.dumps(dict(pulls=pulls, comments=comments, authored=authored)), encoding='utf-8')
            posted.write_text('[]', encoding='utf-8')
            stub = Path(folder) / 'gh'
            stub.write_text(dedent(f'''\
                #!/usr/bin/env python3
                import json, pathlib, sys
                state = json.loads(pathlib.Path({str(state)!r}).read_text(encoding='utf-8'))
                args = sys.argv[1:]
                if args[:3] == ['api', '--paginate', '--slurp']:
                    endpoint = args[3]
                    if '/pulls?' in endpoint:
                        print(json.dumps([state['pulls']]))
                    else:
                        number = endpoint.split('/issues/', 1)[1].split('/', 1)[0]
                        print(json.dumps([state['comments'].get(number, [])]))
                elif args[:2] == ['pr', 'list']:
                    author = args[args.index('--author') + 1]
                    print(json.dumps(state['authored'].get(author, [])))
                elif args[:2] == ['pr', 'comment']:
                    rows = json.loads(pathlib.Path({str(posted)!r}).read_text(encoding='utf-8'))
                    rows.append(dict(number=args[2], body=sys.stdin.read()))
                    pathlib.Path({str(posted)!r}).write_text(json.dumps(rows), encoding='utf-8')
                else:
                    raise SystemExit(f'unexpected gh call: {{args}}')
            '''), encoding='utf-8')
            stub.chmod(0o700)
            env = dict(os.environ, GH_REPO='DavidVoitenko/proxy-workbench', GH_TOKEN='fixture',
                       PATH=folder + os.pathsep + os.environ['PATH'])
            subprocess.run(['python3', '-c', script], env=env, check=True, timeout=15)
            result = json.loads(posted.read_text(encoding='utf-8'))
            self.assertEqual([row['number'] for row in result], ['10'])
            self.assertIn('Thank you for your first pull request here!', result[0]['body'])
            self.assertIn('Спасибо за первый pull request!', result[0]['body'])


class Thanks(unittest.TestCase):
    def test_people_are_named_once_and_programs_never(self):
        def commit(login, message='', kind='User'):
            return dict(author=login and dict(login=login, type=kind), commit=dict(message=message))

        commits = [commit('Ann'), commit('DavidVoitenko', 'Merge\n\nCo-authored-by: Bob <12+bob@users.noreply.github.com>'),
                   commit(None, 'x\n\nCo-Authored-By: Claude <noreply@anthropic.com>'), commit('dependabot[bot]', kind='Bot'),
                   commit('ann'), commit('claude'), commit('Eve'),
                   commit(None, 'y\n\nCo-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>')]
        self.assertEqual(THANKS['names'](commits, ['eve']), ['Ann', 'bob'])

    def test_a_merged_pull_request_counts_although_its_address_belongs_to_no_account(self):
        rows = [dict(merge_commit_sha='a1', merged_at='2026-12-01T00:00:00Z', user=dict(login='Ivo', id=7, type='User')),
                dict(merge_commit_sha='a2', merged_at=None, user=dict(login='Closed', id=8, type='User')),
                dict(merge_commit_sha='a3', merged_at='2026-12-01T00:00:00Z', user=dict(login='x[bot]', id=9, type='Bot')),
                dict(merge_commit_sha='a4', merged_at='2026-12-01T00:00:00Z', user=None)]
        with mock.patch.dict(THANKS['merged'].__globals__, pages=lambda path: rows):
            pulls = THANKS['merged']()
        commits = [dict(sha=sha, author=None, commit=dict(message='Better words')) for sha in ('a1', 'a2', 'a3', 'a4', 'a5')]
        self.assertEqual(THANKS['names'](commits), [])
        self.assertEqual(THANKS['names'](commits, (), pulls), ['Ivo'])
        self.assertEqual(THANKS['names'](commits, ['ivo'], pulls), [])
        book = THANKS['refreshed'](dict(hidden=[], people=[]), [*pulls.values(), *pulls.values()])
        self.assertEqual(book['people'], [dict(login='Ivo', id=7)])

    def test_the_text_of_a_release(self):
        self.assertEqual(THANKS['text']([], []), '')
        self.assertIn('@Ann, @bob.', THANKS['text'](['Ann', 'bob'], ['bob']))
        self.assertIn('For the first time / Впервые: @bob.', THANKS['text'](['Ann', 'bob'], ['bob']))
        self.assertEqual(THANKS['text'](['Ann'], ['Ann']).count('@Ann'), 1)

    def test_the_version_before(self):
        def row(tag, **more):
            return dict(dict(tag_name=tag, draft=False, prerelease=False), **more)

        rows = [row('v4.0.0'), row('v3.9.0', draft=True), row('v3.10.0'), row('v3.3.3'), row('v3.11.0', prerelease=True), row('nightly')]
        self.assertEqual(THANKS['before']('v4.0.0', rows)['tag_name'], 'v3.10.0')
        self.assertIsNone(THANKS['before']('v3.0.0', rows))

    def test_pictures_keep_names_written_by_hand_and_hide_who_asked(self):
        book = dict(hidden=['Shy'], people=[dict(login='By-hand', id=1)])
        found = THANKS['refreshed'](book, [dict(login='Ann', id=2, type='User'), dict(login='shy', id=3, type='User'),
                                           dict(login='renamed', id=1, type='User'), dict(login='x[bot]', id=4, type='Bot'), dict(type='Anonymous')])
        self.assertEqual([row['login'] for row in found['people']], ['By-hand', 'Ann'])
        self.assertEqual(json.loads(THANKS['written'](found)), found)
        path = ROOT / 'packaging/readme/people.json'
        self.assertEqual(THANKS['written'](json.loads(path.read_text(encoding='utf-8'))), path.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
