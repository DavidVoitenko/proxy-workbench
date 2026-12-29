"""Texts for the forms of the extension stores: check them, write answers.md and put together a folder for sending.

    python3 packaging/stores/forms.py                      # check forms.json and write the three answers.md
    python3 packaging/stores/forms.py --ready dist/stores  # also a folder with packages, pictures and a page with copy buttons

forms.json is the only place to change a text. Nothing here opens the network or sends anything to a store.
"""
from __future__ import annotations

import argparse
import html
import importlib.util
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

# Our name of the store: its folder here, the browser whose manifest it takes, the name people see.
STORES = {
    'chrome': ('chrome-web-store', 'chrome', 'Chrome Web Store'),
    'edge': ('edge-addons', 'chrome', 'Microsoft Edge Add-ons'),
    'firefox': ('firefox-addons', 'firefox', 'Firefox Add-ons (AMO)'),
}
SHOTS = tuple(f'shot-{name}-1280x800.png' for name in
              ('01-connected', '02-countries', '03-site-rules', '04-own-proxy', '05-gateway-privacy'))
PICTURES = {
    'chrome': ('icon-128.png', *SHOTS, 'promo-small-440x280.png', 'promo-marquee-1400x560.png'),
    'edge': ('logo-300.png', *SHOTS, 'promo-small-440x280.png', 'promo-marquee-1400x560.png'),
    'firefox': SHOTS,
}
SUMMARY = {'chrome': 'short_description', 'edge': 'short_description', 'firefox': 'summary'}


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f'Cannot load {path}')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


def load() -> dict:
    return _json(HERE / 'forms.json')


def manifest(browser: str) -> dict:
    return _json(ROOT / 'extensions' / 'browser' / f'manifest.{browser}.json')


def asked(browser: str) -> tuple[list[str], list[str]]:
    """What the manifest asks for: names of permissions and addresses, required ones first."""
    doc = manifest(browser)
    every = [*doc['permissions'], *doc.get('optional_permissions', []), *doc.get('host_permissions', []),
             *doc.get('optional_host_permissions', [])]
    hosts = [item for item in every if '://' in item or item == '<all_urls>']
    return [item for item in every if item not in hosts], hosts


def check(forms: dict | None = None) -> list[str]:
    forms = forms or load()
    errors: list[str] = []
    for store, (_, browser, _) in STORES.items():
        names, hosts = asked(browser)
        written = {name for name, texts in forms['permissions'].items() if browser in texts}
        for name in sorted(set(names) - written):
            errors.append(f'{store}: the manifest asks for {name}, forms.json has no reason for it')
        for name in sorted(written - set(names)):
            errors.append(f'{store}: forms.json explains {name}, the manifest does not ask for it')
        for host in sorted(set(hosts) ^ set(forms['hosts'][browser])):
            errors.append(f'{store}: {host} is only in one of forms.json and the manifest')
        limits = forms['limits'][store]
        for label, limit, text in _fields(forms, store):
            if limit and len(text) > limits[limit]:
                errors.append(f'{store}: "{label}" has {len(text)} characters, the form takes {limits[limit]}')
    for name in [*forms['permissions'], *{host for browser in ('chrome', 'firefox') for host in forms['hosts'][browser]}]:
        if not (forms['permissions'].get(name) or {'ru': forms['hosts']['ru'].get(name)}).get('ru'):
            errors.append(f'{name}: no Russian meaning')
    if '\u2014' in json.dumps(forms, ensure_ascii=False):
        errors.append('forms.json contains an em-dash')
    return errors


def _hosts_text(forms: dict, browser: str) -> str:
    """The Chrome and Edge forms have one field for all addresses."""
    return '\n\n'.join(f'{host}: {text}' for host, text in forms['hosts'][browser].items())


def _fields(forms: dict, store: str) -> list[tuple[str, str, str]]:
    """The English texts of one form in its order: label, name of the limit, text."""
    browser = STORES[store][1]
    names, _ = asked(browser)
    reasons = [(f'{name} justification', 'permission', forms['permissions'][name][browser])
               for name in names if browser in forms['permissions'].get(name, {})]
    if store == 'firefox':
        return [('Privacy policy', '', forms['privacy_text']), ('Notes to Reviewer', 'notes', forms['notes'][store])]
    return [
        ('Single purpose description', 'purpose', forms['purpose']['en']),
        *reasons,
        ('Host permission justification', 'permission', _hosts_text(forms, browser)),
        ('Test instructions (optional)' if store == 'chrome' else 'Notes for certification', 'notes', forms['notes'][store]),
    ]


