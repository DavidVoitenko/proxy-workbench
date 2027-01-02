"""The workflow of the spare places stays switched off, and its key is seen by one step alone."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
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
        self.assertEqual(re.findall(r'secrets\.\w+', TEXT), ['secrets.SPARE_SIGNING_KEY'])
        self.assertNotIn('LIST_SIGNING_KEY', TEXT)
        steps = [step for step in self.jobs['sign']['steps'] if 'SPARE_SIGNING_KEY' in str(step.get('env'))]
        self.assertEqual(len(steps), 1)
        self.assertNotIn('GH_TOKEN', steps[0]['env'])
        self.assertIn('python -I packaging/spare_places.py sign', steps[0]['run'])
        self.assertNotIn('secrets.', str(self.jobs['sign'].get('env')))
        fresh_step = next(step for step in self.jobs['sign']['steps'] if step.get('name') == 'Take the present list of servers')
        self.assertEqual(fresh_step.get('if'), "steps.decide.outputs.action != 'withdraw'")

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


@unittest.skipIf(yaml is None or os.name == 'nt' or not all(map(shutil.which, ('bash', 'git', 'tar'))), 'needs bash and git')
class Pushes(unittest.TestCase):
    """The two steps that write, word for word, with a folder on this computer in the place of the repository on GitHub."""

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.jobs, self.remote = yaml.safe_load(TEXT)['jobs'], self.home / 'github.git'
        self.git('init', '--quiet', '--bare', str(self.remote))

    def git(self, *args):
        return subprocess.run(['git', *args], check=True, capture_output=True, text=True, cwd=self.home, env=self.env()).stdout.strip()

    def env(self, **more):
        return dict(PATH=os.environ['PATH'], HOME=str(self.home), GIT_CONFIG_NOSYSTEM='1', GITHUB_REPOSITORY='owner/project', GH_TOKEN='none',
                    **{name: os.environ[name] for name in ('DEVELOPER_DIR', 'TMPDIR') if name in os.environ}, **more)

    def step(self, job, room, ok=True, **env):
        """Returns the commit that the step tells the next job."""
        script = next(step['run'] for step in self.jobs[job]['steps'] if step.get('id') == 'push')
        address = '"https://github.com/${GITHUB_REPOSITORY}.git"'
        self.assertEqual(script.count(address), 1)
        output = room / 'output'
        output.write_text('')
        done = subprocess.run(['bash', '-c', script.replace(address, f'"{self.remote}"')], capture_output=True, text=True, timeout=60, cwd=room, stdin=subprocess.DEVNULL,
                              env=self.env(RUNNER_TEMP=str(room), GITHUB_OUTPUT=str(output), **env))
        self.assertEqual(done.returncode == 0, ok, done.stderr)
        return output.read_text().strip().removeprefix('commit=')

    def files(self, name, *more):
        room = self.home / name
        folder = room / 'files/v9.2.0'
        folder.mkdir(parents=True)
        (room / 'files/README.md').write_text('For people')
        for item in ('a.exe.01', 'a.exe.02', 'b.apk', *more):
            (folder / item).write_text(f'{name} {item}')
        return room

    def branch(self, name, text='{"note": 1}'):
        room = self.home / name
        (room / 'made/one').mkdir(parents=True)
        (room / 'download').mkdir()
        for path, content in (('updates.json', text), ('README.md', 'x'), ('SHA256SUMS', 'y'), ('one/head', 'h'), ('one/fresh.txt', 'f')):
            (room / 'made' / path).write_text(content)
        subprocess.run(['tar', '-cf', str(room / 'download/spare.tar'), '-C', str(room / 'made'), '.'], check=True, env=self.env(COPYFILE_DISABLE='1'))
        digest = subprocess.run(['sha256sum', str(room / 'download/spare.tar')], check=True, capture_output=True, text=True).stdout.split()[0]
        return room, digest

    def test_the_files_get_a_commit_of_their_own_without_history_and_outside_of_the_branches(self):
        first = self.step('store', self.files('one'), VERSION='9.2.0')
        second = self.step('store', self.files('two'), VERSION='9.2.0')
        self.assertNotEqual(first, second)
        self.assertEqual(self.git('--git-dir', str(self.remote), 'for-each-ref', '--format=%(refname) %(objectname)'), f'refs/spare/files {second}')
        self.assertEqual(self.git('--git-dir', str(self.remote), 'rev-list', '--count', second), '1')
        self.assertEqual(self.git('--git-dir', str(self.remote), 'ls-tree', '-r', '--name-only', second).split(),
                         ['README.md', 'v9.2.0/a.exe.01', 'v9.2.0/a.exe.02', 'v9.2.0/b.apk'])
        self.assertEqual(self.git('--git-dir', str(self.remote), 'show', f'{second}:v9.2.0/b.apk'), 'two b.apk')

    def test_other_files_are_not_stored(self):
        self.step('store', self.files('hidden', '.netrc'), ok=False, VERSION='9.2.0')
        self.step('store', self.files('version'), ok=False, VERSION='9.2.1')
        self.step('store', self.files('words'), ok=False, VERSION='9.2.0; true')
        room = self.files('link')
        (room / 'files/v9.2.0/link').symlink_to('/etc/hosts')
        self.step('store', room, ok=False, VERSION='9.2.0')
        self.assertEqual(self.git('--git-dir', str(self.remote), 'for-each-ref'), '')

    @unittest.skipUnless(sys.platform == 'linux', 'the step uses the sha256sum of Linux')
    def test_the_branch_is_replaced_only_while_it_is_the_one_that_was_looked_at(self):
        room, digest = self.branch('one')
        first = self.step('publish', room, EXPECTED=digest, BASE='absent')
        room, digest = self.branch('two', '{"note": 2}')
        second = self.step('publish', room, EXPECTED=digest, BASE=first)
        self.assertEqual(self.git('--git-dir', str(self.remote), 'for-each-ref', '--format=%(refname) %(objectname)'), f'refs/heads/spare {second}')
        self.assertEqual(self.git('--git-dir', str(self.remote), 'rev-list', '--count', second), '1')
        self.assertEqual(self.git('--git-dir', str(self.remote), 'show', 'spare:updates.json'), '{"note": 2}')
        self.assertEqual(self.git('--git-dir', str(self.remote), 'ls-tree', '-r', '--name-only', second).split(),
                         ['README.md', 'SHA256SUMS', 'one/fresh.txt', 'one/head', 'updates.json'])
        # Somebody else was faster, the archive is another one, or somebody believes that there is no branch.
        for name, changes in (('late', dict(BASE=first)), ('other', dict(EXPECTED='0' * 64, BASE=second)), ('none', dict(BASE='absent'))):
            room, digest = self.branch(name, '{"note": 3}')
            self.step('publish', room, ok=False, **{'EXPECTED': digest, **changes})
        self.assertEqual(self.git('--git-dir', str(self.remote), 'rev-parse', 'spare'), second)


if __name__ == '__main__':
    unittest.main()
