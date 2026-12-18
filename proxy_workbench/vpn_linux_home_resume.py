"""Additional checks compiled only into the dedicated gateway recovery plan."""
from __future__ import annotations


def lock_start_stop(program):
    # Serialize both user actions and recovery on the same root-owned inode.
    return b"""import fcntl
lock = open('/etc/proxy-workbench/core.sha256', 'rb')
fcntl.flock(lock, fcntl.LOCK_EX)
""" + program


def render(home):
    link, gateway, peers = home
    clients = tuple(ip for ip, _ in peers)
    return f'LAN = {link!r}\nADDRESS = {gateway!r}\nCLIENTS = {clients!r}\n' + _PROGRAM


_PROGRAM = r'''
import fcntl

HOME = 'proxy-workbench-home.service'
SYS = Path('/proc/sys/net/ipv4')
LAN_FLAG = SYS / 'conf' / LAN / 'forwarding'
TUN_FLAG = SYS / 'conf/pwbtun0/forwarding'


def route(family, ip):
    row, = json.loads(query('/usr/sbin/ip', '-j', family, 'route', 'get', ip))
    if (row.get('dst') != ip or row.get('type', 'unicast') != 'unicast' or row.get('flags')):
        raise ValueError
    return row


def tun_routes():
    try:
        return all(route(family, address).get('dev') == 'pwbtun0'
                   for family, address in (('-4', '192.0.2.1'), ('-6', '2001:db8::1')))
    except (ValueError, subprocess.CalledProcessError):
        return False


def home_network(wan):
    if not wan or wan[0] == LAN:
        raise ValueError
    lan, = json.loads(query('/usr/sbin/ip', '-j', 'addr', 'show', 'dev', LAN))
    local, = [a for a in lan['addr_info'] if a['family'] == 'inet']
    if (lan['ifname'] != LAN or 'UP' not in lan['flags'] or 'LOOPBACK' in lan['flags']
            or lan.get('link_type') != 'ether' or (NET / LAN / 'tun_flags').exists()
            or local['local'] + '/' + str(local['prefixlen']) != ADDRESS
            or (SYS / 'ip_forward').read_text().strip() != '0'):
        raise ValueError
    physical, = json.loads(query('/usr/sbin/ip', '-j', 'addr', 'show', 'dev', wan[0]))
    source, = [a for a in physical['addr_info'] if a['family'] == 'inet']
    address = ipaddress.IPv4Interface(source['local'] + '/' + str(source['prefixlen']))
    if (physical['ifname'] != wan[0] or physical['ifindex'] != wan[1]
            or 'UP' not in physical['flags'] or physical.get('link_type') != 'ether'
            or source['local'] not in wan[3]
            or not wan[2] or ipaddress.IPv4Address(wan[2]) not in address.network
            or address.network.overlaps(ipaddress.IPv4Interface(ADDRESS).network)):
        raise ValueError
    return wan, physical['address'], address, lan['ifindex'], lan['address']


def set_flag(path, value):
    path.write_text(value)
    if path.read_text().strip() != value:
        raise ValueError


def close_gate():
    set_flag(LAN_FLAG, '0')
    if TUN_FLAG.exists():
        set_flag(TUN_FLAG, '0')


def pause_home(child):
    with (BASE / 'core.sha256').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        token = invocation(HOME)
        if token:
            if LAN_FLAG.read_text().strip() != '1':
                raise ValueError
            close_gate()
        elif LAN_FLAG.read_text().strip() != '0':
            raise ValueError
        stop(child)
        # A stopped home unit has no grant. Keep that distinct from an
        # outage that has not yet been fenced.
        return token or False


def restore_home(session, sharing, network, child, woke_up):
    with (BASE / 'core.sha256').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if any(path.read_text().strip() != '0' for path in (LAN_FLAG, TUN_FLAG)):
            raise ValueError
        token = invocation(HOME)
        if not token:
            return child.poll() is None and not woke_up()
        if token != sharing:
            raise ValueError
        for client in CLIENTS:
            row = route('-4', client)
            if row.get('dev') != LAN or 'gateway' in row:
                raise ValueError
        check(session)
        if (not tun_routes() or home_network(uplink()) != network
                or invocation(HOME) != token or child.poll() is not None):
            raise ValueError
        if woke_up():
            return False
        try:
            for flag in (TUN_FLAG, LAN_FLAG):
                set_flag(flag, '1')
                if invocation(HOME) != token or child.poll() is not None:
                    raise ValueError
                if woke_up():
                    close_gate()
                    return False
        except BaseException:
            close_gate()
            raise
        print('Home forwarding recovered', flush=True)
        return True
'''
