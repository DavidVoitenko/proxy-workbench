# Programs of others in the downloads

Proxy Workbench itself is under the [MIT License](LICENSE). Since 4.0.0 its Windows, macOS and Linux downloads also carry one separate program of other authors.

## Mihomo 1.19.35

| | |
| --- | --- |
| What it is | The network component. Proxy Workbench starts it as a process of its own and talks to it over a local port |
| Authors | [MetaCubeX and contributors](https://github.com/MetaCubeX/mihomo/tree/v1.19.35). They have no part in Proxy Workbench |
| Licence | GNU General Public License, version 3. The text is [here](native/android-vpn/LICENSE) and in `mihomo-LICENSE.txt` of each download |
| What is inside | The unmodified release archive for one system and processor, under its own name. Its SHA-256 is in [vpn-cores.json](proxy_workbench/vpn-cores.json) and in `mihomo-SOURCE.txt` |
| Complete source of exactly this version | [Tag v1.19.35](https://github.com/MetaCubeX/mihomo/tree/v1.19.35), commit `af0c8cd6fe314e01cad8bb6bfbe3df717262a1a0`, as an [archive](https://github.com/MetaCubeX/mihomo/archive/af0c8cd6fe314e01cad8bb6bfbe3df717262a1a0.tar.gz). The authors publish no checksum of a source archive. The commit identifies every file, and `go.sum` lists the libraries with their checksums |

[Where the files lie in each download](docs/vpn-distribution.md#inside-the-desktop-downloads). You may replace, remove or pass on Mihomo under its own licence.

The Python package, the container image and the source archive contain no copy of Mihomo. The Android app is a work of its own that includes Mihomo as a library: [its notices and source](native/android-vpn/README.md).