def answers(store: str, forms: dict | None = None) -> str:
    """answers.md of one store: what to paste in English and what it means in Russian."""
    forms = forms or load()
    folder, browser, title = STORES[store]
    names, hosts = asked(browser)
    optional = {*manifest(browser).get('optional_permissions', []), *manifest(browser).get('optional_host_permissions', [])}
    links = forms['links']
    out = [
        f'# {title}: ответы для формы', '',
        '<!-- Written by packaging/stores/forms.py from forms.json. Change the texts there. -->', '',
        'Английский текст вставляйте в форму как есть. Русский объясняет, что вы вставляете.', '',
        f'- Архив: `packaging/stores/packages/proxy-workbench-extension-{browser}-store.zip`',
        f'- Категория: {forms["category"][store]}',
        f'- Сайт: {links["homepage"]}',
        f'- Поддержка: {links["support"]}',
        f'- Почта, которую видят люди: {links["contact"]}',
        f'- Политика конфиденциальности: {links["privacy"]}',
    ]
    if store == 'firefox':
        out.append(f'- Лицензия: {forms["license"]}')
    out += ['', '## Зачем нужно каждое право', '', '| Право | Когда спрашивается | Зачем |', '| --- | --- | --- |']
    for name in [*names, *hosts]:
        meaning = forms['permissions'][name]['ru'] if name in forms['permissions'] else forms['hosts']['ru'][name]
        out.append(f'| `{name}` | {"По кнопке" if name in optional else "При установке"} | {meaning} |')
    out += ['', '## Тексты для полей', '']
    for label, _, text in _fields(forms, store):
        out += [f'### {label}', '', '```text', text, '```', '']
    if store == 'firefox':
        out += [
            '## Права и данные', '',
            'Отдельных полей для прав у Mozilla нет. Объяснение `<all_urls>` уже стоит в заметке для проверяющего.', '',
            'В архиве записано `data_collection_permissions: {"required": ["none"]}`: расширение ничего не отправляет проекту. '
            'Трафик к выбранному прокси отправляет сам браузер, об этом сказано в окне расширения, в описании и в заметке. '
            'Если проверяющий попросит указать `browsingActivity`, замените значение в `packaging/build_extension.py` '
            'и соберите архив снова.', '',
            'На вопрос об исходном коде ответьте **No**: файлы в архиве не сжаты и не собраны программой.', '',
        ]
    else:
        out += [
            '## Удалённый код', '', f'Выберите **{forms["remote_code"]["answer"]}**. {forms["remote_code"]["ru"]}', '',
            '## Какие данные отметить', '', f'Вопрос формы: {forms["data"]["question"]}', '',
            '| Пункт | Отметить | Почему |', '| --- | --- | --- |',
        ]
        for name, (yes, why) in forms['data']['types'].items():
            out.append(f'| {name} | {"**да**" if yes else "нет"} | {why} |')
        out += [
            '', 'Правила Google требуют назвать и те данные, которые не покидают браузер (вопрос 3 в User Data FAQ). '
            'Похожие расширения, например FoxyProxy, пишут, что ничего не собирают. Отметить три пункта безопаснее: '
            'за неполный ответ расширение могут снять. Решаете вы, потому что подтверждение даёте вы.', '',
            'Ниже отметьте все три подтверждения:', '',
            *(f'- {line}' for line in forms['data']['certify']), '',
        ]
    out += ['Если что-то не сработало, спросите ИИ или напишите проекту.', '']
    return '\n'.join(out)


def write_answers() -> list[str]:
    forms = load()
    for store, (folder, _, _) in STORES.items():
        (HERE / folder / 'answers.md').write_text(answers(store, forms), encoding='utf-8')
    return [folder for folder, _, _ in STORES.values()]


