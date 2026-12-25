"""Made-up shop pages. A wrong price is worse than none, so most of them have to give none."""
import json
import unittest

from proxy_workbench.sites.regions import page_price
from proxy_workbench.sites.regions.page_data import extract
from tests.support.web_support import ROOT

PAGES = ROOT / 'tests' / 'fixtures' / 'shop_pages'
# The price as the page writes it, and what the table says beside it.
SHOPS = {
    'br-related-first': ('1299.90 BRL', ''), 'ch-text': ('CHF 1’299.00', 'text'), 'de-structured': ('1234.56 EUR', ''),
    'de-two-prices': ('', 'several'), 'es-range': ('', ''), 'fr-crossed-out': ('50.00 EUR', ''),
    'fr-crossed-out-text': ('50,00 €', 'text'), 'gb-from': ('', ''), 'gb-from-phrase': ('', ''),
    'in-microdata': ('123456.00 INR', ''), 'in-text': ('₹1,23,456', 'text'), 'jp-text': ('¥12,800', 'text'),
    'list-of-products': ('', ''), 'pl-instalments': ('', ''), 'proxies-for-sale': ('30 USD', ''), 'related-only': ('', ''),
    'ru-text': ('1\u00a0234,56\u00a0₽', 'text'), 'split-cents': ('', ''), 'us-delivery-threshold': ('', ''),
    'us-opengraph': ('1,299.00 USD', ''), 'us-text': ('$1,299.00 USD', 'text'), 'us-variants': ('', 'several'),
    'us-variants-one-price': ('19.99 USD', ''),
}
OTHERS = {'login': 'login', 'robot-check': 'captcha', 'proxy-error': 'proxy'}


def read(name, **options):
    return extract((PAGES / f'{name}.html').read_text(encoding='utf-8'), **options)


def shop(data='', body='', title='Shop'):
    script = f'<script type="application/ld+json">{json.dumps(data)}</script>' if data else ''
    return extract(f'<title>{title}</title>{script}{body}')


def offer(price, currency='USD', **more):
    return {'@type': 'Offer', 'price': price, 'priceCurrency': currency, **more}


def product(offers, name='Tea', **more):
    return {'@type': 'Product', 'name': name, **more, 'offers': offers}


class Prices(unittest.TestCase):
    def priced(self, result, price='', note=''):
        self.assertEqual((result['reason'], result.get('price'), result.get('price_note')), ('open', price, note))

    def test_every_page_gives_its_price_or_says_that_there_is_none(self):
        self.assertEqual({path.stem for path in PAGES.glob('*.html')}, {*SHOPS, *OTHERS, 'refused'})
        for name, (price, note) in SHOPS.items():
            with self.subTest(page=name):
                self.priced(read(name), price, note)

    def test_neighbours_are_never_one_number(self):
        for body, price in [('<h1>iPhone 15</h1><span>999 €</span>', '999 €'),
                            ('<span>4.8</span><span>127</span><span>450 €</span>', ''), ('12<sup>99</sup> €', ''),
                            ('<span>1</span><span>299 €</span>', ''), ('<div>1</div><div>299 €</div>', '')]:
            with self.subTest(body=body):
                self.priced(extract(body), price, 'text' if price else '')

    def test_an_amount_with_other_words_is_not_a_price(self):
        for body in ('Free shipping over $50', '12 payments of $25', '$25/month', '10-20 €', '$10–20', 'from $10',
                     '$12<sup>99</sup>', 'à partir de <b>10 €</b>', '$12 OFF', '-$40', '1.2.3 €', '999 € zzgl. MwSt.',
                     '<div>Delivery</div><div>$5</div>', '<div>$25</div><div>per month</div>', '<div>Total</div><div>$25</div>',
                     '<div>$0.00</div>', '<aside><p>$25</p></aside>', '<div hidden>$25</div>', '<p>mit Karte 25 €</p>'):
            with self.subTest(body=body):
                self.priced(extract(body))

    def test_numbers_are_read_as_people_write_them(self):
        for text, number in [('1.234,56 €', '1234.56'), ('1\u202f234,56 ₽', '1234.56'), ('₹1,23,456', '123456'),
                             ('¥12,800', '12800'), ('$1,299.00', '1299.00'), ("CHF 1'299.00", '1299.00'), ('12,- €', '12'),
                             ('2 499 kr', '2499'), ('R$ 1.299,90', '1299.90')]:
            with self.subTest(text=text):
                self.assertEqual(str(page_price.money(text)[0]), number)
                self.priced(extract(text), text, 'text')
        self.assertTrue(page_price.same('23.50 EUR', '23,5 €'))
        for other in ('23.50 USD', '23.51 EUR', ''):
            self.assertFalse(page_price.same('23.50 EUR', other))

    def test_data_for_search_engines_counts_only_for_the_product_of_the_page(self):
        old = {'priceType': 'https://schema.org/StrikethroughPrice', 'price': 90, 'priceCurrency': 'USD'}
        monthly = {'@type': 'UnitPriceSpecification', 'price': 5, 'priceCurrency': 'USD', 'billingDuration': 12}
        cup = product(offer(7), 'Cup')
        for data, price, note in [
                (product({'@type': 'Offer', 'priceSpecification': [old, {'price': 50, 'priceCurrency': 'USD'}]}), '50 USD', ''),
                (product({'@type': 'Offer', 'priceSpecification': [monthly]}), '', ''),
                (product(offer(100), isRelatedTo=product(offer(5))), '100 USD', ''),
                ({'@type': 'ItemList', 'itemListElement': [product(offer(5)), cup]}, '', ''),
                (product({'@type': 'AggregateOffer', 'offers': [offer(90), offer(5)]}), '', 'several'),
                (product({'@type': 'AggregateOffer', 'lowPrice': 5, 'priceCurrency': 'USD'}), '', 'several'),
                (product([offer(5), offer('5.00')]), '5 USD', ''), (product([offer(5), {'@type': 'Offer'}]), '', ''),
                ([product(offer(5)), cup], '', 'several'), ([product(offer(5)), product(offer(6))], '', 'several'),
                (product(offer('1.299', 'EUR')), '', ''), (product(offer('1299.0000', 'EUR')), '1299.00 EUR', ''),
                (product(offer('12.345', 'KWD')), '12.345 KWD', ''), (product(offer(0)), '', ''), (product(offer(5, '')), '', ''),
                (product(offer(5, businessFunction='http://purl.org/goodrelations/v1#LeaseOut')), '', '')]:
            with self.subTest(data=data):
                self.priced(shop(data, 'x'), price, note)
        self.priced(shop([product(offer(5)), cup], '<h1>Cup</h1>'), '7 USD')
        # The second block counts as much as the first one.
        self.priced(shop(product(offer(5)), '<script type="application/ld+json">%s</script>x' % json.dumps(product(offer(6)))),
                    '', 'several')

    def test_the_page_contradicts_itself(self):
        graph = '<meta property="og:price:amount" content="%s"><meta property="og:price:currency" content="%s">x'
        self.priced(shop(product(offer('5.00')), graph % ('6', 'USD')), '', 'several')
        self.priced(shop(product(offer('5.00')), graph % ('6', 'EUR')), '5.00 USD')
        self.priced(extract(graph % ('21', 'PLN')), '21 PLN')
        self.priced(extract('<span itemprop="price">45.00</span><meta itemprop="priceCurrency" content="JPY">'))

    def test_a_hostile_page_ends_the_reading(self):
        deep = '{"@type":"Product","offers":' * 3000 + '{}' + '}' * 3000
        for body in ('1 ' * 60000 + '€', '<b>' * 20000 + '</i>' * 20000, '<svg>' * 5000, '[' * 50000,
                     f'<script type="application/ld+json">{deep}</script>x', '<b itemprop=name itemscope>' * 5000 + 'x'):
            self.assertFalse(extract(body).get('price'))


