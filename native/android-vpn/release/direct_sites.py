# SPDX-License-Identifier: GPL-3.0-only
"""The sites for the phone that never go through a server of a stranger: banks, payments, state services, accounts of sellers.

    python3 -I -B release/direct_sites.py <target>

The list itself is the one of the computer, in proxy_workbench/vpn/sensitive.py. Nobody writes a second one here.
"""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from proxy_workbench.vpn import sensitive  # noqa: E402


def text():
    return json.dumps(dict(schema=1, sites=list(sensitive.past_strangers())), ensure_ascii=True, separators=(',', ':')) + '\n'


if __name__ == '__main__':
    Path(sys.argv[1]).write_text(text(), 'utf-8')
