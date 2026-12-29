"""Opt-in Chrome checks of the page about the project, the one invitation and the report of a failure."""
import json
import os
import re
import time
import unittest
from urllib.parse import parse_qs, urlsplit

from proxy_workbench.base import branding
from proxy_workbench.web import project_desk
from tests.unblock.servers import test_unblock_ui as ui


STATE = re.compile(r'/api/state(?:/stream)?(?:\?.*)?$')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ProjectPages(unittest.TestCase):
    open, until, home, section, last = ui.Desktop.open, ui.Desktop.until, ui.Desktop.home, ui.Desktop.section, ui.Desktop.last

    def setUp(self):
        self.outside = []
        ui.Desktop.setUp(self)
        self.page.add_init_script("try { localStorage.setItem('proxy-workbench-advanced-v1', 'no') } catch {}")

    def route(self, route):
        if not route.request.url.startswith(self.url):
            self.outside.append(route.request.url)
        return ui.Desktop.route(self, route)

    def remember(self, **state):
        (self.server.app.data / project_desk.STATE_NAME).write_text(json.dumps(dict(version=branding.PRODUCT_VERSION, **state)), encoding='utf-8')

    def file(self):
        return json.loads((self.server.app.data / project_desk.STATE_NAME).read_text(encoding='utf-8'))

    def connected(self, connection=2, days=2, **auto):
        self.remember(helped=dict(connection=connection, search=0, days=days, day='2026-01-01'))
        self.stub.state['nodes'] = [ui.node(1, last=ui.passed(20))]
        self.stub.connected()
        self.home(**auto)

    def searched(self, ident, **changes):
        """The state of the application after a search. Without `changes` it has found four proxies."""
        answer = self.server.client.get('/api/state').json()
        answer.update(running=False, job=dict(id=ident, action='run', exit_code=0), progress=dict(phase='done', generation='g', found=4))
        answer['export'] = dict(answer.get('export') or {}, published=True, stale=False, available=4, generation='g')
        for key, value in changes.items():
            answer[key].update(value)
        self.page.goto('about:blank')           # First, so that no request of the old page is still on its way.
        self.page.unroute(STATE)
        self.page.route(STATE, lambda route: route.fulfill(json=answer) if 'stream' not in route.request.url else route.abort())
        self.page.goto(self.url + '#scan')

    def test_the_invitation_comes_after_real_help_and_one_answer_ends_it(self):
        from playwright.sync_api import expect
        self.connected()
        card = self.page.locator('#gh-invite')
        expect(card).to_contain_text('Did it help? Star it on GitHub: that is how others find it')
        expect(card).to_contain_text('Everybody can see your star next to your GitHub name')
        # It stands under the state and leaves the round button free, and nobody loses the place on the page.
        self.assertTrue(self.page.evaluate("""() => {
            const at = document.querySelector('#gh-invite').getBoundingClientRect(), big = document.querySelector('#ob-connect').getBoundingClientRect();
            return at.left >= big.right || at.top >= big.bottom; }"""))
        self.assertFalse(card.evaluate('node => node.contains(document.activeElement)'))
        expect(self.page.locator('#gh-invite-star')).to_have_attribute('href', branding.PROJECT_URL)
        self.page.locator('#gh-invite-later').focus()
        self.page.keyboard.press('Enter')
        expect(card).to_be_hidden()
        self.assertNotEqual(self.page.evaluate('document.activeElement.tagName'), 'BODY')
        self.page.wait_for_timeout(300)
        self.assertEqual(self.file(), dict(version=branding.PRODUCT_VERSION, thanked=True))
        self.stub.state['session']['since'] -= 500
        self.page.reload()
        self.page.wait_for_timeout(2500)
        expect(card).to_be_hidden()
        self.assertEqual(self.outside, [])

    def test_seen_once_it_never_returns_even_without_an_answer(self):
        from playwright.sync_api import expect
        self.connected()
        card = self.page.locator('#gh-invite')
        expect(card).to_be_visible()
        self.page.wait_for_timeout(4500)
        expect(card).to_be_visible()            # It stays for as long as the person thinks.
        self.assertIs(self.file()['thanked'], True)
        self.page.reload()
        self.until("document.querySelector('#ob-hero').dataset.lens === 'connected'")
        self.page.wait_for_timeout(1500)
        expect(card).to_be_hidden()

    def test_a_card_below_the_edge_of_the_window_is_not_seen_yet(self):
        from playwright.sync_api import expect
        self.page.set_viewport_size(dict(width=390, height=844))
        self.connected()
        card = self.page.locator('#gh-invite')
        expect(card).to_be_visible()
        self.page.wait_for_timeout(5000)
        self.assertNotIn('thanked', self.file())
        card.evaluate("node => node.scrollIntoView({block: 'center'})")
        self.page.wait_for_timeout(5000)
        self.assertIs(self.file()['thanked'], True)

    def test_who_has_pressed_the_star_on_the_page_is_not_invited_later(self):
        self.connected(connection=0)
        self.page.locator('#sidebar-about').click()
        with self.page.expect_popup():
            self.page.locator('#gh-star').click()
        self.page.wait_for_timeout(500)
        self.assertEqual(self.outside, [branding.PROJECT_URL])
        self.assertIs(self.file()['thanked'], True)

    def test_it_never_comes_early_or_beside_a_failure(self):
        from playwright.sync_api import expect
        for name, before, session in (('the first connection', dict(connection=0), {}), ('the first day', dict(days=0), {}),
                                      ('a connection of five seconds', {}, dict(since=time.time() + 30)),
                                      ('a site that stays closed', {}, dict(code='sites_not_open')),
                                      ('nothing was closed', {}, dict(way='without_server', current=None))):
            with self.subTest(name):
                self.page.goto('about:blank')
                steps = [dict(way='without_server', state='chosen', code='already_open')] if 'way' in session else []
                self.stub.replies['state'] = lambda body, session=session: dict(self.stub.state, session=self.stub.state['session'] | session)
                self.connected(**before, steps=steps)
                self.page.wait_for_timeout(1500)
                expect(self.page.locator('#gh-invite')).to_be_hidden()

    def test_who_only_uses_proxies_is_asked_under_the_result_of_the_second_search(self):
        from playwright.sync_api import expect
        self.remember()
        card = self.page.locator('#gh-invite')
        self.searched('one')
        self.page.wait_for_timeout(1200)
        expect(card).to_be_hidden()
        self.searched('empty', export=dict(available=0))
        self.page.wait_for_timeout(1200)
        expect(card).to_be_hidden()
        self.assertEqual(self.file()['helped']['search'], 1)
        self.searched('two')
        expect(self.page.locator('.gh-found #gh-invite')).to_be_visible()
        self.page.locator('#gh-invite-tell').click()
        expect(self.page.locator('#gh-about-title')).to_have_text('Tell a friend')
        expect(card).to_be_hidden()

    def test_a_failed_search_offers_a_report_and_no_invitation(self):
        from playwright.sync_api import expect
        self.remember(helped=dict(search=1, connection=0, days=2, day='2026-01-01'))
        self.searched('broken', job=dict(exit_code=1), progress=dict(phase='error', stop_reason='E_DATA_WRITE'))
        link = self.page.locator('.gh-found .gh-problem-link')
        expect(link).to_have_count(1)
        link.click()
        expect(self.page.locator('#gh-problem-text')).to_contain_text('Code: search_failed, E_DATA_WRITE')
        expect(self.page.locator('#gh-invite')).to_be_hidden()

    def test_a_search_without_internet_is_no_problem_of_the_program(self):
        from playwright.sync_api import expect
        self.remember(helped=dict(search=1, connection=0, days=2, day='2026-01-01'))
        for reason in ('LOCAL_NETWORK_UNAVAILABLE', 'TARGET_UNAVAILABLE'):
            with self.subTest(reason):
                self.searched(reason, job=dict(exit_code=1), progress=dict(phase='done', stop_reason=reason), export=dict(available=0))
                self.until("state?.job?.id === '%s'" % reason)
                self.page.wait_for_timeout(500)
                expect(self.page.locator('.gh-found .gh-problem-link')).to_have_count(0)
                expect(self.page.locator('#gh-invite')).to_be_hidden()

    def test_six_doors_lead_to_github_or_to_the_forms_of_the_page(self):
        from playwright.sync_api import expect
        self.connected(connection=0)
        self.page.locator('#sidebar-about').click()
        about = self.page.locator('#gh-about')
        expect(about.locator('.gh-doors').first.locator('.gh-door')).to_have_count(6)
        for ident, path in dict(star='', ideas='/discussions/categories/ideas', words='/issues/new?template=translation.yml').items():
            expect(about.locator('#gh-' + ident)).to_have_attribute('href', branding.PROJECT_URL + path)
        expect(about.locator('#gh-news-link')).to_have_attribute('href', f'{branding.PROJECT_URL}/releases/tag/v{branding.PRODUCT_VERSION}')
        expect(about.locator('#gh-names li')).to_have_count(len(project_desk.people()['people']))
        expect(about).to_contain_text('Everything you post on GitHub is public')
        about.locator('#gh-works').click()
        expect(about).to_be_hidden()
        expect(self.page.locator('#ob-panel-title')).to_have_text('Tell what works with my operator')
        self.page.keyboard.press('Escape')
        self.page.locator('#sidebar-about').click()
        about.locator('#gh-lists').click()
        expect(about).to_contain_text('No keys of your own')
        about.locator('#gh-proxies').click()
        expect(self.page.locator('#source-proposal')).to_be_visible()
        # The catalogue above it is long and comes later. The form still stands in the window and has the focus.
        self.until("document.querySelectorAll('#catalog-list [data-catalog-select]').length > 9")
        self.page.wait_for_timeout(600)
        self.assertTrue(self.page.evaluate("""() => {
            const at = document.querySelector('#source-proposal'), box = at.getBoundingClientRect();
            return box.top > 0 && box.top < innerHeight - 100 && at.contains(document.activeElement); }"""))
        self.assertEqual(self.outside, [])

    def test_the_report_of_the_operator_guesses_no_country(self):
        from playwright.sync_api import expect
        self.page.add_init_script("localStorage.setItem('proxy-workbench-lang', 'ru')")
        self.connected(connection=0)
        self.page.locator('#sidebar-about').click()
        self.page.locator('#gh-works').click()
        self.until("document.querySelector('#ob-report-country').options.length > 1")
        expect(self.page.locator('#ob-report-country')).to_have_value('')

    def test_sharing_starts_with_github_and_the_way_without_internet_comes_second(self):
        from playwright.sync_api import expect
        self.connected(connection=0)
        self.page.locator('#ob-home-ways').click()
        self.page.locator('.ob-promo').click()
        about = self.page.locator('#gh-about')
        expect(about.locator('#gh-link')).to_have_attribute('href', branding.PROJECT_URL)
        expect(about.locator('#gh-qr')).to_be_visible()
        about.locator('#gh-copy-link').click()
        self.assertEqual(self.page.evaluate('fixtureCopy'), branding.PROJECT_URL)
        about.locator('#gh-copy-text').click()
        self.assertTrue(self.page.evaluate('fixtureCopy').endswith(branding.PROJECT_URL))
        expect(about.locator('#gh-handoff')).to_be_hidden()
        about.get_by_text('GitHub does not open?').click()
        about.locator('#gh-handoff').click()
        panel = self.page.locator('#ob-panel')
        expect(panel.locator('#ob-handoff-file')).to_be_visible()
        panel.get_by_text('A link is better').click()
        expect(about.locator('#gh-qr')).to_be_visible()

    def test_the_finder_and_the_gear_open_it(self):
        from playwright.sync_api import expect
        self.connected(connection=0)
        self.page.keyboard.press('Control+k')
        self.page.locator('#tool-finder-query').fill('translation')
        self.page.locator('#tool-finder-results button', has_text='About the project').click()
        expect(self.page.locator('#gh-about')).to_be_visible()
        self.page.keyboard.press('Escape')
        self.page.set_viewport_size(dict(width=390, height=844))
        self.page.locator('#shell-gear').click()
        self.page.locator('#shell-row-about').click()
        expect(self.page.locator('#gh-about')).to_be_visible()
        expect(self.page.locator('#shell-menu')).to_be_hidden()
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 390)
        self.assertEqual(self.page.evaluate("document.querySelector('#gh-about').getBoundingClientRect().width"), 390)

    def test_a_failure_offers_one_report_that_is_read_before_github_opens(self):
        from playwright.sync_api import expect
        self.remember()
        self.stub.state['session']['code'] = 'no_working_nodes'
        self.home(code='nothing_worked')
        link = self.page.locator('.gh-problem-link:visible')
        expect(link).to_have_count(1)
        link.click()
        text = self.page.locator('#gh-problem-text')
        expect(text).to_contain_text('Code: nothing_worked, no_working_nodes')
        self.assertEqual(self.outside, [])
        self.page.locator('#gh-problem-note').fill('Could not open my news site')
        self.page.locator('#gh-problem-copy').click()
        copied = self.page.evaluate('fixtureCopy')
        self.assertTrue(copied.startswith('Could not open my news site\n\n'))
        self.assertIn('Code: nothing_worked, no_working_nodes', copied)
        expect(self.page.locator('#gh-problem-telegram')).to_have_attribute('href', branding.TELEGRAM_URL)
        form = self.page.locator('#gh-problem-form')
        expect(form).to_have_attribute('href', branding.DISCUSSIONS_URL)
        with self.page.expect_popup():
            form.click()
        self.page.wait_for_timeout(300)
        self.assertEqual(set(self.outside), {branding.DISCUSSIONS_URL})

    def test_a_reason_that_names_a_server_never_reaches_the_report(self):
        from playwright.sync_api import expect
        self.connected(connection=0)
        self.stub.replies['diagnose'] = dict(ok=False, code='core_failed', reason='secret-host.test, timeout, 192.0.2.77')
        self.page.locator('#ob-home-ways').click()
        self.page.locator('#ob-ways [data-ob-open=why]').click()
        self.page.locator('#ob-host').fill('example.org')
        self.page.locator('#ob-why-run').click()
        area = self.page.locator('#ob-why-message')
        area.locator('.gh-problem-link').click()
        expect(self.page.locator('#gh-problem-text')).to_contain_text('Place: why\nCode: core_failed, timeout')
        self.assertNotIn('secret-host', self.page.locator('#gh-problem').inner_html())
        self.assertNotIn('192.0.2.77', self.page.locator('#gh-problem').inner_html())

    def test_a_mistake_of_the_reader_is_no_problem_of_the_program(self):
        from playwright.sync_api import expect
        self.connected(connection=0)
        self.stub.replies['diagnose'] = dict(ok=False, code='invalid_host')
        self.page.locator('#ob-home-ways').click()
        self.page.locator('#ob-ways [data-ob-open=why]').click()
        self.page.locator('#ob-host').fill('???')
        self.page.locator('#ob-why-run').click()
        expect(self.page.locator('#ob-why-message p').first).to_be_visible()
        expect(self.page.locator('#ob-why-message .gh-problem-link')).to_have_count(0)

    def test_an_update_is_told_in_one_line_and_once(self):
        from playwright.sync_api import expect
        self.remember(updated=True)
        self.page.goto(self.url + '#scan')
        line = self.page.locator('#gh-updated')
        expect(line).to_contain_text(f'Updated to {branding.PRODUCT_VERSION}: what is new')
        links = line.locator('a')
        expect(links).to_have_count(2)
        expect(links.nth(0)).to_have_attribute('href', f'{branding.PROJECT_URL}/releases/tag/v{branding.PRODUCT_VERSION}')
        # Next versions are told in the channel: the channel, not the bot and not the author.
        expect(links.nth(1)).to_have_attribute('href', 'https://t.me/ProxyWorkbench')
        expect(links.nth(1)).to_have_text('News in the channel')
        line.get_by_role('button', name='Close').click()
        expect(line).to_be_hidden()
        self.page.wait_for_timeout(300)
        self.assertIs(self.file()['updated'], False)
        self.page.reload()
        self.page.wait_for_timeout(1000)
        expect(line).to_be_hidden()
        self.assertEqual(self.outside, [])

    def test_everything_works_without_an_answer_of_the_service(self):
        from playwright.sync_api import expect
        self.context.route('**/api/project', lambda route: route.abort())
        self.connected()
        self.page.locator('#sidebar-about').click()
        expect(self.page.locator('#gh-star')).to_have_attribute('href', branding.PROJECT_URL)
        self.page.locator('#gh-problem-open').click()
        expect(self.page.locator('#gh-problem-text')).to_contain_text(branding.PRODUCT_VERSION)
        expect(self.page.locator('#gh-problem-telegram')).to_have_attribute('href', branding.TELEGRAM_URL)
        expect(self.page.locator('#gh-problem-form')).to_have_attribute('href', branding.DISCUSSIONS_URL)

    def test_problem_dialog_shows_email_first_only_when_configured(self):
        from playwright.sync_api import expect
        self.connected(connection=0)
        self.page.locator('#sidebar-about').click()
        self.page.locator('#gh-problem-open').click()
        mail_btn = self.page.locator('#gh-problem-mail')
        tg_btn = self.page.locator('#gh-problem-telegram')
        if not branding.MAIL_ADDRESS:
            expect(mail_btn).to_be_hidden()
            expect(tg_btn).to_have_class('gh-main')
        self.page.locator('#gh-problem-close').click()

        mail_address = 'help@proxyworkbench.com'
        def mock_project(route):
            body = route.request.post_data_json or {}
            if body.get('action') == 'problem':
                return route.fulfill(json=dict(
                    ok=True,
                    text='Proxy Workbench 4.1.1\nPlace: General\nCode: timeout',
                    subject='Proxy Workbench 4.1.1, Windows',
                    url=branding.DISCUSSIONS_URL,
                    contacts=dict(mail=mail_address, telegram=branding.TELEGRAM_URL,
                                  telegram_handle=branding.TELEGRAM_HANDLE,
                                  github_discussions=branding.DISCUSSIONS_URL),
                ))
            return route.continue_()

        self.context.route('**/api/project', mock_project)
        self.page.locator('#sidebar-about').click()
        self.page.locator('#gh-problem-open').click()
        expect(mail_btn).to_be_visible()
        expect(mail_btn).to_have_class('gh-main')
        expect(tg_btn).to_have_class('gh-quiet')
        self.assertTrue(self.page.evaluate(
            "document.querySelector('#gh-problem-mail').nextElementSibling === document.querySelector('#gh-problem-telegram')"
        ))
        self.page.locator('#gh-problem-note').fill('Привет\nНе открылся сайт')
        href = mail_btn.get_attribute('href') or ''
        self.assertTrue(href.startswith(f'mailto:{mail_address}?subject=Proxy%20Workbench%204.1.1%2C%20Windows&body='))
        self.assertIn('%0D%0A', href)
        self.assertLessEqual(len(href), 1800)
        # Prevent Chromium from launching an external mail handler while still running the click handler.
        mail_btn.evaluate("el => el.addEventListener('click', ev => ev.preventDefault(), {once: true})")
        mail_btn.click()
        self.page.wait_for_timeout(200)
        self.assertTrue(self.page.evaluate('fixtureCopy').startswith('Привет\nНе открылся сайт\n\n'))
        expect(self.page.locator('#gh-problem-status')).to_contain_text(mail_address)


if __name__ == '__main__':
    unittest.main()
