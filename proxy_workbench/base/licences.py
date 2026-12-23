"""The licences of this copy of the program: our own, those of the packed lists and those of the parts of others.

A frozen program brings THIRD_PARTY_NOTICES.txt, which packaging/notices.py writes from what is really inside. A copy from
pip, a container or a source folder has no such file: there the libraries lie beside the program, each with its own licence.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import paths
from .branding import PRODUCT_NAME, PRODUCT_VERSION

NAME = 'THIRD_PARTY_NOTICES.txt'
PROJECT = 'https://github.com/DavidVoitenko/proxy-workbench'
OWNER = 'Copyright (c) 2026 Davyd Voitenko and Proxy Workbench contributors'
#: The same words as in LICENSE. A frozen program and a container have no LICENSE file of their own beside them.
MIT = '''Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
'''
BSD = '''Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
'''
UNICODE = '''UNICODE LICENSE V3

COPYRIGHT AND PERMISSION NOTICE

Copyright © 1991-2026 Unicode, Inc.

NOTICE TO USER: Carefully read the following legal agreement. BY
DOWNLOADING, INSTALLING, COPYING OR OTHERWISE USING DATA FILES, AND/OR
SOFTWARE, YOU UNEQUIVOCALLY ACCEPT, AND AGREE TO BE BOUND BY, ALL OF THE
TERMS AND CONDITIONS OF THIS AGREEMENT. IF YOU DO NOT AGREE, DO NOT
DOWNLOAD, INSTALL, COPY, DISTRIBUTE OR USE THE DATA FILES OR SOFTWARE.

Permission is hereby granted, free of charge, to any person obtaining a
copy of data files and any associated documentation (the "Data Files") or
software and any associated documentation (the "Software") to deal in the
Data Files or Software without restriction, including without limitation
the rights to use, copy, modify, merge, publish, distribute, and/or sell
copies of the Data Files or Software, and to permit persons to whom the
Data Files or Software are furnished to do so, provided that either (a)
this copyright and permission notice appear with all copies of the Data
Files or Software, or (b) this copyright and permission notice appear in
associated Documentation.

THE DATA FILES AND SOFTWARE ARE PROVIDED "AS IS", WITHOUT WARRANTY OF ANY
KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT OF
THIRD PARTY RIGHTS.

IN NO EVENT SHALL THE COPYRIGHT HOLDER OR HOLDERS INCLUDED IN THIS NOTICE
BE LIABLE FOR ANY CLAIM, OR ANY SPECIAL INDIRECT OR CONSEQUENTIAL DAMAGES,
OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS,
WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION,
ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THE DATA
FILES OR SOFTWARE.

Except as contained in this notice, the name of a copyright holder shall
not be used in advertising or otherwise to promote the sale, use or other
dealings in these Data Files or Software without prior written
authorization of the copyright holder.
'''
TERMS = {'MIT': MIT, 'BSD-3-Clause': BSD}
#: Where the project says less than a file with a licence would.
REMARKS = {'https://github.com/openlibrecommunity/twl': (
    'The project names this license in its README. It has no file with the text and no line of its owner, so the line above is ours.')}


def lists(seeds=None, networks=None):
    """The lists of other people whose content is in the package: [dict(name, owner, licence, source)]."""
    folder = paths.PACKAGE / 'unblock'
    seeds = json.loads((seeds or folder / 'seed_servers.json').read_text('utf-8'))
    networks = json.loads((networks or folder / 'whitelist_data.json').read_text('utf-8'))
    found = {}
    # The desktop file calls them `lists` and `license`, that of the phone `sources` and `licence`.
    for row in (*(seeds.get('lists') or seeds.get('sources') or ()), *networks['sources']):
        source = row.get('homepage') or row['origin']
        owner = row.get('copyright', '')
        found.setdefault((source, owner), dict(
            name='/'.join(source.rstrip('/').split('/')[-2:]), source=source,
            owner=owner if not owner or owner.startswith('Copyright') else 'Copyright ' + owner,
            licence=row.get('license') or row['licence']))
    return sorted(found.values(), key=lambda row: row['name'].casefold())


def own_text():
    return f'MIT License\n\n{OWNER}\n\n{MIT}'


def list_texts(rows=None):
    """The conditions of the packed lists: the lines of their owners, then the words that they share."""
    text = []
    rows = lists() if rows is None else rows
    for licence in sorted({row['licence'] for row in rows}):
        owners = ['\n'.join(filter(None, (row['source'], row['owner'], REMARKS.get(row['source']))))
                  for row in rows if row['licence'] == licence]
        text.append(f'{licence}\n\n' + '\n\n'.join(owners) + '\n' + ('\n' + TERMS[licence] if licence in TERMS else ''))
    return '\n\n'.join(text)


def facts_text():
    """Sources of facts that ask for no notice or for a short one, and the databases that only a person downloads."""
    regions = json.loads((paths.PACKAGE / 'data' / 'exit-regions.json').read_text('utf-8'))
    return ('Languages and clock zones of countries\n\n'
            f"data/exit-regions.json is made from the IANA time zone database {regions['tzdb']}, which is in the public domain, "
            f"and from Unicode CLDR {regions['cldr']}:\n\n{UNICODE}\n"
            'Networks of hosting companies\n\nThey come from https://iptoasn.com, which Frank Denis maintains and gives to the public domain (PDDL 1.0).\n\n'
            'The databases of countries and providers\n\nThey are not in the package. When you download them: IP geolocation by DB-IP, '
            'https://db-ip.com, under CC BY 4.0 (Creative Commons Attribution 4.0 International).')


def notices_file():
    """The list that the builder has written into this package, or None."""
    places = [paths.PACKAGE / NAME]
    if os.environ.get('APPDIR'):            # The AppImage is measured after its program is made, so the file lies beside it.
        places.append(Path(os.environ['APPDIR']) / 'usr/share/licenses/proxy-workbench' / NAME)
    return next((path for path in places if path.is_file()), None)


def parts(text):
    """The table of a notices file: one line for each part, `name | version | licence | source`."""
    rows = []
    for line in text.split('\n==== ', 1)[0].splitlines():
        cells = [cell.strip() for cell in line.split(' | ')]
        if len(cells) == 4 and cells[0] != 'Name':
            rows.append(dict(zip(('name', 'version', 'licence', 'source'), cells)))
    return rows


def core():
    """The network component is a program of others. We only start it."""
    version = json.loads((paths.PACKAGE / 'vpn-cores.json').read_text('utf-8'))['version']
    return dict(name='Mihomo', version=version.lstrip('v'), licence='GPL-3.0',
                source=f'https://github.com/MetaCubeX/mihomo/tree/{version}')


def report():
    """What the page "Licences" shows. Paths of this computer are not in it."""
    path = notices_file()
    return dict(version=PRODUCT_VERSION, source=f'{PROJECT}/tree/v{PRODUCT_VERSION}', core=core(), lists=lists(),
                parts=parts(path.read_text('utf-8')) if path else None)


def text():
    """Everything in one plain text, for the page and for `licences.txt`."""
    path = notices_file()
    component = core()
    line = '=' * 78
    blocks = [
        f'{PRODUCT_NAME} {PRODUCT_VERSION}\n{PROJECT}/tree/v{PRODUCT_VERSION}\n\n{own_text()}',
        f"{component['name']} {component['version']}, the network component\n\nA separate program of other authors under the GNU General "
        f"Public License, version 3. {PRODUCT_NAME} only starts it.\nThe source code: {component['source']}\n"
        f"The license: https://github.com/MetaCubeX/mihomo/blob/v{component['version']}/LICENSE\n"
        'A download for Windows, macOS or Linux has the text as mihomo-LICENSE.txt.',
    ]
    if path:
        blocks.append(path.read_text('utf-8'))
    else:
        blocks += ['Lists of other people in this package\n\n' + list_texts(),
                   'Libraries\n\nThis copy brings no libraries of others. They were installed beside it, and each of them has its '
                   'license in its own folder (`*.dist-info`).']
    blocks.append(facts_text())
    return f'\n\n{line}\n\n'.join(block.strip() for block in blocks) + '\n'
