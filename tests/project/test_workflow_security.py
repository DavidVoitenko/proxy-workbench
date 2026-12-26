"""Permissions at the point where a job runs code or signs a file."""
import io
import textwrap
import unittest
import urllib.request
from unittest import mock

from tests.project.test_workflow_pins import WORKFLOWS, _job_permissions, _jobs, _run_blocks, _steps, _workflow_files


def jobs(name):
    return _jobs((WORKFLOWS / name).read_text(encoding='utf-8'))


class WorkflowSecurity(unittest.TestCase):
    def test_no_privileged_pull_request_triggers_or_write_tokens_for_pr_builds(self):
        for path in _workflow_files():
            text = path.read_text(encoding='utf-8')
            self.assertNotRegex(text, r'(?m)^\s*pull_request_target\s*:', path.name)
            if '\n  pull_request:' in text:
                self.assertNotRegex(text, r'(?m)^ +[a-z-]+: write\b|secrets\.', path.name)

    def test_release_checks_both_actors_before_every_write_job_including_reruns(self):
        release = jobs('release.yml')
        guard = _steps(release['source-archive'])[0]
        self.assertIn('&release-owner', guard)
        for condition in ('github.actor != github.repository_owner', 'github.triggering_actor != github.repository_owner',
                          'github.event.deleted', "github.event_name == 'workflow_dispatch'", 'github.event.repository.default_branch',
                          "format('refs/tags/{0}', inputs.tag)", 'run: exit 1'):
            self.assertIn(condition, guard)
        for name, job in release.items():
            if name != 'source-archive' and 'write' in (_job_permissions(job) or {}).values():
                self.assertEqual(_steps(job)[0].strip(), '- *release-owner', name)

    def test_release_builds_do_not_restore_a_shared_dependency_cache(self):
        release = (WORKFLOWS / 'release.yml').read_text(encoding='utf-8')
        self.assertNotRegex(release, r'(?m)^ +(?:cache: pip|cache-dependency-path:|uses: actions/cache@)')
        self.assertIn("PIP_NO_CACHE_DIR: '1'", release)
        self.assertEqual(release.count('uses: actions/setup-go@'), release.count('cache: false'))

    def test_admin_settings_only_from_owner_on_default_branch(self):
        head = jobs('repo-settings.yml')['apply'].split('    steps:', 1)[0]
        for condition in ('github.actor == github.repository_owner', 'github.triggering_actor == github.repository_owner',
                          "github.ref == format('refs/heads/{0}', github.event.repository.default_branch)"):
            self.assertIn(condition, head)

    def test_admin_request_does_not_forward_credentials_or_print_error_bodies(self):
        script = next(_run_blocks(jobs('repo-settings.yml')['apply']))[1]
        code = textwrap.dedent(script).split("<<'PY'\n", 1)[1].split('\npages = ', 1)[0]
        scope = {}
        with (mock.patch.dict('os.environ', GITHUB_REPOSITORY='example/project', TOKEN='fixture'),
              mock.patch('builtins.open', mock.mock_open(read_data='{}')),
              mock.patch.object(urllib.request, 'urlopen') as send,
              mock.patch('sys.stdout', new_callable=io.StringIO) as log):
            exec(code, scope)
            body = io.BytesIO(b'untrusted error body')
            send.side_effect = urllib.error.HTTPError('https://api.github.com/', 403, 'rejected', {}, body)
            self.assertEqual(scope['call']('PUT', 'https://api.github.com/'), 403)
            request = send.call_args.args[0]
            self.assertTrue(request.has_header('Authorization'))
            self.assertNotIn('Authorization', request.headers)
            self.assertNotIn('untrusted error body', log.getvalue())
            self.assertTrue(body.closed)
            self.assertGreater(send.call_args.kwargs['timeout'], 0)

    def test_list_signing_is_separate_from_collection_and_publication(self):
        fresh = jobs('fresh-servers.yml')
        for head in (fresh['due'], jobs('fresh-next.yml')['wait']):
            self.assertIn("github.ref == format('refs/heads/{0}', github.event.repository.default_branch)", head.split('    steps:')[0])
        self.assertNotIn('secrets.', fresh['collect'])
        sign = fresh['sign']
        self.assertEqual(_job_permissions(sign), {'contents': 'read'})
        self.assertIn('needs: collect', sign)
        self.assertIn('artifact-ids: ${{ needs.collect.outputs.snapshot }}', sign)
        self.assertIn('python -I packaging/fresh_sign.py sign', sign)
        self.assertNotIn('fresh_servers.py', sign)
        self.assertNotIn('secrets.', fresh['publish'])
        self.assertIn('artifact-ids: ${{ needs.sign.outputs.signed }}', fresh['publish'])

    def test_report_checkout_does_not_leave_write_credentials_for_build_or_tests(self):
        count = jobs('where-it-works.yml')['count']
        self.assertIn('persist-credentials: false', _steps(count)[0])
        for _, script in _run_blocks(count):
            if 'gh issue list' in script:
                self.assertNotIn('python ', script)
        self.assertIn('gh auth git-credential', count)
