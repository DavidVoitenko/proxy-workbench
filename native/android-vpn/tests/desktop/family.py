# SPDX-License-Identifier: GPL-3.0-only
"""One message about a new address, signed by the computer, which the phone has to read exactly so.

    python native/android-vpn/tests/desktop/family.py       # from the repository root, writes the example again

`family.json` has nothing real in it: the keys were made for this file. FamilyTest.java reads it, and
tests/unblock/sharing/test_family_address.py checks that the computer reads the same.
"""
from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock.servers import server                      # noqa: E402
from proxy_workbench.unblock.sharing import family_address              # noqa: E402

FILE = Path(__file__).with_name('family.json')


def example():
    plan = server.create_plan('old.example.org', users=['a', 'b', 'gone'], cover='cover.example.org')
    moved = replace(plan, address='next.example.org', port=8443, hysteria_port=8444)
    nodes = {name: [node.options for node in server.client_nodes(plan, name)] for name in ('a', 'gone')}
    return dict(at=1798000000, message=family_address.write(moved, {'a', 'b'}, now=1798000000), nodes=nodes)


if __name__ == '__main__':
    FILE.write_text(json.dumps(example(), indent=1) + '\n', encoding='utf-8')
