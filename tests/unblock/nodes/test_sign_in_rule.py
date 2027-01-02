"""The window for the sign-in page of a hotel: one login goes directly, and nothing else of the document changes."""
from types import SimpleNamespace
import unittest

from proxy_workbench.unblock.connection.runtime import Ruled
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.nodes.links import parse_link
from proxy_workbench.unblock.nodes.model import UnblockError

LOGIN = 'signin-0123456789abcdef'
NODE = parse_link('trojan://word@a.example:443#A')


class SignIn(unittest.TestCase):
    def build(self, password='word', **options):
        return profile.build([NODE], profile.Options(**options), mixed_port=1080, password=password)

    def test_one_login_goes_directly(self):
        for more in ({}, {'proving': 'proving-1234'}):
            usual, signing = self.build(**more), self.build(sign_in_login=LOGIN, **more)
            self.assertEqual(signing['rules'], [f'IN-USER,{LOGIN},DIRECT', *usual['rules']])
            self.assertEqual(signing['authentication'], [*usual['authentication'], f'{LOGIN}:{LOGIN}'])
            self.assertEqual({key: value for key, value in signing.items() if key not in ('rules', 'authentication')},
                             {key: value for key, value in usual.items() if key not in ('rules', 'authentication')})

    def test_without_accounts_there_is_no_such_way(self):
        self.assertEqual(self.build(password=None, sign_in_login=LOGIN), self.build(password=None))

    def test_only_a_random_login(self):
        for wrong in ('signin-1', 'person', LOGIN.upper(), LOGIN + ',DIRECT', 5):
            with self.assertRaises(UnblockError):
                profile.Options(sign_in_login=wrong)

    def test_a_hidden_address_closes_this_way(self):
        session, asked = Ruled(), profile.Options(sign_in_login=LOGIN)
        session.rule = SimpleNamespace(past=lambda: True)
        self.assertEqual(session.strict(asked), asked)
        session.rule = SimpleNamespace(past=lambda: False)
        self.assertEqual(session.strict(asked), profile.Options())


if __name__ == '__main__':
    unittest.main()
