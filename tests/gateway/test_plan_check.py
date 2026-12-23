"""Offline `group-plan check`: static findings for CI, no data folder, no secrets echoed."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as cli
from proxy_workbench.gateway import server as gateway, group_plan, group_ports
from tests.support.offline_guard import offline_network


DE, US, AT = '0123456789abcdef', 'fedcba9876543210', 'aaaaaaaaaaaaaaaa'
SECRET = 'http://user:fixture-pass@192.0.2.7:8080'


class PlanCheckTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(self.guard, []))
        self.files = Path(self.enterContext(tempfile.TemporaryDirectory()))
        # check must not open a data folder, the config, the manager or a listener.
        for target, name in ((group_ports, 'GroupPorts'), (gateway, 'Background'),
                             (group_plan, '_check_folder'), (group_plan, '_read_config')):
            self.enterContext(patch.object(target, name, side_effect=AssertionError(name)))

    def write(self, payload, name='groups.yaml'):
        path = self.files / name
        path.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding='utf-8')
        return path

    def run_cli(self, *args, entry=group_plan.main):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = entry([*map(str, args)])
        return code, out.getvalue()

    @staticmethod
    def found(report):
        return {(item['code'], item.get('index'), item.get('field')) for item in report['errors']}

    def test_clean_file_passes_and_lists_what_needs_the_current_config(self):
        path = self.write(dict(schema=1, groups=[
            dict(id=DE, name='Germany', port=8901, country=' de ', protocol='socks5', tag='work'),
            dict(id=US, port=8902, limit_bytes=1000, period='month', pool_id=''),
            dict(id=AT, max_latency=900, limit_bytes=None)]))
        report = group_plan.check(path)
        self.assertTrue(report['ok'], report)
        self.assertEqual((report['errors'], report['warnings'], report['groups']), ([], [], 3))
        self.assertEqual(report['unverified'], [
            dict(code='group_exists', field='id', indexes=[0, 1, 2]),
            dict(code='port_unique_with_current', field='port', indexes=[0, 1]),
            dict(code='budget_usage_after_edit', field='limit_bytes', indexes=[1, 2])])
        code, out = self.run_cli('check', path)
        self.assertEqual((code, json.loads(out)), (0, report))
        # The top-level CLI routes to the same command and needs no --data.
        self.assertEqual(self.run_cli('group-plan', 'check', path, entry=cli.main)[0], 0)

    def test_all_problems_are_reported_with_index_and_field(self):
        text = json.dumps(dict(schema=1, groups=[
            dict(id=DE, port=True, name='', protocol='vless', country='Germany'),
            dict(id=US, port=70000, max_latency=1.5, limit_bytes=-1, period='week', tag=7),
            dict(id=DE, name='Copy'),
            dict(id=AT, port=8901, used_bytes=0, members=['x']),
            dict(id='B' * 16, port=8901),
            dict(id='1111111111111111', port=8901, pool_id=' padded'),
            'not a group',
            dict(name='No id'),
        ]))
        # A duplicate key inside a group survives as a finding instead of a silent override.
        text = text.replace('"name": "Copy"', '"name": "Copy", "name": "Again"')
        report = group_plan.check(self.write(text))
        self.assertFalse(report['ok'])
        self.assertEqual(self.found(report), {
            ('duplicate_field', 2, 'name'),
            ('invalid_type', 0, 'port'), ('invalid_value', 0, 'name'), ('invalid_value', 0, 'protocol'),
            ('invalid_value', 0, 'country'),
            ('invalid_value', 1, 'port'), ('invalid_type', 1, 'max_latency'), ('invalid_value', 1, 'limit_bytes'),
            ('invalid_value', 1, 'period'), ('invalid_type', 1, 'tag'),
            ('duplicate_group', 2, 'id'),
            ('unsupported_field', 3, 'used_bytes'), ('unsupported_field', 3, 'members'),
            ('invalid_group', 4, 'id'),
            ('duplicate_port', 5, 'port'), ('invalid_value', 5, 'pool_id'),
            ('invalid_group', 6, None), ('invalid_group', 7, 'id'),
        })
        conflict = next(item for item in report['errors'] if item['code'] == 'duplicate_port')
        duplicate = next(item for item in report['errors'] if item['code'] == 'duplicate_group')
        # Group 4 has an invalid id, so its port is not compared or promised.
        self.assertEqual((conflict['first'], duplicate['first']), (3, 0))
        self.assertEqual(report['unverified'][0]['indexes'], [0, 1, 3, 5])
        code, out = self.run_cli('check', self.write(text))
        self.assertEqual(code, 1)
        for value in ('Copy', 'Again', 'vless', 'Germany', 'week', 'No id', 'not a group', 'padded', 'BBBB'):
            self.assertNotIn(value, out)

    def test_secrets_are_located_but_never_repeated(self):
        unknown = 'socks5://admin:fixture-key@198.51.100.9:1080'
        text = json.dumps({'schema': 1, 'groups': [
            dict(id=DE, name='Fine'),
            {'id': US, 'tag': SECRET},
            {'id': AT, unknown: 'x'},
        ]})
        report = group_plan.check(self.write(text))
        secrets = [item for item in report['errors'] if item['code'] == 'secret_in_file']
        self.assertIn(dict(code='secret_in_file', index=1, field='tag'), secrets)
        # Unknown keys are input text: located by index, the name is withheld.
        self.assertTrue(any(item.get('index') == 2 and item['field'] is None for item in secrets), secrets)
        code, out = self.run_cli('check', self.write(text))
        self.assertEqual(code, 1)
        for value in (SECRET, 'fixture-pass', '192.0.2.7', 'fixture-key', '198.51.100.9'):
            self.assertNotIn(value, out)

    def test_document_and_file_level_problems(self):
        cases = {
            'json_subset_required': f'schema: 1\ngroups:\n  - id: {DE}  # comment\n',
            'invalid_json': '{"schema": 1,\n "groups": [\n  {"id": "%s",}\n ]}' % DE,
            'invalid_encoding': b'{"schema": 1, "groups": ["\xff"]}',
        }
        for code, payload in cases.items():
            path = self.files / 'case.json'
            path.write_bytes(payload if isinstance(payload, bytes) else payload.encode('utf-8'))
            report = group_plan.check(path)
            self.assertEqual([item['code'] for item in report['errors']], [code])
            self.assertFalse(report['ok'])
        self.assertEqual(group_plan.check(self.files / 'case.json')['groups'], 0)
        broken = self.write('{"schema": 1,\n "groups": [\n  {"id": "%s",}\n ]}' % DE)
        self.assertEqual(group_plan.check(broken)['errors'], [dict(code='invalid_json', line=3, column=28)])
        self.assertEqual(group_plan.check(self.write('{"schema":1,"groups":[{"id":"%s","max_latency":NaN}]}'
                                                     % DE))['errors'], [dict(code='invalid_json')])
        self.assertEqual(group_plan.check(self.files / 'missing.json')['errors'], [dict(code='invalid_file')])
        link = self.files / 'link.json'
        link.symlink_to(self.write(dict(schema=1, groups=[])))
        self.assertEqual(group_plan.check(link)['errors'], [dict(code='invalid_file')])
        self.assertEqual(group_plan.check(self.write(' ' * (group_plan.MAX_BYTES + 1)))['errors'],
                         [dict(code='file_too_large')])
        report = group_plan.check(self.write('{"schema": 2, "schema": 1, "groups": {}, "extra": 1}'))
        self.assertEqual(self.found(report), {('duplicate_field', None, 'schema'),
                                              ('invalid_document', None, 'schema'),
                                              ('invalid_document', None, 'groups'),
                                              ('invalid_document', None, None)})
        report = group_plan.check(self.write(dict(schema=True, groups=[dict(id=DE)] * 2)))
        self.assertEqual(self.found(report), {('invalid_document', None, 'schema'), ('duplicate_group', 1, 'id')})
        self.assertEqual(self.found(group_plan.check(self.write(dict(schema=1, groups=[{}] * 257)))) &
                         {('invalid_document', None, 'groups')}, {('invalid_document', None, 'groups')})
        self.assertEqual(self.found(group_plan.check(self.write([1]))), {('json_subset_required', None, None)})

    def test_warnings_fail_only_in_strict_mode(self):
        empty = self.write(dict(schema=1, groups=[]))
        self.assertEqual(group_plan.check(empty)['warnings'], [dict(code='no_groups')])
        self.assertEqual(self.run_cli('check', empty)[0], 0)
        self.assertEqual(self.run_cli('check', '--strict', empty)[0], 1)
        bare = self.write(dict(schema=1, groups=[dict(id=DE)]))
        self.assertEqual(group_plan.check(bare)['warnings'], [dict(code='no_fields', index=0)])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as usage:
            group_plan.main(['check'])
        self.assertEqual(usage.exception.code, 2)

    def test_static_value_rules_match_the_group_manager(self):
        samples = dict(
            name=['A', 'Germany fast', '', ' x', 'x' * 81, 'a/b', 5, None, SECRET],
            port=[1, 65535, 0, 65536, '80', True, 1.0, None],
            protocol=['all', 'http', 'socks5', 'vless', 'ALL', 1, None],
            country=['DE', ' at ', '', 'DEU', 'D1', 1, None],
            max_latency=[0, 2**53 - 1, 2**53, -1, 1.5, False, None],
            tag=['', 'work', 'x' * 41, ' x', 3, None],
            pool_id=['', 'pool-1', 'x' * 129, 'p/q', 3, None],
            limit_bytes=[None, 0, 2**53 - 1, 2**53, -1, '1', True],
            period=['total', 'day', 'month', 'week', '', 1, None],
        )
        base = dict(group_plan._BASELINE, id=DE)
        for field, values in samples.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    item = dict(base, **{field: value})
                    if field == 'country' and isinstance(value, str):
                        item[field] = value.strip().upper()
                    try:
                        group_ports._validate(item)
                        accepted = type(value) is not bool or field not in ('port', 'max_latency', 'limit_bytes')
                    except (group_ports.GroupPortError, ValueError, TypeError, KeyError):
                        accepted = False
                    self.assertEqual(group_plan._value_problem(field, value) is None, accepted)


class SharedContractTests(unittest.TestCase):
    """plan/apply keep their first-error contract while sharing the structural rules."""

    def setUp(self):
        self.enterContext(offline_network())

    def refuse(self, doc):
        with self.assertRaises(group_plan.PlanError) as caught:
            group_plan.parse_desired(doc)
        return caught.exception.payload()

    def test_parse_desired_raises_the_first_check_finding(self):
        cases = [
            (dict(schema=1, groups=[], extra=1), dict(error='invalid_document')),
            (dict(schema=1, groups=[dict(id=DE, tag=SECRET), 'x']), dict(error='secret_in_file')),
            (dict(schema=1, groups=[dict(id=DE), dict(id=US, used_bytes=1), dict(name='x')]),
             dict(error='unsupported_field', index=1)),
            (dict(schema=1, groups=[dict(name='x'), dict(id=DE, used_bytes=1)]),
             dict(error='invalid_group', index=0)),
            (dict(schema=1, groups=[dict(id=DE), dict(id=DE)]), dict(error='duplicate_group', index=1)),
        ]
        for doc, payload in cases:
            with self.subTest(payload=payload):
                self.assertEqual(self.refuse(doc), payload)
        # Value errors stay with plan, which judges them against the current group.
        desired = group_plan.parse_desired(dict(schema=1, groups=[dict(id=DE, port=True, country=' at ')]))
        self.assertEqual(desired, dict(groups=[dict(id=DE, port=True, country='AT')]))

    def test_a_clean_check_plans_against_a_synthetic_folder(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        os.chmod(home, 0o700)
        (home / 'exports').mkdir()
        self.enterContext(patch.object(gateway, 'Background', side_effect=AssertionError('listener')))
        manager = group_ports.GroupPorts(home)
        identifier = manager.action(dict(action='save', name='Germany', port=18901))['groups'][0]['id']
        manager.close()
        path = home.parent / f'{home.name}-desired.json'
        path.write_text(json.dumps(dict(schema=1, groups=[dict(id=identifier, port=18902)])), encoding='utf-8')
        self.addCleanup(path.unlink)
        before = (home / group_ports.CONFIG).read_bytes()
        self.assertTrue(group_plan.check(path)['ok'])
        preview = group_plan.plan(home, group_plan.read_desired(path))
        self.assertEqual(preview['changes'][0]['changes'], {'port': {'from': 18901, 'to': 18902}})
        self.assertEqual((home / group_ports.CONFIG).read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
