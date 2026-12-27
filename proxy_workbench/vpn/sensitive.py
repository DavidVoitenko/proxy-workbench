"""Built-in and owner-added suffixes requiring profile-bound VPN admission."""
from __future__ import annotations

from types import MappingProxyType
import unicodedata

from proxy_workbench.base import route_policy


# Policy selectors, not a directory of verified services. Keep the source in
# the package so a downloaded list or a policy file cannot replace the floor.
_GROUPS = MappingProxyType({
    'finance': (
        'sberbank.ru', 'sber.ru', 'sberbank.com', 'tbank.ru', 'tinkoff.ru',
        'alfabank.ru', 'vtb.ru', 'raiffeisen.ru', 'gazprombank.ru', 'cbr.ru',
        'privatbank.ua', 'privat24.ua', 'monobank.ua', 'mono.bank', 'oschadbank.ua',
        'chase.com', 'bankofamerica.com', 'wellsfargo.com', 'hsbc.com', 'barclays.co.uk',
        'revolut.com', 'wise.com', 'paypal.com', 'stripe.com', 'yoomoney.ru',
        'yookassa.ru', 'pay.google.com', 'applepay.apple.com', 'visa.com', 'mastercard.com',
        # DE.
        'comdirect.de', 'commerzbank.de', 'deutsche-bank.de',
        'dkb.de', 'hypovereinsbank.de', 'ing.de',
        'n26.com', 'postbank.de', 'sparkasse.de',
        'berliner-sparkasse.de', 'targobank.de',
        # ES.
        'abanca.com', 'bancsabadell.com', 'bancosantander.es',
        'bankinter.com', 'bbva.es', 'caixabank.es',
        'unicajabanco.es',
        # FR.
        'banquepopulaire.fr', 'mabanque.bnpparibas', 'boursobank.com',
        'caisse-epargne.fr', 'cic.fr', 'credit-agricole.fr',
        'creditmutuel.fr', 'labanquepostale.fr', 'lcl.fr',
        'sg.fr',
        # IT.
        'bancamediolanum.it', 'bmedonline.it', 'bancobpm.it',
        'bper.it', 'credit-agricole.it', 'finecobank.com',
        'intesasanpaolo.com', 'bancoposta.poste.it', 'unicredit.it',
        # JP.
        'netbk.co.jp', 'jp-bank.japanpost.jp', 'mizuhobank.co.jp',
        'bk.mufg.jp', 'rakuten-bank.co.jp', 'resonabank.co.jp',
        'smbc.co.jp',
        # PL.
        'aliorbank.pl', 'bankmillennium.pl', 'pekao.com.pl',
        'pekao24.pl', 'erste.pl', 'centrum24.pl',
        'ing.pl', 'ingbank.pl', 'mbank.pl',
        'pkobp.pl', 'ipko.pl',
        # Payment services. They close an account that is opened from a new country with every server.
        'paypal.me', 'transferwise.com', 'payoneer.com', 'skrill.com', 'neteller.com', 'paysafecard.com',
        'klarna.com', 'squareup.com', 'cash.app', 'venmo.com', 'zellepay.com', 'americanexpress.com',
        'westernunion.com', 'moneygram.com', 'remitly.com', 'worldremit.com',
        'adyen.com', 'mollie.com', 'paddle.com', 'gocardless.com', 'sumup.com', 'braintreegateway.com', 'authorize.net',
        'liqpay.ua', 'wayforpay.com', 'portmone.com.ua', 'przelewy24.pl', 'payu.com', 'iyzico.com', 'papara.com',
        'razorpay.com', 'paytm.com', 'alipay.com', 'mercadopago.com', 'mercadopago.com.ar', 'mercadopago.com.br',
        'mercadopago.com.mx',
    ),
    'mail': (
        'mail.google.com', 'gmail.com', 'googlemail.com', 'mail.ru', 'mail.yandex.ru',
        'mail.yandex.com', 'mail.yahoo.com', 'outlook.com', 'outlook.live.com',
        'outlook.office.com', 'outlook.office365.com', 'hotmail.com', 'protonmail.com',
        'mail.proton.me', 'tuta.com', 'fastmail.com', 'ukr.net', 'icloud.com',
    ),
    'accounts': (
        'accounts.google.com', 'appleid.apple.com', 'account.apple.com', 'idmsa.apple.com',
        'account.microsoft.com', 'login.live.com', 'account.proton.me', 'id.vk.com',
        'passport.yandex.ru', 'passport.yandex.com', 'id.yandex.ru', 'login.yahoo.com',
    ),
    'passwords': (
        '1password.com', '1password.eu', '1password.ca', 'bitwarden.com', 'bitwarden.eu',
        'lastpass.com', 'dashlane.com', 'keepersecurity.com', 'nordpass.com',
        'passwords.google.com', 'pass.proton.me', 'passbolt.com', 'enpass.io',
    ),
    'government': (
        'gosuslugi.ru', 'gov.ru', 'nalog.ru', 'mos.ru', 'sfr.gov.ru', 'rosreestr.gov.ru',
        'gov.ua', 'gov.uk', 'gov.pl', 'login.gov', 'usa.gov', 'irs.gov', 'canada.ca',
        'service-public.fr', 'bund.de', 'europa.eu',
    ),
    'health': (
        'emias.info', 'emias.mos.ru', 'minzdrav.gov.ru',
        'helsi.me', 'ehealth.gov.ua', 'nhs.uk', 'mychart.com', 'epic.com',
        'mayoclinic.org', 'clevelandclinic.org', 'healthcare.gov', 'medicare.gov',
    ),
    'crypto': (
        'coinbase.com', 'binance.com', 'binance.us', 'kraken.com', 'okx.com',
        'bybit.com', 'crypto.com', 'blockchain.com', 'metamask.io', 'trustwallet.com',
        'trezor.io', 'ledger.com', 'exodus.com', 'phantom.app', 'walletconnect.com',
    ),
    'organization': (
        'login.microsoftonline.com', 'login.microsoft.com', 'login.windows.net',
        'microsoftonline.us', 'okta.com', 'okta-emea.com', 'oktapreview.com',
        'auth0.com', 'onelogin.com', 'duosecurity.com', 'pingidentity.com',
        'cloudflareaccess.com', 'awsapps.com', 'signin.aws.amazon.com',
    ),
})
CATEGORIES = frozenset(_GROUPS)
# Where people sell and are paid. These accounts are lost for the same reason as those of a payment service, so a VPN that a
# stranger carries leaves these sites out. The proxy gateway still opens them: looking at prices there is an ordinary use, and
# nobody signs in with it. So they are no group of the policy.
SELLERS = (
    'ebay.com', 'ebay.co.uk', 'ebay.de', 'ebay.fr', 'ebay.it', 'ebay.es', 'ebay.at', 'ebay.ch', 'ebay.nl', 'ebay.be', 'ebay.ie',
    'ebay.pl', 'ebay.ca', 'ebay.com.au',
    'etsy.com', 'depop.com', 'poshmark.com', 'mercari.com', 'vinted.com', 'allegro.pl',
    # Only the part for sellers. The shop itself has no such trouble.
    'sellercentral.amazon.com', 'sellercentral-europe.amazon.com', 'sellercentral.amazon.co.uk', 'sellercentral.amazon.de',
    'sellercentral.amazon.fr', 'sellercentral.amazon.it', 'sellercentral.amazon.es', 'sellercentral.amazon.nl',
    'sellercentral.amazon.pl', 'sellercentral.amazon.se', 'sellercentral.amazon.com.tr', 'sellercentral.amazon.co.jp',
    'sellercentral.amazon.ca', 'sellercentral.amazon.com.mx', 'sellercentral.amazon.com.br', 'sellercentral.amazon.com.au',
    'sellercentral.amazon.in', 'sellercentral.amazon.ae', 'sellercentral.amazon.sa', 'sellercentral.amazon.sg',
    'kdp.amazon.com', 'seller.walmart.com', 'admin.shopify.com', 'accounts.shopify.com',
    'upwork.com', 'fiverr.com', 'freelancer.com', 'peopleperhour.com', 'guru.com',
)
MAX_DOMAINS = 1024


