"""Loopback HTTP with real country-bound grants and deterministic handoff interleavings."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import country_route_review
from tests.native import test_country_subscription134 as fixture


class CountryDeliveryRaces(unittest.TestCase):
    setUp = fixture.CountrySubscription.setUp
    start = fixture.CountrySubscription.start
    record = fixture.CountrySubscription.record
    assert_routes = fixture.CountrySubscription.assert_routes
    post = fixture.CountrySubscription.post
    options = fixture.CountrySubscription.options
    issue = fixture.CountrySubscription.issue
    get = fixture.CountrySubscription.get

    @property
    def subs(self):
        return self.server.app.vpn_preview.subscriptions

    def handoff(self, answer, change, *, denied):
        # The renderer has released the desk lock. Pause the actual HTTP
        # worker immediately before it reacquires the delivery lock.
        ready, resume = Event(), Event()
        traffic = self.subs._device_traffic

        def pause(grant_id):
            ready.set()
            if not resume.wait(6):
                raise AssertionError('handoff not released')
            return traffic(grant_id)

        with patch.object(self.subs, '_device_traffic', pause), ThreadPoolExecutor(max_workers=1) as pool:
            request = pool.submit(self.get, answer, denied=denied)
            try:
                self.assertTrue(ready.wait(3))
                change()
            finally:
                resume.set()
            response = request.result(timeout=6)
        if denied:
            self.assertNotIn('X-PWB-Gateway-Remaining-Bytes', response.headers)
            self.assertNotIn('profile-title', response.headers)
        return response

    def swap(self):
        self.record(0, 'NL', age=1)
        self.record(1, 'DE', age=1)

    def test_get_country_changes_while_rendered_profile_is_being_reviewed(self):
        answer = self.issue('clash', credentials=True)
        verify = country_route_review.verify
        changed = Event()

        def during_review(*args, **kwargs):
            valid = verify(*args, **kwargs)
            self.swap()
            changed.set()
            return valid

        with patch.object(country_route_review, 'verify', during_review):
            self.get(answer, denied=True)
        self.assertTrue(changed.is_set())
        self.assertEqual(self.post('status')['devices']['served'], [])

    def test_swap_at_final_handoff_cannot_be_undone_by_fresh_matching_checks(self):
        answer = self.issue('sing-box', credentials=True)
        self.handoff(answer, self.swap, denied=True)
        self.record(0, 'DE', age=.25)
        self.record(1, 'NL', age=.25)
        self.get(answer, denied=True)
        self.post('renew', denied=True, id=answer['grant']['id'], minutes=25, confirm=True)
        self.assertEqual(self.post('status')['devices']['served'], [])

    def test_same_country_recheck_preserves_original_accounts_despite_an_alternative(self):
        answer = self.issue('clash', credentials=True)

        def refresh():
            self.record(2, 'DE', age=.5)
            self.record(0, 'DE', age=1)

        response = self.handoff(answer, refresh, denied=False)
        self.assert_routes('clash', response.json(), True)
        self.post('renew', id=answer['grant']['id'], minutes=25, confirm=True)
        self.assertEqual(self.get(answer).content, response.content)

    def test_owner_revocation_at_handoff_does_not_invalidate_another_grant(self):
        answer = self.issue('sing-box', credentials=True)
        other = self.issue('clash')
        self.handoff(answer, lambda: self.post('revoke', id=answer['grant']['id'], confirm=True), denied=True)
        self.get(answer, denied=True)
        self.assert_routes('clash', self.get(other).json(), False)
        remaining, = self.post('status')['devices']['served']
        self.assertEqual(remaining['grant']['id'], other['grant']['id'])

    def test_renew_revalidates_country_after_render_before_extending_expiry(self):
        answer = self.issue('sing-box', credentials=True)
        candidates = self.subs._pool.candidates
        reads = 0

        def refresh():
            nonlocal reads
            reads += 1
            if reads == 2:
                # The final eligibility lookup sees different, still-fresh
                # countries and unchanged access IDs, revisions and vault.
                self.swap()
            return candidates()

        with patch.object(self.subs._pool, 'candidates', refresh):
            self.post('renew', denied=True, id=answer['grant']['id'], minutes=25, confirm=True)
        self.assertEqual(reads, 2)
        for served in self.post('status')['devices']['served']:
            if served['grant']['id'] == answer['grant']['id']:
                self.assertEqual(served['grant']['expires_at'], answer['grant']['expires_at'])
                self.assertEqual(served['grant']['renewals'], 0)
        self.get(answer, denied=True)
