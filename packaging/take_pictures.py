"""Every picture of the program and of the phone app on the website, in the guides and in the README, in 24 languages.

    python packaging/take_pictures.py --start         take them all again from this commit, on machines of GitHub, and put them into docs/
    python packaging/take_pictures.py --run 123456    the same with a run that has been started before
    python packaging/take_pictures.py --screens F     take them on this computer. F has the raw screens of the phone, see phone.py
    python packaging/take_pictures.py --finish        only what follows from the pictures: small copies, sizes, links, README
    python packaging/take_pictures.py --check         name what is missing, too heavy or not in the language of its page

--start pushes this commit to the branch ci/pictures, which starts .github/workflows/pictures.yml: an emulator for the phone, then
three Macs for the computer, because their letters are the ones of the pictures so far. It takes about forty minutes and needs gh.
On a computer it takes one to two hours and needs Google Chrome, Playwright and Pillow.

The pictures are made by packaging/readme/demo (camera.py, pictures.py, scenes.py, phone.py) and native/android-vpn/tests/pictures.
All data in them is invented. Nothing is committed here.
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / 'packaging/readme/demo'
DOCS = ROOT / 'docs'
OPEN = DOCS / 'assets/screenshots/open'
SHOTS = DOCS / 'assets/screenshots/readme'
SCENES = DOCS / 'assets/readme'
#: The size of every picture of the guides, for _includes/img-dims.html: without it the text jumps when the picture arrives.
SIZES = DOCS / '_data/shots.json'
BRANCH, WORKFLOW = 'ci/pictures', 'pictures.yml'
#: All pictures of one language together, in bytes: the front page, the README and the guides.
HEAVY = 3_000_000
PHONE = ('android-on', 'android-countries', 'android-own-proxy')
#: A picture inside the text of a page. A link to a picture, as in press.ru.md, stays as it is.
SHOWN = re.compile(r'(!\[[^\]]*\]\(|<img src=")([^)"\s]*screenshots/open/)([\w-]+?)(?:\.[a-z]{2}(?:-[A-Z]{2})?)?\.webp')

sys.path.insert(0, str(DEMO))
import camera  # noqa: E402


def names():
    """Pictures of the guides, by the script that takes them."""
    import pictures
    return [*pictures.PICTURES, *PHONE]


def file_of(folder, name, code):
    return folder / (f'{name}.webp' if code == 'en' else f'{name}.{code}.webp')


def wanted():
    """Every picture and its language."""
    import scenes
    files = {}
    for code in camera.languages():
        files.update({file_of(OPEN, name, code): code for name in names()})
        files.update({file_of(SHOTS, name, code): code for name in ('android-on', 'android-film')})
        files.update({SCENES / code / f'{name}.webp': code for name in scenes.names()})
    return files


def webp_size(path):
    data = path.read_bytes()[:30]
    if data[12:16] == b'VP8 ':
        return [int.from_bytes(data[26:28], 'little') & 0x3fff, int.from_bytes(data[28:30], 'little') & 0x3fff]
    if data[12:16] == b'VP8L':
        bits = int.from_bytes(data[21:25], 'little')
        return [(bits & 0x3fff) + 1, (bits >> 14 & 0x3fff) + 1]
    return [int.from_bytes(data[24:27], 'little') + 1, int.from_bytes(data[27:30], 'little') + 1]


def sizes():
    return '{\n' + ',\n'.join(f'"{path.name}": {json.dumps(webp_size(path))}' for path in sorted(OPEN.glob('*.webp'))) + '\n}\n'


def pages():
    """The translated pages and guides: (path, language)."""
    for code in camera.languages():
        if code != 'en':
            yield from ((path, code) for path in sorted(DOCS.rglob(f'*.{code}.md')) if path.parent.name != 'readme')


def in_own_language(text, code):
    """The text of a page with the pictures of its language, where there are any."""
    def own(match):
        name = match[3] + f'.{code}.webp'
        return match[1] + match[2] + name if (OPEN / name).is_file() else match[0]
    return SHOWN.sub(own, text)


def run(*command, **more):
    return subprocess.run([str(part) for part in command], cwd=ROOT, check=True, **more)


def named():
    """Pictures that somebody has added by hand for a guide: no script takes them, and they stay as they are."""
    text = '\n'.join(path.read_text(encoding='utf-8') for path in DOCS.rglob('*.md'))
    return {OPEN / name for name in re.findall(r'screenshots/open/([\w.-]+\.webp)', text)}


def finish():
    """What follows from the pictures."""
    known, by_hand = set(wanted()), named()
    for folder in (OPEN, SHOTS, SCENES):
        for path in sorted(folder.rglob('*.webp')):
            if path not in known | by_hand:
                path.unlink()
                print('Nobody shows it any more:', path.relative_to(ROOT))
            elif path not in known:
                print('No script takes it:', path.relative_to(ROOT))
    SIZES.write_text(sizes(), encoding='utf-8', newline='\n')
    changed = 0
    for path, code in pages():
        old = path.read_text(encoding='utf-8')
        new = in_own_language(old, code)
        if new != old:
            path.write_text(new, encoding='utf-8', newline='\n')
            changed += 1
    print(f'Pages with pictures of their own language now: {changed}')
    run(sys.executable, 'packaging/site/pictures.py')
    run(sys.executable, 'packaging/readme/build.py')


def check():
    wrong, weight = [], {}
    for path, code in wanted().items():
        if not path.is_file():
            wrong.append(f'missing: {path.relative_to(ROOT)}')
        else:
            weight[code] = weight.get(code, 0) + path.stat().st_size
    wrong += [f'heavy: {code}, {size // 1024} KB' for code, size in weight.items() if size > HEAVY]
    if not SIZES.is_file() or SIZES.read_text(encoding='utf-8') != sizes():
        wrong.append(f'old: {SIZES.relative_to(ROOT)}')
    for path, code in pages():
        text = path.read_text(encoding='utf-8')
        if in_own_language(text, code) != text:
            wrong.append(f'in another language: a picture in {path.relative_to(ROOT)}')
    print('\n'.join(wrong) or f'All pictures are here, {sum(weight.values()) / 1e6:.1f} MB in {len(weight)} languages')
    return 1 if wrong else 0


def computer(codes, jobs):
    """The pictures of the program on a computer. Those of the phone must be there, the large pictures show both."""
    import pictures
    import scenes
    pictures.main(['--jobs', str(jobs), '--languages', *codes])
    scenes.main(['--jobs', str(jobs), *codes])


def gh(*command):
    """Ask GitHub. A broken line gets another try, and a used up limit of requests is over within an hour."""
    for attempt in range(25):
        try:
            return subprocess.run(['gh', *map(str, command)], cwd=ROOT, check=True, capture_output=True, text=True, timeout=60).stdout.strip()
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            said = str(getattr(error, 'stderr', '') or error).strip()
            limited = 'rate limit' in said
            if attempt == 24 or attempt >= 4 and not limited:
                raise SystemExit(f'gh {command[0]}: {said}')
            if limited:
                print(time.strftime('%H:%M'), 'GitHub takes no more requests for now, the next one follows in five minutes', flush=True)
            time.sleep(300 if limited else 10)


def start():
    """Begin a run with this commit and return its number."""
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()
    if subprocess.run(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip():
        print('There are changes without a commit. The pictures will not have them.')
    run('git', 'push', '--force', 'origin', f'{commit}:refs/heads/{BRANCH}')
    for _ in range(30):
        time.sleep(5)
        found = json.loads(gh('run', 'list', '--workflow', WORKFLOW, '--commit', commit, '--limit', '1', '--json', 'databaseId'))
        if found:
            return found[0]['databaseId']
    raise SystemExit('The run did not begin')


def fetch(number):
    """Wait for a run and put its pictures into docs/."""
    while True:
        state = json.loads(gh('run', 'view', number, '--json', 'status,conclusion,jobs'))
        print(time.strftime('%H:%M'), ' · '.join(f"{job['name']}: {job['conclusion'] or job['status']}" for job in state['jobs']), flush=True)
        if state['status'] == 'completed':
            break
        time.sleep(120)
    if state['conclusion'] != 'success':
        raise SystemExit(f'Run {number} ended with {state["conclusion"]}. Look at it: gh run view {number} --log-failed')
    with tempfile.TemporaryDirectory() as folder:
        for last in (False, False, True):
            try:
                subprocess.run(['gh', 'run', 'download', str(number), '--dir', folder, '--pattern', 'pictures-*'], cwd=ROOT, check=True, timeout=1800)
                break
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                if last:
                    raise
                shutil.rmtree(folder)
                Path(folder).mkdir()
                time.sleep(300)
        count = 0
        for part in sorted(Path(folder).iterdir()):
            for path in sorted(part.rglob('*.webp')):
                target = DOCS / 'assets' / path.relative_to(part)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
                count += 1
    print(f'{count} pictures from the run {number}')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument('--start', action='store_true')
    what.add_argument('--run', type=int)
    what.add_argument('--screens', type=Path)
    what.add_argument('--finish', action='store_true')
    what.add_argument('--check', action='store_true')
    what.add_argument('--part', help=argparse.SUPPRESS)      # 2/3: on one of three machines, without what follows
    parser.add_argument('--jobs', type=int, default=4, help='browsers at the same time')
    args = parser.parse_args(argv)
    codes = camera.languages()
    if args.check:
        return check()
    if args.part:
        number, _, all_parts = args.part.partition('/')
        computer(codes[int(number) - 1::int(all_parts)], args.jobs)
        return 0
    if args.screens:
        import phone
        run(sys.executable, DEMO / 'build.py')
        phone.main([str(args.screens)])
        computer(codes, args.jobs)
    elif not args.finish:
        fetch(start() if args.start else args.run)
    finish()
    return check()


if __name__ == '__main__':
    sys.exit(main())
