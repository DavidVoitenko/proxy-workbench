# Offline destination policy for a personal exit

Use `proxy_workbench.vpn.policy.policy` to validate a policy or review a destination before a request. It opens no sockets, performs no DNS lookup, and makes no system or application changes. It does not activate a gateway, a tunnel, or a firewall. A program must explicitly enforce the decision at its connection boundary.

## Review a policy

Save this example as `ci.json`. The ID is a placeholder for one reviewed personal access. An ID in a file cannot prove ownership or a successful check.

```json
{
  "schema": 1,
  "app": "ci-build",
  "exit_ids": ["aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"],
  "rules": [
    {"match": "private.example.test", "action": "block"},
    {"match": "*.example.test", "action": "allow"},
    {"match": "example.test", "action": "allow"},
    {"match": "93.184.216.35", "action": "block"},
    {"match": "93.184.216.0/24", "action": "allow"}
  ]
}
```

```sh
python -m proxy_workbench.vpn_policy validate ci.json
python -m proxy_workbench.vpn_policy dry-run api.example.test --file ci.json --app ci-build --exit-id aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa --answer 93.184.216.34
```

Use `-` for standard input. Supply a host, IP or HTTP(S) URL without credentials, query or fragment. Keep secrets out of the command line. For a name, repeat `--answer` for every address in the synthetic DNS answer. Use no answers for a literal IP.

The example matches rule 2 and reports `destination: "allow"` with `action: "block"` and `reason: "verification_required"`. The CLI accepts no assertion of trust or health. It only simulates the destination check. Omitting the answer yields `resolution_required`. Adding a second answer of `127.0.0.1` yields `unsafe_address`. The explicit denial for `private.example.test` takes precedence even with a public answer.

Status 0 means the validation or simulation completed, including a refusal. Status 2 means invalid input, invalid policy or a file error. Treat neither status nor the preview's `destination` field as authorization. The JSON summary omits names, addresses, paths, credentials and policy contents.

## Check sensitive destinations

Every policy uses the [built-in domain list](../../proxy_workbench/vpn/sensitive.py). It covers selected banks and payment services (`finance`), mail providers (`mail`), sign-in services (`accounts`), password managers (`passwords`), government services (`government`), healthcare (`health`), exchanges and wallets (`crypto`) and corporate sign-in (`organization`). The list ships with the application and needs no download.

[Sources of the bank domains](finance-domain-sources.md) name the page of each bank in France, Germany, Italy, Japan, Poland and Spain, and those of the payment services. A match also covers subdomains. Other services on a shared parent domain are not selected.

Inspect an address against the example policy, even before selecting an exit.

```sh
python -m proxy_workbench vpn-policy explain accounts.google.com --file ci.json
python -m proxy_workbench vpn-policy explain api.example.test --file ci.json
```

The first address matches the built-in `accounts` category. The example policy has no permission for it, so `reason` is `default_block`. The second address matches rule 2 and needs a DNS answer. Use `--blocklist` to include the same filter as in a dry run. The explanation always reports `action: "block"` and `simulation: true`. It evaluates the destination without application, exit or DNS evidence.

- `required_exit: "owner_approved"` applies to every destination. Both verified third-party nodes and untrusted exits are ineligible. There is no direct fallback.
- `builtin_categories` and `local_categories` give all matching categories. Only this explicit local explanation displays them. Keep it out of shared logs.
- `sensitive: true` means the name requires a matching profile and bound DNS evidence if permitted by the rules. A base denial or blocklist denial still takes priority. A blocklist exception cannot remove the profile requirement.
- `sensitive: false` means no suffix matched. The list is incomplete. It cannot recognize every alias or establish ownership. A literal IP or invalid target has `sensitive: null`.

