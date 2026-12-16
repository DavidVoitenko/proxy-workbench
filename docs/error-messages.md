# Error messages in the interface

The interface uses the selected language for common API failures and for the scan worker’s execution log. Select another language to reread the log. This changes how the page presents the messages. It leaves the original worker output on disk and the standalone terminal unchanged.

## What to check

| Signal | Next step |
| --- | --- |
| HTTP 401 or 403 | Check the requested address and whether you have permission to use it. |
| HTTP 407 | Check the proxy login and password in the appropriate password store. |
| HTTP 429 | Respect the displayed wait time and reduce the request rate. |
| HTTP 5xx | Check the service status. If it asks you to wait, follow that interval. |
| DNS error | Check the hostname and local DNS settings. |
| TLS error | Check the certificate and the clock on the device. |
| Connection failure or timeout | Check the network and service address. A timeout while contacting the app can leave the operation running. Check its state before repeating an action. |
| Import error | Review the format, column mapping and record number, if shown. |
| Results or selection changed | Refresh the table and review the selection before applying changes. |
| Expired interface session | Reload the page. A failed request is never replayed automatically by the message handler. |
| Local data unavailable | Check free space and folder permissions. Keep the existing data intact. |

## Privacy and troubleshooting

An API error code takes priority over server prose. For older operations, the interface recognizes a set of fixed messages and HTTP response statuses. An unrecognized API failure receives a general suggestion in the selected language. A validated field name or record number can still direct you to the relevant input.

The execution log retains recognized progress counts, job IDs, profile digests, known error codes and numerical wait times. Unrecognized log entries are hidden in the interface, since raw exception text can include paths, addresses or credentials. The last 600 lines are displayed. A separate diagnostics panel can provide more specific guidance.

If a problem persists, open **How it works → Report a problem**. Review the draft, remove any private details and describe what you tried. Do not copy raw log files, credentials or private addresses into a public report.
