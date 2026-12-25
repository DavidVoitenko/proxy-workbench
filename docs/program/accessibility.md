# Desktop accessibility checks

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

The default run checks **Scan**, **Results**, **Gateway** and **Sources**
in both light and dark themes, in English and Russian. This gives 16
views at 1400 × 980 CSS pixels. The runner uses a temporary database with
two synthetic measurements and a disposable Chrome profile. The desktop
server listens on loopback. The browser receives the verified script
directly from the runner. The application does not ship or download axe.

For a focused check, append options such as
`--tabs scan results --themes light --languages ru`. Use the default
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
check open dialogs, other languages, smaller windows and the main workflow
with a screen reader on each supported platform.

## Coverage verified in Chrome

Chrome 159.0.8154.59 on macOS and axe-core 4.14.1 reported zero violations
in the 16 views above. The keyboard and label suite passed. In a separate
English and Russian browser check, pressing Tab after the source comparison
button focused the named results region. Right Arrow scrolled the wide
table horizontally. Contrast and accessible name checks still have
`incomplete` entries that need manual review.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
