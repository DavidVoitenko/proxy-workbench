"""The VPN of the container: a password proxy port, or a home-network gateway.

Everything comes from the environment, because the page of a home server has fields for it and no terminal:

* `PW_VPN_MODE` - empty/`proxy` (default: HTTP/SOCKS5 port 7890 with password) or `gateway` (home gateway & DNS :53);
* `PROXY_WORKBENCH_VPN_PASSWORD` - the password for devices in proxy mode;
* `PW_VPN_KEY` - keys or a subscription address of the person, one per line;
* `PW_VPN_STRANGERS=yes` - the consent to servers of strangers when there is no key.

In gateway mode (`PW_VPN_MODE=gateway`):

* `PW_VPN_WHEN_DOWN` - `closed` (default: fail closed) or `direct` (devices go directly when no server works);
* `PW_VPN_DEVICES` - optional private IP/CIDR list allowed to use the gateway (empty = whole private network);
* `PW_VPN_DIRECT_DEVICES` - optional private IP/CIDR list routed directly through the gateway;
* `PW_VPN_DIRECT_WHEN_DOWN` - optional private IP/CIDR list that goes directly only while no server works;
* `PW_VPN_KIDS` - optional private IP/CIDR list for which sites for adults are refused;
* `PW_VPN_BLOCK_ADS=yes` - refuse ads and trackers for all devices;
* `PW_VPN_UDP=yes` - prefer servers that pass UDP for games and voice, the quickest of them first;
* `PW_VPN_HIDE_ADDRESS=yes` - keep address hiding even for banks, payments, seller accounts and state services on strangers' servers;
* `PW_VPN_DNS` - optional DNS upstreams (plain or encrypted) for gateway mode;
* `PW_VPN_TEST_URL` - optional HTTP/HTTPS connectivity check URL;
* `PW_NET_ADDRESS`, `PW_NET_SUBNET`, `PW_NET_ROUTER` - home network address, subnet and router for the steps page.

`devices` as an argument tells which way each device went, `steps` what to enter on a device, see `home_devices`.

The core is downloaded once into the data folder and its checksum is compared before it runs.
"""
from __future__ import annotations

import ipaddress
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import struct
import sys
import tempfile
import threading
import time

from proxy_workbench.base import paths
from proxy_workbench.base.i18n import tr, utf8_output
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service.home import Home
from proxy_workbench.unblock.service.service import Service
from proxy_workbench.unblock.terminal import cli
from proxy_workbench.vpn import distribution, home_devices, home_page, sensitive
from proxy_workbench.vpn.exits import VpnError


PORT = 7890
#: The page about a device is on the gateway's own address, where a browser looks without being told a port.
PAGE_PORT = 80
_YES = ('yes', 'true', '1', 'да')
_EXAMPLE_NET = ('192.168.1.250', '192.168.1.0/24', '192.168.1.1')


#: The lists of devices, as the core knows them and as the person writes them.
_LISTS = dict(devices='PW_VPN_DEVICES', direct_devices='PW_VPN_DIRECT_DEVICES', direct_when_down='PW_VPN_DIRECT_WHEN_DOWN',
              kid_devices='PW_VPN_KIDS')


def _split_list(raw):
    return tuple(item for item in re.split(r'[\s,;]+', (raw or '').strip()) if item)


def _is_yes(env, name):
    return env.get(name, '').strip().lower() in _YES


def mode_of(env):
    """Return 'proxy' (default) or 'gateway', raising ValueError for unknown values."""
    mode = env.get('PW_VPN_MODE', '').strip().lower()
    if mode in ('', 'proxy'):
        return 'proxy'
    if mode == 'gateway':
        return 'gateway'
    raise ValueError(tr(
        'PW_VPN_MODE может быть proxy (по умолчанию) или gateway.',
        'PW_VPN_MODE must be proxy (default) or gateway.'))


def stranger_direct_domains():
    """Banks, payments, accounts of sellers and state services, from the one list in proxy_workbench.vpn.sensitive."""
    return sensitive.past_strangers()


