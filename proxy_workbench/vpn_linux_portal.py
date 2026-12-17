"""Read-only NetworkManager checks compiled into the opt-in Linux host supervisor."""

# The generated service runs with -I -S, without Workbench or Python D-Bus
# bindings. Keep the cached state checks aligned with trusted_networks_linux.
PROGRAM = r'''
NM = 'org.freedesktop.NetworkManager'
ROOT = '/org/freedesktop/NetworkManager'
BUS = 'org.freedesktop.DBus'


def managed_network(wan):
    deadline = awake() + 2

    def read(signature, *args):
        remaining = deadline - awake()
        if remaining <= 0:
            raise ValueError
        raw = query('/usr/bin/busctl', '--system', '--no-pager', '--json=short',
                    '--auto-start=no', '--allow-interactive-authorization=no', '--timeout=1s',
                    *args, timeout=remaining)
        reply = json.loads(raw)
        if type(reply) is not dict or reply.get('type') != signature:
            raise ValueError
        data = reply.get('data')
        if type(data) is list and (signature != 'ao' or len(data) == 1 and type(data[0]) is list):
            data, = data
        if type(data) is not {'s': str, 'o': str, 'u': int, 'b': bool, 'ao': list}[signature]:
            raise ValueError
        return data

    def manager():
        return read('s', 'call', BUS, '/org/freedesktop/DBus', BUS, 'GetNameOwner', 's', NM)

    def get(path, interface, name, signature):
        return read(signature, 'get-property', owner, path, interface, name)

    try:
        owner = manager()
        if not re.fullmatch(r':[0-9]+\.[0-9]+', owner):
            return None
        primary = get(ROOT, NM, 'PrimaryConnection', 'o')
        active = NM + '.Connection.Active'
        device = NM + '.Device'
        if (not re.fullmatch(ROOT + '/ActiveConnection/[0-9]+', primary)
                or not get(ROOT, NM, 'ConnectivityCheckEnabled', 'b')
                or get(ROOT, NM, 'Connectivity', 'u') != 4
                or get(primary, active, 'State', 'u') != 2
                or get(primary, active, 'Type', 's') not in ('802-11-wireless', '802-3-ethernet')
                or not get(primary, active, 'Default', 'b')):
            return None
        path, = get(primary, active, 'Devices', 'ao')
        # A global FULL result can hide a portal on one address family.
        if (type(path) is not str or not re.fullmatch(ROOT + '/Devices/[0-9]+', path)
                or get(path, device, 'Interface', 's') != wan[0]
                or get(path, device, 'State', 'u') != 100
                or get(path, device, 'ActiveConnection', 'o') != primary
                or get(path, device, 'Ip4Connectivity', 'u') != 4
                or (get(primary, active, 'Default6', 'b') and get(path, device, 'Ip6Connectivity', 'u') != 4)
                or get(ROOT, NM, 'PrimaryConnection', 'o') != primary or manager() != owner
                or uplink() != wan):
            return None
        return wan, owner, primary, path
    except (OSError, ValueError, RecursionError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None
'''
