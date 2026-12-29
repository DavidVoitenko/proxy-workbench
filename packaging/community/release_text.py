"""The text of a release: what the app is, the files, the news in short, and everything else folded.

    python packaging/community/release_text.py v4.2.0 --thanks thanks.md > notes.md

The news come from CHANGELOG.md, Russian first and English after it, as they are written there. A part "**Коротко**" /
"**Главное**" and "**In short**" / "**The main things**" at the start of a language (optionally after a single bold summary
line) is shown open, the rest is folded. A version with few news needs no such part and is shown whole. The window of an update in the app reads only the first 8192 characters, so both languages come before
the long lists. The line of links (the site, the bot, the channel, the videos) stands in every release before the thanks. Links into the repository are made whole: a relative one leads nowhere from the page of a release.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
from runpy import run_path

ROOT = Path(__file__).resolve().parents[2]
REPOSITORY = 'https://github.com/DavidVoitenko/proxy-workbench'
WEBSITE = 'https://proxyworkbench.com/'
BOT, CHANNEL = 'https://t.me/ProxyWorkbenchBot', 'https://t.me/ProxyWorkbench'
#: The links under every release: the site, the bot that sets things up, the channel with the news, the videos.
SOCIAL = (('YouTube', 'https://www.youtube.com/@ProxyWorkbench'), ('TikTok', 'https://www.tiktok.com/@proxyworkbench'),
          ('Instagram', 'https://www.instagram.com/proxyworkbench/'))
PICTURES = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/{tag}/docs/assets/readme/en/'
FEW = 8         # News that fit on the page without folding.
WORDS = dict(
    en=dict(short='In short', main='The main things', all='Everything new in {version}', new='What is new in {version}', get='Download', phone='Android 10 or later',
            arm='Mac with an Apple chip', intel='Mac with Intel', which='which file do I need?', page='download.html', iphone='iphone.html',
            bot='Set up with the Telegram bot', channel='News in the Telegram channel'),
    ru=dict(short='Коротко', main='Главное', all='Всё новое в {version}', new='Что нового в {version}', get='Скачать', phone='Android 10 и новее',
            arm='Mac с чипом Apple', intel='Mac с Intel', which='какой файл нужен мне?', page='download.ru.html', iphone='iphone.ru.html',
            bot='Настроить через бота в Telegram', channel='Новости в канале Telegram'))


def section(changelog, version):
    """What CHANGELOG.md says about this version."""
    found = re.search(rf'^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^<!-- end release notes -->|\Z)', changelog, re.S | re.M)
    return found[1].strip() if found else ''


def languages(text):
    """{'ru': ..., 'en': ...}. The Russian part stands first, the English one begins where no Russian line follows any more."""
    def russian(line):
        letters = re.sub(r'\]\([^)]*\)|`[^`]*`', '', line)
        return len(re.findall(r'[а-яё]', letters, re.I)) > len(re.findall(r'[a-z]', letters, re.I))
    lines = text.split('\n')
    last = max((number for number, line in enumerate(lines) if russian(line)), default=-1)
    return dict(ru='\n'.join(lines[:last + 1]).strip(), en='\n'.join(lines[last + 1:]).strip())


def whole(text, tag):
    """The same text with links that also work outside the repository."""
    return re.sub(r'\]\((?!https?://|#|mailto:)(?:\./)?([^)\s]+)\)', rf']({REPOSITORY}/blob/{tag}/\1)', text)


def news(text, words):
    """(what is open on the page, what is folded)"""
    heads = '|'.join(re.escape(words[key]) for key in ('short', 'main'))
    first = re.match(rf'(?:(\*\*[^\n]+\*\*)\n+)?\*\*(?:{heads})\*\*\n+(.*?)(?=\n\*\*|\Z)', text, re.S)
    if first:
        lead = first[1] + '\n\n' if first[1] else ''
        rest = text[first.end():].strip()
        return lead + first[2].strip(), rest
    return ('', text) if len(re.findall(r'^- ', text, re.M)) > FEW else (text, '')


def links():
    """One line of links for each language, the same under every release."""
    return '\n\n'.join(' · '.join([f'[Proxy Workbench]({WEBSITE})', f'[iPhone]({WEBSITE}{WORDS[code]["iphone"]})', f'[{WORDS[code]["bot"]}]({BOT})',
                                  f'[{WORDS[code]["channel"]}]({CHANNEL})', *(f'[{name}]({address})' for name, address in SOCIAL)]) for code in ('en', 'ru'))


def page(tag, changelog, strings, thanks=''):
    version, files = tag.removeprefix('v'), f'{REPOSITORY}/releases/download/{tag}/'
    parts = languages(section(changelog, version))
    opened, folded = [], []
    for code in ('en', 'ru'):
        words, own = WORDS[code], strings[code]
        get = ' · '.join(f'[{name}]({files}{file})' for name, file in (
            ('Windows', f'proxy-workbench-{version}-windows-x64-setup.exe'), (words['arm'], f'proxy-workbench-{version}-macos-arm64.dmg'),
            (words['intel'], f'proxy-workbench-{version}-macos-x86_64.dmg'), ('Linux', f'proxy-workbench-{version}-linux-x86_64.AppImage'),
            (words['phone'], f'workbench-vpn-{version}-android-arm64.apk')))
        short, rest = news(whole(parts[code], tag), words) if parts[code] else ('', '')
        block = [f'**{own["intro.line"]}** {own["intro.what"]}', f'**{words["get"]}:** {get} · [{words["which"]}]({WEBSITE}{words["page"]})']
        if short:
            block += [f'### {words["new"].format(version=version)}', short]
        opened.append('\n\n'.join(block))
        if rest:
            folded.append(f'<details>\n<summary><b>{words["all"].format(version=version)}</b></summary>\n\n{rest}\n\n</details>')
    place = PICTURES.format(tag=tag)
    pictures = f'<p align="center"><img src="{place}hero-dark.webp" alt="{strings["en"]["open.alt"]}" width="838"></p>'
    return '\n\n---\n\n'.join(part for part in (pictures + '\n\n' + opened[0], opened[1], '\n\n'.join(folded), links(), thanks.strip()) if part) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('tag', help='such as v4.2.0')
    parser.add_argument('--thanks', type=Path, help='the lines of thanks.py, put at the end')
    args = parser.parse_args(argv)
    load = run_path(str(ROOT / 'packaging/readme/build.py'))['load']
    thanks = args.thanks.read_text(encoding='utf-8') if args.thanks and args.thanks.is_file() else ''
    share = os.environ.get('PWB_ROLLOUT', '')
    if share and re.fullmatch(r'v[0-9]{1,9}(?:\.[0-9]{1,9}){2}', args.tag):
        if not re.fullmatch(r'stop|[1-9]|10', share):
            parser.error('Expected PWB_ROLLOUT of 1 to 10 or stop')
        print(f'<!-- pwb-rollout-v1 {args.tag} {share} -->')
    print(page(args.tag, (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8'), {code: load(f'{code}.yml') for code in WORDS}, thanks), end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
