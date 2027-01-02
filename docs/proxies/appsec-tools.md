# Test your own app with Burp Suite, OWASP ZAP or mitmproxy

[Русский](appsec-tools.ru.md)

These tools show and change the requests of an application while you test it. The command below connects them to a Workbench port, so your service sees the visit from the country of your own exit.

```text
your test browser or app → the tool → a Workbench port → your own exit → your own service
```

**Test only an application that you own or have written permission to test, and only through your own exits.** The operator of an unknown public proxy can read plain HTTP and sees every address you open. Use test accounts, not real customer data.

Workbench writes settings files and reads saved traffic. It does not start the tools, install certificates or send requests to your service.

## What you need

1. The tool itself, installed from its own site: [Burp Suite](https://portswigger.net/burp/documentation/desktop/getting-started/download-and-install), [ZAP](https://www.zaproxy.org/download/) or [mitmproxy](https://docs.mitmproxy.org/stable/overview/installation/).
2. A running Workbench port that uses your own exits, for example a [group port](../gateway/group-ports.md) on `127.0.0.1`. Do not give it number `8080`: all three tools listen on that port themselves.
3. The address of your service.

## Create the settings

You can assemble the command in the app on **Rotating Gateway** under **Test your own site: Burp Suite, ZAP, mitmproxy** and copy it, or write it directly in a terminal.

Name the tool, the port, your service and a new folder:

```sh
proxy-workbench appsec-tools --tool zap --port 18181 \
    --target https://app.example.test --output ./appsec-zap
```

With a saved group you can give its name or ID instead of the port:

```sh
proxy-workbench appsec-tools --tool burp --data ./data --group "Own DE" \
    --target https://app.example.test --output ./appsec-burp
```

The command prints the created files and the line that starts the tool. An existing file is not replaced without `--replace`, so the settings that you already use stay safe.

Only your account can open the new folder. On Windows this needs Python 3.13 or later. The tools also keep the recorded traffic there, so on Mac and Linux a folder that other users can open is refused.

| `--target` | What it covers |
| --- | --- |
| `app.example.test` | This host, HTTP and HTTPS, any port |
| `https://app.example.test:8443` | One scheme and one port |
| `*.example.test` | The domain and all its subdomains |
| `localhost:3000` | A service on this computer. The tool opens it directly, because a remote exit cannot reach it |

Repeat `--target` for several hosts. ZAP starts from a page of each host, so name the scheme to be sure. Without it the start is `http://` for this computer and for a port such as `8080`, and `https://` for the rest and for `443` or `8443`. A path is not accepted: the scope is a whole host. mitmproxy cannot make exceptions in this mode, so do not give it addresses of this computer.

### A port with a password

Pass the password through standard input. It then stays out of the command line and the shell history:

```sh
proxy-workbench appsec-tools --tool mitmproxy --port 17890 --password-stdin \
    --target https://app.example.test --output ./appsec-mitm < port-password.txt
```

In PowerShell use `Get-Content port-password.txt | proxy-workbench appsec-tools …` instead of `<`.

The login is `workbench` unless you add `--username` (used together with `--password-stdin`). The password is stored in the created files, and ZAP copies it to its own settings in `zap-home`. Do not publish this folder. A login and password must consist of printable ASCII characters (up to 255 characters), and the login cannot contain `:`. Group ports have no password.

## Burp Suite

The file is `burp-project.json`. It changes three project settings and leaves the rest as they are:

- **Upstream proxy servers**: every request goes through the Workbench port. Without this rule for all hosts, Burp connects directly to a host that has no rule.
- **Target scope**: only your hosts.
- **Out-of-scope requests**: dropped.

Choose the file in the startup wizard as the project configuration. The printed command does the same for the JAR download of Burp, which needs Java 21 or later: replace `burpsuite.jar` with the path to your file. In an open project use **Settings → Manage global settings → Project settings → Load settings**. Then open **Settings → Network → Connections** and check that the list under **Upstream proxy servers** ends with the rule `*` and your port.

If your page needs a foreign host, for example a payment form, it does not load while out-of-scope requests are dropped. Turn off **Drop all out-of-scope requests** in **Settings → Project → Scope** for that check. Such requests still leave through the Workbench port.

## OWASP ZAP

Two files belong together:

- `zap.properties` sets the outgoing proxy with its password and **Protected mode**. In this mode ZAP crawls and scans only addresses in the scope.
- `zap-plan.yaml` is an [automation plan](https://www.zaproxy.org/docs/desktop/addons/automation-framework/). It limits the scope to your hosts, crawls it for up to five minutes and saves `zap.har` next to itself. The crawl does not submit POST forms and avoids logout links.

Use the printed command. It keeps this setup in the separate `zap-home` folder, so your usual ZAP settings stay unchanged. At the first start with a new folder ZAP shows its licence for you to accept. Add `-cmd` to run without a window, for example in CI. On Windows open the ZAP program folder in the terminal and run the command there: `zap.bat` does not start from another folder, and `zap.exe` ignores these options. On Mac the script is `/Applications/ZAP.app/Contents/Java/zap.sh`.

**The crawl starts at once.** To look at traffic by hand first, remove `-autorun` and the plan from the command. Load the plan later in the Automation tab.

Do not run the plan without `zap.properties` when the port has a password. ZAP takes the login from the plan but does not use it, and every request ends with `407`.

To allow active scans of your service, add an [activeScan job](https://www.zaproxy.org/docs/desktop/addons/automation-framework/job-ascan/) to the plan. Such a scan sends attack requests and can change data. Run it only on a test copy.

## mitmproxy

The file is `config.yaml` in a folder of its own. The printed command starts `mitmweb`. `mitmproxy` and `mitmdump` accept the same options.

- Every request goes through the Workbench port. mitmproxy has no direct connections in this mode.
- HTTPS is decrypted only for your hosts. Other HTTPS passes through unread.
- `mitmproxy.har` is written when the program stops and contains only your hosts. Plain HTTP of other sites also appears on the screen, but not in the file.
- mitmproxy listens on `127.0.0.1` only.
- mitmproxy checks the certificate of your service. If a test service uses its own certificate authority, add `ssl_verify_upstream_trusted_ca: /path/to/ca.pem` to `config.yaml` and leave the check on.

## Certificate of the tool

To read HTTPS, the tool creates its own certificate authority. Until the test browser trusts it, the browser shows a warning.

1. Open the browser from Burp or ZAP: it already goes through the tool and shows no certificate warnings, so skip steps 2 and 3. Otherwise make a separate browser profile and set its HTTP and HTTPS proxy to the tool, usually `127.0.0.1:8080`.
2. Get the certificate. In Burp open `http://burpsuite` through its proxy. In ZAP use **Options → Network → Server Certificates**. In mitmproxy open `http://mitm.it`, or take `mitmproxy-ca-cert.pem` from the settings folder.
3. Import it as trusted into that test profile only. Firefox keeps a certificate store for each profile. Chrome uses the system store on Windows and Mac, so instead of your own Chrome open the browser from Burp or ZAP.
4. After the test remove the certificate and the profile.

Never add this certificate to a work computer or a phone that you use every day. Whoever gets its private key can read your HTTPS traffic. The key is in the settings folder of the tool, so keep that folder private and delete it after the test. An application that pins certificates does not open through these tools. Use its test build.

## Check the route

1. Start the Workbench port, then the tool, then the test browser.
2. Open your own page that shows the visitor address. It must show your exit, not your home address.
3. Stop the Workbench port and reload the page. An error is correct. If the page opens, the browser or the tool bypasses the port.

Browsers usually open `localhost` without a proxy. To see such requests in the tool, change that browser's proxy exceptions.

## Review redirects in the recorded traffic

```sh
proxy-workbench appsec-tools --har ./appsec-zap/zap.har --target app.example.test
```

This gives the [redirect report](redirect-report.md): chains, loops, a step from HTTPS to HTTP and errors at the end. It holds no addresses, headers, cookies or page text. The exit code is `0` without problems, `1` with problems and `2` when the file cannot be read.

| Tool | How to save the traffic |
| --- | --- |
| ZAP | The plan writes `zap.har`. In the window, select entries in **History** and choose **Save Selected Entries as HAR** |
| mitmproxy | Stop the program. `mitmproxy.har` appears in the settings folder |
| Burp | Burp has no HAR export. Select rows in **Proxy → HTTP history**, choose **Save items** with Base64 encoding on and give the XML file to `--har`. Keep the table sorted by the **#** column: the file holds whole seconds, so the order inside one second comes from the table |

Files up to 64 MiB are accepted. Without `--target` every recorded host counts as yours. A crawler opens each address once, so repeated redirects in `zap.har` can show `target_not_observed`. Traffic of a real browser gives complete chains.

To compare countries, record one HAR for each exit in ZAP or mitmproxy and use `proxy-workbench redirect-report --domain app.example.test --run de de.har --run fr fr.har`. Burp XML works only with `--har`. These source files hold cookies and page text, so keep them private.

## What was checked

ZAP 2.17.1 and mitmproxy 12.3.2 were started with the created files. Both went through a real Workbench port with a password to a local test service, and their HAR files were read. ZAP connected directly to a host on the same computer and did not open links to foreign hosts, including one with a similar name. mitmproxy left foreign HTTPS untouched.

Burp Suite was not started, because its first start requires the user to accept a license. Its settings follow the [PortSwigger documentation](https://portswigger.net/burp/documentation/desktop/settings/network/connections) and files saved by Burp. Check the rule in the window as described above. HAR files of mitmproxy with a numeric IPv6 host are not analyzed: mitmproxy writes such addresses without brackets.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
