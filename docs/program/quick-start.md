# Quick start

On a fresh desktop workspace, **Quick start** opens in **Scan**. Open the
same section again to repeat a search. Use only destinations you have
permission to check.

1. Choose a goal. The YouTube preset expects HTTP 204. The Telegram preset
   checks the public web page through SOCKS5 and expects HTTP 200 and the
   text `Telegram`. This does not establish that calls or the app work.
   For **My website**, web scraping or a custom URL, enter an authorized
   HTTP or HTTPS address that should return HTTP 200.
2. Leave the country field empty for any country or enter country codes
   such as `DE, NL`. A narrower filter can reduce the number of matches.
3. Keep the default goal of 20 or choose a number from 1 to 1,000.
   Click **Find and check**.

With a preset and both defaults, opening the goal list, choosing an option
and starting the scan take three clicks. **Copy** takes a fourth. The
counter shows progress while the worker collects candidates and tests
them. The worker has a 180-second budget. Availability and elapsed time
depend on the sources, connection and target.

## Use or refine the results

The list comes from the current published results. **Copy** copies the
displayed addresses. If the browser blocks clipboard access, the list
is selected so you can copy it manually. **Results** opens the full table.
For Telegram, the connection button opens the gateway instructions.
Other goals offer a Clash file. Review any client configuration before
using it.

- **Fewer matches than requested.** Keep the shorter list or broaden the
  country filter. To try more sources, select **All enabled sources** and
  run again. The default quick set is limited to enabled sources, and the
  expanded search still respects disabled sources.
- **Service unavailable.** Check the URL and retry later. A service can
  ask the worker to pause, for example with HTTP 503 and a valid
  `Retry-After` header. The warning reflects the worker's observations
  through proxies. Quick start makes no separate direct availability test.
  The wizard clears its previous list when a new run starts.

Quick start uses temporary worker inputs. It leaves the saved scan settings
and local denylist unchanged. **Configure in Scan** fills the regular
form for review. Review any unsaved edits before accepting a replacement.

## Repeat the offline browser checks

From the checkout, use an environment with the project dependencies,
Playwright and an installed Chrome browser. Run the following on macOS
or Linux.

```sh
PROXY_WORKBENCH_TEST_CHROME=1 python -B -m unittest \
  tests.proxies.checks.test_quickstart_live152 tests.web.test_quick_start_browser
```

Each test uses a fresh Chrome profile and temporary workspace. Clipboard
writes stay inside the browser fixture.

The loopback test starts 24 local HTTP listeners, puts their addresses in
a personal collection and the local input, and disables external sources.
There are no previous measurements. The test opens **My website**, enters
a local URL, runs the normal CLI worker and compares the visible list with
the published file and copied text. It uses four clicks including **Copy**
and the M key to select the goal. Picking the option with the mouse would
take a fifth click.

The listeners answer requests themselves and never forward traffic. A
separate listener detects direct requests to the target. For the second
URL only three listeners return HTTP 200. The test checks the shorter list
and guidance, rejects duplicate requests and prints request counts and
elapsed time. The first interval starts at page navigation and ends when
the list is visible. The second starts with entry of the new URL.

The other browser tests run the CLI with a synthetic feed, documentation
addresses and simulated TCP and HTTP responses. They check the default
quick source set, progress at 7 of 20, publication, blocked clipboard
access, a service outage, saved files and wizard messages in all 12
interface languages.
They also verify that a public scan leaves the personal search panel
closed and sends no requests to its API. The automated preset selection
counts as two clicks.

These local checks cannot establish internet performance, public proxy
availability or end-to-end forwarding.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
