"""The pages "Move to another computer" and "Remove everything from this computer" in Chrome, against a stub."""
from __future__ import annotations

import base64
import os
from pathlib import Path
import unittest

from tests.unblock.servers import test_unblock_ui as base


SHOTS = os.environ.get('PROXY_WORKBENCH_LEAVE_SHOTS')
STEPS = ('connection', 'sharing', 'dns', 'login')
LOOK = dict(ok=True, steps=[dict(step=step, state='on' if step in ('connection', 'login') else 'off', code=None) for step in STEPS],
            servers=12, passwords=3, size=48_000_000, strange=[], system='darwin', program='app', portable=False, telegram=False,
            items=[dict(path='/Users/you/Library/Application Support/proxy-workbench', size=48_000_000)], rented='203.0.113.9')
RECEIPT = '/removed/' + 'n' * 32


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class LeaveTests(unittest.TestCase):
    setUp, route, until, last, home = (getattr(base.Desktop, name) for name in ('setUp', 'route', 'until', 'last', 'home'))
    open = base.Desktop.open

    def show(self, name):
        self.home()
        self.page.locator('#ob-home-ways').click()
        self.page.locator(f'#ob-ways [data-ob-open={name}]').click()
        return self.page.locator('#ob-' + name)

    def shot(self, name):
        if SHOTS:
            self.page.wait_for_timeout(500)
            self.page.screenshot(path=str(Path(SHOTS) / f'{name}.png'))

    def test_when_nothing_is_on_the_page_says_how_the_app_itself_goes(self):
        from playwright.sync_api import expect
        self.stub.replies['undo.look'] = dict(LOOK, steps=[dict(step=step, state='off', code=None) for step in STEPS])
        area = self.show('undo')
        expect(area.locator('#ob-undo-run')).to_have_text('Check and go on to deleting the data')
        expect(area.locator('#ob-undo-app')).to_contain_text('drag Proxy Workbench to the Bin')
        expect(area.locator('#ob-undo-data')).to_be_hidden()           # The look again stays before the deletion.
        self.shot('undo-calm')

    def test_a_closed_lock_is_not_called_no_servers_and_foreign_files_stand_apart(self):
        from playwright.sync_api import expect
        self.stub.replies['undo.look'] = dict(LOOK, servers=0, vault_locked=True, strange=['/Users/you/Documents/notes.txt'])
        self.stub.replies['undo.step'] = dict(ok=True, state='done', code=None, was=True)
        area = self.show('undo')
        area.locator('#ob-undo-run').click()
        facts = area.locator('#ob-undo-facts')
        expect(facts).to_contain_text('the lock is closed')
        expect(facts).not_to_contain_text('Servers: 0')
        area.locator('#ob-undo-data details summary').click()
        expect(area.locator('#ob-undo-list')).not_to_contain_text('notes.txt')
        expect(area.locator('#ob-undo-keep')).to_contain_text('notes.txt')
        # The server that costs money is named before the button that deletes its key, and once.
        expect(area.locator('#ob-undo-rented')).to_contain_text('203.0.113.9')
        self.assertEqual(area.inner_text().count('203.0.113.9'), 1)
        self.shot('undo-locked')

    def test_settings_that_did_not_come_back_bring_no_advice_to_enter_an_address(self):
        from playwright.sync_api import expect
        self.stub.replies['undo.look'] = LOOK
        self.stub.replies['undo.step'] = lambda body: dict(ok=True, state='failed' if body['step'] == 'connection' else 'done', code='recovery_pending', was=True)
        area = self.show('undo')
        area.locator('#ob-undo-run').click()
        expect(area.locator('#ob-undo-steps li').first).to_contain_text('are not back yet. Try again')

    def test_an_app_from_the_terminal_names_the_command(self):
        from playwright.sync_api import expect
        self.stub.replies.update({'undo.look': LOOK, 'undo.step': dict(ok=True, state='done', code=None, was=True), 'undo.erase': dict(ok=False, code='not_allowed')})
        area = self.show('undo')
        area.locator('#ob-undo-run').click()
        area.locator('#ob-undo-agree').check()
        area.locator('#ob-undo-erase').click()
        expect(area.locator('#ob-undo-message')).to_contain_text('proxy-workbench unblock undo --everything')

    def test_the_file_for_another_computer(self):
        from playwright.sync_api import expect
        inside = dict(ok=True, servers=12, subscriptions=2, proxies=40, rented=True, proxies_locked=False,
                      left=['results', 'access_keys', 'ssh_key'])
        self.stub.replies['moving.look'] = inside
        self.stub.replies['moving.create'] = dict(inside, size=4000, password='AAAAA-BBBBB-CCCCC-DDDDD', file=dict(
            name='workbench-2026-12-22.pwopen', encoding='base64', content=base64.b64encode(b'sealed').decode()))
        area = self.show('move')
        expect(area.locator('#ob-move-goes li')).to_have_text(['Servers: 12', 'Subscriptions: 2', 'My proxies with their passwords: 40',
                                                               'Keys of your rented server', 'Settings, names and lists of sites'])
        expect(area.locator('#ob-move-stays li')).to_contain_text(['Results of checks', 'Access keys', 'SSH key'])
        self.shot('move-1')
        with self.page.expect_download() as download:
            area.locator('#ob-move-run').click()
        self.assertEqual(download.value.suggested_filename, 'workbench-2026-12-22.pwopen')
        self.assertEqual(Path(download.value.path()).read_bytes(), b'sealed')
        expect(area.locator('#ob-move-result')).to_contain_text('AAAAA-BBBBB-CCCCC-DDDDD')
        self.shot('move-2')
        # The password exists only on this page, so a change of language must not take it away.
        self.page.evaluate("document.dispatchEvent(new Event('pwb:language'))")
        self.page.wait_for_timeout(600)
        self.assertEqual(self.stub.actions().count('moving.look'), 2)
        expect(area.locator('#ob-move-result')).to_contain_text('AAAAA-BBBBB-CCCCC-DDDDD')
        area.locator('#ob-move-open').click()
        # Only the form for the file, not the page for giving the app to somebody.
        expect(self.page.locator('#ob-receive-file')).to_be_focused()
        expect(self.page.locator('#ob-panel-title')).to_have_text('Open a file from the old computer')
        expect(self.page.locator('#ob-handoff-form')).to_be_hidden()
        self.shot('move-3')
        self.page.locator('#ob-back').click()
        expect(self.page.locator('#ob-panel-title')).to_have_text('Move to another computer')
        self.page.keyboard.press('Escape')
        self.page.locator('#ob-ways .ob-promo').click()
        self.page.locator('#gh-closed summary').click()         # A link comes first, the file for who has no internet second.
        self.page.locator('#gh-handoff').click()
        expect(self.page.locator('#ob-handoff-form')).to_be_visible()

    def test_whose_computer_is_asked_before_settings_are_taken(self):
        from playwright.sync_api import expect
        found = dict(ok=True, files=[], nodes=[{}], skipped=0, sealed=True, expired=False, created=1, expires=None,
                     moving=dict(servers=12, subscriptions=2, proxies=40, rented=True))
        moved = dict(servers=12, subscriptions=2, proxies=0, proxies_in_list=40, kept=['server.json'], rented=True)
        self.stub.replies['handoff.open'] = lambda body: dict(found, **(
            dict(added=12, saved=[], **(dict(moved=moved) if body.get('mine') else {})) if body.get('keep') else {}))
        for mine in (True, False):
            area = self.show('move')
            area.locator('#ob-move-open').click()
            self.page.locator('#ob-receive-file').set_input_files(dict(name='old.pwopen', mimeType='application/octet-stream', buffer=b'x' * 40))
            self.page.locator('#ob-receive-password').fill('AAAAA-BBBBB-CCCCC-DDDDD')
            self.page.locator('#ob-receive-form button').click()
            box, message = self.page.locator('#ob-receive-result'), self.page.locator('#ob-receive-message')
            expect(box).to_contain_text('Is this your old computer?')
            expect(box).to_contain_text('servers: 12, subscriptions: 2, own proxies: 40')
            if mine:
                self.shot('receive')
            box.get_by_role('button', name='Yes, move everything' if mine else 'No, only the servers').click()
            expect(message).to_contain_text('Moved. New servers: 12' if mine else 'Servers added: 12')
            self.assertEqual(self.last('handoff.open').get('mine'), True if mine else None)
            if mine:
                expect(message.locator('li')).to_have_count(3)

    def test_ticks_only_after_each_step_and_the_data_by_a_separate_wish(self):
        from playwright.sync_api import expect
        waiting = dict(dns=True)
        look = lambda body: LOOK

        def step(body):
            name = body['step']
            state = 'waiting' if name == 'dns' and waiting['dns'] else 'done'
            return dict(ok=True, step=name, state=state, was=name != 'sharing', code='profile' if state == 'waiting' else None)
        self.stub.replies.update({'undo.look': look, 'undo.step': step})
        area = self.show('undo')
        rows = area.locator('#ob-undo-steps li')
        expect(rows).to_have_count(4)
        expect(rows.nth(0)).to_contain_text('On now')
        expect(area.locator('.ob-is-done')).to_have_count(0)
        expect(area.locator('#ob-undo-data')).to_be_hidden()
        self.shot('undo-1')
        area.locator('#ob-undo-run').click()
        expect(area.locator('.ob-is-done')).to_have_count(3)
        expect(rows.nth(1)).to_contain_text('nothing was on')
        expect(rows.nth(2)).to_contain_text('Remove the DNS profile')
        expect(area.locator('#ob-undo-end')).to_contain_text('Not everything yet')
        waiting['dns'] = False
        area.get_by_role('button', name='Check again').click()
        expect(area.locator('.ob-is-done')).to_have_count(4)
        expect(area.locator('#ob-undo-end')).to_have_text('The computer is set up as before.')
        self.assertEqual([call['step'] for call in self.stub.calls if call['action'] == 'undo.step'], [*STEPS, 'dns'])
        expect(area.locator('#ob-undo-facts')).to_contain_text('Servers: 12. Passwords: 3.')
        expect(area.locator('#ob-undo-app')).to_contain_text('drag Proxy Workbench to the Bin')
        expect(area.locator('#ob-undo-rented')).to_contain_text('203.0.113.9 goes on costing money')
        expect(area.locator('#ob-undo-erase')).to_be_disabled()
        self.shot('undo-2')
        area.locator('#ob-undo-data').scroll_into_view_if_needed()
        self.shot('undo-3')
        self.assertNotIn('undo.erase', self.stub.actions())

    def test_a_press_during_the_first_look_is_heard_at_once(self):
        """The look takes seven seconds on a real Windows. The button was on, and a press on it was lost without a word."""
        from playwright.sync_api import expect
        self.stub.steps = 3
        self.stub.replies.update({
            'undo.look': lambda body: self.stub.job('undo.look', lambda: None, {key: value for key, value in LOOK.items() if key != 'ok'}),
            'undo.step': lambda body: dict(ok=True, step=body['step'], state='done', was=True, code=None)})
        area = self.show('undo')
        button = area.locator('#ob-undo-run')
        expect(button).to_be_enabled()
        button.click()
        expect(area.locator('#ob-undo-end')).to_have_text('Putting the settings back…', timeout=600)
        self.assertNotIn('undo.step', self.stub.actions())
        expect(area.locator('.ob-is-done')).to_have_count(4, timeout=20000)
        self.assertEqual([call['step'] for call in self.stub.calls if call['action'] == 'undo.step'], list(STEPS))
        expect(area.locator('#ob-undo-end')).to_have_text('The computer is set up as before.', timeout=20000)

    def test_the_settings_of_developer_tools_are_a_step_only_for_who_has_them(self):
        from playwright.sync_api import expect
        with_more = dict(LOOK, steps=[*LOOK['steps'], dict(step='developer', state='on', code='developer')])
        self.stub.replies.update({'undo.look': with_more, 'undo.step': lambda body: dict(
            ok=True, step=body['step'], state='failed' if body['step'] == 'developer' else 'done', was=True,
            code='developer' if body['step'] == 'developer' else None)})
        area = self.show('undo')
        rows = area.locator('#ob-undo-steps li')
        expect(rows).to_have_count(5)
        expect(rows.nth(4)).to_contain_text('git, pip and npm')
        area.locator('#ob-undo-run').click()
        expect(area.locator('.ob-is-done')).to_have_count(4)
        expect(rows.nth(4)).to_contain_text('127.0.0.1')
        expect(area.locator('#ob-undo-end')).to_contain_text('Not everything yet')
        # Ticking the box must not close a list that the person is reading.
        details = area.locator('#ob-undo-app details')
        details.locator('summary').click()
        area.locator('#ob-undo-agree').check()
        self.assertTrue(details.evaluate('item => item.open'))
        expect(area.locator('#ob-undo-erase')).to_be_enabled()
        self.shot('undo-developer')

    def test_the_lasting_helper_is_a_step_only_for_who_allowed_it(self):
        """Two steps of the few at once: each has its own line and its own tick."""
        from playwright.sync_api import expect
        both = dict(LOOK, steps=[*LOOK['steps'], dict(step='helper', state='on', code=None),
                                 dict(step='developer', state='on', code='developer')])
        self.stub.replies.update({'undo.look': both, 'undo.step': lambda body: dict(
            ok=True, step=body['step'], state='done', was=True, code=None)})
        area = self.show('undo')
        rows = area.locator('#ob-undo-steps li')
        expect(rows).to_have_count(6)
        expect(rows.nth(4)).to_contain_text('Remove the helper for the VPN of the whole computer')
        area.locator('#ob-undo-run').click()
        expect(area.locator('.ob-is-done')).to_have_count(6)
        self.assertEqual([call['step'] for call in self.stub.calls if call['action'] == 'undo.step'], [*STEPS, 'helper', 'developer'])

    def test_data_stays_hidden_when_the_helper_step_fails(self):
        from playwright.sync_api import expect
        with_helper = dict(LOOK, steps=[*LOOK['steps'], dict(step='helper', state='on', code=None)])
        self.stub.replies.update({'undo.look': with_helper, 'undo.step': lambda body: dict(
            ok=True, step=body['step'], state='failed' if body['step'] == 'helper' else 'done', was=True,
            code='device_busy' if body['step'] == 'helper' else None)})
        area = self.show('undo')
        area.locator('#ob-undo-run').click()
        expect(area.locator('.ob-is-done')).to_have_count(4)
        expect(area.locator('#ob-undo-end')).to_contain_text('Not everything yet')
        expect(area.locator('#ob-undo-data')).to_be_hidden()
        expect(area.locator('#ob-undo-app')).to_be_hidden()

    def test_the_last_screen_names_what_is_still_changed(self):
        from playwright.sync_api import expect
        screen = self.erased(dict(done=True, code=None, left=[], strange=[]), undone=[dict(step='dns', code='profile'), dict(step='x', code='y')])
        expect(screen).to_contain_text('These settings are still changed', timeout=15000)
        expect(screen).to_contain_text('Remove the DNS profile')
        # The app is gone: nothing can be checked again there, and a tick above a warning would lie.
        self.assertNotIn('check again', screen.inner_text())
        self.assertNotIn('ob-good', screen.get_attribute('class'))
        self.shot('undo-5')

    def erased(self, answer, undone=()):
        """Press everything and let the application disappear. `answer` is what comes after it, or None."""
        self.stub.replies.update({'undo.look': LOOK, 'undo.step': lambda body: dict(ok=True, step=body['step'], state='done', was=True, code=None),
                                  'undo.erase': dict(ok=True, passwords=2, passwords_left=1, undone=list(undone), receipt=RECEIPT)})
        asked = []

        def receipt(route):
            asked.append(route.request.url)
            if len(asked) < 3:
                return route.abort()
            route.fulfill(json=answer)
        self.context.route('**/removed/*', receipt)
        area = self.show('undo')
        area.locator('#ob-undo-run').click()
        area.locator('#ob-undo-agree').check()
        area.locator('#ob-undo-erase').click()
        self.assertEqual(self.last('undo.erase')['agree'], True)
        return self.page.locator('.ob-bye')

    def test_the_last_tick_comes_from_after_the_end(self):
        from playwright.sync_api import expect
        screen = self.erased(dict(done=True, code=None, left=[], strange=['/data/mine.txt']))
        expect(screen).to_contain_text('is closing and deleting its data')
        expect(screen.locator('h2')).to_have_text('Your servers, settings and results are deleted. Checked.', timeout=15000)
        expect(screen).to_contain_text('/data/mine.txt')
        expect(screen).to_contain_text('Entries left in the password store of the system: 1')
        expect(screen).to_contain_text('drag Proxy Workbench to the Bin')
        self.shot('undo-4')

    def test_what_could_not_be_deleted_has_no_tick(self):
        from playwright.sync_api import expect
        screen = self.erased(dict(done=False, code='file_unwritable', left=['/data/unblock'], strange=[]))
        expect(screen.locator('h2')).to_have_text('These could not be deleted. Delete them yourself:', timeout=15000)
        expect(screen).to_contain_text('/data/unblock')
        self.assertFalse(screen.evaluate("item => item.classList.contains('ob-good')"))

    def test_a_given_server_is_said_to_stay(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [base.node(1, name='Mine', last=base.passed(20))]
        self.home()
        self.page.locator('#ob-home-ways').click()
        self.page.locator('#ob-ways .ob-promo').click()
        self.page.locator('#gh-closed summary').click()         # A link comes first, the file for who has no internet second.
        self.page.locator('#gh-handoff').click()
        note = self.page.locator('#ob-handoff-stays')
        expect(note).to_contain_text('until you change the password on the server itself')
        self.shot('handoff')
        self.page.locator('#ob-handoff-key').select_option('')
        expect(note).to_be_hidden()
        self.page.locator('#ob-handoff-key').select_option(index=0)
        note.get_by_role('button', name='Share for a time').click()
        self.page.get_by_role('button', name='1 day').click()
        self.assertEqual(self.page.locator('#ob-help-days').input_value(), '1')
        self.shot('help')


if __name__ == '__main__':
    unittest.main()
