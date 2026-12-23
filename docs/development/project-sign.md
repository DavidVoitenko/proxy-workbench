# The line with the address of the project

Some things that the app makes leave your computer: a page for a phone, a file for another program, a report. They can carry one short line:

```text
Proxy Workbench: free VPN and free proxies, open source. https://github.com/DavidVoitenko/proxy-workbench
```

The person who receives the page or the file learns what made it, where to get the app from its source and where to ask for help. The line is the same for everybody. It names neither you nor your computer, and nothing is sent anywhere because of it. A link on a page opens only when somebody clicks it, and GitHub does not learn which page it was on.

## Where it appears

| Place | How |
| --- | --- |
| Pages that you open for a phone, a guest or a relative | Two small lines at the end. In your Wi-Fi they appear only after the code |
| Reports in HTML | The address as text, without a link |
| `proxy.pac`, Clash, `proxychains`, the snapshot of a list | One comment |
| A Clash profile for a phone | A field `x-project`, which the applications skip |
| A `systemd` unit of the IPv6 proxy | `Documentation=`, shown by `systemctl status` |

Plain lists of proxies, CSV, JSON and sing-box files stay clean, so every program reads them as before.

## Turn it off

Open the **Internet** page, then **All ways and settings** → **Connect a phone, a TV, a console or a router**. Press the arrow at the top left and clear **Show the address of the project on pages and in files for others**. One switch covers everything in the table. Files that already exist do not change.

For a script or a container set `PROXY_WORKBENCH_SIGN=off`. `on` turns the line on. The variable wins over the switch.

The line is off until you turn it on yourself if the clock of your computer is set to a place where the internet is heavily filtered or the law restricts VPN programs. It is also off if the clock names no place: UTC on a server or in a container. The app looks only at the time zone and asks nobody.

The choice is in `project-sign.json` in the data folder.

## In the terminal

`--help` ends with the address. After the first result the terminal asks once for a star on GitHub, and then never again. It stays silent in a pipe, in a script, with `--json`, where you turned the line off, in the places named above, and where the page of the app has already asked. A star changes nothing in the app: everything works the same with and without it.

## What it does not cover

Some pages and files name the app in other places: in the title of a page for a phone, in the certificate of that page or in the comment of an address that a server script adds. Before you hand something to a person for whom the very use of a VPN is dangerous, look at the file yourself. A list of keys in a private conversation says the least.
