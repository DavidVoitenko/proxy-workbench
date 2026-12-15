# Offline kit for another computer

Use the offline kit to move the [pinned mihomo core](vpn-distribution.md) to a computer without internet access. Copy the kit folder to a USB stick or another local medium. The kit contains exact copies of the official release archives you already downloaded, plus one text listing. Workbench checks the kit against the release manifest packaged with Workbench on each computer. It downloads nothing, runs nothing and repacks nothing.

## What the kit contains

```text
my-kit/
├── OFFLINE-KIT.txt
├── mihomo-linux-amd64-v1.19.35.gz
└── mihomo-windows-amd64-v1.19.35.zip
```

- Archives use the official file names from [`vpn-cores.json`](../proxy_workbench/vpn-cores.json). Only the current pinned version and these platforms are allowed: `darwin-arm64`, `darwin-amd64`, `linux-arm64`, `linux-amd64`, `windows-arm64`, `windows-amd64`. Each platform can appear once.
- `OFFLINE-KIT.txt` records each archive's platform, size, archive SHA-256 and program SHA-256, plus its official download link. It also links to the source code at the exact tag and to the [upstream license](https://github.com/MetaCubeX/mihomo/blob/v1.19.35/LICENSE) (GNU GPL v3). The text has no dates, local paths or user data.
- The kit never contains configuration, profiles, subscriptions, servers, passwords, keys, logs, the Workbench data folder or an unpacked program. The original archives stay byte-for-byte unchanged. Workbench does not repackage the core into its installer or ZIP.

mihomo is a separate project. Its authors distribute the archives under their license. If you give a kit to someone else, you share these unmodified archives and the license obligations that come with them. The listing points to the matching source code. Bring that source along as well if the other person can't reach it.

## Create

Give the kit a new folder name. Pass the archives you downloaded earlier. Their file names don't matter. Each file is identified only by its exact size and SHA-256 in the packaged manifest. The program inside each archive is also checked before anything is written.

```sh
python -m proxy_workbench.offline_kit create --kit ./my-kit ./downloads/mihomo-linux-amd64-v1.19.35.gz
```

The command refuses an existing path (`kit_exists`) and never overwrites it. It also refuses unknown or changed files (`archive_mismatch`, `binary_mismatch`) and two archives for the same platform (`duplicate_platform`). It refuses links and paths with `..` as well (`unsafe_path`). If writing fails, the command removes only the files it created, then removes the folder if it is empty.

## Verify and install on the other computer

The other computer needs the same Workbench release, because the trusted hashes come from its packaged manifest.

```sh
python -m proxy_workbench.offline_kit verify --kit /Volumes/USB/my-kit
python -m proxy_workbench.offline_kit install --kit /Volumes/USB/my-kit --data ./data
```

`verify` accepts a folder only when all of these are true:

- the kit itself is a real folder reached without links;
- every entry is `OFFLINE-KIT.txt` or the official name of a current archive. Anything else is refused, including subfolders, links, hard links, renamed archives, `.DS_Store` and stray `.exe` files (`unexpected_file`, `unsafe_path`);
- the size and SHA-256 of each archive and of the program inside it match the packaged manifest (`archive_mismatch`, `binary_mismatch`, `invalid_archive`). The hashes in the listing are never used for this check;
- the listing is byte-for-byte the text Workbench would write for those archives (`listing_mismatch`, `listing_missing`). An edited link or hash is refused;
- the kit holds at least one archive (`empty_kit`), and the folder didn't change during the check (`changed_file`).

`install` runs the same checks first. It then gives this computer's archive to `vpn_distribution.install`, which checks it again and installs it into private storage. If the kit has no archive for this computer, the result is `platform_not_in_kit`. Installation never runs the core. Use `python -m proxy_workbench.vpn_distribution --data ./data --status` to check the result.

Each command prints JSON without paths or local names. The exit code is 0 on success, 1 for a refusal and 2 for invalid arguments. From Python, `create(kit, archives)`, `verify(kit)` and `install(kit, data)` return the same summary or raise `vpn_exits.VpnError`.

## Limits

The checks cover file names, types, sizes and hashes. They don't cover Windows alternate data streams or folder ACLs. Copy the kit with an ordinary file copy. Archive tools and sync clients can add extra files.
