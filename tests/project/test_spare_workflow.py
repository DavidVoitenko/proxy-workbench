"""The workflow of the spare places stays switched off, and its key is seen by one step alone."""
import re
import unittest

from tests.project.test_workflow_pins import WORKFLOWS

TEXT = (WORKFLOWS / 'spare-places.yml').read_text(encoding='utf-8')


try:
    import yaml
except ImportError:
    yaml = None


@unittest.skipIf(yaml is None, 'needs PyYAML')
class SpareWorkflow(unittest.TestCase):
    def setUp(self):
        self.jobs = yaml.safe_load(TEXT)['jobs']

    def test_nothing_runs_before_the_owner_agrees(self):
        self.assertRegex(' '.join(self.jobs['look']['if'].split()), r"^vars\.SPARE_PLACES == 'on' && ")
        for name, job in self.jobs.items():
            if name != 'look':                  # Every other job waits for the first one and asks how it has ended.
                needs = job['needs'] if isinstance(job['needs'], list) else [job['needs']]
                self.assertTrue(set(needs) & {'look', 'sign', 'publish'}, name)
                self.assertRegex(job['if'], r"needs\.\w+\.(?:result == 'success'|outputs\.action == 'publish')", name)

    def test_the_key_is_seen_by_one_step(self):
        self.assertEqual(re.findall(r'secrets\.\w+', TEXT), ['secrets.LIST_SIGNING_KEY'])
        steps = [step for step in self.jobs['sign']['steps'] if 'LIST_SIGNING_KEY' in str(step.get('env'))]
        self.assertEqual(len(steps), 1)
        self.assertNotIn('GH_TOKEN', steps[0]['env'])
        self.assertIn('python -I packaging/spare_places.py sign', steps[0]['run'])
        self.assertNotIn('secrets.', str(self.jobs['sign'].get('env')))

    def test_who_may_write_has_no_code_of_others_and_who_signs_may_not_write(self):
        writers = {name for name, job in self.jobs.items() if (job.get('permissions') or {}).get('contents') == 'write'}
        self.assertEqual(writers, {'store', 'publish'})
        for name in writers:
            self.assertNotRegex(str(self.jobs[name]), r'pip install|spare_places\.py|actions/checkout')
        self.assertEqual(self.jobs['sign']['permissions'], {'contents': 'read', 'attestations': 'read'})

    def test_the_machine_with_the_key_decides_and_compares_itself(self):
        names = [step.get('name', '') for step in self.jobs['sign']['steps']]
        order = [names.index(name) for name in ('Compare the newest release with the published note', 'Require the same decision',
                                                'Compare every checksum with the release itself', 'Sign the note',
                                                'Read it with the keys that are built into the programs')]
        self.assertEqual(order, sorted(order))

    def test_only_the_two_places_of_the_project_are_written(self):
        self.assertEqual(re.findall(r' HEAD:(\S+)', TEXT), ['refs/spare/files', 'refs/heads/spare'])


if __name__ == '__main__':
    unittest.main()
