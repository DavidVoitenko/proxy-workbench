"""Name the people who have helped: in the text of a release and on the front page.

    python packaging/community/thanks.py release v4.0.0     two or three lines for the text of the release
    python packaging/community/thanks.py people --write     packaging/readme/people.json for the pictures in the README

The names come from the commits between two releases: the author, everybody in a line "Co-authored-by", and whoever
opened the pull request that was merged. GitHub knows an author only by the address in the commit, and not everybody
has the address of the account there. Programs and the owner of the project are left out. Somebody who helped without a commit is added to people.json by hand and
stays there. Somebody who does not want to be shown is put under "hidden" there and is named nowhere.
Needs `gh` and a token that may read the repository, nothing more.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from setup_github import NAME, OWNER, gh, pages

PEOPLE = ROOT / 'packaging' / 'readme' / 'people.json'
#: Programs that sign commits as if they were people.
PROGRAMS = {OWNER.lower(), 'claude', 'codex', 'copilot', 'cursoragent', 'web-flow', 'actions-user', 'ghost'}
SIGNED = re.compile(r'^co-authored-by:.*<(?:\d+\+)?([a-z\d](?:[a-z\d-]*[a-z\d])?)@users\.noreply\.github\.com>', re.I | re.M)


def person(login):
    return bool(login) and login.lower() not in PROGRAMS and not login.lower().endswith(('[bot]', '-bot'))


def merged():
    """{the commit of the merge: the account that opened the pull request}"""
    return {row['merge_commit_sha']: row['user'] for row in pages('pulls?state=closed&per_page=100') if row['merged_at'] and row['user']}


def names(commits, hidden=(), pulls=None):
    """The logins behind the commits, everybody once, in the order in which they appear."""
    found = {}
    for commit in commits:
        author = commit.get('author') or {}
        if author.get('type') != 'Bot':
            found.setdefault((author.get('login') or '').lower(), author.get('login'))
        for login in SIGNED.findall(commit['commit']['message']):
            found.setdefault(login.lower(), login)
        sender = (pulls or {}).get(commit.get('sha')) or {}
        if sender.get('type') != 'Bot':
            found.setdefault((sender.get('login') or '').lower(), sender.get('login'))
    away = {login.lower() for login in hidden}
    return [login for low, login in found.items() if person(login) and low not in away]


def text(people, newcomers):
    """The lines for the release. Nobody besides the owner: no lines at all."""
    if not people:
        return ''
    def list_of(logins):
        return ', '.join(f'@{login}' for login in logins)

    lines = ['### Thanks / Спасибо', '',
             f'This version has the work of these people in it. В этой версии есть работа этих людей: {list_of(people)}.']
    if len(newcomers) == len(people):
        lines[-1] += ' For all of them it is the first time: welcome! Для всех это первый раз: добро пожаловать!'
    elif newcomers:
        lines += ['', f'For the first time / Впервые: {list_of(newcomers)}. Welcome! Добро пожаловать!']
    return '\n'.join(['', *lines, ''])


def before(tag, releases):
    """The newest published version that is older than `tag`. Test versions do not count."""
    def number(name):
        match = re.fullmatch(r'v(\d+)\.(\d+)\.(\d+)', name)
        return match and tuple(map(int, match.groups()))

    known = [(number(row['tag_name']), row) for row in releases if not row['draft'] and not row['prerelease']]
    older = [(version, row) for version, row in known if version and number(tag) and version < number(tag)]
    return max(older, key=lambda pair: pair[0])[1] if older else None


def release(tag, commit, hidden):
    last = before(tag, pages('releases?per_page=100'))
    if last is None:
        return ''
    commits = [row for page in range(1, 21)
               for row in json.loads(gh(f'repos/{OWNER}/{NAME}/compare/{last["tag_name"]}...{commit}?per_page=100&page={page}'))['commits']]
    pulls = merged()
    people = names(commits, hidden, pulls)
    known = {login.lower() for login in names(pages(f'commits?sha={last["tag_name"]}&per_page=100'), (), pulls)} if people else set()
    return text(people, [login for login in people if login.lower() not in known])


def refreshed(book, contributors):
    """people.json with the new names at the end. Nobody is taken out: a name written by hand stays."""
    away = {login.lower() for login in book['hidden']}
    there = {row['id'] for row in book['people']}
    new = {row['id']: dict(login=row['login'], id=row['id']) for row in contributors
           if row.get('type') != 'Bot' and person(row.get('login')) and row['id'] not in there}.values()
    return dict(hidden=book['hidden'], people=[row for row in [*book['people'], *new] if row['login'].lower() not in away])


def written(book):
    rows = ',\n'.join(f'  {json.dumps(row)}' for row in book['people'])
    return f'{{\n "hidden": {json.dumps(book["hidden"])},\n "people": [\n{rows}\n ]\n}}\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('what', choices=('release', 'people'))
    parser.add_argument('tag', nargs='?', help='release: the tag, such as v4.0.0')
    parser.add_argument('--commit', help='release: the commit, when the tag does not exist yet')
    parser.add_argument('--write', action='store_true', help='people: write the file')
    args = parser.parse_args(argv)
    if (args.what == 'release') != bool(args.tag):
        parser.error('release needs a tag, people takes none')
    book = json.loads(PEOPLE.read_text(encoding='utf-8'))
    if args.what == 'release':
        print(release(args.tag, args.commit or args.tag, book['hidden']), end='')
        return 0
    result = written(refreshed(book, [*pages('contributors?per_page=100'), *merged().values()]))
    if args.write:
        PEOPLE.write_text(result, encoding='utf-8', newline='\n')
    else:
        print(result, end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
