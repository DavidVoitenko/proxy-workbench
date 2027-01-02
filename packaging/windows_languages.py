"""The languages of the Windows installer: which file of Inno Setup belongs to each, and our own few sentences.

Setup takes the language of Windows by itself and never asks for it, so a silent update asks nothing either. The sentences
of Inno Setup come from the compiler where it has the language and from packaging/windows-languages otherwise. Ours are
the keys `setup.` of the dictionaries of the application. One that is not translated yet is shown in English.

    python packaging/windows_languages.py FOLDER      write the list for a look, without a compiler
"""
from __future__ import annotations

import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import locale_coverage

OWN = Path(__file__).resolve().parent / 'windows-languages'
#: Name in the setup, dictionary of the application, file of the compiler. The first one is for every other language.
LANGUAGES = (
    ('en', 'en', 'Default.isl'), ('ru', 'ru', 'Russian.isl'), ('uk', 'uk', 'Ukrainian.isl'), ('de', 'de', 'German.isl'),
    ('es', 'es', 'Spanish.isl'), ('fr', 'fr', 'French.isl'), ('pt_br', 'pt', 'BrazilianPortuguese.isl'),
    ('pt', 'pt', 'Portuguese.isl'), ('it', 'it', 'Italian.isl'), ('pl', 'pl', 'Polish.isl'), ('tr', 'tr', 'Turkish.isl'),
    ('ja', 'ja', 'Japanese.isl'), ('ko', 'ko', 'Korean.isl'), ('ar', 'ar', 'Arabic.isl'),
    ('zh', 'zh', ''), ('fa', 'fa', ''), ('hi', 'hi', ''), ('bn', 'bn', ''), ('ur', 'ur', ''), ('id', 'id', ''),
    ('vi', 'vi', ''), ('kk', 'kk', ''), ('uz', 'uz', ''), ('az', 'az', ''), ('my', 'my', ''),
)
#: Our sentences: the name in the setup and the key of the dictionaries.
WORDS = {'AddPath': 'setup.path', 'PathGroup': 'setup.pathGroup', 'OpenProject': 'setup.project',
         'WaitCommand': 'setup.waitCommand', 'QuitFirst': 'setup.quitFirst', 'CloseToUpdate': 'setup.closeToUpdate',
         'DeleteData': 'setup.deleteData', 'DeleteHint': 'setup.deleteHint', 'NotBack': 'setup.notBack',
         'HelperRemove': 'setup.helperRemove', 'HelperKept': 'setup.helperKept'}
FOLDER = '{folder}'                 # In a sentence for a person. Setup itself counts its places: %1.


def sentences(catalogs):
    """Our sentences for each dictionary, in English where one is missing or cannot stand on one line of the setup."""
    english = {name: catalogs['en'][key] for name, key in WORDS.items()}
    result = {}
    for code in dict.fromkeys(item[1] for item in LANGUAGES):
        words = {}
        for name, key in WORDS.items():
            text = catalogs.get(code, {}).get(key, '').strip()
            fits = text and '\n' not in text and '%' not in text and text.count(FOLDER) == english[name].count(FOLDER)
            words[name] = (text if fits else english[name]).replace(FOLDER, '%1')
        result[code] = words
    return result


def script(compiler, words, own=OWN):
    """The sections [Languages] and [CustomMessages]. `compiler` is the folder of Inno Setup, None for a look without one."""
    rows, messages = [], []
    for name, code, official in LANGUAGES:
        if official == 'Default.isl':
            files = 'compiler:Default.isl'
        elif official and (compiler is None or (Path(compiler) / 'Languages' / official).is_file()):
            files = 'compiler:Languages\\' + official
        elif (own / f'{code}.isl').is_file():
            # What these files leave out is taken from the first one.
            files = f'compiler:Default.isl,{(own / f"{code}.isl").resolve()}'
        else:
            missing = f'The installer has no {code}: this Inno Setup does not bring {official} along'
            if os.environ.get('GITHUB_ACTIONS') == 'true':      # Nobody would read a warning there, and people would lose a language.
                raise ValueError(missing)
            print(missing, file=sys.stderr)
            continue
        rows.append(f'Name: "{name}"; MessagesFile: "{files}"')
        messages += [f'{name}.{key}={text}' for key, text in words[code].items()]
    return '\n'.join(['; Written by packaging/windows_languages.py', '[Languages]', *rows, '', '[CustomMessages]', *messages]) + '\n'


def write(folder, compiler=None):
    """Write the list for one build and return its path."""
    catalogs = {code: values for code, (values, _) in locale_coverage.catalogs(include_partial=True).items()}
    path = Path(folder) / 'setup-languages.iss'
    path.write_text(script(compiler, sentences(catalogs)), encoding='utf-8-sig')
    return path


if __name__ == '__main__':
    print(write(Path(sys.argv[1])))
