"""The notice about a lost connection: a clock of our own and no notice of the system, on any computer."""
import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway.rotation import native_alerts
from proxy_workbench.desktop import tray_texts
from proxy_workbench.unblock.service import notices as service_notices
from tests.unblock.service.test_unblock_service import Case, Session, until


def say(kind, language='en'):
    return tray_texts.words(language)(kind)


class NoticeTests(unittest.TestCase):
    def setUp(self):
        self.now, self.slept, self.place, self.state, self.language = 1000.0, 0.0, 'home', 'on', 'en'
        self.program, self.commands, self.wanted = '/usr/bin/notify-send', [], True
        self.enterContext(patch.object(native_alerts, 'executable', lambda: self.program))
        self.enterContext(patch.object(native_alerts, '_run', self.run_program))
        self.enterContext(patch.object(native_alerts, '_platform', lambda platform: 'linux'))
        self.row = dict(phase='connected', stopping=False, code=None, sites='connection', address_hidden=True)
        self.service = SimpleNamespace(
            application=object(), options=lambda: dict(tell_lost=self.wanted), network=lambda: self.place,
            language=lambda: self.language, loop=SimpleNamespace(submit=lambda work: self.shows.append(work)),
            connection=SimpleNamespace(view=lambda: self.row, session=SimpleNamespace(state=lambda: dict(state=self.state))))
        self.notices = service_notices.Notices(self.service, clock=lambda: self.now,
                                               wall=lambda: self.now + self.slept)

    def run_program(self, argv, **_):
        self.commands.append(argv)
        return SimpleNamespace(returncode=0)

    def after(self, seconds, **changes):
        """What was said while so many seconds passed."""
        self.row.update(changes)
        before = len(self.commands)

        async def run():
            for _ in range(seconds):
                self.now += 1
                self.shows = []
                await self.notices.tick()
                for work in self.shows:
                    await work
        asyncio.run(run())
        return [argv[-1] for argv in self.commands[before:]]

    lost = dict(phase='reconnecting', address_hidden=None)
    back = dict(phase='connected', sites='connection', address_hidden=True)

    def test_a_loss_and_the_return_are_told_once(self):
        self.after(2)
        self.assertEqual(self.after(10, **self.lost, sites='closed'), [])
        self.assertEqual(self.after(60), [say('noticeClosed')])
        self.assertEqual(self.after(60, **self.back), [say('noticeBack')])
        self.assertEqual(self.commands[0][:-1], [self.program, '--app-name=Proxy Workbench', '--', 'Proxy Workbench'])

    def test_a_short_dip_is_not_told(self):
        self.after(2)
        for _ in range(5):
            self.assertEqual(self.after(9, **self.lost, sites='closed') + self.after(3, **self.back), [])

    def test_open_sites_are_told_also_after_closed_ones(self):
        self.after(2)
        self.assertEqual(self.after(12, **self.lost, sites='closed'), [say('noticeClosed')])
        self.assertEqual(self.after(60, sites='direct'), [say('noticeOpen')])
        self.assertEqual(self.after(60, sites='closed'), [])

    def test_the_same_sentence_comes_at_most_once_in_five_minutes(self):
        self.after(2)
        said = [line for _ in range(6) for line in (
            self.after(20, **self.lost, sites='direct') + self.after(20, **self.back))]
        self.assertEqual(said, [say('noticeOpen'), say('noticeBack')])
        self.assertEqual(self.after(100, **self.back), [])
        self.assertEqual(self.after(20, **self.lost, sites='direct'), [say('noticeOpen')])

    def test_programs_set_up_by_the_person_never_hid_the_browser(self):
        self.after(2, sites='direct')
        self.assertEqual(self.after(20, **self.lost), [say('noticeLost')])

    def test_a_visible_address_is_told_at_once(self):
        self.after(2)
        self.assertEqual(self.after(1, address_hidden=False), [say('noticeSeen')])
        self.assertEqual(self.after(60), [])
        # Not measured yet is no statement, and a way that never hid the address surprises nobody.
        self.notices = service_notices.Notices(self.service, clock=lambda: self.now, wall=lambda: self.now)
        self.assertEqual(self.after(5, address_hidden=None) + self.after(5, address_hidden=False), [])

    def test_disconnect_is_no_loss(self):
        self.after(2)
        self.notices.asked('stop')
        self.assertEqual(self.after(3, stopping=True) + self.after(60, phase='stopped', stopping=False, sites='direct',
                                                                  address_hidden=None), [])
        self.assertFalse(self.notices.pending)

    def test_the_end_of_the_session_is_told_without_waiting(self):
        self.after(2)
        self.assertEqual(self.after(1, phase='stopped', code='device_lost', sites='direct'), [say('noticeOpen')])
        self.assertFalse(self.notices.pending)

    def test_after_a_wake_up_and_in_another_network_it_waits(self):
        self.after(2)
        for change in (lambda: setattr(self, 'slept', self.slept + 3600), lambda: setattr(self, 'place', self.place + 'x')):
            change()
            self.assertEqual(self.after(28, **self.lost, sites='closed') + self.after(2, **self.back), [])
        self.slept += 3600
        self.assertEqual(self.after(30, **self.lost, sites='closed'), [])
        self.assertTrue(self.notices.pending)
        self.assertEqual(self.after(2), [say('noticeClosed')])

    def test_without_any_internet_another_server_is_not_promised(self):
        self.after(2)
        self.state = 'offline'
        self.assertEqual(self.after(120, **self.lost, sites='closed'), [])
        self.state, self.place = 'no_node', ''
        self.assertEqual(self.after(120), [])

    def test_an_open_page_says_it_itself(self):
        self.after(2)
        for _ in range(20):
            self.notices.asked('state')
            self.assertEqual(self.after(2, **self.lost, sites='direct'), [])
        self.assertEqual(self.after(60, **self.back), [])           # Nobody was told about a loss.

    def test_it_can_be_switched_off_and_belongs_to_the_application(self):
        self.wanted = False
        self.assertEqual(self.after(2) + self.after(60, **self.lost, sites='direct'), [])
        self.wanted, self.service.application = True, None
        self.assertEqual(self.after(2, **self.back) + self.after(60, **self.lost, sites='direct'), [])

    def test_without_a_program_for_notices_nothing_happens(self):
        self.after(2)
        self.program = None
        self.assertEqual(self.after(60, **self.lost, sites='direct'), [])

    def test_the_language_of_the_page(self):
        self.after(2)
        self.language = 'ru'
        self.assertEqual(self.after(20, **self.lost, sites='direct'), ['Подключение пропало. Сайты видят ваш адрес.'])
        self.assertEqual(self.after(20, **self.back), ['Снова подключено.'])

    def test_no_place_address_or_name_is_in_a_notice(self):
        for kind in ('Closed', 'Open', 'Lost', 'Seen', 'Back'):
            for language in ('ru', 'en'):
                self.assertNotIn('{', say('notice' + kind, language))


class ServiceTests(Case):
    def test_the_service_tells_it_and_the_choice_is_saved(self):
        told = []
        self.service.application = SimpleNamespace(geo_cache=None)
        self.service.network = lambda: 'home'   # Without any network another sentence is told, and the suite has none.
        self.enterContext(patch.object(service_notices.Notices, '_show', staticmethod(told.append)))
        self.enterContext(patch.object(service_notices, 'DIP', .05))
        self.enterContext(patch.object(service_notices, 'SETTLE', 0))
        self.enterContext(patch.object(service_notices, '_WATCHED', 0))
        self.assertTrue(self.ok('state')['options']['tell_lost'])
        self.connect()
        until(lambda: self.service.notices._on)
        Session.alive = set()
        self.sessions[-1].settle()
        until(lambda: told)
        self.assertEqual(told, [tray_texts.words(self.service.language())('noticeLost')])
        self.ok('save_options', tell_lost=False)
        self.assertFalse(self.ok('state')['options']['tell_lost'])
        until(lambda: not self.service.notices._on)


if __name__ == '__main__':
    unittest.main()
