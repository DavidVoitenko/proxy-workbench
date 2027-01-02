# Set up a check of proxies
[Русский](proxy-check-settings.ru.md)

Choose how long to wait for each proxy and how many tries it gets. You can see which failures it can afford before you send a request.

## Find fast proxies or check their reputation

1. Open Proxy Workbench on your computer and in the simple view choose **Check** on the left. If you see **Scan** (the detailed form), press **Advanced mode** at the top to switch back.
2. Enter a site you have permission to check (optional).
3. Under **What matters**, select **Only fast**, **Only clean** or both. These choices appear when the desktop app can run the extra checks.
4. Press **Find**. The app checks the proxies it found and keeps those that meet all your conditions. The default speed threshold is 5 Mbit/s.

A clean result cannot tell you who runs a proxy. Never enter passwords or use online banking through a stranger’s proxy.

## Choose how many times to try

1. Open Proxy Workbench on your computer and turn on **Advanced mode** at the top. Leave it on for the detailed settings below.
2. Choose **Scan** on the left.
3. Under **How to check**, choose **Quick** for one attempt per service, **Balanced** for three or **Thorough** for five. All three can stop early if the proxy can no longer pass.
4. Set **Timeout, seconds** for the whole request, including the connection.
5. Set **Connect timeout, seconds** to give the proxy less time to accept the connection.

The presets also change the time limits and the number of simultaneous checks. Choose a preset before you adjust individual fields.

## Check a large list for data collection

1. In **Advanced mode**, open **Scan** on the left.
2. Under **One-Click Quick Scenarios**, choose **High-throughput sweep**. It replaces your service list and sets 256 workers, 2 seconds to connect and 5 seconds per request. It skips the speed and anonymity tests.
3. Replace the suggested site with one you have permission to check at this rate.
4. Set **Keep fresh: re-check every** to `0` for a single run. The scenario sets it to 60 minutes.
5. Expand **Performance and response size** under **How to check**.
6. Set **Quick pre-check, connections** to the number of simultaneous test connections. Proxies that refuse or time out skip the full check. The scenario sets `1024`. Use `0` to turn this off.
7. Set **Maximum response bytes** to limit how much of each response body the app reads. Allow enough bytes to reach any text you want it to find.

For proxies in the public collection (including a list pasted under **Sources**) that pass an HTTPS target, **Check certificates of other sites** (on by default; CLI `--no-check-certificates`) checks the TLS certificates of two randomly chosen well-known sites without opening pages (repeating a site once before flagging it), and drops those that show a false certificate twice in a row. Runs with a request budget (`--max-requests`) skip this extra check. In the CLI, a separate saved collection is not checked by default unless `--check-certificates` is passed; in **Scan** in the web interface, the toggle applies to the chosen collection (on by default; turn it off for paid lists) and drops forging proxies there too. In **My proxies** nothing is asked by itself, because every connection of an own proxy can cost money: tick **Also see whether the proxy forges websites (2 to 4 more short connections through it)** in the check. A forging one then keeps passing with a warning, and so it does in the `test` command.

## Skip data centres

1. In **Advanced mode**, choose **Sources** on the left.
2. Under **Country database**, press **Download / update** if you need the provider database. The app downloads both files and looks up addresses locally.
3. Tick **Skip hosting providers and data centres (needs the provider database)**. This skips known hosting networks before the full check. Without provider data the filter has no effect.

## Try a failure before saving the settings

1. In **Advanced mode**, open **Scan** on the left.
2. Press **Review check settings**. This reads the form locally without saving it or contacting the sites.
3. Read the warnings and the number of requests per address. This count covers the selected services only. Downloads from sources and extra checks are separate.
4. Under **Simulate the attempts**, press **Failed** for the first try. Each service must reach its own number of successes.
5. If more tries are available, press **Success** for one or **Pass the rest** for all remaining tries. **Threshold unreachable** means even a perfect finish cannot help.
6. Press **Close**.
7. Press **Save settings** to reuse the form next time. Look for **Settings saved.**

## See how much time is left

1. In **Advanced mode**, open **Scan** on the left.
2. Press **Find and check** under **CURRENT CHECK**.
3. Watch the progress indicator, **Proxies / sec** and **Time remaining (approx.)**. The last two show a dash while the app is still collecting addresses and the check has yet to start.
4. Look in **Live Inspection Stream** for recent addresses, their results and response times when available.
5. Expand **Execution log** at the bottom if it is closed. It shows up to the last 600 lines of messages about the run.

## Use a country file or leave countries out

1. Open a terminal where the `proxy-workbench` command is available.
2. Prepare a DB-IP Country Lite file in CSV or CSV.gz format if you want to use your own country data.
3. Run one of the commands below. Both start a real search and check. Replace the two-letter ISO codes and file path with your own.

- `proxy-workbench run --geoip-db countries.csv.gz --country DE` uses your file to select proxies by the country of the proxy address. The exit can be in a different country.
- `proxy-workbench run --country-exclude DE,NL` rules out both codes. The exclusion also applies to a known exit country. Separate codes with commas.

## Give one program a password for a personal proxy

1. In **Advanced mode**, open **Sources** on the left. You need a proxy you have already checked in **My proxies**.
2. Press **VPN setup** on the same page.
3. Select one checked personal proxy. Only proxies that passed a check in the last 15 minutes are shown.
4. Tick **I trust these personal proxies for this operation.** only if you trust the selected proxy.
5. Press **Open password-protected port** and confirm the dialog. Traffic can count against your provider’s limit. If asked to replace a gateway, confirm only if you can interrupt all its connections.
6. Press **Show temporary password**. The password appears only in this tab and hides after 30 seconds. Hiding it leaves the port open.
7. In your program’s HTTP or SOCKS5 proxy settings, enter the displayed local address and port, the username `workbench` and the temporary password. Only programs on this computer can use the port.

When you finish, press **Close protected port**.

## If it did not work

- **The overall timeout shortens the connection timeout.** Set **Connect timeout, seconds** no higher than **Timeout, seconds**.
- **The expected text in UTF-8 is longer than the response limit.** Increase **Maximum response bytes** or look for a shorter phrase.
- **HEAD does not return the required response body. Check the method and content rules.** Use `GET` to check text on a page.
- **To get a new password, close this port and open another one.** Press **Close protected port** and repeat the steps in **VPN setup**. Update the port and password in your program.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
