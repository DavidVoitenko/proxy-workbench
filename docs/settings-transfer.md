# Encrypted transfer of settings and saved views

Use this optional Python command to move one Workbench export at a time.
It works offline. It never opens a running Workbench instance, starts a check
or applies changes to your settings.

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

## On the second computer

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
settings and view filters. To move a personal [export template](export-templates.md),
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
