"""Offline regression checks for the built-in finance suffix floor."""
import unittest

from proxy_workbench import route_policy, vpn_sensitive


# Existing protected names at 72663b2. Changing the live list must not
# silently remove any of these names or move them to another category.
ORIGINAL_FINANCE = """
sberbank.ru sber.ru sberbank.com tbank.ru tinkoff.ru
alfabank.ru vtb.ru raiffeisen.ru gazprombank.ru cbr.ru
privatbank.ua privat24.ua monobank.ua mono.bank oschadbank.ua
chase.com bankofamerica.com wellsfargo.com hsbc.com barclays.co.uk
revolut.com wise.com paypal.com stripe.com yoomoney.ru
yookassa.ru pay.google.com applepay.apple.com visa.com mastercard.com
""".split()


ADDITIONS = """
commerzbank.de deutsche-bank.de hypovereinsbank.de ing.de targobank.de
abanca.com bancosantander.es bankinter.com bbva.es unicajabanco.es
mabanque.bnpparibas credit-agricole.fr creditmutuel.fr labanquepostale.fr sg.fr
bancobpm.it bancamediolanum.it bmedonline.it credit-agricole.it finecobank.com intesasanpaolo.com
jp-bank.japanpost.jp mizuhobank.co.jp bk.mufg.jp rakuten-bank.co.jp smbc.co.jp
aliorbank.pl bankmillennium.pl ing.pl login.ingbank.pl mbank.pl pkobp.pl www.ipko.pl
""".split()


class FinanceDomains(unittest.TestCase):
    def test_existing_finance_floor_and_unique_entries(self):
        for name in ORIGINAL_FINANCE:
            with self.subTest(name=name):
                self.assertEqual(vpn_sensitive.BUILTIN.get(name), 'finance')
        names = [name for group in vpn_sensitive._GROUPS.values() for name in group]
        self.assertEqual(len(names), len(set(names)))

    def test_new_names_match_only_at_label_boundaries(self):
        for name in ADDITIONS:
            with self.subTest(name=name):
                self.assertEqual(vpn_sensitive.BUILTIN.get(name), 'finance')
                self.assertTrue(route_policy.requires_personal_exit(name))
                self.assertTrue(route_policy.requires_personal_exit('test.' + name))
                self.assertFalse(route_policy.requires_personal_exit('not-' + name))
                self.assertFalse(route_policy.requires_personal_exit(name + '.example.test'))

    def test_shared_parents_and_unselected_siblings_are_not_protected(self):
        for name in ('mufg.jp', 'example.mufg.jp', 'japanpost.jp', 'example.japanpost.jp',
                     'example.bnpparibas', 'example.ingbank.pl', 'example.ipko.pl'):
            with self.subTest(name=name):
                self.assertFalse(route_policy.requires_personal_exit(name))
