# About the project: star, share, report

The app is free and open source. People find it because others tell about it, star it on GitHub and say what works. This page explains every place where the app speaks about that, and what happens when you press something there.

**Nothing in the app depends on GitHub.** No function waits for a star, and there is no reward for one. You can ignore all of this.

## Open the page

- On a computer: **About the project** at the lower end of the side bar.
- In a narrow window: the gear, then **About the project**.

The page names the version with a link to **What is new**, the people who took part, **What is new** inside the app, and six ways to help:

| Button | What it opens | GitHub account |
| --- | --- | --- |
| What is new | Up to twelve main changes in this version with a **Show** button for each place, plus a link to the full list on GitHub | Not needed |
| Give it a star | The page of the project. You press the star there yourself. | Needed |
| Tell a friend | A link to GitHub, a QR code of it and a ready text to copy | Not needed |
| Say whether it works for you | The [report about your operator](#say-what-works). You read it first. | Needed to post it; a file or a QR code works without one |
| Suggest or vote | Ideas in the discussions. The arrow next to an idea is a vote. | Needed to write and to vote; reading is open to all |
| Improve a translation | A short form: how it is and how it would be better. To change the file yourself, see the [guide for translators](../development/translating.md) | Needed to post |
| Send a list | The [form for a list of proxies](../development/source-proposal.md) in the app, or a short form on GitHub for a list of VPN servers | Needed to post |

**Everything you post on GitHub is public** and stands next to your account name. A star is public too. If that is dangerous where you live, post nothing. Telling a friend needs no account. When the **Internet** tab is unavailable, **Say whether it works for you** and **GitHub does not open?** are hidden.

## GitHub does not open?

Open **Tell a friend → GitHub does not open? → Give it without internet**. The app makes a file for a USB stick or shares itself over Wi-Fi. Where GitHub opens, a link is better: it always leads to the newest version.

## The one invitation

After the third connection that opened sites, and not before the second day, a small card appears under the state: "Did it help? Star it on GitHub: that is how others find it". Whoever only looks for proxies sees it after the second search that found some.

It comes once and says that everybody can see a star next to your GitHub name. After **Not now**, after the star, or when it has simply stood before your eyes for a few seconds, it never returns. It does not appear after a failure or while something is being searched.

For this the app keeps a few numbers in `project-sign.json` in its data folder: how many connections and searches helped, how many days it was used up to the second one, and the version. After the invitation the numbers are deleted. Nothing of this file leaves the computer.

## Say what works

**About the project → Say whether it works for you** opens the report about your operator. It contains only values from fixed lists: the country, the operator, the kind of internet, the week and which ways worked. There are no addresses, names or keys. You read the text and then choose: copy it, save a file, show a QR code, or open a filled-in form on GitHub. GitHub receives the text as soon as that page opens. Only you can post it.

The shorter way is a link in the same place: four answers to choose on GitHub, nothing to write. Both kinds of reports are counted for the table “Where it works” of the project.

## Report a problem

When something fails, on the connection check and in the help menu (or behind the gear in a narrow window), **It did not work? Write to us** shows an empty field for your own words and the exact text that would be copied: the version, the system, the Python version, the place and button pressed, the closed error code with its plain sentence, the kind of network and which ways were tried. After a failed search the counts of that search are added. There are no addresses, sites, keys or names in it.

When a project mailbox is configured in `contacts.json`, **Write an e-mail** comes first: it copies the full text and opens a `mailto:` draft in your mail app with the subject (version and system) and the report text (shortened if needed so the `mailto:` link fits about 1800 URL-encoded characters, with a note saying the full text is copied; non-Latin text shortens sooner). If no mail app opens, the copied text is ready to paste. **Copy and open Telegram** copies everything and opens the author’s Telegram chat (`@david1799`) so you can paste it without a GitHub account. **Copy and open GitHub** copies everything and opens the project discussions. **Only copy** keeps the text for later if those ways are blocked in your network. Nothing is sent by the app itself. [More about reports](issue-report.md).

The link is missing where a report would help nobody: a wrong key, a wrong password, no internet or a site that does not answer.

## After an update

One line says "Updated to <version>: what is new", with a link to the Telegram channel and thanks to those who took part. **What is new** opens the in-app page with up to twelve main changes, a **Show** button for each place (nothing is switched on by it), **Everything that changed** (GitHub) and **Tell a friend**. A small dot stays on **About the project** until you open **What is new** once. It shows only after an update, never on a new installation, and never opens by itself.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
