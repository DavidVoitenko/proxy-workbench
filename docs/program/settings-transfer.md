# Encrypted transfer of settings and saved views

Use this optional Python command to move one Workbench export at a time.
It works offline. It never opens a running Workbench instance, starts a check
or applies changes to your settings. To combine saved views from two
computers, use the selective merge below.

## On the first computer

1. Open **Help → Settings Management** and choose **Save settings to a file**
   or **Export saved views**. Use both buttons for two separate files.
2. Review the JSON in a private folder. Check settings may include source
   URLs, proxy addresses, targets and denylist entries. Views include names
   and filters. Keep passwords and private subscription links out of these
   fields. The command rejects recognizable credentials and token patterns,
   but cannot identify every secret in free text or URL paths.
3. From that folder, in a Python environment with Proxy Workbench installed,
   run the command for your export.

   ```sh
   python -m proxy_workbench.settings_transfer encrypt proxy-workbench-settings.json settings.pwsettings
   python -m proxy_workbench.settings_transfer encrypt proxy-workbench-saved-views.json views.pwsettings
   ```

4. Enter a passphrase of 12 to 1,024 characters twice at the hidden terminal
   prompts. Keep the passphrase separate from the encrypted file. There is
   no password recovery. Transfer only the encrypted files.

The installed command `proxy-workbench settings-transfer` accepts the same
arguments as `python -m proxy_workbench.settings_transfer`. The desktop
also supports a direct preview of an encrypted views export. Open
**Results → Manage views → Import from encrypted file**. Choose the file,
enter its passphrase, then preview and select the views to add. After
changing the selection, refresh the preview before applying. Closing
the panel clears both inputs. A settings export cannot be used here.

## Combine saved views on the second computer

The merge keeps existing views, settings and passwords. It adds only the
selected views from the encrypted file. The preview lists each selected
view's number in the source file, its name, its proposed local name and
whether it will be added or skipped. It never displays filter values.

- If the same name, filters and columns already exist, the view is skipped.
- If the name matches but the filters or columns differ, the incoming view
  gets the next available suffix, such as `Office (2)`. A matching numbered
  copy is recognized on subsequent imports.
- Review the preview again after changing the selection. Confirmation is
  tied to the encrypted file, selection and local views. If another change
  invalidates the preview, the local edit stays in place. A failed atomic
  write leaves the previous views file available.

Names may include punctuation, brackets and slashes. For example,
`Europe / Asia [QA]` and `<b>Omitted</b>` remain literal text. The merge
rejects control characters, address-like names, links, login patterns and
the transfer passphrase. Use a space after a colon to avoid a label that
looks like a host and port or a login and password. Avoid sensitive names.
A preview displays names, and no check can identify every secret in a label.
For a merge, leave search
text, tags and references to device-specific collections empty. The whole
incoming export must meet these rules, including unselected views. No proxy
lists, provider credentials or collection contents are merged.

### Make a separate combined JSON file

Export the second computer's saved views as `local-views.json`. In a private
folder run

```sh
python -m proxy_workbench.settings_transfer merge-views views.pwsettings merged-views.json --local local-views.json --select 1,3
```

The example selects the first and third incoming views. Omit `--select` to
review all of them. The local export must also meet the merge rules. Enter
the passphrase at the hidden prompt. Review the proposed additions, numbered
copies and skips. Type `MERGE` to accept, or press Enter to cancel. A changed
input or an existing output prevents publication. Neither input changes.

The CLI operates in a temporary workspace. The combined JSON is plain text.
Use **Help → Settings Management → Import settings or views** to inspect and
apply that file to the destination. If the destination changed in the
meantime, review the new preview carefully. Transfer only encrypted files.

## Restore a single export on the second computer

```sh
python -m proxy_workbench.settings_transfer decrypt settings.pwsettings restored-settings.json
python -m proxy_workbench.settings_transfer decrypt views.pwsettings restored-views.json
```

Open **Help → Settings Management → Import settings or views**. Choose each
restored JSON file and review the preview before applying it. The original
and restored JSON files remain in plain text. Keep them private.

## Keeping provider access private

Reconnect Webshare and Proxy-Cheap on the destination computer. Keep API keys,
API secrets, subscription links and downloaded personal proxy lists out of
settings and view filters. To move a personal [export template](../proxies/export-templates.md),
use **Download template as JSON** and **Load template** in **My proxies**.
A downloaded list can contain readable passwords even when they are percent-encoded.

Before encryption and again after decryption the command checks embedded JSON,
nested URLs, header values and common proxy login formats. Unknown headers with
literal values, duplicate JSON members and excessive URL encoding can stop a
transfer. If the check fails, no new output is published. Review the original
in private, remove sensitive values and export again.

SQLite backups are separate. A backup stops when it detects plaintext credentials
and leaves the original rows in place. Stored references can be copied, but the
destination still needs access to the corresponding secrets.

## Compatibility and errors

- Input must be a regular file. Use a new output name outside the application
  data folder. The output folder must support hard links. The command publishes
  each completed file without overwriting an existing file.
- The limit is 8 MiB per JSON file. Supported exports are complete settings
  version 3 with standard target fields and built-in source formats, and saved
  views version 1. A token-shaped identifier or a search longer than 100
  characters may need editing before a new export. Raw data files, backups,
  personal vaults, credentials and unsupported versions are outside this format.
- Transfer format version 1 uses the project's scrypt and AES-256-GCM routines
  with a fresh salt and nonce. A wrong passphrase or a failed integrity check
  stops decryption before the output is created. Both directions validate the
  JSON using the Workbench import preview in an empty temporary workspace.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
