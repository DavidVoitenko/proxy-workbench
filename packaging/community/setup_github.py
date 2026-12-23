"""Bring the page of the project on GitHub in line with the files of this folder.

    python packaging/community/setup_github.py                       what is missing or different, changes nothing
    python packaging/community/setup_github.py labels --apply        labels.json
    python packaging/community/setup_github.py discussions --apply   discussions.md
    python packaging/community/setup_github.py tasks --limit 8 --apply   first-tasks.md, one issue for each

Without --apply every command only shows what it would do. Nothing is written twice: a label, a post or a task
that exists already, open or closed, is left alone. Everything is written in the name of the person who is signed
in to the program `gh`, slowly, because GitHub asks for pauses between new pages.

GitHub has no way for a program to create or rename a category of Discussions, to pin a post there or to store saved
replies. The first command lists these steps, and a person does them in the browser.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
OWNER, NAME = 'DavidVoitenko', 'proxy-workbench'
REPOSITORY = f'https://github.com/{OWNER}/{NAME}'
TAKE = f'''
---

**Would you like to take it?** Write a comment, and the task is yours. How to begin: [CONTRIBUTING.md]({REPOSITORY}/blob/main/CONTRIBUTING.md#your-first-pull-request). Is it your first pull request ever? Ask anything, here in the task. English or Russian, both are fine.
Everybody whose change is merged is named in the text of the next version and on the front page of the project.
'''
#: GitHub: at least one second between requests that create something, and fewer than 80 in a minute.
PAUSE = 4


def gh(*args, body=None):
    """One call of `gh api`, with the JSON body on the standard input."""
    command = ['gh', 'api', *args, *(('--input', '-') if body is not None else ())]
    done = subprocess.run(command, input=None if body is None else json.dumps(body), capture_output=True, text=True,
                          encoding='utf-8', timeout=60)
    if done.returncode:
        raise SystemExit(f'gh: {done.stderr.strip()[:400]}')
    return done.stdout


def pages(path):
    """All rows of a list, page after page."""
    text = gh('--paginate', '--jq', '.[]', f'repos/{OWNER}/{NAME}/{path}')
    decoder, rows, at = json.JSONDecoder(), [], 0
    while at < len(text):
        row, at = decoder.raw_decode(text, at)
        rows.append(row)
        at += len(text[at:]) - len(text[at:].lstrip())
    return rows


def ask(query, **variables):
    return json.loads(gh('graphql', body=dict(query=query, variables=variables)))['data']


# --- the files ------------------------------------------------------------------------------------

def sections(name):
    """[(title, text)] of the parts of a Markdown file that begin with "## "."""
    parts = re.split(r'^## (.+)\n', (HERE / name).read_text(encoding='utf-8'), flags=re.MULTILINE)
    return [(title.strip(), text.strip() + '\n') for title, text in zip(parts[1::2], parts[2::2])]


def tasks():
    """[{title, labels, body}] of first-tasks.md."""
    found = []
    for title, text in sections('first-tasks.md'):
        head, _, body = text.partition('\n')
        labels = [label.strip() for label in head.removeprefix('labels:').split(',')]
        found.append(dict(title=title, labels=['good first issue', *labels], body=body.strip() + '\n' + TAKE))
    return found


def posts():
    """[(category, title or number, text)] of discussions.md."""
    return [(*title.split(': ', 1), text) for title, text in sections('discussions.md')]


def table(name):
    return json.loads((HERE / name).read_text(encoding='utf-8'))


# --- what GitHub has ------------------------------------------------------------------------------

def forum():
    data = ask('''query($owner: String!, $name: String!) { repository(owner: $owner, name: $name) { id
        discussionCategories(first: 25) { nodes { id slug name description } }
        discussions(first: 100) { nodes { id number title body category { slug } } } } }''', owner=OWNER, name=NAME)
    return data['repository']


# --- the commands ---------------------------------------------------------------------------------

def labels(apply):
    there = {row['name'].lower(): row for row in pages('labels')}
    for name, (color, words) in table('labels.json').items():
        have, want = there.get(name.lower()), dict(color=color, description=words)
        if have and (have['color'], have['description']) == (color, words):
            continue
        print(f'{"change" if have else "add"} the label "{name}"')
        if apply:
            path = f'repos/{OWNER}/{NAME}/labels'
            if have:
                gh('-X', 'PATCH', f'{path}/{name.replace(" ", "%20")}', body=want)
            else:
                gh('-X', 'POST', path, body=dict(want, name=name))
            time.sleep(PAUSE)


def discussions(apply):
    page = forum()
    categories = {row['slug']: row for row in page['discussionCategories']['nodes']}
    for slug, wanted in table('categories.json').items():
        have = categories.get(slug)
        if not have:
            print(f'BY HAND: create the category "{wanted["name"]}" {wanted["emoji"]}, format "{wanted["format"]}", '
                  f'description "{wanted["description"]}"')
        elif have['description'] != wanted['description']:
            print(f'BY HAND: give the category "{wanted["name"]}" the description "{wanted["description"]}"')
    published = {row['tag_name'] for row in pages('releases?per_page=100') if not row['draft']}
    for slug, title, text in posts():
        if title.startswith('#'):
            have = next((row for row in page['discussions']['nodes'] if row['number'] == int(title[1:])), None)
            if have is None or have['body'].replace('\r\n', '\n').strip() == text.strip():
                continue
            print(f'replace the text of {title}, "{have["title"]}"')
            if apply:
                ask('mutation($id: ID!, $body: String!) { updateDiscussion(input: {discussionId: $id, body: $body}) '
                    '{ discussion { url } } }', id=have['id'], body=text)
        elif any(row['title'] == title for row in page['discussions']['nodes']):
            continue
        elif slug == 'announcements' and not set(re.findall(r'/releases/tag/(v[\d.]+)\)', text)) <= published:
            print(f'later, when the version is published: "{title}"')
            continue
        elif slug not in categories:
            print(f'later, when the category exists: "{title}"')
            continue
        else:
            print(f'open "{title}" in {categories[slug]["name"]}')
            if apply:
                made = ask('''mutation($repository: ID!, $category: ID!, $title: String!, $body: String!) {
                    createDiscussion(input: {repositoryId: $repository, categoryId: $category, title: $title, body: $body})
                    { discussion { url } } }''', repository=page['id'], category=categories[slug]['id'], title=title, body=text)
                print(' ', made['createDiscussion']['discussion']['url'])
        if apply:
            time.sleep(PAUSE)
    print('BY HAND: pin the welcome post #82 (open it, "Pin discussion" on the right). See saved-replies.md too.')


def first_tasks(apply, limit=None):
    there = {row['title'].strip().lower() for row in pages('issues?state=all&per_page=100')}
    left = [task for task in tasks() if task['title'].lower() not in there]
    for task in left[:limit]:
        print(f'open the task "{task["title"]}" [{", ".join(task["labels"])}]')
        if apply:
            print(' ', json.loads(gh('-X', 'POST', f'repos/{OWNER}/{NAME}/issues', body=task))['html_url'])
            time.sleep(PAUSE)
    print(f'{len(left[:limit])} of {len(left)} that do not exist yet')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('what', nargs='?', choices=('all', 'labels', 'discussions', 'tasks'), default='all')
    parser.add_argument('--apply', action='store_true', help='write to GitHub in your name')
    parser.add_argument('--limit', type=int, help='tasks: open only so many')
    args = parser.parse_args(argv)
    if args.what == 'all' and args.apply:
        parser.error('name one part to write: labels, discussions or tasks')
    if args.what in ('all', 'labels'):
        labels(args.apply)
    if args.what in ('all', 'discussions'):
        discussions(args.apply)
    if args.what in ('all', 'tasks'):
        first_tasks(args.apply, args.limit)
    if not args.apply:
        print('Nothing was changed. Add --apply to write.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
