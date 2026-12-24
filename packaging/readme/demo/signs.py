"""Draw the signs of the README: one family of thin green lines with a breath of glass and one golden light.

    python packaging/readme/demo/signs.py            write docs/assets/readme/signs/*.svg
    python packaging/readme/demo/signs.py --check    fail when a file differs from what this script draws

There are no words in them, so all languages share them. Every sign has a file for the light and one for the dark theme.
The names on the download tiles are the same everywhere too. They are outlines, because a picture on GitHub has no fonts of
its own: names.json was made once from Inter Bold (SIL Open Font License 1.1).
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[2] / 'docs' / 'assets' / 'readme' / 'signs'
NAMES = json.loads((HERE / 'names.json').read_text(encoding='utf-8'))
THEMES = {
    'light': {'from': '#12a374', 'to': '#06704e', 'glass': '#0c8d63', 'fill': .10, 'gold': '#d9a11c', 'ink': '#0a1f1d',
              'face': '#ffffff', 'line': '#d3dfe0', 'warn from': '#d08a0a', 'warn to': '#9a6200'},
    'dark': {'from': '#5eead4', 'to': '#10b981', 'glass': '#34d399', 'fill': .13, 'gold': '#fbbf4a', 'ink': '#e8f3ef',
             'face': '#0f1622', 'line': '#243244', 'warn from': '#fbbf4a', 'warn to': '#d9911c'},
}
#: On a field of 24 by 24: the glass inside, the line, the golden light as (x, y, radius).
SHAPES = {
    'power': ('M12 4.6a8 8 0 1 0 0 16 8 8 0 0 0 0-16z',
        'M12 3v8.4M7.4 6.1a8 8 0 1 0 9.2 0', (19.9, 4.2, 1.05)),
    'layers': ('M12 3.4 20.6 8 12 12.6 3.4 8z',
        'M12 3.4 20.6 8 12 12.6 3.4 8zM3.4 12.2l8.6 4.6 8.6-4.6M3.4 16.4l8.6 4.6 8.6-4.6', (12, 8, 1.05)),
    'shield': ('M12 2.8 19.4 5.5v5.8c0 4.6-3.1 8.2-7.4 9.9-4.3-1.7-7.4-5.3-7.4-9.9V5.5z',
        'M12 2.8 19.4 5.5v5.8c0 4.6-3.1 8.2-7.4 9.9-4.3-1.7-7.4-5.3-7.4-9.9V5.5zM8.7 11.8l2.4 2.4 4.4-4.6', None),
    'download': ('M4 15v3a2.6 2.6 0 0 0 2.6 2.6h10.8A2.6 2.6 0 0 0 20 18v-3z',
        'M12 3.2v11M7.6 10l4.4 4.4 4.4-4.4M4 15v3a2.6 2.6 0 0 0 2.6 2.6h10.8A2.6 2.6 0 0 0 20 18v-3', (16.9, 17.8, .95)),
    'grid': ('M5.6 3.6h3.8a2 2 0 0 1 2 2v3.8a2 2 0 0 1-2 2H5.6a2 2 0 0 1-2-2V5.6a2 2 0 0 1 2-2z',
        'M5.6 3.6h3.2a2 2 0 0 1 2 2v3.2a2 2 0 0 1-2 2H5.6a2 2 0 0 1-2-2V5.6a2 2 0 0 1 2-2zM15.2 3.6h3.2a2 2 0 0 1 2 2v3.2a2 2 0 0 1-2 2h-3.2a2 2 0 0 1-2-2V5.6a2 2 0 0 1 2-2zM5.6 13.2h3.2a2 2 0 0 1 2 2v3.2a2 2 0 0 1-2 2H5.6a2 2 0 0 1-2-2v-3.2a2 2 0 0 1 2-2zM16.8 13.4v6.8M13.4 16.8h6.8', None),
    'sliders': ('M14.6 4.4a2.7 2.7 0 1 0 0 5.4 2.7 2.7 0 0 0 0-5.4zM9.4 14.2a2.7 2.7 0 1 0 0 5.4 2.7 2.7 0 0 0 0-5.4z',
        'M3.6 7.1h8.3M17.3 7.1h3.1M3.6 16.9h3.1M12.1 16.9h8.3M14.6 4.4a2.7 2.7 0 1 0 0 5.4 2.7 2.7 0 0 0 0-5.4zM9.4 14.2a2.7 2.7 0 1 0 0 5.4 2.7 2.7 0 0 0 0-5.4z', (9.4, 16.9, .95)),
    'compass': ('M15.8 8.2l-2.4 5.2-5.2 2.4 2.4-5.2z',
        'M12 3.3a8.7 8.7 0 1 0 0 17.4 8.7 8.7 0 0 0 0-17.4zM15.8 8.2l-2.4 5.2-5.2 2.4 2.4-5.2z', (12, 12, .8)),
    'globe': ('M12 3.3a8.7 8.7 0 1 0 0 17.4 8.7 8.7 0 0 0 0-17.4z',
        'M12 3.3a8.7 8.7 0 1 0 0 17.4 8.7 8.7 0 0 0 0-17.4zM3.4 12h17.2M12 3.3c2.5 2.4 3.8 5.3 3.8 8.7s-1.3 6.3-3.8 8.7c-2.5-2.4-3.8-5.3-3.8-8.7S9.5 5.7 12 3.3z', (15.8, 12, 1.05)),
    'heart': ('M12 20.2s-8-4.5-8-10.3A4.4 4.4 0 0 1 12 7.3a4.4 4.4 0 0 1 8 2.6c0 5.8-8 10.3-8 10.3z',
        'M12 20.2s-8-4.5-8-10.3A4.4 4.4 0 0 1 12 7.3a4.4 4.4 0 0 1 8 2.6c0 5.8-8 10.3-8 10.3z', (16.3, 9.4, 1.05)),
    'code': ('',
        'M8.2 7.2 3.4 12l4.8 4.8M15.8 7.2l4.8 4.8-4.8 4.8M13.7 4.6l-3.4 14.8', None),
    'folder': ('M3.4 7.4a2 2 0 0 1 2-2h4.2l2 2.5h7a2 2 0 0 1 2 2v7.3a2 2 0 0 1-2 2H5.4a2 2 0 0 1-2-2z',
        'M3.4 7.4a2 2 0 0 1 2-2h4.2l2 2.5h7a2 2 0 0 1 2 2v7.3a2 2 0 0 1-2 2H5.4a2 2 0 0 1-2-2zM3.4 11.2h17.2', None),
    'paper': ('M6.8 3.3h6.9l4.7 4.7v10.2a2.5 2.5 0 0 1-2.5 2.5H6.8a2.5 2.5 0 0 1-2.5-2.5V5.8a2.5 2.5 0 0 1 2.5-2.5z',
        'M7.8 3.3h6.2l4.7 4.7v10.2a2.5 2.5 0 0 1-2.5 2.5H7.8a2.5 2.5 0 0 1-2.5-2.5V5.8a2.5 2.5 0 0 1 2.5-2.5zM13.7 3.5v4.9h4.8M8.8 12.7h6.4M8.8 16.3h4', None),
    'monitor': ('M5.4 4.2h13.2a2.2 2.2 0 0 1 2.2 2.2v7.9a2.2 2.2 0 0 1-2.2 2.2H5.4a2.2 2.2 0 0 1-2.2-2.2V6.4a2.2 2.2 0 0 1 2.2-2.2z',
        'M5.4 4.2h13.2a2.2 2.2 0 0 1 2.2 2.2v7.9a2.2 2.2 0 0 1-2.2 2.2H5.4a2.2 2.2 0 0 1-2.2-2.2V6.4a2.2 2.2 0 0 1 2.2-2.2zM8.6 20.2h6.8M12 16.5v3.7', (17.4, 7.5, .9)),
    'phone': ('M9.3 2.8h5.4a2.5 2.5 0 0 1 2.5 2.5v13.4a2.5 2.5 0 0 1-2.5 2.5H9.3a2.5 2.5 0 0 1-2.5-2.5V5.3a2.5 2.5 0 0 1 2.5-2.5z',
        'M9.3 2.8h5.4a2.5 2.5 0 0 1 2.5 2.5v13.4a2.5 2.5 0 0 1-2.5 2.5H9.3a2.5 2.5 0 0 1-2.5-2.5V5.3a2.5 2.5 0 0 1 2.5-2.5zM10.9 18.3h2.2', None),
    'iphone': ('M9.3 2.8h5.4a2.5 2.5 0 0 1 2.5 2.5v13.4a2.5 2.5 0 0 1-2.5 2.5H9.3a2.5 2.5 0 0 1-2.5-2.5V5.3a2.5 2.5 0 0 1 2.5-2.5z',
        'M9.3 2.8h5.4a2.5 2.5 0 0 1 2.5 2.5v13.4a2.5 2.5 0 0 1-2.5 2.5H9.3a2.5 2.5 0 0 1-2.5-2.5V5.3a2.5 2.5 0 0 1 2.5-2.5zM10.9 5.7h2.2', None),
    'spark': ('M11 4.6c.9 5 3.4 7.5 8.4 8.4-5 .9-7.5 3.4-8.4 8.4-.9-5-3.4-7.5-8.4-8.4 5-.9 7.5-3.4 8.4-8.4z',
        'M11 4.6c.9 5 3.4 7.5 8.4 8.4-5 .9-7.5 3.4-8.4 8.4-.9-5-3.4-7.5-8.4-8.4 5-.9 7.5-3.4 8.4-8.4z', (19.3, 4.9, 1.25)),
    'gate': ('M5.7 4.3h12.6a2.3 2.3 0 0 1 2.3 2.3v10.8a2.3 2.3 0 0 1-2.3 2.3H5.7a2.3 2.3 0 0 1-2.3-2.3V6.6a2.3 2.3 0 0 1 2.3-2.3z',
        'M5.7 4.3h12.6a2.3 2.3 0 0 1 2.3 2.3v10.8a2.3 2.3 0 0 1-2.3 2.3H5.7a2.3 2.3 0 0 1-2.3-2.3V6.6a2.3 2.3 0 0 1 2.3-2.3zM3.5 8.4h17M7.4 12.2h3.2M7.4 15.7h3.2M14.4 12l3 3.9M17.4 12l-3 3.9', None),
    'people': ('M9 5.2a3.4 3.4 0 1 0 0 6.8 3.4 3.4 0 0 0 0-6.8z',
        'M9 5.2a3.4 3.4 0 1 0 0 6.8 3.4 3.4 0 0 0 0-6.8zM3 19.4c.4-3.4 2.7-5.3 6-5.3s5.6 1.9 6 5.3M15.7 5.6a3.2 3.2 0 0 1 0 6M17.7 14.6c1.9.7 3 2.3 3.3 4.8', None),
    'toggle': ('M8 7h8a5 5 0 0 1 0 10H8A5 5 0 0 1 8 7z',
        'M8 6.8h8a5.2 5.2 0 0 1 0 10.4H8A5.2 5.2 0 0 1 8 6.8zM16 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z', (16, 12, .95)),
    'server': ('M6 4h12a2.2 2.2 0 0 1 2.2 2.2v2.4A2.2 2.2 0 0 1 18 10.8H6a2.2 2.2 0 0 1-2.2-2.2V6.2A2.2 2.2 0 0 1 6 4z',
        'M6 4h12a2.2 2.2 0 0 1 2.2 2.2v2.4A2.2 2.2 0 0 1 18 10.8H6a2.2 2.2 0 0 1-2.2-2.2V6.2A2.2 2.2 0 0 1 6 4zM6 13.2h12a2.2 2.2 0 0 1 2.2 2.2v2.4A2.2 2.2 0 0 1 18 20H6a2.2 2.2 0 0 1-2.2-2.2v-2.4A2.2 2.2 0 0 1 6 13.2zM11.5 7.4h5M11.5 16.6h5', (7.5, 7.4, 1)),
    'pulse': ('',
        'M2.8 12.5h4.3l2.6-7.3 4.5 13.6 2.6-6.3h4.4', None),
    'checks': ('',
        'M3.6 6.9l1.7 1.7 3-3.3M3.6 16.5l1.7 1.7 3-3.3M12 7h8.4M12 16.8h8.4', None),
    'fork': ('M5.6 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z',
        'M5.6 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM8.1 12h8.3M7.9 11c4.4-.700 4.2-5.4 8.5-5.4M7.9 13c4.4.700 4.2 5.4 8.5 5.4M18.5 3.5a2.1 2.1 0 1 0 0 4.2 2.1 2.1 0 0 0 0-4.2zM18.5 9.9a2.1 2.1 0 1 0 0 4.2 2.1 2.1 0 0 0 0-4.2zM18.5 16.3a2.1 2.1 0 1 0 0 4.2 2.1 2.1 0 0 0 0-4.2z', (5.6, 12, .95)),
    'export': ('M4 14v4a2.6 2.6 0 0 0 2.6 2.6h10.8A2.6 2.6 0 0 0 20 18v-4z',
        'M12 14.6V3.6M7.6 7.8 12 3.4l4.4 4.4M4 14v4a2.6 2.6 0 0 0 2.6 2.6h10.8A2.6 2.6 0 0 0 20 18v-4', None),
    'prompt': ('M5.9 4.2h12.2a2.5 2.5 0 0 1 2.5 2.5v10.6a2.5 2.5 0 0 1-2.5 2.5H5.9a2.5 2.5 0 0 1-2.5-2.5V6.7a2.5 2.5 0 0 1 2.5-2.5z',
        'M5.9 4.2h12.2a2.5 2.5 0 0 1 2.5 2.5v10.6a2.5 2.5 0 0 1-2.5 2.5H5.9a2.5 2.5 0 0 1-2.5-2.5V6.7a2.5 2.5 0 0 1 2.5-2.5zM7.5 9.2l3.1 2.8-3.1 2.8M12.6 15.2h4', None),
    'question': ('M12 3.3a8.7 8.7 0 1 0 0 17.4 8.7 8.7 0 0 0 0-17.4z',
        'M12 3.3a8.7 8.7 0 1 0 0 17.4 8.7 8.7 0 0 0 0-17.4zM9.5 9.7a2.6 2.6 0 1 1 3.7 2.4c-.8.4-1.2.900-1.2 1.7v.2', (12, 16.9, 1.05)),
    'star': ('M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z',
        'M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z', None),
    'lock': ('M7.3 10.5h9.4a2.5 2.5 0 0 1 2.5 2.5v5a2.5 2.5 0 0 1-2.5 2.5H7.3A2.5 2.5 0 0 1 4.8 18v-5a2.5 2.5 0 0 1 2.5-2.5z',
        'M7.3 10.5h9.4a2.5 2.5 0 0 1 2.5 2.5v5a2.5 2.5 0 0 1-2.5 2.5H7.3A2.5 2.5 0 0 1 4.8 18v-5a2.5 2.5 0 0 1 2.5-2.5zM8 10.5V7.6a4 4 0 0 1 8 0v2.9M12 14.3v2.4', None),
    'unsigned': ('M7.8 3.3h6.2l4.7 4.7v10.2a2.5 2.5 0 0 1-2.5 2.5H7.8a2.5 2.5 0 0 1-2.5-2.5V5.8a2.5 2.5 0 0 1 2.5-2.5z',
        'M7.8 3.3h6.2l4.7 4.7v10.2a2.5 2.5 0 0 1-2.5 2.5H7.8a2.5 2.5 0 0 1-2.5-2.5V5.8a2.5 2.5 0 0 1 2.5-2.5zM12 9.7v4.2M12 17.05v.05', None),
    'person': ('M12 3.9a3.9 3.9 0 1 0 0 7.8 3.9 3.9 0 0 0 0-7.8z',
        'M12 3.9a3.9 3.9 0 1 0 0 7.8 3.9 3.9 0 0 0 0-7.8zM4.6 20.2c.5-4 3.3-6.2 7.4-6.2s6.9 2.2 7.4 6.2', None),
    'tag': ('M3.7 12.3V5.5a1.8 1.8 0 0 1 1.8-1.8h6.8a2 2 0 0 1 1.4.6l6 6a2 2 0 0 1 0 2.8l-6.6 6.6a2 2 0 0 1-2.8 0l-6-6a2 2 0 0 1-.6-1.4z',
        'M3.7 12.3V5.5a1.8 1.8 0 0 1 1.8-1.8h6.8a2 2 0 0 1 1.4.6l6 6a2 2 0 0 1 0 2.8l-6.6 6.6a2 2 0 0 1-2.8 0l-6-6a2 2 0 0 1-.6-1.4z', (8.3, 8.3, 1.25)),
    'tv': ('M5.2 4.2h13.6a2.2 2.2 0 0 1 2.2 2.2v8.6a2.2 2.2 0 0 1-2.2 2.2H5.2A2.2 2.2 0 0 1 3 15V6.4a2.2 2.2 0 0 1 2.2-2.2z',
        'M5.2 4.2h13.6a2.2 2.2 0 0 1 2.2 2.2v8.6a2.2 2.2 0 0 1-2.2 2.2H5.2A2.2 2.2 0 0 1 3 15V6.4a2.2 2.2 0 0 1 2.2-2.2zM8.2 20.3h7.6', None),
    'laptop': ('M6.7 4.8h10.6a2 2 0 0 1 2 2v8.4H4.7V6.8a2 2 0 0 1 2-2z',
        'M6.7 4.8h10.6a2 2 0 0 1 2 2v8.4H4.7V6.8a2 2 0 0 1 2-2zM2.6 18.6h18.8', None),
    'panes': ('M6.2 3.8h11.6a2.4 2.4 0 0 1 2.4 2.4v11.6a2.4 2.4 0 0 1-2.4 2.4H6.2a2.4 2.4 0 0 1-2.4-2.4V6.2a2.4 2.4 0 0 1 2.4-2.4z',
        'M6.2 3.8h11.6a2.4 2.4 0 0 1 2.4 2.4v11.6a2.4 2.4 0 0 1-2.4 2.4H6.2a2.4 2.4 0 0 1-2.4-2.4V6.2a2.4 2.4 0 0 1 2.4-2.4zM12 3.8v16.4M3.8 12h16.4', None),
    'robot': ('M3.6 18.2a8.4 8.4 0 0 1 16.8 0z',
        'M3.6 18.2a8.4 8.4 0 0 1 16.8 0zM6.3 6.2l2 3.4M17.7 6.2l-2 3.4M8.6 14.7v.05M15.4 14.7v.05', None),
    'box': ('M12 3.2l8 4.3v9l-8 4.3-8-4.3v-9z',
        'M12 3.2l8 4.3v9l-8 4.3-8-4.3v-9zM4.3 7.7 12 12l7.7-4.3M12 12v8.6', None),
    'gift': ('M4 12.6a3 3 0 1 0 6 0 3 3 0 0 0-6 0z',
        'M6.7 9.3a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM17.3 3.7a2.9 2.9 0 1 0 0 5.8 2.9 2.9 0 0 0 0-5.8zM17.3 14.7a2.9 2.9 0 1 0 0 5.8 2.9 2.9 0 0 0 0-5.8zM9.4 10.9l5.3-2.8M9.4 13.7l5.3 2.7', None),
}
#: These stand for a caution and are amber.
WARNINGS = ('lock', 'unsigned')
#: These also stand large above a chapter.
CHAPTERS = ('power', 'layers', 'shield', 'download', 'grid', 'sliders', 'compass', 'heart', 'code', 'paper', 'pulse')
#: These begin the caution and the cells of the table about safety.
WIDE = ('person', 'tag', 'server', 'lock')
#: The tiles: a green one gives a file, a quiet one leads to the steps.
TILES = {'android': ('Android', 'robot', True), 'windows': ('Windows', 'panes', True), 'mac': ('Mac', 'laptop', True),
         'linux': ('Linux', 'prompt', True), 'iphone': ('iPhone', 'iphone', False), 'tv': ('TV', 'tv', False)}


def drawing(name, theme, width=1.5, white=False):
    color = THEMES[theme]
    glass, line, light = SHAPES[name]
    first, last = (color['warn from'], color['warn to']) if name in WARNINGS else (color['from'], color['to'])
    parts = [] if white else [f'<linearGradient id="g" x1="4" y1="3" x2="19" y2="21" gradientUnits="userSpaceOnUse">'
                              f'<stop stop-color="{first}"/><stop offset="1" stop-color="{last}"/></linearGradient>']
    if glass:
        parts.append(f'<path d="{glass}" fill="{"#fff" if white else first if name in WARNINGS else color["glass"]}" '
                     f'fill-opacity="{.16 if white else color["fill"]}"/>')
    parts.append(f'<path d="{line}" fill="none" stroke="{"#fff" if white else "url(#g)"}" stroke-width="{width}" '
                 'stroke-linecap="round" stroke-linejoin="round"/>')
    if light and not white:
        parts.append('<circle cx="{}" cy="{}" r="{}" fill="{}"/>'.format(*light, color['gold']))
    return ''.join(parts)


def svg(width, height, content, more=''):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}"{more}>{content}</svg>\n'


def chapter(name, theme):
    """The sign above a chapter. The air above it is a part of the picture: GitHub gives no other way to leave some."""
    return svg(48, 84, f'<g transform="translate(-5 34) scale(2)">{drawing(name, theme, 1.25)}</g>')


def wide(name, theme, side):
    """A sign at the beginning of a wide empty line. It keeps its size when the browser makes the line shorter."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" preserveAspectRatio="{side}YMid meet">'
            f'{drawing(name, theme, 1.6)}</svg>\n')


