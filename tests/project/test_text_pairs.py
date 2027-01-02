"""A sentence added to another one keeps its space in both languages."""
import ast
from pathlib import Path
import unittest

PACKAGE = Path(__file__).resolve().parents[2] / 'proxy_workbench'


def words(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return ''.join(part.value if isinstance(part, ast.Constant) else '{}' for part in node.values)
    return ''


class TextPairs(unittest.TestCase):
    def test_both_languages_begin_and_end_with_the_same_space(self):
        found = []
        for path in PACKAGE.rglob('*.py'):
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if (isinstance(node, ast.Call) and getattr(node.func, 'id', getattr(node.func, 'attr', '')) in ('tr', '_t')
                        and len(node.args) >= 2):
                    russian, english = words(node.args[0]), words(node.args[1])
                    if russian and english and [russian[:1].isspace(), russian[-1:].isspace()] != [
                            english[:1].isspace(), english[-1:].isspace()]:
                        found.append(f'{path.relative_to(PACKAGE)}:{node.lineno} {english!r}')
        self.assertEqual(found, [])


if __name__ == '__main__':
    unittest.main()
