"""Both installed entry points must identify the same interrupted command."""
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest

from proxy_workbench.cli import resume as cli_resume
from proxy_workbench.proxies.checks import engine as p
from proxy_workbench.proxies.sources import catalog as source_catalog
from tests.proxies.checks import test_cli_resume_collection as resume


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

    def test_explicit_catalog_path_keeps_its_identity_across_installations(self):
        def keys(*args):
            parsed = p.parser().parse_intermixed_args(['run', *args])
            return cli_resume._run_identities(parsed)
        with patch.object(p, 'ROOT', self.case.home / 'mac'):
            path = str(p.bundled_sources_path())
            explicit = keys('--sources', path)
            implicit = keys()
            self.assertTrue(set(implicit).isdisjoint(explicit))
        with patch.object(p, 'ROOT', self.case.home / 'wheel'):
            self.assertEqual(keys('--sources', path)[0], explicit[0])
            self.assertEqual(keys()[0], implicit[0])
            self.assertNotIn(explicit[0], keys())
            self.assertNotIn(implicit[0], keys('--sources', path))

    def test_explicit_user_list_still_recognizes_its_previous_command(self):
        args = p.parser().parse_intermixed_args(['run', '--sources', str(self.case.home / 'custom.json')])
        old = {k: v for k, v in vars(args).items()
               if k not in ('data', 'stop_file', 'progress_file', '_sources_explicit')}
        key = hashlib.sha256(json.dumps(old, sort_keys=True, default=str).encode()).hexdigest()
        self.assertIn(key, cli_resume._run_identities(args))
        self.assertTrue(args._sources_explicit)

    def test_interrupted_explicit_catalog_can_move_without_replaying(self):
        for mode in ((), ('--check-as-collected',)):
            options = (*self.options, *mode, '--sources', str(self.case.home / 'mac' / 'sources.json'))
            with self.subTest(mode=mode), patch.object(p, 'ROOT', self.case.home / 'mac'):
                self.case.cli(*options, interrupt=resume.B)
                before = list(self.case.conn.execute("SELECT id FROM job WHERE kind='run' ORDER BY id"))
            with patch.object(p, 'ROOT', self.case.home / 'wheel'):
                self.case.cli(*options)
                self.assertEqual(self.case.hits, [resume.B])
                self.assertEqual(list(self.case.conn.execute(
                    "SELECT id FROM job WHERE kind='run' ORDER BY id")), before)


class ExplicitSources(unittest.TestCase):
    def test_explicit_list_overrides_saved_selection_even_at_the_default_path(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(p, 'ROOT', Path(temp)):
            path = p.bundled_sources_path()
            path.write_text(json.dumps([resume.FAST, resume.FAST]), encoding='utf-8')
            alias = path.with_name('alias.json')
            alias.symlink_to(path)
            catalog = source_catalog.load_bundled()
            for name in (path, alias):
                for command in ('collect', 'run'):
                    with self.subTest(command=command, path=name):
                        args = p.parser().parse_intermixed_args([command, '--sources', str(name)])
                        self.assertEqual(p.resolve_collect_sources(args, data=Path(temp), catalog=catalog), [resume.FAST])
                        args.no_sources = True
                        self.assertEqual(p.resolve_collect_sources(args, data=Path(temp), catalog=catalog), [])