#: The side of a key, the upper and the lower colour of its face, and how strong the light on its edge is.
KEYS = {'green': ('#06402d', '#17875f', '#0a6547', .45), 'light': ('#b9b1a2', '#fdfbf7', '#e9e4da', .9), 'dark': ('#07090a', '#343c38', '#242a27', .16)}


def tile(name, theme):
    title, sign, gives_file = TILES[name]
    color, word = THEMES[theme], NAMES[title]
    ink = '#fff' if gives_file else color['ink']
    # A key: its side below, its face, the light on the upper edge.
    side, top, low, edge = KEYS['green' if gives_file else theme]
    parts = [f'<linearGradient id="b" x2="0" y2="1"><stop stop-color="{top}"/><stop offset="1" stop-color="{low}"/></linearGradient>'
             f'<rect y="4" width="136" height="92" rx="16" fill="{side}"/><rect width="136" height="92" rx="16" fill="url(#b)"/>'
             f'<path d="M1 16A15 15 0 0 1 16 1h104a15 15 0 0 1 15 15" fill="none" stroke="#fff" stroke-opacity="{edge}" stroke-width="1.6"/>']
    if not gives_file:
        parts.append(f'<rect x=".5" y=".5" width="135" height="91" rx="15.5" fill="none" stroke="{side}" stroke-opacity=".6"/>')
    parts.append(f'<g transform="translate(13 13) scale(1.3)">{drawing(sign, theme, white=gives_file)}</g>')
    arrow = 'M8 2.5v10M3.8 8.5 8 12.7l4.2-4.2' if gives_file else 'M3 8h9.5M8.5 3.8 12.7 8l-4.2 4.2'
    parts.append(f'<path transform="translate(105 17)" d="{arrow}" fill="none" stroke="{ink}" stroke-opacity=".{8 if gives_file else 5}" '
                 'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>')
    parts.append(f'<path transform="translate(16 79) scale(.185)" d="{word["path"]}" fill="{ink}"/>')
    return svg(136, 96, ''.join(parts))


