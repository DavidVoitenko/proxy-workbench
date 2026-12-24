# Translate the Proxy Workbench interface

Start in the repository root with Python 3.11 or newer. The audit reads local files and uses only the Python standard library.

## The short way, in the browser

You need a GitHub account and nothing on your computer. This works for `uk`, `de`, `es`, `fr`, `pt`, `it`, `pl`, `tr`, `zh` and `ja`.

1. Open your [language file](../../proxy_workbench/ui/i18n) on GitHub and press the pencil. GitHub makes a copy of the project for you.
2. Find the words with Ctrl+F (⌘F on a Mac) and correct the text on the right side of the colon. Leave the name on the left, `{count}` and similar marks as they are.
3. Press **Commit changes**, then **Propose changes** and **Create pull request**. The tests start by themselves, and we look at the wording with you.

For one phrase, for English and for Russian the [form](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) is enough.

## Find a string

```sh
python packaging/locale_coverage.py --summary
python packaging/locale_coverage.py --language fr
```

Replace `fr` with your language code. The second command lists missing keys, mismatched placeholders, extra keys and duplicates. Use `--json` for machine-readable output. Omit `--language` to list all languages.

## Edit one dictionary

1. Find the key in `messages.en` in [app.js](../../proxy_workbench/ui/app.js). This is the reference. Russian lives in `messages.ru` in the same file. For `uk`, `de`, `es`, `fr`, `pt`, `it`, `pl`, `tr`, `zh` and `ja`, open the corresponding [language pack](../../proxy_workbench/ui/i18n), for example [fr.js](../../proxy_workbench/ui/i18n/fr.js).
2. Edit the existing value or add a missing line inside the dictionary. Use one quoted key and one quoted value per line. Keep the key, placeholders such as `{count}`, markup and keyboard shortcuts intact. You can move placeholders to fit the sentence. Escape an apostrophe in a single-quoted string with `\'`.
3. If you add a new interface key, add it to all 12 dictionaries. The app falls back to English for a missing key. A blank string can instead leave a control unlabeled.

## Verify the change

```sh
python packaging/locale_coverage.py --language fr --strict
python -m unittest -q tests.project.test_locale_coverage
node --check proxy_workbench/ui/i18n/fr.js
```

Check the file you changed, then select your language in the app and review the wording in context. Include the affected screen and key names in your pull request.

**Reading the numbers.** Coverage counts nonblank English keys present in each dictionary before fallback. The last duplicate declaration wins. Placeholder differences are reported separately. The audit cannot judge translation quality or cover labels defined directly in feature scripts such as `personal.js` and `issue-report.js`.

The strict command exits with status 1 when a translation is missing, blank, duplicated, extra or uses different placeholder names. The [regression test](../../tests/project/test_locale_coverage.py) applies the same checks to every shipped dictionary.

## Glossaries

Short per-language glossaries record the agreed wording for recurring terms:

- [中文（zh）](glossary/zh.md)