The [public gateway and group ports](../gateway/route-policy.md#sensitive-sites-on-shared-pools)
also apply the built-in name restrictions before opening an upstream connection.
Group rules cannot override these restrictions.
A visible HTTP or CONNECT `Host` can identify a protected name even when
the target is numeric. If a client supplies only an IP, the public gateway
can check only the address. It cannot infer a service from a shared IP.
A personal gateway remains subject to its own destination and device restrictions.
Local extensions of a VPN policy apply to that policy only.

### Compare the three trust classes

Use the same policy with a URL or an explicit port. The optional `--transport` accepts `tcp` (default), `udp` or `quic`.

```sh
python -m proxy_workbench vpn-policy explain https://api.example.test --file ci.json
python -m proxy_workbench vpn-policy explain api.example.test:53 --transport udp --file ci.json
```

Read `classes.own.reasons`, `classes.verified.reasons` and `classes.untrusted.reasons` separately. Every row reports `action: "block"`. The first reason for `own` is the top-level `reason`. An unsupported transport takes priority there. The rows retain any rule or blocklist denial as well. Add `--app ci-build` to check the application ID. A different ID makes all three classes ineligible.

`traffic_candidate` answers whether this destination and transport can proceed to separate checks for that class. A false value rules out the combination even with successful measurements. A true value confers no trust or permission. The batch report calls this map `traffic_candidates`. The current personal policy always returns `when_unavailable.action: "block"`, `direct: false` and `downgrade: false`. There is no automatic switch to a weaker class.

| Class | How to read the first example |
| --- | --- |
| `own` | Rule 2 matches. `resolution_required` and `verification_required` mean the application still needs the name's full answer set and current evidence for a listed, owner-approved exit. |
| `verified` | `unapproved_exit` blocks use here. `node_admission_required` and `verified_tls_or_reality_required` identify missing independent admission and transport verification. A node operator can still see the destination. |
| `untrusted` | `unapproved_exit` also applies here. The selected name and TCP port 443 alone cannot establish admission, application identity, a TLS handshake or trusted encrypted DNS. |

For a protected name, both third-party classes show `sensitive_owner_only`. A permitted protected name still needs a matching owner profile and a DNS answer bound to its check. A literal IP leaves sensitivity unknown. An unmatched or blocked site cannot satisfy the untrusted class's site selection requirement.

For the second example, all three rows include `unsupported_transport`. The untrusted row also reports `tcp_443_required` and `plaintext_dns_forbidden`. That class would require a selected application and site, recognized TLS over TCP 443 and a trusted DoH or DoT resolver. A bare host supplies no port. An HTTP URL remains cleartext even on 443. An HTTPS URL supplies a default port but leaves `tls_unconfirmed`.

The explanation uses only the target and policy. For a comparison with captured data, use the batch command below. Neither command starts a canary, tracks session lifetime or grants an exception, direct route or downgrade.

### Screen a batch of saved measurements

Use `admission` to decide which entries warrant a separate check. Supply a policy, the application being evaluated, an independent reference and saved captures from one network. Keep both data files private. They can contain addresses, headers and response bodies. Use only a controlled, credential-free HTTPS service with stable content, headers and DNS. Keep the reference under your control, separate from the provider and measurement file.

This synthetic example uses the earlier `ci.json`. Run it in an empty private working folder with the package available. The example creates two files and refuses existing names. Its short placeholder strings illustrate the comparison format only.

```sh
python - <<'PYTHON'
import base64, json, time

now = int(time.time())
def capture(body):
    parts = dict(body=body, certificate=b"example leaf", spki=b"example key",
                 headers=b"Content-Type: application/octet-stream")
    return dict({k: base64.b64encode(v).decode() for k, v in parts.items()},
                dns=["93.184.216.34"])

page, file = capture(b"page"), capture(b"file")
shared = dict(schema=1, network_id="e"*64)
reference = dict(**shared, page=page, file=file, own_ips=["93.184.216.35"],
                 screening=dict(at=now, checked=[], hosting=[], xbl=[], sbl=[], firehol1=[]))
attempts = [dict(probe_id=f"{i:064x}", at=now-age, page=0, file=1, echo="")
            for i, age in enumerate([600, 5])]
checks = dict(**shared, captures=[page, file], exits=[dict(exit_id="a"*64, attempts=attempts)])
for path, value in [("reference.json", reference), ("checks.json", checks)]:
    with open(path, "x", encoding="utf-8") as f:
        json.dump(value, f)
PYTHON
python -m proxy_workbench vpn-policy admission https://api.example.test --file ci.json --app ci-build --reference reference.json --measurements checks.json
```

The first entry has `number: 1` and two matches. Its `classes.own.next_check` is `review`, inviting an independent ownership and connection check. The other classes are blocked for insufficient observation, missing judge evidence and missing reputation data. Change the first attempt's `page` in `checks.json` to `1` and repeat the command. The first page now differs from the reference. Every class reports `page_body_changed` and the entry has `excluded: true`, despite the later match.

Read `reasons` for screening failures and `route_reasons` for the separate connection restrictions from `explain`. Every `action` stays `block`, even with `next_check: "review"`. An ID match alone never establishes ownership. The verified class still needs independent node admission and full TLS verification or a validated Reality key. The untrusted class still needs actual TLS, application identity and trusted encrypted DNS. Sensitive names block both weaker classes. The same optional `--transport` and `--blocklist` apply. The command creates no exit, modifies no pool and opens no connection.

#### Verify an approved reference

For a repeatable review, record the SHA-256 of the approved `reference.json` in a separate trusted location at approval time. Enter that saved value as `APPROVED_SHA256` before running the following command. Never derive it from a candidate reference at review time or take it from a measurement provider.

```sh
python -m proxy_workbench vpn-policy admission https://api.example.test --file ci.json --app ci-build --reference reference.json --reference-sha256 "$APPROVED_SHA256" --measurements checks.json
```

Supply one digest of 64 lowercase hexadecimal characters. It covers the exact reference file bytes, including the network ID, both captures and screening snapshot. Even a formatting change requires a new approval. Every exit in the current batch and earlier files uses that same reference. A different digest stops the whole comparison with status 2 and `reference_digest_mismatch`. A matching digest gives `reference_pinned: true`. The measurement files themselves remain unauthenticated. Omitting the digest in either the CLI or Desktop gives `reference_pinned: false`.

#### Save and verify a batch decision

Keep a decision when you need to repeat a review or move between Desktop and the CLI. Keep the approved reference digest separately. Using the example above, save the first decision in a new file inside a private directory. Later, supply that file along with all the original inputs.

```sh
python -m proxy_workbench vpn-policy admission https://api.example.test --file ci.json --app ci-build --reference reference.json --reference-sha256 "$APPROVED_SHA256" --measurements checks.json --save-review exit-review.json
python -m proxy_workbench vpn-policy admission https://api.example.test --file ci.json --app ci-build --reference reference.json --reference-sha256 "$APPROVED_SHA256" --measurements checks.json --check-review exit-review.json
```

Both options require the independent digest. Use one option once, with regular local files throughout, without symlinks or stdin. Saving refuses existing output names. For the split example below, use `--measurements current.json --history earlier.json` in both commands. Include the same optional compiled blocklist. Preserve every original byte, even line endings. Archive order may vary. Exit order in the current file must stay the same.

The saved JSON contains row numbers, the calculation time, input fingerprints and a checksum of the simulation. It omits addresses, names, credentials, the actual reference pin, network and exit IDs and capture contents. Keep it private because fingerprints can link reviews and someone could guess a destination by testing possible inputs. Checksums cannot authenticate who made a decision, establish ownership or detect coordinated replacement of all files. Protect your originals independently.

- `review.classes` in the CLI output summarizes the **current** calculation. Each class lists the row numbers needing independent review and counts the remaining ineligible rows. `review.excluded` identifies mismatches. Every action remains `block`.
- `--check-review` reconstructs the earlier simulation at its recorded time using the supplied files, then shows the current result. `comparison.age_seconds` is the age of the saved decision. `comparison.expired` becomes true at 900 seconds or earlier if screening freshness, the 24-hour counts, a class result or a quarantine step changes. Examine `comparison.changed_exits` in the current report. An expired decision can be reproduced for inspection. It never replaces a fresh calculation.
- A different application, exact target including path, transport, policy, filter, reference, current measurements or history invalidates the comparison. The error indicates which input to check. A malformed, future-dated or irreproducible decision also stops the check with status 2. Compare the original files and trusted digest, then run a separate review for changed inputs. Status 0 includes expired and fully blocked results.

#### Understand a change on replay

Read `comparison.expiry_reasons` first. The saved calculation can reach its 15-minute limit (`review_age`), the independent reputation snapshot can reach 24 hours (`screening_expired`), or one or more exit results can change (`exit_changed`). Several reasons can apply together. The first two can expire a decision even if no row changed.

Find an exit by its current file position in `comparison.changes[].number`. Only changed rows appear. Each row has two sections.

- `classes` lists only affected classes. Compare `before` and `after` for the separate review step, then inspect `added_reasons` and `removed_reasons`. A blocked class can gain a new reason. A reason can also disappear when evidence expires. For example, a stale reputation snapshot can replace `xbl_listed` with `fresh_screening_required`. Verify the listing independently before drawing any conclusion.
- `evidence` gives the previous and current values of changed fields. A latest check reaching 900 seconds changes `canary_fresh` to false. As attempts leave the 24-hour window, `checks_24h` and `matches_24h` can fall. For an excluded exit, check `next_step`, `recheck_matches_24h` and `fresh_current_match` for changes in quarantine. A ticking countdown alone leaves the result unchanged.

For example, when the reputation snapshot expires but two recent checks still match, `verified` and `untrusted` can move from `review` to `blocked` while `own` stays at `review`. All three still block traffic. The comparison never assigns a class, lifts an exclusion or modifies the saved decision.

#### Read the quarantine deadline

Each exit has `quarantine: null` until the supplied records show a difference. A missing part alone fails that attempt. An observed difference in any available part, even on an incomplete transfer, excludes the exit for all three classes. `mismatched_attempts` counts each affected attempt once. `last_reasons` describes the most recent difference. Each class retains all mismatch reasons across the supplied files.

Use `quarantine.next_step` in the JSON report to plan another check.

| Value | What to do |
| --- | --- |
| `wait` | Wait until `until` (Unix seconds), 24 hours after the latest mismatch. `remaining_seconds` rounds up. Another mismatch restarts the interval even if the reason is identical. |
| `repeat_page_and_file` | Collect two independent full matches of both the page and the file at or after the deadline. `recheck_matches_24h` counts only those still within the last day. The latest current attempt must also match and be under 900 seconds old (`fresh_current_match`). |
| `investigate_mismatch` | Repeat checks meet those conditions. Investigate the earlier discrepancy independently, including possible certificate renewal or changes to controlled content. Retain the original records. |

For example, a changed page at 10:00 UTC on Monday followed by a replaced certificate at 12:00 UTC moves the earliest repeat check to 12:00 UTC on Tuesday. Investigation is required from the first discrepancy. Expiry and clean rechecks never clear `excluded` or grant a route. The report uses only the files provided on each run.

#### Check the same files in Desktop

1. Open **Sources**. If the VPN tools are hidden, choose **Show VPN setup for this session** and confirm the reload. Open **Check exit trust** on the same page.
2. For the example above, enter `ci-build` and `https://api.example.test`. Leave **Transport** on TCP. Select `ci.json` as the policy, `reference.json` as the independent reference and `checks.json` as the current measurements. Select a compiled blocklist if your policy uses one.
3. For a split batch, replace `checks.json` with `current.json` and select `earlier.json` under **Earlier measurements**. See [how to split the example](#include-earlier-measurements-in-a-review). Include up to eight disjoint earlier files each time. Including both a full file and its parts repeats checks and invalidates the report.
4. If you saved a trusted digest at approval time, paste it into **Approved reference SHA-256**. A mismatch stops the comparison for every exit. With the field empty, the report states that no SHA-256 was supplied.
5. Choose **Check saved measurements**. Select an exit by its position in the current file. Compare the history count, full matches in the last day, age of the latest check and reasons under all three classes. A mismatch from history excludes the exit even after a clean latest check. **Needs separate review** still leaves traffic blocked. No exit is assigned and no direct fallback is enabled.

The three totals cover the whole batch. An exit can appear under more than one class. For example, two fresh matches may warrant a personal ownership check while both third-party classes lack enough observations. Even if every row needs separate review, traffic stays blocked.

With the approved digest supplied, choose **Save current batch decision** and keep the downloaded `exit-review.json` private. To verify it, select **Saved batch decision** along with every original file and enter the same application, target, transport and approved digest. Choose **Check saved measurements**. Desktop shows the age of the saved calculation, flags expired results and lists the first 20 affected exit numbers per notice. The exit selector marks every changed result and every row needing repeat checks, including those beyond the first 20.

Select a changed exit and read **Saved review → Current review**. Arrows show changes to counts, quarantine steps and eligibility for separate checks. Look for **New reason** under each class and verify any previous reasons that disappeared. See [how to interpret the comparison](#understand-a-change-on-replay).

If a file changed, restore it from an independent copy. **Remove saved decision** clears only that selection so you can start a new review. Refresh old page and file checks after any quarantine wait. For expired reputation data, obtain an updated independent snapshot and approve the new reference separately. The decision file limit is 64 KiB.

For an excluded exit, **Quarantine** shows the number of affected checks and what changed in the latest mismatch. The remaining wait (hours, minutes, seconds) is a snapshot at review time. Use the UTC deadline to plan new measurements. Run the review again with the updated files and full history to see how many recent matches qualify after the wait. Even with two matches, a stale or incomplete latest check still calls for a repeat. Investigate every discrepancy separately. Desktop never lifts the exclusion.

Keep logins, passwords, banking, email, government, health, wallet and work data off third-party exits. A node operator can see destinations. An untrusted proxy can also change cleartext traffic. A missing protected-name match is no guarantee that a service is safe.

Desktop sends the selected file contents to its local session for the same offline comparison as the CLI. The report identifies rows by number. It saves neither captures nor history. Edits invalidate the displayed result. Close the panel or choose **Clear inputs and results** to clear the selection. The complete Desktop request, including JSON encoding, must fit in 32 MiB. Use the CLI for larger requests within the limits below, keeping the full history.

#### Test a destination and save a restricted profile

Open **Sources → Check exit trust**. Enter the application ID, target and destination policy, plus the compiled blocklist if used. Select **Test destination rules**. This step ignores measurement files, saved decisions and the reference digest. Try an allowed HTTPS URL, a blocked subdomain, a protected site and UDP. The result explains each class and shows what happens without an approved exit. Testing leaves traffic, local access settings and the vault untouched.

To save a single route, prepare a policy for an executable name such as `ci-build`. The name must fit the application ID syntax below. Use the actual 64-character personal exit ID in both the policy and the current measurements. For example, take the part after `exit-` in the proxy name of your own previously reviewed Clash export. A row number, the shorter My proxies access ID or a provider label cannot replace this ID.

For `https://api.example.test/ready`, a minimal `personal.json` looks like this. Replace the placeholder ID and example domain with your own before checking.

```json
{
  "schema": 1,
  "app": "ci-build",
  "exit_ids": ["aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"],
  "rules": [{"match": "api.example.test", "action": "allow"}]
}
```

1. Use a standard HTTPS URL on port 443 under your control. Choose a DNS name outside the protected lists. A policy containing any IP denial cannot be reduced to a name rule because the client may resolve addresses independently. Keep such a policy in the trusted application. The earlier mixed `ci.json` example illustrates this restriction.
2. In **My proxies**, run the ordinary check on the **exact URL**, including the path, with your own HTTPS proxy at a public IPv4 address. Use the default GET and response requirements. The latest successful check must still be unique and under 180 seconds old at download. A custom CA, custom response test or different URL requires its own separate workflow.
3. In **Check exit trust**, supply your independent reference SHA-256, measurements and all history as above. Select **Check saved measurements**. Choose the corresponding entry under **Exit number in current file**. Only a current result eligible for separate personal review can offer a profile. Clear an expired saved decision and repeat the check with current evidence.
4. Select **Choose a personal exit for this result**. Pick the matching access, review the process name, site and exit number, then confirm that you trust the selected access. For an access in an encrypted file or the system vault, you can also select **Remember this fingerprint privately on this device for checks after restart**. It starts unchecked each time. Session-only access disappears on restart and has no such option. Choose **Save device profile**. After checking the original files, current access and most recent check, Desktop asks for a separate file confirmation. Confirm within two minutes. Changes to the access, policy, evidence or delivery session can invalidate this confirmation.

Cancelling the file confirmation clears the access selection and downloads nothing. Choose the access again to retry. If evidence expires while Desktop prepares the file, repeat the checks with fresh measurements. The two-minute confirmation window cannot extend the validity of any earlier check.

The private `personal-destination.yaml` contains a Clash rule for **one process name, exact domain and TCP port 443** through the selected personal proxy. It rejects UDP and unmatched traffic, including other subdomains, and lists no alternate or direct exit. Protect the file because it contains the server address, process, site and exit tag. It omits credentials. Supply them separately in the client if needed. No subscription, listener, TUN or system route is activated.

The client must support process lookup and compound rules. Keep the profile in rule mode. A process name cannot authenticate the application. The rule applies to every path on that host and port. It cannot verify TLS or pin DNS answers. The downloaded file cannot enforce future expiration or revocation. Discard it on any change to the access or rules. Use the in-process decision below for live checks, especially for sensitive sites.

For a syntax check, use `mihomo -t -d <empty-private-directory> -f <absolute-profile-path>` with networking disabled. To test actual process selection, HTTPS delivery and an outage, follow the [isolated application experiment](#apply-a-reviewed-profile-in-an-isolated-https-application).

Test the original, unedited file offline against the same policy. Include the same optional `--blocklist` each time. Substitute the host, application name and policy file you used.

```sh
python -m proxy_workbench vpn-policy explain https://api.example.test/ready --app ci-build --file personal.json --profile personal-destination.yaml
python -m proxy_workbench vpn-policy explain https://other.example.test --app ci-build --file personal.json --profile personal-destination.yaml
python -m proxy_workbench vpn-policy explain api.example.test:443 --transport udp --app ci-build --file personal.json --profile personal-destination.yaml
```

For a matching process, name and TCP port, `profile.when_available` is `own`. The other two examples give `block`. All three report `profile.when_unavailable.action: "block"`. A bare name has no port. Even an HTTP URL explicitly using 443 can match the TCP rule. The simulator checks the closed profile structure and listed exit tag, with no DNS or connection. It cannot authenticate the file, server or ownership. Unsupported rules, extra routes, credentials and changed effective permissions can cause `invalid_profile`. The original top-level action stays `block`.

#### Recheck an existing personal profile

Use **Sources → Check exit trust** before reusing a downloaded profile. Stop using it whenever access, trust, the network or rules change. Desktop cannot revoke a copy already imported into a client.

1. Enter the application ID, exact HTTPS URL and TCP. Supply the current policy, compiled blocklist if used, independent reference, approved reference SHA-256, current measurements and all earlier batches. In **My proxies**, the same access must have a successful check of this exact URL less than three minutes old.
2. Select the original download under **Existing personal-destination.yaml (optional)**. Use the unedited UTF-8 file (up to 16 KiB) without credentials. Choose **Check saved measurements**, then the matching **Exit number in current file**. An ineligible row shows the reason for rejection immediately.
3. Click **Choose a personal exit for this result**, select the original access, then click **Check existing profile**. Comparison mode has no trust checkbox or download action. Desktop recalculates the result from the supplied inputs, checks the current access and its latest check again, and compares the file locally. It sends no probe and grants no traffic rights.

| Result | What to do |
| --- | --- |
| **Keep the file** | The exact bytes, owner, access revision, scope, rules and approved reference match a confirmed export. Check again by the displayed UTC deadline or immediately after a change. |
| **Replace the file** | The file fits the current route but Desktop cannot confirm the original binding. It may have been cleared, lost or superseded. Stop using this copy. If you still trust the access, select **Clear inputs and results** and follow the separate save procedure above. |
| **Reject the file** | Do not use the file. Check the indicated issue, including stale or failed measurements, a changed access or a blocked destination. Discard altered files. Even an added rule, different proxy port or formatting change fails the exact comparison. |

By default, Desktop remembers up to 64 confirmed files in memory for the current delivery session. If you opted in at download, Desktop also retains up to 64 fingerprints in the private `vpn-policy/profiles.sqlite3` store under the local data folder. The index contains opaque fingerprints, random salt and an integrity check. It contains no profile, login, password, name, address, path, token or measurements. The newest confirmation for identical bytes supersedes the older one. Saving those bytes again with the option off removes their persistent fingerprint.

**After restarting Desktop**, use the same local owner, data folder and original vault. Unlock the vault if needed. Run a new successful check of the exact URL for the same access in **My proxies** and collect a new matching page and file measurement for this exit after startup. Supply the original reference and independently approved digest, exact policy and blocklist files, current measurements and full history. Leave the saved decision field empty and repeat the three steps above. An old personal check, measurement or decision cannot establish a match after restart. A changed access, missing or damaged index or new rules cannot produce **Keep** from that fingerprint. Review any change separately before issuing another file.

**Forget profile fingerprints** asks for confirmation, then removes all profile fingerprints from memory and local storage and cancels pending file confirmation. This works even if the private index is damaged. It leaves the downloaded files and personal accesses untouched. **Clear inputs and results** only resets the form.

Comparison never retrieves credentials from the vault. Desktop checks the selected copy and supplied evidence at review time. It cannot verify the running client, omitted history, future changes or a local owner who restores an older copy of the entire data folder. All three traffic classes remain blocked in the report, with no direct fallback.

**Input contract**

- Use regular UTF-8 JSON files without duplicate or extra fields. Limits are 4 MiB for the reference and 32 MiB for measurements, 4,096 captures, 1–1,000 distinct exits, and up to 4,096 attempts per exit. Supply lowercase 64-digit hexadecimal identifiers. A different network fingerprint, duplicate attempt ID or second within one exit, future timestamp, invalid capture index or invalid encoding refuses the batch with status 2. A completed report returns 0 even if all entries fail. Entries are numbered in input order. No addresses, exit or network IDs, captured bytes or file names appear in the report.
- Supply actual bytes in standard Base64 for the complete body, DER leaf certificate, DER public key (SubjectPublicKeyInfo) and a consistent set of stable response headers. Include all DNS answers as distinct canonical IPs, up to 32. The reference page and file must have different bodies. The tool compares SHA-256 digests and unordered DNS sets. It cannot validate the supplied DER, the certificate chain or the association between captures and a remote peer. A legitimate certificate renewal or changed response also triggers exclusion and needs investigation.
- Store captures once and use zero-based indices for each attempt's page and file. Use `null` for a missing capture or unavailable part. Keep every observed part after a failed transfer. Missing data fails the attempt. Any observed difference, including on an incomplete or old attempt, excludes that exit across all supplied history. Preserve historical mismatches in your own records. Supply older files with `--history` for every review. The report cannot detect omitted history or persist a ban between runs.
- Supply a distinct `probe_id` and Unix second `at` per independent attempt. `matches_24h` counts checks where both captures matched in full during the previous 86,400 seconds. All classes require two matches, a successful latest check under 900 seconds old, a listed exit ID and the selected app. The weaker classes also require at least 24 hours between first and last observation, 20 checks within the last day and at least 90% matches in that window. Distinct IDs and times prevent simple replays. The tool cannot authenticate observers, prove independence or verify history completeness.
- For both weaker classes, include the latest judge echo as an ASCII string (up to 4,096 characters), or an empty string when unavailable. The built-in classifier checks the echoed exit address and proxy headers against `own_ips` from your direct judge baseline. Only an elite result qualifies for review. Supply an independent `screening` snapshot under 24 hours old. Include in `checked` only addresses with complete results for network type, Spamhaus XBL, Spamhaus SBL and FireHOL level1. Include the respective subsets in `hosting`, `xbl`, `sbl` and `firehol1`, up to 4,096 addresses per list. The latest exit address must be public, checked, in hosting and absent from all three lists. No reputation lookup is performed. Keep unknown addresses out of `checked`.

### Include earlier measurements in a review

Use one `--measurements` file for the current batch and up to eight `--history` files for earlier observations from the same network. For example, split the two attempts in the preceding `checks.json` into separate files. The original remains unchanged.

```sh
python - <<'PYTHON'
import json
from pathlib import Path

checks = json.loads(Path("checks.json").read_text(encoding="utf-8"))
entry = checks["exits"][0]
for index, name in enumerate(("earlier.json", "current.json")):
    row = dict(entry, attempts=[entry["attempts"][index]])
    with open(name, "x", encoding="utf-8") as output:
        json.dump(dict(checks, exits=[row]), output)
PYTHON
python -m proxy_workbench vpn-policy admission https://api.example.test --file ci.json --app ci-build --reference reference.json --measurements current.json --history earlier.json
```

With two clean attempts less than a day old and the last one under 900 seconds old, the personal exit reaches `review`. If the first page was changed, the result shows `history_excluded: true` and `page_body_changed` for all three classes. Even a capture older than 24 hours can exclude the exit. Every action remains `block`.

- The current batch sets the row numbers. Each archive may contain a subset of those exit IDs in any order. An unknown ID gives `history_exit_missing`. Include an entry with empty `attempts` in the current batch to review an exit without a new check. It remains blocked with `measurements_required`.
- Use the same independent reference for every batch. Each file has its own capture indices. An archive attempt later than the latest current check for that exit gives `history_newer_than_current`. Repeated probe IDs or timestamps for one exit, even across files, invalidate the entire report. Use disjoint batches. The 32 MiB, 4,096 captures and 4,096 attempts per exit limits apply across all measurement files together.
- `history_checks` counts archived attempts included in `checks`. The 24-hour counters use only recent attempts across all files. `latest_age_seconds` and the judge echo come from the latest current attempt. The report gives the independent reputation snapshot's age in `screening_age_seconds`. At 86,400 seconds `screening_fresh` becomes false and both weaker classes require a new snapshot. A fresh snapshot can still lack a result for the exit.

### Extend the list locally

Add the following optional top-level field to `ci.json`. Use domains reviewed by the owner or organization, including separate sign-in, recovery and payment services. These examples are synthetic. Adding a parent or child under another category preserves every built-in match. There is no exclusion, disable flag or replacement catalog in the policy.

```json
{
  "sensitive_domains": {
    "mail": ["mail.example.test"],
    "finance": ["bank.example.test", "payments.example.test"],
    "accounts": ["login.example.test"],
    "passwords": ["vault.example.test"],
    "government": ["services.example.test"],
    "health": ["clinic.example.test"],
    "crypto": ["wallet.example.test"],
    "organization": ["sso.example.test"]
  }
}
```

Include any nonempty subset of these categories. Each must contain a nonempty array. Use up to 1,024 distinct local domains in total. The policy rejects unknown categories, duplicate local names after normalization, wildcards, URLs and IP addresses. A name protects itself and every subdomain. For example, `login.mail.example.test` matches `mail.example.test`, while `notmail.example.test` does not. Both the entries and every label of an allowed target name must round-trip through Python's IDNA codec. This includes prefixes allowed by a wildcard. Use the corresponding ASCII IDNA form for base rules, targets and DNS evidence. Case and a single final dot are insignificant.

```sh
python -m proxy_workbench vpn-policy validate ci.json
python -m proxy_workbench vpn-policy explain login.mail.example.test --file ci.json
python -m proxy_workbench vpn-policy dry-run login.mail.example.test --file ci.json --app ci-build --exit-id aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa --answer 93.184.216.34
```

Validation reports a local `sensitive_count` of 9. The explanation identifies the local `mail` category. The dry run returns `sensitive_profile_required` and blocks the destination even with an answer. Neither validation nor the dry run includes the domain or its category.

For a matching name, `Policy.decide` requires all normal checks plus a current profile ID matching the owner-approved exit check and a fresh DNS answer bound to that very check. A policy containing local additions or a name permission overlapping a built-in suffix refuses otherwise allowed literal destinations with `sensitive_name_required`. This includes a wildcard such as `*.google.com` covering `accounts.google.com`. The IPv4 lab exporter is unavailable for those policies. Other explicit IP permissions still require an owner-approved exit. Never substitute an IP for a requested name.

The policy ID includes the built-in list and the local additions. Obtain fresh checks after upgrading from an earlier version without built-in protection, after a catalog change or after editing local categories. Review each new authority and redirect independently. Only callers of `Policy.decide` enforce this policy. It does not configure system-wide traffic filtering.

## Apply a local domain blocklist

The optional `--blocklist` flag takes one compiled [domain blocklist](domain-blocklist.md). To try it with the example policy, put the single line `||ads.example.test^` in a local file named `filters.txt`. Run these commands from the repository root.

```sh
python -m proxy_workbench domain-blocklist compile filters.txt --strict --output blocklist.json
python -m proxy_workbench vpn-policy validate ci.json --blocklist blocklist.json
python -m proxy_workbench vpn-policy dry-run ads.example.test --file ci.json --app ci-build --exit-id aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa --blocklist blocklist.json
```

Validation reports `blocklist_count: 2` for the exact name and its subdomains. The preview reports `domain_blocked` before requiring an answer for either `ads.example.test` or `a.ads.example.test`. Its rule number still points to the original policy. A different name such as `api.example.test` continues through the usual checks. The blocklist itself does not match IP literals.

Only a base permission can reach the filter. An owner exception removes the extra denial for that name. It cannot change a base refusal, skip address checks, confirm an exit or select a direct route. A missing, malformed or repeated list argument fails the command. Without the flag, the CLI reads no blocklist. The VPN policy commands do not write to either file.

In Python, pass the compiled document explicitly. The policy takes an immutable snapshot. The application must create a new policy when it changes the list. Adding, removing or changing the filter or its exceptions changes the policy ID and invalidates earlier exit evidence.

```python
from proxy_workbench.domain_blocklist import read_document
from proxy_workbench.vpn_policy import Policy

policy = Policy(reviewed_json, blocklist=read_document("blocklist.json"))
```

The filter applies to both `preview` and `decide`. The IPv4-only lab exporter refuses filtered policies with `unsupported_rules`. No DNS service or operating system filter is installed.

## Rules and limits

- Each document names one application or CI identity. Use 1–63 lowercase ASCII letters, digits, underscores or hyphens, starting with a letter. Bind this ID to the authenticated caller outside this module. The identifier cannot authenticate a process or client.
- Use 1–1,000 distinct 64-digit lowercase hexadecimal [personal exit IDs](../development/vpn-foundation.md). Choose one exit explicitly. No direct connection, group change, country routing, IP rotation or fallback is available. The ownership requirement applies to every destination, including sensitive sites.
- The [group-port parser](../gateway/route-policy.md) supplies exact names, subdomain wildcards, IP literals and strict CIDR prefixes. Case and a final dot are insignificant in DNS names. A wildcard excludes its parent. Ports and paths do not change a rule. The first matching rule wins. An empty list or unmatched target blocks the request.
- Allow rules must name a qualified domain or public address. Limit an IPv4 permission to a /24 or narrower and IPv6 to a /64 or narrower. Use wildcards only for namespaces under your control. This component has no public suffix or domain ownership database.
- The only permitted overlap is a specific block before a broader allow. Duplicate or shadowed patterns, ambiguous order, extra fields and duplicate JSON keys invalidate the whole document. Limits are 256 rules and 128 KiB.
- Localhost, local networks, metadata addresses, multicast, scoped and mapped IPv6, transition ranges and nonpublic answers are refused. Every answer to an allowed name must pass this check and avoid any explicit IP denial. A name permission does not require an additional IP allow rule. An IP permission alone never grants access to a name.

## Application contract

Construct evidence only inside a trusted integration. Never deserialize it from a request, configuration, provider or CLI. Select a current, independently owner-approved `Exit` with a public IPv4 server literal. Check that the selected access is active, in budget, outside quarantine and still approved. Use the actual result and timestamps from a check for this exact access and policy.

```python
from proxy_workbench.vpn_policy import ExitCheck, Policy, Resolution

policy = Policy(reviewed_json)
# Capture the exact Exit, access revision, policy and profile at check time.
check = ExitCheck(checked_exit, checked_revision, checked_policy_id,
                  check_status, checked_at, check_expires_at,
                  profile_id=checked_profile_id)
resolution = Resolution(canonical_name, tuple(all_answers), resolved_at,
                        dns_expires_at, check=check)
decision = policy.decide(target, app=authenticated_application, exit=current_exit,
                         revision=current_revision, check=check, resolution=resolution,
                         profile_id=current_profile_id)
```

Only `decision.action == "allow"` permits this TCP destination on the selected exit. For a literal IP, omit `resolution`. The policy ID hashes the normalized rules, application and sorted ID list. The check must have status `passed` and the same policy ID, positive revision and exact in-memory exit. A rotated password keeps the exit ID but invalidates the old check. Both evidence types use Unix seconds and expire at the earlier of the supplied expiry and 180 seconds after measurement. Future timestamps and a missing or incomplete resolution are refused. The trusted resolver must supply all answers, up to 32. IPv6 requires independent positive forwarding evidence on the exit.

TCP is the default. A trusted in-process caller may request UDP only for an owner-approved SOCKS5 exit with independent positive UDP evidence, an exact current profile and a separate fresh `ExitCheck` with `transport='udp'`. Pass that same transport to `decide`. A TCP check cannot authorize UDP or vice versa. All normal destination and DNS checks still apply. This decision opens no sockets. The CLI, Desktop review and restricted profile cannot supply UDP evidence and keep UDP blocked.

Use the 24-character lowercase hexadecimal ID from `personal_history.profile_id` for the checked target and its response requirements. Compare it with the independently selected current profile. For a profile-bound check, obtain the resolution at or after the check and attach the same `ExitCheck` object. A different check, missing profile or changed profile invalidates that binding. `decision.expires_at` is the earliest expiry across both pieces of evidence. Discard the decision at that instant or on any earlier change of scope. Existing profile-free decisions remain available for local analysis. They cannot produce a lab configuration.

Pin the connection to one of the returned `decision.addresses`. Preserve the original HTTP authority and TLS verification name. Reject conflicting authorities, repeat admission for every new destination and redirect, and refuse a transport that would resolve the name again. A caller that cannot verify answer completeness, current ownership, caller identity or destination binding must stop. Use only `decision.public()` in events. The decision carries private addresses in memory.

## Apply a reviewed profile in an isolated HTTPS application

Use the [original Desktop download](#test-a-destination-and-save-a-restricted-profile) for a local experiment with your own application. Keep it as a private regular file with one link, owned by you and mode `0600` on POSIX. Record its SHA-256 at approval time and keep it separately. A digest calculated from the file at launch cannot detect substitution.

Supply the current policy including any blocklist, the independent personal approval and the fresh TCP `ExitCheck` described above. The check must bind the default GET for the exact URL, including its path, through the same HTTPS exit object. Obtain explicit consent for this run and separate consent to pass credentials to the core if the exit requires them.

```python
from proxy_workbench import vpn_policy_profile

lab = vpn_policy_profile.render_lab_config(
    policy, profile_path, bindings, sha256=approved_sha256,
    app=authenticated_application, target=target, exit=current_exit,
    revision=current_revision, check=check, confirm=run_confirmed,
    confirm_credentials=credential_transfer_confirmed,
)
private_bytes = lab.to_bytes()
```

The function compares every byte with a fresh export from the trusted inputs, including the proxy address, TLS settings and all three rules. It adds one authenticated HTTP proxy port on `127.0.0.1` from `vpn_core.Bindings`. Give the application only this port (`bindings.mixed_port`), login `workbench` and session password (`bindings.password`). Pass the private bytes directly to the pinned core inside the isolated environment. They can contain the exit password. Keep them out of logs, downloads and persistent storage.

The function opens no sockets and starts no processes. The caller must enforce isolation, TLS verification, the intended URL and application identity. The core rule matches a process name and the CONNECT destination. It covers every path at that name and port and cannot pin a DNS answer. On `VpnError` or delivery failure, stop. Never retry directly or through another exit. Stop the core by `lab.expires_at` and immediately on any change to the approval, credentials, policy or profile. `to_bytes()` checks expiry before handoff only.

### Repeat the Desktop to Linux check

Use Apple Silicon macOS with Swift, Clang, `/opt/homebrew/bin/ld.lld`, Chrome, Playwright and the project dependencies. Set `iso` and `archive` to the absolute paths of the [pinned Alpine Virt 3.25.1 aarch64 ISO and Linux arm64 Mihomo archive](../development/vm-lab.md#repeat-the-offline-tun-experiment). Run from the source checkout under an ordinary account.

```sh
PROXY_WORKBENCH_TEST_CHROME=1 PROXY_WORKBENCH_SYSTEM_PROXY=0 \
  PWB_POLICY_ALPINE_ISO="$iso" PWB_POLICY_LINUX_ARCHIVE="$archive" \
  python -m unittest -v tests.vpn.test_policy_runtime164
```

The test uses synthetic approvals and observations, downloads the file in Chrome from a temporary loopback Desktop, and checks its syntax inside a disposable Linux VM with only loopback. The guest runs the same rules on Mihomo v1.19.35 with local session authentication, a disposable TLS trust root and a private diagnostic log. A non-forwarding HTTPS exit accepts one CONNECT, verifies its destination and serves a second TLS session for the test site.

| Request | Expected result |
| --- | --- |
| `unrelated` to the approved site | Rejected by the final rule |
| `ci-build` to a second domain or TCP port 444 | Rejected by the final rule |
| `ci-build` to `api.example.test:443` | Verified HTTPS GET and a unique response through the approved exit |
| Same request after the exit closes | Connection fails, including any retries on the same exit |

The guest checks process names and decisions against the core log and watches both destination ports for direct connections. This verifies TCP behavior in the disposable Linux environment. It makes no claim about external connectivity, OS-wide protection, DNS leaks, UDP or process lookup on other platforms.

## Check a planned destination during configuration preflight

A trusted application can include a name and its pinned addresses in the [readiness report](../development/vpn-readiness.md). Keep the original target and approved address tuple independently of the DNS answer being checked. Pass the current policy and the exact selected exit. The example uses the application inputs above.

```python
from proxy_workbench.vpn_readiness import DestinationReview, assess

review = DestinationReview(
    policy=policy, app=authenticated_application, target=target,
    revision=current_revision, profile_id=current_profile_id, check=check,
    resolution=resolution, pinned_addresses=previously_approved_addresses,
)
report = assess(data_dir, exits=(current_exit,), destination=review)
```

With a review supplied, `assess` requires one exit and reruns `Policy.decide` against the current clock. Supply the complete tuple of distinct canonical addresses retained from the earlier approval. Even a change to another public address returns `destination_pins_changed`. A failure sets `can_check_config` to `false`. A passing `checks.destination` entry contains only a state and code. It permits no connection, export or tunnel. Recheck at the connection boundary.

The CLI and browser cannot submit a review. Without one, the report covers the usual installation and selection checks and makes no statement about a destination. The application must protect the original pins and target. This comparison cannot authenticate a DNS answer or detect a coordinated replacement of all trusted inputs.

## Offline mihomo fixture

Use a separate IPv4-only policy for an isolated configuration test. The mixed domain and IP example above is intentionally ineligible. Converting a DNS answer into a permanent IP permission could admit other sites on the same address.

```python
from proxy_workbench.vpn_policy import render_lab_config

fixture = render_lab_config(
    policy, bindings, app=authenticated_application, exit=current_exit,
    revision=current_revision, check=check, profile_id=current_profile_id,
)
# During the same approval, pass the private bytes directly to the isolated test.
private_bytes = fixture.to_bytes()
```

- Supply a session `vpn_core.Bindings` and one currently approved, freshly checked personal exit. The exporter requires a profile ID, accepts no caller-supplied clock or base configuration, and has no CLI or web entry point.
- `policy.mihomo_rules` compiles the ordered IPv4 literal and CIDR rules. Every address rule uses `no-resolve` and targets either `REJECT` or the explicit `exit-<id>`. The first rule rejects UDP and the last rule rejects unmatched traffic. Domain rules, IPv6 rules, exit loops and incomplete approval reject the entire configuration.
- The exporter uses the [core adapter](../development/vpn-foundation.md) to render a singleton and checks the protected settings. It retains the password-protected loopback mixed port. It omits the management controller, controller secret and proxy selector. There is no direct route, secondary exit, provider, DNS listener or TUN. IPv6 stays disabled even for a capable exit.
- `LabConfig.to_bytes()` returns UTF-8 JSON with plaintext credentials. It checks wall and elapsed time before handoff. Use the bytes immediately and never return them to a client, include them in logs or store them as a reusable profile. On `VpnError`, discard the fixture. Never substitute the core's default configuration.

Once bytes leave Python, the file cannot enforce expiry or detect changed authority. The isolated test owner must discard it on expiry, revocation, credential rotation or policy and profile changes. The module does not run the core. The offline tests compare the serialized rules with policy decisions and the core renderer. They do not establish network isolation, DNS leakage protection, process identity or operating-system enforcement.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
