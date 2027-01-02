# Desktop browser sources

The four largest browser scripts, HTML and CSS are assembled from the directories here.
The app loads the checked-in outputs under `proxy_workbench/ui/`. Source
users do not need a JavaScript build tool. The Python wheel and packaged
apps use those same outputs. The browser test suite exercises those exact
files.

| Entry | Where to edit |
| --- | --- |
| [app](app/entry.js) | Navigation, scan controls, results, jobs, diagnostics, [English](app/en.mjs) and [Russian](app/ru.mjs) |
| [app/all-tools.js](app/all-tools.js) | The page with all tools and the one index it shares with the finder |
| [app/help-tree-data.js](app/help-tree-data.js) | The help tree and the step for every message. After a change run `python packaging/help_tree.py --write`: it writes the same tree into the guides |
| [personal](personal/entry.js) | Personal accounts, checks, history and address families |
| [providers](providers/entry.js) | Quotas, invoices, home addresses and provider connections |
| [vpn-preview](vpn-preview/entry.js) | Device access, installed tunnels, routes, subscriptions and export |
| [index](index/entry.html) | Page sections and dialogs in document order |
| [style](style/entry.css) | CSS sections in cascade order |

## Edit and rebuild

1. Open the appropriate entry file. Its `@include` lines specify the
   source order and scope. For example, edit
   [installed-tunnels.js](vpn-preview/installed-tunnels.js) for the service
   panels. JavaScript files are parts of a classic script. They share exactly the
   surrounding function's variables. Keep declarations together and
   preserve setup order. An entry can include each sibling once.
2. Run the assembler from the repository root with Python 3.11 or later.

   ```sh
   python -I -B -S frontend/build.py --only vpn-preview --write
   python -I -B -S frontend/build.py --check
   ```

   Omit `--only` to rebuild all six outputs. The default action checks
   for differences without writing. Review any local changes to generated
   files before rebuilding. `--write` replaces stale outputs.
3. For messages, keep the same keys and placeholders in `app/en.mjs`,
   `app/ru.mjs` and the translated files in
   [ui/i18n](../proxy_workbench/ui/i18n). The two `// @catalog` directives
   insert the built-in objects in place. After a change of an English text
   run `python frontend/reserve_texts.py --write`: it puts the same words into
   the HTML, where they stand until the scripts run. The other 22 languages load
   separately. Keep every key, including unchanged product names and units.
   For packed dictionaries use `python packaging/i18n_split.py assemble
   CODE changes.json --keep-english-duplicates --format compressed`.
   The packed dictionaries keep their keys once, in `ui/i18n/keys.js`.
   After any change to them run the one command that rebuilds all twelve
   and `keys.js`, and commit the files together:

   ```sh
   python packaging/i18n_split.py share
   ```

   It reads packs in every earlier layout and gives the same texts and keys
   for the same input. `share --check` reports what is stale. When `git merge`
   stops at the packs, `python packaging/i18n_split.py share --merge` joins
   both sides key by key, whichever layout each has. It lists a text
   that both sides changed and then needs `--prefer ours` or
   `--prefer theirs`. Then `git add` the packs and `keys.js`. The other ten
   dictionaries have one key per line and merge as text.
   Check `python packaging/locale_coverage.py --strict --summary` and
   `python packaging/i18n_split.py size-report` after rebuilding.
4. Commit the source edits and their outputs together. CI checks the
   assembly, dictionaries and syntax. Use `git diff --stat` to spot a
   missing output. For other scripts, edit the original file under
   [ui](../proxy_workbench/ui) directly.

The assembler reads local UTF-8 text and normalizes line endings to LF.
It never executes source code, reads application data or prepares a release.

## Support e-mail

`frontend/contacts.json` holds the optional `"mail"` field for
"It did not work? Write to us". While it is `""`, e-mail is hidden on Desktop,
Android and the website.

To switch it on:

1. Set `"mail"` in `frontend/contacts.json` (for example,
   `"help@proxyworkbench.com"`).
2. Run `python -I -B -S frontend/build.py --write`. This updates
   `proxy_workbench/ui/app.js` and copies `contacts.json` to
   `docs/_data/contacts.json` for the website layouts (`doc.html` and
   `footer.html`). Android `build.sh` packs `contacts.json` directly into APK
   assets.
3. Run `python -m unittest tests.reports.test_write_to_us tests.web.test_project_desk`
   and the Android `SupportReportTest`.
