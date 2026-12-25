"""Offline regression checks for the built-in finance suffix floor."""
from pathlib import Path
import re
import unittest

from proxy_workbench.base import route_policy
from proxy_workbench.vpn import sensitive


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
comdirect.de commerzbank.de deutsche-bank.de dkb.de hypovereinsbank.de ing.de n26.com postbank.de sparkasse.de berliner-sparkasse.de targobank.de
abanca.com bancsabadell.com bancosantander.es bankinter.com bbva.es caixabank.es unicajabanco.es
banquepopulaire.fr mabanque.bnpparibas boursobank.com caisse-epargne.fr cic.fr credit-agricole.fr creditmutuel.fr labanquepostale.fr lcl.fr sg.fr
bancamediolanum.it bmedonline.it bancobpm.it bper.it credit-agricole.it finecobank.com intesasanpaolo.com bancoposta.poste.it unicredit.it
netbk.co.jp jp-bank.japanpost.jp mizuhobank.co.jp bk.mufg.jp rakuten-bank.co.jp resonabank.co.jp smbc.co.jp
aliorbank.pl bankmillennium.pl pekao.com.pl pekao24.pl erste.pl centrum24.pl ing.pl ingbank.pl mbank.pl pkobp.pl ipko.pl
""".split()


PAYMENTS = 'payoneer.com skrill.com neteller.com klarna.com squareup.com cash.app venmo.com westernunion.com paypal.me'.split()
SOURCES = Path(__file__).resolve().parents[3] / 'docs/vpn/finance-domain-sources.md'


class FinanceDomains(unittest.TestCase):
    def test_existing_finance_floor_and_unique_entries(self):
        for name in ORIGINAL_FINANCE:
            with self.subTest(name=name):
                self.assertEqual(sensitive.BUILTIN.get(name), 'finance')
        names = [name for group in sensitive._GROUPS.values() for name in group]
        self.assertEqual(len(names), len(set(names)))

    def test_new_names_match_only_at_label_boundaries(self):
        for name in (*ADDITIONS, *PAYMENTS):
            with self.subTest(name=name):
                self.assertEqual(sensitive.BUILTIN.get(name), 'finance')
                self.assertTrue(route_policy.requires_personal_exit(name))
                self.assertTrue(route_policy.requires_personal_exit('test.' + name))
                self.assertFalse(route_policy.requires_personal_exit('not-' + name))
                self.assertFalse(route_policy.requires_personal_exit(name + '.example.test'))

    def test_shared_parents_and_unselected_siblings_are_not_protected(self):
        for name in ('mufg.jp', 'example.mufg.jp', 'japanpost.jp', 'example.japanpost.jp',
                     'example.bnpparibas', 'poste.it', 'www.poste.it', 'id.poste.it',
                     'unrelated-sparkasse.example.test'):
            with self.subTest(name=name):
                self.assertFalse(route_policy.requires_personal_exit(name))

    def test_verified_polish_login_names_and_bancoposta(self):
        for name in ('ipko.pl', 'www.ipko.pl', 'm.ipko.pl', 'ingbank.pl',
                     'login.ingbank.pl', 'bancoposta.poste.it'):
            with self.subTest(name=name):
                self.assertTrue(route_policy.requires_personal_exit(name))

    def test_the_list_for_a_vpn_of_strangers(self):
        names = sensitive.past_strangers()
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(sensitive._name(name), name)      # the phone takes the same names without cleaning them
        for name in ('paypal.com', 'wise.com', 'stripe.com', 'ebay.com', 'etsy.com', 'sellercentral.amazon.com', 'upwork.com',
                     'fiverr.com', 'gov.uk', 'chase.com'):
            self.assertIn(name, names)
        # The whole shop, mail and the sign-in of Google are used far too often to show the usual address there without a word.
        self.assertFalse({'amazon.com', 'google.com', 'gmail.com', 'accounts.google.com'} & set(names))

    def test_the_proxy_gateway_still_opens_the_shops(self):
        for name in sensitive.SELLERS:
            with self.subTest(name=name):
                self.assertFalse(route_policy.requires_personal_exit(name))

    def test_every_payment_service_and_seller_has_its_line_in_the_sources(self):
        named = set(re.findall(r'`([\w.-]+)`', SOURCES.read_text(encoding='utf-8')))
        self.assertLessEqual(set(sensitive.SELLERS) | set(PAYMENTS), named)
