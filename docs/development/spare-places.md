# Spare places for new versions

[Русский](spare-places.ru.md)

Where GitHub is closed, a person can let the app ask other places about a new version. This page is for whoever fills these places. For people it is described in [Pass the app on without internet](../start/without-internet.md#backup-places-on-desktop-and-android).

**The workflow is switched off until enabled.** [`spare-places.yml`](../../.github/workflows/spare-places.yml) does nothing until the repository variable `SPARE_PLACES` is `on` and the dedicated signing key is configured.

## Separate signing key

The note about a new version (`updates.json`) and the beginning of the `.pwpack` file (`one/head`) are signed with a **dedicated Ed25519 key** stored in the GitHub Actions secret `SPARE_SIGNING_KEY`, completely separate from `LIST_SIGNING_KEY` (which signs server lists).

Two public halves (active and backup) are hardcoded in both clients:

- Python / desktop: `KEYS` in `proxy_workbench/delivery/spare_note.py`
- Android: `KEYS` in `native/android-vpn/src/update/SpareNote.java`

Key separation guarantees:

- A signature made with `LIST_SIGNING_KEY` is never accepted for an update note or `.pwpack` head.
- A signature made with `SPARE_SIGNING_KEY` is never accepted for a server list.
- Each signature begins with its own purpose string.
- Only the signing step of the `sign` job sees `SPARE_SIGNING_KEY`, and that step has no `GH_TOKEN`. The `sign` job itself has read-only permissions (`contents: read`, `attestations: read`), and the jobs that write (`store`, `publish`) never see the key.
- The `sign` job asks GitHub for the newest release itself and compares every checksum with the attested files.
- Spare places are asked only after a yes, and only while GitHub is silent.
- Monotonic `made` timestamps and withdrawal lists stop replayed older notes and keep withdrawn versions hidden even when another mirror lags behind.

Until the real public halves are embedded, the source keeps clear placeholders (`UNSET_SPARE_KEY_PRIMARY`, `UNSET_SPARE_KEY_BACKUP`). Unconfigured builds honestly tell the user that updates are only on GitHub for now, and [`.github/workflows/release.yml`](../../.github/workflows/release.yml) refuses to release while placeholders remain (`python packaging/spare_key.py --check`).

## Generate the key and switch it on

1. Run the coordinator command once (with a backup path **outside** the repository):

   ```sh
   python packaging/spare_key.py --backup-key /path/outside/repo/spare-backup.key
   ```

   This generates two Ed25519 key pairs in memory, pipes the active private seed directly to `gh secret set SPARE_SIGNING_KEY` via stdin, writes the backup private seed (`0600`) to `--backup-key`, and embeds both public halves in `spare_note.py` and `SpareNote.java`. Private material is never printed, logged, placed in command arguments or written into the repository.

2. Commit the updated public halves and cut release 4.8.0 (the release job verifies `python packaging/spare_key.py --check`).
3. Set the repository variable: **Settings → Secrets and variables → Actions → Variables**, name `SPARE_PLACES`, value `on`.
4. Start **Spare places** by hand once, or wait for the next run. It runs after every release and every six hours.
5. Check the last job, `read`. It fetches the note and every file from outside, without permissions, as an app does.

Remove the variable `SPARE_PLACES` to switch it off. Apps keep seeing the last note until the branch `spare` is deleted.

## What is stored where

| Place | What it has |
| --- | --- |
| Branch `spare` on GitHub | One commit: the signed `updates.json`, `SHA256SUMS`, the beginning of the `.pwpack` file (`one/head`) and the server list (`one/fresh.txt`) that belongs to it |
| `refs/spare/files` | The files of the newest release, those for computers in pieces of 16 MiB. A name outside of branches, so nobody gets them with a clone |
| jsDelivr | Only the note, out of the branch. It takes no file above 20 MB and does not want to be a store of files |

`proxyworkbench.com` is intentionally **not** in the list of update spare places: GitHub Pages builds directly from `main:docs/`, and `spare-places.yml` must not write to `main` or request Pages publishing permissions. `proxyworkbench.com` continues to serve server lists and diagnostics only.

GitHub refuses a file of more than 100 MiB in a commit, so the installers of 73 to 131 MB are cut. The phone gets its file whole.

## Take a version back

Stop it on GitHub as always: put the line for a stop into the text of the release, or make an earlier release the latest one. Then start **Spare places** by hand. The new note names the version as withdrawn and offers nothing, or the earlier version. Apps remember that, also when another place is still behind.

## The file without internet

The branch has only its beginning, `one/head`, and `one/fresh.txt`. The installers follow in the order of their names:

```sh
cat one/head one/fresh.txt proxy-workbench-VERSION-linux-arm64.AppImage proxy-workbench-VERSION-linux-x86_64.AppImage \
  proxy-workbench-VERSION-macos-arm64.dmg proxy-workbench-VERSION-macos-x86_64.dmg proxy-workbench-VERSION-windows-x64-setup.exe \
  workbench-vpn-VERSION-android-*.apk > proxy-workbench-VERSION.pwpack
python -m proxy_workbench.delivery.offline_pack verify proxy-workbench-VERSION.pwpack
```

The second command says whether the order was right. The app does the same with one command, which also takes the installers from GitHub:

```sh
python -m proxy_workbench.delivery.offline_pack make --output proxy-workbench.pwpack --allow-network
```

## Check it without publishing

[`spare-check.yml`](../../.github/workflows/spare-check.yml) builds an app with an older number and lets it update itself to the newest release while GitHub is closed for it, on Windows, macOS and Linux. Its key lives for one run, and its spare places are names that lead to the machine itself. [`spare-check-phone.yml`](../../.github/workflows/spare-check-phone.yml) does the same with the Android app in an emulator.
