#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Put the English words in the place of translations that are still missing, for a trial of a branch on emulators.

    fill_texts.py RES

Only on a machine of GitHub or in a copy. Each such word ends with a star, and TextsTest keeps a release without them.
"""
from pathlib import Path
import re
import sys

ROW = re.compile(r'<string name="([^"]+)"[^>]*>.*?</string>', re.S)
LIST = re.compile(r'<string-array name="([^"]+)"[^>]*>.*?</string-array>', re.S)


def read(folder, rule):
    return {match[1]: match[0] for file in sorted(folder.glob('*.xml')) for match in rule.finditer(file.read_text(encoding='utf-8'))}


def fill(res):
    count = 0
    for folder in sorted(res.glob('values-*')):
        if not (folder / 'strings.xml').is_file():
            continue
        for rule, name in ((ROW, 'trial-words.xml'), (LIST, 'trial-lists.xml')):
            own = read(folder, rule)
            missing = [re.sub(r'(</string>|</item>)', r' *\1', text) for key, text in read(res / 'values', rule).items() if key not in own]
            if missing:
                (folder / name).write_text('<?xml version="1.0" encoding="utf-8"?>\n<resources>\n' + '\n'.join(missing) + '\n</resources>\n', encoding='utf-8')
                count += len(missing)
    return count


if __name__ == '__main__':
    print(fill(Path(sys.argv[1])), 'words are not translated yet')
