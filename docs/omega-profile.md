# Export a local gateway to ZeroOmega

**Restore replaces the extension’s settings with a snapshot.** In ZeroOmega,
note which profile is active and choose **Import/Export → Make backup**.
Keep the original file in a private location for recovery. Changes made
after the snapshot will be lost on restore.

Check that your own HTTP gateway is running on **this computer** and confirm
its current loopback port in Workbench. A listener can change ports on restart.
The CLI examples use port 8899. The CLI writes a local file without checking
the port. Desktop checks the running listener before downloading the file.
Neither export modifies the extension.

## Download from Desktop

In the development checkout, start a checked personal HTTP gateway on
`127.0.0.1` without a listener password. Its upstream credentials stay
in Workbench. Keep the port private and use trusted HTTPS destinations.

1. Save your existing settings with **Import/Export → Make backup** in
   ZeroOmega. A standalone backup replaces all extension settings.
2. Open **Gateway → Developer tools**, select **ZeroOmega** and press
   **Download ZeroOmega backup**. Desktop selects the personal gateway.
   Check its port before confirming within 60 seconds. A gateway restart
   invalidates the confirmation even if the port number stayed the same.
3. Save `workbench-zeroomega.bak` privately. Use **Import/Export → Restore
   from file** in ZeroOmega and select **Workbench**. Localhost, `127.0.0.1`
   and `::1` bypass the profile. Check the current port again before use.
4. [Restore the original settings](#restore-your-previous-route) before stopping
   the gateway. To keep supported settings and add a single profile, use
   the [CLI merge](#add-a-gateway-to-your-existing-settings).

The download was exercised in Chrome and matched the CLI file byte for
byte. Both standalone and merged CLI files were restored in a disposable
Chrome for Testing profile.

## Add a gateway to your existing settings

Use a fresh backup from your own installation. The command reads the selected
file, keeps all supported options and profiles, and adds one profile in a
**new** file. The original stays untouched.

```sh
proxy-workbench omega-profile --port 8899 --confirm-local \
  --base-backup before.bak --profile-name "Workbench Local" --output after.bak
```

In ZeroOmega, choose **Import/Export → Restore from file** and open
`after.bak`. Select **Workbench Local** manually. The export leaves the
startup profile, quick switch list and existing route choices unchanged.
To [roll back](#restore-your-previous-route), use `before.bak` and reselect
your previous profile.

If the name already exists, the command stops without writing a file. Choose
another `--profile-name` or add `--on-conflict rename` to append the first
available number, starting at `2`. Workbench reports only the number. Names
default to `Workbench`. Use up to 64 characters including any suffix, start
with a letter or digit and use letters, digits, spaces, dots, underscores or
hyphens. Avoid trailing spaces. Names are compared without regard to case,
and `direct` and `system` are reserved.

### Supported snapshots

- Use local regular `.bak` files in existing directories. Links, URLs, network
  paths and parent traversal are refused. Input and output are limited to
  1 MiB each. Use a private destination. POSIX output permissions are owner-only.
- Supply plain UTF-8 schema 2 JSON with unique keys. The result can contain
  up to 256 named profiles. Existing fixed profiles can use HTTP, HTTPS,
  SOCKS4 or SOCKS5 endpoints and simple bypass patterns. Switch profiles can
  route host wildcards to a fixed profile or `direct`. Each bypass or rule
  list can contain up to 1,024 entries.
- Workbench accepts the standard options used by the default ZeroOmega
  snapshot. It rejects unsupported settings, credentials, scripts, remote
  lists, custom CSS and missing profile references. It never silently removes
  fields to make a file pass. If you see `invalid_or_unsupported_backup`,
  keep the original and add a fixed HTTP profile manually in ZeroOmega.
  Existing endpoints and rules can reveal private network details. Keep both
  files private and never put secrets in profile names or command arguments.

## Create a standalone backup

For a fresh setup, omit `--base-backup`. Restoring this file discards all
existing custom profiles and options. After restoring, select **Workbench**.

```sh
proxy-workbench omega-profile --port 8899 --output Workbench.bak --confirm-local
```

In either mode the new profile sends HTTP and HTTPS to the same HTTP
listener on `127.0.0.1` and exempts `127.0.0.1`, `::1` and `localhost`.
If the gateway requires authentication, this profile cannot supply it.

## Restore your previous route

1. Close tabs that should only use Workbench. Open **Import/Export → Restore
   from file** and choose your original backup.
2. Open the ZeroOmega toolbar menu and select your previous profile again.
   The backup saves profile definitions and startup preferences. The active
   choice is separate. Restoring while Workbench was selected switched
   Chrome to the system proxy in our test.
3. Check that the old profiles are present and that a destination you control
   follows the expected route. Then stop the Workbench gateway.

## Format and verification

The file follows ZeroOmega's [schema 2 options](https://github.com/zero-peak/ZeroOmega/blob/v3.5.2/omega-target/src/default_options.coffee)
and [local backup format](https://github.com/zero-peak/ZeroOmega/blob/v3.5.2/omega-web/src/omega/controllers/io.coffee).
The new entry has type `FixedProfile`. The [restore implementation](https://github.com/zero-peak/ZeroOmega/blob/v3.5.2/omega-target/src/options.coffee#L341-L371)
checks the first character to identify JSON.

We tested the official [ZeroOmega v3.5.2 Chromium release](https://github.com/zero-peak/ZeroOmega/releases/tag/v3.5.2)
in Chrome for Testing 156.0.8078.4 on macOS. The test used **Make backup**,
imported each CLI export with **Restore from file** and selected **Workbench**
in the extension menu. HTTP and HTTPS reached a local test endpoint through
a running Workbench gateway. Requests to `localhost`, `127.0.0.1` and `::1`
went directly to local servers. A second backup confirmed that the merge
kept both original profiles and their settings. After rollback, the exported
settings matched the original and the test browser used its previous direct
route again. This check covers local traffic only.

To repeat with Python Playwright, cryptography, IPv6 loopback and local copies
of Chrome for Testing and the release archive, run the following command.
The test checks the archive SHA-256 before extraction and loads the extension
in a temporary browser profile. It does not download any software.

```sh
PROXY_WORKBENCH_TEST_ZEROOMEGA_ZIP="/path/to/chromium-release.zip" \
PWB_EXTENSION_CHROMIUM="/path/to/chrome-for-testing" \
python -m unittest -v tests.test_omega216
```

For separate parser and [profile matcher](https://github.com/zero-peak/ZeroOmega/blob/v3.5.2/omega-pac/test/profiles.coffee)
checks, set the same ZIP variable and run
`python -m unittest tests.test_omega_profile139 tests.test_omega201` with
Node.js 26 available.