def rule(theme):
    """The cable of the instrument between the parts of the page. A light runs through it, unless the reader has switched motion off."""
    way, steel = 'M-10 30C160 14 250 46 419 32S690 18 848 34', ('#8b8478', '#f1ede5', '#a49c8f') if theme == 'light' else ('#4b4a45', '#a9a59b', '#5b5953')
    line = lambda width, color, more='': f'<path d="{way}" fill="none" stroke="{color}" stroke-width="{width}"{more}/>'
    clamp = lambda x, y: (f'<g transform="translate({x} {y})"><rect x="-9" y="-9.5" width="18" height="19" rx="3.5" fill="url(#s)"/>'
                          '<rect x="-9" y="-9.5" width="18" height="19" rx="3.5" fill="none" stroke="#000" stroke-opacity=".22" stroke-width=".8"/></g>')
    return svg(838, 64, f'<style>ellipse{{offset-path:path("{way}");offset-distance:50%;animation:go 7s linear infinite}}'
               '@keyframes go{from{offset-distance:2%}to{offset-distance:98%}}@media(prefers-reduced-motion:reduce){ellipse{animation:none}}</style><defs>'
               f'<linearGradient id="s" x2="0" y2="1"><stop stop-color="{steel[0]}"/><stop offset=".32" stop-color="{steel[1]}"/><stop offset="1" stop-color="{steel[2]}"/></linearGradient>'
               '<radialGradient id="r"><stop stop-color="#eafff5"/><stop offset=".4" stop-color="#5bf0b2" stop-opacity=".8"/><stop offset="1" stop-color="#5bf0b2" stop-opacity="0"/></radialGradient></defs>'
               + line(12, '#04301f') + line(9.5, '#0c7450') + line(9.5, '#04301f', ' stroke-opacity=".38" stroke-dasharray="1.6 3.6"')
               + '<g transform="translate(0 -1.6)">' + line(3, '#3cc493', ' stroke-opacity=".6" stroke-dasharray="3.4 1.8"') + '</g>'
               + '<ellipse rx="17" ry="8" fill="url(#r)"/>' + clamp(150, 25.6) + clamp(690, 25.4))


