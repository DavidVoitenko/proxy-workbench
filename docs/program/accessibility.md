# Desktop accessibility checks

[Русский](accessibility.ru.md)

Two kinds of checks: real screen readers that go through the page, and an
automated audit of every important view.

## Real screen readers

Every night [NVDA](https://www.nvaccess.org) with Chrome on Windows and
VoiceOver with Safari on macOS go the same way with real keys: the first
start, the page **Internet**, **Connect**, another country, a network that
closes every server, **Try again** and **Disconnect**. They do this in
English and in Russian. The page is the real one, the connection is made up.

The check compares what was spoken with the texts of the app. An
announcement that is missing fails it, and so does one that is read twice.
The job **Screen reader** of [Native checks](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/native-checks.yml)
keeps everything that was heard in the file `heard.md`.

The same way runs in Chrome without a window in every change:

```sh
PROXY_WORKBENCH_TEST_CHROME=1 python -m unittest tests.web.test_spoken_way
```

This does not replace people. Do you use the app with a screen reader?
[Tell us](https://github.com/DavidVoitenko/proxy-workbench/discussions) what
is missing or in the way.

## What the readers have found

- At the moment of the connection VoiceOver said **Not connected**: inside of
  a heading it reads the words that stood there before. The state now has a
  place of its own for the readers, and the map of ideas on the site too.
- **Connected** was read three times in a row. Now it is read once.
- The button **Disconnect** was also called pressed, as if the connection
  were already off. Now only its word is read.
- When a connection broke, the button with the focus disappeared and the next
  Tab began at the top of the page. Now the focus is on **Try again**.
- The link with the logo had no name.

## The automated audit

Run the audit from the repository root in an environment with the project
dependencies, Playwright for Python and Google Chrome. The audit uses
`axe.min.js` from the npm package `axe-core@4.14.1`. Supply a verified
local copy of the file. The runner checks its SHA-256 before launching
Chrome.

```text
29348999450cdf2849a8e70b7912fc2da85a849da39c0d0d5394f51d4a9ed95c
```

## Run the audit

```sh
python -B packaging/verify_accessibility.py --axe /path/to/axe.min.js --output accessibility.json
```

The default run checks **Scan**, **Results**, **Gateway** and **Sources**,
and the tab **Internet** in five states: the question of the first start,
before the connection, connected, the list of countries, and after a break.
With light and dark themes, in English and Russian, this gives 36
views at 1400 × 980 CSS pixels. The runner uses a temporary database with
two synthetic measurements and a disposable Chrome profile. The desktop
server listens on loopback. The browser receives the verified script
directly from the runner. The application does not ship or download axe.

For a focused check, append options such as
`--tabs scan internet --themes light --languages ru`. Use the default
matrix for acceptance. Each pass audits the whole visible page so that
shared controls, navigation and the footer are included. Scan opens the
quick start form, Results waits for populated rows, Gateway shows a
stopped listener and Sources includes the source catalog.

The same command runs `tests.web.test_web_accessibility`. Its keyboard scenario
uses synthetic responses and a private in-page clipboard. It checks
keyboard-only navigation, starting Quick Start, copying a result, dismissing
menus and returning focus. It also checks accessible control names and
that table updates do not mark the entire results table as a live region.

## Continuous integration

The [CI workflow](../../.github/workflows/ci.yml) runs **Accessibility / Chrome**
on pull requests, pushes to `main` and manual CI runs. The job uses Ubuntu,
Python 3.12, Playwright 1.66.0 and the runner's installed Chrome. During
setup it fetches the pinned axe-core archive over HTTPS, verifies its
SHA-512 and extracts only `package/axe.min.js`. It runs no npm install
scripts. The audit checks the extracted file's SHA-256 and runs the full
matrix and keyboard suite offline.

A nonzero exit fails the job. Download the `accessibility` artifact from
the workflow run for the JSON report. It is retained for seven days,
including when a completed audit finds violations. A setup failure or an
interrupted audit may leave no report.

To prepare the same file offline from an existing copy of the archive,
put `axe-core.tgz` in a temporary directory, then run these commands
there. Use the resulting file path with `--axe` from the checkout.

```sh
echo '1477dafa598d8d065f273d6af302aa203c02e83131707b7fa648cd41bd3d6b734f8c22a0dab86ee6a6f64b8afbe804b214d36db85a2826965edfb3a0b9d546b5  axe-core.tgz' | sha512sum -c - &&
  tar -xOzf axe-core.tgz package/axe.min.js > axe.min.js
```

## Read the result

| Exit code | Meaning |
| --- | --- |
| 0 | All keyboard and label tests passed and the requested views have no serious or critical axe violations. |
| 1 | At least one serious or critical violation or a failed keyboard or label test. |
| 2 | Invalid input, missing tools, blocked network attempt or an incomplete run. |

For a completed audit, keep the JSON report with the test results.
`totals` counts affected elements per rule across all requested views.
An issue in the same control on two screens counts twice. Each entry in
`views` records language, theme, tab, axe version, passed rule count
and findings. For each rule in `violations`, use the node's `target`
selector and `reason` to locate the problem. The `keyboard` flag covers
the whole keyboard and label suite.

Review `incomplete` separately. For example, axe may need a human to check
contrast over a gradient or compare visible text with a control's spoken
name. A successful automated check covers only the tested states. Also
check open dialogs, other languages and smaller windows.

## Coverage verified in Chrome

On 2 January 2027 Chrome 158.0.8127.88 on Linux and axe-core 4.14.1 reported
no violation of any level in the 36 views above. The keyboard and label
suite passed. In a separate English and Russian browser check, pressing Tab after the source comparison
button focused the named results region. Right Arrow scrolled the wide
table horizontally. Contrast and accessible name checks still have
`incomplete` entries that need manual review.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
