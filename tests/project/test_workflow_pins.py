"""Security invariants for GitHub Actions workflows and composite action."""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / '.github' / 'workflows'
DEPENDABOT = ROOT / '.github' / 'dependabot.yml'
ACTION = ROOT / 'action.yml'

PINNED_RE = re.compile(r'^([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*)@([0-9a-f]{40})\s+#\s+v\d+(?:\.\d+)*(?:[-+][A-Za-z0-9.-]+)?$')
USES_RE = re.compile(r'^\s*(?:-\s*)?uses:\s*(.+?)\s*$')
PUSH_CHECKOUT_ALLOWLIST = frozenset({('where-it-works.yml', 'count')})
UNSAFE_RUN_EXPR_RE = re.compile(
    r'\$\{\{[^}]*\b(?:secrets\.|github\.actor\b|github\.triggering_actor\b|github\.head_ref\b|'
    r'github\.event\.|inputs\.)[^}]*\}\}'
)


def _workflow_files():
    return sorted([*WORKFLOWS.glob('*.yml'), *WORKFLOWS.glob('*.yaml')])


def _jobs(text):
    """Split a workflow file into {job_id: body} using top-level 2-space job keys."""
    if '\njobs:\n' not in text:
        return {}
    body = text.split('\njobs:\n', 1)[1]
    result = {}
    current = None
    lines = []
    for line in body.splitlines(keepends=True):
        match = re.match(r'^  ([A-Za-z0-9_-]+):\s*$', line)
        if match:
            if current is not None:
                result[current] = ''.join(lines)
            current = match.group(1)
            lines = []
        elif current is not None:
            lines.append(line)
    if current is not None:
        result[current] = ''.join(lines)
    return result


def _top_permissions(text):
    """Return the top-level permissions mapping as {scope: level}."""
    match = re.search(r'^permissions:\s*(?:\{\s*\}|\n((?:  [a-z-]+:\s*[a-z]+\s*(?:#.*)?\n)+))', text, re.M)
    if not match:
        return None
    if not match.group(1):
        return {}
    return dict(re.findall(r'^  ([a-z-]+):\s*([a-z]+)', match.group(1), re.M))


def _job_permissions(job_text):
    """Return the job-level permissions mapping or None if inherited."""
    head = job_text.split('\n    steps:\n', 1)[0]
    match = re.search(r'^    permissions:\s*(?:\{\s*\}|\n((?:      [a-z-]+:\s*[a-z]+\s*(?:#.*)?\n)+))', head, re.M)
    if not match:
        return None
    if not match.group(1):
        return {}
    return dict(re.findall(r'^      ([a-z-]+):\s*([a-z]+)', match.group(1), re.M))


def _steps(job_text):
    """Split a job's steps section into individual step text blocks."""
    if '\n    steps:\n' not in job_text:
        return []
    section = job_text.split('\n    steps:\n', 1)[1]
    blocks = []
    current = []
    for line in section.splitlines(keepends=True):
        if line.startswith('      - '):
            if current:
                blocks.append(''.join(current))
            current = [line]
        elif current:
            current.append(line)
    if current:
        blocks.append(''.join(current))
    return blocks


def _run_blocks(text):
    """Yield (lineno, run_text) for every run: scalar in a workflow or action file."""
    lines = text.splitlines()
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        match = re.match(r'^(\s*)(?:-\s*)?run:\s*(.*)$', line)
        if not match:
            idx += 1
            continue
        indent = len(match.group(1))
        rest = match.group(2)
        start = idx + 1
        if rest in ('|', '|-', '|+', '>', '>-', '>+'):
            block = []
            idx += 1
            while idx < len(lines):
                nxt = lines[idx]
                if not nxt.strip():
                    block.append('')
                    idx += 1
                    continue
                if len(nxt) - len(nxt.lstrip(' ')) > indent:
                    block.append(nxt)
                    idx += 1
                else:
                    break
            yield start, '\n'.join(block)
        else:
            yield start, rest
            idx += 1


