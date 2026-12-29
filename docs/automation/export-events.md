# Export events and n8n

Use this optional Python command to save completed export counts on disk, send them to a local HTTP receiver, or (with `--allow-remote`) send them to a remote HTTPS webhook. It runs separately from the GUI, scheduler and exporter. Local Git history and private offline Git bundles require explicit confirmation. No n8n node is installed.

## Preview without sending

Point `--data` at the existing Workbench data directory, one level above `exports/`. Run this from an installed Python package or a source checkout with its dependencies available.

```sh
python -m proxy_workbench.export_events --data ./data --once
```

This reads the active publication and prints a JSON preview. It makes no requests and writes no receipt, even if a webhook is configured. Without `--once` the command watches for changes every three seconds. Stop with Ctrl+C.

## Collect summaries on disk

Use the built-in inbox to keep a local history without a webhook. These commands
use the same data directory and publication checks as the preview. Neither
command opens a network connection or reads the webhook setting.

```sh
proxy-workbench export-events --data ./data --collect --once
proxy-workbench export-events --data ./data --inbox --limit 500 > summaries.json
```

The first command records the current eligible publication in
`export-inbox.sqlite3`. Its receipt and counts share one row. The command
prints `collected` only after the transaction commits. If the process exits
before printing that result, repeat the command. An identical retry returns
`already_collected` with the original `seq` and `event_id`. Different
generations with equal counts and times get separate entries. A conflicting
summary for a retained ID fails with exit code 2 and leaves the entry intact.
Collection and webhook delivery have independent receipts and can run together.

Omit `--once` to watch until Ctrl+C. One collector can run per data directory.
On restart it looks for the newest known generation in the committed
publication window and collects its retained successors in order. With no
match it starts at the active publication. A publication that left this
window before collection can be missed.

The second command reads the inbox without changing it. The JSON object
includes `retained`, `latest_seq` and `events` in collection order. Each
entry contains its sequence number, hashed generation ID, `received_at`
in Unix seconds and `summary` with only `published_at`, `scope_candidates`,
`checked`, `passed` and `exported`. No proxy addresses, credentials or URLs
are stored. The default limit returns the newest 20 records. Use
`--limit 0` for the count and latest sequence number alone.

The inbox keeps the newest **500** entries and their duplicate protection.
Archive the JSON before older entries expire if you need a longer history.
Republishing a generation after its entry expires can record it again.
Readers can use `seq` to skip entries already read and detect gaps within
the same inbox. A new database starts a new sequence.

## Archive reports for one collection

Use a collection you are authorized to summarize. Replace `col-1` with its ID
and choose a **new local directory** outside your data folder and any Git
checkout. Its parent must exist. Keep both directories under your control.

```sh
proxy-workbench export-events --data ./data --archive ../reports --collection col-1 --once
```

Open `../reports/README.md` to review the Proxy Workbench report. The six
generated files contain only fixed labels, counts and the publication time.

- `summary.json` contains the same five numbers as a preview.
- `http.json`, `https.json`, `socks4.json` and `socks5.json` each contain
  `protocol`, `published_at` and `exported`. The command counts entries while
  checking the export files and verifies that the four totals add up.
- `README.md` links to the JSON reports. The reports omit addresses, access
  details, source names, collection and profile IDs, and generation names.
  Review whether the totals and timestamps themselves are suitable to share.

For scheduled refreshes, keep the watcher running alongside your existing
export schedule. This example checks immediately and then every 15 minutes.
The default interval is 3600 seconds. Use 1–86400 seconds, or use `--once`
without `--interval` from your own scheduler. Stop the watcher with Ctrl+C.

```sh
proxy-workbench export-events --data ./data --archive ../reports --collection col-1 --interval 900
```

