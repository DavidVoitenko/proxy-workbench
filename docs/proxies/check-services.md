# Check proxies for a service
[Русский](check-services.ru.md)

A proxy that opens one site can still be blocked by another. In the service catalog you pick ready checks for specific services, see what each check proves and save your own sets.

## Find a service and see what its check proves

1. Open Proxy Workbench, turn on **Advanced mode** at the top and choose **Scan** on the left. In the simple view, the same block sits under **Check** → **More settings**.
2. Find **Service catalog** and press **Open catalog**.
3. Type a name, id or site host into **Name, id or host**, or narrow the list with **Category** and **What it proves**.
4. Press **Service** on a row to open its card.
5. Read **Probes**, **Pass condition**, **Does not prove** and **Limitations**. Press **Close** when done.
6. Tick one or more services to see the load estimate next to **Check the selection**: requests per pass, the largest response byte limit among the ticked services and the combined weight.

- **Clear.** Unticks all selected services and resets the request estimate.

Each service row also shows its own request count, response limit and weight. The estimate updates as you tick services and keeps choices made before you changed the search filters. Some entries under **What it proves** (WebSocket, media streams and long connections) have no built-in probe yet and show **No service matches these filters.**

## Check proxies for one or more services

1. Open Proxy Workbench, turn on **Advanced mode** at the top and choose **Scan** on the left.
2. In **Service catalog**, press **Open catalog**.
3. Tick the services you want to check, up to 20 probes in one check.
4. If you ticked only one service, press **Save my set**, change **Rule** to **all services** or **only the required ones**, then press **Save my set** again to hide the form. With two or more services, the default rule works as is.
5. Press **Check the selection**. The chosen probes replace the target list on the **Scan** page.
6. Press **Find and check** to start the check, or **Save settings** to keep the list for later.

- **Google: control 204 endpoint.** Expects an empty HTTP 204 answer from `https://www.google.com/generate_204`. Does not check Google Search, Gmail or YouTube.
- **YouTube: control 204 endpoint.** Expects an empty HTTP 204 answer from `https://www.youtube.com/generate_204`. Does not check video playback, quality or speed.
- **Cloudflare: diagnostic trace.** Expects HTTP 200 and `ip=` in the answer from `https://www.cloudflare.com/cdn-cgi/trace`. Does not prove anonymity or that the IP hides your own address.
- **Wikipedia: homepage.** Expects HTTP 200 and `Wikipedia` in the page from `https://www.wikipedia.org/`. Does not check other language subdomains, articles or APIs.
- **Bing: homepage.** Expects HTTP 200 from `https://www.bing.com/`. Does not check page text, so a challenge page with code 200 still passes.
- **DuckDuckGo: homepage.** Expects HTTP 200 from `https://duckduckgo.com/`. Does not check page text or search results.
- **Telegram: website homepage.** Expects HTTP 200 and `Telegram` from `https://telegram.org/`. Does not check the Telegram app, MTProto, message delivery or calls.
- **Discord: public gateway API.** Expects HTTP 200 and `gateway.discord.gg` from `https://discord.com/api/v10/gateway`. Does not open a WebSocket connection or check voice and video.
- **Signal: homepage.** Expects HTTP 200 from `https://signal.org/`. Does not check page text, the Signal protocol, messages or calls.
- **WhatsApp: homepage.** Expects HTTP 200 and the word `WhatsApp` on `https://www.whatsapp.com/`. An opened page does not prove voice or video calls, messages or the WhatsApp app.
- **Instagram: homepage.** Expects HTTP 200 and `Instagram` from `https://www.instagram.com/`. Checks only that the public page answers, not sign-in or feeds.
- **Reddit: homepage.** Expects HTTP 200 from `https://www.reddit.com/`. Does not check page text, feeds or the Reddit API.
- **X: homepage.** Expects HTTP 200 from `https://x.com/`. Does not check page text, timelines or the X API.
- **TikTok: homepage.** Expects HTTP 200 from `https://www.tiktok.com/`. Does not check page text, video playback or regional limits.
- **LinkedIn: homepage.** Expects HTTP 200 and the word `LinkedIn` on `https://www.linkedin.com/`. An opened page does not prove signing in, messaging or voice and video calls.
- **GitHub: homepage.** Expects HTTP 200 and `GitHub` from `https://github.com/`. Does not check `api.github.com`, `git` over HTTPS or SSH.
- **OpenAI: /v1/models error contract without a key.** Expects HTTP 401 and `invalid_request_error` from `https://api.openai.com/v1/models` without a key. Confirms the API answers, not that a key or model works.
- **Microsoft identity platform: OIDC discovery.** Expects HTTP 200 and `authorization_endpoint` from `https://login.microsoftonline.com/common/v2.0/.well-known/openid-configuration`. Does not check sign-in, tokens or Microsoft Graph.
- **Steam: store front page.** Expects HTTP 200 from `https://store.steampowered.com/`. Does not check page text, the Steam client or downloads.

