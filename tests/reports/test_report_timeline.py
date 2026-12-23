"""Month-over-month comparison in the research report, from synthetic offline observations."""
from contextlib import closing
import json
from pathlib import Path
import re
import tempfile
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.reports import research_report as rr
from tests.support.offline_guard import offline_network


DEC = 1701388800  # 2023-12-01 UTC
JAN = 1704067200
FEB = 1706745600
MAR = 1709251200
APR = 1711929600
PRIVATE = 'PRIVATE-timeline'


class ReportTimelineTests(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])
        self.addCleanup(problems.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path = self.root / (PRIVATE + '.sqlite3')
        db.migrate(self.path)
        self.sequence = 0

    def rows(self, conn, hosts, *, passed=True, at=JAN, protocol='http', latency=None, finished=None):
        # Numeric documentation-style identifiers in an offline fixture. No transport is installed.
        for i in hosts:
            proxy = f'{protocol}://11.0.{i // 250}.{i % 250 + 1}:8080'
            endpoint = db.upsert_endpoint(conn, proxy)
            access = PRIVATE + endpoint
            conn.execute("INSERT OR IGNORE INTO accesses(id,endpoint_id,mode,secret_ref,access_revision) "
                         "VALUES(?,?,'none',NULL,1)", (access, endpoint))
            verdict = dict(proxy=proxy, checked_at=at, endpoint_id=endpoint, check_passed=passed,
                           profile_id=PRIVATE, profile_revision=1, access_id=db.PUBLIC_ACCESS_ID,
                           access_revision=1, collection_id=db.PUBLIC_COLLECTION_ID, network_id=PRIVATE,
                           note='</td><script>' + PRIVATE, samples=[{'site': 'https://private.invalid/'}])
            if latency is not None:
                verdict['latency_ms'] = latency
            self.sequence += 1
            conn.execute('''INSERT INTO observations(id, job_id, endpoint_id, access_id, access_revision,
                            profile_id, profile_revision, started_at, finished_at, verdict, error_code)
                            VALUES (?,?,?,?,1,?,1,?,?,?,NULL)''',
                         (str(self.sequence), PRIVATE, endpoint, access, PRIVATE, at,
                          at if finished is None else finished, json.dumps(verdict)))

    def export(self, before, name='out', sqlite=False):
        out = self.root / name
        rr.export(self.path, out, before, sqlite)
        files = {path.name: path.read_text() for path in out.iterdir() if path.name != rr.DATASET}
        for text in files.values():
            for marker in (PRIVATE, str(self.root), '11.0.', 'private.invalid', '<script>', 'https:'):
                self.assertNotIn(marker, text)
        return files

    @staticmethod
    def section(html):
        return html.split('<h2>Month over month</h2>', 1)[1]

    def test_adjacent_months_across_a_year_show_exact_counts_and_changes(self):
        with closing(db.connect(self.path)) as conn:
            self.rows(conn, range(10), at=DEC, latency=50)
            self.rows(conn, range(10, 20), at=DEC, passed=False)
            self.rows(conn, range(10), latency=50)
            self.rows(conn, range(10, 20), latency=1500)
            self.rows(conn, range(20, 30), passed=False)
        files = self.export('2024-02-01')
        self.assertEqual(files['observations.csv'], 'month_utc,protocol,checks,passed,failed\n'
                         '2023-12,http,20,10,10\n2024-01,http,30,20,10\n')
        html = self.section(files['report.html'])
        self.assertIn('<tr><th scope="row">http</th><td>2023-12</td><td>2024-01</td><td>20</td><td>30</td>'
                      '<td>+10</td><td>10/20 = 50.0%</td><td>20/30 = 66.7%</td><td>+16.7 pp</td></tr>', html)
        self.assertIn('<td>10/10 = 100.0%</td><td>10/20 = 50.0%</td><td>-50.0 pp</td>'
                      '<td>&lt;100 ms</td><td>&lt;100 ms</td>', html)
        self.assertIn('<caption>Pass rate by consecutive month</caption>', html)
        self.assertEqual(files['report.html'].count('<meter '), 2)
        self.assertIn('consecutive UTC months', files['methodology.md'])
        # The HTML is the same with and without the dataset flag.
        self.assertEqual(self.export('2024-02-01', 'with-dataset', sqlite=True)['report.html'],
                         files['report.html'])

    def test_withheld_and_missing_months_are_gaps_and_never_compared(self):
        with closing(db.connect(self.path)) as conn:
            for at in (JAN, MAR):
                self.rows(conn, range(10), at=at)
            self.rows(conn, range(9), at=FEB)                      # rare outcome withholds February
            self.rows(conn, range(10, 20), at=FEB, passed=False)
            self.rows(conn, range(10), at=JAN, protocol='https')
            self.rows(conn, range(10), at=APR, protocol='https', passed=False)
            self.rows(conn, range(10), at=FEB, protocol='socks5')  # a single month has nothing to compare
        files = self.export('2024-05-01')
        self.assertNotIn('2024-02,http', files['observations.csv'])
        html = self.section(files['report.html'])
        self.assertIn('<td>2024-01</td><td>2024-03</td><td colspan="6">Not compared. '
                      'No released row for 2024-02.</td>', html)
        self.assertIn('<th scope="row">https</th><td>2024-01</td><td>2024-04</td><td colspan="6">Not compared. '
                      'No released row for 2024-02 to 2024-03, 2 months.</td>', html)
        self.assertNotIn(' pp', html.split('</table>', 1)[0])
        self.assertIn('<tr><td colspan="8">No consecutive released months.</td></tr>', html)
        released = [('2024-01', 'http', 20, 10, 10), ('2024-02', 'http', 20, 10, 10),
                    ('2024-04', 'http', 20, 10, 10), ('2024-05', 'http', 20, 10, 10),
                    ('2024-01', 'socks5', 20, 10, 10), ('2024-02', 'socks5', 20, 10, 10)]
        order = re.findall(r'<th scope="row">(\w+)</th><td>([\d-]+)</td><td>([\d-]+)</td>',
                           rr._comparison(released, []).split('<caption>Passed', 1)[0])
        self.assertEqual(order, [('http', '2024-01', '2024-02'), ('http', '2024-02', '2024-04'),
                                 ('http', '2024-04', '2024-05'), ('socks5', '2024-01', '2024-02')])
        self.assertNotIn('socks5', html)
        self.assertNotIn('<td>2024-02</td>', html)

    def test_checks_unfinished_at_the_cutoff_leave_the_period_out(self):
        with closing(db.connect(self.path)) as conn:
            self.rows(conn, range(10))
            self.rows(conn, range(10), at=FEB, finished=MAR)
            self.rows(conn, range(10), at=MAR)
        early = self.export('2024-03-01', 'early')
        self.assertEqual(early['observations.csv'].count('\n'), 2)
        self.assertIn('No protocol has released rows in two months', early['report.html'])
        self.assertNotIn('2024-02', early['report.html'])
        late = self.section(self.export('2024-04-01', 'late')['report.html'])
        self.assertIn('<td>2024-01</td><td>2024-02</td><td>10</td><td>10</td><td>+0</td>', late)
        self.assertIn('<td>2024-02</td><td>2024-03</td>', late)
        self.assertIn('<td>0.0 pp</td>', late)

    def test_latency_needs_a_released_measured_histogram_in_both_months(self):
        with closing(db.connect(self.path)) as conn:
            self.rows(conn, range(10), latency=50)
            self.rows(conn, range(10, 11), latency=1234.5678)        # one host withholds January's histogram
            self.rows(conn, range(10), at=FEB, latency=50)
            self.rows(conn, range(10), at=MAR)                       # passed checks without latency
        html = self.section(self.export('2024-04-01', sqlite=True)['report.html'])
        rates, latency = html.split('<caption>Passed-check latency', 1)
        self.assertEqual(rates.count('<td>0.0 pp</td>'), 2)
        self.assertEqual(latency.count('Not compared. A month lacks a released histogram'), 2)
        self.assertNotIn('1234', html)
        self.assertNotIn('1,234', html)

    def test_rates_are_exact_and_never_more_precise_than_a_tenth(self):
        self.assertEqual(rr._percent(20, 31), '64.5%')
        self.assertEqual((rr._percent(1, 400), rr._percent(3, 400)), ('0.2%', '0.8%'))  # half to even
        self.assertEqual(rr._points((1, 3), (2, 3)), '+33.3 pp')
        self.assertEqual(rr._points((2, 3), (1, 3)), '-33.3 pp')
        self.assertEqual(rr._points((1, 2000), (2, 2000)), '+<0.1 pp')
        self.assertEqual(rr._points((2, 2000), (1, 2000)), '-<0.1 pp')
        self.assertEqual(rr._points((5, 10), (10, 20)), '0.0 pp')
        self.assertEqual(rr._speed([(0, 100, 10)]), (10, 10, '&lt;100 ms'))
        self.assertEqual(rr._speed([(5000, None, 10), (None, None, 30)]), (10, 0, '5,000+ ms'))
        self.assertEqual(rr._speed([(250, 500, 10), (500, 1000, 11)]), (21, 21, '500-1,000 ms'))
        self.assertIsNone(rr._speed([(None, None, 10)]))
        with closing(db.connect(self.path)) as conn:
            self.rows(conn, range(12), at=JAN, latency=50)
            self.rows(conn, range(10), at=JAN, passed=False)
            self.rows(conn, range(10), at=FEB, latency=750)
            self.rows(conn, range(10, 23), at=FEB, latency=3000)
            self.rows(conn, range(30, 40), at=FEB, passed=False)
        html = self.export('2024-03-01')['report.html']
        body = html.split('<main>', 1)[1]
        self.assertEqual([n for n in re.findall(r'\d[\d,]*\.\d+', body) if not re.fullmatch(r'[\d,]+\.\d', n)], [])
        section = self.section(html)
        self.assertIn('<td>12/22 = 54.5%</td><td>23/33 = 69.7%</td><td>+15.2 pp</td>', section)
        self.assertIn('<td>12/12 = 100.0%</td><td>10/23 = 43.5%</td><td>-56.5 pp</td>'
                      '<td>&lt;100 ms</td><td>2,000-5,000 ms</td>', section)
        self.assertNotRegex(section, r'<(?![a-z/])')  # every literal "<" in text is escaped


if __name__ == '__main__':
    unittest.main()
