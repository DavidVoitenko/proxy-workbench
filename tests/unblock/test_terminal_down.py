"""`unblock down` in a second terminal, while the process with the connection is already on its way out."""
import unittest
from unittest.mock import patch

from proxy_workbench.unblock.terminal import cli
from proxy_workbench.unblock.terminal.shared import Failed


class Down(unittest.TestCase):
    def ask(self, *answers):
        rows, asked = list(answers), []

        class Client:
            def act(self, action):
                asked.append(action)
                if action == 'stop':
                    return {}
                answer = rows.pop(0) if len(rows) > 1 else rows[0]
                if isinstance(answer, str):
                    raise Failed(answer)
                return dict(session=dict(running=answer))

        with patch.object(cli, 'pause'), patch.object(cli.time, 'monotonic', lambda: len(asked)):
            return cli._off(Client()), asked

    def test_the_end_of_the_other_process_is_no_failure(self):
        session, asked = self.ask(True, 'disabled', 'disabled', False)
        self.assertEqual((session, asked[0], asked.count('state')), (dict(running=False), 'stop', 4))

    def test_another_answer_and_one_that_never_comes_are_told(self):
        for answers, code in (((True, 'store_unwritable'), 'store_unwritable'), (('disabled',), 'disabled')):
            with self.subTest(code=code), self.assertRaises(Failed) as caught:
                self.ask(*answers)
            self.assertEqual(caught.exception.code, code)
        self.assertEqual(self.ask(True)[0], dict(running=True))         # A minute has passed, and it is still connected.


if __name__ == '__main__':
    unittest.main()
