# Third-Party Licenses (`native/ios-vpn`)

The iOS and iPadOS app source code in `native/ios-vpn/` is licensed under
`GPL-3.0-only WITH App-Store-exception` (see [LICENSE](LICENSE) and
[APP_STORE_EXCEPTION.md](APP_STORE_EXCEPTION.md)).

The packet tunnel extension links the following third-party open-source
components, pinned by version, commit, and SHA-256 checksum in
[deps.json](deps.json). Both licenses permit redistribution via the Apple App
Store without conflicting with `GPL-3.0-only WITH App-Store-exception`.

## 1. XTLS/libXray and XTLS/Xray-core

- **Repository:** `https://github.com/XTLS/libXray` (wrapping `https://github.com/XTLS/Xray-core`)
- **Pinned tag:** `v26.12.22`
- **Commit:** `6088b4e52f1e65f3e708c4db1ab9998d23fe2d2e`
- **License:** Mozilla Public License 2.0 (`MPL-2.0`)
- **Notice:** Source code of `libXray` and `Xray-core` is available from their
  upstream repositories under MPL-2.0. Any modifications to MPL-2.0 files must
  remain available under MPL-2.0.

## 2. heiher/hev-socks5-tunnel

- **Repository:** `https://github.com/heiher/hev-socks5-tunnel`
- **Pinned tag:** `2.21.0`
- **Commit:** `74a76b9eca60f34b72f333f8664d353a0c9adf20`
- **License:** MIT License (`MIT`)
- **Notice:** Copyright (c) hev (`r@hev.cc`). Includes bundled `lwIP`
  (BSD-3-Clause), `libyaml` (MIT), and `hev-task-system` (MIT) built statically
  inside `HevSocks5Tunnel.xcframework`.

## 3. Build-time tool: gomobile

- **Module:** `golang.org/x/mobile/cmd/gomobile`
- **Pinned version:** `v0.0.0-20261210021432-8278c22f72ca`
- **License:** BSD 3-Clause (`BSD-3-Clause`)
- **Notice:** Used at build time only to generate `LibXray.xcframework`.