_PAGE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Отправка расширения в магазины</title>
<style>
:root{color-scheme:light dark}body{font:16px/1.5 system-ui,sans-serif;max-width:900px;margin:0 auto;padding:24px}
nav{position:sticky;top:0;background:Canvas;padding:8px 0;border-bottom:1px solid GrayText}nav a{margin-right:18px}
textarea{width:100%%;box-sizing:border-box;font:14px/1.45 ui-monospace,monospace;padding:8px}
button{font:inherit;padding:4px 14px;margin:4px 0 18px;cursor:pointer}summary{cursor:pointer;padding:6px 0}
img{max-width:220px;margin:6px;vertical-align:top}h1,h2{line-height:1.2}h2{margin-top:48px}li{margin:4px 0}small{opacity:.75}
</style></head><body>
<h1>Отправка расширения в магазины</h1>
<p>Эта страница лежит на вашем компьютере и ничего не отправляет. Кнопка «Скопировать» кладёт текст в буфер.
Порядок действий описан в файле STORES.md и в <code>steps.ru.md</code> каждого магазина.</p>
<nav>%(nav)s</nav>
%(body)s
<script>
document.addEventListener('click', async (event) => {
  const button = event.target.closest('button[data-copy]');
  if (!button) return;
  const area = document.getElementById(button.dataset.copy);
  area.select();
  try { await navigator.clipboard.writeText(area.value); } catch (_) { document.execCommand('copy'); }
  button.textContent = 'Скопировано';
  setTimeout(() => { button.textContent = 'Скопировать'; }, 1500);
});
</script></body></html>
"""


def write_ready(out: Path) -> Path:
    """One folder per store with everything to upload, and index.html to copy the texts from."""
    forms = load()
    lint = _load_module('_pwb_lint_extension', HERE / 'lint_extension.py')
    out.mkdir(parents=True, exist_ok=True)
    body: list[str] = []
    count = 0

    def field(label: str, text: str, note: str = '') -> str:
        nonlocal count
        count += 1
        rows = min(14, max(2, len(text) // 95 + text.count('\n') + 1))
        return (f'<p><label for="t{count}"><b>{html.escape(label)}</b></label> <small>{html.escape(note)}</small></p>'
                f'<textarea id="t{count}" rows="{rows}" readonly dir="auto">{html.escape(text)}</textarea>'
                f'<button type="button" data-copy="t{count}">Скопировать</button>')

    for store, (folder, browser, title) in STORES.items():
        here = out / store
        (here / 'texts').mkdir(parents=True, exist_ok=True)
        package = HERE / 'packages' / f'proxy-workbench-extension-{browser}-store.zip'
        report = lint.lint_archive(package, target=browser, store=True)
        if not report['ok']:
            raise ValueError(f'{package.name}: ' + '; '.join(report['errors']))
        shutil.copyfile(package, here / package.name)
        for name in PICTURES[store]:
            shutil.copyfile(HERE / 'assets' / 'extension' / name, here / name)
        (here / 'ru').mkdir(exist_ok=True)
        for name in SHOTS:
            shutil.copyfile(HERE / 'assets' / 'extension' / 'ru' / name, here / 'ru' / name)
        (here / 'answers.md').write_text(answers(store, forms), encoding='utf-8')
        body.append(f'<h2 id="{store}">{html.escape(title)}</h2><p>Файл: <a href="{store}/{package.name}">{package.name}</a></p>')
        body.append(''.join(f'<a href="{store}/{name}"><img src="{store}/{name}" alt="{name}"></a>' for name in PICTURES[store]))
        body.append(f'<p>Снимки на русском: папка <a href="{store}/ru/">{store}/ru</a>.</p>')
        links = forms['links']
        body.append('<ul>' + ''.join(f'<li>{label}: {html.escape(value)}</li>' for label, value in (
            ('Категория', forms['category'][store]), ('Сайт', links['homepage']), ('Поддержка', links['support']),
            ('Почта для людей', links['contact']), ('Политика', links['privacy']),
            *([('Лицензия', forms['license'])] if store == 'firefox' else []))) + '</ul>')
        if store != 'firefox':
            ticks = [name for name, (yes, _) in forms['data']['types'].items() if yes]
            body.append(f'<p>Удалённый код: <b>{forms["remote_code"]["answer"]}</b>.<br>Данные, отметить: <b>{", ".join(ticks)}</b>. '
                        'Почему так, сказано в answers.md. Все три подтверждения ниже тоже отметить.</p>')
        body += [field(label, text) for label, _, text in _fields(forms, store)]
        entries = _json(HERE / folder / 'listings.json')
        shown = {code: entry for code, entry in entries.items() if entry['store_language']}
        body.append(f'<h3>Описания: {len(shown)} языков</h3>')
        for code, entry in shown.items():
            summary = entry[SUMMARY[store]]
            terms = ', '.join(entry.get('search_terms', []))
            (here / 'texts' / f'{entry["store_language"]}.txt').write_text(
                '\n\n'.join(part for part in (entry['title'], summary, entry['description'], terms) if part) + '\n', encoding='utf-8')
            body.append(f'<details{" open" if code == "en" else ""}><summary>{html.escape(entry["store_language"])}</summary>'
                        + field('Краткое описание', summary, 'берётся из архива, вставлять не нужно' if store != 'firefox' else 'Summary')
                        + field('Описание', entry['description'])
                        + (field('Search terms', terms, 'каждое слово отдельно') if terms else '') + '</details>')
    page = out / 'index.html'
    nav = ''.join(f'<a href="#{store}">{html.escape(title)}</a>' for store, (_, _, title) in STORES.items())
    page.write_text(_PAGE % {'nav': nav, 'body': '\n'.join(body)}, encoding='utf-8')
    return page


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Check the form texts and prepare a folder for the extension stores.')
    parser.add_argument('--ready', type=Path, help='Also write a folder with packages, pictures and a page with copy buttons.')
    args = parser.parse_args(argv)
    errors = check()
    if errors:
        sys.stderr.write('\n'.join(errors) + '\n')
        return 1
    report = {'ok': True, 'answers': write_answers()}
    if args.ready:
        report['page'] = str(write_ready(args.ready))
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
