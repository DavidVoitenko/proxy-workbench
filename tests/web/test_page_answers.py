"""The page server answers every request of an open page, also about things that are gone."""
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.proxies.checks import engine
from tests.support import web_support as ws


class PageAnswers(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        engine.open_db(home / 'proxies.sqlite3').close()
        self.fixture = ws.ServerFixture(home)
        self.addCleanup(self.fixture.close)

    def test_a_job_that_was_cleared_does_not_break_the_list(self):
        answer = self.fixture.client.get('/api/jobs?id=job-0123456789abcdef')
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual([answer.json()[name] for name in ('jobs', 'selected', 'events', 'detail')], [[], None, [], None])
        for mode in ('recent', 'page'):
            answer = self.fixture.client.get(f'/api/jobs?timeline={mode}&id=job-0123456789abcdef')
            self.assertEqual(answer.status_code, 400, answer.text)
            self.assertTrue(answer.json()['error'])


if __name__ == '__main__':
    unittest.main()
