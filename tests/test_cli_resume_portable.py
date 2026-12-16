"""Both installed entry points must identify the same interrupted command."""
import hashlib
import json
from unittest.mock import patch
import unittest

from proxy_workbench import cli_resume, proxytool as p
from tests import test_cli_resume_collection as resume


class PortableResume(unittest.TestCase):
    def setUp(self):
        self.case = resume.ResumeCollection()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.input = self.case.home / 'my-list.txt'
        self.input.write_text(resume.A + '\n' + resume.B + '\n')
        self.options = ('--allow-private-endpoints', '--input', str(self.input), '--no-sources')
        self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=[]))

    def test_move_after_pause_preserves_work_and_full_input_budget(self):
        for mode in ((), ('--check-as-collected',)):
            options = (*self.options, *mode, '--collect-max-bytes', str(self.input.stat().st_size))
            with self.subTest(mode=mode), patch.object(p, 'ROOT', self.case.home / 'mac'):
                self.case.cli(*options, interrupt=resume.B)
                self.assertEqual(self.case.hits, [resume.A, resume.B])
                previous = list(self.case.conn.execute("SELECT id FROM job WHERE kind='run' ORDER BY id"))
            with patch.object(p, 'ROOT', self.case.home / 'wheel'), patch.object(
                    p, '_local_address', side_effect=AssertionError('completed file reparsed')):
                self.case.cli(*options)
                self.assertEqual(self.case.hits, [resume.B])
                self.assertEqual(list(self.case.conn.execute(
                    "SELECT id FROM job WHERE kind='run' ORDER BY id")), previous)

    def test_legacy_digest_keeps_old_root_and_its_later_batches(self):
        old = {}
        def legacy(args):
            selection = {k:v for k,v in vars(args).items() if k not in ('data','stop_file','progress_file')}
            old['value'] = hashlib.sha256(json.dumps(selection, sort_keys=True, default=str).encode()).hexdigest()
            return (old['value'],)
        options = (*self.options, '--check-as-collected')
        with patch.object(cli_resume, '_run_identities', legacy):
            self.case.cli(*options, interrupt=resume.B)
        self.input.write_text(resume.C + '\n')
        self.case.cli(*options, interrupt=resume.C)
        self.case.cli(*options)
        self.assertEqual(self.case.hits, [resume.C])
        rows = list(self.case.conn.execute('SELECT kind,scope_json FROM job'))
        self.assertEqual(sum(kind=='run' for kind, _ in rows), 1)
        self.assertGreater(len(rows), 1)
        self.assertEqual({json.loads(s)['filters']['cli_run'] for _,s in rows}, {old['value']})

    def test_default_cannot_match_an_arbitrary_explicit_path_or_changed_budget(self):
        def keys(*args):
            parsed = p.parser().parse_intermixed_args(['run', *args])
            return set(cli_resume._run_identities(parsed))
        original = keys('--no-sources')
        self.assertEqual(len(original), 2)
        self.assertTrue(original.isdisjoint(keys('--no-sources','--sources',str(self.case.home/'sources.json'))))
        self.assertTrue(original.isdisjoint(keys('--no-sources','--collect-max-items','19')))
        self.assertTrue(original.isdisjoint(keys('--no-sources','--input',str(self.input))))
        self.assertTrue(original.isdisjoint(keys()))
        self.assertTrue(keys('--sources','a').isdisjoint(keys('--sources','b')))
        self.assertTrue(keys('--source-bundle','a').isdisjoint(keys('--source-bundle','b')))