def gateway_settings(env):
    """Validate and normalize all gateway-mode environment variables."""
    mode_of(env)
    driver = env.get('PW_NET_DRIVER', '').strip().lower()
    if driver not in ('', 'macvlan'):
        raise ValueError(tr(
            'Шлюз для дома работает только по кабелю (macvlan). Другой драйвер, включая ipvlan для Wi-Fi, не подходит.',
            'The home gateway works only over a cable (macvlan). Other drivers, including ipvlan for Wi-Fi, cannot work.'))
    when_down = env.get('PW_VPN_WHEN_DOWN', '').strip().lower()
    if when_down in ('', 'closed'):
        when_down = 'closed'
    elif when_down != 'direct':
        raise ValueError(tr(
            'PW_VPN_WHEN_DOWN может быть closed (по умолчанию) или direct.',
            'PW_VPN_WHEN_DOWN must be closed (default) or direct.'))
    lists = {}
    for name, variable in _LISTS.items():
        try:
            lists[name] = profile._private_cidrs(_split_list(env.get(variable, '')))
        except UnblockError:
            raise ValueError(tr(
                f'{variable} принимает только адреса или подсети домашней сети, не публичные адреса.',
                f'{variable} accepts only home network addresses or subnets, never public addresses.')) from None
    dns_list = _split_list(env.get('PW_VPN_DNS', ''))
    for item in dns_list:
        try:
            if profile.resolver(item, plain=True).scheme == 'system':       # It would be asked past the VPN.
                raise UnblockError('invalid_dns')
        except UnblockError:
            raise ValueError(tr(
                'PW_VPN_DNS содержит неверный адрес DNS-сервера.',
                'PW_VPN_DNS contains an invalid DNS server address.')) from None
    test_url = env.get('PW_VPN_TEST_URL', '').strip()
    if test_url and not profile._is_url(test_url):
        raise ValueError(tr(
            'PW_VPN_TEST_URL должен быть адресом http:// или https://.',
            'PW_VPN_TEST_URL must be an http:// or https:// URL.'))
    return dict(
        when_down=when_down,
        **lists,
        block_ads=_is_yes(env, 'PW_VPN_BLOCK_ADS'),
        udp=_is_yes(env, 'PW_VPN_UDP'),
        hide_address=_is_yes(env, 'PW_VPN_HIDE_ADDRESS'),
        dns=dns_list,
        test_url=test_url,
    )


def command(env, nodes):
    """The words of `unblock` for this container, or a refusal as ValueError with a sentence for its log."""
    password = env.get(cli.PASSWORD, '')
    if not (12 <= len(password) <= 255 and password.isascii() and password.isprintable() and ' ' not in password):
        raise ValueError(tr(
            f'Задайте пароль для своих устройств в переменной {cli.PASSWORD}: от 12 до 255 латинских букв, цифр и знаков без пробелов.',
            f'Set a password for your devices in the variable {cli.PASSWORD}: 12 to 255 Latin letters, digits and signs without '
            'spaces.'))
    words = ['up', '--install', '--no-system-proxy', '--kill-switch', '--listen', str(PORT)]
    if nodes:
        return words
    if env.get('PW_VPN_KEY', '').strip():       # Never strangers in the place of one's own servers without a word.
        raise ValueError(tr('PW_VPN_KEY не дал ни одного сервера: подписка или прокси не отвечают. Скоро будет новая попытка.',
                            'PW_VPN_KEY gave no server: the subscription or the proxies do not answer. There will be another '
                            'try soon.'))
    if _is_yes(env, 'PW_VPN_STRANGERS'):
        return [*words, '--auto', '--agree', '--hide-address']
    raise ValueError(tr(
        'Нет ключа. Вставьте свой ключ или адрес подписки в PW_VPN_KEY. Своего нет: PW_VPN_STRANGERS=yes, это согласие на '
        'серверы незнакомых людей, их владельцам видно, какие сайты вы открываете.',
        'No key. Put your key or subscription address into PW_VPN_KEY. If you have none: PW_VPN_STRANGERS=yes, that is a consent '
        'to servers of strangers, and their owners see which sites you open.'))


