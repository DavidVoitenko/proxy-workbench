# Parts of other authors

Proxy Workbench itself is under the [AGPL-3.0-only license](LICENSE) ([earlier versions and copyright](COPYRIGHT.md)). The [Android app](native/android-vpn) as a whole is under the [GPL-3.0](native/android-vpn/LICENSE), because Mihomo is built into it.

**The exact list belongs to each package.** The build writes it from what is really inside, with every license text, and stops when a license is unknown:

| Package | Where its list is |
| --- | --- |
| Windows, macOS, Linux AppImage | In the app: **How it works → Licenses**. The AppImage also has the file `usr/share/licenses/proxy-workbench/THIRD_PARTY_NOTICES.txt` |
| Android | In the app: **More → Help → Licenses**, and `assets/THIRD_PARTY_NOTICES.txt` in the APK |
| Python package | It brings no libraries. Each installed one keeps its license in its `*.dist-info` folder |
| Container | The libraries keep theirs in the same way, the programs of Debian in `/usr/share/doc/*/copyright`. The label `AGPL-3.0-only` of the image names only our program |
| Source archive | The texts that the builds use are in [packaging/licences](packaging/licences) |

[What you may do, where the source code is, and which license your contribution gets](docs/program/licences.md).

The signs of services such as YouTube or ChatGPT are drawn after Simple Icons (CC0-1.0) and LobeHub Icons (MIT): [service-icons.txt](packaging/licences/service-icons.txt). They belong to their owners.

The lists of servers and networks inside every package come from other people, under the MIT and the BSD-3-Clause license. Their owners stand in [seed_servers.json](proxy_workbench/unblock/seed_servers.json) and [whitelist_data.json](proxy_workbench/unblock/whitelist_data.json), and the app shows them with the terms. The networks of hosting companies in the second file come from [IPtoASN](https://iptoasn.com), which is in the public domain.

Two lists of names are not in any package. The program downloads them only when somebody switches them on, and keeps them on that computer. Ads and trackers: the unified list of [Steven Black](https://github.com/StevenBlack/hosts) in the [Hostlists Registry of AdGuard](https://github.com/AdguardTeam/HostlistsRegistry). Sites for adults, for the kids mode of the [VPN for the whole home](docs/start/home-gateway.md#kids-mode): the list `porn-only` of the same project. Steven Black gives both under the MIT license, and the [table of sources](https://github.com/StevenBlack/hosts#sources-of-hosts-data-unified-in-this-variant) of his project names the authors of the parts and their licenses.

Since 4.0.0 the Windows, macOS and Linux downloads also carry one separate program of other authors.

## Mihomo 1.19.36

| | |
| --- | --- |
| What it is | The network component. Proxy Workbench starts it as a process of its own and talks to it over a local port |
| Authors | [MetaCubeX and contributors](https://github.com/MetaCubeX/mihomo/tree/v1.19.36). They have no part in Proxy Workbench |
| License | GNU General Public License, version 3. The text is [here](native/android-vpn/LICENSE) and in `mihomo-LICENSE.txt` of each download |
| What is inside | The unmodified release archive for one system and processor, under its own name. Its SHA-256 is in [vpn-cores.json](proxy_workbench/vpn-cores.json) and in `mihomo-SOURCE.txt` |
| Complete source of exactly this version | [Tag v1.19.36](https://github.com/MetaCubeX/mihomo/tree/v1.19.36), commit `d3dadabf36a8bc9b957f3b023e2b41d47cc17cd0`, as an [archive](https://github.com/MetaCubeX/mihomo/archive/d3dadabf36a8bc9b957f3b023e2b41d47cc17cd0.tar.gz). The authors publish no checksum of a source archive. The commit identifies every file, and `go.sum` lists the libraries with their checksums |

[Where the files lie in each download](docs/development/vpn-distribution.md#inside-the-desktop-downloads). You may replace, remove or pass on Mihomo under its own license.

The libraries inside Mihomo and their licenses are in [packaging/licences/mihomo.txt](packaging/licences/mihomo.txt), and the app shows them after its own.

The Python package, the container image and the source archive contain no copy of Mihomo. The Android app includes Mihomo as a library: [its source and how to build it](docs/program/licences.md#source-code-of-the-parts-under-the-gpl).
