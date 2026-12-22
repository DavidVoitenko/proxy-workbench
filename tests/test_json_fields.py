from importlib import import_module
import json
import unittest

from proxy_workbench.json_fields import unique_fields


class JsonFieldsTests(unittest.TestCase):
    def test_order_and_empty_object(self):
        value = json.loads('{"z":{},"a":null}', object_pairs_hook=unique_fields)
        self.assertEqual(list(value.items()), [('z', {}), ('a', None)])

    def test_duplicate_fields_raise_exact_error_at_any_depth(self):
        for raw in ('{"a":0,"a":1}', '{"outer":{"a":0,"a":1}}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError) as caught:
                json.loads(raw, object_pairs_hook=unique_fields)
            self.assertIs(type(caught.exception), ValueError)
            self.assertEqual(caught.exception.args, ('duplicate_field',))

    def test_existing_hooks_preserve_order_and_exact_duplicate_errors(self):
        hooks = (
            ('route_policy', 'unique_fields', ('duplicate_field',)),
            ('vpn_conflicts', '_unique', ('duplicate_field',)),
            ('orphan_evidence', 'unique_fields', ('duplicate field',)),
            ('vpn_distribution', '_unique', ()),
            ('dns_lab', '_unique', ()),
            ('vpn_controller', '_reject_duplicates', ('duplicate key',)),
            ('vpn_platform_evidence', '_unique', ('duplicate key',)),
            ('device_usage', '_unique_pairs', ('duplicate key',)),
            ('local_explanation', '_unique_json_object', ('duplicate_json_key',)),
            ('local_ollama', '_unique', ()),
            ('research_report', '_unique', ()),
            ('tailnet_local', '_unique', ()),
            ('export_templates', '_unique_keys', ()),
        )
        for module, name, args in hooks:
            with self.subTest(module=module):
                hook = getattr(import_module('proxy_workbench.' + module), name)
                self.assertEqual(list(hook([('b', 2), ('a', 1)]).items()), [('b', 2), ('a', 1)])
                with self.assertRaises(ValueError) as caught:
                    json.loads('{"outer":{"x":1,"x":2}}', object_pairs_hook=hook)
                self.assertIs(type(caught.exception), ValueError)
                self.assertEqual(caught.exception.args, args)

    def test_streaming_and_sized_hooks_keep_their_distinct_input_contracts(self):
        from proxy_workbench.json_fields import unique_pairs, unique_sized_pairs

        def pairs():
            yield ('a', 1)
            yield ('a', 2)
            raise RuntimeError('later input')

        with self.assertRaises(ValueError) as caught:
            unique_pairs(pairs())
        self.assertEqual(caught.exception.args, ())
        with self.assertRaisesRegex(RuntimeError, 'later input'):
            unique_sized_pairs(pairs())

    def test_gui_readers_keep_their_public_duplicate_errors(self):
        from io import BytesIO
        from types import SimpleNamespace
        from proxy_workbench.gui_diagnostics import DiagnosticsMixin
        from proxy_workbench.gui_strict_post import StrictPostMixin

        raw = '{"outer":{"x":1,"x":2}}'
        with self.assertRaises(ValueError) as caught:
            DiagnosticsMixin.diagnostics_bundle(None, {'action': 'save', 'text': raw})
        self.assertEqual(caught.exception.args, ('Проверьте JSON в предпросмотре пакета.',))
        request = SimpleNamespace(headers={'Content-Length': str(len(raw))},
                                  rfile=BytesIO(raw.encode()), respond=lambda status, body: (status, body))
        self.assertEqual(StrictPostMixin._strict_post(request, '/api/source-proposal'),
                         (400, {'error': 'Invalid request.', 'code': 'invalid_request'}))
        self.assertTrue(request.close_connection)
