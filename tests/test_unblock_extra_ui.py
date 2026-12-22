"""The settings of the page Internet that go on working after the page is closed: notices, programs, ads."""
from tests.test_unblock_ui import Desktop as Browser, node, passed


class ExtraTests(Browser):
    """The tests of the base class run in their own module."""

    def open_routes(self, **options):
        self.stub.state['auto'] = dict(asked=False, running=False, steps=[], code=None)
        self.stub.state['nodes'] = [node(1, last=passed(80))]
        self.stub.state['options'] = dict(mode='all', device=False, tell_lost=True) | options
        self.open()
        self.page.goto(self.url + '?ob=routes#unblock')
        self.until("document.querySelector('#ob-panel').open")

    def test_the_notice_about_a_lost_connection_is_a_choice(self):
        from playwright.sync_api import expect
        self.open_routes()
        box = self.page.locator('#ob-tell')
        expect(box).to_be_checked()
        box.uncheck()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_have_text('Saved.')
        self.assertIs(self.last('save_options')['tell_lost'], False)


for name in [name for name in dir(Browser) if name.startswith('test_')]:
    setattr(ExtraTests, name, None)         # Only the tests of this file.
del Browser
