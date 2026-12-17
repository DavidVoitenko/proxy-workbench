# Export personal SOCKS5 settings for Telegram

Save a private HTML page with a Telegram setup link and a QR code for
each SOCKS5 endpoint you own. The exporter works offline. It reads a saved
Fresh JSON file without fetching lists, contacting servers, opening Telegram
or changing your settings.

## Prepare and export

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

## Choose a saved address

Open the file in a browser. Each entry shows its server and port, recorded
latency, check time and measurement expiry in UTC. Choose one entry and use
**Open in Telegram** or scan its QR code. Check the server and port in the
client before accepting. There is no automatic switching between addresses.
Treat the page and any printed copy as private.

The page embeds the same QR encoder used by Workbench. It needs no
external scripts, Node installation, QR service or internet access to
display the codes. Links also work with JavaScript disabled. Each follows
the [Telegram SOCKS5 syntax](https://core.telegram.org/api/links#socks5-proxy-links)
and supplies only `server` and `port`. The client may connect to the proxy
when you activate the link. MTProto and SOCKS5h are outside this export.

## Input and privacy

The input must be a regular local UTF-8 file of up to 2 MiB in the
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

Only file paths and flags belong on the command line. Workbench creates
a new file without overwriting an existing path. On POSIX the file uses
owner-only permissions. On Windows choose a folder with a private access
control list. The command prints a JSON status without addresses, links
or file paths. Batch mode includes the exported `count`. Exit 0 means the
file was saved. Exit 2 returns a fixed error on stderr.
