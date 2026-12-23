"""The questions of the form "Works or not in my network", read from the form itself.

The form is the only list of countries, networks and ways. The counter compares every answer with it, and the
README takes the names of the countries from it.
"""
from pathlib import Path
import re

FORM = Path(__file__).resolve().parents[2] / '.github' / 'ISSUE_TEMPLATE' / 'where-it-works.yml'


def questions(path=FORM):
    """{id: (label, [choices])} of every question with choices."""
    found = {}
    for block in re.split(r'^  - type: ', path.read_text(encoding='utf-8'), flags=re.MULTILINE)[1:]:
        if block.startswith('dropdown\n'):
            name, label = (re.search(rf'^ +{key}: (.+)$', block, re.MULTILINE)[1] for key in ('id', 'label'))
            found[name] = label, re.findall(r'^        - "?(.+?)"?$', block, re.MULTILINE)
    return found


def countries():
    """{English name: Russian name} of the countries and regions."""
    return dict(choice.split(' / ') for choice in questions()['country'][1])
