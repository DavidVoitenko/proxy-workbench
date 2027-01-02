"""The card "Do not ask any more" in a real Chrome: what it says before a yes, and the visible way back."""
from __future__ import annotations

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
        if self.page.evaluate("document.querySelector('#ob-ways').hidden"):
            self.page.evaluate("document.querySelector('[data-ob-open=\"ways\"]').click()")
            self.until("!document.querySelector('#ob-ways').hidden")
        self.page.wait_for_timeout(300)

    def picture(self, name, lang, width):
        if folder := os.environ.get('PW_PICTURES'):
            self.page.locator('#ob-stay').scroll_into_view_if_needed()
            self.page.wait_for_timeout(500)
            self.page.screenshot(path=f'{folder}/{name}.{lang}.{width}.png')

    def seen(self):
        return [item.inner_text().strip() for item in self.page.locator('#ob-stay button').all() if item.is_visible()]

    def job(self, action, state=None, code=None):
        self.stub.replies[action] = lambda body: self.stub.job(action, lambda: state and self.stub.state.update(stay=state), code=code)

    def test_nothing_is_shown_to_whoever_did_not_need_it(self):
        for stay in (None, dict(OFFER, offered=False, used=False), dict(OFFER, offered=False, problem='helper_needs_app'),
                     dict(OFFER, state='other', offered=False, used=False)):
            self.open(stay)
            self.assertIsNone(self.text('stay'))

    def test_one_press_explains_and_the_second_one_installs(self):
        self.open(OFFER)
        self.assertEqual(self.seen(), ['Allow once and for all'])
        self.page.locator('#ob-stay-open').click()
        self.assertEqual(self.seen(), ['Allow', 'Cancel'])
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'ob-stay-yes')
        said = self.text('stay-ask')
        for word in ('small helper', 'only your account', 'any program that you have started', 'take the permission back'):
            self.assertIn(word, said)
        self.assertNotIn('stay.allow', self.stub.actions())
        self.page.locator('#ob-stay-no').click()
        self.assertEqual((self.seen(), self.text('stay-ask')), (['Allow once and for all'], None))
        self.job('stay.allow', READY)
        self.page.locator('#ob-stay-open').click()
        self.page.locator('#ob-stay-yes').click()
        self.assertEqual(self.sent('stay.allow'), dict(action='stay.allow', agree=True))
        self.until("document.querySelector('#ob-stay-message').textContent.startsWith('Done.')")
        self.assertEqual((self.text('stay-title'), self.seen()), ('No more questions', ['Ask me every time again']))

    def test_the_way_back_is_one_press(self):
        self.job('stay.forget', dict(OFFER))
        self.open(READY)
        self.page.locator('#ob-stay-off').click()
        self.assertEqual(self.sent('stay.forget'), dict(action='stay.forget'))
        self.until("document.querySelector('#ob-stay-message').textContent.includes('removed')")
        self.assertEqual(self.seen(), ['Allow once and for all'])

    def test_a_refusal_changes_no_setting_of_the_connection(self):
        for code, words in (('device_refused', 'nothing changed'), ('device_busy', 'Turn off'), ('helper_folder_unavailable', 'not be safe'),
                            ('helper_not_registered', 'Login Items'), ('helper_failed', 'did not work')):
            self.job('stay.allow', code=code)
            self.open(OFFER)
            if self.page.locator('#ob-stay-open').is_visible():
                self.page.locator('#ob-stay-open').click()
            self.page.locator('#ob-stay-yes').click()
            self.until("!document.querySelector('#ob-stay-open').hidden")
            self.assertIn(words, self.text('stay-message'))
        self.assertEqual({action for action in self.stub.actions() if action.startswith(('save', 'start', 'stop', 'auto'))}, set())

    def test_the_page_announces_no_window_that_will_not_come(self):
        for stay, options, said in (
                (OFFER, {}, 'Turn on for every program. The system will ask for your password'), (READY, {}, 'Turn on for every program'),
                (READY, dict(hide_address=True), 'Calls in the browser and some programs still go past it')):
            self.open(stay, options=options)
            self.until(f"document.querySelector('#ob-device-sub').innerText.trim() === {said!r}")

    def test_pictures(self):
        """Every state, Russian and English, wide and narrow: nothing is cut off and no key is shown."""
        for lang in ('en', 'ru'):
            for width in (1440, 390):
                for name, stay in dict(offer=OFFER, ask=OFFER, ready=READY, old=dict(READY, state='old'),
                                       broken=dict(READY, state='broken', works=False),
                                       other=dict(READY, state='other', works=False)).items():
                    with self.subTest(name, lang=lang, width=width):
                        self.open(stay, 'stay-' + name, lang, width, session=dict(device=name != 'offer'))
                        if name == 'ask':
                            self.page.locator('#ob-stay-open').click()
                        self.assertNotIn('workspace.', self.text('stay'))
                        cut = self.page.evaluate("""[...document.querySelectorAll('#ob-stay *')].filter(item =>
                            item.offsetParent && item.scrollWidth > item.clientWidth + 1 && getComputedStyle(item).display !== 'inline').map(item => item.id || item.tagName)""")
                        self.assertEqual(cut, [])
                        self.picture('card-' + name, lang, width)


if __name__ == '__main__':
    unittest.main()