def _detect_linux_network():
    """Inspect active non-loopback private IPv4 interface inside a Linux container."""
    if sys.platform != 'linux':
        return None
    import fcntl
    try:
        route_rows = Path('/proc/net/route').read_text(encoding='ascii').splitlines()[1:]
    except OSError:
        route_rows = []
    default_if = None
    default_gw = None
    for row in route_rows:
        parts = row.split()
        if len(parts) >= 8 and parts[1] == '00000000' and parts[7] == '00000000' and parts[0] != profile.DEVICE:
            default_if = parts[0]
            try:
                default_gw = str(ipaddress.IPv4Address(struct.pack('<L', int(parts[2], 16))))
            except (ValueError, struct.error):
                default_gw = None
            break
    candidates = []
    try:
        ifaces = [name for _, name in socket.if_nameindex() if name not in ('lo', profile.DEVICE)]
    except OSError:
        return None
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for name in ifaces:
            try:
                packed = struct.pack('256s', name.encode()[:15])
                addr = socket.inet_ntoa(fcntl.ioctl(sock, 0x8915, packed)[20:24])  # SIOCGIFADDR
                mask = socket.inet_ntoa(fcntl.ioctl(sock, 0x891b, packed)[20:24])  # SIOCGIFNETMASK
                net = ipaddress.IPv4Network(f'{addr}/{mask}', strict=False)
                if any(net.subnet_of(allowed) for allowed in profile._PRIVATE_UNICAST_NETS if allowed.version == 4):
                    candidates.append((name == default_if, addr, str(net), default_gw if name == default_if else None))
            except (OSError, ValueError):
                continue
    if not candidates:
        return None
    candidates.sort(key=lambda item: not item[0])
    _, addr, subnet, gw = candidates[0]
    net = ipaddress.IPv4Network(subnet, strict=False)
    router = gw or str(next(net.hosts(), addr))
    return addr, subnet, router


def _suggest_device_ip(net, reserved):
    for candidate in (100, 150, 200, 50, 10, 2):
        with_offset = net.network_address + candidate
        if with_offset in net and with_offset not in reserved and with_offset not in (net.network_address, net.broadcast_address):
            return str(with_offset)
    for host in net.hosts():
        if host not in reserved:
            return str(host)
    return str(net.network_address)


def network_info(env=None):
    """Real address, subnet, mask, prefix, router and suggested free device IP."""
    env = os.environ if env is None else env
    address = env.get('PW_NET_ADDRESS', '').strip()
    subnet = env.get('PW_NET_SUBNET', '').strip()
    router = env.get('PW_NET_ROUTER', '').strip()
    if not (address and subnet):
        detected = _detect_linux_network()
        if detected:
            address = address or detected[0]
            subnet = subnet or detected[1]
            router = router or detected[2]
    address = address or _EXAMPLE_NET[0]
    subnet = subnet or _EXAMPLE_NET[1]
    router = router or _EXAMPLE_NET[2]
    try:
        net = ipaddress.IPv4Network(subnet, strict=False)
        gw_ip = ipaddress.IPv4Address(address)
        rt_ip = ipaddress.IPv4Address(router)
        reserved = {gw_ip, rt_ip}
        device_ip = _suggest_device_ip(net, reserved)
        return dict(
            address=str(gw_ip),
            subnet=str(net),
            mask=str(net.netmask),
            prefix=net.prefixlen,
            router=str(rt_ip),
            device_ip=device_ip,
        )
    except ValueError:
        net = ipaddress.IPv4Network(_EXAMPLE_NET[1], strict=False)
        return dict(
            address=address,
            subnet=subnet,
            mask=str(net.netmask),
            prefix=net.prefixlen,
            router=router,
            device_ip='192.168.1.100',
        )


