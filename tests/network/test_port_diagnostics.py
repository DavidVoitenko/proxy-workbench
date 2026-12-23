"""Saved port evidence is local, advisory and independent of running services."""
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import i18n
from proxy_workbench.network import port_diagnostics as ports
from tests.support.offline_guard import offline_network


class PortDiagnostics(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'private-folder'
        self.data.mkdir()
        self.enterContext(patch.object(i18n, 'LANG', 'en'))

    def write(self, name, value):
        (self.data / name).write_text(json.dumps(value), encoding='utf-8')

    def report(self, port=0, api_port=8765, gateway_port=8899):
        result = ports.inspect(self.data, port=port, api_port=api_port, gateway_port=gateway_port)
        self.assertIs(result['owner_verified'], False)
        for key in ('conflicts', 'group_count', 'duplicate_group_ports'):
            self.assertIs(type(result[key]), int)
        for row in result['ports']:
            self.assertIs(row['owner_verified'], False)
            self.assertIs(type(row['group_count']), int)
            self.assertTrue(row['detail'])
            self.assertTrue(row['action'])
        serialized = json.dumps(result, ensure_ascii=False)
        for private in (str(self.home), 'private-', 'a' * 32, 'hidden.invalid', 'secret-value'):
            self.assertNotIn(private, serialized)
        return result

    def test_only_the_three_local_settings_files_are_read(self):
        self.write('gui-address.json', dict(port=8765, instance='a'*32))
        self.write('api-gateway-config.json', dict(listen_port=8899, listen_host='hidden.invalid', revision=3))
        self.write('group-ports.json', dict(schema=1, groups=[dict(port=8901, name='private-group')]))
        self.write('gui-settings.json', dict(token='secret-value', port=8765))
        before = {path.name: path.read_bytes() for path in self.data.iterdir()}
        with patch.object(socket, 'socket', side_effect=AssertionError('unexpected socket')), \
                patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')), \
                patch.object(sqlite3, 'connect', side_effect=AssertionError('unexpected database')), \
                patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')), \
                patch.object(os, 'open', wraps=os.open) as opened:
            result = self.report(port=8901)
        self.assertCountEqual([call.args[0].name for call in opened.call_args_list],
                              ['gui-address.json', 'api-gateway-config.json', 'group-ports.json'])
        self.assertEqual(before, {path.name: path.read_bytes() for path in self.data.iterdir()})
        self.assertEqual(result['sources'], dict(gui='ok', gateway='ok', groups='ok'))
        api, gateway, gui = result['ports']
        self.assertEqual((api['gui_marker'], api['conflict']), (True, False))
        self.assertEqual((gateway['gateway_config'], gateway['conflict']), (True, False))
        self.assertEqual((gui['requested_by'], gui['group_count'], gui['conflict']), (['gui_port'], 1, True))
        self.assertEqual(result['conflicts'], 1)
        self.assertIn('Group ports', gui['action'])
        self.assertIn('unverified', api['detail'])

    def test_one_row_per_requested_number_and_no_unrequested_port_disclosure(self):
        self.write('group-ports.json', dict(schema=1, reserved=['private-value'], groups=[
            dict(port=8899, name='private-one'), dict(port=8899, tag='secret-value'),
            dict(port=51432), dict(port=51432), dict(port=51321)]))
        result = self.report(port=8765)
        first, second = result['ports']
        self.assertEqual(first['requested_by'], ['api_port', 'gui_port'])
        self.assertEqual(second['requested_by'], ['gateway_port'])
        self.assertEqual((first['group_count'], second['group_count']), (0, 2))
        self.assertEqual((result['conflicts'], result['group_count'], result['duplicate_group_ports']), (2, 5, 2))
        self.assertIn('--api-port', first['action'])
        self.assertIn('--port', first['action'])
        self.assertNotIn('51432', json.dumps(result))
        self.assertNotIn('51321', json.dumps(result))

    def test_new_data_directory_never_created_and_all_three_roles_can_collide(self):
        self.data = self.data / 'missing'
        result = self.report(port=65535, api_port=65535, gateway_port=65535)
        self.assertFalse(self.data.exists())
        self.assertEqual(set(result['sources'].values()), {'missing'})
        row, = result['ports']
        self.assertEqual(row['requested_by'], ['api_port', 'gateway_port', 'gui_port'])
        self.assertEqual((row['port'], row['conflict'], result['conflicts']), (65535, True, 1))

    def test_automatic_invalid_and_excluded_roles_never_collide(self):
        result = self.report(port=0, api_port=0, gateway_port=0)
        self.assertEqual((result['ports'], result['conflicts']), ([], 0))
        self.assertEqual(result['dynamic'], ['api_port', 'gateway_port', 'gui_port'])
        result = self.report(port=None, api_port=1, gateway_port=True)
        self.assertEqual(result['invalid'], ['gateway_port'])
        self.assertEqual(result['ports'][0]['requested_by'], ['api_port'])
        result = self.report(port='private-invalid', api_port=-1, gateway_port=65536)
        self.assertEqual(result['invalid'], ['api_port', 'gateway_port', 'gui_port'])
        self.assertEqual(result['ports'], [])

    def test_malformed_data_never_guesses_or_hides_requested_collisions(self):
        self.write('gui-address.json', dict(port=8765, instance='private-invalid'))
        (self.data / 'api-gateway-config.json').write_bytes(b'{"listen_port":8765,"listen_port":8899}')
        for doc in (dict(schema=True, groups=[]), dict(schema=2, groups=[]), [], dict(schema=1, groups={}),
                    *(dict(schema=1, groups=[dict(port=p)]) for p in (False, 0, '8765', 1.0, 65536))):
            with self.subTest(doc=doc):
                self.write('group-ports.json', doc)
                result = self.report(port=8765)
                self.assertEqual(set(result['sources'].values()), {'invalid'})
                self.assertEqual(result['group_count'], 0)
                self.assertEqual(result['conflicts'], 1)
                self.assertFalse(result['ports'][0]['gui_marker'])
                self.assertFalse(result['ports'][1]['gateway_config'])

    def test_bad_group_file_does_not_hide_independent_hints(self):
        self.write('gui-address.json', dict(port=8765, instance='a'*32))
        (self.data / 'group-ports.json').write_bytes(b'\xff')
        self.assertTrue(self.report()['ports'][0]['gui_marker'])
        with patch.object(ports, '_GROUP_LIMIT', 8):
            self.write('group-ports.json', dict(schema=1, groups=[]))
            self.assertEqual(self.report()['sources']['groups'], 'too_large')
        with patch.object(os, 'open', side_effect=PermissionError('private-folder')):
            self.assertEqual(self.report()['sources']['gui'], 'unreadable')

    def test_directory_and_symlink_are_never_opened(self):
        (self.data / 'gui-address.json').mkdir()
        target = self.home / 'private-settings'
        target.write_text('{"listen_port":8765}', encoding='utf-8')
        try:
            (self.data / 'api-gateway-config.json').symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest('symbolic links unavailable')
        with patch.object(os, 'open', side_effect=AssertionError('unexpected file access')):
            sources = self.report()['sources']
        self.assertEqual(sources, dict(gui='unsafe', gateway='unsafe', groups='missing'))

    def test_language_affects_only_messages(self):
        english = self.report(port=7777)['ports'][-1]
        with patch.object(i18n, 'LANG', 'ru'):
            russian = self.report(port=7777)['ports'][-1]
        for item in (english, russian):
            self.assertIn('--port 0', item.pop('action'))
            self.assertTrue(item.pop('detail'))
        self.assertEqual(english, russian)

    def test_gateway_hint_on_api_number_is_advisory_only(self):
        self.write('api-gateway-config.json', dict(listen_port=8765, listen_host='hidden.invalid'))
        api = self.report()['ports'][0]
        self.assertTrue(api['gateway_config'])
        self.assertFalse(api['conflict'])
        self.assertIn('--api-port', api['action'])
        self.write('api-gateway-config.json', dict(listen_port=0))
        result = self.report()
        self.assertEqual(result['sources']['gateway'], 'ok')
        self.assertFalse(any(row['gateway_config'] for row in result['ports']))

    def test_only_the_selected_folder_is_considered(self):
        self.write('group-ports.json', dict(schema=1, groups=[dict(port=8765)]))
        other = self.home / 'other'
        other.mkdir()
        self.data = other
        result = self.report()
        self.assertEqual((result['conflicts'], result['group_count']), (0, 0))

    def test_absence_of_an_active_group_is_never_inferred_from_its_traffic_reservation(self):
        entry = dict(port=8765, name='private-group', id='b' * 16)
        self.write('group-ports.json', dict(schema=1, groups=[entry], reserved=[]))
        first = self.report()
        self.write('group-ports.json', dict(schema=1, groups=[entry], reserved=[entry['id']]))
        self.assertEqual(first, self.report())
