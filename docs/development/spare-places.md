# Spare places for new versions

[Русский](spare-places.ru.md)

Where GitHub is closed, a person can let the app ask other places about a new version. This page is for whoever fills these places. For people it is described in [Pass the app on without internet](../start/without-internet.md#backup-places-on-desktop-and-android).

**The workflow is switched off.** [`spare-places.yml`](../../.github/workflows/spare-places.yml) does nothing until the repository variable `SPARE_PLACES` is `on`. That is a decision of the owner of the project, because of the key.

## What the owner agrees to

The note about a new version and the beginning of the `.pwpack` file are signed with `LIST_SIGNING_KEY`. Robots already sign the lists of servers with it, and every installed app knows its public half. So no new key is needed.

The other side: whoever stole this key could until now only make a false list of servers. With the spare places he could also offer a false program to people who have switched them on, for as long as GitHub does not answer them. On Android the certificate of the app still stops that. On a computer nothing else would.

What limits it:

- The text of each signature begins with its own purpose. A list never passes for a program, and the other way round.
- One step of one job sees the key. That job may not write into the repository, and the jobs that write never see the key.
- That job does not trust the others. It asks GitHub for the newest release itself and compares every checksum with the attested files.
- The places are asked only after a yes, and only while GitHub is silent.

A separate key would be safer. Its public half would have to be in the apps first, so it would work from the version after that.

## Switch it on

1. Set the variable: **Settings → Secrets and variables → Actions → Variables**, name `SPARE_PLACES`, value `on`.
2. Start **Spare places** by hand once, or wait for the next run. It runs after every release and every six hours.
3. Look at the last job, `read`. It takes the note and every file from outside, without any right, as an app does.
4. Remove the paragraph that begins with “For now updates are only on GitHub” from the guides about [backup places](../start/without-internet.md#backup-places-on-desktop-and-android) and [updates](../program/auto-update.md#what-happens), in all languages. In the same guide say where to get the `.pwpack` file, in the place of “For now the project does not publish such a file”.

Remove the variable to switch it off. The apps then find the last note until the branch `spare` is deleted.

## What is stored where

| Place | What it has |
| --- | --- |
| Branch `spare` on GitHub | One commit: the signed `updates.json`, `SHA256SUMS`, the beginning of the `.pwpack` file and the list of servers that belongs to it |
| `refs/spare/files` | The files of the newest release, those for computers in pieces of 16 MiB. A name outside of the branches, so nobody gets them with a clone |
| jsDelivr | Only the note, out of the branch. It takes no file above 20 MB and does not want to be a store of files |
| proxyworkbench.com | Nothing yet. The apps ask it, and it has no such page |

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