class WorkflowSecurityTests(unittest.TestCase):
    def test_every_external_action_is_pinned_to_commit_sha_with_version_comment(self):
        targets = [*_workflow_files(), ACTION]
        unpinned = []
        total = 0
        for path in targets:
            for lineno, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                match = USES_RE.match(line)
                if not match:
                    continue
                value = match.group(1)
                if value.startswith('./'):
                    continue
                total += 1
                if not PINNED_RE.fullmatch(value):
                    unpinned.append(f'{path.relative_to(ROOT)}:{lineno}: {value}')
        self.assertGreater(total, 100)
        self.assertEqual(unpinned, [], 'Unpinned or uncommented actions:\n' + '\n'.join(unpinned))

    def test_dependabot_keeps_github_actions_up_to_date(self):
        text = DEPENDABOT.read_text(encoding='utf-8')
        self.assertRegex(text, r'(?m)^version:\s*2\s*$')
        blocks = re.split(r'(?m)^  - ', text)[1:]
        actions_blocks = [b for b in blocks if re.search(r'(?m)^package-ecosystem:\s*["\']?github-actions["\']?\s*$', b)]
        self.assertEqual(len(actions_blocks), 1, 'Expected one github-actions updater in dependabot.yml')
        block = actions_blocks[0]
        self.assertRegex(block, r'(?m)^    directory:\s*["\']?/["\']?\s*$')
        self.assertRegex(block, r'(?m)^      interval:\s*(?:daily|weekly|monthly)\s*$')

    def test_release_workflow_defaults_to_read_only_and_scopes_pull_requests(self):
        text = (WORKFLOWS / 'release.yml').read_text(encoding='utf-8')
        self.assertEqual(_top_permissions(text), {'contents': 'read'})
        jobs = _jobs(text)
        self.assertEqual(_job_permissions(jobs['source-archive']), {
            'contents': 'write',
            'id-token': 'write',
            'attestations': 'write',
            'pull-requests': 'read',
        })
        for name in ('python-package', 'windows-desktop', 'macos-desktop', 'linux-desktop', 'android-apk', 'release-checksums'):
            with self.subTest(job=name):
                self.assertEqual(_job_permissions(jobs[name]), {
                    'contents': 'write',
                    'id-token': 'write',
                    'attestations': 'write',
                })
        for name, job in jobs.items():
            if name != 'source-archive':
                perms = _job_permissions(job) or {}
                self.assertNotIn('pull-requests', perms, name)

    def test_checkouts_disable_persisted_credentials_unless_pushing(self):
        missing = []
        for path in _workflow_files():
            for job_name, job_text in _jobs(path.read_text(encoding='utf-8')).items():
                for step in _steps(job_text):
                    if 'uses: actions/checkout@' not in step:
                        continue
                    if (path.name, job_name) in PUSH_CHECKOUT_ALLOWLIST:
                        continue
                    if not re.search(r'^\s+persist-credentials:\s*false\s*$', step, re.M):
                        missing.append(f'{path.name}:{job_name}')
        self.assertEqual(missing, [], 'Checkout steps missing persist-credentials: false: ' + ', '.join(missing))

    def test_no_sensitive_or_untrusted_expressions_in_run_blocks(self):
        hits = []
        for path in [*_workflow_files(), ACTION]:
            for lineno, script in _run_blocks(path.read_text(encoding='utf-8')):
                for match in UNSAFE_RUN_EXPR_RE.finditer(script):
                    hits.append(f'{path.relative_to(ROOT)}:{lineno}: {match.group(0)}')
        self.assertEqual(hits, [], 'Direct expression interpolation in run:\n' + '\n'.join(hits))

    def test_fresh_servers_clears_gh_token_before_running_scripts(self):
        text = (WORKFLOWS / 'fresh-servers.yml').read_text(encoding='utf-8')
        collect = _jobs(text)['collect']
        for script in ('packaging/fresh_history.py', 'packaging/fresh_readme.py'):
            self.assertIn(f'env -u GH_TOKEN python {script}', collect)

    def test_update_catalog_requires_owner_as_triggering_actor(self):
        text = (WORKFLOWS / 'update-catalog.yml').read_text(encoding='utf-8')
        prepare = _jobs(text)['prepare']
        self.assertIn('github.actor == github.repository_owner', prepare)
        self.assertIn('github.triggering_actor == github.repository_owner', prepare)

    def test_curl_https_redirects_stay_on_https(self):
        bad = []
        for path in _workflow_files():
            for lineno, script in _run_blocks(path.read_text(encoding='utf-8')):
                if 'curl ' not in script:
                    continue
                for line in script.splitlines():
                    if 'curl ' in line and '--proto' in line and ('--location' in line or ' -L' in line):
                        if '--proto-redir' not in line:
                            bad.append(f'{path.relative_to(ROOT)}:{lineno}: {line.strip()}')
        self.assertEqual(bad, [], 'curl follows redirects without --proto-redir:\n' + '\n'.join(bad))


if __name__ == '__main__':
    unittest.main()
