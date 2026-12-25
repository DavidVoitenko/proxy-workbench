# Test my providers

In **Sources → My proxies**, save an HTTPS check profile without a query string. Note the profile ID next to its name. Keep the profile and your entries for at least two named providers in the same store. An encrypted file must be unlocked.

## Plan a single-profile comparison

1. Open **Sources → Test my providers → Plan a comparison**. Choose the session or unlocked file, the saved profile and 2–5 providers. Only stores with a saved HTTPS profile and at least two providers appear.
2. Enter the number of distinct accesses per provider, from 1 to 40. An optional limit caps the estimated total response body bytes. This estimate excludes transport overhead and does not predict the provider’s bill.
3. Choose **Preview checks**. The table shows how many accesses qualify for each provider, why others were excluded and the largest equal sample. If the requested sample is unavailable, adjust it and preview again. The app does not reduce it automatically.
4. Review the store, providers, profile ID, sample size, number of requests, byte ceiling and expiry. **Cancel preview** clears the local selection confirmation. Editing the settings or leaving Sources also clears it. No site requests have been sent yet.
5. Choose **Start comparison** and confirm the displayed plan only if you trust the selected proxies and accept any traffic charges. The server verifies the single-use preview before launching the checks. If the request times out, check **Last comparison** before starting another run.

## Test the same accesses on two to four services

1. Save each HTTPS check under **My proxies** in the same store as your
   entries. In **Plan a comparison**, choose the profiles in the order you
   want to test them. Leave unused profile fields empty. Select 2–5 providers.
2. Enter the sample per provider. **Preview checks** counts only entries
   eligible for every chosen profile. For example, two providers with three
   entries each and four profiles require 24 requests, up to 6 MiB of
   response bodies. The optional byte limit covers all stages together.
   A series can use at most 200 requests and 50 MiB.
3. Check the profile IDs, sample code, whole-series limits and the current
   stage's requests and bytes. Choose **Start this stage** and confirm only
   the displayed stage. Your provider may charge for these requests.
4. Review the first results. **Preview next stage** checks whether the same
   entries are still eligible. Verify the unchanged sample code and the new
   profile ID before confirming. You can dismiss the confirmation, cancel the
   preview or choose **End series** between stages. No later profile runs
   on its own. **Last comparison** reopens the current series.
5. Read the tables for all providers, all profiles, then each provider on
   each profile. **Saved checks / target** counts recorded observations.
   **Missing checks** includes every unstarted stage. The success rate uses
   conclusive checks only. An inconclusive result can therefore reduce the
   denominator even with no missing checks. Latency uses timed successes
   only. The totals combine measurements across the selected profiles.
6. Save a report after any stage, even when you end the series early.

### Save the series and compare costs

Under **Provider comparison by service**, enter the optional **USD per GB**
for each provider. Choose **Calculate cost** to see the estimate for all
recorded stages, each provider, each profile and each pair. The summary
counts checks across the series. Duration includes time spent running
each stage and excludes the wait for the next confirmation. **Timed
successes** shows how many measurements support the median and P95.

The estimate uses recorded response bodies, including bodies from failed
checks. For example, 1 MB at 10 USD/GB and 2 MB at 5 USD/GB cost 0.02 USD
together. With four confirmed successes this gives 0.005 USD per success.
Decimal MB and GB apply. Your provider may also charge for connection
setup, headers or retries.

Leave a rate blank if you do not know it. Combined costs require every rate.
An explicit zero means free traffic. A dash means no estimate, including
when there are no recorded bytes or no successes for the unit cost.
Editing a rate clears the previous estimate. Rates apply only to this form.

- **Save anonymized HTML** uses the current inputs, even without a prior
  calculation. Open `provider-series.html` offline and print in landscape.
  Check the missing counts and incomplete status before comparing partial
  results. Where available, exit diversity and local quality appear under
  each profile, separately per provider. The same exit can occur on several
  profiles, so there is no combined distinct count.
- **Export anonymized JSON** keeps the three original tables without rates,
  costs, elapsed time or exit metrics in `provider-series-anonymized.json`.
  An unfinished series has `incomplete: true`.

In both files `provider-1` and `service-1` mean the first selected provider
and first profile. Check their order locally before sharing the file. The
files omit names, profile and access IDs, sample codes, exact times,
addresses and credentials. Calculating or saving never contacts the services.

