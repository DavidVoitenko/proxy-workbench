# Error messages in the interface and terminal

The interface uses the selected language for common API failures and for the scan worker’s execution log. Select another language to reread the log. This changes how the page presents the messages. It leaves the original worker output on disk and the standalone terminal unchanged.

## Recent errors in Desktop

After a failed local request, select **Recent errors** in the top bar.
Open a row to see a suggested action, the affected area, the time of the
last occurrence, an HTTP status when available and a known error code.
Import failures can include the row number. If the provider supplied a
retry time, wait for that time before requesting another update.

Close the dialog, change the interface language and reopen **Recent errors**
to reread the same entries. The reason and suggested action use the
current language, even for an error recorded while Desktop was loading
your language at startup. The time, technical code and count stay the same.
For an unknown code, Desktop uses the HTTP status to suggest a next step
when possible. Otherwise it shows general guidance in the selected language.

The Diagnostics panel uses the same translated failure catalog for common
causes of zero results, stage losses and health failures.

The recent list contains at most 20 entries for up to 15 minutes. Consecutive
equivalent errors within 30 seconds share one counter. It lives in this tab
and discards raw server messages, URLs, paths, request text, keys and exception
traces. Switching sections keeps the list. A new browser tab starts with
an empty list. **Clear this list** removes the entries immediately and hides
the button until another error occurs. Reloading or closing the page also
clears the list. Viewing an entry never repeats the original request.

**Copy report** copies the selected entry as JSON. It includes a UTC time,
an area identifier, the known technical code or `UNCLASSIFIED`, the status
and import row when present, and the occurrence count. The `reason` and
`next` fields match the two messages in the selected language.

If the browser cannot write to the clipboard, it selects the entire report
in a read-only field. Press **Command+C** on macOS or **Ctrl+C** on Windows
and Linux. You can also try **Copy report** again. A successful retry
clears and hides the field. Copying never repeats the failed request or
sends the report to a developer or service. Review it before sharing.

For a bug report, use this **Copy report** when the problem is a recent Desktop error: it describes that one entry. The other **Copy report**, in the issue-report dialog, is the one to use when the app itself misbehaves — it collects version, platform and recent app errors for a GitHub issue. See [Report a problem](../program/issue-report.md) for what that report contains and how to review it before posting. Neither button sends anything by itself; both only copy text to your clipboard, and you decide whether and where to paste it.

## Terminal commands

The CLI uses the system language for each invocation. Set `PROXY_WORKBENCH_LANG=ru` or `PROXY_WORKBENCH_LANG=en` for a command to choose Russian or English. Changing the interface language does not change this setting.

Use `scan` to check stored addresses, `test` for an explicit list and `source check` to preview one source without checking its proxies. There is no standalone `check` command.

| Where the command stopped | Next step |
| --- | --- |
| Argument parsing | Use `--help` for names and compatible options. Supply numbers in the range shown. Use a decimal point even in Russian. Unknown arguments are omitted from the error. |
| `run`, `scan` or `test` before connecting | Check the selected target, configuration file or bundle. A target URL must omit credentials. Check local denylist permissions if prompted. |
| `collect`, `run` or `source check` | Check the source format, access and collection limits. A failed source can coexist with successful sources. Check the report for partial results. |
| A target requested a pause | Observe the minimum wait shown. Reduce `--rate` for HTTP 429. If watch mode is still running, let it handle the next attempt. |
| Interrupted `run` or `scan` | Check that the job is no longer active. Repeat the same command with the original `--data`, collection, profile, inputs and limits so saved work can be reused. Changed settings may select a different job. |
| `import` | Check `--input`, encoding and format. For a list, use `import preview` to review rejected rows and column mapping. If a write was interrupted, use `import list` before retrying. |
| `export` or `get` | Check the data folder and filters. Complete a scan if no readable profile exists. Repeat a one-time selection before retrying a selected export. |
| Busy folder, database error or failed save | Wait for active work to finish. Check write permissions and free space. Retain the database and backups. A database written by a newer release requires a compatible application. |

### Scripts and privacy

Use exit status and structured results in scripts. Success is `0`. A partial or unmet result can return `1`, for example a deferred scan or an empty `get` selection. Invalid arguments and command failures use `2`. An interrupted run returns `130`. Individual source errors do not automatically fail an entire collection.

Argument failures write usage and a localized hint to standard error. Runtime guidance also uses standard error. Normal progress and text results can include status codes on standard output. For example, `test` explains up to five distinct failure codes on standard error in text mode. Its JSON validation response still uses `state`, `error` and `items`. Argument parsing can stop before the command creates a JSON response. Import refusals that carry a machine code keep it on a separate line.

The new hints use declared option names, fixed instructions, known codes and numerical limits or delays. They omit rejected argument values, filenames, URLs and exception details. Requested results, including the proxy rows printed by `test` and `get`, can contain addresses. Keep those results private and review progress output before sharing it.

## What to check

| Signal | Next step |
| --- | --- |
| HTTP 401 or 403 | Check the requested address and whether you have permission to use it. |
| HTTP 407 | Check the proxy login and password in the appropriate password store. |
| HTTP 429 | Respect the displayed wait time and reduce the request rate. |
| HTTP 5xx | Check the service status. If it asks you to wait, follow that interval. |
| DNS error | Check the hostname and local DNS settings. |
| `TLS_CERT_INVALID` | Check the server name, device clock, certificate validity dates and chain of trust. Keep certificate verification enabled. |
| `TLS_ERROR` | Check the service port and TLS configuration. A TLS handshake failure alone does not identify a certificate problem. |
| Connection failure or timeout | Check the network and service address. A timeout while contacting the app can leave the operation running. Check its state before repeating an action. |
| Import error | Review the format, column mapping and record number, if shown. |
| Results or selection changed | Refresh the table and review the selection before applying changes. |
| Expired interface session | Reload the page. A failed request is never replayed automatically by the message handler. |
| Local data unavailable | Check free space and folder permissions. Keep the existing data intact. |

### Certificate failure after CONNECT

A proxy can accept CONNECT with status 200 before the HTTPS handshake fails.
In `test --json`, look for `TLS_CERT_INVALID` in the item's `errors` and
the affected target's `code`. The stage is `tls`. A failed handshake counts
as a transport error. It provides no HTTP response from the site and no
evidence of a site block or a changed response body. A retry can still show
`ConnectError` in `attempt_details[].error`. Read `error_code` for the cause.

Compare the hostname or IP in the URL with the certificate's subject
alternative names. For a service you manage, renew an expired certificate
or supply missing intermediates on the server. Confirm a private CA with
your administrator before trusting it. Recheck after the correction.
An older result that only recorded `ConnectError` cannot establish a
certificate failure.

## Privacy and troubleshooting

An API error code takes priority over server prose. For older operations, the interface recognizes a set of fixed messages and HTTP response statuses. An unrecognized API failure receives a general suggestion in the selected language. A validated field name or record number can still direct you to the relevant input.

The execution log retains recognized progress counts, job IDs, profile digests, known error codes and numerical wait times. Unrecognized log entries are hidden in the interface, since raw exception text can include paths, addresses or credentials. The last 600 lines are displayed. A separate diagnostics panel can provide more specific guidance.

If a problem persists, open **How it works → Report a problem**. Review the draft, remove any private details and describe what you tried. Do not copy raw log files, credentials or private addresses into a public report.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
