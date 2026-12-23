# SPDX-License-Identifier: GPL-3.0-only
"""Writes engine/testdata/services.json: recorded answers of the AI services, and what the desktop reads in them.

    python native/android-vpn/tests/desktop/services.py

TestServices replays them in the engine, ServicesTest compares the rules that the phone takes out of the catalog, and
tests/android/test_android_desktop_parity.py proves that the desktop still gives the same answers.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

FILE = ROOT / 'native/android-vpn/engine/testdata/services.json'


def rules():
    """The rules in the words of the engine."""
    from proxy_workbench.proxies.checks import ai_services as ai
    return [dict(ID=preset.preset_id, Decides=preset.access.outside_decides, Outside=sorted(preset.access.outside),
                 Refusals=[dict(Marker=item.marker, Code=item.code) for item in preset.access.refusals],
                 Probes=[dict(URL=probe.url, Method=probe.method, Contains=probe.contains or '', Statuses=list(probe.statuses))
                         for probe in preset.probes]) for preset in ai.services()]


def cases():
    from tests.proxies.checks import test_ai_services as recorded
    odd = dict(no_country=recorded.NO_COUNTRY, vpn=recorded.VPN, away=recorded.AWAY, forbidden=recorded.FORBIDDEN, region=recorded.REGION,
               blocked=recorded.BLOCKED, banned=recorded.BANNED, quick=recorded.QUICK, page=recorded.PAGE, key=recorded.KEY, busy=(429, {}, ''),
               down=(503, {}, ''), gone=(404, {}, ''), silent=None,
               mixed=(403, {'Content-Type': 'text/html'}, 'Request not allowed. ' + recorded.REGION[2] + recorded.NO_COUNTRY[2]))
    list_ = [('all work', 'PL', {})]
    list_ += [(f'country {code}', code, {}) for code in ('HK', 'CN', 'RU', 'BY', 'IR', 'SY', 'US', None)]
    list_ += [(f'{name} from {urlsplit(url).hostname}', 'PL', {url: answer}) for url in recorded.OPEN for name, answer in odd.items()]
    for title, country, changes in list_:
        network = recorded.Recorded(country, answers=changes)
        want = {name: code or '' for name, code in recorded.codes(network).items()}
        yield dict(title=title, answers={url: answer and list(answer) for url, answer in network.answers.items()}, want=want)


def table():
    from proxy_workbench.proxies.checks import ai_services as ai
    return dict(trace=ai.catalog().preset(ai.TRACE).probes[0].url, rules=rules(), cases=list(cases()))


if __name__ == '__main__':
    found = table()
    FILE.write_text(json.dumps(found, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    print(FILE.name, len(found['rules']), 'rules,', len(found['cases']), 'cases')
