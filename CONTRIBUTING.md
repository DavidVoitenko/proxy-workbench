# Contributing to Proxy Workbench

**English** · [Русский](docs/contributing/CONTRIBUTING.ru.md) · [Українська](docs/contributing/CONTRIBUTING.uk.md) · [Deutsch](docs/contributing/CONTRIBUTING.de.md) · [Español](docs/contributing/CONTRIBUTING.es.md) · [Français](docs/contributing/CONTRIBUTING.fr.md) · [Italiano](docs/contributing/CONTRIBUTING.it.md) · [Polski](docs/contributing/CONTRIBUTING.pl.md) · [Português](docs/contributing/CONTRIBUTING.pt.md) · [Türkçe](docs/contributing/CONTRIBUTING.tr.md) · [日本語](docs/contributing/CONTRIBUTING.ja.md) · [简体中文](docs/contributing/CONTRIBUTING.zh-CN.md)

Thanks for helping. Bug reports, new public proxy sources, translations, documentation and code are all welcome.

Do you only need help with setting up? The [Telegram bot](https://t.me/ProxyWorkbenchBot) goes through it step by step. News and new versions are in the [Telegram channel](https://t.me/ProxyWorkbench).

## Quick ways to help

**In five minutes, without code.** What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post.

- **[Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml).** Four choices. The answers become the table [Where it works](README.md#where-it-works).
- **[Vote for an idea](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop)** with the arrow beside it, or add your own.
- **[Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml)** of free proxies or servers that keeps itself up to date.
- **[Name a phrase that sounds wrong](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml)** in your language.

**With more time**

- **Report a bug:** use the [form](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=bug_report.yml) and name your system, the version and what you expected to happen. The diagnostics in **How it works** help a lot.
- **Improve a translation.** Follow the [one-page translation guide](docs/development/translating.md). Run `python packaging/locale_coverage.py --summary` to see which of the 12 UI dictionaries need help.
- **Take a task** with the label [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) or [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted), or an item on the [roadmap](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

Everybody whose change is merged is named in the text of the next version and shown on the front page. If you do not want that, say so in the pull request. Please read [how we treat each other](.github/CODE_OF_CONDUCT.md).

## Your first pull request

1. Pick an issue labelled [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) and leave a comment so nobody else starts the same one. Each issue lists the files involved and how to check the result.
2. Fork the repository and follow [Development setup](#development-setup).
3. Make the change and run the tests named in the issue, for example `python -m unittest tests.project.test_feature_map`. Before opening the pull request, run the whole suite with `python packaging/run_tests.py` if you can.
4. Open a pull request that says what a user sees before and after, and mention the issue number (`Fixes #123`).

Questions are welcome in the issue itself or in [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions). Russian or English is fine.

## Maintaining the sponsor link

[GitHub Sponsors](.github/FUNDING.yml) is the only funding platform configured
in this checkout. The username matches the upstream repository owner. Before
publishing, confirm that the owner has an active public Sponsors profile and
that the repository has sponsorships enabled. A link that redirects to a
normal user profile does not establish that donations are available. Follow
[GitHub’s sponsor button instructions](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository).
If you maintain a fork, review the recipient before enabling sponsorships.
Workbench does not process payments, display affiliate offers or change
the checks available to contributors.

## For maintainers: the page on GitHub

The files are in `packaging/community`. `python packaging/community/setup_github.py` compares the labels, the opening posts
of the Discussions and the first tasks with the page and changes nothing. Name one part and add `--apply` to write it.
Every Monday the workflow **Where it works** counts the network reports and refreshes the table and the pictures in the
README. A report with the label `invalid` is left out. The text of a release names the people behind its commits by itself.

## Keep the guide current

A change to user-visible behavior includes the matching documentation in
the same pull request. Update [the English manual](docs/program/manual.en.md) and
[the Russian manual](docs/program/manual.ru.md) together if the user action changes.
Keep the same section identifiers in both languages so language switching
preserves the reader’s place. Add a link to the specific guide in
[the documentation index](docs/README.md) for a new feature. Label features
that require a development checkout. Keep install instructions in both
READMEs tied to actual releases.

## Keep modules focused

Use `python -I -B -S packaging/module_sizes.py` from the checkout to list the
ten longest handwritten sources. For a review against the proposed
2,000-line guideline, run the same command with `--limit 2000`. It counts
physical lines in tracked files, excluding tests, catalogs, data and the six
[assembled browser files](frontend/README.md). Stage new files before counting.
The optional limit reports every file above that size and exits 1 if any
exceed it. It does not block a release or a merge.

Separate a large module by responsibility. Keep public imports working and
run the same behavioral tests before and after the move. Submit behavior
changes separately so reviewers can compare the two versions.

## Put a file into its folder

[Where things are](docs/architecture.md) says what belongs into which folder. If your branch or pull request is older than the folders, nothing of it is lost: merge `main` into the branch and run `python packaging/layout/move.py`. It moves your new files to their folders and corrects imports, paths and links. If the merge is hard for you, leave the pull request as it is and we carry it over with `packaging/layout/patch.py`.

## Development setup

Use Python 3.11 or newer and Git. The [API guide](docs/automation/api.md) covers job submission, progress, results and retries.

```sh
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m proxy_workbench --version
```

On Windows, activate the environment in PowerShell with `.venv\Scripts\Activate.ps1`. Run `python -m proxy_workbench` to open the desktop interface.

## Browser code

Edit the sources for `index.html`, `style.css`, `app.js`, `personal.js`, `providers.js` and
`vpn-preview.js` in [frontend](frontend/README.md). Run
`python -I -B -S frontend/build.py --write` and commit the updated sources
and generated files together. The files shipped to browsers are also
used by the unchanged browser tests. Edit other scripts and the ten
additional language packs directly under `proxy_workbench/ui`.

## Verification

Run the same local tests as CI from the repository root. Tests use synthetic inputs, local fixtures and temporary databases.

```sh
python packaging/run_tests.py
node --check proxy_workbench/ui/app.js
```

The runner limits Python socket and DNS calls to loopback during discovery and tests. An external attempt fails the run even when the application catches the exception. Python children that inherit the runner's environment and load `sitecustomize` use the same guard. Other executables, including Node, need their own local fixtures. Use OS network isolation when verifying the entire process tree offline.

The regular gateway tests supply a simulated interface and check the requested bind address while the listener serves loopback. To check a real private LAN interface on a trusted network, run `python -m unittest tests.support.live_lan.LiveLanRecipeTests` separately. It briefly opens an authenticated listener on the selected interface and reports a skip if no private interface is available.

For changes to the control API, update the corresponding routes and the packaged [OpenAPI document](proxy_workbench/openapi.json) together. Verify the API with `python -m unittest tests.web.api.test_apiv1_service tests.proxies.checks.test_api_combined_run`. The optional API soak test runs on macOS and Linux with `python -m tests.support.soak_api --seconds 900`.

## License of your contribution

New contributions come under the license of the folder that you change: GPL-3.0-only in `native/android-vpn`, MIT in `integrations/n8n`, `integrations/home-assistant`, `examples/` and integration recipes in `integrations/`, and AGPL-3.0-only everywhere else.

By sending a contribution, you also allow the project author (Davyd Voitenko) to publish it under other terms as well. You keep your copyright and the right to use your own code anywhere you want. You sign nothing.

- Send only what you wrote yourself or may pass on. For code of somebody else, name the author, the address and the license.
- Do not copy code from `native/android-vpn` into other folders: the GPL would come along. The other direction is fine.
- A new library may stop the build with "no known license". [What to do then](docs/program/licences.md#for-contributors).

## Pull requests

- Keep each pull request to one change, and add or update tests for it.
- Describe what a user will see before and after the change.
- Add a line under **Unreleased** in [CHANGELOG.md](CHANGELOG.md).
- CI must pass on Linux, macOS and Windows.

## Security

Please report vulnerabilities privately through [GitHub security advisories](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), not in a public issue.

## Responsible use

Contributions must fit the project's purpose: engineering experiments, availability benchmarking and quality checks. See [Privacy and responsible use](docs/privacy.md#before-your-first-check).
