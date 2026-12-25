# Prepare a local provider claim

Open **Sources → Provider claim from saved checks → Prepare a claim**.
This feature builds a plain-text letter from the same retained observations
as [Review a purchase](purchase-history.md). It never contacts a provider,
runs a new check, opens a payment page or sends a message.

## Select the purchase

1. Choose the exact provider label saved in **My proxies**. If an encrypted
   store is locked, unlock it separately before opening this panel.
2. Select an import day and storage location. Each choice shows a count
   for that UTC day. The form fills the first and last import times.
   Adjust the interval for a specific purchase if several orders were
   imported that day or a purchase spans multiple days. One report
   covers one provider in one store, with up to 500 current accesses.
3. Choose the check interval in UTC. The initial interval covers up to
   the most recent 24 hours, starting no earlier than the first import.
   Set how old evidence may be at review time. The default is 24 hours.
   Expanding the check interval alone does not make old evidence fresh.
4. Enter the actual ordered quantity and minimum working percentage.
   The initial quantity comes from the chosen import day, and the initial
   percentage is 100. Verify both against the order. The expected two-letter
   exit country, refund deadline and decimal MB traffic limit are optional.
   If a deadline is entered, end both intervals by that deadline.
5. Choose **Build the letter**. A mismatch between the imported count
   and the ordered quantity leaves delivery and the working share open
   for review. Import time is a local observation, not an invoice date.

## Interpret the evidence

The availability decision uses the existing `purchase-acceptance/1` rules.
A supported repeated failure requires two recent failures at distinct
times after the last pass. Missing, disputed and stale results remain
separate. Site failures, verification pages, rate limits, DNS failures,
network outages and ambiguous timeouts do not establish an access fault.
A later inconclusive check can make a previous failure disputed.

The minimum working count is the ordered quantity times the requested
percentage, rounded up. With matching quantities, confirmed working entries
can establish that the minimum was reached. A shortfall is reported only
when even treating every uncertain entry as working would be insufficient.
Otherwise the result stays unknown. The country check is separate and uses
saved HTTPS exit evidence. Mixed country observations are identified for
further review. An entry can appear under both availability and country.

The letter separates counts of individual checks from counts of affected
accesses. Numbered entries follow the local import order for this report.
For repeated failures it lists the two latest distinct observation times
and their categories. Compare the same provider, store and intervals if
you need to identify the corresponding entries privately. No endpoint,
login, password, provider label, access ID, website or raw error is included
by the report generator.

## Review and download

Choose a request for investigation or, when there are findings, replacement.
A request for refund review is available only while the entered deadline
is open and the recorded traffic is within the stated limit or no limit was
supplied. Local counters may be a lower bound. Only the provider can
confirm eligibility and billing.

Optionally edit the description in the browser. Keep it general. The editor
rejects digits, common credential markers, addresses and unsupported
punctuation. It cannot recognize every personal name or sensitive phrase.
Inspect the full preview and explicitly confirm that the text is safe to
share. The description stays in this tab and is never part of an API request.
Closing the panel, changing tabs, changing language or hiding the page
discards the draft.

**Download letter as TXT** rereads the evidence locally before saving
`purchase-claim.txt`. A changed assessment, deadline state or traffic total
requires a new review. The file contains the selected time ranges and
numbered findings. Keep it private and decide separately whether to send it.

## Desktop integration

The authenticated owner endpoint `POST /api/purchase-claim` accepts three
actions. `batches` takes a provider label. `preview` takes one storage scope,
the order quantity, minimum percentage and the purchase-history request
fields from the form. It returns an anonymous projection, a generation
time and a review digest. `confirm` takes the same inputs and the returned
digest. It recomputes the projection and returns only a decision. Inputs
cannot supply an existing report, a note, a destination or a file path.
The endpoint writes nothing. Rejections use fixed error codes.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
