"""One port for one person in Chrome, against a stub: the owner, the guest and the way there from the games."""
from __future__ import annotations

import os
from pathlib import Path
import time
import unittest

from tests.unblock.servers import test_unblock_ui as base


SHOTS = os.environ.get('PROXY_WORKBENCH_HOME_DOOR_SHOTS')
CODE = 'PWDOOR1-' + 'Ab_9' * 60
NOW = int(time.time())


def guest(**changes):
    return {**dict(id='g1', name='Anna', kind='minecraft_java', ports=[dict(protocol='tcp', port=51234)], expires=NOW + 7200, over=False,
                   seen=None, connected=False, lines=0, outdated=False, silent=[]), **changes}


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class HomeDoorTests(unittest.TestCase):
    setUp, route, until, last, home, open = (getattr(base.Desktop, name) for name in ('setUp', 'route', 'until', 'last', 'home', 'open'))

    def shot(self, name):
        if SHOTS:
            self.page.wait_for_timeout(500)
            self.page.screenshot(path=str(Path(SHOTS) / f'{name}.png'), full_page=True)

    def tools(self, door=None, visit=None):
        door = dict(dict(running=False, phase='stopped', waiting=False, by_hand=False, only_ipv6=False, guests=[], connected=0, again=False,
                         stopped_by_protection=False), **(door or {}))
        visit = dict(dict(running=False, again=False, stopped_by_protection=False), **(visit or {}))
        self.stub.state['tools']['homepc'] = dict(
            enabled=False, files=False, running=door['running'] or visit['running'], stopped_by_protection=False, peers=[], protection_conflicts=[],
            counts=dict(pending=0, active=0, revoked=0, expired=0, connected=0), door=door, visit=visit)

    def begin(self, width=None):
        if width:
            self.page.set_viewport_size(dict(width=width, height=900))
        self.stub.replies['homepc.status'] = lambda body: dict(ok=True, **self.stub.state['tools']['homepc'])
        self.home()
        self.page.locator('#ob-home-ways').click()

    def fits(self):
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 1'))

    def test_the_owner_from_the_games_to_the_end(self):
        from playwright.sync_api import expect
        self.tools()
        running = dict(running=True, phase='running')

        def opened(body):
            self.tools(dict(running, guests=[guest()]))
            return dict(ok=True, invite=dict(guest='g1', name='Anna', kind='minecraft_java', expires=NOW + 7200, code=CODE))

        def stopped(body):
            self.tools(dict(again=True, guests=[guest()]))
            return dict(ok=True)
        self.stub.replies.update({'door.find': dict(ok=True, ports=[51234]), 'door.open': opened, 'door.stop': stopped})
        self.stub.state['game'] = dict(enabled=False, active=False, nat=None, ping=None, baseline=None, silent=None, holds=False, unsuitable=[],
                                       minecraft=dict(enabled=False, apps=[], servers=[], waits=None, active=False),
                                       invite=dict(running=False, stopped_by_protection=False, blocked_by_protection=[], peers=[]))
        self.begin()
        self.page.locator('#ob-ways-game').click()
        card = self.page.locator('#ob-game-invite-card')
        expect(card.locator('#ob-game-invite-create')).to_be_hidden()           # The WireGuard way is folded.
        self.shot('door-games')
        card.locator('#ob-game-invite-friend').click()
        area = self.page.locator('#ob-homepc')
        expect(area.locator('#ob-door-kind')).to_have_value('minecraft_java')
        expect(area.locator('#ob-door-live')).to_be_hidden()
        self.shot('door-1')
        area.locator('#ob-door-find').click()
        expect(area.locator('#ob-door-port')).to_have_value('51234')
        self.assertNotIn('door.open', self.stub.actions())                      # Looking for the world opens nothing.
        area.locator('#ob-door-name').fill('Anna')
        area.locator('[data-door-hours="1"]').click()
        area.locator('#ob-door-form [type=submit]').click()
        expect(area.locator('#ob-door-code code')).to_have_text(CODE)
        sent = self.last('door.open')
        self.assertEqual({key: sent.get(key) for key in ('kind', 'port', 'name', 'hours', 'forwarded', 'agree', 'protocol')},
                         dict(kind='minecraft_java', port=51234, name='Anna', hours=1, forwarded=False, agree=True, protocol=None))
        expect(area.locator('#ob-door-now')).to_contain_text('Nobody is connected yet')
        self.shot('door-2')
        self.tools(dict(running, connected=1, guests=[guest(connected=True, lines=1), guest(
            id='g2', name='Boris', kind='desktop', ports=[dict(protocol='tcp', port=3389)], silent=[3389])]))
        expect(area.locator('#ob-door-now')).to_contain_text('Connected now: \u2068Anna\u2069', timeout=15_000)
        expect(area.locator('#ob-door-list')).to_contain_text('Nothing answers at port 3389')
        self.shot('door-3')
        self.fits()
        area.locator('#ob-door-stop').click()
        expect(area.locator('#ob-door-code')).to_be_hidden()                     # It opens nothing now.
        expect(area.locator('#ob-door-now')).to_have_text('The access is closed.')
        expect(area.locator('#ob-door-again')).to_be_visible()
        self.stub.replies['door.again'] = lambda body: self.tools(dict(running, guests=[guest()])) or dict(ok=True)
        area.locator('#ob-door-again').click()
        expect(area.locator('#ob-door-stop')).to_be_visible()
        self.assertIs(self.last('door.again')['agree'], True)
        self.assertEqual(self.stub.refused, [])

    def test_a_home_that_cannot_be_reached_hears_why(self):
        from playwright.sync_api import expect
        self.tools()
        self.stub.replies['door.open'] = dict(ok=False, code='port_map_failed')
        self.stub.replies['homeexit.check'] = dict(ok=True, state='by_hand', why=None, router=True, opens=False, ipv6=False, address='9.9.9.7',
                                                   computer='192.168.7.5', port=8443)
        self.begin()
        self.page.locator('#ob-homepc-open').click()
        area = self.page.locator('#ob-homepc')
        expect(area.locator('#ob-door-hand-box')).to_be_hidden()
        area.locator('#ob-door-kind').select_option('desktop')
        area.locator('#ob-door-form [type=submit]').click()
        expect(area.locator('#ob-door-verdict')).to_contain_text('open port 8443 (TCP and UDP) there for this computer, 192.168.7.5')
        area.locator('#ob-door-hand').check()
        self.shot('door-refused')
        area.locator('#ob-door-form [type=submit]').click()
        end = time.monotonic() + 8
        while self.stub.actions().count('door.open') < 2:
            self.assertLess(time.monotonic(), end)
            self.page.wait_for_timeout(50)
        self.assertEqual((self.last('door.open')['forwarded'], self.last('door.open').get('port')), (True, None))
        self.stub.replies['door.open'] = dict(ok=False, code='blocked_by_protection')
        area.locator('#ob-door-form [type=submit]').click()
        expect(area.locator('#ob-door-message')).to_contain_text('Blocked by active protection')
        expect(area.locator('#ob-door-verdict')).to_be_hidden()

    def test_an_access_by_wireguard_is_not_hidden_in_the_folded_part(self):
        """Somebody who has opened it in an earlier version comes here to close it."""
        from playwright.sync_api import expect
        self.tools()
        peer = dict(peer_id='pr_0123456789abcdef', label='Laptop', preset='desktop', state='active', ports=[dict(protocol='tcp', port=3389)],
                    expires_at=NOW + 7200, connected=False, live_connections=0, last_seen=None)
        self.stub.state['tools']['homepc'].update(enabled=True, files=True, running=True, peers=[peer],
                                                  counts=dict(pending=0, active=1, revoked=0, expired=0, connected=0))
        self.begin()
        self.page.locator('#ob-homepc-open').click()
        area = self.page.locator('#ob-homepc')
        expect(area.locator('#ob-homepc-list')).to_contain_text('Laptop')
        expect(area.locator('#ob-homepc-list')).to_be_visible()
        area.locator('#ob-homepc-files > summary').click()
        self.page.wait_for_timeout(2500)
        expect(area.locator('#ob-homepc-list')).to_be_hidden()          # Folded by the person, it stays so.

    def test_a_friend_by_wireguard_is_not_hidden_in_the_games_either(self):
        from playwright.sync_api import expect
        self.tools()
        peer = dict(peer_id='pr_0123456789abcdef', label='Anna', preset='minecraft_java', state='active', ports=[dict(protocol='tcp', port=25565)],
                    expires_at=NOW + 7200, connected=False, live_connections=0, last_seen=None)
        self.stub.state['game'] = dict(enabled=False, active=False, nat=None, ping=None, baseline=None, silent=None, holds=False, unsuitable=[],
                                       minecraft=dict(enabled=False, apps=[], servers=[], waits=None, active=False),
                                       invite=dict(running=True, stopped_by_protection=False, blocked_by_protection=[], peers=[peer]))
        self.begin()
        self.page.locator('#ob-ways-game').click()
        expect(self.page.locator('#ob-game-invite-close')).to_be_visible()

    def test_the_message_names_the_way_and_a_port_of_ones_own(self):
        from playwright.sync_api import expect
        row = guest(kind='other', ports=[dict(protocol='tcp', port=7777), dict(protocol='udp', port=7777)])
        self.tools(dict(again=True, by_hand=True, guests=[row]))

        def opened(body):
            self.tools(dict(running=True, phase='running', by_hand=True, guests=[row]))
            return dict(ok=True, invite=dict(guest='g1', name='Anna', kind='other', ports=row['ports'], expires=NOW + 7200, code=CODE))
        self.stub.replies['door.open'] = opened
        self.begin()
        self.page.locator('#ob-homepc-open').click()
        area = self.page.locator('#ob-homepc')
        expect(area.locator('#ob-door-hand')).to_be_checked()           # The rule on the router is there since the last time.
        area.locator('#ob-door-kind').select_option('other')
        area.locator('#ob-door-port').fill('7777')
        area.locator('#ob-door-form [type=submit]').click()
        area.locator('#ob-door-code button.primary').click()
        expect(area.locator('#ob-door-message')).not_to_be_empty()
        copied = self.page.evaluate('window.fixtureCopy')
        self.assertIn('for my computer: \u2066TCP 7777, UDP 7777\u2069.', copied)
        self.assertNotIn('Custom port', copied)
        self.assertIn('Internet → All ways and settings → Home computer from another city', copied)
        self.assertTrue(copied.endswith(CODE))
        self.assertIs(self.last('door.open')['forwarded'], True)

    def test_the_guest(self):
        from playwright.sync_api import expect
        self.tools()
        shown = dict(kind='minecraft_java', until=NOW + 7200, ports=[dict(protocol='tcp', port=51234)])

        def joined(body):
            self.tools(visit=dict(shown, running=True, reached=True, silent=[], listed=True,
                                  ports=[dict(protocol='tcp', port=51234, here=51234, address='127.0.0.1:51234')]))
            return dict(ok=True)

        def fresh(body):
            """A copy that somebody has installed only for this invitation has no engine yet."""
            self.stub.replies['visit.open'] = joined
            return dict(ok=False, code='core_missing')
        self.stub.replies.update({'visit.read': lambda body: dict(ok=True, **shown) if CODE in body['code'] else dict(ok=False, code='invalid_invite'),
                                  'visit.open': fresh, 'core.install': dict(ok=True), 'visit.stop': lambda body: self.tools(visit=dict(shown, again=True)) or dict(ok=True)})
        self.begin(390)
        self.page.locator('#ob-homepc-open').click()
        area = self.page.locator('#ob-homepc')
        area.locator('#ob-door-visit > summary').click()
        area.locator('#ob-door-visit-text').fill('PWDOOR1-short')
        area.locator('#ob-door-visit-form [type=submit]').click()
        expect(area.locator('#ob-door-visit-message')).to_contain_text('not a whole invitation')
        area.locator('#ob-door-visit-text').fill('Hi!\n\n' + CODE)
        area.locator('#ob-door-visit-form [type=submit]').click()
        review = area.locator('#ob-door-visit-review')
        expect(review).to_contain_text('TCP 51234')
        self.assertNotIn('visit.open', self.stub.actions())
        self.shot('door-guest-1')
        review.locator('button.primary').click()
        expect(area.locator('#ob-door-visit-use')).to_contain_text('the world shows up in the list by itself')
        self.assertEqual([name for name in self.stub.actions() if name in ('visit.open', 'core.install')], ['visit.open', 'core.install', 'visit.open'])
        expect(area.locator('#ob-door-visit-text')).to_have_value('')            # The key does not stay on the page.
        self.shot('door-guest-2')
        expect(area.locator('#ob-door-visit-use')).not_to_contain_text('announce the world')
        self.stub.state['tools']['homepc']['visit']['listed'] = False          # The system has refused it.
        expect(area.locator('#ob-door-visit-use')).to_contain_text('announce the world', timeout=15_000)
        self.fits()
        area.locator('#ob-door-visit-stop').click()
        expect(area.locator('#ob-door-visit-again')).to_be_visible()
        self.assertEqual(self.stub.refused, [])
