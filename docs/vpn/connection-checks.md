# Check the connection in detail

[Русский](connection-checks.ru.md)

Find out why a site will not open or whether an AI service accepts your IP address. You can also see what worked for other people and share your own results.

## Find out why a site will not open

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Choose **Find out why a site does not open**. The window is called **A site does not open?**
4. Enter a name such as `example.org` in **Site address**. If you paste a link, the app checks just the site name.
5. Press **Find out**. You will see the likely cause and what you can try.
6. If you see **Your network blocks this site**, press **Open through a server**. The app adds the site to the list of sites that must open and looks for a connection. If the list already has eight sites, the first one drops off.
7. Once connected, reload the page in your browser.

The check contacts the site from your computer. If you use a stranger’s server or proxy, the owner can see which sites you visit. Do not enter passwords or open your bank through it.

## Check again when a site stops opening

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Choose **Set which sites must open**.
4. Open **Which sites must open?** If the list is right, skip to step 7.
5. Enter up to eight site names, one per line.
6. Press **Save**.
7. While [connected](../start/connect.md), press **A site stopped opening** above the list.

The app checks the list through your connection. If a site fails twice, the app tries to switch servers when it can. It leaves a chain of servers in place. If the list is empty, the button opens the check for one site.

In a terminal, run `proxy-workbench unblock recheck` to check the saved list. If the list is empty, the command tells you so.

## Find one connection for several AI services

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Choose **For AI services: ChatGPT, Claude, Gemini**.
4. Select the services you need. The choices are **ChatGPT**, **Claude**, **Gemini**, **Copilot**, **Grok**, **Perplexity**, **DeepSeek**, **Midjourney** and **Mistral**.
5. Press **Check from here** for a direct check. If you are connected, the same button reads **Check through the connection**.
6. Read the result beside each name. The app checks without signing in. Even **works** does not guarantee access to your account.
7. To replace your list of required sites with these services, press **Find a way and connect**. The app looks for one connection for all of them. In automatic mode it tries to keep the same IP address while it works.

- **not available in the country of this address**. Check which countries the service supports.
- **refuses this address**. Another IP address in the same country may work.
- **asks you to prove that you are human**. Open the service in a browser to complete the check.
- **the service itself is down**. The service returned an error. Try again later.

## Check several sites from a terminal

1. Open a terminal on the computer with Proxy Workbench. With the Windows installer, use `proxy-workbench-cli` in place of `proxy-workbench` in these commands.
2. Run `proxy-workbench unblock check example.org chatgpt claude`. You can give up to eight site names plus AI services.
3. Read the first line to see whether the check went directly or through the current connection. Each site has its own result below.
4. To check all nine AI services at once, run `proxy-workbench unblock check`.

These checks do not sign you in or change the connection.

## See what works on your network and save your results

1. Open a terminal on the computer where you tried the connection.
2. Run `proxy-workbench unblock report --list`. Use the `id` beside your operator’s name in place of `OPERATOR` below.
3. Run `proxy-workbench unblock report --operator OPERATOR --suggest`. A result of `3/5` means the method worked in three of five reports. The default is mobile internet. For home internet, add `--network home` to this and the following commands.
4. Run `proxy-workbench unblock report --operator OPERATOR --suggest --json` to see the source of each figure. Look for `scope`. If reports for your operator are missing, you may see `country` instead of `operator`.
5. Run `proxy-workbench unblock report --operator OPERATOR` to read your own report. It shows what worked, what was unstable and what failed on this network this week. It leaves out IP addresses and keys.
6. Run `proxy-workbench unblock report --operator OPERATOR --output FOLDER` with the name of an existing folder in place of `FOLDER`. The app shows the path to the new text file. It will not overwrite a file or send the report.

## Show someone what worked for you

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **About the project** on the left.
3. Press **Say whether it works for you**. This opens **Tell what works with my operator**. In the browser you can also replace `#unblock` at the end of the app address with `?ob=report#unblock`.
4. Choose your country under **Country**.
5. Choose your provider under **Operator**.
6. Under **Kind of internet**, choose **Mobile** or **Home**. You can leave the region blank to reveal less about where you live.
7. Press **Show the text**. You can now review the whole report before sharing it.

- **Show QR code** displays the text itself. Anyone who scans the code can read it.
- **Open the form on GitHub** sends the text to GitHub as soon as the form opens. Posting is a separate step. If you post, the report and your account name are public. Copies may remain after deletion.

## If it did not work

- **Enter a site address, for example example.org.** Enter just the site name, without spaces.
- **There are no reports about this operator yet.** Run `proxy-workbench unblock report --refresh` to download the shared summary, then try the suggestion again.
- **There is nothing to tell yet. First check your keys.** Under **All ways and settings**, open **My servers** and press **Check all** on the network you want to describe.
- **A VPN is on, so the check would be wrong. Turn it off and try again.** When it is safe to disconnect, repeat the site check on your own network before preparing the report.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
