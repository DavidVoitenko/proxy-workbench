# System proxy preview and recovery model

**The command only previews a proposed configuration.** It does not read
system proxy settings, check a gateway, run a configuration tool or write
anything to the operating system. There is no live switch, tray indicator,
startup task, GUI action or API endpoint in this build.

```sh
python -m proxy_workbench.system_proxy --dry-run --platform macos --port 8899
python -m proxy_workbench.system_proxy --dry-run --platform windows --port 8899
```

The preview shows HTTP and HTTPS routes to `127.0.0.1` on the selected
port. It describes only the fields the model would own. A system proxy
preference cannot force every application to use that route. No TLS
certificates, interception rules, VPN routes or LAN listeners are involved.

## Contract for a future desktop integration

- The macOS model covers the web and secure web proxy keys on one specific
  network service. Other services have distinct identities. See Apple's
  [proxy settings guide](https://support.apple.com/guide/mac-help/change-proxy-settings-on-mac-mchlp2591/mac).
- The Windows model represents one user's manual proxy settings for one
  connection. It accepts a single host and port or separate HTTP and HTTPS
  entries. It does not implement native [WinINet connection options](https://learn.microsoft.com/en-us/windows/win32/api/wininet/ns-wininet-internet_per_conn_optiona).
- A trusted adapter must provide the exact owned fields, including omitted
  keys, a stable scope and explicit policy, PAC, auto-discovery and proxy
  authentication flags. Active automatic modes, managed configurations,
  authentication, unknown flags and unrecognized values block the operation.
  Exclusions, other protocols and unrelated settings stay outside the write
  set. The adapter must reject any configuration it cannot preserve exactly.
- The adapter must compare the original fields, scope and flags atomically
  with the write, preserve other changes and make the result visible for
  verification. A separate read followed by an unconditional write is
  insufficient. Neither platform has a verified native implementation here.
- The desktop host must obtain explicit consent for each session. The
  trusted gateway owner must supply a bounded, fresh observation of the
  actual loopback listener, its instance identity, pool type, authentication
  requirement and current availability. Personal proxies are the default.
  Public pools require separate consent after a warning that their operators
  may observe unencrypted traffic. A port number alone proves none of this.

## Recovery procedure for the injected model

1. Use one stable private local directory per user for the session lock and
   `system-proxy-recovery.json`. Check for a pending journal before offering
   another session. The blocking `Switch.run` method holds the lock from
   preflight through restoration.
2. Before any change, the model writes, flushes and rereads the journal.
   It contains the previous manual fields, platform, port, a scope digest
   and a checksum. The checksum detects corruption. It cannot authenticate
   edits by someone with write access. Keep the directory private.
3. Signal the stop event on shutdown and wait for restoration. The model
   also checks the gateway after installation and after each one-second
   wait. An empty pool, failed check or replacement gateway ends the session.
4. After a crash, offer recovery to the user. On explicit acceptance call
   `Switch.recover(confirmed=True)` with the original scope and adapter.
   Recovery works without a running gateway. It restores only a route that
   still matches the proposed fields. If the original settings are already
   present, recovery just verifies them and retires the journal.
5. On a conflict, damaged journal, unsupported mode or unverified restore,
   preserve the journal for review. Do not retry with a forced write.
   Review the affected service or connection with the user or administrator.
   External edits to unrelated fields survive restoration.

## Verification scope

Run `python -m unittest tests.test_system_proxy`. Tests use injected fake
operations, synthetic gateway observations and temporary files under the
offline guard. A disposable Python child exits abruptly at a simulated
commit boundary for each platform. The parent then verifies recovery.
These checks do not establish native OS compatibility, durable settings
notification, power-loss behavior or automatic recovery on desktop startup.
