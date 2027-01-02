"""Options of `proxy-workbench gateway` that change the exit automatically. Imports the gateway only when they are used."""
from __future__ import annotations

from proxy_workbench.unblock.nodes.model import UnblockError


def add_arguments(parser, tr):
    """Options of `proxy-workbench gateway`. Without --auto-change nothing here is used."""
    group = parser.add_argument_group(tr('gateway: автоматическая смена выхода', 'gateway: change the exit automatically'))
    add = group.add_argument
    add('--auto-change', action='store_true', help=tr(
        'gateway: менять выход, когда сайт отказывает или соединение обрывается; без этого флага выключено',
        'gateway: change the exit when a site refuses or the connection breaks; off without this flag'))
    add('--change-for', action='append', metavar='HOST', help=tr(
        'gateway: только для этого сайта, можно несколько раз; по умолчанию для всех',
        'gateway: for this site only, repeatable; every site by default'))
    add('--change-on', metavar='CODES', help=tr(
        'gateway: ответы сайта, после которых выход меняется, через запятую, или none; по умолчанию 403,429,503',
        'gateway: replies of a site that change the exit, comma-separated, or none; default 403,429,503'))
    add('--change-text', action='append', metavar='TEXT', help=tr(
        'gateway: менять выход, если на странице HTTP есть этот текст; можно несколько раз',
        'gateway: change the exit when an HTTP page has this text; repeatable'))
    add('--change-every', type=int, metavar='SECONDS', help=tr(
        'gateway: менять выход и по времени, каждые N секунд', 'gateway: also change the exit every N seconds'))
    add('--change-pause', type=int, metavar='SECONDS', help=tr(
        'gateway: сколько секунд не возвращаться на прежний выход для этого сайта; по умолчанию 300',
        'gateway: seconds before a site gets the previous exit again; default 300'))
    add('--exit-order', metavar='TIERS', help=tr(
        'gateway: порядок выходов: public (бесплатные), personal (свои), paid (платные); по умолчанию public, '
        'затем personal с --own-exits и paid с --paid-exits',
        'gateway: order of exits: public (free), personal (your own), paid; default public, '
        'then personal with --own-exits and paid with --paid-exits'))
    add('--own-exits', metavar='FILE', help=tr(
        'gateway: файл со своими прокси, по одному scheme://user:password@host:port в строке',
        'gateway: file with your own proxies, one scheme://user:password@host:port per line'))
    add('--paid-exits', metavar='FILE', help=tr(
        'gateway: такой же файл с платными прокси', 'gateway: the same kind of file with paid proxies'))
    add('--paid-daily-mb', type=int, metavar='MB', help=tr(
        'gateway: сколько мегабайт в сутки (UTC) можно потратить через платные прокси',
        'gateway: megabytes a day (UTC) that paid proxies may use'))
    add('--paid-daily-requests', type=int, metavar='N', help=tr(
        'gateway: сколько соединений в сутки (UTC) можно открыть через платные прокси',
        'gateway: connections a day (UTC) that paid proxies may open'))
    add('--mobile-links', metavar='FILE', help=tr(
        'gateway: файл со строками «прокси ссылка пауза»: ссылка провайдера, которая меняет адрес мобильного прокси. '
        'Ссылка http:// уйдёт без шифрования',
        'gateway: file with "proxy link pause" lines: the provider link that changes the address of a mobile proxy. '
        'An http:// link travels unencrypted'))


_CHANGE = ('change_for', 'change_on', 'change_text', 'change_every', 'change_pause', 'exit_order', 'own_exits',
           'paid_exits', 'paid_daily_mb', 'paid_daily_requests', 'mobile_links')


def _lines(path):
    limit = 4 * 1024 * 1024
    try:
        with open(path, encoding='utf-8-sig') as stream:
            text = stream.read(limit + 1)
    except (OSError, UnicodeError):
        raise UnblockError('rotation_file') from None
    if len(text) > limit:
        raise UnblockError('rotation_file')
    return [line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith('#')]