class Kinds(unittest.TestCase):
    def test_a_page_that_asks_or_refuses_is_named_as_such(self):
        for name, reason in OTHERS.items():
            with self.subTest(page=name):
                self.assertEqual(read(name), dict(reason=reason))
        # A refusal for good asks nobody to prove anything.
        self.assertEqual(read('refused', status=403), dict(reason='http'))
        for html, status, path, reason in [
                ('<title>Just a moment...</title>', 403, '', 'captcha'), ('<title>Verify you are human</title>$5', 200, '', 'captcha'),
                ('<title>Forbidden</title><div class="h-captcha"></div>', 403, '', 'captcha'),
                ('<title>Sign in - Shop</title>', 200, '', 'login'), ('<title>Вход | Магазин</title>', 200, '', 'login'),
                ('Hello', 200, '/login', 'login'), ('Hello', 401, '', 'login'), ('Hello', 407, '', 'proxy'),
                ('<title>Proxy Error</title>$100', 200, '', 'proxy'), ('<title>502</title>Squid Error', 502, '', 'proxy'),
                ('', 200, '', 'empty'), ('Hello', 404, '', 'http')]:
            with self.subTest(html=html, status=status):
                self.assertEqual(extract(html, status, path=path)['reason'], reason)

    def test_a_shop_page_with_forms_stays_a_shop_page(self):
        for title, body in [('Red shoes - Shop', '<div>Sign in</div>'), ('Red shoes - Shop', '<form action="/login"></form>'),
                            ('Red shoes - Shop', '<div class="login-popup"><input type="password"></div>'),
                            ('Red shoes - Shop', '<form action="/login"><input type="password"></form>'),
                            ('Red shoes - Shop', '<form><textarea></textarea><div class="g-recaptcha"></div></form>'),
                            ('Red shoes - Shop', '<footer>Protected by reCAPTCHA</footer>'),
                            ('Вход в пещеру - тур', ''), ('Proxy server X1 - Shop', ''), ('X-ray identification', 'Array ID')]:
            with self.subTest(title=title, body=body):
                result = extract(f'<title>{title}</title>{body}<p>$30</p>')
                self.assertEqual((result['reason'], result['title'], result['price']), ('open', title, '$30'))
        # Without a price the page speaks with its own text.
        story = '<title>Red shoes</title><form><input type="password"></form><div class="g-recaptcha"></div><p>' + 'word ' * 100
        self.assertEqual(extract(story)['reason'], 'open')
        for title in ('Proxy error: how to repair it', 'Captcha', 'Anmeldung | Sommerkurs', 'Just a moment of tea'):
            self.assertEqual(extract(f'<title>{title}</title><p>' + 'word ' * 100)['reason'], 'open', title)
        self.assertEqual(extract('<title>Sizes</title><p>$30</p><p>$40</p><input type="password">')['reason'], 'open')
        self.assertEqual(extract('<title>Contact</title><form><input type="email"><div class="g-recaptcha"></div></form>')['reason'], 'open')

    def test_only_the_title_of_the_page_is_its_title(self):
        page = extract('<title>Shop</title><svg><title>Search icon</title></svg><svg><g><svg></svg><title>Proxy server</title></g></svg>x')
        self.assertEqual((page['reason'], page['title']), ('open', 'Shop'))
        self.assertEqual(extract('<svg><title>Cart</title></svg>x')['title'], '')
