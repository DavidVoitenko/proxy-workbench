"""Static review of synthetic GUI settings."""
import copy
import hashlib
import json
import unittest

from proxy_workbench.proxies.checks import check_plan
from proxy_workbench.web import app as gui


def settings(*targets, **options):
    rows = [dict({'url': f'https://target.test/{index}'}, **target)
            for index, target in enumerate(targets)]
    return gui.validate(dict(settings_version=3, source_selection={'selected_ids': []},
                             sources=[], use_sources=False, targets=rows, **options))


class CheckPlanTests(unittest.TestCase):
    def test_rounds_thresholds_and_request_limits(self):
        plan = check_plan.review(settings({}, {}, {}, attempts=5, min_success=.55, fail_fast=True,
                                          timeout=8.5, connect_timeout=3.5, max_bytes=1024))
        self.assertEqual(plan, dict(attempts=5, targets=3, required=3, allowed=2,
                                    minimum_requests=7, maximum_requests=15,
                                    timeout_s=8.5, connect_s=3.5, max_body_bytes=1024,
                                    fail_fast=True, issues=[]))

    def test_pass_threshold_is_independent_of_early_stop(self):
        for attempts, fraction, needed in ((1, 0, 1), (10, 0, 1), (3, 2/3, 2), (100, .07, 7), (4, 1, 4)):
            for early in (False, True):
                with self.subTest(attempts=attempts, fraction=fraction, early=early):
                    plan = check_plan.review(settings({}, {}, attempts=attempts,
                                                      min_success=fraction, fail_fast=early))
                    self.assertEqual(plan['required'], needed)
                    self.assertEqual(plan['allowed'], attempts - needed)
                    self.assertEqual(plan['maximum_requests'], attempts * 2)
                    minimum = (attempts - needed) * 2 + 1 if early else attempts * 2
                    self.assertEqual(plan['minimum_requests'], minimum)
                    self.assertIs(plan['fail_fast'], early)

    def test_body_constraints_distinguish_empty_hash_and_measure_utf8_bytes(self):
        empty = hashlib.sha256(b'').hexdigest().upper()
        plan = check_plan.review(settings(
            dict(method='head', contains='', sha256=empty),
            dict(method='HEAD', contains='ёж', statuses=[204]),
            dict(method='HEAD', sha256='a' * 64),
            dict(contains='ёж!', statuses=[204, 205, 304]),
            dict(sha256=empty, statuses=[304]),
            dict(sha256='b' * 64, statuses=[205]),
            dict(contains='ok', statuses=[204, 200]),
            max_bytes=4))
        self.assertCountEqual(plan['issues'], [
            dict(code=code, target=index, related=None) for code, index in (
                ('head_body', 1), ('head_body', 2), ('contains_limit', 3),
                ('bodyless_status', 3), ('bodyless_status', 5))])

    def test_duplicates_use_first_index_and_normalized_request(self):
        original = dict(name='one', url='https://target.test/path?x=1', statuses=[200, 201],
                        headers={'Accept': 'application/json', 'Cache-Control': 'no-cache'},
                        contains='word', sha256='a' * 64)
        repeat = dict(original, name='two', url=original['url'] + '#section',
                      statuses=[201, 200, 201, 201], sha256='A' * 64,
                      headers={'cache-control': 'no-cache', 'ACCEPT': 'application/json'})
        plan = check_plan.review(settings(
            {}, original, repeat, dict(original, name='three'), dict(original, method='HEAD'),
            dict(original, contains='Word'), dict(original, sha256='b' * 64),
            dict(original, headers={'Accept': 'text/plain'}), dict(original, statuses=[200]),
            dict(original, url='https://target.test/path?x=2')))
        self.assertCountEqual(plan['issues'], [
            dict(code='duplicate_target', target=2, related=1),
            dict(code='duplicate_target', target=3, related=1),
            dict(code='url_fragment', target=2, related=None),
            dict(code='repeated_status', target=2, related=None),
            dict(code='head_body', target=4, related=None)])

    def test_effective_profile_headers_and_escaped_hash(self):
        url = 'https://target.test/%23literal'
        plan = check_plan.review(settings(
            dict(url=url), dict(url=url, headers={'ACCEPT': 'text/plain', 'Accept': '*/*'}),
            request_profile='workbench'))
        self.assertEqual(plan['issues'], [dict(code='duplicate_target', target=1, related=0)])

    def test_general_issues_and_redaction_without_mutation(self):
        clean = settings(dict(url='https://target.test/?key=private#private', name='private',
                              contains='private', headers={'X-Client-Version': 'private'}),
                         timeout=1.5, connect_timeout=2, min_anonymity='elite')
        before = copy.deepcopy(clean)
        plan = check_plan.review(clean)
        self.assertEqual(before, clean)
        self.assertEqual(plan['connect_s'], 1.5)
        self.assertCountEqual(plan['issues'], [
            dict(code='url_fragment', target=0, related=None),
            dict(code='connect_capped', target=None, related=None),
            dict(code='missing_judge', target=None, related=None)])
        self.assertNotIn('private', json.dumps(plan, allow_nan=False))
        resolved = settings({}, timeout=2, connect_timeout=2, min_anonymity='anonymous',
                            anonymity={'judge_url': 'https://judge.test/?key=private'})
        self.assertEqual(check_plan.review(resolved)['issues'], [])