def steps_text(env=None):
    """Short plain-language device setup steps with real container network numbers."""
    env = os.environ if env is None else env
    info = network_info(env)
    gw = info['address']
    mask = info['mask']
    prefix = info['prefix']
    dev = info['device_ip']
    return tr(
        '\n'.join((
            'VPN на весь дом: приставка, телевизор, iPhone',
            '',
            'Впишите эти значения в настройки сети устройства (вручную / Static / Manual):',
            f'  IP-адрес устройства: тот же, что сейчас, он есть в сведениях о сети, или другой, которого нет у устройств в списке роутера, например {dev}',
            f'  Маска подсети:       {mask} (или длина префикса: {prefix})',
            f'  Шлюз (роутер):       {gw}',
            f'  DNS:                 {gw}',
            '',
            '1. PlayStation 5: Настройки → Сеть → Настройки → Установить соединение с Интернетом →',
            '   выделите вашу сеть → кнопка Options → Расширенные настройки → IP вручную, DNS вручную.',
            '2. PlayStation 4: Настройки → Сеть → Установить соединение с Интернетом →',
            '   Использовать Wi-Fi или Использовать кабель LAN → Специальный → IP вручную, DNS вручную.',
            '3. Xbox (Series X|S, One): Настройки → Общие → Параметры сети → Доп. параметры →',
            '   Параметры IP (Вручную) и Параметры DNS (Вручную).',
            '4. Nintendo Switch: Системные настройки → Интернет → Интернет-настройки → ваша сеть →',
            '   Изменить настройки → IP-адрес (Вручную) и DNS (Вручную).',
            '5. Apple TV: Настройки → Сеть → ваша сеть → Настроить IP (Вручную) и DNS (Вручную).',
            '6. iPhone: Настройки → Wi-Fi → (i) у вашей сети → Настройка IP (Вручную) →',
            '   Сохранить → Настройка DNS (Вручную) → удалите старые, добавьте ' + gw + '.',
            '7. Android: Настройки → Wi-Fi → ваша сеть → Изменить → Дополнительно →',
            '   IP: Статический (длина префикса ' + str(prefix) + '), шлюз ' + gw + ', DNS ' + gw + '.',
            '8. Windows: Параметры → Сеть и Интернет → Wi-Fi/Ethernet → ваша сеть →',
            '   Назначение IP (Вручную, IPv4) и Назначение DNS-сервера (Вручную).',
            '',
            f'Проверить: откройте в браузере устройства http://{gw}, страница скажет, идёт ли оно через VPN. Для приставки есть команда devices.',
            'Если роутер раздаёт IPv6, отключите IPv6 в роутере или на устройстве (в Windows в свойствах адаптера), иначе часть трафика пойдёт мимо VPN.',
            'Чтобы вернуть обычный интернет: переключите IP и DNS обратно на «Автоматически».',
            'Контейнер должен работать всё время, пока устройство подключено через него.',
            'Если используете бесплатные серверы незнакомых людей, им видно, какие сайты открывает дом.',
        )),
        '\n'.join((
            'VPN for the whole home: console, TV, iPhone',
            '',
            'Enter these numbers in the network settings of the device (Manual / Static):',
            f'  Device IP address: the same as now, the network details show it, or another one not taken in your router device list, for example {dev}',
            f'  Subnet mask:       {mask} (or prefix length: {prefix})',
            f'  Gateway (router):  {gw}',
            f'  DNS:               {gw}',
            '',
            '1. PlayStation 5: Settings → Network → Settings → Set Up Internet Connection →',
            '   highlight your network → Options button → Advanced Settings → Manual IP and Manual DNS.',
            '2. PlayStation 4: Settings → Network → Set Up Internet Connection →',
            '   Use Wi-Fi or Use a LAN Cable → Custom → Manual IP and Manual DNS.',
            '3. Xbox (Series X|S, One): Settings → General → Network settings → Advanced settings →',
            '   IP settings (Manual) and DNS settings (Manual).',
            '4. Nintendo Switch: System Settings → Internet → Internet Settings → your network →',
            '   Change Settings → IP Address (Manual) and DNS (Manual).',
            '5. Apple TV: Settings → Network → your network → Configure IP (Manual) and DNS (Manual).',
            '6. iPhone: Settings → Wi-Fi → (i) beside your network → Configure IP (Manual) →',
            '   Save → Configure DNS (Manual) → remove old ones, add ' + gw + '.',
            '7. Android: Settings → Wi-Fi → your network → Modify → Advanced →',
            '   IP settings: Static (prefix length ' + str(prefix) + '), gateway ' + gw + ', DNS ' + gw + '.',
            '8. Windows: Settings → Network & internet → Wi-Fi/Ethernet → your network →',
            '   IP assignment (Manual, IPv4) and DNS server assignment (Manual).',
            '',
            f'To check: open http://{gw} in the browser of the device, the page says whether it goes through the VPN. For a console there is the command devices.',
            'If your router gives out IPv6, turn IPv6 off in the router or on the device (Windows: adapter properties), or some traffic will go past the VPN.',
            'To go back to normal internet: switch IP and DNS back to Automatic.',
            'The container must stay running while devices use it.',
            'If you use free servers of strangers, they see which sites your home opens.',
        )),
    )


