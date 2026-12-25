# Transfer personal SOCKS5 and MTProto settings for Telegram

Save a private HTML page with a setup link and QR code for each address
you own. On another device, [import your own page in Desktop](#import-your-own-page-in-desktop).
For SOCKS5, choose a Fresh JSON download for addresses without
credentials or the [encrypted personal file](../program/storage.md) for addresses with
a username and password. To [import your own SOCKS5 links](#import-your-own-socks5-links),
match them against one of those sources. For [MTProto](#export-your-own-mtproto-addresses),
use a private JSON file or [your own Telegram links](#import-your-own-mtproto-links).
[Combine both protocols on one page](#combine-checked-socks5-and-mtproto)
using recent checks. To reuse your previous selection,
[refresh a saved page](#refresh-a-saved-page) from current files.
The default export is offline. A separate [initial MTProto
check](#check-your-own-mtproto-servers) contacts only selected servers
after explicit confirmation. Neither mode opens Telegram or changes settings.

## Desktop

Use **Sources → Telegram from files** for SOCKS5 without passwords, MTProto
or both. Use **Sources → My proxies → Telegram QR** for accounts with
passwords. To reuse an existing selection, choose
[Sources → Refresh Telegram HTML](#refresh-your-page-in-desktop).
All three workflows run offline and leave the gateway unchanged.

### Telegram from files

1. Prepare one or both sources. Enter full local paths on the Workbench
   computer. Leave the other protocol's fields empty if using only one.
   - **SOCKS5** accepts a [Fresh JSON download](#prepare-and-export) of
     1–32 distinct SOCKS5 addresses with measured latencies. Use only your
     own password-free servers. Optionally enter a [private SOCKS5 links
     file](#import-your-own-socks5-links) to restrict the list to exact
     server and port matches. Links with credentials never qualify here.
   - **MTProto** requires your original [JSON](#export-your-own-mtproto-addresses)
     or [link file](#import-your-own-mtproto-links) and its private
     [`--save-checks` report](#combine-checked-socks5-and-mtproto).
     For links, select **My source contains links instead of JSON**.
     Use the same files in the same locations. Keep link files, MTProto
     sources and reports private (mode `0600` or `0400` on POSIX).
2. Approve reading the files and click **Preview checked addresses**.
   Match row numbers to the original Fresh JSON and MTProto source,
   starting at 1. The optional SOCKS5 filter does not change the numbering.
   The preview omits addresses, links and secrets. Future or expired
   measurements and missing MTProto replies are excluded. Both protocols
   have a 15-minute limit. Fresh results can expire earlier. A malformed
   file cancels the preview.
3. Select 1–32 eligible rows across either or both protocols within two
   minutes. **All** is available when the entire selection fits. Each
   protocol lists the lowest latency first. A double MTProto check uses
   the slower reply for sorting and the first reply for expiry.
4. Confirm ownership and approve including the addresses and any **plaintext
   MTProto secrets** in links and QR codes. Click **Download Telegram HTML**.
   Save `telegram-socks5.html`, `telegram-mtproto.html` or
   `telegram-mixed.html` to a private local folder outside cloud sync.
   [Choose a saved address](#choose-a-saved-address) and delete the page
   after use. A successful check cannot verify Telegram login or calls.

Changing the selection clears both approvals. A new preview replaces the
old one. Workbench reopens the input files before and after creating the
page. A changed input or expired selection cancels the download. Preview
again after updating the files. No unlocked vault is required.

### SOCKS5 from the encrypted file

With your encrypted file unlocked, you can download your SOCKS5 page
without closing Workbench or using the command line. To add MTProto,
you also need [checks saved by the CLI](#combine-checked-socks5-and-mtproto).

1. In **Sources → My proxies**, select up to 1,000 of your personal accounts
   and click **Telegram QR**. Only password-protected SOCKS5 accounts in the
   unlocked file qualify. Session, system and provider-managed entries
   are excluded. The latest check must have passed less than 15 minutes ago
   with the exact [saved website profile](#export-from-the-encrypted-file)
   in that file. Existing local blocks, expiry, quarantine and traffic
   limits apply. Preview and download make no external requests.
2. Review the list sorted by the latest measured latency. Each entry shows
   its row number in the current table and when that check expires. Select
   1–32 entries, one per server and port. A website check cannot establish
   whether the Telegram app or calls will work.
3. Confirm ownership and separately approve including **plaintext usernames
   and passwords**. Changing the choices clears both approvals.
   Click **Download Telegram HTML**. The browser saves
   `telegram-socks5.html` using its normal download location and permissions.
   Choose a private folder outside cloud sync before downloading.
4. [Open the saved page](#choose-a-saved-address) on a trusted device.
   Delete it after use. The links and QR codes have no automatic expiry.

The preview is single-use and lasts at most two minutes. Another preview
or locking the file invalidates it. Workbench checks the selected accounts
again before releasing the page. If a check expires, an account changes,
a local rule blocks it or a link is too long, the whole download is
cancelled. Click **Telegram QR** again to review the current selection.

### Add MTProto to the Desktop page

1. Follow [step 1 for the encrypted file](#socks5-from-the-encrypted-file),
   then click **Add MTProto** before choosing the
   final rows. Enter two **full local paths** on the Workbench computer.
   Use the original MTProto JSON file and the checks JSON written by
   `--save-checks`. If the original was a list of links, select **My source
   contains links instead of JSON**. Keep both files
   [private](#export-your-own-mtproto-addresses). Moving or replacing the
   original breaks the link to the checks, even with identical contents.
2. Confirm that you own those servers and allow Workbench to read the two
   files. Click **Preview both protocols**. This starts a new selection.
   Desktop verifies the saved checks offline. An ordinary terminal report
   cannot replace the checks file. Only successful replies from the last
   15 minutes qualify. For a double check, the first reply determines
   expiry and the slower reply determines the displayed latency.
3. Select at least one row per protocol, up to 32 total. Match SOCKS5 rows
   to the table and MTProto rows to the original JSON array or link file,
   starting at 1. MTProto addresses and secrets stay out of the preview.
   Results are sorted by latency separately for each protocol.
4. Confirm ownership and approve **plaintext usernames, passwords and
   MTProto secrets**. **Download Telegram HTML** saves
   `telegram-mixed.html` with a separate setup link and QR code per row.
   Keep it private. If either file changes or a selected check expires
   during export, start again with current checks.

Desktop makes no new probes and does not launch Telegram. A recorded
reply cannot establish Telegram identity, login or call support.

### Refresh your page in Desktop

1. Open **Sources → Refresh Telegram HTML**. Enter the full local path to
   your own original Workbench `.html` file (up to 64 KiB, 1–32 entries).
   Keep the page in a private folder. On POSIX, restrict the file to
   `0600` or `0400` even if your browser saved it with broader permissions.
   On Windows, restrict access to your account. Use regular files without
   symbolic or hard links.
2. Provide the current data for every protocol on the page. Leave other
   fields empty. Workbench never adds an address from these sources.
   - For password-free SOCKS5 use your [Fresh JSON](#prepare-and-export).
     An empty array (`[]`) excludes all of those rows.
   - For SOCKS5 with passwords, first unlock your [encrypted file](#socks5-from-the-encrypted-file)
     in Sources, then select **Use my unlocked encrypted file**. Only
     matching personal accounts qualify. The saved website profile,
     traffic limits, local blocks and other eligibility rules still apply.
   - For MTProto supply your original JSON or link file and matching
     [saved checks](#combine-checked-socks5-and-mtproto). Select the links
     option for a link file.
3. Approve reading your files and click **Review changes**. Workbench
   [verifies the entire page as text](#import-your-own-page-in-desktop).
   It ignores the old measurements. Compare the page and current source
   row numbers, both starting at 1. A dash means no corresponding row.
   The preview omits paths, addresses, links and secrets. Changed logins,
   passwords or secrets, missing matches, failed, future and expired
   checks are excluded. [The same review rules apply in the CLI](#refresh-a-saved-page).
4. Confirm ownership and approve plaintext export of **all included rows
   together** within two minutes. If none qualify, there is no download.
   Click **Download Telegram HTML** and save `telegram-updated.html` as a
   separate private file. The browser controls download permissions.
   Workbench leaves the original intact. Old links still work until you
   revoke them on your servers.

Editing an input, closing the panel or starting another Telegram preview
discards the review. Before releasing the copy, Workbench reads the
sources again and checks freshness. Any change to the reviewed set
cancels the download. Review again with current checks.

### Import your own page in Desktop

1. In **Sources → Import Telegram HTML**, choose the original local
   `.html` file saved by Workbench. Use only your own private copy. It
   can contain 1–32 SOCKS5 or MTProto entries, including both together,
   up to 64 KiB. Select the file directly, without opening it in a browser.
2. Review the protocol, server and port for every entry you want. Workbench
   reads the file as text and rebuilds the page using its own templates.
   It checks that the labels match the links and that the embedded QR
   generator uses those same links. A different template, modified script
   or extra content rejects the whole file. This checks consistency only.
   Anyone could create a matching page. Verify the source independently.
3. Select individual entries and confirm ownership. For **SOCKS5**, choose
   **This session only** or unlock the **Encrypted file** before starting.
   Approve importing the addresses and any credentials. Existing accounts
   with the same address and username in that storage are skipped. Find
   new entries under **My proxies** and check them separately.
4. For **MTProto**, separately approve downloading the selected entries to
   `telegram-mtproto.json`. **This file contains plaintext secrets.** The
   browser uses its normal download permissions. Use a private folder
   outside cloud sync and restrict the file to its owner (mode `0600` on
   POSIX). Use the file with [`--mtproto`](#export-your-own-mtproto-addresses).
   MTProto servers stay outside the personal proxy gateway.
5. Click **Import selected entries**. Changing the selection or destination
   clears the approvals. Reopen the file after two minutes, another Telegram
   preview or a change to any row. If a download is cancelled, select just
   the MTProto rows again. Delete plaintext copies when finished.

The local Desktop process receives the page for verification. It runs no
imported code, contacts no external servers and never opens Telegram.
No credentials appear in the preview. Old measurements are discarded
even if the page says they are still valid.

## Prepare and export

For addresses without credentials, use Fresh JSON.

1. In Workbench **Results → Fresh**, filter to your recently checked SOCKS5
   endpoints. Include only servers you know require no credentials. Download
   JSON with the optional exit-region fields off.
2. Choose a new `.html` file in a private local folder. Review the input
   before using `--confirm`. This confirms you own every address, need no
   credentials and agree to put all these addresses in the file.

For exactly one result, use the default mode.

```sh
python -m proxy_workbench telegram-profile --file fresh.json --output phone.html --confirm
```

For 1–32 distinct addresses in one download, add `--batch`.

```sh
python -m proxy_workbench telegram-profile --file fresh.json --output devices.html --batch --confirm
```

Batch mode requires a recorded latency for each address. The page lists
the lowest measured latency first and keeps the file order for ties.
The single-result mode still accepts `null` latency.

## Export from the encrypted file

For [Desktop](#desktop), follow step 1 only. Steps 2–3 use the command line.

**The HTML, setup links and QR codes contain plaintext credentials.**
Use a private local folder outside the Workbench data directory. Avoid
shared folders, cloud sync, online scanners, screenshots and browser
extensions that read local files. Delete the page when finished. If a
copy escaped your control, rotate the password on the proxy server.

1. In **Sources → Encrypted file**, use only your own SOCKS5 accounts.
   Save a private check profile in that file with URL
   `https://telegram.org/`, expected status `200` and required text
   `Telegram`. Run the check for those accounts. This separate check
   contacts the website through the proxy. Its success only confirms the
   website response. It does not test the Telegram app or calls.
2. Note the rows in the encrypted file, lock it and close Workbench.
   Run the preview against the folder containing `personal.pwv`.
   Enter its passphrase at the hidden prompt. For automation,
   `--passphrase-stdin` reads one line from a pipe on either command.
   Never put passwords in arguments.

```sh
python -m proxy_workbench telegram-profile --data ./workbench
```

3. Review `rows` sorted by measured latency. Each has a one-based
   `file_row` in the full encrypted list, `checked_at` in Unix seconds,
   `latency_ms` and a selection `token`. The preview omits addresses and
   credentials. Replace the placeholders below with tokens for 1–32
   distinct addresses you recognize. Use `--confirm` to confirm ownership
   and `--confirm-credentials` to approve the plaintext export.

```sh
python -m proxy_workbench telegram-profile --data ./workbench \
  --select TOKEN1 TOKEN2 --output ./phone.html --confirm --confirm-credentials
```

Only authenticated SOCKS5 accounts with a successful **latest** check on
the current credential revision qualify. The saved profile must match
the URL and response requirements above. A name alone is insufficient.
An empty preview means no accounts qualified. Future or ambiguous checks,
checks aged 900 seconds or more, missing latency, expired, quarantined,
over-budget and locally blocked accounts are excluded. The exporter
compares hostnames with local rules without resolving them.

You can reuse a token while its check is fresh and the encrypted file
and local denylist rules remain unchanged. Each export still requires
the vault passphrase and both confirmations. If an account becomes
ineligible before publication, the entire export fails. Repeat the preview
after rechecking accounts or changing the data.

The page sorts by increasing latency and keeps selection order for ties.
The 213-byte limit applies to the whole encoded link, including
the credentials. A longer link cancels the export (`qr_too_long`).

## Import your own SOCKS5 links

Use `--socks-links` to match a local text file against your saved checks,
then export selected matches as a private page. This is an offline import
for the current command. It saves no accounts, performs no DNS lookups,
opens no links and makes no network connections. It cannot establish
Telegram connectivity. Use only links for servers you own.

**Links, QR codes and HTML may contain plaintext passwords.** Keep them
in a private local folder outside the Workbench data directory. Keep
links out of command arguments and shell history. On POSIX, own the
input and output folders and deny group and other write access. Set the
link file to `0600` or `0400`. On Windows use a private access control list.
Use one regular file without symbolic links or hard links.

Save 1–32 ASCII lines in `./private/socks.txt`, up to 64 KiB. These
examples use documentation addresses and dummy credentials.

```text
tg://socks?server=192.0.2.1&port=1080
https://t.me/socks?server=2001%3Adb8%3A%3A1&port=8090&user=phone&pass=demo%2Bonly
```

Use either exact prefix. Supply `server` and `port` once each, in any
order. Include both `user` and `pass` for authenticated accounts. Use
canonical IPv4, unbracketed compressed IPv6 or a fully qualified
lowercase ASCII hostname. Ports run from 1 through 65535 without leading
zeros. Use UTF-8 percent encoding in values. Encode a space as `%20` and
a plus as `%2B`. Only letters, digits and `._~-:` may appear unescaped
in values. Credentials must be nonempty and free of control characters.
Usernames cannot contain a colon. Each re-encoded link must fit 213 bytes.
A duplicate server and port, blank line, fragment, extra parameter or
malformed link rejects the whole file.

For links **without credentials**, use a trusted [Fresh JSON download](#prepare-and-export)
with 1–32 distinct results, each with a recorded latency. Confirm you
own the selected addresses and they need no credentials.

```sh
python -m proxy_workbench telegram-profile --socks-links ./private/socks.txt --file fresh.json
python -m proxy_workbench telegram-profile --socks-links ./private/socks.txt --file fresh.json \
  --select TOKEN --output ./private/phone.html --confirm
```

For links **with credentials**, use the [encrypted file workflow](#export-from-the-encrypted-file).
Close Workbench first. Both commands require the vault passphrase. Only
eligible accounts with a matching server, port, username and password
qualify. `--confirm-credentials` approves the plaintext export.

```sh
python -m proxy_workbench telegram-profile --socks-links ./private/socks.txt --data ./workbench
python -m proxy_workbench telegram-profile --socks-links ./private/socks.txt --data ./workbench \
  --select TOKEN --output ./private/account.html --confirm --confirm-credentials
```

In each preview, `file_row` is the line number in the **link file**,
starting at 1. Review `checked_at` and `latency_ms`. Replace `TOKEN` with
one or more distinct preview tokens, separated by spaces. The page lists
matches by increasing latency. `unmatched` counts lines without eligible
evidence in the chosen source. For a mixed file, run each workflow
separately. Fresh JSON never authorizes a credentialed link.

After editing a file, changing local rules or updating checks, repeat
the preview. A stale check or changed selection can cancel the export.
The command rechecks the inputs before saving. Both commands report
`telegram_tested` as false. Saved links never expire automatically.

## Export your own MTProto addresses

**The source file, exported HTML, setup links and QR codes contain plaintext
secrets.** Keep both files in a private local folder outside shared and
synced directories. Use a trusted editor and scanner on your own devices.
Delete copies when done. If a secret leaks, rotate it on your server.

1. Save your own servers in `./private/mtproto.json`. On POSIX, use
   `umask 077` before creating the folder and file. You must own both
   folders containing the input and output, with no group or other write
   access. Set the input file to mode `0600` or `0400`. On Windows, use
   a folder with a private access control list. This example uses a
   documentation address and a dummy secret.

```json
[
  {"server": "192.0.2.10", "port": 443, "secret": "0123456789abcdef0123456789abcdef"}
]
```

2. Preview the file. Match each one-based `file_row` in `rows` to its
   position in the JSON array. Only the row number and selection `token`
   appear for each entry. There is no DNS lookup, handshake, app test or
   import into the Workbench gateway.

```sh
python -m proxy_workbench telegram-profile --mtproto ./private/mtproto.json
```

3. Replace `TOKEN` with the preview token for an address you recognize.
   To export several, list distinct tokens separated by spaces in the
   desired order. Use `--confirm` to confirm ownership and
   `--confirm-credentials` to approve disclosure of the secrets in the page.

```sh
python -m proxy_workbench telegram-profile --mtproto ./private/mtproto.json \
  --select TOKEN --output ./private/phone.html --confirm --confirm-credentials
```

Use one regular local UTF-8 JSON file up to 64 KiB with 1–32 entries.
Symbolic links and hard-linked files are refused. Each entry needs exactly
three fields. Use a canonical IPv4 address, unbracketed compressed IPv6
address or fully qualified lowercase ASCII hostname for `server`, an
integer from 1 through 65535 for `port`, and a plain 16-byte `secret`
written as 32 hexadecimal digits. Extended secrets are unsupported.
Duplicate keys, repeated server and port pairs, malformed entries and links
over the 213-byte QR limit invalidate the entire file.

Tokens bind the selection to the source path, file identity and contents.
After any edit or replacement, repeat the preview and review the new
selection. Workbench checks the source again before saving the page.
The `tg://proxy` links carry `server`, `port` and `secret`. Both commands
report `handshake_tested: false` and `telegram_tested: false`. The export
provides no evidence that the server works with your device.

## Import your own MTProto links

If you already have setup links for your own servers, save them in a
private local text file. Apply the [same file and folder permissions as
for JSON](#export-your-own-mtproto-addresses). **The links contain
plaintext secrets.** Keep them out of shell arguments and history.
Workbench reads the file offline. It never opens a link or downloads a list.

Put one link on each line. Both forms can appear together. These examples
use documentation addresses and dummy secrets.

```text
tg://proxy?server=192.0.2.10&port=443&secret=0123456789abcdef0123456789abcdef
https://t.me/proxy?server=2001%3Adb8%3A%3A1&port=9443&secret=abcdef0123456789abcdef0123456789
```

Preview the file. Match each `file_row` to its line number, starting at 1.
Replace `TOKEN` in the second command with the token for the server you
own. The two confirmations approve ownership and plaintext export.

```sh
python -m proxy_workbench telegram-profile --mtproto-links ./private/links.txt
python -m proxy_workbench telegram-profile --mtproto-links ./private/links.txt \
  --select TOKEN --output ./private/phone.html --confirm --confirm-credentials
```

For an [initial check](#check-your-own-mtproto-servers), use
`--mtproto-links ./private/links.txt` in place of `--mtproto ./private/mtproto.json`
in the check command. Review the file again after any change. Even an edit
to an unselected line invalidates the tokens.

Use 1–32 ASCII lines, up to 64 KiB, with the exact link prefixes shown
above. Include `server`, `port` and `secret` once each in any order.
Values may use percent encoding. The server and port follow the JSON
rules above. Use decimal ports without leading zeros. A plain 16-byte
secret can be written as 32 hex digits or 22 canonical Base64URL
characters with optional `==` padding. Exports use lowercase hex in
`tg://proxy` links.

An unsupported link, extended secret, extra parameter, fragment, comment
or blank line rejects the whole file with `invalid_mtproto_link`. For
`duplicate_endpoint`, keep only one line for each server and port.

In an isolated Linux guest, the CLI read a private `tg://proxy` file and
contacted a separate test server over loopback. A matching first reply
allowed export with mode 0600. A mismatched reply left no file. This
exercise used no Telegram service or account.

## Check your own MTProto servers

This optional command initiates the first MTProto exchange through a
server you control. It is separate from the offline export. Start by
[previewing your private file](#export-your-own-mtproto-addresses).
Use only the tokens of servers you own and are authorized to test.
Keep the file and the command output private.

```sh
proxy-workbench telegram-profile --mtproto ./private/mtproto.json \
  --select TOKEN1 TOKEN2 --check-mtproto --confirm --confirm-network
```

`--confirm-network` allows a direct DNS lookup for each hostname and
one TCP connection per selected server per pass. The resolver can see hostnames.
The proxy sees your IP and may forward the initial exchange to Telegram
data center 2. All address answers must be public. A changed file requires
a fresh preview. Up to two checks run at once. Each check has a five-second
deadline. A blocking OS resolver can take longer to finish. A 429 stops new
checks. A connection already in progress can finish.

Results identify rows by `file_row`. `tcp_connected` reports the TCP
connection separately. `response_received` means the first reply has the
expected structure and matches the random nonce in the request. The CLI
stops there. It neither establishes an authorization key nor signs in.
A matching response does **not** authenticate Telegram. A server could
fabricate it. `telegram_tested` remains false. `handshake_tested` denotes
the initial check only. Inspect each result for timeouts, incomplete
responses, refusals and unstarted rows. The timing includes DNS and
connection setup. Each run is independent.

To create one page from just the responding servers, include
`--output ./private/checked.html --confirm-credentials` in the same check.
Successful entries appear in increasing measured latency, with the input
row breaking ties. The links and QR codes contain the original plaintext
secrets. Exit 0 means all selected servers responded correctly. Exit 1
means at least one did not. Inspect `written` and `count` before using
a partial file. When none respond, nothing is written. Exit 2 reports an
input, approval, storage or other command error.

Only plain 16-byte secrets are supported. The check follows Telegram's
[transport specification](https://core.telegram.org/mtproto/mtproto-transports)
and the initial [`req_pq_multi` exchange](https://core.telegram.org/mtproto/auth_key).
The [loopback tests](../../tests/integrations/telegram/test_telegram225.py) also use the
[published response example](https://core.telegram.org/mtproto/samples-auth_key).
They do not establish that any external server is reachable.

### Check responders a second time before exporting

Add `--recheck-passed` to `--check-mtproto` to require two matching replies
in one run. Preview your [JSON](#export-your-own-mtproto-addresses) or
[link file](#import-your-own-mtproto-links) first. Replace the tokens with
those for the servers you own. Choose a new output path.

```sh
python -m proxy_workbench telegram-profile --mtproto-links ./private/links.txt \
  --select TOKEN1 TOKEN2 --check-mtproto --recheck-passed \
  --confirm --confirm-network --output ./private/twice.html --confirm-credentials
```

For JSON, substitute `--mtproto ./private/mtproto.json` for the link
file option. For a report alone omit both `--output ./private/twice.html`
and `--confirm-credentials`.

The second pass starts after the first finishes. It performs a fresh lookup
and connection only for first-pass successes, once per server. Failed checks
are never retried. A 429 stops queued work in either pass and prevents a
second pass if received in the first. In-flight checks can finish. An
edit or replacement anywhere in the private list cancels the export.
Both passes use the same selected file. Workbench keeps no history by
default. Use `--save-checks` to retain successful measurements for a
[combined page](#combine-checked-socks5-and-mtproto).

In the JSON report, `checked` and `rechecked` count the servers checked
in each pass. `passed` counts servers that answered correctly twice.
For a first-pass success, `first_check` holds that measurement and the
outer row describes the second attempt, including `not_started` when
cancelled. Otherwise the row reports the initial failure or skipped check.
Only double successes get `worst_latency_ms`, the higher of the two times.
They come first, sorted by that value then by `file_row`.

The private HTML includes only double successes in the same order, with
the source row, both timings in UTC, setup link and QR code. Exit 1 can
still leave a partial page. Check `written` before opening it. If no server
passes both checks, no page is created. The page contains plaintext secrets.

## Combine checked SOCKS5 and MTProto

Create a private page from a [Fresh JSON download](#prepare-and-export)
or [eligible encrypted accounts](#export-from-the-encrypted-file) and
a saved check of your own MTProto servers. The HTML, links and QR codes
expose MTProto secrets and any exported SOCKS5 passwords in plaintext.
Use a private folder and a new name for each output.

**Save measurements during an MTProto check.** Skip this step if you
already have a current checks file. When running the [network check](#check-your-own-mtproto-servers)
with tokens from your MTProto preview, add `--save-checks` and choose a
new private JSON file. This command contacts the selected servers.

```sh
python -m proxy_workbench telegram-profile --mtproto ./private/mtproto.json \
  --select TOKEN1 TOKEN2 --check-mtproto --confirm --confirm-network \
  --save-checks ./private/checks.json
```

Use `--save-checks` separately from `--output`. Only successful rows are
saved. With `--recheck-passed` both replies must match. Exit 1 can leave
a partial file. Check `written` and `count`. If none passed, there is no
file. The checks file contains row numbers, results, timings and an
integrity tag bound to the original private file. Keep it under the
[same access restrictions](#export-your-own-mtproto-addresses).
The usual terminal report alone cannot identify the server checked.

**Preview and export offline.** These commands perform no DNS lookups
or new connections. For an original link file, use `--mtproto-links`
with that file throughout. To use accounts with passwords, replace
`--file fresh.json` with `--data ./workbench` in both commands, close
Workbench first and enter the passphrase when prompted.

```sh
python -m proxy_workbench telegram-profile --file fresh.json \
  --mtproto ./private/mtproto.json --mtproto-checks ./private/checks.json
python -m proxy_workbench telegram-profile --file fresh.json \
  --mtproto ./private/mtproto.json --mtproto-checks ./private/checks.json \
  --select SOCKS_TOKEN MT_TOKEN --output ./private/both.html --confirm --confirm-credentials
```

Match `protocol` and the one-based `file_row` to each original source.
Use 2–32 distinct tokens from this combined preview, including at least
one of each type. Confirm ownership and plaintext disclosure. Fresh JSON
must meet the batch input requirements and contain no credentials.

The preview skips future and expired checks. SOCKS5 uses the limits of
its source. MTProto measurements expire 900 seconds after the first
matching reply. For two replies the preview shows the latest time and
the slower latency. The page sorts each protocol by ascending latency,
keeping selection order for ties. The protocols measure different
operations. Neither establishes that the Telegram client will work.

Changing the MTProto list invalidates the checks file. Any selected
measurement that expires or changes before publication cancels the
whole export. Preview again with current files. Delete private copies
when finished. Previously exported links remain usable after expiry.

## Refresh a saved page

For the graphical workflow, see [Refresh your page in Desktop](#refresh-your-page-in-desktop).
Use `--refresh-page` to replace old measurements on **your own** Workbench
HTML page. The command reads the original as text and verifies the template,
links and QR script [as for Desktop import](#import-your-own-page-in-desktop).
It ignores all previous timings. There is no network check, DNS lookup,
Telegram launch or change to your accounts.

1. Keep the original `.html` in a private folder, with the
   [same permissions as a secret file](#export-your-own-mtproto-addresses).
   Supply current evidence for every protocol on the page. Use `--file`
   with a [Fresh batch](#prepare-and-export) for SOCKS5 without passwords,
   or `--data` with the [encrypted file](#export-from-the-encrypted-file)
   for authenticated SOCKS5. An empty Fresh array (`[]`) removes all
   SOCKS5 rows during refresh. For MTProto supply `--mtproto` or
   `--mtproto-links` with its [saved checks](#combine-checked-socks5-and-mtproto).
   Combine the options for a mixed page. For example, preview a mixed page
   without SOCKS5 passwords using this command.

   ```sh
   python -m proxy_workbench telegram-profile --refresh-page ./private/old.html \
     --file fresh.json --mtproto ./private/mtproto.json --mtproto-checks ./private/checks.json
   ```

2. Review every `page_row` in the old page's order, starting at 1.
   Where present, `file_row` identifies the entry in the current source.
   New addresses never enter the page. Addresses, paths, credentials and
   links stay out of the report.

   | Status | What happens |
   | --- | --- |
   | `current` | Included with the latest supplied successful check. Review `latency_ms`, `checked_at` and `valid_until` (Unix seconds for times). |
   | `removed` | Excluded. No matching address, eligible account or successful check is available. Local blocks and limits apply. |
   | `changed` | Excluded. The SOCKS5 login or password or the MTProto secret differs. Use a new export to select replacement credentials. |
   | `stale` | Excluded. The supplied measurement expired or is dated in the future. |

3. Check `count`, `socks5` and `mtproto`. The single `token` approves
   **all current rows together**, including a page with only one protocol
   left. If none qualify, there is no token. Repeat the same inputs with
   `--select TOKEN`, a new output name and `--confirm` to confirm ownership
   and the reviewed selection. When `credentials_required` is true, add
   `--confirm-credentials` to allow plaintext passwords or MTProto secrets.

   ```sh
   python -m proxy_workbench telegram-profile --refresh-page ./private/old.html \
     --file fresh.json --mtproto ./private/mtproto.json --mtproto-checks ./private/checks.json \
     --select TOKEN --output ./private/updated.html --confirm --confirm-credentials
   ```

Each protocol is sorted by current latency, with original page order for
ties. The command rechecks the selection before publication. If the files
change or a measurement expires, preview again. The old page is untouched.
**Removing a row does not revoke a saved link.** Delete obsolete copies
and rotate exposed credentials on your servers.

## Choose a saved address

Open the file in a browser. Each entry shows its server and port.
SOCKS5 entries also show recorded latency, check time and measurement
expiry in UTC. Choose one entry and use
**Open in Telegram** or scan its QR code. Check the server and port in the
client before accepting. There is no automatic switching between addresses.
Treat the page and any printed copy as private.

The page embeds the same QR encoder used by Workbench. It needs no
external scripts, Node installation, QR service or internet access to
display the codes. Links also work with JavaScript disabled. Each SOCKS5 link follows
the [Telegram SOCKS5 syntax](https://core.telegram.org/api/links#socks5-proxy-links)
and supplies `server` and `port`. Encrypted-file exports also include
`user` and `pass`. Percent encoding provides no secrecy. The client
may receive credentials and connect to the proxy
when you activate the link. SOCKS5h is unsupported.

## Input and privacy

The Fresh JSON input must be a regular local UTF-8 file of up to 2 MiB in the
six-field Fresh JSON format. This example uses documentation addresses
and illustrative Unix timestamps.

```json
[
  {
    "proxy": "socks5://192.0.2.1:1080",
    "country": "DE",
    "checked_at": 1800000000,
    "valid_until": 1800000600,
    "latency_ms": 125,
    "min_target_reliability": 1
  },
  {
    "proxy": "socks5://[2001:db8::1]:8090",
    "country": null,
    "checked_at": 1800000005,
    "valid_until": 1800001200,
    "latency_ms": 42,
    "min_target_reliability": 1
  }
]
```

Use a trusted download. Every row must have positive recorded reliability
and a canonical SOCKS5 address with an IP literal or fully qualified ASCII
host name. Each encoded link must fit the built-in QR limit of 213 bytes.
Duplicate addresses or JSON keys, extra fields, credentials and ambiguous
hosts invalidate the whole export.

A measurement expires at the earlier of `valid_until` and 900 seconds after
`checked_at`. Workbench checks every row before rendering and again before
writing. A future or expired result (`stale_result`) or a detected change
to the source file during rendering (`source_changed`) cancels the entire
export. Download current results and try again.

A Fresh export omits credentials. It cannot prove a server belongs to
you or tell whether credentials were needed for the original check.
Measurements do not establish Telegram connectivity, call support or
continued availability. **Saved links and QR codes never expire on their
own.** Changes to the JSON file do not update a saved page. Recheck the
address before reusing an old page.

Only paths, flags and preview tokens belong on the command line. Workbench creates
a new file without overwriting an existing path. On POSIX the file uses
owner-only permissions. On Windows choose a folder with a private access
control list. The command prints a JSON status without addresses, links
or file paths. Batch, encrypted-file, SOCKS5 link and MTProto exports include the exported `count`.
Exit 0 means the preview succeeded or the requested file was saved.
Exit 2 returns a fixed error on stderr.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