def files():
    for theme in THEMES:
        for name in SHAPES:
            yield f'{name}-{theme}.svg', svg(24, 24, drawing(name, theme, 1.6))
        for name in CHAPTERS:
            yield f'chapter-{name}-{theme}.svg', chapter(name, theme)
        for name in WIDE:
            yield f'wide-{name}-{theme}.svg', wide(name, theme, 'xMin')
            yield f'wide-{name}-rtl-{theme}.svg', wide(name, theme, 'xMax')
        for name in TILES:
            yield f'get-{name}-{theme}.svg', tile(name, theme)
        yield f'rule-{theme}.svg', rule(theme)


def main():
    drawn = dict(files())
    stale = [name for name, text in drawn.items() if not (OUT / name).is_file() or (OUT / name).read_text(encoding='utf-8') != text]
    if '--check' in sys.argv[1:]:
        if stale:
            print('Run python packaging/readme/demo/signs.py:', ', '.join(stale), file=sys.stderr)
        return 1 if stale else 0
    OUT.mkdir(parents=True, exist_ok=True)
    for name in stale:
        (OUT / name).write_text(drawn[name], encoding='utf-8', newline='\n')
    print(f'Written: {len(stale)} of {len(drawn)} signs, {sum(map(len, drawn.values())) // 1024} KB')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
