"""The gate behind CodeQL, and the workflow that starts it."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import code_findings

WORKFLOW = (ROOT / '.github/workflows/codeql.yml').read_text('utf-8')


def report(*rows):
    """Rules in an extension and one in the driver, as CodeQL writes them."""
    return json.dumps(dict(runs=[dict(
        tool=dict(driver=dict(name='CodeQL', rules=[dict(id='py/note', properties={})]),
                  extensions=[dict(name='queries', rules=[dict(id='py/bad', properties={'security-severity': '9.3'}),
                                                          dict(id='py/mild', properties={'security-severity': '6.9'})])]),
        results=[dict(rule=dict(id=rule), locations=[dict(physicalLocation=dict(artifactLocation=dict(uri=file), region=dict(startLine=7)))])
                 for rule, file in rows])]))


class Gate(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(code_findings, 'KNOWN', self.folder / 'known.json'))

    def run_gate(self, rows, known=(), ref='refs/heads/main'):
        path = self.folder / 'python.sarif'
        path.write_text(report(*rows), 'utf-8')
        code_findings.KNOWN.write_text(json.dumps(list(known)), 'utf-8')
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as log, patch.dict(os.environ, GITHUB_REF=ref):
            code = code_findings.main([str(path)])
        return code, out.getvalue(), log.getvalue()

    def test_only_a_new_serious_finding_fails(self):
        row = dict(language='python', rule='py/bad', file='a.py', count=1, why='x')
        code, out, _ = self.run_gate([('py/mild', 'a.py'), ('py/note', 'b.py')])
        self.assertEqual((code, '| python | 0 | 0 | 2 |' in out), (0, True))
        self.assertEqual(self.run_gate([('py/bad', 'a.py')])[0], 1)
        code, out, _ = self.run_gate([('py/bad', 'a.py')], [row])
        self.assertEqual((code, '| python | 0 | 1 | 0 |' in out), (0, True))
        code, out, _ = self.run_gate([('py/bad', 'a.py'), ('py/bad', 'a.py')], [row])
        self.assertEqual((code, '| python | 1 | 1 | 0 |' in out), (1, True))
        self.assertEqual(self.run_gate([('py/bad', 'other.py')], [row])[0], 1)
        self.assertEqual(self.run_gate([], [row])[0], 1, 'a row without a finding has to go')
        self.assertEqual(self.run_gate([], [dict(row, language='go')])[0], 0, 'another language has its own run')

    def test_the_public_log_of_main_shows_no_place(self):
        for ref, shown in (('refs/heads/main', False), ('refs/heads/try', True)):
            _, out, log = self.run_gate([('py/bad', 'secret_place.py')], ref=ref)
            self.assertNotIn('secret_place', out)
            self.assertEqual('secret_place.py:7' in log, shown)

    def test_every_finding_that_was_looked_at_has_a_reason_and_a_file(self):
        rows = json.loads((ROOT / 'packaging/code_findings.json').read_text('utf-8'))
        for row in rows:
            with self.subTest(row=row):
                self.assertEqual(set(row), {'language', 'rule', 'file', 'count', 'why'})
                self.assertTrue((ROOT / row['file']).is_file())
                self.assertGreater(len(row['why']), 30)
                self.assertGreaterEqual(row['count'], 1)
        places = [(row['language'], row['rule'], row['file']) for row in rows]
        self.assertEqual(len(set(places)), len(places))


class Workflow(unittest.TestCase):
    def test_five_languages_every_night_and_no_pull_request(self):
        for language in ('python', 'javascript-typescript', 'java-kotlin', 'go', 'actions'):
            self.assertIn(f'- {{language: {language}, build-mode: ', WORKFLOW)
        self.assertRegex(WORKFLOW, r"(?m)^    - cron: '\d+ \d+ \* \* \*'$")
        self.assertNotIn('\n  pull_request', WORKFLOW)
        self.assertNotIn('continue-on-error', WORKFLOW)
        self.assertNotIn('secrets.', WORKFLOW)
        # Only the code part may write, and only into the list of findings.
        self.assertEqual(WORKFLOW.count(': write'), 1)
        self.assertIn('      security-events: write\n', WORKFLOW.split('\n  readers:\n')[0])
        self.assertIn("upload: ${{ github.ref == 'refs/heads/main' && 'always' || 'never' }}", WORKFLOW)

    def test_every_go_module_is_built(self):
        for module in ROOT.glob('*/**/go.mod'):
            name = module.parent.relative_to(ROOT).as_posix()
            if 'node_modules' not in name:
                self.assertIn(f'cd {name}', WORKFLOW)


if __name__ == '__main__':
    unittest.main()