def index(groups):
    """Snapshot a canonical group document without retaining its mutable lists."""
    return MappingProxyType({name: category for category, names in groups.items() for name in names})


BUILTIN = index(_GROUPS)


def past_strangers():
    """Sites that do not go through a server of a stranger: banks, payments, state services and accounts of sellers.

    One list for the gateway of the home and the phone, see release/direct_sites.py of the Android app.
    """
    return (*_GROUPS['finance'], *_GROUPS['government'], *SELLERS)


def _name(value):
    if type(value) is not str or not 1 <= len(value) <= 254:
        raise ValueError
    labels = unicodedata.normalize('NFC', value.lower()).removesuffix('.').split('.')
    if len(labels) < 2:
        raise ValueError
    canonical = []
    for label in labels:
        # Keep only unambiguous IDNA round trips. In particular, do not
        # silently map a Unicode label to a different ASCII name.
        encoded = label.encode('idna')
        decoded = encoded.decode('idna')
        if (not label or b'.' in encoded or decoded.encode('idna') != encoded
                or (not label.isascii() and decoded != label)):
            raise ValueError
        canonical.append(encoded.decode('ascii'))
    host = route_policy._host('.'.join(canonical))
    if type(host) is not str:
        raise ValueError
    return host


def parse(groups):
    """Produce canonical groups for the policy hash and an immutable lookup."""
    if type(groups) is not dict or not groups or groups.keys() - CATEGORIES:
        raise ValueError
    canonical, seen = {}, set()
    for category, names in groups.items():
        if type(names) is not list or not names or len(seen) + len(names) > MAX_DOMAINS:
            raise ValueError
        domains = sorted(_name(name) for name in names)
        if len(set(domains)) != len(domains) or seen.intersection(domains):
            raise ValueError
        seen.update(domains)
        canonical[category] = domains
    return canonical, frozenset(seen)


def _suffixes(host):
    while host:
        yield host
        host = host.partition('.')[2]


def matches(host, domains=BUILTIN):
    """Match the canonical ASCII host from route_policy at whole-label boundaries."""
    return any(suffix in domains for suffix in _suffixes(host))


def categories(host, domains):
    """Include every matching category, even if a more specific suffix exists."""
    return sorted({domains[suffix] for suffix in _suffixes(host) if suffix in domains})


def covers_builtin(pattern):
    """Could a name permission include a protected destination?"""
    if not isinstance(pattern, str):
        return False
    return (matches(pattern.removeprefix('*.'))
            or pattern.startswith('*.') and any(name.endswith(pattern[1:]) for name in BUILTIN))
