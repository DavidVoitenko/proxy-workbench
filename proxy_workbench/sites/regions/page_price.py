"""Find the one price of a page. No price is better than a wrong one.

`find` answers with the price as the page writes it and a note: 'text' when it stands only in the text,
'several' when the page names more than one and nothing says which one counts.
"""
from decimal import Decimal
import re


# A number up to 24 characters. The bound keeps the search fast on a page made to be slow.
_RUN = r"[0-9](?:[0-9., '’\u00a0\u202f\u2009]{0,22}[0-9])?"
_START = r"(?<![0-9])(?<![0-9][., '’\u00a0\u202f\u2009])"
_FORM = re.compile(r"""(?:
      [0-9]{1,9}
    | [0-9]{1,3}(?P<sep>[., '’\u00a0\u202f\u2009])[0-9]{3}(?:(?P=sep)[0-9]{3}){0,3}
    | [0-9]{1,2}(?P<india>,)(?:[0-9]{2},){1,4}[0-9]{3}
    )(?:(?P<point>[.,])[0-9]{1,2})?""", re.X)
# One sign can stand for several currencies. The codes are only for comparing, never for showing.
_UNITS = {
    '$': 'USD CAD AUD NZD HKD SGD TWD MXN ARS CLP COP', 'US$': 'USD', 'US $': 'USD', 'CA$': 'CAD', 'C$': 'CAD', 'A$': 'AUD',
    'AU$': 'AUD', 'NZ$': 'NZD', 'HK$': 'HKD', 'NT$': 'TWD', 'S$': 'SGD', 'MX$': 'MXN', 'R$': 'BRL', '€': 'EUR',
    'euro': 'EUR', 'eur': 'EUR', 'Eur': 'EUR', 'Euro': 'EUR', '£': 'GBP', '¥': 'JPY CNY', '￥': 'JPY CNY', '円': 'JPY',
    '元': 'CNY TWD', '₽': 'RUB', 'руб.': 'RUB BYN', 'руб': 'RUB BYN', 'р.': 'RUB BYN', '₴': 'UAH', 'грн.': 'UAH', 'грн': 'UAH',
    '₹': 'INR', 'Rs.': 'INR PKR LKR', 'Rs': 'INR PKR LKR', '₩': 'KRW', '원': 'KRW', '₺': 'TRY', 'TL': 'TRY', '₫': 'VND',
    '₪': 'ILS', '₸': 'KZT', '฿': 'THB', '₱': 'PHP', '₦': 'NGN', '₾': 'GEL', '₼': 'AZN', 'zł': 'PLN', 'Kč': 'CZK',
    'Ft': 'HUF', 'lei': 'RON MDL', 'лв.': 'BGN', 'лв': 'BGN', 'kr.': 'SEK NOK DKK ISK', 'kr': 'SEK NOK DKK ISK',
    'Fr.': 'CHF', 'RM': 'MYR', 'Rp': 'IDR',
}
_CODES = (
    'USD EUR GBP JPY CNY CAD AUD CHF INR RUB UAH BYN KZT PLN CZK HUF RON BGN SEK NOK DKK ISK TRY BRL MXN ARS CLP COP PEN '
    'KRW TWD HKD SGD NZD ZAR AED SAR QAR KWD BHD OMR JOD TND EGP MAD ILS THB VND IDR MYR PHP PKR LKR BDT NGN KES GEL '
    'AMD AZN MDL RSD').split()
_UNITS.update((code, code) for code in _CODES)
_THREE_DECIMALS = {'KWD', 'BHD', 'OMR', 'JOD', 'TND'}


def _either(units):
    return '(?:' + '|'.join(re.escape(unit) for unit in sorted(units, key=len, reverse=True)) + ')'


# Letters need an end of the word beside them. In Chinese, Japanese and Korean no space ends a word.
_SIGNS = {unit for unit in _UNITS if not unit[0].isalpha() or unit[-1] in '$円元원'}
_SIGN = _either(_SIGNS)
_WORD = r'(?<![^\W\d_])' + _either(_UNITS.keys() - _SIGNS) + r'(?![^\W\d_])'
_UNIT = f'(?:{_SIGN}|{_WORD})'
_MONEY = (rf'(?:{_UNIT}\s{{0,3}}{_RUN}(?:[.,:]?[-–—]{{1,2}})?(?:\s{{0,3}}{_either(_CODES)}(?!\w))?'
          rf'|{_RUN}(?:[.,:]?[-–—]{{1,2}})?\s{{0,3}}{_UNIT})')
