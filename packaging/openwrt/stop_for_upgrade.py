"""Stop the packaged OpenWrt API before replacing its Python modules."""

import json
from pathlib import Path
import subprocess
import time


SERVICE = '/etc/init.d/proxy-workbench'


def instances():
    result = subprocess.check_output(
        ['ubus', 'call', 'service', 'list', '{"name":"proxy-workbench"}'], timeout=5)
    return json.loads(result).get('proxy-workbench', {}).get('instances', {})


def main():
    current = instances()
    if not current:
        return
    pids = []
    for instance in current.values():
        pid = instance.get('pid')
        if type(pid) is not int or pid <= 1:
            raise SystemExit('Cannot verify Proxy Workbench service PID. Check procd before upgrading.')
        pids.append(pid)
    subprocess.run([SERVICE, 'stop'], check=True, timeout=5)
    # procd acknowledges the request before the job runner and database
    # have closed. The instance can disappear from ubus before the PID exits.
    deadline = time.monotonic() + 30
    while any(Path('/proc', str(pid)).exists() for pid in pids):
        if time.monotonic() >= deadline:
            raise SystemExit('Timed out waiting for Proxy Workbench to stop.')
        time.sleep(0.1)
    if instances():
        raise SystemExit('Proxy Workbench restarted during shutdown.')
    print('Proxy Workbench stopped. Start it manually after verifying the upgrade.')


if __name__ == '__main__':
    main()
