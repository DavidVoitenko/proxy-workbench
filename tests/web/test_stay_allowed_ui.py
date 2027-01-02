"""The card "Do not ask any more" in a real Chrome: what it says before a yes, and the visible way back."""
from __future__ import annotations

import itertools
import os
import unittest

from tests.web import test_unblock_truth_ui as truth

OFFER = dict(state='absent', works=False, used=True, offered=True, problem=None, system='darwin')
READY = dict(OFFER, state='ready', works=True, offered=False)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class StayAllowedPage(unittest.TestCase):
    shown = None
    route, last, setUp = truth.TruthPage.route, truth.TruthPage.last, truth.TruthPage.setUp
    until, sent, text = truth.TruthPage.until, truth.TruthPage.sent, truth.TruthPage.text

    def open(self, stay, name='stay', lang='en', width=1440, **more):
        self.stub.state['stay'] = stay
        truth.TruthPage.show(self, name, lang=lang, width=width, **more)
        if self.page.evaluate("document.querySelector('#ob-stay').open"):
            self.page.keyboard.press('Escape')
            self.until("!document.querySelector('#ob-stay').open")
        if self.page.evaluate("document.querySelector('#ob-ways').hidden"):
            self.page.evaluate("document.querySelector('[data-ob-open=\"ways\"]').click()")
            self.until("!document.querySelector('#ob-ways').hidden")
        self.page.wait_for_timeout(300)

    def look(self):
        """Press the tile, as a person does."""
        self.page.locator('#ob-stay-open').click()
        self.until("document.querySelector('#ob-stay').open")
        self.page.wait_for_timeout(300)

    def picture(self, name, lang, width):
        if folder := os.environ.get('PW_PICTURES'):
            self.page.wait_for_timeout(700)
            self.page.screenshot(path=f'{folder}/{name}.{lang}.{width}.png')

    def buttons(self):
        return [item.inner_text().strip() for item in self.page.locator('#ob-stay button').all()
                if item.is_visible() and not item.get_attribute('class').startswith('ob-link')]

    def job(self, action, state=None, code=None):
        self.stub.replies[action] = lambda body: self.stub.job(action, lambda: state and self.stub.state.update(stay=state), code=code)

    def test_nothing_is_shown_to_whoever_did_not_need_it(self):
        for stay in (None, dict(OFFER, offered=False, used=False), dict(OFFER, offered=False, problem='helper_needs_app'),
                     dict(OFFER, state='other', offered=False, used=False)):
            self.open(stay)
            self.assertIsNone(self.text('stay-open'))

    def test_one_press_explains_and_the_second_one_installs(self):
        self.open(OFFER)
        self.assertTrue(self.text('stay-open').startswith('Do not ask any more'))
        self.look()
        said = self.text('stay-how')
        for word in ('not signed by a verified publisher', 'a copy of itself', 'only your account',
                     'any program that you have started', 'other users’ traffic', 'local network',
                     'block the internet', 'take the permission back', 'turn it off first'):
            self.assertIn(word, said)
        self.assertEqual((self.buttons(), self.stub.actions().count('stay.allow')), (['Allow'], 0))
        self.job('stay.allow', READY)
        self.page.locator('#ob-stay-yes').click()
        self.assertEqual(self.sent('stay.allow'), dict(action='stay.allow', agree=True))
        self.until("document.querySelector('#ob-stay-message').textContent.startsWith('Done.')")
        self.until("document.querySelector('#ob-stay-title').textContent === 'No more questions'")
        self.assertEqual(self.buttons(), ['Ask me every time again'])

    def test_the_way_back_is_visible(self):
        self.job('stay.forget', dict(OFFER))
        self.open(READY)
        self.assertTrue(self.text('stay-open').startswith('No more questions'))
        self.look()
        self.page.locator('#ob-stay-off').click()
        self.assertEqual(self.sent('stay.forget'), dict(action='stay.forget'))
        self.until("document.querySelector('#ob-stay-message').textContent.includes('removed')")
        self.until("!document.querySelector('#ob-stay-yes').hidden")
        self.assertEqual(self.buttons(), ['Allow'])

    def test_a_refusal_changes_no_setting_of_the_connection(self):
        for code, words in (('device_refused', 'nothing changed'), ('device_busy', 'Turn off'), ('helper_folder_unavailable', 'not be safe'),
                            ('helper_not_registered', 'nothing was installed'), ('helper_silent', 'is on this computer'), ('helper_failed', 'nothing changed')):
            self.job('stay.allow', code=code)
            self.open(OFFER)
            self.look()
            self.page.locator('#ob-stay-yes').click()
            self.until("!document.querySelector('#ob-stay-yes').disabled && document.querySelector('#ob-stay-message .ob-bad')")
            self.assertIn(words, self.text('stay-message'))
        self.assertEqual({action for action in self.stub.actions() if action.startswith(('save', 'start', 'stop', 'auto'))}, set())

    def test_the_page_announces_no_window_that_will_not_come(self):
        self.open(READY, truth=dict(partly=True))       # The card did not come after a restart. The switch asks nobody.
        self.until("document.querySelector('#ob-device-sub').innerText.trim() === 'Calls in the browser and some programs still go past it'")
        for stay, options, said in (
                (OFFER, {}, 'Turn on for every program. The system will ask for your password'), (READY, {}, 'Turn on for every program'),
                (dict(READY, state='old'), {}, 'Turn on for every program. The system will ask for your password'),    # It is renewed then.
                (READY, dict(hide_address=True), 'Calls in the browser and some programs still go past it')):
            self.open(stay, options=options)
            self.until(f"document.querySelector('#ob-device-sub').innerText.trim() === {said!r}")

    def test_a_silent_helper_is_never_called_ready(self):
        silent = dict(OFFER, state='silent', works=False, offered=False)
        self.job('stay.allow', silent, code='helper_silent')
        self.open(OFFER)
        self.look()
        self.page.locator('#ob-stay-yes').click()
        self.until("!document.querySelector('#ob-stay-yes').disabled && document.querySelector('#ob-stay-message .ob-bad')")
        self.assertEqual(self.text('stay-title'), 'Do not ask any more')
        self.assertIn('did not start it', self.text('stay-text'))
        self.assertNotIn('turns on without a question', self.text('stay-text'))
        self.assertIn('is on this computer', self.text('stay-message'))
        self.assertEqual(self.buttons(), ['Allow again', 'Ask me every time again'])

    def test_pictures(self):
        """Every state, Russian and English, wide and narrow: nothing is cut off and no key is shown."""
        cases = dict(offer=OFFER, ready=READY, unsure=dict(READY, state='unsure', works=False),
                     silent=dict(READY, state='silent', works=False), newer=dict(READY, state='newer', works=False),
                     old=dict(READY, state='old'), broken=dict(READY, state='broken', works=False),
                     other=dict(READY, state='other', works=False))
        for lang, width, (name, stay) in itertools.product(('en', 'ru', 'ar'), (1440, 390), cases.items()):
            with self.subTest(name, lang=lang, width=width):
                self.open(stay, 'page-' + name, lang, width, session=dict(device=name != 'offer'))
                self.picture('tile-' + name, lang, width)
                self.look()
                self.picture('open-' + name, lang, width)
                for place in ('stay-open', 'stay'):
                    self.assertNotIn('workspace.', self.page.locator('#ob-' + place).inner_text())
                    cut = self.page.evaluate("""name => [...document.querySelectorAll(name + ' :is(b, small, p, li, button)')].filter(item =>
                        item.offsetParent && item.scrollWidth > item.clientWidth + 2 && getComputedStyle(item).display !== 'inline')
                        .map(item => item.id || item.tagName + item.textContent)""", '#ob-' + place)
                    self.assertEqual(cut, [])

    def test_all_states_have_consistent_heading_text_and_buttons(self):
        """One matrix checking heading + explanation + buttons + non-contradiction for every required state."""
        cases = [
            ('absent', OFFER, 'Do not ask any more', 'Give the permission once.', ['Allow'], ()),
            ('ready', READY, 'No more questions', 'turns on without a question', ['Ask me every time again'], ('asks as before',)),
            ('old', dict(READY, state='old', works=False), 'Update the helper', 'system will ask once more',
             ['Allow again', 'Ask me every time again'], ('No more questions', 'turns on without a question')),
            ('silent', dict(READY, state='silent', works=False), 'Do not ask any more', 'did not start it on the last check',
             ['Allow again', 'Ask me every time again'], ('No more questions', 'turns on without a question')),
            ('unsure', dict(READY, state='unsure', works=False), 'Do not ask any more', 'checking whether it answers',
             ['Ask me every time again'], ('No more questions', 'turns on without a question', 'Until then the system asks as before')),
            ('newer', dict(READY, state='newer', works=False), 'Do not ask any more', 'newer version of the app',
             ['Ask me every time again'], ('No more questions', 'turns on without a question')),
            ('broken', dict(READY, state='broken', works=False), 'Do not ask any more', 'Parts of the helper are missing',
             ['Allow again', 'Ask me every time again'], ('No more questions', 'turns on without a question')),
        ]
        for name, stay, title, must_have, buttons, forbidden in cases:
            with self.subTest(state=name):
                self.open(stay, 'state-' + name)
                self.look()
                heading, text = self.text('stay-title'), self.text('stay-text')
                self.assertEqual(heading, title)
                self.assertEqual(self.text('panel-title'), title)
                self.assertIn(must_have, text)
                self.assertEqual(self.buttons(), buttons)
                for bad in forbidden:
                    self.assertNotIn(bad, heading + ' ' + text)
        # Busy state (device_busy during revoke).
        self.job('stay.forget', code='device_busy')
        self.open(READY, 'state-busy')
        self.look()
        self.page.locator('#ob-stay-off').click()
        self.until("!document.querySelector('#ob-stay-off').disabled && document.querySelector('#ob-stay-message .ob-bad')")
        self.assertEqual(self.text('stay-title'), 'No more questions')
        self.assertIn('Turn off', self.text('stay-message'))
        self.assertNotIn('You are asked as before', self.text('stay-message'))
        # Failed revoke with unknown error while ready must NEVER say "You are asked as before".
        self.job('stay.forget', code='helper_failed')
        self.open(READY, 'state-failed-revoke')
        self.look()
        self.page.locator('#ob-stay-off').click()
        self.until("!document.querySelector('#ob-stay-off').disabled && document.querySelector('#ob-stay-message .ob-bad')")
        self.assertEqual(self.text('stay-title'), 'No more questions')
        self.assertIn('nothing changed', self.text('stay-message'))
        self.assertNotIn('You are asked as before', self.text('stay-message'))

    def test_unsure_state_polls_until_answered(self):
        unsure = dict(READY, state='unsure', works=False)
        self.open(unsure, 'unsure-poll')
        self.assertEqual(self.text('stay-title'), 'Do not ask any more')
        self.stub.state['stay'] = READY
        self.until("document.querySelector('#ob-stay-title').textContent === 'No more questions'")

    def test_allowed_false_hides_card_and_announces_password(self):
        disabled = dict(state='absent', works=False, used=False, offered=False, problem='helper_not_needed', system='darwin')
        self.open(disabled, 'disabled')
        self.assertIsNone(self.text('stay-open'))
        self.until("document.querySelector('#ob-device-sub').innerText.trim() === 'Turn on for every program. The system will ask for your password'")


if __name__ == '__main__':
    unittest.main()
