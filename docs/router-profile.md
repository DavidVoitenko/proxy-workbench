# A small OpenClash profile from a personal export

Use this offline export for an OpenClash installation that accepts the
Mihomo rule-mode profile produced by Workbench. **Compatibility is checked
at the file-structure level only.** The tests use synthetic Workbench data.
They do not run OpenClash, validate router firmware or test a live connection.
Workbench creates a static local file. It cannot install it, update a
subscription, change a router setting or contact a proxy.

## Save directly from VPN setup

1. In **My proxies**, check your own accesses with the same profile.
   In **VPN setup**, choose the eligible personal exits. Set the destination
   restrictions or exact site-to-country assignments you want to keep.
   An application list cannot be exported to this router format. Clear it
   only if you intend to use a profile without application restrictions.
2. Open **Router profile (OpenClash)**. Set the number of exits (1–30)
   and the UTF-8 byte limit (1–262144). The defaults are 8 and 65536.
   The router action always produces a Clash file, independently of
   the device format selector.
3. Confirm ownership. The router has its own password checkbox, initially
   off. If you choose it, confirm that you accept plaintext credentials.
   Otherwise add the credentials for protected accounts on the router.
4. Choose **Save OpenClash profile**. Review the retained count, byte
   size and any omitted entries before confirming the download of
   `openclash.yaml`. Cancel to change the selection or limits. The
   original selection and saved accounts remain unchanged.

If a manual group fits, all selected exits stay in the file. If either
limit forces a reduction, Workbench ranks the selected entries by saved
success rate, average latency, number of checks and recency. A complete
tie keeps your selection order. The highest-ranked prefix that fits is
kept. Files still use canonical identifier order, so the first entry
need not be the highest-ranked one. If the results cannot be compared,
repeat the checks with a common profile or choose fewer entries.

Exact site permissions and the final rejection stay in restricted
profiles. With country assignments the whole mapping must fit. Workbench
refuses the export if it would need to remove or reassign a pinned exit.

## Prepare a source file for the command line

1. In **My proxies**, check your own accesses using the same profile.
2. In **VPN setup**, select the ones you approve. Enter the number you
   want to keep and choose **Keep the best selected exits**. Workbench
   compares the saved success rate and latency, then the number and
   recency of observations. Review the resulting selection.
3. Save a [personal Clash device profile](vpn-devices.md). Keep your
   intended destination restrictions in the source profile. Review the
   endpoints and the exact site rules before confirming ownership.

The file contains no check history. The command can verify structure,
but cannot establish ownership, detect an unreported credential rotation
or measure availability. Use a fresh, reviewed export that you control.
Never use a third-party subscription or paste credentials into the command.

## Save a new file from the command line

```sh
python -m proxy_workbench.router_profile \
  --input personal-device.yaml --output openclash.yaml \
  --max-exits 8 --max-bytes 65536 --confirm-owner
```

The example shows the default limits. `--max-exits` accepts 1–30 and
`--max-bytes` accepts 1–262144, counting actual UTF-8 bytes including
the final newline. The result reports the original and retained counts,
the file size and whether credentials were included. It omits endpoints,
site names, paths, usernames and passwords. The input file stays unchanged.
The output must be a new local file in an existing directory. Protect
the destination directory even when the file contains no passwords.

By default, the command removes usernames and passwords from every retained
entry. Authenticated proxies then need their credentials on the device.
Only if you have reviewed a private file that already contains credentials
and accept a plaintext copy, supply both `--include-credentials` and
`--confirm-credentials`. On POSIX, the source must then belong to you
and deny group and other access. New files are created with mode `0600`
on POSIX. Protect files with an owner-only ACL on Windows.

## How the command-line limits apply

- A manual `Personal` group keeps a prefix of the original selector,
  including its default exit. The command removes trailing exits until
  both limits fit. Workbench orders exported members by identifier.
  Use the selection step above for quality ranking.
- A country-routed profile binds each site to an individual exit. If
  keeping every assignment would exceed either limit, the command returns
  `pinned_routes_exceed_limit` and publishes no file. Review a smaller
  selection and its rules in Workbench before exporting again.
- A single member and its rules must fit. A manual profile that cannot
  fit returns `profile_too_large`. Existing files are never replaced.

The input must be a Workbench Clash export in JSON syntax, which is also
valid YAML. Arbitrary YAML, remote providers, controllers, automatic tests
and unsupported fields are rejected. The output preserves the UDP refusal,
TLS verification, original rule order, exact destination assignments and
final action. A restricted profile keeps its final rejection, including
when its allow list is empty. The tool does not generate formats for
Passwall2, HomeProxy or Podkop.