_ANY = re.compile(rf'{_UNIT}\s{{0,3}}{_RUN}|{_START}{_RUN}(?:[.,:]?[-–—]{{1,2}})?\s{{0,3}}{_UNIT}')
_LABEL = (r'(?:our |current |sale |today.s )?price|(?:unser )?preis|prix|precio|prezzo|preço|cena|fiyatı?|prijs|pris|hinta|'
          r'цена|ціна|(?:販売)?価格|价格|價格|售价')
_TAX = (r'(?:incl(?:\.|uding|udes)? (?:vat|tax(?:es)?|gst)|(?:vat|tax|gst) included|inkl\.? (?:[0-9]{1,2} ?% )?(?:mwst|ust|moms)\.?|ttc|'
        r'iva (?:incluido|inclusa|incl\.?|incluído)|incl\.? btw|kdv dahil|z vat|brutto|с ндс|з пдв|税込|含税)')
# The whole line has to be a price. What else stands there could be 'from', 'over' or 'a month' in any language.
_LINE = re.compile(rf'\s*(?:(?i:{_LABEL})\s*:?\s*)?({_MONEY})\s*[(（,]?\s*(?i:{_TAX})?\s*[)）]?[\s*]*')

# The line before or after can say that the amount is something else. A few words, not a list for every language:
# this only adds to the checks above, and the table says that such a price comes from the text.
_BEFORE = re.compile(
    r'\b(?:shipping|deliver|postage|instal|payments?\b|monthly|per month|save\b|saving|discount|was\b|before\b|regular|list price|'
    r'rrp|msrp|uvp|cart\b|basket|total|subtotal|deposit|gift|coupon|voucher|fee\b|fees\b|balance|'
    r'versand|liefer|monat|rate\b|raten\b|statt\b|rabatt|spar|warenkorb|summe|gesamt|gutschein|pfand|'
    r'env[ií]o|entrega|cuota|mensual|antes\b|ahorr|descuento|carrito|cesta|livraison|mensualit|mois\b|avant\b|remise|panier|'
    r'frete|parcela|desconto|carrinho|spedizion|consegna|rata\b|rate\b|prima\b|sconto|risparmi|carrello|'
    r'wysył|dostaw|rabat|koszyk|razem|kargo|teslimat|taksit|aylık|indirim|sepet|toplam|verzend|bezorg|korting|winkelwagen|'
    r'доставк|взнос|рассрочк|месяц|плат[её]ж|скидк|эконом|раньше|было\b|стар(?:ая|ой) цен|корзин|итог|сумм|залог|купон|'
    r'внеск|місяц|знижк|раніше|кошик|разом)|'
    r'\b(?:from|starting at|over|above|up to|until|min\.?|minimum|от|свыше|до|від|понад|ab|über|bis|desde|hasta|más de|'
    r'à partir de|dès|jusqu’à|a partir de|acima de|até|a partire da|da|oltre|fino a|od|do|powyżej|vanaf|tot)\s*:?\s*$|'
    r'运费|運費|配送|送料|分期|每月|月々|分割|原价|原價|定価|割引|购物车|合计|カート|合計', re.I)
_AFTER = re.compile(
    r'\s*(?:[/×*+%–—-]|[xх] ?[0-9]|(?:off|monthly|mtl\.?|monatlich|mensual|par mois|al mese|por mês|al mes|miesięcznie|aylık|'
    r'(?:per|a|pro|/|в|за|на) ?(?:month|year|week|day|night|person|monat|jahr|mes|mois|mese|kg|'
    r'месяц|мес|год|неделю|сутки|день|ночь|місяць|рік)|'
    r'and up|or more|и выше|起|から|以上|/?月|回払い)(?!\w)|'
    r'(?:shipping|delivery|versand|livraison|env[ií]o|spedizione|доставка|送料|运费)\s*$)', re.I)
_BARE_NUMBER = re.compile(r'[\s0-9.,]+')

_GOODS = {'Product', 'IndividualProduct', 'SomeProducts', 'ProductModel', 'ProductGroup', 'Vehicle', 'Car', 'Motorcycle', 'Book',
          'SoftwareApplication', 'MobileApplication', 'WebApplication', 'VideoGame', 'Event', 'Course', 'Service'}
