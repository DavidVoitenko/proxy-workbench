"""The runner of the tests with the real engine: one accident is named, a mistake stays a failure."""
import contextlib
import importlib.util
import io
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('core_tests', ROOT / 'packaging/core_tests.py')
core_tests = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core_tests)

ONE = 'FAIL: test_a (tests.x.test_y.Live.test_a)\nERROR: test_a (tests.x.test_y.Live.test_a) [http] (pause=0)\n'


class Runner(unittest.TestCase):
    def check(self, *answers):
        asked, answers = [], iter(answers)

        def run(names):
            asked.append(names)
            return next(answers)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            code = core_tests.check(['tests.x.test_y'], run)
        return code, asked, said.getvalue()

    def test_a_green_run_is_not_repeated(self):
        self.assertEqual(self.check((0, 'OK')), (0, [['tests.x.test_y']], ''))

    def test_an_accident_is_named_and_a_mistake_fails(self):
        code, asked, said = self.check((1, ONE), (0, ''))
        self.assertEqual((code, asked[1:]), (0, [['tests.x.test_y.Live.test_a']]))
        self.assertIn('::warning title=Unsteady test::tests.x.test_y.Live.test_a', said)
        code, _, said = self.check((1, ONE), (1, ONE))
        self.assertEqual(code, 1)
        self.assertIn('failed twice', said)

    def test_a_crash_without_names_and_many_failures_are_no_accident(self):
        self.assertEqual(self.check((1, 'Segmentation fault'))[0], 1)
        many = ''.join(f'FAIL: test_{n} (tests.x.test_y.Live.test_{n})\n' for n in range(core_tests.FEW + 1))
        code, asked, _ = self.check((1, many))
        self.assertEqual((code, len(asked)), (1, 1))

    def test_names_of_every_python(self):
        self.assertEqual(core_tests.failed('ERROR: setUpClass (tests.x.test_y.Live)\nFAIL: test_b (tests.x.test_y.Live)\n'
                                           'ERROR: test_y (unittest.loader._FailedTest.test_y)\n'),
                         ['tests.x.test_y.Live', 'tests.x.test_y.Live.test_b', 'unittest.loader._FailedTest.test_y'])

    def test_the_parts_hold_every_file_once_and_the_workflow_starts_them_all(self):
        whole = core_tests.modules()
        self.assertGreater(len(whole), 30)
        self.assertEqual(sorted(sum((core_tests.modules(part, 3) for part in range(3)), [])), whole)
        text = (ROOT / '.github/workflows/core-tests.yml').read_text(encoding='utf-8')
        self.assertIn('part: [0, 1, 2]', text)
        self.assertIn('python packaging/core_tests.py --part ${{ matrix.part }} --of 3', text)


if __name__ == '__main__':
    unittest.main()
