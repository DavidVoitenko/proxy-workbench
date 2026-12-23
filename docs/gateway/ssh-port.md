# One application through your own SSH server

On Linux or macOS with `/usr/bin/ssh`, use Desktop or `ssh-port` as an ordinary user.
On Windows use [Desktop](#desktop-gateway) or the [command line](#windows-command-line)
with the system OpenSSH client. Run both without elevation.
Workbench exposes an authenticated SOCKS5 listener on `127.0.0.1` for one approved
TCP service. Use a server and destination that you own or have permission
to use. Clients outside that listener keep their normal network settings.
This forwarding mode does not install software on the server. The
separate [temporary hosting command](#start-a-temporary-private-server)
runs a reviewed program there. Neither mode creates cloud resources or
changes system proxy settings.

To budget for existing or planned servers, [estimate monthly VPS costs](#estimate-monthly-vps-costs)
before preparing any SSH files.

## Prepare the server and key files

Use a non-root account on a server that already permits local forwarding to
the selected destination. Have the administrator limit the dedicated account
to that destination. Use the same numeric public IPv4 and port for both
the server restriction and your review. Use TLS at the application layer
for the connection from the server to the service.

Keep the following two files on the local machine. Use absolute paths,
no symbolic links and only one link to each file. Windows has separate
[host file and permission requirements](#windows-command-line).

- `--server-key` is the server's public Ed25519 host key in OpenSSH
  public-key format on Linux and macOS. Obtain it from the server administrator through
  a trusted channel. Confirm its SHA-256 fingerprint independently.
- `--identity` is a private OpenSSH client key owned by your login, mode
  `0400` or `0600` on Linux and macOS. Use a dedicated, narrowly authorized identity. The
  client uses batch mode and no agent. A key requiring a passphrase or a
  second interactive prompt cannot be used in this mode. Keep existing
  general-purpose keys protected.

Linux and macOS use [OpenSSH local forwarding](https://man.openbsd.org/ssh)
through a private Unix socket. Each platform uses a pinned host key and ignores
personal SSH client configuration. Forwarding and saved HTTPS checks
request no remote command, shell or agent forwarding. Only
[`ssh-port host`](#start-a-temporary-private-server) runs a remote command,
with separate approval even when using a saved profile.

## Windows command line

Use a non-elevated terminal. Workbench looks only for `OpenSSH\ssh.exe` in
the Windows system directory. It does not install OpenSSH or search PATH.
Use a client that supports `-F none` and [stdio forwarding with `-W`](https://man.openbsd.org/ssh).

1. Put the dedicated OpenSSH private key and a separate host file in a
   private folder on a fixed local drive. Use absolute paths without
   junctions, symbolic links, hard links, alternate streams, `%` or `$`.
   Keep the private key free of adjacent `.pub` and `-cert.pub` files.
2. In **Properties → Security → Advanced**, check that **you** own both
   files. Each file needs inheritance disabled and exactly one permission
   entry granting your login **Read** or **Full control**. Use dedicated
   files prepared with these permissions. Avoid changing shared keys.
3. For `--server-key`, use one ASCII line in known_hosts format with
   the reviewed SSH server address, Ed25519 type and verified key. For
   port 22 use `192.0.2.10 ssh-ed25519 BASE64`. For port 2222 use
   `[192.0.2.10]:2222 ssh-ed25519 BASE64`. Replace the address and
   `BASE64` with trusted values. Omit comments, extra keys and wildcards.
4. Replace the reserved addresses, login, name and paths below. Keep
   `--check-https` on both calls for the single HTTPS root check. Follow
   [Review and connect](#review-and-connect) for the confirmation and password.

```powershell
proxy-workbench ssh-port --server 192.0.2.10 --ssh-port 22 --user workbench --identity 'C:\Keys\identity' --server-key 'C:\Keys\known_hosts' --allow 'files.example.test=192.0.2.20:443' --seconds 600 --check-https
```

On Windows, `listening` confirms only the authenticated loopback listener.
Each accepted SOCKS request starts a separate SSH client after the password
and destination checks. Only the approved numeric address and port go to
`-W`. Private process pipes carry the stream. There is no additional TCP
forwarding port. If the SSH login or host pin fails, the connection closes
and the listener remains available until stopped or expired. Use the
HTTPS result to verify delivery. Closing the CLI ends its SSH children.

## Desktop Gateway

Desktop reads profiles only from `.proxy-workbench-ssh` in the current
login account's home directory. On Windows this is the Windows user
profile, for example `C:\Users\Ava\.proxy-workbench-ssh`. Portable
builds use the same location. The standalone GUI and public
API cannot start or manage these ports.

Prepare one folder per service. Use a short name such as `files`, starting
with a lowercase ASCII letter and continuing with lowercase ASCII letters,
digits, underscores or hyphens, up to 32 characters total. Your account
must own both folders and all three files. Avoid links throughout the path.

- **Windows** — Use a fixed local drive and the system OpenSSH client.
  Follow the [Windows permissions and key format](#windows-command-line).
  Disable inheritance on `.proxy-workbench-ssh`, the profile folder and
  each file. Give only your login one explicit entry for each item.
  For both folders use **Full control → This folder only**. Use **Read**
  or **Full control** on the files. Put exactly one known_hosts line
  for the reviewed address and port in `host.pub`.
- **macOS and Linux** — Use mode `0700` for both folders. Keep the home
  directory and `host.pub` free of group and other write permissions.
  Use mode `0400` or `0600` for `profile.json` and `identity`.

For a profile called `files`, put exactly three regular files in that folder.

- `identity` contains the dedicated private client key described above.
- `host.pub` contains the pinned Ed25519 key in the platform's format.
- `profile.json` contains the five fields below, encoded as UTF-8 without a BOM.

```json
{
  "server": "192.0.2.10",
  "ssh_port": 22,
  "user": "workbench",
  "allow": "files.example.test=192.0.2.20:443",
  "seconds": 600
}
```

Replace the reserved examples with the public IPv4 addresses you verified.
Use one `IPV4:PORT` or `HOST=IPV4:PORT` in `allow` and a lifetime of 1–86,400
seconds. Enter the SSH login in `user`.

1. Disable Gateway LAN access. Open **Gateway → Private SSH port** and
   select **Load profiles**. Choose the profile. For an HTTPS service
   where you have permission to request the root, optionally select
   **Check this service once after connecting · HTTPS GET / → 200**.
   Click **Review SSH connection**. These steps do not contact the server.
2. Check both endpoints, login, duration and the server fingerprint against
   your trusted records. Confirm permission and click **Connect and open
   port** within 60 seconds. Any change requires a new review. On Windows
   this starts the listener in a dedicated worker. OpenSSH connects only
   when a client or the HTTPS check requests the approved service.
3. If you selected the [one-time HTTPS check](#checking-https-with-my-proxies),
   wait for the result next to the port. To run it manually or repeat it
   later, select **Check now · HTTPS GET / → 200** while the session is open.
   The checker uses the temporary password internally.
4. Set the client to SOCKS5 on the displayed `127.0.0.1` port, username
   `workbench`. Select **Show temporary password**. Only the launching tab
   receives the generated password. For named services, forward the name
   through SOCKS5. Check the service response in your client.
5. Disconnect the client and select **Close port**. Closing or reloading
   the tab forgets the password. Reopen Gateway to check or stop the port,
   then start a new session if necessary. Only one interactive Desktop SSH
   port can run at a time. Close it before checking a group of profiles.

The port closes on timeout, Desktop exit, loss of the owner process, a
Gateway change, or a change to the reviewed files or folders. Leave these
folders unchanged during a session. The browser cannot provide SSH paths,
key material, server addresses or additional destinations.

## My SSH servers in My proxies

Use the [same prepared folders](#desktop-gateway) and disable Gateway LAN
access. In Desktop, open **Sources → My proxies**. The **My SSH servers**
card follows the usual list.

1. Click **Load profiles** and select a folder. For an approved HTTPS
   root request, select **Check this service once after connecting** before
   choosing **Review SSH connection**.
   Verify the server, port, user, allowed service, duration and Ed25519
   fingerprint. Check the permission box and choose **Connect and open
   port · Save in My proxies**. The saved row appears when the port opens.
2. Wait for the HTTPS result if requested. **Check now · HTTPS GET / → 200**
   runs the same check manually.
   Use the temporary SOCKS5 login as described under [Desktop Gateway](#desktop-gateway).
   **Close port** ends the session. **Last check** remains visible with
   its time and outcome. A disconnected row with a past pass cannot carry
   traffic. An open row shows only the current session's result.
3. To reconnect, select the one-time check again if wanted, then choose
   **Review SSH connection** on the saved row.
   Every launch needs a new review and approval and issues a new password.
   Opening the page or restarting Desktop never starts a connection.
   Use the refresh button to check for changes to local files. When files
   change or disappear, the previous measurement is hidden. Verify any
   changed key, SSH port or service independently before approving a
   replacement. A replacement clears the old measurement. For invalid or
   missing files, repair the profile first.
4. With the port closed, **Forget saved profile** removes only the local
   bookmark and its check. Your SSH folder and keys remain in place.

Desktop keeps up to 128 names, digests of the reviewed settings and file
metadata, and the most recent complete HTTPS result per profile in
`ssh-profiles.json` in the Desktop data folder. Protect this folder.
The file contains no key, path, temporary password, session ID, listener
port, server address or response body. The saved name locates the folder
under the current login. It grants no access by itself. Bookmarks stay
outside regular proxy tables, general proxy checks, schedules, exports and pools.
Launching through **Gateway** or the CLI does not create or update a bookmark.

### Reconnect after a dropped SSH connection

On macOS and Linux, when the SSH client exits and cleanup succeeds, the
local port and existing connections close. **My SSH servers** keeps the
saved row visible as **Disconnected** on the next refresh. A refused
reconnection also leaves the bookmark in place.

Disconnect your application from the old port. To check the HTTPS root
after reconnecting, select **Check this service once after connecting**.
Choose **Review SSH connection** on that server's row, verify the pinned key and service
again and approve one attempt. A failed attempt uses up that approval.
Use the newly displayed port and temporary password. If you have permission
to request the HTTPS root, wait for the new result or run **Check now**
before resuming work. **Last check** may describe an earlier session. For an unexpected worker
failure, follow [Failure and verification scope](#failure-and-verification-scope).

## Check several saved SSH profiles

Select **2–8 distinct names** already saved in [My SSH servers](#my-ssh-servers-in-my-proxies).
Each profile must allow an HTTPS service whose root you have permission to request.
A folder without a saved bookmark is ineligible.

### From Desktop

1. Close any interactive SSH port and disable Gateway LAN access. In
   **Sources → My proxies → My SSH servers**, tick the saved profiles.
   A changed profile needs a separate review and save before selection.
2. Set **Total time limit** (1–180 seconds, default 60). To include
   [monthly VPS costs](#estimate-monthly-vps-costs), select your local
   JSON file under **Monthly VPS quote (optional)**. Choose **Review
   selected profiles**. This step is offline. Verify every login,
   server, port, Ed25519 fingerprint, destination and lifetime. Cancel to
   change the selection or time limit.
3. Tick the permission box and choose **Start HTTPS checks** within 60 seconds.
   Approval works once. Workbench checks the saved settings and files again
   before starting. If any profile no longer matches, the group is refused.
4. Follow the results below the saved list. At most two workers run at once.
   Each uses a private loopback port for [one HTTPS GET /](#checking-https-with-my-proxies)
   and closes it even on failure. The time limit includes queueing and startup.
   **Stop checks** cancels queued work and closes active ports. Allow time for
   cleanup. A Gateway change or Desktop exit also stops the checks.

Reloading the page returns to the running check or its report. The report
stays in Desktop memory until you start a new review outside the report,
launch a connection from it, forget a profile or exit.
The saved **Last check** and regular proxy history stay unchanged. A closure
warning overrides any HTTP result. Verify the worker has exited before retrying.

### Retry selected connection timeouts in Desktop

1. In the latest finished group report, tick **Retry** beside one or more
   profiles marked **Connection timed out before the HTTPS request**.
   Only a timeout during the TCP connection or TLS handshake qualifies.
   A service response (including 403, 429 or 503), a key, certificate or
   login error, an SSH failure or an uncertain delivery never qualifies.
   Stopped groups, expired group deadlines and unconfirmed port closures
   disable this action for the whole report.
2. Choose **Review selected retries**. Verify the displayed profiles and
   the original time limit. Desktop rechecks the entire original group
   locally, including the saved bindings for skipped profiles. A change
   to a profile, Gateway or named progress invalidates the selection.
   If the original review included a VPS estimate, the dialog shows the
   corresponding original amount for each selected profile.
3. Confirm permission and choose **Start HTTPS checks** within 60 seconds.
   Only selected rows can send another request. The report keeps other
   outcomes in their original order. You can [open a port](#open-one-port-from-a-finished-group)
   for a new pass with separate approval.

For named batches, a new success updates the saved progress. Selection
for retry is available only while Desktop holds this report. After Desktop
exits, [Resume saved checks](#save-and-resume-in-desktop) checks **every**
unfinished slot, including earlier refusals. Review that wider scope first.

### Open one port from a finished group

1. Wait for the final report and confirmed port closure. Choose **Review
   connection for** next to a passed profile. If a saved batch still has
   work left, only a fresh pass from a selective retry is available.
   For other profiles, [resume the batch](#save-and-resume-in-desktop)
   first. **Passed earlier** identifies a result carried over from the
   previous run. Its timestamp is the original check time.
2. The usual connection form opens with the selected profile. Check the SSH
   account, server address and port, Ed25519 fingerprint, permitted service
   and duration. Review the check time and optional monthly estimate. For
   a shared quote item, the amount covers the displayed number of VPS.
   Cancel to choose a different row.
3. Confirm permission and choose **Connect and open port** within 60 seconds.
   Desktop checks the selected bookmark, files and Gateway state again.
   A change requires a fresh check. Only this profile can open a new
   listener. Use its new password and port as in [Desktop Gateway](#desktop-gateway).
   A previous success does not verify delivery on the new port. To request
   another HTTPS check, select the one-time option before opening the form
   or use **Check now** after connecting.

### Save and resume in Desktop

**Batch progress** defaults to **Do not save**. To keep progress after
closing Desktop, select **Save progress** before the first review. Give
the batch a new, non-sensitive **Local batch name**, such as `morning`.
Use 1–32 characters, starting with a lowercase ASCII letter and continuing
with lowercase letters, digits, underscores or hyphens. Keep the name and
the **Selection order** shown below the controls. Desktop records successful
checks by position and omits profile names from the progress file.

1. Review all profiles and the batch name, then approve the checks.
   To pause, choose **Stop checks** and wait for the report. Closing Desktop
   normally also stops the workers. A pass counts only after its port closes.
2. Reopen **Sources → My proxies → My SSH servers** with the same data
   folder. Choose **Resume saved checks**, enter the original name and
   tick **every** original profile in the same order. You can change the
   time limit. Choose **Review selected profiles**.
3. Verify all servers, fingerprints and destinations again. **Passed earlier**
   shows the local time of a previous success. Only **Check this time** rows
   will send a request, including earlier failures. Tick the permission box
   again and choose **Start HTTPS checks** within 60 seconds. The final count
   includes earlier passes. Start a new batch to measure all services again.

A changed profile, key, order or progress file can invalidate the review,
even for a service that passed earlier. Verify any changes before retrying.
If port closure is uncertain, Workbench refuses to resume. Verify that all
workers have exited, fix any storage error and start a new batch. Desktop
and the CLI share the [progress file and lock](#resume-an-interrupted-cli-batch).
A completed name cannot be reused. Only the saved progress survives exit.

### From the command line

Use the CLI from the same login and with the same data folder as Desktop.

1. Replace the two example names below. Run the first command for an offline
   preview. Keep its output private. Verify **each** SSH server, login, port,
   Ed25519 fingerprint, service (`allow`) and lifetime against your records.
2. If every entry is correct, replace `REVIEW` with the returned `confirm`
   value and run the second command within 60 seconds. Keep the same profile
   order, deadline and worker count. To omit any service, preview a new selection first.

```sh
proxy-workbench ssh-port check-saved files archive --deadline 60
proxy-workbench ssh-port check-saved files archive --deadline 60 --confirm-owner --confirm REVIEW
```

Up to two workers run at once. Use `--workers 1` on both commands to
check profiles in sequence, for example when a server allows only one
connection. The default is `--workers 2`. Each uses a fresh authenticated loopback
port for [one HTTPS GET /](#checking-https-with-my-proxies) through its own
pinned SSH server. The worker closes the port after the check, including a
failure. The shared `--deadline` covers startup, waiting in the queue and
checks (1–180 seconds, default 60). Each profile's lifetime still applies.
On expiry or Ctrl+C, pending work stops and active ports close. Allow time
for process cleanup. The CLI keeps the temporary local port and password
private and leaves Desktop bookmarks and their last checks unchanged.

Read `results` in the order requested. Completed checks include `result`,
`status`, `ms`, `bytes` and `checked_at` (Unix seconds). Exit 0 means the
preview succeeded or all checks passed. Exit 1 means at least one check
failed or remained incomplete, including `deadline` or `cancelled`. For
`cleanup_unconfirmed`, check `cause` for the preceding outcome and verify
the worker has exited before retrying. Exit 2 means the batch was refused
before launch. For `profile_not_saved` or `review_changed`, verify and save
the profile in Desktop before reviewing again. Other valid rows in a refused batch show `not_started`.

#### Retry a failed TCP connection

By default OpenSSH tries to connect once per profile. For an intermittent
connection, add `--connect-attempts 2` or `--connect-attempts 3` to both
commands. The count includes the first attempt. Check `connect_attempts`
per pending profile and `max_tcp_attempts` for the whole run in the preview.
Changing the limit requires a fresh review.

```sh
proxy-workbench ssh-port check-saved files archive --connect-attempts 2
proxy-workbench ssh-port check-saved files archive --connect-attempts 2 --confirm-owner --confirm REVIEW
```

OpenSSH waits one second between attempts to reach the same SSH server.
Retries stop as soon as TCP connects. A host key mismatch, login failure,
changed review or failed HTTPS check never triggers another connection.
Each worker still sends at most one HTTPS request. The final report shows
one result per profile. The preview counts are upper limits.

The OpenSSH connection and handshake timeout per attempt is 10 seconds
for one attempt, 5 for two and 3 for three. The shared deadline, worker
count and existing check timeouts still apply and can end a check early.
After Ctrl+C, [resume the saved group](#resume-an-interrupted-cli-batch)
with a fresh approval. Choose the limit again for pending rows. Use
`--exact` from the start to keep completed failures as well as successes.

### Estimate monthly VPS costs

Use your own current provider quote and expected monthly usage. Desktop
and the CLI read a local file offline. Neither looks up prices, provisions
a VPS, requests billing credentials or changes your provider account. Estimates
cover the quoted month of service. Checking a profile does not incur the
displayed monthly charge by itself.

Save the example as `quote.json` outside the profile folders. Replace the
fictional numbers with prices from your provider. Keep names and rates
private. The report includes your inputs.

```json
{
  "schema": "ssh-vps-quote/1",
  "items": [
    {
      "provider": "Example",
      "currency": "USD",
      "count": 2,
      "profiles": ["files", "archive"],
      "monthly": "5",
      "hourly": "0.01",
      "hours": "720",
      "ip_monthly": "0.50",
      "fees_monthly": "0.25",
      "included_gb": "100",
      "projected_gb": "105.5",
      "extra_per_gb": "0.035"
    }
  ]
}
```

```sh
proxy-workbench ssh-port estimate --quote quote.json
```

The standalone estimate needs no SSH files or bookmarks. Omit `profiles`
for planned servers. Use one item per group of identically priced servers
with the same expected usage. Each amount applies to **one VPS**.

- Use a short provider alias starting with an ASCII letter, then letters,
  digits, underscores or hyphens, up to 32 characters. Set `currency` to
  three uppercase ASCII letters and `count` to an integer from 1 to 10,000.
- Enter amounts, GB and hours as nonnegative decimal strings with up to
  12 digits before and 12 after the point. Enter `"0"` for included IPs,
  waived fees or an allowance of zero.
- For flat pricing, supply only `monthly` as the compute charge. For hourly
  pricing, give `hourly` and your expected billable `hours` (0–744).
  If both rates are present, `monthly` caps the hourly compute charge.
  IP, other recurring fees and traffic are added after the cap.
- Set `ip_monthly` to the combined IP charges and `fees_monthly` to other
  monthly charges per VPS. Include any taxes you wish to budget for.
  Enter projected billable traffic and the included allowance in the
  same GB units. Only usage above the allowance costs `extra_per_gb`.
  No pooling, tiering, billing increments or automatic taxes are applied.

In the example the compute cap reduces 7.20 to 5. The 5.5 extra GB cost
0.1925. With IP and fees, `per_vps.total` is 5.9425 and `monthly_total`
for two servers is 11.885. Under `monthly_cost`, read `monthly_by_currency`
for fleet totals. Decimal results stay unrounded and currencies remain separate.

Exit 0 indicates a complete estimate. Exit 1 lists `missing` fields for
each incomplete item. Its total and the corresponding currency total are
`null`. Include the overage price whenever usage exceeds the allowance.
Exit 2 indicates invalid input. Use one regular local UTF-8 JSON file of
at most 65,536 bytes with 1–128 items. Avoid symbolic links, repeated keys,
credentials and extra fields.

#### Include costs in a saved-profile review

In each item list the relevant saved names in `profiles`. Cover every selected
name exactly once across all items, including earlier passes on resume.
Several profiles may share a VPS. Enter the billed fleet size yourself
in `count` and verify it against your inventory.

**Desktop.** Select the JSON file in [My SSH servers](#from-desktop).
Check each provider, profile group, server count, per-server charges,
usage and totals by currency in the review. Tick the permission box
to acknowledge the estimate and approve the listed HTTPS checks.
**Start HTTPS checks** reads the selected file again and recalculates
the estimate. An unreadable or changed file, even a whitespace edit,
blocks that approval. For incomplete costs, fill in the listed fields.
Select the corrected file again and start a fresh review.

The browser sends the selected bytes to the local Desktop service without
the file path. The file selection clears after a successful start or page
reload. For a [resumed check](#save-and-resume-in-desktop), select the
current quote again to include costs for the entire original group. To
review without costs, choose **Remove quote** before a new review.
For [a connection from the report](#open-one-port-from-a-finished-group),
Desktop keeps the approved provider, server count and monthly total with
currency in memory. It shows the selected item's estimate only in the
connection form. It does not reread the cleared file, save rates in
bookmarks or progress, or contact a provider.

**CLI.** Add `--quote` to both [batch commands](#from-the-command-line).

```sh
proxy-workbench ssh-port check-saved files archive --quote quote.json
proxy-workbench ssh-port check-saved files archive --quote quote.json --confirm-owner --confirm REVIEW
```

Run only the first command for offline review. Check `monthly_cost` and
all SSH details before replacing `REVIEW` and approving HTTPS checks.
An incomplete estimate or a profile mismatch blocks approval with exit 2.
Adding, removing or changing the quote, even its whitespace, requires a
new preview. The confirmation binds the quote for this attempt only.
Bookmarks, progress files and worker requests receive no pricing data.
Omit the option for the usual review without cost estimates.

An isolated Linux ARM64 run with OpenSSH rejected a changed quote before
launch. After interruption and an exact resume, the first two services kept
their original 200 and 403 results. The other two finished in parallel.
Each service received one GET. No hosting account was involved.

### Resume an interrupted CLI batch

To save progress, add `--checkpoint NAME` to both commands before the first
run. Pick a new, non-sensitive name such as `morning`. Start with a lowercase
ASCII letter and use up to 32 lowercase letters, digits, underscores or
hyphens. The preview is offline. Review every entry, then replace `REVIEW`
with the returned confirmation within 60 seconds.

```sh
proxy-workbench ssh-port check-saved files archive web --checkpoint morning
proxy-workbench ssh-port check-saved files archive web --checkpoint morning --confirm-owner --confirm REVIEW
```

After Ctrl+C or a deadline, wait for the final report. If `resumable` is
true, use `--resume` with the same data folder, name and full list in the
original order. You can choose a new time limit for this attempt. Review
all entries again. Only rows with `action: check` will send a request,
including any earlier failures. Replace `NEW_REVIEW` with the new
confirmation and approve within 60 seconds.

```sh
proxy-workbench ssh-port check-saved files archive web --resume morning --deadline 90
proxy-workbench ssh-port check-saved files archive web --resume morning --deadline 90 --confirm-owner --confirm NEW_REVIEW
```

A row marked `previously_passed` keeps its original `checked_at` in the
preview and final results. Exit 0 on a resumed run means every profile
passed across the attempts. To measure all services again, start a fresh
batch. The ordinary command without either option saves no progress.

The data folder holds `ssh-batch-morning.json` and a lock file. By default the JSON
contains a revision, an integrity tag, a cleanup flag and a timestamp or
`null` per position. It omits profile names, credentials, paths, server
and service details. A pass is recorded only after the worker closes.
The CLI marks cleanup as pending before starting any workers.

- For `checkpoint_busy`, wait for the running command to finish.
  `checkpoint_missing` and `checkpoint_exists` mean you should verify the
  data folder, name and option. A completed batch returns `checkpoint_complete`.
- A change to any profile, identity, pinned host key, service, order or
  saved progress can invalidate the review or return `checkpoint_changed`.
  Check the change and start a fresh batch with a new name if required.
- A forced exit, `cleanup_unconfirmed` or a failed progress write can leave
  the batch locked against resuming. Verify that all workers have exited,
  address any `ssh_storage` error and start a new batch. Leave the saved
  state untouched while a command is running.

### Inspect saved progress offline

Use the original data folder, batch name and full list of profiles in order.
Include `--exact` only if the batch was created with it.

```sh
proxy-workbench ssh-port check-saved files archive web --status morning
proxy-workbench ssh-port check-saved files archive web --status daily --exact
```

The CLI reads the local profiles and keys to verify that the saved progress
still belongs to this group. It needs no OpenSSH executable, makes no
connections, writes no files and issues no confirmation. Leave out
`--deadline`, `--workers`, `--connect-attempts`, `--quote` and approval flags.
The report includes the profile names you supplied and omits addresses,
logins and fingerprints.

Exit 0 means the snapshot was verified. Read `completed` and `remaining`
as counts of retained results and outstanding checks. In `profiles`, an
ordinary batch shows `previously_passed` with its timestamp. An exact batch
shows `reuse` with the original `previous` result, including failures.

- If `resumable` is true, only `check` rows need another attempt. Use a
  separate `--resume` preview and approval. Status takes no lock, so the
  saved progress can change before approval.
- For `checkpoint_complete`, every slot has a result. Start a new batch to
  repeat a check, even if an exact batch retained a failure.
- For `cleanup_unconfirmed`, pending rows show `blocked`. Wait for any
  active run to finish and check again. If the condition persists, verify
  that all workers exited before starting a new batch.

Exit 2 means the CLI could not verify this selection or its saved progress.
For `checkpoint_changed`, first check the profile order and `--exact` mode.

### Keep completed failures when resuming from the CLI

Use `--exact` with a new checkpoint to keep every completed outcome,
including HTTP errors, authentication failures and failed SSH starts.
This lets you finish a group without repeating a completed check. Use
the flag on both preview and approval and again when resuming. Desktop
and ordinary CLI checkpoints keep only passes and cannot switch modes.

1. Preview the batch offline. Verify all profiles, pins and services.
   Replace `REVIEW` with the returned confirmation within 60 seconds.

```sh
proxy-workbench ssh-port check-saved files archive web --checkpoint daily --exact --workers 1
proxy-workbench ssh-port check-saved files archive web --checkpoint daily --exact --workers 1 --confirm-owner --confirm REVIEW
```

2. After Ctrl+C or a deadline, wait for cleanup. If `resumable` is true,
   preview the same ordered group again. You can change the worker count
   and deadline for this attempt. Check every entry, including the
   `previous` results on rows marked `reuse`. Only `check` rows will run.
   Replace `NEW_REVIEW` with the new confirmation within 60 seconds.

```sh
proxy-workbench ssh-port check-saved files archive web --resume daily --exact --workers 2
proxy-workbench ssh-port check-saved files archive web --resume daily --exact --workers 2 --confirm-owner --confirm NEW_REVIEW
```

An interrupted request may already have reached the service. Approval
authorizes a new attempt for rows that ended with `cancelled` or `deadline`.
Completed HTTPS `timeout` and `connect_timeout` checks count as failures
and stay in the report.
If cleanup is uncertain, verify that the workers exited before starting
a new batch.

The final report preserves the original result and any measured counters
for each row with `reused: true`. A row has `ready: true` only for a verified
HTTP 200 with confirmed cleanup at the time of the check. All ports close.
With `remaining` at zero, a retained failure still gives exit 1 and the
batch is complete. Start a fresh batch to check the service after a repair.
The local progress file stores these outcomes by position, without names,
addresses, keys or response content. Protect it like other check reports.

## Review and connect

Replace all example values with your own approved values. Documentation
addresses below are reserved and deliberately fail input validation.
Set `--allow` to an exact `IPV4:PORT` or a lowercase
`HOST=IPV4:PORT`. Both ends require public IPv4. A name is an additional
check on the SOCKS request. The server receives the pinned numeric address.

```sh
proxy-workbench ssh-port --server 192.0.2.10 --ssh-port 22 --user workbench \
  --identity /private/keys/service --server-key /private/keys/host.pub \
  --allow files.example.test=192.0.2.20:443 --seconds 600
```

For a single HTTPS check after launch, include `--check-https` in both
the preview and the confirmed command. Adding or removing it requires a
fresh preview. Omit it for other TCP protocols.

1. The first call is offline. Check the server fingerprint, files, service
   and duration against your own records. Keep the confirmation private.
2. Within five minutes, repeat the same arguments with
   `--confirm-owner --confirm REVIEW`. Substitute the returned `confirm`
   value. Enter a new temporary SOCKS password in the hidden prompt. Use
   20–128 ASCII letters, numbers, underscores or hyphens. Automation can
   send one line through `--password-stdin` and close its private pipe.
   Never use your SSH private key or service password as this password.
3. When `state` is `listening`, point the client at the returned port on
   `127.0.0.1`. Use SOCKS5, username `workbench` and that temporary
   password. For a named service, let SOCKS receive the original name
   without local DNS resolution. Numeric access to a named destination
   is denied. Other names and ports are also denied.
4. Request the intended resource in your client and verify its response.
   On Linux and macOS the listener confirms a local SSH channel. A SOCKS success reply alone
   cannot confirm that the remote service accepted the connection.
   The initial listener event therefore reports `delivery: unverified`.
   With `--check-https`, look for a separate `state: https` event and
   `check.result: passed`. A failed check leaves the listener open. The
   CLI exit code describes the port lifecycle. If the port closes before
   a result arrives, treat the check as incomplete.
5. Close the client and press Ctrl+C. The default lifetime is 600 seconds
   with a maximum of 86,400. The listener accepts up to 16 simultaneous
   client connections. A changed file or lost owner ends the launch.
   Linux and macOS share a single SSH session and stop if it fails.
   Workbench has no automatic alternate exit or direct retry.

## Checking HTTPS with My proxies

The one-time Desktop option is off by default. Check the request in the
review dialog before approving. To change it, cancel and review again.
The choice applies only to this launch. Opening a page, reloading or
reconnecting without selecting the option never triggers a new check.
An open listener remains unverified until the current session passes.
A failed check leaves the port open. If the port closes before completion,
treat that check as incomplete.

Both Desktop controls and the CLI option use the [My proxies](../proxies/personal.md)
HTTPS checker inside the process that owns the open SOCKS5 port. There is
no import, saved credential, scheduled job or entry in ordinary proxy history.
The browser can opt in at review or request a manual check by active
session ID. It cannot provide a URL, method or credentials. Only a
[connection saved in My proxies](#my-ssh-servers-in-my-proxies) retains
the last completed check when the port closes.

Each check sends one `GET /` over verified TLS through the authenticated
loopback port, using the reviewed service port. For a named service the
name goes to SOCKS5 and is used for TLS and the HTTP Host field. SSH still
forwards to the pinned IPv4 address. A numeric service needs a certificate
valid for that IP. The checker performs no service DNS lookup, redirect,
exit lookup or direct retry. It sends no service login or cookies.

A pass requires HTTP 200 and a complete response within the My proxies
limits of eight seconds and 262,144 body bytes. The panel shows the verdict,
HTTP status when available, elapsed time, byte count and check time.
The verdict `connect_timeout` identifies a connection timeout before GET.
A generic `timeout` can include a request already sent. A redirect, login
requirement, certificate error or large page can cause a failed check even
if SSH is working. A pass covers that root request at that time. Verify
other paths and signed-in actions in the intended client.

## Start a temporary private server

Use `ssh-port host` for a service you own. The command runs two encrypted
inputs on one Linux server for 30–3600 seconds. Hysteria 2 uses UDP and
Shadowsocks 2022 uses TCP on the same port number. Both accept connections
to the exact approved service name on TCP 443 only. The server routes to
the approved IPv4. A second TCP port serves a private HTTPS subscription.
This is a foreground session. Keep the command running while using it.
The default subscription is a Base64 list. For
[sing-box for Android](#import-a-temporary-profile-in-sing-box-for-android),
include `--sing-box` on both the preview and the approved launch.
**After 3.2.0, from source**, choose [`--mihomo`](#import-a-temporary-profile-in-mihomo)
for a local JSON file and a matching HTTPS subscription. Choose one
format per session. Changing it requires a new review.

### Prepare your own Linux host

- Use an existing ARM64 or x86-64 Linux server with its own public IPv4,
  `/usr/bin/python3` (3.10 or newer), `/proc` and a dedicated non-root
  SSH account with a POSIX shell. The SSH account must allow running the
  fixed hosting command. Keep forwarding-only accounts restricted.
- The server name must resolve to the server address. In the dedicated
  account's home, provision a private `.proxy-workbench-host` directory
  (0700) with `fullchain.pem` and its matching unencrypted `key.pem` (0600).
  All three must belong to that account. Use regular, unlinked files and
  a chain valid for the server name and trusted by the clients. Keep the
  key on the server. Workbench does not obtain or renew certificates.
- Choose two free ports above 1023, different from the SSH port. Check
  reachability for your authorized clients and restrict inbound access to
  them. The command makes no firewall, DNS or route changes. Allow space
  to unpack the core and permission to execute it under this account.
- Use a **separate** HTTPS service name and public IPv4 for the destination.
  Use a dedicated endpoint. The restriction is on the requested name, port
  and pinned address. The server cannot inspect paths, headers or virtual
  hosts inside encrypted application traffic.

On the computer running Workbench, use the identity and independent host
key formats [above](#prepare-the-server-and-key-files) or the
[Windows key files](#windows-command-line). Obtain the original standard
Linux archive for the **server** from [sing-box 1.14.9](https://github.com/SagerNet/sing-box/releases/tag/v1.14.9).
The CLI accepts only the following archive bytes. It verifies them before
SSH and again on the server. No download or system installation is automatic.

| Archive | Required SHA-256 |
| --- | --- |
| `sing-box-1.14.9-linux-arm64.tar.gz` | `4b5430e10694163a03abe0781213a4e1d9120394c21b65edcd6337d1b3a0d505` |
| `sing-box-1.14.9-linux-amd64.tar.gz` | `24cadd90f6907ea0c5786a7dd61a3bfc1aa6b6fd0c4455fcf8737b57f6018f33` |

### Use one saved SSH profile for hosting

Use a profile already saved in [My SSH servers](#my-ssh-servers-in-my-proxies)
under the same login and data folder. Check that the dedicated account
permits the hosting command. A saved connection alone gives no permission
to execute it. The profile must specify one `NAME=IPV4:443` service on a
different address from the server and a lifetime of 30–3600 seconds.

Replace `files` with the saved name. Set the variables to your own values
and choose a new output folder outside the SSH profile directories.
This example verifies the subscription only. Add `--check-nodes` before
review for the optional service requests described below. On macOS, Linux
or Windows, add `--journal morning` before review to [recover receipts after
a disconnect](#recover-host-receipts-from-a-local-journal).

```sh
set -- ssh-port host --saved files --data "${DATA:?}" \
  --core-archive "${LINUX_ARCHIVE:?}" --tls-name "${SERVER_NAME:?}" \
  --port 18443 --https-port 19443 --output "${NEW_DIR:?}"
proxy-workbench "$@"
```

Check `profile`, the login and all [review details](#review-start-and-stop).
Use the confirmation command below with this same argument list. Skip the
manual example. The SSH server, port, user, identity, pinned key, service
and lifetime come from one profile. Supplying any of those options alongside
`--saved` is refused. A forwarding approval cannot start a host.

Keep the profile files and folders, the archive and `ssh-profiles.json`
unchanged from review until the session ends. Replacing a file, even with
a matching copy, invalidates approval. A Desktop update to the bookmarks
file can also stop a running session. For `profile_not_saved` or
`review_changed`, verify the files independently, save the profile again
in Desktop if needed and start a new review. Hosting leaves bookmarks
and previous HTTPS results unchanged.

### Review, start and stop

For manual entry, set the example variables to your own values. Use absolute paths. Choose
a new output directory under a private folder. For `--check-nodes`, the
local data folder must contain an [installed pinned Mihomo core](../development/vpn-distribution.md).
That flag authorizes up to two additional HTTPS `HEAD /` requests to
your service, one through each node. Omit it from **both** calls for
subscription verification alone.

```sh
set -- ssh-port host --server "${SERVER_IP:?}" --user "${SSH_USER:?}" \
  --identity "${IDENTITY:?}" --server-key "${SERVER_KEY:?}" \
  --core-archive "${LINUX_ARCHIVE:?}" --tls-name "${SERVER_NAME:?}" \
  --port 18443 --https-port 19443 --seconds 600 \
  --allow "${SERVICE_NAME:?}=${SERVICE_IP:?}:443" --output "${NEW_DIR:?}" \
  --data "${DATA:?}" --check-nodes
proxy-workbench "$@"
```

The first call is offline. Verify the Ed25519 fingerprint independently,
the two names and addresses, the core digest, ports, duration, `subscription_format`, service
checks and output path. Set `REVIEW` privately to the exact `confirm` value.
Submit within five minutes only if you approve the following actions.

```sh
proxy-workbench "$@" --confirm-owner --confirm-deploy --confirm-credentials \
  --confirm "${REVIEW:?}"
```

The second call sends the approved archive and temporary settings over
OpenSSH and executes a fixed Python supervisor under the reviewed account.
It creates a private session directory, checks the core configuration
and verifies that the child owns both listeners. Workbench retrieves the
subscription directly over TLS at the pinned server address and compares
all bytes. With `--check-nodes`, a service refusal stops the checks. If
only one path is reachable, `preferred_row` identifies the first passing
row. No listener is selected for an application automatically.

**After 3.2.0, from source.** Add `--require-all-nodes` alongside
`--check-nodes` before preview if every entry in the subscription should
work before handoff. Check `all_nodes_required: true` and
`service_requests: 2` in the preview and keep both flags for confirmation.
The two checks use the installed Mihomo core. There are no extra requests.
If only one path passes, `not_all_nodes_passed` stops the temporary session
and withholds the profile, link and QR. If the service refuses a request
or neither path passes, `service_check_failed` still applies. These checks
run after the server starts. Check closure separately if the confirmation
of shutdown is lost. For offline version and syntax checks, also use
[`--check-subscription`](#verify-the-subscription-before-sending-it-to-the-server).

When `state` is `serving`, the following files appear together.

- `nodes.conf` contains two personal links. With [node-port](../proxies/personal-nodes.md#use-the-cli)
  use row 1 for Hysteria 2 or choose row 2 to use TCP when UDP is unavailable.
- `subscription.conf` contains one private HTTPS URL. For the default
  `base64` format in [Desktop](../proxies/personal-nodes.md#check-private-https-subscriptions-in-desktop),
  enter that path, the exact server name **with** the subscription port,
  and `subscription_sha256` from the serving message. Use the original
  approved service name for the check.
- `invite.html` opens locally and renders the QR without external resources.
  The default QR encodes the HTTPS URL for clients that understand a
  Base64 list of the two link types. The optional sing-box QR opens the
  remote profile import screen. The Mihomo QR contains only the private
  HTTPS URL. Check the result in the receiving app.
- With `--mihomo`, `mihomo.json` contains the exact bytes covered by
  `subscription_sha256`. Import this file manually.

Each file grants access or contains credentials. Keep files out of logs,
cloud sync and public folders. The local process list and SSH audit log
can reveal the server, destination and user. The application does not
print the generated passwords or the full URL. The server operator can
read them and see the service traffic metadata.

Keep the `receipt` from the `serving` message private. It identifies this
one execution and grants no access. Press Ctrl+C to stop. The remote
worker stops its core on SSH input closure or expiry, closes HTTPS and
removes its own temporary files and directory. It then leaves an empty
0600 file named `.closed-SESSION` in the private `.proxy-workbench-host`
directory. The session ID is the middle field of the receipt. Each
successful cleanup leaves one such file for later verification.

Look for `cleanup_confirmed: true` in the `closed` message or in
`interrupted` after Ctrl+C (exit 130). A network failure can delay
shutdown until the remote deadline. A lost acknowledgement produces
`cleanup_unconfirmed` (exit 2) with the receipt on standard output,
including when the complete upload may have arrived before startup
was acknowledged. Local files and downloaded profiles remain. Stop
using them, remove old copies and choose a new output directory and
review for each new session.

### Verify the subscription before sending it to the server

**After 3.2.0, from source.** On macOS or Linux, a server owner can
require an offline check of the exact JSON before the first SSH
connection. Use a private UTF-8 server requirements file. For
`--sing-box`, use the local sing-box 1.14.9 executable for this computer.
On a Mac with Apple silicon choose the ARM64 executable, including when
Workbench runs under Rosetta. For `--mihomo`, use the literal word
`installed` to select the [pinned core](../development/vpn-distribution.md) already
installed under `--data`. The server archive remains the Linux build of
sing-box for the server's own processor.

Save the following as `requirements.json` with owner-only permissions.
`serverVersion` describes the server archive. `minClientVer` is the
operator's policy. Include the minimum for the selected client. Include
`mihomo` also when checking a sing-box profile with the
[separate HTTPS checks](#review-start-and-stop) enabled by `--check-nodes`.

```json
{
  "schema": 1,
  "serverVersion": "1.14.9",
  "minClientVer": {"sing-box": "1.14.9", "mihomo": "1.19.35"}
}
```

For example, to review one saved host without enabling the extra requests,
use absolute paths for `LOCAL_SING_BOX` and `REQUIREMENTS` and the
variables from the saved-host example.

```sh
set -- ssh-port host --saved files --data "$DATA" \
  --core-archive "$LINUX_ARCHIVE" --tls-name "$SERVER_NAME" \
  --port 18443 --https-port 19443 --output "$NEW_DIR" --sing-box \
  --check-subscription "$LOCAL_SING_BOX" "$REQUIREMENTS"
proxy-workbench "$@"
```

For a Mihomo profile with the offline check, use this complete preview
instead. Workbench checks the installed executable against its pinned
SHA-256 and compares its release to `minClientVer.mihomo`. It does not
download a core or run one during preview.

```sh
set -- ssh-port host --saved files --data "${DATA:?}" --mihomo \
  --core-archive "${LINUX_ARCHIVE:?}" --tls-name "${SERVER_NAME:?}" \
  --port 18443 --https-port 19443 --output "${NEW_DIR:?}" \
  --check-subscription installed "${REQUIREMENTS:?}"
proxy-workbench "$@"
```

1. Review the normal host details and `subscription_client`. Check the
   local platform, executable digest, policy digest, version and minimum.
   `pending` means the validator has not run. The review starts no
   process on the server and makes no service request.
2. Only if you also consent to running the local validator with a private
   temporary copy of the exact profile, repeat the complete command
   within five minutes with the additional flag below. This step starts
   the approved host **after** the local check succeeds.

   ```sh
   proxy-workbench "$@" --confirm-owner --confirm-deploy --confirm-credentials \
     --confirm-client-check --confirm "$REVIEW"
   ```

3. In the `serving` event, require `subscription_client.status` to be
   `passed`. The pinned validator ran without network access, and the
   subscription read back from the server matched the original bytes.
   For Mihomo, the offline check verifies the version banner and runs
   `-t` on the generated JSON. Check import and connectivity separately
   in the receiving client.

A missing program minimum, a different server version or a client below
the approved minimum blocks launch. If the binary, policy or bookmark
changes, start a new review. When isolation is unavailable or the validator
rejects the profile, Workbench sends nothing over SSH and reserves no
session receipt. The optional local check is separate from permission to
send HTTPS requests. Keep the approved local files unchanged while the
session is running.

### Import a temporary profile in Mihomo

**After 3.2.0, from source.** Add `--mihomo` to a saved or manual host
command before preview. Omit `--sing-box`. For an optional local check,
use the [Mihomo preview and confirmation](#verify-the-subscription-before-sending-it-to-the-server)
above. Otherwise use the [normal confirmation](#review-start-and-stop).
Check `subscription_format` is `mihomo` and `service_requests` is zero
unless you requested `--check-nodes`.

1. Wait for `serving`. Open the private output directory and transfer
   `mihomo.json` securely to your own device. The QR in `invite.html`
   offers the same JSON over HTTPS while the session is live. Compare
   the file's SHA-256 with `subscription_sha256` before importing.
2. In a Mihomo client that accepts JSON, import the file as a **local**
   profile. Keep automatic updates and connection tests off. Check that
   the client preserves **Rule** mode and the supplied rules.
3. In **Personal**, choose **Hysteria 2** for UDP transport or
   **Shadowsocks 2022** for TCP transport. The choice is manual. Both
   entries permit only the approved service name on TCP 443. Other
   destinations, ports and UDP relay requests are rejected. The profile
   has no listener, TUN, DNS configuration or direct fallback. Import
   alone does not connect an application. Use `nodes.conf` for Workbench
   node checks.
4. After stopping the host, verify closure and remove the imported
   profile and private copies, including any downloads.

### Import a temporary profile in sing-box for Android

1. Add `--sing-box` to the saved or manual launch arguments **before**
   review. For example, with the saved profile and variables above, run

   ```sh
   set -- ssh-port host --saved files --data "${DATA:?}" --sing-box \
     --core-archive "${LINUX_ARCHIVE:?}" --tls-name "${SERVER_NAME:?}" \
     --port 18443 --https-port 19443 --output "${NEW_DIR:?}"
   proxy-workbench "$@"
   ```

2. Verify `subscription_format` is `sing-box` and follow
   [Review, start and stop](#review-start-and-stop) with these exact
   arguments. Changing format invalidates approval. For `qr_too_long`,
   use a shorter certificate name that resolves to the same approved
   server and repeat the review. The import QR fits a 76-character name
   with a five-digit port.
3. Wait for `serving` and open `invite.html` privately on the computer.
   The QR contains a secret `sing-box://import-remote-profile` link.
   Use a trusted scanner on your own Android device. Open it only in
   the official sing-box for Android (SFA, `io.nekohasekai.sfa`). If you
   cannot verify which app will receive the link, add a **Remote** profile
   in SFA using the private HTTPS URL from `subscription.conf` instead.
4. In **Import remote profile**, check the server name and HTTPS port
   against the preview. Choose **OK**, verify the URL, turn off **Auto
   Update** and choose **Create**. Look for **Proxy Workbench** in SFA
   and check that the profile saved without an error. **Update** requests
   another copy while this session is active.
5. After stopping the host, verify closure and delete the profile in
   SFA. Remove local copies, scanner history and clipboard contents.
   A failed update can leave the previous profile on the phone.

The HTTPS response is JSON for SFA. Use `nodes.conf` for Workbench node
checks in this mode. The profile offers a manual choice of Hysteria 2
or Shadowsocks 2022 on the same numeric server and port. Its only allowed
destination is the reviewed service name on TCP 443. The server still
pins that service to its approved IPv4. The profile includes no listener,
TUN, DNS configuration or automatic probe. Import leaves device traffic
unchanged. The CLI digest covers the JSON checked by Workbench and cannot
confirm a download by the phone.

### Recover host receipts from a local journal

Add `--journal morning` to the [saved host
arguments](#use-one-saved-ssh-profile-for-hosting) for both preview and
launch. Verify `journal` and `journal_row` alongside the usual launch
details before approval. Choose a non-sensitive local name of 1–32
lowercase letters, digits, hyphens or underscores starting with a letter.
One name holds up to eight launches on the same saved profile. For
`journal_full`, use a new name. Existing rows stay available.

On **Windows**, use a [non-elevated terminal](#windows-command-line)
and Python 3.13 or newer for hosting. Use the same absolute data path
each time, on a fixed local drive with persistent access controls. Avoid
network drives, junctions, links and alternate data streams. In
**Properties → Security → Advanced**, verify that you own the data folder
and that inheritance from its parent is disabled. A suitable private
folder gives your login **Full control → This folder, subfolders and
files**. Workbench creates the journal and lock with access for your
login only. It stops if the required checks fail. It never changes
existing permissions.

For a PowerShell launch preview, set `$Data`, `$LinuxArchive`, `$ServerName`
and `$NewDir` to the [saved hosting](#use-one-saved-ssh-profile-for-hosting)
values. Review all [launch details](#review-start-and-stop) before using
the confirmation flags.

```powershell
$launch = @('ssh-port', 'host', '--saved', 'files', '--data', $Data,
  '--core-archive', $LinuxArchive, '--tls-name', $ServerName, '--port', '18443',
  '--https-port', '19443', '--output', $NewDir, '--journal', 'morning')
proxy-workbench @launch
```

Only after approval, set `$Review` to that preview’s `confirm` value and run
`proxy-workbench @launch --confirm-owner --confirm-deploy --confirm-credentials --confirm $Review`.

The approved launch writes an `unconfirmed` receipt **before starting
SSH**. A confirmed shutdown changes that row to `closed`. A crash or
failed connection can leave an unconfirmed row even if the server never
started. This status alone tells you neither that a server ran nor that
it stopped.

After a disconnect, use the same local login, data folder, journal name
and saved profile. You need no launch files or copied receipt.

```sh
set -- ssh-port host --saved files --data "${DATA:?}" --check-journal morning
proxy-workbench "$@"
```

In PowerShell, set `$Data` to the original path and use the same saved name.

```powershell
$check = @('ssh-port', 'host', '--saved', 'files', '--data', $Data, '--check-journal', 'morning')
proxy-workbench @check
```

This step is offline. If all rows are `closed`, it reports the stored
results and finishes. Otherwise verify `action` is `check_journal`,
`read_only` is true, and the server, SSH port, login, fingerprint and
session IDs are correct. Review `check_rows`, which selects every
unconfirmed row. Set `REVIEW` to this preview's `confirm` value and
approve within five minutes.

```sh
proxy-workbench "$@" --confirm-owner --confirm-check --confirm "${REVIEW:?}"
```

In PowerShell, set `$Review` to the new check preview’s `confirm` value
and run `proxy-workbench @check --confirm-owner --confirm-check --confirm $Review`.

The [read-only check](#verify-one-host-session-after-a-disconnect) runs
once per selected session. It never uploads the archive or restarts a
server. Each verified closure is saved locally before the next check.
After interruption or `cleanup_unconfirmed`, allow the original deadline
to pass and repeat the preview. Only unresolved rows need fresh approval.
Ask the administrator to verify any session that remains uncertain.

Keep the local data folder under your ownership, without links or write
access for other accounts. Protect `ssh-host-morning.json` and its
`.lock` sibling. The owner-only JSON contains receipts, statuses and an
integrity tag. It omits addresses, keys, credentials and QR content.
For `journal_busy`, wait for the other command to finish. For
`journal_missing`, `journal_changed` or `ssh_storage`, check the original
folder, name, permissions and profile. On Windows, `unsafe_path`,
`unsafe_permissions` or `private_storage_unavailable` can indicate an
unsupported drive, missing Windows APIs or unsuitable access controls.
Preserve existing files. If you still have the printed receipt, you
can also check it individually.

### Verify one host session after a disconnect

Use the original login, identity, pinned Ed25519 key and SSH profile.
Omit `--sing-box`, `--mihomo` and all launch options for this read-only check.
Set `RECEIPT` to the full `hc1.…` value from this run. For a saved
profile, replace `files` with its original name.

```sh
set -- ssh-port host --saved files --data "${DATA:?}" --check-closure "${RECEIPT:?}"
proxy-workbench "$@"
```

For manual hosting use the same manual profile, including any custom
`--ssh-port` and `--seconds`, in place of `--saved files`.

```sh
set -- ssh-port host --server "${SERVER_IP:?}" --user "${SSH_USER:?}" \
  --identity "${IDENTITY:?}" --server-key "${SERVER_KEY:?}" --seconds 600 \
  --allow "${SERVICE_NAME:?}=${SERVICE_IP:?}:443" --data "${DATA:?}" \
  --check-closure "${RECEIPT:?}"
proxy-workbench "$@"
```

The preview is offline. Verify `action` is `check_closure`, `read_only`
is true and the session ID, address, login, SSH port and host fingerprint
match your records. Set `REVIEW` to this preview's new `confirm` value.
Within five minutes, authorize one read-only SSH command.

```sh
proxy-workbench "$@" --confirm-owner --confirm-check --confirm "${REVIEW:?}"
```

A successful check returns `closed`, the session ID and
`cleanup_confirmed: true`. The command checks only the metadata of the
private host folder, this session's empty completion file and absence of
its session directory. It never searches processes or ports, reads
server credentials, starts a core, stops a process or deletes files.
Use a trusted dedicated account. Anyone controlling it can alter its files.

A running session, a lost completion file, leftover directory, broken SSH
connection or unexpected reply cannot confirm closure. For
`cleanup_unconfirmed`, allow the original deadline to pass and repeat the
review and check. For `invalid_receipt`, verify the exact receipt and
original profile. If the receipt was lost, use the
[local journal](#recover-host-receipts-from-a-local-journal) if enabled.
If no receipt is available or closure remains uncertain, ask the server administrator to
verify this session before relaunching. Keep its completion file for as
long as you need to repeat the check.

### Verify several host sessions after a disconnect

Use `--check-closures` for 1–8 distinct receipts from the same **saved**
profile. Keep manual sessions separate and [check each individually](#verify-one-host-session-after-a-disconnect).
Save one complete receipt per line in a private local text file. Use ASCII
with LF or CRLF line endings, no blank lines, spaces, headings or JSON.
These two synthetic lines illustrate the format. They will fail verification.

```text
hc1.11111111111111111111111111111111.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
hc1.22222222222222222222222222222222.bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
```

Set `FILE` to the absolute path of your own file. Use a regular file owned
by you, mode 0600 or 0400 on macOS and Linux, without links. On Windows,
use the [same private file permissions as for the identity](#windows-command-line).
Keep the file outside the SSH profile folder. Avoid entering receipts in
shell history. The CLI shows session IDs and line numbers. Keep the output
private too.

```sh
set -- ssh-port host --saved files --data "${DATA:?}" --check-closures "${FILE:?}"
proxy-workbench "$@"
```

This offline preview verifies **all** receipts against the saved profile.
For `invalid_receipt`, check the original profile, duplicates, spelling and
line count. Verify `action` is `check_closures`, `read_only` is true and the
profile, host fingerprint, login, address, SSH port and each session match
your records. `check_rows` lists the lines to check, starting at 1.
Set `REVIEW` to the new `confirm` value and approve within five minutes.

```sh
proxy-workbench "$@" --confirm-owner --confirm-check --confirm "${REVIEW:?}"
```

The CLI runs the same read-only SSH check once per selected line, in
order. It leaves the host and receipt file unchanged. Each row is
`closed` or `unconfirmed`. A missing reply leaves that row unconfirmed.
A changed profile or local policy stops further checks. Exit 0 after
approval means every row is closed. Exit 2 indicates an error or missing
confirmation. Ctrl+C returns 130 and keeps completed rows in the report.

If the report includes `retry`, wait for the remaining sessions' original
deadlines. Set `RETRY` to the latest report's `retry` value. Keep the same
receipt file and order. For example, if only line 2 was unconfirmed,
the next preview should show `"check_rows": [2]`.

```sh
set -- ssh-port host --saved files --data "${DATA:?}" --check-closures "${FILE:?}" \
  --retry-unconfirmed "${RETRY:?}"
proxy-workbench "$@"
# Review the remaining lines and set REVIEW to this preview's new confirm value.
proxy-workbench "$@" --confirm-owner --confirm-check --confirm "${REVIEW:?}"
```

The signed retry value carries forward confirmed rows. It grants no SSH
access. For `invalid_retry`, check the original list and the latest value.
Without it, a fresh review selects every line. If any row still lacks
confirmation, ask the server administrator to verify that session before
relaunching.

### What the hosting check covered

With simulated SSH, a local CLI process exited after the final upload
chunk and before any response. A fresh command recovered the receipt
from the journal. Tests also interrupted a group check and a status write,
then verified that the next review skipped previously saved closures.
The Windows journal CLI tests simulated file handles, permissions, lock
contention, write failures and SSH. The native Windows storage test
requires a Windows host and was not run on macOS.

A Linux ARM64 guest with no external network adapter used a dedicated
unprivileged login, real OpenSSH, sing-box and Mihomo. A changed port
invalidated approval. A mismatched TLS name left no client files. Both
inputs delivered HTTPS 204, direct subscription import worked and an
alternate service was refused. A client chose the TCP entry and reached
the approved service through HTTP CONNECT and SOCKS5. After interruption
the listeners closed and the session directory was removed.

In a separate run the guest rejected UDP to the service port. With
`--check-nodes`, row 1 returned `path_unconfirmed` and row 2 returned
HTTP 204. The subscription still worked. After the operator selected
row 2, both HTTP CONNECT and SOCKS5 clients received 204.

A loopback-only Linux ARM64 guest ran three sessions on the same ports
with temporary keys, OpenSSH and sing-box. A running session did not pass
the check. Ctrl+C confirmed shutdown. Killing the local SSH client lost
the acknowledgement, then the separate check confirmed that session's
cleanup. An unexpected file in the third workspace remained untouched
and prevented confirmation.

In an isolated Android 13 ARM64 guest, a test scanner decoded the QR
from the rendered `invite.html` and sent it directly to the official
SFA 1.14.10 package. The CLI used real OpenSSH and disposable keys.
The guest had no external network adapter. Changing the reviewed format
failed before launch. The default Base64 session and the sing-box session
each closed with a verified receipt.

SFA had **Auto Update** on by default. With it turned off, **Create**
saved 736 bytes matching the CLI digest. Both entries matched
`nodes.conf` and sing-box 1.14.9 accepted the saved JSON with `check`.
A manual **Update** succeeded while the session was live. After shutdown,
**Update** showed an error and SFA kept the previous file.

In another run on Linux ARM64, a minimum version above the installed
sing-box 1.14.9 stopped the operation before SSH. With the accepted
version, omitting the client-check confirmation also prevented launch.
The service then closed its first connection before replying to HEAD.
Only the second path returned 204. With `--require-all-nodes` the command
removed the remote session, left no client directory and reported
`not_all_nodes_passed`. After fresh approval, both paths returned 204 via
Mihomo 1.19.35. The Android import, manual update and failed refresh
after revocation all ran on this subscription.

Another run placed a Mihomo session between the interrupted attempt
and the Android handoff. Approval for sing-box did not authorize
Mihomo. After its own approval, the installed Mihomo 1.19.35 validator
accepted the exact profile offline and both service paths returned 204.
An independent HTTPS client checked the certificate, response headers
and all 780 bytes against `mihomo.json`. The final receipt confirmed
cleanup before the sing-box session began. This check covered file
delivery, without running a Mihomo GUI or a system tunnel.

[The server and client CI job](../development/ci-checks.md#матрица-сервера-и-клиентов)
requires both installed programs to validate the generated files.
In CI the SSH host and the subscription response are simulated.

The Windows command was checked with simulated interfaces. The Android
test covered import and update only. It did not use a physical camera,
the system app chooser, device VPN traffic, a public VPS or a carrier network.

## Failure and verification scope

For `ssh_unavailable`, check the server address, login, pinned host
key and permission for the selected destination with the administrator.
Do not disable host verification. For `review_changed` repeat the preview
and examine the change. For `cleanup_unconfirmed`, stop using the port
and confirm that the child has exited before relaunching.

The local process list may show the SSH login, paths and approved addresses.
Keep the machine and other processes under your account trusted. The SOCKS
password is private to the local listener.

A disposable ARM64 Linux guest without a physical or virtual external
network adapter ran an OpenSSH server and a TCP service with ephemeral
keys. The CLI refused another name and a changed destination port.
The approved service received a random marker and sent back the expected
reply. Killing the CLI closed the connection and cleaned up the private
socket directory. Real VPS accounts, cloud costs and Windows were outside
this check.

Windows CLI and Desktop tests substitute synthetic files and a local stdio process,
simulate the TLS handshake and use loopback SOCKS5. Native Windows file
permissions, process ownership and Windows OpenSSH still require a Windows
run.

Desktop unit tests use synthetic key data and a local Unix echo socket in place
of an SSH server. They exercise the Gateway controls, authenticated SOCKS5
on loopback, peer process checks, refusal of another name and teardown.
Some HTTPS tests simulate the TLS stream and inspect the hostname and
certificate verification settings. The Desktop one-time check test uses
Chrome, a local TLS service and a temporary certificate authority confined
to the test worker. It covers HTTP 200, reconnecting without a check and
a fresh HTTP 403. No test contacts an external HTTPS site.

The saved-profile CLI and Desktop browser tests use three disposable profiles
and local TLS services in place of OpenSSH. They verify the SOCKS5 path, HTTP 200 and 403
results, closed ports, supervisor cleanup and unchanged bookmarks.
CLI and Desktop resume tests verify that only the earlier HTTP 403
service receives a second request, including after a Desktop restart. Simulated interruptions and cleanup failures exercise
the progress file and the fresh confirmation requirement.

A separate Desktop test uses Chrome, synthetic saved profiles and simulated
check results. It edits a selected quote after review, verifies that no
check starts, then approves a two-currency estimate and resumes the single
unfinished check. The saved profiles and progress contain no rates.

A Chrome test stops a named group after one local TLS success, resumes
only the remaining service and reviews both results after a page reload.
It checks that separate provider totals appear on the right profiles and
that only the confirmed row launches a new listener. Local TLS workers
stand in for OpenSSH.

A Desktop test uses Chrome and synthetic SSH profiles with a simulated
connection timeout and local HTTP 200 and 403 responses. It verifies the
selected retry after reload and a separately approved port for that
profile. A transport test distinguishes a TLS connection timeout from a
read timeout after GET.

A four-profile `--exact` run in a loopback-only Linux ARM64 guest used
OpenSSH, temporary keys and four local HTTPS services. After 200 and 403,
SIGINT interrupted the batch. With two workers, both remaining checks
reached their services concurrently. Each of the four services received
one GET. The earlier 403 kept the final exit status at 1 even though
there was no work left. No worker socket directory remained.

A separate `ssh-port check-saved` test ran two approved profiles under
UID 1000 in a Linux ARM64 guest with loopback only. The real OpenSSH
server accepted two connections using disposable keys. Two local HTTPS
services returned 200 and 403. The CLI reported one pass and one refusal,
then both connections closed and no worker socket directories remained.
The guest had no default route and the host network stayed unchanged.

In a separate Linux ARM64 run, the packaged AppImage opened the Desktop
panel with an authenticated local session in an isolated guest. It loaded a
prepared profile and started a real OpenSSH connection after review. The
SOCKS5 port refused a different name and port, delivered a random marker
to the approved service, returned its reply and closed on the owner's
explicit stop. This used a disposable key and no external network adapter.
