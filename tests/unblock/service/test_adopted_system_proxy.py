"""After an update that kept the connection the computer uses it again, and not only the programs with the port in them."""
from types import SimpleNamespace

from proxy_workbench.desktop.updates.handover import PendingAdoption
from proxy_workbench.network import system_proxy
from proxy_workbench.unblock.connection import runtime
from tests.unblock.connection.test_unblock_wake import make_node, make_session
from tests.unblock.service.test_unblock_service import Case, until


class AdoptedSystemProxy(Case):
    def update(self, **options):
        """The old program ends and hands the running session over to a new service of the same folder."""
        self.connect('One', **options)
        if options.get('system_proxy'):
            until(lambda: self.view()['system_proxy'])
        old = self.sessions[-1]
        settings, nodes, instance = old.options, old.nodes, old._instance
        self.service.close()
        self.assertEqual(self.adapter.fields, {}, 'the old program gives the settings back')
        self.adapter.writes.clear()
        fresh = self.service = self.make()
        self.assertTrue(old.system is None or old.system.status()['state'] == 'off')
        old.phase, old.nodes, old.options, old.system, old._instance = 'on', nodes, settings, None, instance
        old.settle()
        adoption = SimpleNamespace(port=old.port, options=settings, live=nodes)
        PendingAdoption(None, old, adoption).attach_to_service(fresh)
        return fresh

    def test_the_computer_uses_the_connection_again(self):
        self.update(system_proxy=True).open()
        until(lambda: self.adapter.fields == system_proxy.MacOS.target(41234))
        self.assertTrue(until(lambda: self.view()['system_proxy']))
        self.assertEqual(self.phase('connected')['port'], 41234)
        self.ok('stop')
        self.phase('stopped')
        self.assertEqual(self.adapter.fields, {})

    def test_also_when_the_old_program_has_left_its_note(self):
        fresh = self.update(system_proxy=True)
        fresh.marks.set(system_proxy=41234)
        fresh.open()
        until(lambda: self.adapter.fields == system_proxy.MacOS.target(41234))
        self.assertTrue(until(lambda: self.view()['system_proxy']))

    def test_a_person_without_the_system_proxy_stays_without_it(self):
        self.ok('save_options', system_proxy=False)
        fresh = self.update(system_proxy=False)
        fresh.open()
        self.phase('connected')
        self.assertFalse(until(lambda: not fresh.connection.adopted) and self.view()['system_proxy'])
        self.assertEqual(self.adapter.writes, [])


class HandedOverSession(Case):
    def test_the_old_program_returns_the_settings_before_it_leaves(self):
        """Otherwise the new one could find them taken and would never ask for them again."""
        session, core, controller = make_session(str(self.data), [make_node('node-a')], {'node-a': 10})
        calls = []
        session._system = SimpleNamespace(disable=lambda: calls.append('disable'), status=lambda: dict(state='off'))
        core.close, controller.close = lambda: calls.append('core'), lambda: None
        session._handed_over = True
        session.stop()
        self.assertEqual(calls, ['disable'])
        self.assertIsInstance(session, runtime.Session)
