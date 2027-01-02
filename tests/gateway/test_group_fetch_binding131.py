"""Look up an existing loopback group without dialing or selecting an upstream."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import group_ports
from tests.gateway import test_group_ports as ports
from tests.support.gateway_support import export_row


class FetchBinding(unittest.TestCase):
    setUp = ports.GroupPortTests.setUp
    open = ports.GroupPortTests.open
    save = ports.GroupPortTests.save
    action = ports.GroupPortTests.action
    publish = ports.GroupPortTests.publish

    def group(self, country='DE'):
        port = ports.free_port()
        upstream_port = 18081 if port != 18081 else 18082
        self.publish([export_row(f'http://127.0.0.1:{upstream_port}', country='DE')])
        return self.save(name='Synthetic', port=port, country=country)

    def rejected(self, code, identifier, **options):
        with self.assertRaises(group_ports.GroupPortError) as caught:
            self.manager.fetch_binding(identifier, **options)
        self.assertEqual((caught.exception.code, str(caught.exception)), (code, code))

    def test_strict_id_and_country_without_start_or_selection(self):
        group = self.group()
        key = group['id']
        with patch.object(group_ports.gateway, 'Background', side_effect=AssertionError):
            for value in (group['name'], group['port'], None, [], {}, True, 'not-an-id', 'a' * 17):
                self.rejected('unknown_group', value)
            self.rejected('group_not_running', key, country='DE')
        self.assertFalse(self.manager._listeners)
        self.action(group, 'start')
        listener = self.manager._listeners[key]
        with patch.object(listener.gateway.pool, 'reserve', side_effect=AssertionError), \
                patch.object(group_ports.gateway, 'open_tunnel', side_effect=AssertionError):
            binding = self.manager.fetch_binding(key, country='DE')
            self.assertIsInstance(binding, group_ports.ListenerBinding)
            self.assertIs(binding.listener, listener)
            self.assertEqual((binding.host, binding.port), ('127.0.0.1', group['port']))
            self.assertEqual(self.manager.fetch_binding(key), binding)
            for value in ('de', ' DE', 'DE ', 'DE,FR', '', 'D', 'ＤＥ', 12, True, ['DE']):
                self.rejected('invalid_country', key, country=value)
            self.rejected('country_mismatch', key, country='FR')
            self.assertTrue(self.manager.verify_listener_binding(binding))

    def test_no_country_filter_cannot_satisfy_an_explicit_country(self):
        group = self.group(country='')
        self.action(group, 'start')
        self.rejected('country_mismatch', group['id'], country='DE')
        self.assertEqual(self.manager.fetch_binding(group['id']).port, group['port'])

    def test_live_identity_and_recheck_reject_stale_or_substituted_port(self):
        group = self.group()
        self.action(group, 'start')
        key = group['id']
        binding = self.manager.fetch_binding(key)
        listener = binding.listener
        wrong = 18083 if binding.port != 18083 else 18084
        for field, value in (('listen_host', '192.0.2.1'), ('lan', True), ('port', wrong)):
            with patch.object(listener, field, value):
                self.rejected('binding_mismatch', key)
        with patch.object(listener, 'port', wrong), \
                patch.dict(self.manager._active_bindings, {key: replace(binding, port=wrong)}):
            self.rejected('binding_mismatch', key)
        with patch.object(listener.server, 'is_serving', return_value=False):
            self.rejected('binding_mismatch', key)
        with patch.object(self.manager, 'verify_listener_binding', return_value=False):
            self.rejected('binding_mismatch', key)
        self.action(group, 'stop')
        self.assertFalse(self.manager.verify_listener_binding(binding))
        self.action(group, 'start')
        replacement = self.manager.fetch_binding(key)
        self.assertNotEqual(replacement.route_binding, binding.route_binding)
        self.assertFalse(self.manager.verify_listener_binding(binding))
        self.manager.path.write_text('{broken', encoding='utf-8')
        self.rejected('invalid_config', key)
        self.assertFalse(self.manager.verify_listener_binding(replacement))

    def test_saving_another_group_keeps_the_running_one_usable(self):
        group = self.group()
        self.action(group, 'start')
        binding = self.manager.fetch_binding(group['id'])
        other = ports.free_port()
        while other == group['port']:
            other = ports.free_port()
        self.save(name='Unrelated', port=other)
        self.assertEqual(self.manager.fetch_binding(group['id']), binding)
        self.assertTrue(self.manager.verify_listener_binding(binding))
        self.manager.path.write_text('{broken', encoding='utf-8')
        self.assertFalse(self.manager.verify_listener_binding(binding))
