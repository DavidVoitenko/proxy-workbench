"""Count what CodeQL has found and fail on a serious finding that nobody has looked at yet.

    python packaging/code_findings.py RESULT.sarif [...]

Serious means the severity "high" or "critical" of the rule, 7 and more of 10. A serious finding that was looked at and
is no weakness stands in code_findings.json with the rule, the file, how often and why. It may not become more often, and
a row that fits nothing any more has to go. The report names rules and counts. Places are only in the log of a branch,
because the log of this public project is open to everybody.
"""
from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import sys

KNOWN = Path(__file__).with_suffix('.json')
SERIOUS = 7.0


def read(path):
    """(severity, rule, file, line) of every finding of one report, and the language."""
    run, = json.loads(Path(path).read_text('utf-8'))['runs']
    tool = run['tool']
    rules = {rule['id']: rule for part in (tool['driver'], *tool.get('extensions', ())) for rule in part.get('rules', ())}
    found = []
    for row in run['results']:
        name = row.get('ruleId') or row['rule']['id']
        properties = rules.get(name, {}).get('properties', {})
        place = row['locations'][0]['physicalLocation']
        found.append((float(properties.get('security-severity', 0)), name, place['artifactLocation']['uri'],
                      place.get('region', {}).get('startLine', 0)))
    return sorted(found, reverse=True), Path(path).stem


def judge(found, known, language):
    """What is wrong, in one line each."""
    serious = Counter((rule, file) for severity, rule, file, _ in found if severity >= SERIOUS)
    allowed = {(row['rule'], row['file']): row['count'] for row in known if row['language'] == language}
    wrong = [f'{rule} in {file}: {count}, known {allowed.get((rule, file), 0)}'
             for (rule, file), count in sorted(serious.items()) if count > allowed.get((rule, file), 0)]
    wrong += [f'{rule} in {file}: only {serious[rule, file]} of {count} left, correct code_findings.json'
              for (rule, file), count in sorted(allowed.items()) if serious[rule, file] < count]
    return wrong


def main(files):
    known, bad = json.loads(KNOWN.read_text('utf-8')), False
    print('| Language | Serious, new | Serious, looked at | Less serious |\n| --- | ---: | ---: | ---: |')
    for path in files:
        found, language = read(path)
        wrong = judge(found, known, language)
        serious = sum(row[0] >= SERIOUS for row in found)
        new = sum(max(0, count - next((row['count'] for row in known if (row['language'], row['rule'], row['file']) ==
                                       (language, *key)), 0))
                  for key, count in Counter(row[1:3] for row in found if row[0] >= SERIOUS).items())
        print(f'| {language} | {new} | {serious - new} | {len(found) - serious} |')
        bad |= bool(wrong)
        if os.environ.get('GITHUB_REF') != 'refs/heads/main':
            print(f'{language}:', *wrong, *(f'{severity:4} {rule} {file}:{line}' for severity, rule, file, line in found),
                  sep='\n  ', file=sys.stderr)
    return int(bad)


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
