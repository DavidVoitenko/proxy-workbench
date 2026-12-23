"""Reusing completed work must not edit source settings or weaken redaction."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network


class FeedCheckpoints(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_comparing_the_plan_neither_creates_nor_migrates_settings(self):
        path = self.home/'gui-settings.json'
        runner = jobrunner.JobRunner(self.home)
        for previous in (None, b'{"settings_version": 2, "sources":["https://list.invalid/test"]}'):
            if previous:
                path.write_bytes(previous)
            with self.subTest(previous=previous), patch.object(gui,'_write_settings',side_effect=AssertionError), \
                    patch.object(proxytool,'write_source_settings',side_effect=AssertionError):
                from types import SimpleNamespace
                plans = proxytool.resolve_collect_sources(SimpleNamespace(data=self.home,persist_selection=False))
                denylist = proxytool.load_local_denylist(self.home)
                hashes = {proxytool._feed_digest(spec,denylist) for _,_,spec in proxytool._collection_specs(plans,None)}
                self.assertTrue(hashes)
                self.assertTrue(runner._feeds_settled(hashes))
                self.assertFalse(runner._feeds_settled(set()))
            self.assertEqual(path.read_bytes() if path.exists() else None, previous)

    def test_common_checkpoint_values_skip_regex_but_mixed_userinfo_is_refused(self):
        state = dict(completed_feeds=[format(n,'064x') for n in range(500)])
        with patch.object(jobs, '_USERINFO_RE', wraps=jobs._USERINFO_RE) as detector:
            jobs._check_public_payload(state)
            detector.search.assert_not_called()
            for item in ('before http://u:p@fixture.invalid/', 'WSS+test://login:@fixture.invalid', 'x https://abc:123@host'):
                with self.assertRaises(jobs.Validation):
                    jobs._check_public_payload(dict(state, extra={'status':[item]}))
            self.assertEqual(detector.search.call_count,3)
            with self.assertRaises(jobs.Validation):
                jobs._check_public_payload(dict(state, nested=[{'PASSWORD':'xxx'}]))