_LISTS = {'ItemList', 'CollectionPage', 'SearchResultsPage', 'OfferCatalog'}
_PLAIN_PRICES = {'PriceSpecification', 'UnitPriceSpecification', 'CompoundPriceSpecification'}


def _number(run):
    form = _FORM.fullmatch(run)
    if not form or form['point'] and form['point'] == (form['sep'] or form['india']):
        return None
    digits = re.sub('[^0-9]', '', run[:form.start('point')] if form['point'] else run)
    return Decimal(digits + ('.' + run[form.end('point'):] if form['point'] else ''))


def money(text):
    """The number and the currencies an amount can mean. None when it cannot be read for certain."""
    run, unit = re.search(_RUN, text), re.search(_UNIT, text)
    number = run and unit and _number(run[0])
    if not number:                              # Zero is a placeholder or an empty cart.
        return None
    code = re.search(r'(?<![A-Z])[A-Z]{3}$', text)      # $1,299.00 USD
    return number, frozenset((code[0] if code and code[0] in _UNITS else _UNITS[unit[0]]).split())


def same(first, second):
    """23.50 EUR and 23,50 € are one price."""
    if not first or not second:
        return first == second
    one, two = money(first), money(second)
    return first == second if not one or not two else one[0] == two[0] and bool(one[1] & two[1])


def _listed(value, currency):
    """An amount from the data for search engines. A point stands before the cents there."""
    value = ' '.join(value.split()) if isinstance(value, str) else ''
    currency = currency.strip() if isinstance(currency, str) else ''
    currency = currency if currency in _UNITS else currency.upper()
    if re.fullmatch(_MONEY, value):
        return value if money(value) else None
    if not re.fullmatch('[A-Z]{3}', currency) and currency not in _UNITS:
        return None
    if plain := re.fullmatch(r'([0-9]{1,9})\.([0-9]{3,8})', value):
        cents = plain[2].rstrip('0')
        if len(cents) > (3 if currency in _THREE_DECIMALS else 2):
            return None                         # 1.299 is one euro thirty here and thousands in a shop's own text.
        value = plain[1] + '.' + cents.ljust(2, '0')
    elif not _FORM.fullmatch(value) or not _number(value):
        return None
    return f'{value} {currency}' if re.search('[1-9]', value) else None


# ---- The data for search engines ----

def _types(node):
    types = node.get('@type', [])
    return {re.split('[/#:]', name)[-1] for name in (types if isinstance(types, list) else [types]) if isinstance(name, str)}


def _all(value):
    return value if isinstance(value, list) else [] if value in (None, '') else [value]


