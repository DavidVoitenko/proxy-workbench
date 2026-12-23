# First tasks

Each section becomes one issue with the label `good first issue`:

    python packaging/community/setup_github.py tasks                  show what would be opened
    python packaging/community/setup_github.py tasks --limit 8 --apply   open the first eight that do not exist yet

The first line after the title holds the other labels. The closing text about taking a task is added by the script.
Every task was looked up in the code on 23 December 2026: the file exists and the gap was real on that day.

## Name the internet providers of Vietnam in the network report
labels: help wanted, phone

The app can write a short report: which ways out worked with which provider. It holds no address and no name, only choices from fixed lists. For Vietnam the list of providers is empty, so everybody there has to choose "Other", and the answers cannot be told apart.

**Files:** `proxy_workbench/unblock/diagnosis/field_report.py` (`OPERATORS`) and `native/android-vpn/src/check/FieldReport.java` (`OPERATORS`). Both lists must be equal.

**Steps**
1. Find the large mobile and home providers, those with several per cent of the country. A small local one would point at a street, so it stays under "Other".
2. Add a line for each in both files: `'vn-…': '…'`, with a short lowercase name after `vn-` and the name that people see on the bill.
3. Say in the pull request where the market shares come from.

**Check:** `python -m unittest tests.unblock.diagnosis.test_unblock_field_report`. The Android job of the pull request compares both lists.

## Keep the VPN alive on a Samsung phone: write the steps
labels: documentation, help wanted, phone

Many phones stop apps in the background to save power, and then the VPN ends by itself. The place of that setting is different for each brand, and we have no page about it.

**File:** a new page `docs/phone-battery-samsung.md`, linked from `docs/phone/personal-vpn-android.md`.

**Steps**
1. On your own phone with One UI, find where an app is allowed to run in the background and where "sleeping apps" are listed.
2. Write the path button by button, with the words exactly as the phone shows them in English. Name the model, the Android version and the One UI version.
3. Leave the connection on for an evening with the screen off and write down whether it lasted.
4. Add one sentence at the top for whom the page is, and one at the end on how to undo it.

**Check:** another person can follow it without asking you. `python -m unittest tests.project.test_feature_map` passes.

## Read the phone app as a native speaker and correct what sounds wrong
labels: help wanted, translation, phone

The phone app speaks many languages, and most of the texts were translated by a machine. A native speaker hears at once what nobody would say. **One language per person:** comment with yours.

**File:** `native/android-vpn/res/values-<language>/strings.xml`, for example `values-pl/strings.xml`. The English original is `values/strings.xml`.

**Steps**
1. Read about a hundred lines, beginning with the first screen (`home_…`).
2. Correct what is wrong, stiff or too long. Leave the name of a line, `%1$s`, `\n` and the marks inside `<…>` as they are.
3. In the pull request, say in a few words what you changed and why.

**Check:** `python -c "import xml.etree.ElementTree as t; t.parse('native/android-vpn/res/values-pl/strings.xml')"` with your language prints nothing. The Android job of the pull request checks the rest.

## Show how Postman and Insomnia use the one address
labels: documentation, examples

The app gives programs one address, `127.0.0.1:8899`, with a working proxy behind it. People who test APIs want to use it in Postman and Insomnia, and we have no word about them.

**File:** `docs/gateway/dev-clients.md`, a new section `## Postman and Insomnia` before `## Limits`.