def _writable(data):
    """A folder of the home server in the place of the volume often belongs to somebody else."""
    try:
        Path(data).mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=data):
            pass
    except OSError as exc:
        user = os.geteuid() if hasattr(os, 'geteuid') else ''
        raise ValueError(tr(
            f'Контейнер не может писать в папку данных {data} ({exc.strerror}). Сделайте её владельцем пользователя {user} или '
            'верните том из файла compose.',
            f'The container cannot write to its data folder {data} ({exc.strerror}). Give that folder to the user {user}, or go '
            'back to the volume of the compose file.')) from None


def _prepare(data, env):
    """Save the keys of the environment. Returns how many own keys there are."""
    _writable(data)
    service = Service(data)
    try:
        if text := env.get('PW_VPN_KEY', '').strip():
            reply = service.act(dict(action='add', text=text))
            if not reply['ok'] and reply['code'].startswith(('store_', 'storage_', 'vault_', 'disk_', 'already_')):
                raise ValueError(tr('Не удалось сохранить PW_VPN_KEY: ', 'PW_VPN_KEY could not be saved: ') + reply['code'])
            if not reply['ok']:
                raise ValueError(tr('PW_VPN_KEY не похож на ключ или адрес подписки: ',
                                    'PW_VPN_KEY does not look like a key or a subscription address: ') + reply['code'])
            for ident in reply['subscriptions']:
                started = service.act(dict(action='refresh', id=ident))
                if started['ok']:
                    service.jobs.wait(service.jobs.get(started['job']), 60)
            if reply['detecting']:
                service.jobs.wait(service.jobs.get(reply['detecting']), 60)
        state = service.act(dict(action='state'))
        if not state['ok']:
            raise ValueError(state['code'])
        return sum(row['source'] == 'personal' and row['enabled'] for row in state['nodes'])
    finally:
        service.close()


def _log(text):
    print(text, flush=True)


def _country_label(state):
    current = (state.get('session') or {}).get('current') or {}
    ident = current.get('id')
    if not ident:
        return ''
    for row in state.get('nodes') or ():
        if row.get('id') == ident:
            country = (row.get('country') or '').strip()
            return country
    return ''


def _gateway_wall(when_down, allowed_sources):
    from proxy_workbench.unblock.connection import elevated_linux
    wall = elevated_linux.GatewayFilter()
    try:
        wall.load(allowed_sources, pages=allowed_sources, notes=True)
        return wall
    except OSError as exc:
        if when_down == 'closed':
            raise ValueError(tr(
                f'Не удалось включить защиту от утечки трафика (nf_tables, {exc.errno}). Проверьте NET_ADMIN.',
                f'Could not enable leak protection (nf_tables, {exc.errno}). Check NET_ADMIN.')) from None
        return None


_DOWN_PHASES = ('blocked', 'reconnecting', 'stopped')


def _options_of(env):
    """The lists of devices as options of the profile. Raises UnblockError."""
    found = {name: profile._private_cidrs(_split_list(env.get(variable, ''))) for name, variable in _LISTS.items()}
    return profile.Options(tun=True, gateway=True, fail_open=_when_down(env) == 'direct', gateway_devices=found.pop('devices'),
                           **found)


def _when_down(env):
    return 'direct' if env.get('PW_VPN_WHEN_DOWN', '').strip().lower() == 'direct' else 'closed'


def _wall_args(env):
    """Best-effort (when_down, allowed_sources) for loading the wall before settings or network steps."""
    try:
        return _when_down(env), profile.gateway_allowed_sources(_options_of(env))
    except UnblockError:
        return _when_down(env), ()


