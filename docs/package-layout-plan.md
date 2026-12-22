# Package layout: moving one group at a time

This is a proposal, not a change to the runtime or a release. At commit
`01d41a7`, 741 Python files sit directly under `proxy_workbench/` and
2,257 directly under `tests/`. Count tracked paths, not generated build trees.

## Order and scope

1. Pilot: group the six `scrapoxy_*.py` implementations (group, import,
   inventory, port, profiles, saved) under `proxy_workbench/scrapoxy/`.
   GUI panels and the personal workspace are the outside application consumers.
   Keep the old dotted module names importable, including private attributes
   used in tests; aliases should refer to the same module object. Avoid naming
   a module simply `import.py`. Do not change routing, storage or UI behavior.
2. Select **one** subsequent group by its dependency graph and open PRs, not
   simply by prefix. Prefix counts for sizing: source 15, export 15, target
   14, ssh 13, provider 22, corporate 18. Inspect import cycles, dynamic
   imports and data dependencies before proposing a package for any of these.
3. Defer the central groups: desktop 23, gui 31, api 32, personal 30, vpn
   75. Gateway and proxybroker also expose flat module names. If a folder
   replaces an entry module, preserve its public names in the package and
   preserve existing module launch commands with an appropriate entry point.

Check outstanding contributor diffs first. At this snapshot, review #85,
#88, #89, #93, #95, #99, #101 and #103 before merging a pilot. #89 touches
pyproject.toml; reconcile its change, do not overwrite it. Keep the pilot in
draft until contributor changes are settled and the owner reviews it.
Update any open beginner issue pointing at a moved file at merge time.

## Compatibility checklist for each group

- Trace imports, mocks/patch targets, generated source links, docs, console
  scripts and module invocations. Check desktop autostart, Compose gateway
  and health commands and the MCP status entry point. A source-tree import
  is not proof the installed wheel contains a module.
- Audit paths derived from `__file__` before moving modules. Examples include
  paths.PACKAGE, apiv1, source_catalog, servicecatalog, exit_regions,
  vpn_distribution, wireguard_port_guard, profile_gallery, gallery_git,
  gallery_repository, signed_gallery, pipx_update, desktop, mcp_browser_use,
  mcp_playwright_windows, device_bundle modules, change_monitor_compose and
  allowlist_from_usage_linux. Keep public assets at their documented paths.
- Setuptools lists packages explicitly. The Docker COPY and .dockerignore,
  asset-wheel builder and OpenWrt staging copy only flat Python modules.
  Inspect the wheel verifier's required files and stale-file allowlist,
  Windows embedded inputs, PyInstaller spec hidden imports, portable ZIP
  source allowlist, Linux portable manifest and gallery_repository._MODULES.
  Add only intended files; do not broaden security-sensitive lists to all
  nested Python files. Verify a built wheel and its installed imports, staged
  Docker/OpenWrt inputs and both complete and deliberately incomplete bundles.
- **Rollback integrity is a release gate.** pipx_update._launcher fingerprints
  top-level Python modules only. If implementations move, preserve coverage
  of the exact shipped implementation names, retain compatibility with older
  flat installs and verify that changing a nested module is detected. Do not
  leave flat shims in the fingerprint while omitting the imported code.
- Update embedded and wheel test fixtures (test_embedded176 and
  test_wheel_tools131) and audit other tests that stage a flat checkout.
  Exercise old/new imports, CLI entry points and tests from built artifacts.
  Do not publish a release or change the version as part of a move.

## Tests have their own migration

Leave test paths and historical names alone in the pilot. 1,338 flat Python
test filenames end in digits. Renaming them as a batch would invalidate
links, shard histories and review context without validating the source move.
For a future test group, keep unittest discovery working (including package
markers for nested tests), compare discovered test IDs/counts on both sides
and update CI selectors and contributor instructions in the same change.