A stop, service pause, access denial, network problem or failed eligibility
check can end the series early. No other access takes the place of a selected
entry. Keep any partial report before starting another comparison. Locking
the encrypted file hides its results even after unlocking. The series lives
only in the current desk session. See the [local API](provider-trial.md#multi-profile-series)
for the selection order and exact fields.

## What is checked again at launch

The preview reads the selected providers from one store. At launch the
app rechecks the selected accounts, their revision, cooldown, quarantine,
traffic allowance, provider limits and any newly opened store with the
same access ID. A changed selection or exhausted allowance can require
a fresh preview. No preview guarantees that a provider will accept a
request or charge the estimated amount.

Checks for up to 500 selected accounts read those accounts’ histories.
The full list still loads its own summaries. A damaged limits table can
block a comparison even when the damaged entry belongs to a different
provider.

## Stop and review

**Stop check** targets the displayed trial ID. Closing the panel leaves a running check active. Return through **Last comparison** to view progress or inspect the latest result. A stopped or interrupted run may have only some observations. A dash in the success-rate column means there were no conclusive checks.

For a single profile, **This comparison only** shows the recorded outcomes for this run. **Compare saved checks for the shared period** separately reads the last seven days across all open stores, for the same provider labels, profile and requested sample size. It can include earlier observations. Even a completed trial can lack a shared observation period. In that case the panel reports no comparable data.

### Repeated exits in a fixed sample

To measure repeated exits, save a profile with **exit lookup** enabled
before previewing the comparison. Use your own HTTPS endpoint that returns
one public IP as plain text or in a JSON `ip` or `origin` field. The trial
uses the existing response from each selected access. It sends no extra requests.

For each provider, `exit_diversity` gives the number of usable echoes
(`observations`), distinct addresses (`unique_exits`) and observations after
the first occurrence of each address (`repeated_assignments`). For example,
three usable echoes of one address count as two repeats. A zero observation
count means the trial could not measure diversity. Failed, ambiguous and
uncommitted responses do not contribute. A local country database is optional.

Single-profile exports and the series HTML include only counts. The
original series JSON omits exit metrics. The temporary comparison key and
per-access tags are discarded when the run finishes.
Ordinary saved history cannot reconstruct the counts. These numbers describe
the selected accesses during this trial. They cannot establish a provider's
pool size, rotation policy or consistency over time.

### Check the network and local denylist of each distinct exit

Set either or both variables in the environment that starts the application.
Only profiles with exit lookup enabled use these files.

| Variable | Local file |
| --- | --- |
| `PROXY_WORKBENCH_NETWORK_FACTS` | Absolute path to a [network classification CSV](../vpn/network-facts.md) |
| `PROXY_WORKBENCH_EXIT_DENYLIST` | Absolute path to a UTF-8 file with one IP or CIDR range per line |

The exit denylist is independent of the entry denylist. The comparison
reads both sources locally. No address is submitted for a reputation lookup.
Each distinct exit counts once per provider. The same address observed twice
at provider A and once at provider B counts once in each provider's table.
A missing or changed file makes its results unknown for the whole trial.
An address absent from the list has no match in that file. That does not
establish a good reputation or a safe connection.

## Single-profile response-body cost and anonymized export

To compare a bill for this exact trial, use **Export JSON with trial start and end times (UTC)**.
This second option includes timestamps and duration. The ordinary export
still omits them. See [Provider costs](provider-cost.md) for the comparison
command and conditions that exclude a trial from ranking.

After a comparison ends (even with errors, stopped early, or zero successes), you can enter optional **USD per GB** rates per provider and choose **Calculate cost** (`0` or `0.0000005`–`100000`).

- Calculations run strictly on the measured response bodies of this finished trial (`cost_basis: response_bodies_only`) without sending new requests, reading earlier history, or storing the rates as settings. Downloaded files include any entered rates.
- If a provider has zero successful checks, total response-body cost is still shown when traffic and a rate exist, while cost per success displays `—`.
- Your provider’s tariff invoice (transport headers, TLS/TCP handshakes, rounding, retries) may differ from this response-body estimate.
- Choose **Export anonymized JSON** (with or without rates) to download `provider-trial-anonymized.json` containing only sequential aliases (`provider-1`, `provider-2`, …), counts, optional cost figures, and an `incomplete` flag—without provider names, profile IDs, trial IDs, addresses, or secrets.

Choose **Save anonymized HTML** for an offline, printable copy of the
current comparison. It uses the rates in the form at the moment you click,
refers to the providers as `provider-1`, `provider-2` and so on, and omits the
site and exact trial times. Aliases refer to the current selection order.
Check the order before comparing two files. No further site checks are run.

For multi-profile history comparisons and HTML or full JSON reports, open **Compare my providers → Compare by sample size** and select **Equal samples from a shared period**. See the [trial API](provider-trial.md) and [sampling rules](provider-report.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