class _Goods:
    """What the products of one kind of markup say about their price."""

    def __init__(self, items):
        self.found, self.listing, self.ids, self.seen = [], False, {}, set()
        self._index(items)
        self._top(items)
        # Many products on one page: whichever it is, the answer is the same after the first fifty.
        self.offers = []
        for thing in self.found[:50]:
            self.seen = set()
            self.offers.append((_plain((_all(thing.get('name')) or [''])[0]), list(self._offers(thing))))

    def _index(self, items):
        # Parts of the graph refer to each other by name.
        stack = [items]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                if isinstance(name := node.get('@id'), str) and len(node) > 1:
                    self.ids.setdefault(name, node)
                stack.extend(value for value in node.values() if isinstance(value, (dict, list)))
            else:
                stack.extend(value for value in node if isinstance(value, (dict, list)))

    def _nodes(self, value):
        for node in _all(value):
            if isinstance(node, dict):
                name = node.get('@id')
                node = self.ids.get(name, node) if isinstance(name, str) and len(node) <= 2 else node
                if id(node) not in self.seen:
                    self.seen.add(id(node))
                    yield node

    def _top(self, items):
        # Only what the page itself is about. Related and similar things, lists and reviews hang on other names.
        for node in self._nodes(items):
            types = _types(node)
            if types & _GOODS:
                self.found.append(node)
                continue
            self.listing |= bool(types & _LISTS)
            for key in ('@graph', 'mainEntity'):
                self._top(node.get(key))

    def _offers(self, thing, currency=''):
        """Every amount of the offers. None stands for an offer without a clear one, False for 'from'."""
        for offer in self._nodes(thing.get('offers')):
            if (deal := offer.get('businessFunction')) and not str(deal).rstrip('/').endswith('Sell'):
                continue                        # To rent out or to buy up.
            unit = (_all(offer.get('priceCurrency')) or [currency])[0]
            amounts = [_listed(value, unit) for value in _all(offer.get('price'))]
            if not amounts:
                amounts = [_listed(value, (_all(part.get('priceCurrency')) or [unit])[0])
                           for part in self._nodes(offer.get('priceSpecification')) if self._current(part)
                           for value in _all(part.get('price'))]
            low, high = _all(offer.get('lowPrice')), _all(offer.get('highPrice'))
            amounts += [_listed(value, unit) for value in low + high]
            inner = list(self._offers(offer, unit))
            if low and not high and not inner:
                amounts.append(False)
            yield from amounts + inner or [None]
        for variant in self._nodes(thing.get('hasVariant')):
            yield from self._offers(variant, currency)

    @staticmethod
    def _current(part):
        kinds = _types(part)
        kind = ' '.join(map(str, _all(part.get('priceType'))))
        # A crossed-out, recommended, member's, monthly or per-kilogram price is not the price.
        return ((not kinds or kinds & _PLAIN_PRICES) and (not kind or kind.rstrip('/').endswith('SalePrice'))
                and not part.keys() & {'referenceQuantity', 'billingDuration', 'billingIncrement', 'validForMemberTier'}
                and str(part.get('unitCode')) not in ('HUR', 'DAY', 'WEE', 'MON', 'ANN'))

    def answer(self, names):
        """'one' with the price, 'several', 'different' products, 'unclear', 'list' or ''."""
        if not self.found:
            return 'list' if self.listing else '', ''
        named = self.offers
        if len({name for name, _ in named}) > 1:
            named = [one for one in named if one[0] in names] or named
        amounts = [amount for _, prices in named for amount in prices]
        known = [amount for amount in amounts if amount]
        alike = all(same(known[0], amount) for amount in known)
        if len({name for name, _ in named}) > 1 and not (known and alike and all(prices for _, prices in named)
                                                        and len(known) == len(amounts)):
            return 'different' if known else 'unclear', ''
        if not known:
            return 'unclear', ''
        if not alike or False in amounts:
            return 'several', ''
        return ('unclear', '') if None in amounts else ('one', known[0])


def _plain(text):
    return ' '.join(re.findall(r'\w+', text.casefold())) if isinstance(text, str) else ''


# ---- The text ----

def _written(lines):
    clean, first, others = '', None, False
    for index, (text, own, heading) in enumerate(lines):
        for match in _ANY.finditer(text):
            value = money(match[0])
            if value is None:
                others |= bool(re.search('[1-9]', match[0]))
            elif first is None:
                first = value
            else:
                others |= not (first[0] == value[0] and first[1] & value[1])
        line = own and not clean and len(text) < 120 and _LINE.fullmatch(text)
        if not line or not money(line[1]):
            continue
        before, _, title = lines[index - 1] if index else ('', True, False)
        after = lines[index + 1][0] if index + 1 < len(lines) else ''
        amount = line[1].replace('\n', '').strip()
        # The words beside another amount belong to that one. A lone number on the open side can be a part of this one.
        if (not title and len(before) < 80 and _BEFORE.search(before) and not _ANY.search(before)
                or amount[0].isdigit() and _BARE_NUMBER.fullmatch(before)
                or amount[-1].isdigit() and _BARE_NUMBER.fullmatch(after) or len(after) < 80 and _AFTER.match(after)):
            continue
        clean = amount
    if not clean:
        return '', ''
    return ('', 'several') if others else (clean, 'text')


def find(data, micro, graph, lines, names):
    """`data` is JSON-LD, `micro` microdata, `graph` the pairs of Open Graph, `lines` the text of the page."""
    names = {_plain(name) for name in names} - {''}
    states, found = [], []
    for items in (data, micro):
        state, price = _Goods(items).answer(names)
        states.append(state)
        if price:
            found.append(price)
    amounts = [price for amount, currency in graph if (price := _listed(amount, currency))]
    if 'several' in states or any(not same(amounts[0], price) for price in amounts):
        return '', 'several'
    if 'different' in states:
        found = []                              # Which product is the page about? Open Graph speaks for the whole page.
    found += amounts[:1]
    if found:
        one = money(found[0])
        for price in found[1:]:
            two = money(price)
            # Another currency can be the one of the shop itself. Another number in the same one is a contradiction.
            if one and two and one[1] & two[1] and one[0] != two[0]:
                return '', 'several'
        return found[0], ''
    if 'different' in states:
        return '', 'several'
    return ('', '') if 'list' in states else _written(lines)