None of these checks sign in or send keys. You can check free lists ([find free proxies](../start/find-free-proxies.md)) or [your own list](../start/check-my-list.md). Strangers run free proxies and can see which sites you open: no passwords and no bank through them.

## Use a ready set for a task

1. Open Proxy Workbench, turn on **Advanced mode** at the top and choose **Scan** on the left.
2. In **Service catalog**, press **Open catalog**.
3. Under **Sets**, find a built-in set such as `basic`, `search`, `messengers`, `social`, `video`, `development`, `api` or `ai`.
4. Press **Service** on a set to review its **Required** and **Optional** services and probes. Press **Close** when done.
5. Press **Use this set**, then press **Find and check** to run the scan, or **Save settings** to keep the form.

Pressing **Use this set** replaces both the service list and the check settings: attempts, timeouts, response size limit and protocol (for example, `messengers` switches the protocol to SOCKS5). It also clears any previous anonymity, blocklist or speed-test settings from an earlier set. Your own choices, such as countries, sources, threads and proxy lists, stay unchanged. To tune timeouts or attempts afterwards, see [Set up a check of proxies](proxy-check-settings.md).

When you start the check, the app copies every service of the set into the target list and requires every one of them to pass (**Condition: all services**).

## Save your own set and choose its rule

1. Open Proxy Workbench, turn on **Advanced mode** at the top and choose **Scan** on the left.
2. In **Service catalog**, press **Open catalog** and tick the services you want. Tick the required service first: the first ticked service becomes **Required**, and every service ticked after it becomes **Optional**.
3. Press **Save my set**.
4. Enter a short **Set id** with lowercase Latin letters, digits, dots, underscores or hyphens, for example `my-services`.
5. Enter a **Name** of 1 to 120 characters. Leave out words that promise more than an HTTP check, such as `4K`, `1080p`, `HD` or `full service`, because the app rejects them.
6. Choose a **Rule**. If you pick **at least K optional**, enter a number in **At least K of the optional** from 1 up to the number of optional services.
7. Press **Save the set**. The set appears under **Sets** with its own copies of the definitions, so later catalog updates do not change it on their own.

- **all services.** Works with one or more selected services.
- **any optional service.** Needs at least two selected services: one required and at least one optional.
- **at least K optional.** Needs at least two selected services and a number `K` from 1 up to the count of optional services.
- **only the required ones.** Works only when you select a single service, because any second service becomes optional.

You can save up to 64 custom sets. Saving under an existing **Set id** overwrites that set with fresh copies from the catalog. The rule and `K` are saved with the set and shown in its card; when you press **Use this set** and start **Find and check**, the scanner still checks every service copied into the target list (**Condition: all services**).

## Update or delete a saved set

1. Open Proxy Workbench, turn on **Advanced mode** at the top and choose **Scan** on the left.
2. In **Service catalog**, press **Open catalog**.
3. Under **Sets**, find the set you want to check and press **Update definitions**.
4. Review the differences table: **Service**, **Version**, **Definition** and any **can change the verdict** badge. If nothing changed, the app shows **Nothing changed: these definitions are current.**
5. For a built-in set with changes, press **Apply the update**. For your own saved set, tick its services again and save it under the same **Set id** to refresh its definitions, because **Apply the update** only updates sets from the built-in catalog.

- **Delete.** Shown only on your own saved sets. Removes the set from **Sets** right away without asking again. Built-in sets stay unchanged.

## A network that answers for every address

The sign-in page of a Wi-Fi network, a VPN that has taken over the whole computer or an antivirus can answer instead of any address. Then the quick check beforehand finds every proxy alive and is of no use.

Before a check of 20 addresses or more the program tries to connect to three addresses where nobody can be. If at least two of them open, the quick check is off this time, every address is checked in full, and the pages **Scan** and **Results** explain why. One of three things helps: signing in on the Wi-Fi page, switching off a VPN or an antivirus that stands between the program and the network, or another network. On an ordinary network you notice nothing.

On the command line the same line goes to the error stream. With `--prefilter 0` there is no quick check and no such test.

## If it did not work

- **The set was not applied.** If you ticked only one service, the default rule **any optional service** rejects it. Press **Save my set**, change **Rule** to **all services** or **only the required ones**, then press **Check the selection** again. Also keep the total at 20 probes or fewer.
- **The set was not saved.** Check **Set id** (lowercase Latin letters, digits, dot, underscore or hyphen), **Name** (1 to 120 characters, without words such as `4K` or `full service`) and that the number of ticked services matches **Rule** and **At least K of the optional**. You can store at most 64 saved sets: delete old ones if the list is full.
- **The definitions were not updated.** **Apply the update** works only for built-in catalog sets whose saved copy fell behind. To refresh your own saved set, select its services again and save it under the same **Set id**.
- **No service matches these filters.** Clear **Name, id or host** and reset **Category** and **What it proves**. Some choices under **What it proves** (WebSocket, media streams and long connections) have no built-in probe yet.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