def _tell_lists(settings, few):
    """What the lists mean together, so that nobody finds it out only when the VPN drops."""
    if unknown := ', '.join(dict.fromkeys(item for name in _LISTS for item in settings[name] if ':' in item)):
        _log(tr(f'Шлюз работает только с IPv4 и не узнает эти адреса из списков устройств: {unknown}. Впишите IPv4-адреса устройств.',
                f'The gateway works only with IPv4 and does not know these addresses from the lists of devices: {unknown}. Write the '
                'IPv4 addresses of the devices.'))
    wanted = settings['direct_when_down']
    if settings['when_down'] == 'direct':
        if wanted:
            _log(tr('PW_VPN_WHEN_DOWN=direct уже пускает напрямую всех, PW_VPN_DIRECT_WHEN_DOWN ничего не добавляет.',
                    'PW_VPN_WHEN_DOWN=direct lets everybody go directly already, PW_VPN_DIRECT_WHEN_DOWN adds nothing.'))
    elif wanted != profile.without(wanted, settings['devices']):
        _log(tr('Устройство стоит и в PW_VPN_DEVICES, и в PW_VPN_DIRECT_WHEN_DOWN. Оно останется закрытым, пока сервера нет. '
                'Чтобы пускать его напрямую, уберите его из PW_VPN_DEVICES.',
                'A device is in PW_VPN_DEVICES and in PW_VPN_DIRECT_WHEN_DOWN. It stays closed while no server works. '
                'To let it go directly, take it out of PW_VPN_DEVICES.'))
    if few:
        _log(tr('Пока нет рабочего сервера, эти устройства идут напрямую, без VPN: ',
                'While no server works these devices go directly, without the VPN: ') + ', '.join(few))
    if settings['kid_devices']:
        _log(tr('Детский режим для устройств: ', 'Kids mode for the devices: ') + ', '.join(settings['kid_devices']) + tr(
            '. Пока списка сайтов нет, они закрыты.', '. They are closed until the list of sites is here.'))


