# Translate the Proxy Workbench interface

Start in the repository root with Python 3.11 or newer. The audit reads local files and uses only the Python standard library.

## Find a string

```sh
python packaging/locale_coverage.py --summary
python packaging/locale_coverage.py --language fr
```

Replace `fr` with your language code. The second command lists missing keys, mismatched placeholders, extra keys and duplicates. Use `--json` for machine-readable output. Omit `--language` to list all languages.

## Edit one dictionary

1. Find the key in `messages.en` in [app.js](../proxy_workbench/ui/app.js). This is the reference. Russian lives in `messages.ru` in the same file. For `uk`, `de`, `es`, `fr`, `pt`, `it`, `pl`, `tr`, `zh` and `ja`, open the corresponding [language pack](../proxy_workbench/ui/i18n/), for example [fr.js](../proxy_workbench/ui/i18n/fr.js).
2. Edit the existing value or add a missing line inside the dictionary. Use one quoted key and one quoted value per line. Keep the key, placeholders such as `{count}`, markup and keyboard shortcuts intact. You can move placeholders to fit the sentence. Escape an apostrophe in a single-quoted string with `\'`.
3. If you add a new interface key, add it to all 12 dictionaries. The app falls back to English for a missing key. A blank string can instead leave a control unlabeled.

## Verify the change

```sh
python packaging/locale_coverage.py --language fr --strict
python -m unittest -q tests.test_locale_coverage
node --check proxy_workbench/ui/i18n/fr.js
```

Check the file you changed, then select your language in the app and review the wording in context. Include the affected screen and key names in your pull request.

**Reading the numbers.** Coverage counts nonblank English keys present in each dictionary before fallback. The last duplicate declaration wins. Placeholder differences are reported separately. The audit cannot judge translation quality or cover labels defined directly in feature scripts such as `personal.js` and `issue-report.js`.

The strict command exits with status 1 for any missing, blank or extra keys or placeholder differences. Existing gaps can keep it red after a useful fix. The regular regression test allows [specific existing gaps](../tests/test_locale_coverage.py) and rejects new ones. Remove a shared exception when every affected pack has caught up.