def from_args(args):
    """A `Rotation` for the command line, or None when the owner did not switch it on."""
    if not getattr(args, 'auto_change', False):
        if any(getattr(args, name, None) is not None for name in _CHANGE):
            raise UnblockError('rotation_off')
        return None
    from proxy_workbench.gateway.rotation.automatic import TIERS, FixedPool, Policy, Rotation
    from proxy_workbench.gateway.rotation.settings import REFUSALS, rotator
    try:
        codes = list(REFUSALS) if args.change_on is None else [] if args.change_on.strip() == 'none' else \
            [int(code) for code in args.change_on.split(',')]
    except ValueError:
        raise UnblockError('rotation_invalid', 'on_status') from None
    tiers = [name.strip() for name in args.exit_order.split(',')] if args.exit_order is not None else \
        [name for name, chosen in zip(TIERS, (True, args.own_exits, args.paid_exits)) if chosen]
    document = dict(hosts=args.change_for or ['*'], on_status=codes, on_text=args.change_text or [], tiers=tiers,
                    cooldown=300 if args.change_pause is None else args.change_pause)
    if args.change_every is not None:
        document['interval'] = dict(seconds=args.change_every)
    budget = {name: value for name, value in (('megabytes', args.paid_daily_mb), ('requests', args.paid_daily_requests))
              if value is not None}
    if budget:
        document['budget'] = budget
    rules = Policy.from_json(document)
    if 'paid' in tiers and not budget:
        raise UnblockError('rotation_budget')
    pools, exits = {}, {}
    for name, path in (('personal', args.own_exits), ('paid', args.paid_exits)):
        if (name in tiers) != (path is not None):
            raise UnblockError('rotation_exits')
        if path is not None:
            rows = _lines(path)
            pools[name] = FixedPool(args.data, rows)
            exits.update({_bare(row): row for row in rows})
    rotators = {}
    for line in _lines(args.mobile_links) if args.mobile_links else ():
        proxy, link, pause = (line.split() + ['60'])[:3] if len(line.split()) in (2, 3) else ('', '', '')
        if _bare(proxy) not in exits or not pause.isdecimal():
            raise UnblockError('rotation_file')
        rotators[_bare(proxy)] = rotator(exits[_bare(proxy)], link, interval=int(pause), allow_http=True)
    return Rotation(rules, pools=pools, rotators=rotators)


def _bare(proxy):
    from proxy_workbench.base import secrets as vaults
    try:
        return vaults.parse_endpoint((vaults.split_userinfo(proxy) or (None,))[0]).canonical
    except vaults.SecretError:
        raise UnblockError('rotation_exit') from None


def message(code, tr):
    return {
        'rotation_off': lambda: tr('Эти параметры работают только вместе с --auto-change.',
                                   'These options work only together with --auto-change.'),
        'rotation_budget': lambda: tr('Для платных прокси задайте дневной лимит: --paid-daily-mb или --paid-daily-requests.',
                                      'Paid proxies need a daily limit: --paid-daily-mb or --paid-daily-requests.'),
        'rotation_exits': lambda: tr('Для personal нужен --own-exits, для paid нужен --paid-exits, и наоборот.',
                                     'personal needs --own-exits, paid needs --paid-exits, and the other way round.'),
        'rotation_exit': lambda: tr('Неверный адрес прокси в файле.', 'A proxy address in the file is not valid.'),
        'rotation_file': lambda: tr('Не удалось прочитать файл с прокси или ссылками.',
                                    'The file with proxies or links could not be read.'),
        'rotation_loop': lambda: tr('Свой прокси указывает на порт самого шлюза.',
                                    'One of your proxies points to the port of the gateway itself.'),
        'rotation_link': lambda: tr('Неверная ссылка для смены адреса.', 'The link that changes the address is not valid.'),
    }.get(code, lambda: tr('Проверьте параметры смены выхода.', 'Check the options that change the exit.'))()
