# Export one personal SOCKS5 setup for Telegram

Save a private HTML page with the Telegram setup link and a QR code for
one SOCKS5 endpoint you own. The exporter works offline. It does not open
Telegram, contact the endpoint, fetch proxy lists or install a gateway.

## Prepare and export

1. In Workbench **Results → Fresh**, filter to **one** recently checked
   SOCKS5 endpoint. Use only a server you know requires no credentials.
   Download JSON with the optional exit-region fields off.
2. Choose a new `.html` file in a private local folder. Confirm that you
   own the endpoint and intend to put its address in the file.

```sh
python -m proxy_workbench.telegram_profile --file fresh.json --output phone.html --confirm
```

3. Open the saved file in a browser. Use **Open in Telegram** or scan the
   QR code with your device. Review the server and port in the client
   before accepting. If JavaScript is disabled, the link is still available.
   Treat the file and any printed copy as private.

The page embeds the same QR encoder used by Workbench. It needs no
external scripts, Node installation, QR service or internet access to
display the code. The link follows the
[official Telegram SOCKS5 syntax](https://core.telegram.org/api/links#socks5-proxy-links).
It supplies only `server` and `port`. The client may connect to the proxy
when you activate the link. MTProto and SOCKS5h are outside this export.

## Input and privacy

The input must be a regular local UTF-8 file of up to 2 MiB in the
six-field Fresh JSON format. This example uses a documentation address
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
  }
]
```

Use a trusted download. The exporter checks the format and requires a
positive recorded reliability. A future result, an expired result or a
check at least 900 seconds old is refused. It rejects duplicate keys,
extra rows or fields, credentials, noncanonical addresses and ambiguous
host syntax. Use an IP literal or a fully qualified ASCII host name.
The encoded link must fit the built-in QR limit of 213 bytes.

A Fresh export omits credentials. It cannot prove a server belongs to
you or tell whether credentials were needed for the original check.
The measurements do not establish Telegram connectivity, call support
or the continued availability of a server. An exported link has no
automatic expiry. Recheck the endpoint before reusing an old page.

Only file paths and the confirmation flag belong on the command line.
The exporter creates a new file without overwriting an existing path.
On POSIX the file uses owner-only permissions. On Windows choose a folder
with a private access control list. The command prints a JSON status
without the address, link or file paths. Exit 0 means the file was saved.
Exit 2 returns a fixed error on stderr.