def _run_gateway(data, env, *, service_factory=Service, wall_factory=None, stop_event=None, poll_interval=0.5,
                 retry_pauses=(5, 10, 20, 40, 60), page_port=None):
    """Run the container in home-gateway mode with fail-closed nf_tables guard and human logs."""
    # Load the wall before anything else so the container never forwards traffic before or during startup.
    wall_when_down, allowed_sources = _wall_args(env)
    wall = (wall_factory(wall_when_down, allowed_sources) if wall_factory is not None
            else _gateway_wall(wall_when_down, allowed_sources))
    settings = gateway_settings(env)
    few = profile.past_a_closed_gateway(_options_of(env))
    gate = home_devices.Gate(wall, allowed_sources, few) if wall is not None else None
    if gate is not None and few:
        gate.begin()                            # No server works yet, and these few may go directly from the start.
    _log(steps_text(env))
    _tell_lists(settings, few)
    _log(tr(
        'Запуск VPN для устройств дома. Компьютер с контейнером должен быть подключён к роутеру по кабелю (macvlan).',
        'Starting the VPN for the devices of the home. The computer running this container needs a cable to the router (macvlan).'))
    own_nodes = _prepare(data, env)
    if not own_nodes:
        if env.get('PW_VPN_KEY', '').strip():
            raise ValueError(tr(
                'PW_VPN_KEY не дал ни одного сервера: подписка или прокси не отвечают. Скоро будет новая попытка.',
                'PW_VPN_KEY gave no server: the subscription or the proxies do not answer. There will be another try soon.'))
        if not _is_yes(env, 'PW_VPN_STRANGERS'):
            raise ValueError(tr(
                'Нет ключа. Вставьте свой ключ или адрес подписки в PW_VPN_KEY. Своего нет: PW_VPN_STRANGERS=yes, это '
                'согласие на серверы незнакомых людей, их владельцам видно, какие сайты вы открываете.',
                'No key. Put your key or subscription address into PW_VPN_KEY. If you have none: PW_VPN_STRANGERS=yes, '
                'that is a consent to servers of strangers, and their owners see which sites you open.'))

    when_down = settings['when_down']

    extra = dict(
        tun=True,
        gateway=True,
        platform='linux',
        gateway_devices=settings['devices'],
        direct_devices=settings['direct_devices'],
        fail_open=(when_down == 'direct'),
    )
    if few:
        extra['direct_when_down'] = profile.without(settings['direct_when_down'], settings['devices'])
    if settings['kid_devices']:
        extra['kid_devices'] = settings['kid_devices']
    if settings['dns']:
        extra['gateway_dns'] = settings['dns']
    if settings['test_url']:
        extra['test_url'] = settings['test_url']

    stopped = stop_event or threading.Event()
    previous_handlers = {}
    if threading.current_thread() is threading.main_thread() and stop_event is None:
        def _handle(_signum, _frame):
            stopped.set()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                previous_handlers[sig] = signal.signal(sig, _handle)
            except (ValueError, OSError):
                pass

    service, page = service_factory(data, extra=extra, control=True), None
    try:
        service.home = Home(service, Path(data) / 'unblock', gate=gate, kids=settings['kid_devices'],
                            ads=settings['block_ads'])
        if page_port is not None:
            page = home_page.serve(service.home.view, dict(settings, banks=not own_nodes and not settings['hide_address']),
                                   allowed_sources, network_info(env)['address'], page_port)
            if page is None:
                _log(tr(f'Порт {page_port} занят, поэтому страницы о VPN для устройств не будет.',
                        f'Port {page_port} is taken, so there is no page about the VPN for the devices.'))
        state = service.act(dict(action='state'))
        if not state['ok']:
            raise ValueError(state.get('code', 'start_failed'))
        if not (state.get('core') or {}).get('installed'):
            _log(tr('Скачивание компонента Mihomo...', 'Downloading the Mihomo component...'))
            install = service.act(dict(action='core.install', confirm=True))
            if not install['ok']:
                raise ValueError(install.get('code', 'core_missing'))
            if 'job' in install:
                job, deadline = service.jobs.get(install['job']), time.monotonic() + 300
                while not service.jobs.wait(job, poll_interval) and time.monotonic() < deadline:
                    if stopped.is_set():        # Docker kills the container if this takes longer than its patience.
                        return 0
                if job.state != 'done':
                    raise ValueError(job.code or 'core_missing')

        hide = settings['hide_address']
        if own_nodes:
            mode, direct_domains = 'all', []
        elif hide:
            mode, direct_domains = 'all', []
        else:
            mode, direct_domains = 'except', list(stranger_direct_domains())

        service.act(dict(action='save_options', mode=mode, direct_domains=direct_domains))

        def _start_connection():
            if own_nodes:
                return service.act(dict(
                    action='start',
                    remember=False,
                    device=True,
                    kill_switch=(when_down == 'closed'),
                    system_proxy=False,
                    mode=mode,
                    direct_domains=direct_domains,
                    hide_address=hide,
                ))
            return service.act(dict(
                action='auto.start',
                remember=False,
                allow_public=True,
                device=True,
                kill_switch=(when_down == 'closed'),
                system_proxy=False,
                hide_address=hide,
            ))

        started = _start_connection()
        if not started['ok']:
            raise ValueError(started.get('code', 'start_failed'))

        connected_once = False
        last_phase = None
        last_id = None
        games = home_devices.Games(service, _log) if settings['udp'] else None
        lists = home_devices.Lists(service, _log, settings)
        retry_step = 0
        retry_at = None

        while not stopped.is_set():
            state = service.act(dict(action='state'))
            if state.get('ok'):
                session = state.get('session') or {}
                phase = session.get('phase')
                current = session.get('current') or {}
                current_id = current.get('id')
                country = _country_label(state)
                if phase == 'connected' and current_id:
                    retry_step = 0
                    retry_at = None
                    if not connected_once:
                        connected_once = True
                        _log(tr(f'Подключено: {country}', f'Connected to {country}') if country
                             else tr('Подключено.', 'Connected.'))
                    elif current_id != last_id and not (games is not None and games.trying):
                        _log(tr(f'Сервер сменился: {country}', f'Server changed: {country}') if country
                             else tr('Сервер сменился.', 'Server changed.'))
                    if games is None or not games.trying:       # They come and go while the quickest one is looked for.
                        last_id = current_id
                    lists.tick()
                    if games is not None:
                        games.tick(current_id, state.get('truth') or {})
                elif phase in _DOWN_PHASES and last_phase not in _DOWN_PHASES:
                    if when_down == 'closed':
                        _log(tr(
                            'Нет рабочего сервера. Трафик устройств закрыт.',
                            'No working server. Device traffic is blocked.') + (tr(
                                ' Напрямую идут только: ', ' Only these go directly: ') + ', '.join(few) if few else tr(
                                ' Устройства из PW_VPN_DIRECT_DEVICES идут мимо VPN, но имён сайтов пока не узнают.',
                                ' The devices of PW_VPN_DIRECT_DEVICES go past the VPN, but get no names of sites for now.')
                                if settings['direct_devices'] else ''))
                    else:
                        _log(tr(
                            'Нет рабочего сервера. Устройства выходят напрямую.',
                            'No working server. Devices are going directly.'))
                if phase == 'stopped' and not (state.get('auto') or {}).get('running'):
                    now = time.monotonic()
                    if retry_at is None:
                        pause = retry_pauses[min(retry_step, len(retry_pauses) - 1)]
                        retry_at = now + pause
                    elif now >= retry_at:
                        retry_step += 1
                        pause = retry_pauses[min(retry_step, len(retry_pauses) - 1)]
                        retry_at = now + pause
                        _start_connection()
                elif phase != 'stopped':
                    retry_at = None
                last_phase = phase
            stopped.wait(poll_interval)
        return 0
    finally:
        if page is not None:
            page.close()
        try:
            service.act(dict(action='stop'))
        finally:
            service.close()
            # Keep the wall loaded until the process ends and the network namespace disappears.
            _ = wall
            for sig, handler in previous_handlers.items():
                try:
                    signal.signal(sig, handler)
                except (ValueError, OSError):
                    pass


