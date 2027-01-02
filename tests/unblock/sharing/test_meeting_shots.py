"""Temporary: the panels in two languages, two widths and two themes."""
import os
from pathlib import Path
import unittest

from tests.unblock.sharing import test_meeting_ui as base


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Shots(base.MeetingTests):
    test_the_way_home_without_a_port = test_the_way_home_in_russian_on_a_narrow_page = None
    test_sharing_and_a_home_that_does_not_answer = test_a_search_that_found_nothing_does_not_speak_about_guests = None

    def shot(self, name):
        self.page.wait_for_timeout(400)
        for panel in ('homeexit', 'help', 'family'):
            area = self.page.locator('#ob-' + panel)
            if area.is_visible():
                area.screenshot(path=str(Path(base.SHOTS) / f'{self.theme}-{self.language}-{self.size[0]}-{name.rpartition("1280-")[2] if "1280-" in name else name}.png'))

    def begin(self, language, size):
        self.context.add_init_script(f"localStorage.setItem('proxy-workbench-theme', '{self.theme}')")
        super().begin(self.language, self.size)


def make(theme, language, size, which):
    def test(self):
        self.theme, self.language, self.size = theme, language, size
        if which == 'home':
            self.way_home(language, size)
        else:
            self.sharing()
    return test


def sharing(self):
    from playwright.sync_api import expect
    way = dict(ok=True, on=False, own='', next=None, open=False)

    def look(body):
        way['next'] = dict(host='realm.hy2.io', own=False)
        return dict(ok=True, state='ready', host='realm.hy2.io', own=False, only_ipv6=False)
    self.stub.state['nodes'].append(base.base.node(1, id='a' * 16, name='Home', kind='hysteria2', server='realm.hy2.io'))
    self.stub.replies.update({
        'sharing.preview': dict(ok=False, code='carrier_nat'), 'sharing.way': lambda body: dict(way), 'sharing.meeting': look,
        'family.homes': dict(ok=True, homes=['a' * 16]), 'family.why': dict(ok=True, state='home_away', host='realm.hy2.io')})
    self.begin(self.language, self.size)
    area = self.section('help')
    area.locator('#ob-help-preview').click()
    area.locator('#ob-help-message button').first.click()
    box = area.locator('#ob-help-meeting-box')
    expect(box).to_be_visible()
    box.locator('button').click()
    expect(area.locator('#ob-help-meeting-next')).to_contain_text('realm.hy2.io')
    self.stub.replies['sharing.preview'] = dict(ok=True, confirm='token', ports=['50000/udp'], router=[], computer=['50000/udp'], sees=[], blocked=[],
                                                meeting='realm.hy2.io', warnings=['you_answer_for_guests', 'guests_see_address'])
    area.locator('#ob-help-preview').click()
    expect(area.locator('#ob-help-ports')).to_contain_text('realm.hy2.io')
    self.fits()
    self.shot('6-sharing')
    self.stub.state['tools']['sharing'] = dict(running=True, guests=1, online=0, used=0, phase='running', meeting=base.POINT, hidden=True, notes=[], events=[], revoked=[],
                                               list=[dict(id='g1', name='Guest 1', used=0, expires=None, status='active', outdated=False)])
    expect(area.locator('#ob-help-met')).to_be_visible(timeout=15_000)
    self.fits()
    self.shot('7-shared')
    self.stub.state['tools']['sharing'] = dict(running=False, guests=0, used=0)
    self.page.keyboard.press('Escape')
    family = self.section('family')
    homes = family.locator('#ob-family-homes')
    expect(homes).to_be_visible()
    homes.locator('summary').click()
    homes.locator('button').click()
    expect(homes.locator('#ob-family-because')).to_be_visible()
    self.fits()
    self.shot('8-why')


Shots.sharing = sharing
for theme in ('light', 'dark'):
    for language in ('ru', 'ar'):
        for size in ((1280, 900), (390, 844)):
            for which in ('home', 'sharing'):
                setattr(Shots, f'test_{theme}_{language}_{size[0]}_{which}', make(theme, language, size, which))
