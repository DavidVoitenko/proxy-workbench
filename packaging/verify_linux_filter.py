"""Test the whole-computer firewall in a fresh loopback-only CI network namespace."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import time


def read(*command):
    return subprocess.check_output(command, timeout=5, text=True).strip()


def main():
    if (sys.platform != 'linux' or not Path('/.dockerenv').exists()
            or {name for _, name in socket.if_nameindex()} != {'lo'}
            or os.environ.get('PWB_FILTER_CHECK') != '1'):
        raise SystemExit('Requires the disposable offline firewall test container.')
    wheel, = Path('/wheels').glob('proxy_workbench-*.whl')
    sys.path.insert(0, str(wheel))
    from proxy_workbench.unblock.connection import elevated_linux as linux

    if sys.argv[1:] == ['child']:
        owner = linux.Filter()
        owner.load(linux.filters((), False))
        if linux._TABLE not in read('nft', 'list', 'tables'):
            raise RuntimeError('No owned filter before the forced exit')
        os._exit(47)

    if read('nft', 'list', 'tables'):
        raise SystemExit('Expected an empty network namespace.')
    read('iptables-nft', '-N', 'TEST-PRESERVE')
    read('iptables-nft', '-A', 'TEST-PRESERVE', '-j', 'RETURN')

    def snapshot():
        return (read('ip', '-4', 'rule'), read('ip', '-6', 'rule'), read('nft', 'list', 'tables'),
                read('iptables-nft', '-S', 'TEST-PRESERVE'))

    before = snapshot()
    wall = linux.Wall()
    if any(row[1] in wall._OWN for family in wall._families() for row in wall._list(family)):
        raise SystemExit('Unexpected policy routing rules in the fixture.')
    try:
        wall.build((), False, None)
        current = snapshot()
        if (linux._TABLE not in current[2] or current[3] != before[3] or current[0] == before[0]
                or 'drop' not in read('nft', 'list', 'table', 'inet', wall._filter._name)):
            raise RuntimeError('The filter and policy rules did not coexist with iptables-nft')
    finally:
        wall.clear()
    if snapshot() != before:
        raise RuntimeError('Firewall or policy rules differed after disabling protection')
    child = subprocess.run([sys.executable, '-I', __file__, 'child'], timeout=20)
    if child.returncode != 47:
        raise RuntimeError('The test owner failed before the forced exit')
    deadline = time.monotonic() + 10
    while linux._TABLE in read('nft', 'list', 'tables'):
        if time.monotonic() >= deadline:
            raise RuntimeError('The kernel did not retire the dead owner’s table')
        time.sleep(.1)
    if snapshot() != before:
        raise RuntimeError('Another firewall changed after the forced exit')
    print('nftables, iptables-nft, policy rule restore and kernel cleanup verified')


if __name__ == '__main__':
    main()