#: Copies of the core that can lie in the temporary folder at one time: the one of the connection, the one of a search
#: for the next server, and one that waits ready.
CORE_COPIES = 3


def core_room():
    """How many bytes the copies of the core need. The core grows with its versions, and a compose file stays as it is."""
    try:
        return CORE_COPIES * max(pin.size for pin in distribution._pins(distribution._target()).values())
    except VpnError:                                    # The start says what is wrong.
        return 0


def _free(place):
    return place.f_bavail * place.f_frsize


def working_folder(data):
    """The core starts from a copy in /tmp. Docker lets no program start there unless the compose file says `exec`,
    and the size in that file can be too small for the core of a newer image. Then the volume is used."""
    folder = Path(data) / 'run'
    try:
        shutil.rmtree(folder, ignore_errors=True)       # What a container that was killed has left.
        statvfs = getattr(os, 'statvfs', None)
        if statvfs is None:
            return
        usual = statvfs(tempfile.gettempdir())
        if (usual.f_flag & getattr(os, 'ST_NOEXEC', 8)
                or _free(usual) < core_room() and _free(statvfs(data)) > _free(usual)):
            folder.mkdir(mode=0o700, parents=True)
            tempfile.tempdir = os.environ['TMPDIR'] = str(folder)
    except OSError:                                     # Then the start says what is wrong.
        pass


def _print_devices(data, env):
    try:
        if mode_of(env) != 'gateway':
            raise ValueError(tr('Список устройств есть только у шлюза для дома (compose.gateway.yml).',
                                'Only the gateway for the home has a list of devices (compose.gateway.yml).'))
        settings, view = gateway_settings(env), home_devices.ask(data)
        if view is None:
            raise ValueError(tr('Программа в контейнере ещё не отвечает. Повторите через минуту.',
                                'The program in the container does not answer yet. Try again in a minute.'))
    except ValueError as exc:
        print(exc, file=sys.stderr, flush=True)
        return 1
    print(home_devices.devices_text(view, settings, network_info(env)['address']), flush=True)
    return 0


def main(env=None, argv=None):
    utf8_output()
    env = os.environ if env is None else env
    args = sys.argv[1:] if argv is None else list(argv)
    if args == ['steps']:
        print(steps_text(env), flush=True)
        if env.get('PW_VPN_MODE', '').strip().lower() == 'gateway' and (
                now := home_devices.now_text(home_devices.ask(paths.default_data()))):
            print('\n' + now, flush=True)
        return 0
    data = paths.default_data()
    if args == ['devices']:
        return _print_devices(data, env)
    # A typo beside a container that runs must not start a second VPN in its folder. `--help` is the command of the image,
    # and some pages of home servers pass it on together with another entrypoint.
    if args and args != ['--help']:
        print(tr('Есть только две команды: steps и devices.', 'There are only two commands: steps and devices.'),
              file=sys.stderr, flush=True)
        return 2
    if sys.platform == 'linux':
        working_folder(data)
    try:
        if mode_of(env) == 'gateway':
            return _run_gateway(data, env, page_port=PAGE_PORT)
        command(env, True)                      # The password first: nothing else is of use without it.
        words = command(env, _prepare(data, env))
    except ValueError as exc:
        print(exc, file=sys.stderr, flush=True)
        return 1
    return cli.main(['--data', str(data), *words])


if __name__ == '__main__':
    raise SystemExit(main())
