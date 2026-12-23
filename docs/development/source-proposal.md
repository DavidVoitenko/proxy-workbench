# Suggest a public list for the catalog

Open **Sources → Add your own list address → Suggest a source**. You can compare a URL with the installed catalog and prepare a GitHub issue without changing your collection.

1. Enter a public HTTP or HTTPS list URL and choose its data format. Leave **Allow local addresses** off. Use a URL you have permission to access and share. Keep private feeds, credentials, query parameters, fragments and signed links out of this form.
2. Select **Check catalog** for a local lookup. A match shows its ID and **View catalog entry**. If the entry fails to load, the ID stays visible. Repeat the lookup to refresh the entry before enabling it. For an available but inactive source, **Enable this source** asks for confirmation, rechecks the match and includes it in the next collection. Looking it up does not download the list or enable anything.
3. Select **Preview and draft a suggestion** to request a bounded preview. The app checks the catalog again and skips the download if it finds a duplicate. Otherwise it contacts the list provider using the standard source preview. The provider may see your network address.
4. Review the selected format, availability and record counts. A partial preview covers only the records read before the limit. **The counts do not measure working proxies.** No individual proxy is contacted. An empty list can still have a draft.
5. For a sample, wait for the results described below. Click **Insert the reviewed public URL** only after you confirm the URL contains no private path or token. It is omitted by default.
6. Review the entire draft. Optionally [choose another repository](#send-a-proposal-to-a-different-repository). **Open a filled GitHub issue** asks for confirmation before opening the selected repository with the generated subject and body. This places them in the URL, which that host receives and which may remain in browser history. Nothing is submitted automatically.
7. For edits, additional notes or a long URL, use **Copy report** and **Open blank GitHub issue**. Paste only the text you want to share. Edited text is never included in the prefilled link. Post the issue yourself when ready.

## Send a proposal to a different repository

Leave **Other GitHub or Gitea repository** empty for the project’s GitHub
tracker. To submit to a fork or a self-hosted Gitea repository, sign in
to that server in your browser first. In the draft, enter its HTTPS
repository address, for example `https://git.example.org/team/catalog`.
Use a DNS name, an optional port and exactly two path components. Omit
credentials, query parameters, fragments and the `/issues/new` suffix.
An invalid entry disables both links. Neither link submits the form.

Check the host, owner and repository shown on the button before opening
it. The filled link puts the public list URL, counters and title in browser
history and sends them to that host. The blank link sends no draft. If the
host uses a different form or a template replaces the text, paste the
reviewed text manually. Check the contents before pressing **Submit** in
the repository. Closing the Workbench dialog resets this choice. Problem
reports always open the project's blank GitHub form.

### Verified workflow

A [Chrome test](../../tests/proxies/checks/test_suggestion220.py) uses the normal local job
runner and passes 50 synthetic list entries to separate loopback ports.
45 returned the expected HTTPS response through CONNECT and five refused
TCP. The test stops browser navigation and checks the generated link.
In an isolated Linux guest, a signed-in test account opened that exact
link on Gitea 1.25.4. Loading the form created no issue. A separate form
submission created one issue with identical title and body. A maintainer
read it, commented and closed it. No issue was sent to GitHub. The test
uses a local list and a private collection with all 50 entries approved.

## Run a sample from the draft

If a private collection, saved profile and background worker are available, the
preview offers a sample of at most 50 unique addresses from the bounded list
preview. Workbench keeps only endpoint IDs in the short-lived review and uses
the same selection when you change the profile. A truncated preview covers
only the portion the application received.

1. Choose a private collection you own and a profile revision whose targets
   you are authorized to check. Select **Review sample**.
2. Review how many sampled addresses belong to that collection. No member
   is added. A changed membership or profile invalidates the plan. If a new
   review fails, review your selection again before confirming.
3. Confirm **Check up to 50 saved members**. Workbench queues only the
   approved intersection, with two workers, one concurrent request per host,
   two starts per second, 100 requests, 60 seconds and 2 MiB maximum.
4. Keep the dialog open to insert the measured counters. If the job pauses,
   you can continue it as described below. If it finishes early, remaining
   addresses are shown without a successful verdict. Closing the dialog
   leaves the job under **Jobs**.

The preview expires in ten minutes. Reconnecting to an existing submission
uses its original job. No gateway publication is replaced. Local IDs,
tokens, request bodies and addresses never become part of the issue draft.
Review and submit it yourself.

## Continue or reuse a saved sample

After closing the dialog or restarting Workbench, reopen the draft and
select **Review sample** with the same private collection and profile.
Reopening through **Preview and draft a suggestion** contacts the list
provider as usual. The sample review reads local data only.

- For a paused job choose **Continue saved check** and confirm the remaining
  count. Only unfinished entries run, using the original job and remaining
  budget. **Refresh sample status** reconnects without starting any checks.
- For a finished job choose **Apply to form** to insert just that job's
  counts without checking members again. Expired observations are marked
  expired. Missing measurements stay unmeasured. Choosing **Check up to 50
  saved members** instead requests a new check and requires confirmation.

Workbench matches the latest sample for this collection and profile against
the normalized preview, format, sampling seed, profile settings and saved
membership. A different preview, changed profile or replaced member can
prevent a match. A local `source-sample` job with a requested size of 50
can match even if there were fewer than 50 addresses. Older jobs without
a sample checkpoint are unavailable here. You can still add a local JSON
report below.

## Include a local sample

Run [source-sample](source-assessment.md#sample-up-to-50-entries-for-a-source-proposal)
for the same list and format. If you request an optional check of your own
members, wait until the worker finishes, then generate a fresh report without
`--queue-check`. Choose **Add a source-sample JSON report** in the open draft.
The browser reads at most 8 KiB locally and inserts only the sample counts.
It rejects invalid totals, pre-check receipts and a different source format.
You can edit or remove the inserted text before copying. Close the draft
and reopen it to choose another file.

The saved report contains no URL or digest of the addresses. Only you can
confirm that it belongs to the proposed list. The separate live preview
checks the list format and availability without contacting any proxy.

The duplicate lookup compares the scheme, normalized host, effective port and path against primary, fallback and legacy catalog addresses. It does not follow redirects, resolve hostnames or compare files. Different addresses can still serve the same list. The network preview separately applies the collector's destination checks, including resolution of hostnames.

The automatic draft omits sample proxies, local settings, logs, error text and system details. The clipboard receives your edits exactly as written. Closing the editor clears the draft. It does not clear the system clipboard or remove a link from the address field.
