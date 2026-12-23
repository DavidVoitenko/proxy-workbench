"""A clean address with an old listing is clean now. Missing evidence stays unknown."""
import hashlib
import ipaddress
import json
import unittest

from proxy_workbench.sites import connection_review
from proxy_workbench.gateway import exit_screen
from tests.gateway import test_ipcheck321 as desk


# The provider's answers of 2026-12-22 for three public resolvers, reduced to
# the fields that Workbench reads. Dummy fixtures, never a current claim.
RESOLVERS = {
    '8.8.8.8': dict(delisted=True, delist_datetime='2026-12-17T02:01:38Z'),
    '1.1.1.1': dict(delisted=True, delist_datetime='2026-12-03T09:36:50Z'),
    '9.9.9.9': None,
}
PAST, FUTURE = '2026-12-03T09:36:50Z', '2099-01-01T00:00:00Z'


def clean(history=None, **marks):
    return dict(detections=dict(dict(proxy=False, compromised=False, last_seen=None), **marks),
                detection_history=history)


class CleanNow(unittest.TestCase):
    setUp = desk.Recheck.setUp
    publish = desk.Recheck.publish
    response = desk.Recheck.response
    page = desk.Recheck.page
    check = desk.Recheck.check
    advance = desk.Recheck.advance

    def verdict(self, report):
        self.report = report
        result = self.check(self.page()[0])
        self.assertTrue(result.pop('ok'))
        self.assertEqual(result.pop('family'), 4)
        return result

    def test_recorded_resolver_answers_are_clean_with_and_without_an_old_listing(self):
        for ip, history in RESOLVERS.items():
            raw = json.dumps({'status': 'ok', ip: clean(history), 'query_time': 3}).encode()
            self.assertEqual(exit_screen._classify(raw, ip), 'cleared' if history else 'clear')

    def test_old_listing_is_a_remark_in_both_formats_and_for_both_actions(self):
        self.publish((desk.EXIT, 60))
        for history in (dict(delisted=True, delist_datetime=PAST), dict(delisted=True, delist_datetime=None),
                        dict(delisted=False, delist_datetime=PAST), dict(anonymous=dict(delisted=True, date=PAST)),
                        dict(anonymous=dict(delisted=True, date=None)),
                        dict(delisted=True, delist_datetime=PAST, anonymous=dict(delisted=True, date=PAST))):
            with self.subTest(history=history):
                self.assertEqual(self.verdict(clean(history)), dict(finding='clear', paused=False, seen_before=True))
        result = connection_review.handler(self.app, dict(action='risk-self', consent=True))
        self.assertEqual(result, dict(ok=True, finding='clear', family=4, paused=False, seen_before=True))
        self.assertFalse((self.home / '.exit-pauses').exists())

    def test_no_listing_or_an_active_one_for_another_signal_adds_no_remark(self):
        self.publish((desk.EXIT, 60))
        for history in (None, {}, dict(anonymous=None), dict(anonymous=dict(delisted=False, date=None)),
                        dict(delisted=False, delist_datetime=FUTURE),
                        dict(anonymous=dict(delisted=False, date=FUTURE))):
            with self.subTest(history=history):
                self.assertEqual(self.verdict(clean(history, last_seen=PAST)), dict(finding='clear', paused=False))

    def test_unusable_history_or_missing_flags_stay_unknown(self):
        self.publish((desk.EXIT, 60))
        unknown = dict(finding='unknown', paused=False)
        for history in ([], 'delisted', dict(delisted=1), dict(delisted=None), dict(delisted='true'),
                        dict(delisted=True, delist_datetime='2026-12-03'), dict(delisted=True, delist_datetime=5),
                        dict(delisted=True, delist_datetime=FUTURE), dict(anonymous=[]),
                        dict(delisted=True, delist_datetime=PAST, anonymous=dict(delisted=False, date=None)),
                        dict(delisted=False, anonymous=dict(delisted=True, date=PAST))):
            with self.subTest(history=history):
                self.assertEqual(self.verdict(clean(history)), unknown)
        ended = dict(delisted=True, delist_datetime=PAST)
        for marks in (dict(proxy=None), dict(compromised=None), dict(last_seen=FUTURE), dict(last_seen='yesterday'),
                      dict(detections_modified_by={'whitelist': [{'address': desk.EXIT}]})):
            with self.subTest(marks=marks):
                self.assertEqual(self.verdict(clean(ended, **marks)), unknown)

    def test_an_ended_listing_never_supports_a_positive_flag(self):
        self.publish((desk.EXIT, 60))
        ended = dict(delisted=True, delist_datetime=PAST)
        for marks in (dict(proxy=True), dict(compromised=True), dict(proxy=True, compromised=True)):
            with self.subTest(marks=marks):
                self.assertEqual(self.verdict(clean(ended, **marks)), dict(finding='unknown', paused=False))
        self.assertTrue(self.pool.refresh())
        self.assertFalse((self.home / '.exit-pauses').exists())

    def test_disagreement_with_a_pause_or_local_file_is_still_unknown(self):
        self.publish((desk.EXIT, 60))
        ended = clean(dict(delisted=True, delist_datetime=PAST))
        self.assertTrue(self.verdict(clean(None, proxy=True, compromised=True))['paused'])
        saved = (self.home / '.exit-pauses' / 'active').read_bytes()
        self.assertEqual(self.verdict(ended), dict(finding='unknown', paused=True))
        self.assertEqual((self.home / '.exit-pauses' / 'active').read_bytes(), saved)
        self.advance(3600)
        self.publish((desk.EXIT, 60))
        number = int(ipaddress.IPv4Address(desk.EXIT))
        raw = f'{number},{number},RES,,,,,,,,,,6,BOTNET\n'.encode()
        self.home.joinpath('ip2proxy-px10.csv').write_bytes(raw)
        self.home.joinpath('ip2proxy-px10.sha256').write_text(hashlib.sha256(raw).hexdigest())
        result = self.verdict(ended)
        self.assertEqual((result['finding'], result['conflict'], result['paused']), ('unknown', True, False))
        self.assertNotIn('seen_before', result)