**Steps**
1. Start the address with a password, as [Rotating proxy gateway](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/program/guide.md#-rotating-proxy-gateway) describes.
2. For each program write the path to the proxy settings, what goes into which field, and how to switch it off again. The user name is `workbench`.
3. Send a request to `https://example.org/` with the right and with a wrong password and write what the program shows in both cases.

**Check:** paste both results and the versions of the programs into the pull request, without the password. `python -m unittest tests.project.test_feature_map` passes.

## Add a ready check for WhatsApp
labels: help wanted

The app has ready checks for Telegram, Signal and Discord, but none for WhatsApp, one of the services that are blocked most often.

**Files:** `proxy_workbench/data/service_sets.json` and `tests/proxies/checks/test_servicecatalog_catalog.py`.

**Steps**
1. Copy the entry `signal-home` and change it to `whatsapp-home`: names, other names, the address and the notes. Set `definition_checked_on` to today.
2. In `not_proved_…` say what an open page does not prove: messages, calls and registration use other addresses.
3. Add the new id to the list that `test_category_filter_returns_only_that_category` expects.
4. Keep the format of the file: two spaces, letters not escaped.

**Check:** `python -m unittest tests.proxies.checks.test_servicecatalog_catalog tests.proxies.checks.test_servicecatalog_pinning`.

## Write a PKGBUILD for Arch Linux
labels: help wanted

For Arch Linux there is only the AppImage. A PKGBUILD would let people install and update the app as they install everything else.

**File:** a new folder `packaging/aur/` with `PKGBUILD` and a short `README.md`.

**Steps**
1. Package the released AppImage for `x86_64` and `aarch64`. The checksums are in `SHA256SUMS` of the release.
2. Install the program, an entry for the menu and the icon `proxy_workbench/tray/app-icon.png`.
3. In the README say how the version and the checksums are raised for the next release.

Please do not publish it to the AUR: that is a separate step with the maintainer.

**Check:** `makepkg -f` and `namcap PKGBUILD` in a clean container, then the app starts. Paste the output.

## Translate docs/gateway/corporate-ca.md into English (it is written in Russian)
labels: documentation, help wanted, translation

The page explains how to trust the certificate of a company without weakening anything else. It has about 1700 words and exists only in Russian.

**File:** `docs/gateway/corporate-ca.md`. Rename the present text to `docs/corporate-ca.ru.md` and write the English one in its place.

**Steps**
1. Translate the text. Leave commands, names of files and codes of errors as they are.
2. Keep the anchors of the headings if other pages link to them: `grep -rn "corporate-ca.md#" docs`.
3. Add a line at the top of both files that leads to the other language.

**Check:** `python -m unittest tests.project.test_feature_map`.

## Keep the VPN alive on a Xiaomi, Redmi or POCO phone: write the steps
labels: documentation, help wanted, phone

These phones stop apps in the background unless they may start by themselves and have no battery limits. Then the VPN ends by itself. The two settings are in different places, and we have no page about it.

**File:** a new page `docs/phone-battery-xiaomi.md`, linked from `docs/phone/personal-vpn-android.md`.

**Steps**
1. On your own phone, find "Autostart" and the battery setting of one app.
2. Write the path button by button, with the words exactly as the phone shows them in English. Name the model, the Android version and the version of HyperOS or MIUI.
3. Leave the connection on for an evening with the screen off and write down whether it lasted.
4. Add one sentence at the top for whom the page is, and one at the end on how to undo it.

**Check:** another person can follow it without asking you. `python -m unittest tests.project.test_feature_map` passes.

## Show how VS Code and the JetBrains editors use the one address
labels: documentation, examples

Extensions and AI helpers inside an editor do not always follow the proxy of the system. The app gives them one address, `127.0.0.1:8899`, and we do not say where to put it.

**File:** `docs/gateway/dev-clients.md`, a new section `## VS Code and JetBrains editors` before `## Limits`.

**Steps**
1. Start the address, as [Rotating proxy gateway](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/program/guide.md#-rotating-proxy-gateway) describes.
2. VS Code: name the setting, the value and what the setting for system certificates does. JetBrains: write the path in the settings and use its own button that tests the connection.
3. Say how to keep the password out of a settings file that is synchronised or committed.
4. Say how to undo it.

**Check:** install any small extension with the address on, then with a wrong password, and paste both results without the password. `python -m unittest tests.project.test_feature_map` passes.

## Name the internet providers of Thailand in the network report
labels: help wanted, phone

The app can write a short report: which ways out worked with which provider. It holds no address and no name, only choices from fixed lists. For Thailand the list of providers is empty, so everybody there has to choose "Other", and the answers cannot be told apart.

**Files:** `proxy_workbench/unblock/diagnosis/field_report.py` (`OPERATORS`) and `native/android-vpn/src/check/FieldReport.java` (`OPERATORS`). Both lists must be equal.

**Steps**
1. Find the large mobile and home providers, those with several per cent of the country. A small local one would point at a street, so it stays under "Other".
2. Add a line for each in both files: `'th-…': '…'`, with a short lowercase name after `th-` and the name that people see on the bill.
3. Say in the pull request where the market shares come from.

**Check:** `python -m unittest tests.unblock.diagnosis.test_unblock_field_report`. The Android job of the pull request compares both lists.

## Show how to check a list of proxies in GitLab CI
labels: documentation, examples

For GitHub there is a ready action, see `docs/automation/github-action.md`. In GitLab the same check is a few lines of a job, and nobody has written them down.

**File:** `docs/automation/github-action.md` and `docs/automation/github-action.ru.md`, a new section "GitLab CI" at the end. English is enough, we add the Russian text if you do not write it.

**Steps**
1. Write a job with a Python image that installs the released wheel and runs `proxy-workbench test --input proxies.txt --url https://example.org/ --json`.
2. Keep the answer as an artifact for a day.
3. Let the job fail when fewer than five proxies answer. The number is `passed` in the JSON.

**Check:** a link to a public pipeline, or its log, that shows one passing and one failing run.

## Name the internet providers of Venezuela in the network report
labels: help wanted, phone

The app can write a short report: which ways out worked with which provider. It holds no address and no name, only choices from fixed lists. For Venezuela the list of providers is empty, so everybody there has to choose "Other", and the answers cannot be told apart.

**Files:** `proxy_workbench/unblock/diagnosis/field_report.py` (`OPERATORS`) and `native/android-vpn/src/check/FieldReport.java` (`OPERATORS`). Both lists must be equal.

**Steps**
1. Find the large mobile and home providers, those with several per cent of the country. A small local one would point at a street, so it stays under "Other".
2. Add a line for each in both files: `'ve-…': '…'`, with a short lowercase name after `ve-` and the name that people see on the bill.
3. Say in the pull request where the market shares come from.

**Check:** `python -m unittest tests.unblock.diagnosis.test_unblock_field_report`. The Android job of the pull request compares both lists.

## Name the internet providers of Iraq in the network report
labels: help wanted, phone

The app can write a short report: which ways out worked with which provider. It holds no address and no name, only choices from fixed lists. For Iraq the list of providers is empty, so everybody there has to choose "Other", and the answers cannot be told apart.

**Files:** `proxy_workbench/unblock/diagnosis/field_report.py` (`OPERATORS`) and `native/android-vpn/src/check/FieldReport.java` (`OPERATORS`). Both lists must be equal.

**Steps**
1. Find the large mobile and home providers, those with several per cent of the country. A small local one would point at a street, so it stays under "Other".
2. Add a line for each in both files: `'iq-…': '…'`, with a short lowercase name after `iq-` and the name that people see on the bill.
3. Say in the pull request where the market shares come from.

**Check:** `python -m unittest tests.unblock.diagnosis.test_unblock_field_report`. The Android job of the pull request compares both lists.

## Name the internet providers of Azerbaijan in the network report
labels: help wanted, phone

The app can write a short report: which ways out worked with which provider. It holds no address and no name, only choices from fixed lists. For Azerbaijan the list of providers is empty, so everybody there has to choose "Other", and the answers cannot be told apart.

**Files:** `proxy_workbench/unblock/diagnosis/field_report.py` (`OPERATORS`) and `native/android-vpn/src/check/FieldReport.java` (`OPERATORS`). Both lists must be equal.

**Steps**
1. Find the large mobile and home providers, those with several per cent of the country. A small local one would point at a street, so it stays under "Other".
2. Add a line for each in both files: `'az-…': '…'`, with a short lowercase name after `az-` and the name that people see on the bill.
3. Say in the pull request where the market shares come from.

**Check:** `python -m unittest tests.unblock.diagnosis.test_unblock_field_report`. The Android job of the pull request compares both lists.

## Name the internet providers of Kyrgyzstan in the network report
labels: help wanted, phone

The app can write a short report: which ways out worked with which provider. It holds no address and no name, only choices from fixed lists. For Kyrgyzstan the list of providers is empty, so everybody there has to choose "Other", and the answers cannot be told apart.

**Files:** `proxy_workbench/unblock/diagnosis/field_report.py` (`OPERATORS`) and `native/android-vpn/src/check/FieldReport.java` (`OPERATORS`). Both lists must be equal.

**Steps**
1. Find the large mobile and home providers, those with several per cent of the country. A small local one would point at a street, so it stays under "Other".
2. Add a line for each in both files: `'kg-…': '…'`, with a short lowercase name after `kg-` and the name that people see on the bill.
3. Say in the pull request where the market shares come from.

**Check:** `python -m unittest tests.unblock.diagnosis.test_unblock_field_report`. The Android job of the pull request compares both lists.

## Keep the VPN alive on an OPPO, realme, OnePlus, vivo, Huawei, Honor or Tecno phone: write the steps
labels: documentation, help wanted, phone

Every brand has its own way of stopping apps in the background, and then the VPN ends by itself. **One brand per person:** comment with the one you have in your hand.

**File:** a new page `docs/phone-battery-<brand>.md`, linked from `docs/phone/personal-vpn-android.md`.

**Steps**
1. On your own phone, find where an app is allowed to run in the background and to start by itself.
2. Write the path button by button, with the words exactly as the phone shows them in English. Name the model and the versions of Android and of the brand’s system.
3. Leave the connection on for an evening with the screen off and write down whether it lasted.
4. Add one sentence at the top for whom the page is, and one at the end on how to undo it.

**Check:** another person can follow it without asking you. `python -m unittest tests.project.test_feature_map` passes.

## Add a page: Cypress tests through the one address
labels: documentation, examples

We have a page for Playwright, and an open task for Selenium. Cypress reads its proxy from the environment, and that has two traps: the variables must be set before it starts, and local addresses must be left out.

**File:** a new page `docs/cypress-proxy.md`, linked from `docs/automation/clients-other-languages.md`.

**Steps**
1. Write a test that visits `https://example.org/` and looks for the heading.
2. Show how it runs through `127.0.0.1:8899` on Linux or macOS and on Windows, with the password taken from `PROXY_WORKBENCH_GATEWAY_TOKEN`.
3. Explain `NO_PROXY` for the own test server in one sentence.

**Check:** run it with the address on and off and paste both results. `python -m unittest tests.project.test_feature_map` passes.

## Show how Uptime Kuma can watch the one address
labels: documentation, examples

People who run the app on a home server want to know when no proxy works any more. Uptime Kuma can ask a site through a proxy and send a message to a phone.

**File:** a new page `docs/uptime-kuma.md`, linked from `docs/automation/home-assistant.md`.

**Steps**
1. Start the address on a server with a password, see `docs/automation/docker.md`.
2. In Uptime Kuma add a proxy and a monitor that opens `https://example.org/` through it. Write each field.
3. Stop the app, wait for the alarm, start it again, and write how long both took.
4. Say plainly that this checks one site through one address, and nothing more.

**Check:** two pictures or two lines from the log of Uptime Kuma, without addresses and passwords. `python -m unittest tests.project.test_feature_map` passes.

## Write a Nix package
labels: help wanted

People with NixOS cannot use the installer, and the AppImage needs extra steps there.

**File:** `packaging/nix/default.nix` and a short `README.md` beside it.

**Steps**
1. Build the Python package from this repository with `buildPythonApplication`. The dependencies are in `pyproject.toml`.
2. If a version in nixpkgs is older than the pinned one, say so in the README instead of hiding it.
3. Run the program from the result.

**Check:** `nix-build packaging/nix` and `result/bin/proxy-workbench --version`. Paste the output and the revision of nixpkgs.

## Test a Squid server in a workflow with our action
labels: examples, github_actions

The action can also test a proxy of your own that runs inside the workflow. An example with a server that everybody knows would make that clear.

**File:** a new file `examples/github-action/squid.yml`, and a link to it in `docs/automation/github-action.md`.

**Steps**
1. Start Squid as a service container with the smallest configuration that lets the runner in.
2. Check `http://127.0.0.1:3128` with `allow-private: true`, and let the step fail when it does not answer.
3. Add a comment for every line that is not plain.

**Check:** a link to a run in your fork that passes, and one that fails after you have stopped the container.

## Add a ready check for LinkedIn
labels: help wanted

LinkedIn is closed in some countries and refuses many proxies elsewhere, so a ready check helps in both cases. There is none yet.

**Files:** `proxy_workbench/data/service_sets.json`, and the lists in `tests/proxies/checks/test_servicecatalog_catalog.py` if a test names the category.

**Steps**
1. Find a public page that answers without a login. LinkedIn sends unknown visitors to a login page or answers 999, so write down what you saw from your own line.
2. Copy the entry `reddit-home` and change it. Choose the accepted status codes by what you saw, not by a guess.
3. Say in `limitations_…` that a refusal can also mean that LinkedIn does not like the address.

**Check:** `python -m unittest tests.proxies.checks.test_servicecatalog_catalog tests.proxies.checks.test_servicecatalog_pinning`, and paste the status codes that you have seen.

## Offer "Free up space" on the phone when the storage is full
labels: phone

When the phone has no space left, the app says so but offers only "Try again", which cannot help.

**Files:** `native/android-vpn/src/state/Trouble.java` (`Help`, `help()`), the page that shows the buttons (`HomeScreen.java`), `res/values*/strings.xml` and `native/android-vpn/tests/unit/state/MomentTest.java`.

**Steps**
1. Add `STORAGE` to `Help` and return it first for `NO_SPACE`.
2. Let the button open `Settings.ACTION_INTERNAL_STORAGE_SETTINGS`.
3. Add the text in English and in your language. We add the others.
4. Add the case to the test.

**Check:** the steps for the tests are in `native/android-vpn/README.md`. If you cannot build Android at home, open the pull request as a draft: the Android job builds it.

## Take a picture for the guide "Set up a new server"
labels: documentation

The pictures of the guides are made by a script, but the guide about a new server has none. A long text is easier with one.

**Files:** `packaging/readme/demo/pictures.py`, `docs/assets/screenshots/open/`, `docs/start/own-server.md` and `docs/start/own-server.ru.md`.

**Steps**
1. Add a scene to the script beside `own-server-added` that opens the page where a new server is set up. All data in it must be made up.
2. Run the script for English and Russian. It opens the demo in Chrome and needs no network.
3. Put the picture after the first step of both guides, with a text for people who cannot see it.

**Check:** both files are below 300 KB, and `python -m unittest tests.delivery.test_site` passes.

## Translate docs/gateway/corporate-chain.md into English (it is written in Russian)
labels: documentation, help wanted, translation

The page explains how the app works behind the proxy of a company. It has about 1900 words and exists only in Russian.

**File:** `docs/gateway/corporate-chain.md`. Rename the present text to `docs/corporate-chain.ru.md` and write the English one in its place.

**Steps**
1. Translate the text. Leave commands, names of files and codes of errors as they are.
2. Keep the anchors of the headings if other pages link to them: `grep -rn "corporate-chain.md#" docs`.
3. Add a line at the top of both files that leads to the other language.

**Check:** `python -m unittest tests.project.test_feature_map`.

## Translate docs/proxies/gallery-bundle.md into English (it is written in Russian)
labels: documentation, help wanted, translation

The page explains how to hand over a set of checks as one file. It has about 2000 words, and most of them are Russian.

**File:** `docs/proxies/gallery-bundle.md`. Rename the present text to `docs/gallery-bundle.ru.md` and write the English one in its place.

**Steps**
1. Translate the text. Leave commands, names of files and codes of errors as they are.
2. Keep the anchors of the headings if other pages link to them: `grep -rn "gallery-bundle.md#" docs`.
3. Add a line at the top of both files that leads to the other language.

**Check:** `python -m unittest tests.project.test_feature_map`.
