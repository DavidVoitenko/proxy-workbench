"""The `recover` action of the open-internet page after somebody else has changed the proxy.

As in the application, every part has a switch object of its own. The settings and the
journal are those of an imaginary computer.
"""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import system_proxy, system_proxy_runtime
from proxy_workbench.unblock import service
from tests import test_unblock_service as base
from tests.test_unblock_service import link, until


PORT = 41234
OURS = system_proxy.MacOS.target(PORT)
FOREIGN = {'HTTPEnable': 1, 'HTTPProxy': '127.0.0.1', 'HTTPPort': 7890, 'HTTPSEnable': 0}
TURNED_OFF = dict(OURS, HTTPEnable=0, HTTPSEnable=0)
MIXED = dict(OURS, HTTPSPort=7890)


class Conflict(base.Case):
    def setUp(self):
        super().setUp()
        folder = self.data / 'system-proxy'
        self.enterContext(patch.object(system_proxy_runtime, 'default_dir', return_value=folder))
        self.enterContext(patch.object(system_proxy_runtime, 'native',
                                       return_value=(system_proxy.MacOS, self.adapter)))
        self.service.manager = None
        self.switch = system_proxy.Switch(folder, system_proxy.MacOS, self.adapter)

    def archives(self):
        return len(list(self.switch.directory.glob('system-proxy-released-*.json')))

    def connected(self):
        self.connect('One', system_proxy=True)
        until(lambda: self.view()['system_proxy'])
        self.assertIs(self.ok('state')['recovery'], False)

    def changed(self, fields):
        """The page is connected when another program or the person changes the proxy."""
        self.connected()
        self.adapter.fields = dict(fields)
        until(lambda: 'system_proxy_changed' in self.codes())
        until(lambda: not self.service.connection._turn.locked())
        self.assertEqual((self.view()['phase'], self.view()['system_proxy']), ('connected', False))

    def left(self, port, fields, mark=PORT):
        """What an application that disappeared leaves behind, with later settings of somebody else."""
        self.adapter.fields = {'HTTPEnable': 0}
        with self.switch._guard():
            self.switch._save(self.switch._record(self.adapter.read(), port))
        self.adapter.fields = dict(fields)
        self.service.marks.set(system_proxy=mark)

    def recover(self, **fields):
        row = self.job('recover', **fields)
        return row['state'], row['code'], row['result']

    def last(self):
        row = self.ok('state')['events'][-1]
        return row['code'], row.get('reason')

    def test_settings_without_anything_of_ours_do_not_block_the_next_start(self):
        self.changed(FOREIGN)
        until(lambda: not self.switch.journal.exists())
        self.assertEqual((self.adapter.fields, self.archives()), (FOREIGN, 1))
        self.assertIs(self.ok('state')['recovery'], False)
        self.assertFalse(self.service.left_behind())
        self.ok('start', system_proxy=True)
        until(lambda: self.view()['system_proxy'])
        self.assertEqual(self.adapter.fields, OURS)
        self.ok('stop')
        self.phase('stopped')
        self.assertEqual(self.adapter.fields, FOREIGN)
        self.assertNotIn('system_proxy_failed', self.codes(), self.ok('state')['events'])

    def test_a_proxy_that_the_person_turned_off_is_settled_by_recover(self):
        self.changed(TURNED_OFF)
        self.assertTrue(self.switch.journal.exists())
        self.assertIs(self.ok('state')['recovery'], True, 'the button is there while the connection runs')
        self.ok('start', system_proxy=True)
        until(lambda: 'system_proxy_failed' in self.codes())
        until(lambda: not self.service.connection.starting)
        self.assertEqual(self.last(), ('system_proxy_failed', 'recovery_pending'))
        self.assertEqual(self.codes().count('system_proxy_failed'), 1)
        writes = len(self.adapter.writes)
        self.assertEqual(self.recover(), ('done', None, dict(state='released')))
        self.assertEqual(self.last(), ('system_proxy_changed', None))
        self.assertEqual((self.adapter.fields, len(self.adapter.writes)), (TURNED_OFF, writes))
        self.assertIs(self.ok('state')['recovery'], False)
        self.assertFalse(self.switch.journal.exists())
        self.ok('start', system_proxy=True)
        until(lambda: self.view()['system_proxy'])
        self.assertEqual(self.adapter.fields, OURS)

    def test_the_offer_survives_the_end_of_the_connection_and_a_restart(self):
        self.changed(TURNED_OFF)
        self.ok('stop')
        self.phase('stopped')
        self.assertIs(self.ok('state')['recovery'], True)
        self.service.close()
        self.service = self.make()
        self.addCleanup(self.service.close)
        self.service.manager = None
        self.assertTrue(self.service.left_behind())
        self.ok('state')
        until(lambda: 'system_proxy_failed' in self.codes())
        self.assertEqual(self.last(), ('system_proxy_failed', 'recovery_pending'))
        self.assertEqual((self.adapter.fields, self.archives()), (TURNED_OFF, 0), 'nobody was asked')
        self.assertEqual(self.recover()[0], 'done')
        self.assertIs(self.ok('state')['recovery'], False)

    def test_our_address_in_use_is_kept_only_when_the_person_insists(self):
        self.changed(MIXED)
        self.assertEqual(self.recover(), ('failed', 'system_proxy_failed', None))
        self.assertEqual(self.last(), ('system_proxy_failed', 'settings_changed'))
        self.assertTrue(self.switch.journal.exists())
        self.assertIs(self.ok('state')['recovery'], True)
        self.assertEqual(self.act('recover', keep='yes')['code'], 'invalid_request')
        self.assertEqual(self.recover(keep=True)[0], 'done')
        self.assertEqual((self.adapter.fields, self.archives()), (MIXED, 1))
        self.assertIs(self.ok('state')['recovery'], False)

    def test_turning_the_mixed_proxy_off_makes_recover_work_without_insisting(self):
        self.changed(MIXED)
        self.assertEqual(self.recover()[0], 'failed')
        self.adapter.fields = dict(MIXED, HTTPEnable=0, HTTPSEnable=0)
        self.assertEqual(self.recover()[2], dict(state='released'))

    def test_after_a_crash_foreign_settings_are_kept_and_the_record_is_closed(self):
        self.left(PORT, FOREIGN)
        self.ok('state')
        until(lambda: not self.service.left_behind())
        self.assertEqual((self.adapter.fields, self.adapter.writes, self.archives()), (FOREIGN, [], 1))
        self.assertEqual(self.codes(), ['system_proxy_changed'])

    def test_recover_still_restores_what_can_be_restored(self):
        self.adapter.compare_exchange, exchange = lambda *_: (_ for _ in ()).throw(OSError), self.adapter.compare_exchange
        self.left(PORT, OURS)
        self.ok('state')
        until(lambda: 'system_proxy_failed' in self.codes())
        self.assertEqual(self.recover(keep=True)[1], 'system_proxy_failed')
        self.assertEqual(self.last(), ('system_proxy_failed', 'write_failed'))
        self.assertTrue(self.switch.journal.exists(), 'a restorable record is never given up')
        self.adapter.compare_exchange = exchange
        self.assertEqual(self.recover(), ('done', None, dict(state='restored')))
        self.assertEqual((self.adapter.fields, self.archives()), ({'HTTPEnable': 0}, 0))
        self.assertEqual(self.recover(), ('done', None, dict(state=None)), 'nothing is left to do')

    def test_a_record_with_an_older_port_can_be_settled_from_this_page(self):
        """The note of the port may be newer than the record. That was a dead end."""
        self.left(5555, dict(system_proxy.MacOS.target(5555), HTTPSEnable=0, HTTPEnable=0), mark=None)
        self.connect('One', system_proxy=True)
        until(lambda: 'system_proxy_failed' in self.codes())
        until(lambda: not self.service.connection.starting)
        self.assertIs(self.ok('state')['recovery'], True)
        self.assertEqual(self.recover()[2], dict(state='released'))
        self.ok('start', system_proxy=True)
        until(lambda: self.view()['system_proxy'])

    def test_a_working_switch_is_not_disturbed(self):
        self.connected()
        self.assertEqual(self.recover(), ('done', None, dict(state=None)))
        self.assertTrue(self.view()['system_proxy'])
        self.assertEqual((self.adapter.fields, self.service.marks.get('system_proxy')), (OURS, PORT))
        self.assertTrue(self.switch.journal.exists())

    def test_the_panel_settles_a_foreign_change_when_the_application_starts(self):
        self.left(PORT, FOREIGN)
        self.service.close()
        with patch.object(service.Service, 'patience', .2):
            panel = service.Panel(SimpleNamespace(app=SimpleNamespace(data=self.data)))
            self.addCleanup(panel.close)
            until(lambda: self.archives() == 1)
            until(lambda: not panel.service.left_behind())
        self.assertEqual((self.adapter.fields, self.adapter.writes), (FOREIGN, []))


if __name__ == '__main__':
    unittest.main()
