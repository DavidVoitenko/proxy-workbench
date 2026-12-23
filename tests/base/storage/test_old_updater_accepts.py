"""Released updaters read a few literals from proxy_workbench/base/storage/db.py of the next wheel."""
import ast
from pathlib import Path
import unittest

from proxy_workbench.base.storage import db, db_connection


class OldUpdater(unittest.TestCase):
    def test_db_module_keeps_the_three_literals(self):
        """The same reading as `pipx_update._application` in 3.3.0 to 3.3.3."""
        tree = ast.parse(Path(db.__file__).read_text(encoding='utf-8'))
        for field in ('SCHEMA_VERSION', 'APPLICATION_ID', 'DB_FILENAME'):
            with self.subTest(field):
                values = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                          and any(isinstance(target, ast.Name) and target.id == field for target in node.targets)]
                self.assertEqual(values, [getattr(db, field)])
        self.assertEqual(db.DB_FILENAME, db_connection.DB_FILENAME)


if __name__ == '__main__':
    unittest.main()