Each check samples the active publication. It skips other collections,
incomplete runs and withdrawn publications, leaving the last report in
place. Publications between checks can be missed. The watcher runs no
proxy checks and adds no sources. It records the verified summary in the
same [local inbox](#collect-summaries-on-disk) before writing reports,
so the inbox can record a publication even if writing the report fails.
Run only one collector or archive watcher per data folder.

### Optional local Git history

The following command authorizes a local commit of the reviewed report
if it is still current, or the latest eligible report if the export changed.

```sh
proxy-workbench export-events --data ./data --archive ../reports --collection col-1 --once --confirm-commit
```

Only `--confirm-commit` invokes Git. It creates a repository in the dedicated
folder on first use and applies to that invocation, including every refresh
when watching. Git uses a fixed Proxy Workbench author, disables hooks and
ignores user and system configuration. It configures no remote and never
pushes or requests a token. Without the flag subsequent changes stay on disk
until a confirmed run. A new publication time counts as a change.

The JSON result is `archived`, `committed` or `unchanged`, with the inbox
sequence number. The command keeps a private ownership and checksum record
in `--data`. An unrecognized destination, edited report, extra file, changed
Git configuration or failed verification stops the run with exit code 2.
Keep the directory dedicated to the command. If its record is missing or
a write was interrupted, preserve the old folder and choose a new path.
Only the six generated files are intended for sharing.

### Publish reports to a local Git reader

Use `--publish-local DIR` with `--confirm-commit` to maintain a separate
bare Git repository. This is a local handoff on one machine. Choose a new
directory on a trusted local disk outside the data folder, report folder
and any checkout. Use an existing parent directory without links or
`..` components. Avoid mounted shares and cloud sync. On Windows use
Python 3.13 or later and a fixed drive.

From a directory outside any Git checkout, start a foreground watcher.
It samples the active publication immediately and then every 15 minutes.
Use `--once` instead of `--interval 900` for one run.

```sh
proxy-workbench export-events --data ./data --archive ./reports --collection col-1 --confirm-commit --publish-local ./counts.git --interval 900
```

Wait for `published`. In another terminal in the same directory, clone
once as the same user. Read `reader/README.md` and `reader/summary.json`.
For future updates, repeat only the pull command.

```sh
git clone --no-local ./counts.git reader
git -C reader pull --ff-only
```

The receiver's `main` branch starts with the first approved snapshot. Each
change adds a commit with the six generated reports and the publication
time in UTC. The publisher builds these files from verified counts. It
copies no Git objects from the working archive, configures no remote,
uses no network transport and runs no hooks. The two histories have
independent commit IDs. Omitting `--publish-local` leaves the receiver
alone. A later run publishes only the current eligible snapshot, skipping
intermediate changes. An identical snapshot returns `unchanged`.

Keep the receiver read-only for consumers. Its private receipt under
`--data` binds it to one archive and collection. Repeating the command
after interruption at the branch update reconciles the receipt with the
actual tip. A different tip, modified configuration, extra refs, hooks or
manual repacking stops the watcher with exit code 2. The publisher never
force-updates the branch. Preserve a damaged receiver and choose a new
path. The working archive and inbox can be ahead if delivery failed.
Stop the watcher with Ctrl+C. Both histories remain on disk.

## Schedule a private GitHub snapshot

Use this source-checkout feature for **your own** numeric HTTP and SOCKS5
endpoints that have no credentials. It is separate from the local report
and group-port commands. Preview and generation are offline. Delivery
requires a deliberate workflow installation. Only use a dedicated private
repository on GitHub.com and a trusted, isolated, self-hosted Linux runner.
Anyone able to change a workflow on that runner could read local files.
Restrict write access and never run untrusted pull requests there. See
[GitHub’s runner guide](https://docs.github.com/en/actions/concepts/runners/self-hosted-runners).

1. On the runner, use an ordinary, dedicated account with the current
   Workbench installed. Run checks separately in an active private
   collection. Save the exact approved URIs in a private file, one per line.
   Use 1–64 unique canonical entries such as `http://192.0.2.2:8111`
   and `socks5://192.0.2.3:9222`. The examples are documentation addresses.
   Use `chmod 600 own.txt`. Leave out passwords, comments, blank lines,
   hostnames and ports belonging to other people.
2. Use the new folder shown below under the runner account’s home directory,
   outside any checkout and the data folder. Record the
   repository’s exact name and numeric ID. Choose a deadline more than
   two minutes and at most seven days away. Preview the export.

```bash
until_time=$(( $(date +%s) + 86400 ))
options=(--data ./data --archive "$HOME/.proxy-workbench-publish"
  --collection "$COLLECTION_ID" --profile "$PROFILE_ID" --profile-revision 1
  --allow ./own.txt --repository owner/private --repository-id 501
  --until "$until_time")
proxy-workbench export-events publish "${options[@]}"
```

3. Check every entry, repository, branch and Unix deadline. If they match,
   use the returned `confirmation` in place of `DIGEST`. The confirmation
   covers the exact snapshot and workflow. Preview again if the measurements
   have changed. This step writes only to the new private folder.

```bash
proxy-workbench export-events publish "${options[@]}" --confirm DIGEST --confirm-owned
```

4. Review the local `snapshot/` against the preview's `sha256` checksums.
   The three text files contain one approved URI per line. The JSON file
   contains schema version 1, each URI with `checked_at` and `valid_until`
   and the earliest expiry. The README includes “Сделано с Proxy Workbench”.
   These files document the initial selection. The job reads current
   measurements from Workbench on every run. Keep this copy private and
   discard it at expiry. Keep `approval.json` in the approved folder with
   mode 0600. It contains local paths and the approved addresses.
   Install the same Workbench build and its
   dependencies in `$HOME/.proxy-workbench-publish/venv`. Keep the data and
   selection file at their approved locations. Use runner labels `linux` and
   `workbench-private`. Leave access to the runner restricted to this repository.
5. To enable delivery, install **only** the generated
   `.github/workflows/workbench-private.yml` at that exact path on the
   private repository’s default branch `main`. Preserve the file bytes.
   Never commit the approval, selection, local copy or virtual environment.
   The [workflow](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)
   requests write access to contents with the job token. It needs no personal
   token. Use **Run workflow** on `main` for the first delivery. Scheduled
   starts are requested at minutes 7, 22, 37 and 52 of each hour UTC.
   A scheduled run may start late.

The runner uses `export-events publish --approval` with the generated digest.
It verifies the job context, repository ID, name, private visibility and
workflow on `main`. Forks are rejected. The workflow sends only the intersection
of the reviewed file and the [read-only match query](../proxies/quick-find.md#получить-только-готовые-результаты)
for the approved profile revision. At preview all selected addresses must
be present in the first 1,000 fresh matches among up to 5,000 members.
Allow more than 60 seconds of validity at each reading. Later runs drop
stale and restricted entries, even if this produces empty lists.
The job neither checks proxies nor imports new addresses.

The separate `pwb-snapshot-…` branch contains `all.txt`, `http.txt`,
`socks5.txt`, `proxies.json` and `README.md`. Read the metadata before using
a list. Discard a list by `expires_at` and each address by `valid_until`.
Timing values use Unix seconds. A new approved snapshot is a separate
Git commit. After the first commit the job sends only changed files.
An identical snapshot requires only reads. The job updates
the branch without force and stops on a conflicting commit.

### Recover a lost GitHub branch reply

If the reply to creating or updating the snapshot branch is lost,
`publish --approval` checks the result automatically in the same run.
Recovery uses only reads. It never retries the write. Look for
`"result": "published"` with `"reconciled": true` and the commit ID.
The job checks the exact branch tip twice. The commit ID, parents,
approval marker, tree and all five file IDs must match the intended
update. The private repository, installed workflow, local approval and
current selection must still pass their checks.

A missing commit ID, an explicit rejection or an inconclusive check
leaves the run failed with exit code 2. A write may already be visible.
Before retrying, inspect the approved branch and verify the repository
identity, privacy, permissions and installed workflow. Preserve any
competing commit. An unchanged snapshot on the next scheduled run
still needs only reads. Recovery does not resume a terminated process.

Disable the workflow and move the local approval aside to stop future
runs. Changes to the selection file require new approval. A running
upload may already have sent the files. **History, old branches and
copies remain after expiry.** Keep the repository private. Changing its
visibility can disclose old data. For renewal use a new preview and
replace the installed configuration after stopping the old job.

The earlier `github-workflow` command still creates only `approval.json`
and `workbench-private.yml` at the folder root. Its installed workflows
continue to use `publish-github`. Check the branch manually after a lost
reply with that command. Approvals are specific to each command.

Run `python -B -m unittest tests.base.storage.test_publish158 tests.base.storage.test_publish323 tests.proxies.export.test_publish211`
on a POSIX host with Git for an [offline rehearsal](../../tests/base/storage/test_publish323.py).
It uses synthetic measurements, the actual CLI, SQLite and real commits
and pushes to a temporary owner-only bare repository. It checks the files,
repeat runs, revoked access, write denial and a competing commit.
The [recovery tests](../../tests/base/storage/test_publish158.py) drop replies to both
branch operations and check for duplicate writes, mismatched contents
and changes of access in one temporary Git checkout.
The [earlier tests](../../tests/proxies/export/test_publish211.py) cover a lost success
reply with `publish-github`. The GitHub API, runner event and job token
are simulated. Live GitHub Actions scheduling and permissions have not
been tested.

## Schedule a private snapshot with local Gitea Actions

For an isolated Linux host with **Gitea and the runner on the same machine**,
use `gitea-workflow`. This is a separate destination with its own approval.
GitHub jobs never switch to Gitea. The same address selection, expiry,
four starts per hour, five output files and retention warnings apply.

1. Use a dedicated private repository with default branch `main`, Actions
   enabled and no untrusted writers. Set up a repository-only Linux
   act_runner in host mode with labels
   `self-hosted:host,linux:host,workbench-private:host`. Use a dedicated
   runner account with Bash and Git at `/usr/bin/git`. A host job has access
   to that account's files. Keep the runner separate from the server account.
2. Use HTTPS at `https://127.0.0.1:3080` or change the port below. The server
   certificate must cover IP address `127.0.0.1`. Configure the runner to
   trust the local CA. Give the runner account a private copy of the CA
   certificate in PEM format, without a private key (`chmod 600 ca.pem`).
3. Build the `options` array from the [GitHub example](#schedule-a-private-github-snapshot)
   with the **Gitea** repository name and numeric ID, a fresh deadline and
   a new approval folder. Check the preview including the port, CA fingerprint
   and approved addresses before replacing `DIGEST` with its confirmation.

```bash
local_options=("${options[@]}" --port 3080 --ca ./ca.pem)
proxy-workbench export-events gitea-workflow "${local_options[@]}"
proxy-workbench export-events gitea-workflow "${local_options[@]}" --confirm DIGEST --confirm-owned
```

4. Install Workbench in `$HOME/.proxy-workbench-publish/venv` as above.
   Commit only the generated `.gitea/workflows/workbench-private.yml` file
   to `main`, copying it byte for byte from the approval folder. Keep the
   approval, CA and selection files local. Monitor the job in Gitea Actions.

Each job checks the CA fingerprint, repository identity and privacy, and
the workflow bytes on `main`. It uses the job token for Gitea's API and
Git over HTTPS, with no redirects or force pushes. A CA change requires
new approval. On `push_unconfirmed`, check the snapshot branch, its write
permissions and branch protection before retrying. Previous commits still
contain older entries even after an empty snapshot.

[Offline tests](../../tests/proxies/checks/test_snap218.py) cover approval and runner checks.
An isolated Linux VM with loopback only ran the generated workflow with
Gitea 1.25.4, act_runner 0.2.13 and Git 2.47.3. Advancing the guest clock
triggered the real scheduler. The runs created the snapshot, removed a
revoked entry while retaining the parent commit, skipped an identical
tree and preserved the branch when write access was denied. After write
access returned, the next run committed the empty selection. A subsequent
run preserved an operator's intervening commit and reported failure.
This test does not exercise GitHub.com or GitHub's token permissions.

## Private archive of local group ports

Use this one-shot mode to keep a private copy of the client addresses for
your [saved group ports](../gateway/group-ports.md). A publication cannot prove that
its upstream addresses belong to you or are safe to copy. The command
reads only `group-ports.json`. It can export only `127.0.0.1` and the saved
ports you explicitly select. It never starts a listener, checks availability,
reads published addresses, opens a vault, writes an inbox receipt or
contacts a webhook.

Choose an existing, owner-controlled parent directory outside your data
folder and any Git checkout. Use a local disk without sharing or cloud sync.
The command cannot detect all mounted or synchronized folders. The final
directory must be new. Use paths without links or `..` components.

1. Preview one to 200 distinct saved ports. Repeat `--local-port` in the
   desired order. This step writes nothing.

   ```sh
   proxy-workbench export-events --data ./data --archive ./private/group-ports --once --local-port 8901 --local-port 8902
   ```

2. Check `entries` in the `local_preview` result. Each local port supports
   both HTTP and SOCKS5 even when the group's upstream filter names one
   protocol. To approve the exact files, replace `DIGEST` with the full
   `confirmation` value from that preview and rerun the same command.

   ```sh
   proxy-workbench export-events --data ./data --archive ./private/group-ports --once --local-port 8901 --local-port 8902 --confirm-local DIGEST
   ```

3. Check for `local_archived` and keep the preview's `sha256` values
   separately if you need to verify a local copy. The directory contains
   `all.txt`, `http.txt` and `socks5.txt` with one URI per line and
   `proxies.json` with the same array of `protocol`, `host` and `port`
   objects as `entries`. These are unencrypted client settings. They omit
   group names, filters, member IDs and credentials. A loopback address
   always points to the computer using it. Verify the corresponding group
   in Workbench before configuring a client.

Approval covers the selected group settings, their order, the data and
destination directories and the exact output bytes. Usage counters can
change independently. An edited selection, unsafe path, existing destination
or mismatched confirmation returns exit code 2. Review a new preview after
changes. The command writes all four files together into a new owner-only
directory (POSIX mode `0700` with files `0600`, Windows requires Python 3.13
or later). On POSIX, your account must own the data directory, settings
file and destination parent, with no write access for group or others.
Keep the directory private. This saved-settings mode requires `--once` and refuses
`--collection`, `--interval`, `--confirm-commit` and all delivery modes.

### Periodic private snapshots of running ports

Start the interface with local archive support for this session. Use the
same account and data directory for both commands. This opt-in allows the
interface to signal which group ports are running. It creates no schedule
and opens no extra listener.

On macOS or Linux, run the following command.

```sh
PROXY_WORKBENCH_LOCAL_ARCHIVE=1 proxy-workbench gui --data ./data
```

On Windows, use Python 3.13 or later for both processes. Keep the data and
archive on a fixed local disk with Windows file permissions and locking,
such as NTFS. Use full directory names in both commands. The watcher
checks the file owner even when Windows abbreviates the account identifier.
Network drives, junctions and other reparse points are refused.
Start the interface from a dedicated PowerShell window and close
that window after quitting the interface.

```powershell
$env:PROXY_WORKBENCH_LOCAL_ARCHIVE = '1'
proxy-workbench gui --data ./data
```

In **Rotating Gateway → Group ports**, review the group and start its
port. Any program on this computer can use an enabled port. Use the same
private storage precautions as for a one-time archive. Pick a **new**
directory, for example `./private/history` under an existing `./private`.

In a second terminal, preview a one-hour session with checks every
15 minutes. Keep the same `until_time` for the confirmation.

```sh
until_time=$(($(date +%s) + 3600))
```

In PowerShell, set the deadline with this command instead.

```powershell
$until_time = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() + 3600
```

Then run the same preview command on either platform.

```sh
proxy-workbench export-events --data ./data --archive ./private/history --local-port 8901 --watch-local --interval 900 --local-until "$until_time"
```

Review `local_watch_preview`, including `entries`, the interval in seconds
and the exclusive Unix deadline. Repeat `--local-port` to select more
ports. The interval must be 1–86400 seconds. The deadline must be in the
future, at most 24 hours and at most 96 intervals away. Replace `DIGEST`
with this preview's full `confirmation` value.

```sh
proxy-workbench export-events --data ./data --archive ./private/history --local-port 8901 --watch-local --interval 900 --local-until "$until_time" --confirm-local DIGEST
```

The foreground process saves the first copy immediately, then waits the
specified interval between copies. Each `local_snapshot` identifies a
new `snapshot-<Unix seconds>` directory with the four files described
above. Each directory appears in a single rename. A delayed check skips
missed intervals. The process verifies the exact contents, permissions
and identities of earlier copies before adding another. An unexpected
file, replacement, settings change or restarted port invalidates the run.
No Git, inbox, publication reader or webhook participates in this mode.

**Stop or revoke.** Press Ctrl+C (exit 130) or move `approval.json` out of
the archive. The watcher checks approval and listener identity at least
once per three-second sleep and again before publication. Revocation,
lost listener evidence or damaged state stops it with exit code 2.
Normal expiry prints `local_expired`. To stop the ports themselves, use
**Stop port** or quit the app. For another session, choose a new directory
and review a fresh preview.

Keep these files private. They are historical client settings. There is
no current-list alias. Stopping or revoking leaves earlier copies intact.
Before using a copy, check the selected group again. Another program can
reuse a stopped port. The interface holds an exclusive lock on a temporary
owner-only file in the data directory and refreshes it from each selected
listener's event loop every two seconds. A missing lock or a timestamp
six seconds old fails verification. Saving another group in the same
interface keeps the running port's signal valid. Replacing the group
configuration outside the interface invalidates the signal at the next
refresh, even if the contents match. After an external replacement,
restart the interface and the selected ports, then review a new preview.

On Windows, the interface updates the open file handle. The watcher
checks the owner, access rules, file identity
and exclusive lock. Windows deletes the signal file when its handles close.
This local signal requires a trusted account and filesystem. It cannot
certify upstream availability or keep the port running after a check.

### Private Git repository of running group ports

Use `--local-repo` to start or continue a private Git history on a trusted
disk, outside Workbench data and all other repositories. Start the interface
with archive support, start your own ports and set `until_time` as in
[Periodic private snapshots](#periodic-private-snapshots-of-running-ports).
The same selection, storage, interval and session limits apply. Install Git
locally before the confirmed run. Leave enough time for a commit between
checks, for example 15 minutes.

Choose a **new directory** for the first session. Preview the exact selection
and schedule without invoking Git or writing files.

```sh
proxy-workbench export-events --data ./data --archive ./private-ports --watch-local --local-repo --local-port 8901 --interval 900 --local-until "$until_time"
```

Check `entries`, `until` and `interval` in `local_repo_preview`. Its
`template_sha256` covers the six files with placeholders for the two varying
times in `proxies.json`. To authorize local commits for this session, replace
`DIGEST` with that preview's `confirmation` and keep all other values unchanged.

```sh
proxy-workbench export-events --data ./data --archive ./private-ports --watch-local --local-repo --local-port 8901 --interval 900 --local-until "$until_time" --confirm-local DIGEST --confirm-commit
```

Each `local_committed` gives a commit ID and SHA-256 checksums. Inspect the
latest committed version with `git -C ./private-ports show HEAD:proxies.json`.
The first session creates `main` immediately. Each session adds a commit for each
fresh observation, even if the addresses have stayed the same.

- `all.txt`, `http.txt` and `socks5.txt` list the approved loopback URIs.
- `proxies.json` contains `schema` (1), the same `entries` as the preview,
  `checked_at` and `expires_at` in Unix seconds. Use the lists only when
  `checked_at <= now < expires_at`. Expiry is the earlier of the next check
  and the session deadline. Discard the lists immediately if the port
  stops. A heartbeat verifies only the local listener at the
  time of sampling. Check the group again before using it.
- `README.md` explains the files. `workflow.yml.example` is an inactive
  manual validation template for a separate, trusted private repository.
  It expects Python 3 and a pre-staged copy under `~/private-ports` on a
  dedicated self-hosted runner labelled `private-ports`. Its fixed Python
  step checks the session's port list, metadata and freshness offline. It
  does not authenticate the copy or contact the ports. The watcher installs
  no workflow, adds no remote, uses no credentials and never pushes.

Keep the checkout private and unchanged while the watcher runs. Stop with
Ctrl+C or stop a selected port. There is no separate approval file here.
A stale or changed listener, modified checkout or Git metadata, or failed
commit stops the run with exit code 2. Normal expiry prints `local_expired`.
Existing history remains.

#### Continue the same history

After expiry, Ctrl+C between checks or a reboot, start the interface with
archive support again if needed. Start **every** selected port and review its
group settings. Set a new future `until_time` and repeat the preview above
with the same data directory, checkout and ports in the same order. You
can change the interval. Check `previous_commit` against your last
`local_committed` ID, then review the entries and new schedule. Run the
confirmation command with the **new** digest and `--confirm-commit`.
The next commit extends that exact tip on `main` and updates the offline
validation example for the new schedule. No missed checks are backfilled.

A private `export-local-repo-*.json` receipt under `--data` records the
last tip and a fingerprint of all six files and the entire Git directory,
including objects, configuration, refs and index. The preview binds the
receipt (`repository_sha256`) and current listener identities to this
approval. A restarted listener or a newer tip requires another preview.
Only one confirmed watcher can hold the checkout's lock at a time.

Keep both folders under your exclusive control between sessions. Even
Git commands that refresh the index can invalidate the receipt. Use
`git --no-optional-locks -C ./private-ports status` for inspection.
The command refuses an existing checkout without a matching receipt,
including older installations, manual edits, added hooks, symbolic links
and interrupted writes that left partial state. It never resets or adopts
such a checkout. Preserve the files and last reported ID, then start with
a new directory if the state no longer matches or the port list changes.
If Git fails during an update, `main` may already have advanced before
the receipt was saved. Use the last `local_committed` ID to inspect the
last confirmed snapshot.

### Transfer one private snapshot offline

Use `--local-bundle` when you need one portable Git snapshot of your own
running group ports. It creates a new directory containing only
`group-ports.bundle`. It reads no existing repository or publication.
No remote, webhook or network transport is involved. Keep the bundle
private. It is unencrypted and reveals the selected loopback port numbers
and observation times.

Start the interface with archive support, start each selected port and
set `until_time` as in [Periodic private snapshots](#periodic-private-snapshots-of-running-ports).
Choose a new directory on a trusted local disk, outside the data folder and
all Git checkouts. Use the same storage and account precautions as above.
The exclusive deadline must be in the future and at most 24 hours away.

1. Preview without writing files or running Git. Repeat `--local-port`
   to include more ports in the specified order.

   ```sh
   proxy-workbench export-events --data ./data --archive ./handoff --once --local-bundle --local-port 8901 --local-until "$until_time"
   ```

2. Check `entries` and `expires_at` in `local_bundle_preview`.
   The six `template_sha256` hashes cover the same files as the private
   repository above. Only `checked_at` in `proxies.json` is filled in at
   confirmation. Replace `DIGEST` with the full `confirmation` value, keep
   the same deadline and run with Git installed.

   ```sh
   proxy-workbench export-events --data ./data --archive ./handoff --once --local-bundle --local-port 8901 --local-until "$until_time" --confirm-local DIGEST --confirm-commit
   ```

3. Save `bundle_sha256` and `commit` from `local_bundled` separately. After
   copying the file manually, compare its SHA-256 with that trusted value
   before opening it. In a private directory, use a new empty repository
   to verify and inspect the snapshot. Substitute the reported commit ID
   for `COMMIT`. The unbundle command prints that ID and `refs/heads/main`
   and imports the objects without setting up a branch or remote.

   ```sh
   git init --bare --template= review.git
   git -C review.git bundle verify ../handoff/group-ports.bundle
   git -C review.git bundle unbundle ../handoff/group-ports.bundle
   git -C review.git show COMMIT:proxies.json
   git -C review.git show COMMIT:README.md
   ```

Workbench builds a single root commit with a fixed author, unpacks it
into an empty temporary repository and verifies the branch, integrity and
full object list before writing the bundle. It rechecks listener identities
and the deadline before the directory appears. A stopped or restarted
port, expired approval, changed selection, existing directory or failed
verification returns exit code 2. Review a new preview after changes.

The bundle is a one-time record. It cannot update a previous bundle.
It contains no upstream addresses, group names, credentials or older
commits. A loopback URI points to the machine using it. Transferring
the file does not transfer a listener or its settings. Check the local
group again before use and discard the lists at expiry or when a port stops.

## Enable webhook delivery explicitly

Configure a receiver such as n8n Webhook to accept POST and reply promptly with a 2xx status. Use your secret manager to set `PROXY_WORKBENCH_EXPORT_WEBHOOK` in the sender’s environment. Keep the URL out of command arguments and shell history.

Review the preview first. Both commands below **send the current eligible publication immediately** if it has no successful receipt. Omit `--once` for ongoing delivery. Changing the destination does not reset receipts.

For local HTTP, use `http://127.0.0.1:PORT/path`. The port is mandatory. This is the only form accepted with `--send` alone.

```sh
python -m proxy_workbench.export_events --data ./data --send --once
```

For HTTPS, use `https://host[:port]/path` and add `--allow-remote` (available in the source checkout after 4.6.0). The default HTTPS port is 443. Using `--allow-remote` without `--send` or with `--run-command` fails with exit code 2.

```sh
proxy-workbench export-events --data ./data --send --allow-remote --once
```

The sender connects directly, ignores proxy environment variables and never follows redirects. The receiver sees your outgoing IP address. Your resolver sees the hostname. **Choose a trusted hostname** because it may resolve to an internal address, including a receiver on your own network. HTTPS checks the certificate chain against the default trust store and verifies the configured hostname or IP address.

- Use an ASCII hostname of up to 253 characters. Each label takes 1–63 letters, digits or hyphens. Labels cannot start or end with a hyphen. Omit the trailing dot. HTTPS also accepts four decimal IPv4 octets without leading zeros. IPv6 literals and abbreviated, octal or hexadecimal IP addresses are rejected.
- Use at most 2048 characters for the whole URL. Explicit ports must be 1–65535 without leading zeros. Use one or more nonempty path segments and an optional final slash. Segments and optional `?name=value&name=value` fields accept ASCII letters, digits, dot, underscore, tilde and hyphen. Credentials in the authority, dot segments (`.` or `..`), URL escapes, whitespace and fragments are rejected.

HTTPS sends only four counts from the publication. They do not measure availability now.

```json
{"scope_candidates":100,"checked":100,"passed":12,"exported":10}
```

Local HTTP, the preview and the confirmed summary also include `published_at` in Unix seconds. Neither delivery mode sends proxy addresses, logins or file paths in the body. Use the body’s `exported` count in an n8n condition, for example to flag a published list with fewer than five members. A filter or export cap can change that number. Keep the receiver's request logs private. The path or query can contain a secret. The sender stores neither the URL nor response content.

## Run a local command on each export

With `--on-export ID` the watcher starts one program of yours after each new finished export (available in the source checkout after 4.6.0). Nothing runs until you use this option, and a failed program never changes the export.

**The program runs with your rights and can do everything you can do.** Add only programs you trust. The web page, the API and imported settings cannot add or change a command.

1. Create `export-commands.json` in your data folder. `notify` is a name you choose. `argv` holds the program and its arguments. `timeout_s` is optional, from 1 to 300 seconds, normally 10.

```json
{
  "commands": {
    "notify": {
      "argv": ["/usr/bin/python3", "/home/user/hooks/on_export.py"],
      "timeout_s": 10
    }
  }
}
```

On macOS and Linux run `chmod 600 ./data/export-commands.json`. On Windows keep the data folder inside your user folder.

2. Start the watcher. It keeps running and starts with the current export. Add `--once` to handle only the current export and exit.

```sh
proxy-workbench export-events --data ./data --on-export notify
```

The program receives the same summary as the local webhook, as JSON on its standard input:

```json
{"published_at": 1767000000.0, "scope_candidates": 100, "checked": 100, "passed": 12, "exported": 10}
```

### Which programs are accepted

- Write the full path. No shell is involved: every item of `argv` reaches the program exactly as written, so `$HOME`, `*` and `|` have no special meaning. Nothing from an export is added to the arguments.
- `.bat` and `.cmd` files are refused. Windows needs an `.exe` file and 64-bit Python.
- Nobody else on the computer may be able to replace the program. The file, its folders and any links to it must belong to you or to the system and must not be writable by other accounts. Otherwise the watcher stops with `command_not_private`. On macOS and Linux `chmod go-w` on your own file and folder usually helps. macOS can also share a folder through an access list, which `ls -le` shows and `chmod -N` removes. On Windows use a program in `Program Files` or in your user folder. If others can edit the list itself, the answer is `config_not_private`.
- If the program is a script, the program in its first line (`#!`) is checked in the same way and needs a full path. What `/usr/bin/env` finds through `PATH` is not checked.
- A script named in the arguments, such as `on_export.py` above, is not checked. Keep it in a folder that only you can change.

### What the program can see

It gets only the variables `PATH`, `HOME`, `LANG`, `LC_ALL`, `SYSTEMROOT`, `TEMP` and `TMP`. The webhook address, your other variables, proxy addresses, logins and file paths are not passed on. It starts in the folder where you started the watcher. Everything it prints is discarded.

### When it runs

- **At most once for each export.** The watcher records the export before it starts the program. If the watcher is killed or the computer loses power at that moment, the program is not started again for this export, even if it did not finish. An export can be missed, but it is never handled twice.
- A program that fails or runs out of time is not repeated. The watcher goes on to the next export.
- After a restart the watcher catches up with the missed exports that are still kept, normally the last three. An export that has waited for more than an hour behind other runs is skipped and shown as `superseded`.
- One watcher with `--on-export` can work with a data folder. A second one exits with code 2.
- The record counts exports, not commands. An export already handled with one ID is not handled again with another. A command that is also listed under `schedules` in the same file is started by the schedule separately.

The record is `export-commands.sqlite3` in the data folder. For each export it keeps a checksum of its name, the time, the exit code and the result: `started`, `ok`, `nonzero`, `timeout`, `failed` (could not start) or `interrupted`. A row that stays at `started` means that the result is unknown. Rows are never deleted. If you delete the file, the current export is handled again.

### How it ends

The program is ended together with everything it started when its time runs out and when you stop the watcher with Ctrl+C. Anything it leaves behind after finishing is ended too. On macOS and Linux a service manager (`SIGTERM`) and a closed terminal (`SIGHUP`) end it in the same way.

On macOS and Linux two cases are out of reach: a process that has moved to a session of its own, as background services do, and a watcher killed with `kill -9`, which leaves the running program behind. On Windows the program always ends with the watcher.

Exit codes: 0 for success, 1 with `--once` when the program failed or ran out of time, 2 for wrong settings or a second watcher, 130 after Ctrl+C, 143 after `SIGTERM` and 129 after `SIGHUP`. If the settings become wrong while the watcher runs, it exits with code 2 without recording the export. That export is handled after you correct them, as long as it is still kept.

## Delivery rules

- The command follows `exports/current.json` and verifies the matching generation’s status, file sizes and checksums. It ignores loose files, diagnostic pointers and selections. Completed sweeps, including empty results, and runs that reached their goal qualify. Stopped or budget-limited runs are skipped. Invalid local state fails closed.
- A continuous `--send` watcher delivers retained publications in commit order, including ones that arrived between polls or while the receiver was unavailable. Equal publication timestamps are allowed. The first opt-in starts with the active publication. Preview and `--send --once` always inspect only the active publication.
- One sender can hold `export-events.lock` per data directory. Before the first request of a delivery cycle, the sender commits the event ID (a hash of the generation name), publication time and attempt start in `export-events.sqlite3`. A null HTTP status means the first result is still unknown. Each completed attempt records its number, time and HTTP status (0 for a transport failure). Successful receipts include the delivery time and apply across restarts and changes of destination. A success receipt is never overwritten.
- The journal keeps the **last confirmed summary** with the publication time and counts of the newest delivery that got a 2xx. A failed or superseded later publication never replaces it, and it survives restarts.
- One delivery cycle makes up to three attempts with one- and two-second delays after a transport failure or 5xx. Local HTTP uses a five-second socket timeout. Each HTTPS attempt has five seconds in total for DNS, connection, TLS, sending and receiving the reply. The sender reads at most 64 KiB for the status and headers combined, including interim replies, and discards the body. TLS errors, timeouts and oversized headers count as transport failures (`status: 0`). A redirect, 429 or another non-retryable response ends the cycle immediately. A new publication does not reset the attempt limit for a retained predecessor.
- After a failed cycle the journal stores a receiver backoff: 60 seconds, doubling to one hour. A 429 with `Retry-After` in seconds waits at least that long, at most one day. The watcher keeps running and resumes on its own when the delay ends. After a restart it honors the stored delay. A new publication during an outage waits for the same delay, so frequent publications cannot cause a burst of requests. A success clears the backoff.
- `--send --once` is an explicit manual attempt. It ignores the stored delay but still records the result. For scheduled or supervised use run the watcher instead of repeated `--once`.
- The receiver can accept a request before the sender records success. Every attempt for a generation, including after a restart, uses the same `Idempotency-Key` header. For a database receiver, store that key under a unique constraint and apply the change in the same transaction. On a duplicate, return success without applying the change again. Different generations can have identical timestamps and counts. Exactly-once delivery depends on the receiver.

## What the watcher can recover

The exporter commits `recent_publications` in the same atomic replacement of
`current.json` that activates a generation. Each entry contains a generation
name and a SHA-256 digest of the event fields, eligibility fields and file
manifest. A failed switch, staging directory or diagnostic publication cannot
add an entry. Keep the export directory writable only by trusted publishers.
The digests check consistency and do not authenticate a local writer.

The window follows file retention, normally three publications including
the current one, with a hard limit of 64. Republishing a generation in the
window starts a new window. Older pointers without this field support only
the active publication. The watcher checks the pointer and the generation
again before retrying. It skips missing or damaged historical files and
cancels pending deliveries when the pointer is withdrawn. It never searches
directories to infer what was published.

While running, the watcher keeps an undelivered predecessor for up to one
hour from observation. It continues retrying the active publication under
the receiver backoff. On restart it resumes from the most recent attempted
generation in the window if the attempt was within the last hour. This
includes a first request interrupted before its receipt was committed.
The watcher retries that generation before its retained successors. Without
a recent attempt it starts with the active publication. Older, pruned or
withdrawn releases can be missed. The outcome log uses `superseded` for a
pending release that is dropped.

## Scheduled delivery test

Run `python -m unittest tests.proxies.jobs.test_scheduled_delivery` from the checkout.
The [test](../../tests/proxies/jobs/test_scheduled_delivery.py) creates an hourly schedule
through `schedule add` in a temporary data directory and runs one continuous
`--send` watcher. A controlled clock drives the normal calendar and job
worker for seven simulated days. Checks use synthetic HTTP responses.
Only the temporary loopback webhook receives requests.

The test compares 168 completed schedule records with their jobs, reads
each active generation and checks that all 168 summaries arrive in order.
Once a day the receiver returns HTTP 503 three times. The test checks the
failure and subsequent HTTP 204 in `--status --limit 500` and verifies that
the sender waited for its retry deadline. A separate case commits two
changes between three-second polls and verifies that the intermediate
empty publication reaches the receiver. These tests cover the local
delivery path with accelerated time. Host uptime and an external workflow
service are outside their scope.

## Delivery status and outcome log

```sh
python -m proxy_workbench.export_events --data ./data --status [--limit 20]
```

This prints one JSON line and changes nothing. It opens the journal read-only, takes no lock and needs no webhook setting. `confirmed` holds the last confirmed summary with its `event_id` (the `Idempotency-Key`), delivery time and HTTP status. `backoff` shows consecutive failed cycles, the next allowed attempt time and the last HTTP status, or `null`. `outcomes` lists the newest results, oldest first: time, `event_id`, result (`delivered`, `retry`, `delivery_failed`, `rate_limited`, `superseded`), HTTP status, attempt and planned retry time. `--limit` takes 0–500, default 20. The journal keeps only the newest 500 outcomes. It never stores the webhook URL, query, headers or response content.

## Inspect the local queue

```sh
proxy-workbench export-events --data ./data --diagnose
```

This one-shot command reads the journal and the committed publication window.
It never looks up the webhook, sends a request, creates a receipt or migrates
a journal. The JSON includes `result`, `journal`, the same `confirmed` summary
as `--status`, and a `queue` object. The queue is a projection of restarting
the watcher now. A running watcher can still have pending work in memory.

- `retained` counts committed publications in the current window.
- `newer` counts publications after the last confirmation in commit order,
  even if timestamps match. It is null if the confirmation cannot be located.
- `pending` counts verified, eligible, unconfirmed publications the restarted
  watcher would attempt. An expired restart point can leave older entries out.
- `window_gap` is true if the last confirmation is outside the nonempty
  window. It is null without a confirmation or a window. A gap alone does
  not prove a missed delivery.
- `gap_recorded` is true if the retained outcome log contains a `superseded`
  entry. Older entries may already have expired from the log.
- `retry_at` is the Unix time when the receiver backoff ends, or null if
  there is no active delay.

A corrupt or unsupported journal returns exit code 2 with no queue estimate.
Use `--status --limit 20` to inspect individual outcomes separately.

## Journal compatibility and damage

- A journal from an older sender (one `delivery` table) is upgraded in place in a single transaction on the next `--send`. Existing receipts keep preventing duplicates. Its newest success becomes the confirmed summary without counts, because older senders did not store them. `--status` reports such an unconverted file as `"journal":"legacy"`.
- A file that is not a valid SQLite database, fails `PRAGMA quick_check` or has unexpected tables is reported as `journal_corrupt`. A journal from a newer version is `journal_unsupported`. Both exit with code 2 before any request and leave the file untouched. To recover, stop the sender and move the file aside. The next sender starts with an empty journal and sends the current publication once more with the same `Idempotency-Key`.
- A damaged stored summary shows as `"summary":null,"summary_damaged":true`. A damaged backoff row is ignored. A retry time more than one day ahead, for example after the clock moved backwards, is capped at one day.

Exit codes are 0 for a successful inspection, status or delivery, 1 for a failed `--once` delivery, 2 for invalid configuration or a damaged, unsupported or otherwise invalid local state, and 130 for interruption. A failed delivery in watch mode does not exit.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
