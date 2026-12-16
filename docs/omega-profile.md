# Export a local gateway to ZeroOmega

**Restoring a backup replaces the extension's options, including existing
profiles.** Use **Import/Export → Make backup** first and keep the original
in a private location. The command creates a new file only. It never opens
a browser, modifies extension settings or probes the port.

1. Check that your own HTTP gateway is running on **this computer** and
   confirm its current loopback port in Workbench. A port can change or be
   reused when a listener restarts.
2. Run the offline command below with that port. The example uses 8899.
3. In ZeroOmega, choose **Import/Export → Restore from file** and open the
   new `.bak` file only if you intend to replace your current settings.
   Select **Workbench** manually after the restore. Use the original backup
   to recover your previous options.

```sh
proxy-workbench omega-profile --port 8899 --output Workbench.bak --confirm-local
```

The output must be a new local file in an existing directory. On POSIX the
command creates it with owner-only permissions. The only endpoint is an
HTTP proxy on `127.0.0.1` with the confirmed port. HTTP and HTTPS use this
same listener. The profile exempts `127.0.0.1`, `::1` and `localhost`.
There is no password, token, automatic switching rule, PAC script or
remote subscription. If the gateway requires authentication, the file
cannot supply it. Do not put credentials in the command line.

## Format and verification

The file follows ZeroOmega's [schema 2 options](https://github.com/zero-peak/ZeroOmega/blob/v3.5.2/omega-target/src/default_options.coffee)
and [local backup format](https://github.com/zero-peak/ZeroOmega/blob/v3.5.2/omega-web/src/omega/controllers/io.coffee).
It is plain UTF-8 JSON with a single `+Workbench` entry of type
`FixedProfile`. The [restore implementation](https://github.com/zero-peak/ZeroOmega/blob/v3.5.2/omega-target/src/options.coffee#L341-L371)
checks the first character to identify JSON.

The integration test restored the generated backup using the official
[ZeroOmega v3.5.2 Chromium release](https://github.com/zero-peak/ZeroOmega/releases/tag/v3.5.2)
in a Node.js VM with in-memory storage. It checked the fixed profile's
HTTP, HTTPS and loopback decisions using the upstream
[profile matcher](https://github.com/zero-peak/ZeroOmega/blob/v3.5.2/omega-pac/test/profiles.coffee).
No real browser settings or traffic were involved. Other SwitchyOmega
versions and browser-specific behavior have not been tested.

With a local copy of that release's `chromium-release.zip` and Node.js 26
available, set `PROXY_WORKBENCH_TEST_ZEROOMEGA_ZIP` to the archive path
and run `python -m unittest tests.test_omega_profile139`. The test checks
the pinned archive digest before using the two parser bundles and performs
no download.
