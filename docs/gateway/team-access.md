# Guest access to collections and pools

[Русский](team-access.ru.md)

The owner runs `team-access` from the command line, pointing `--data` at the Workbench data folder. There is no desktop or web button for it. Each guest is issued a separate read-only API v1 key. In the examples, replace the paths and identifiers with your own.

## 1. Preview the selection

```sh
python -m proxy_workbench team-access preview \
  --data /path/to/data --guest Alice \
  --collection public-base --pool main-pool \
  --ttl-seconds 86400 --rate-limit-requests 60 \
  --rate-limit-window 60 --max-concurrency 2
```

Select at least one public collection or pool. You can repeat `--collection` and `--pool` (up to 64 of each). If you use both options, include the base collection of each pool. The program refuses to issue a key for an empty selection, wildcards (`*`, `**`, `all`, `%`, `?`), private or archived collections, personal access or addresses that contain credentials.

The program opens the database in read-only mode. In the JSON response, `objects` lists IDs, revisions (`revision` for collections, `collection_revision` for pools) and member counts. `permissions` lists the guest’s permissions, `scope` defines the scope, `scope_revision` contains a hash of the scope state (membership, revisions and pool settings) and `confirm` holds the confirmation code. The program omits collection names and policy contents. During both preview and issuance, it checks the operations allowed for guests against the route table without sending requests to the server. A mismatch blocks issuance with the code `server_scope_violation`.

| Option | Allowed value | Default |
| --- | --- | --- |
| `--guest` | 1–48 characters (at least one letter or digit): letters, digits, space, dot, hyphen, underscore; no secret-like words or path characters | Required |
| `--ttl-seconds` | 60–2592000 seconds | 86400 |
| `--rate-limit-requests` | 1–600 requests per window | 60 |
| `--rate-limit-window` | 1–3600 seconds | 60 |
| `--max-concurrency` | 1–16 simultaneous requests | 2 |

## 2. Save the key once

Pass the `confirm` value from the preview, repeating the same selection. In the example, the limit options match the defaults, so they are not repeated.

```sh
python -m proxy_workbench team-access issue \
  --data /path/to/data --guest Alice \
  --collection public-base --pool main-pool \
  --confirm CONFIRM_HEX --secret-out /secure/alice-key.json
```

For `--secret-out`, specify a new local file outside the data folder and all its subfolders. The parent folder must already exist. On macOS and Linux, choose a folder you own where the group and other users have no write permission. The file gets permissions `0600`. Windows requires a file system that supports access control lists (ACLs). The program sets and verifies a protected ACL that grants access only to the current user.

The private JSON file stores the secret in the `secret` field. The program never prints it to the console or writes it to the audit log. Other connections cannot use the key until the program has written, synced and verified the file. On error, the program rolls back the transaction, including the key and the audit entry. If someone replaces the file, the program leaves the replacement untouched. A crash may leave a file containing an invalid key. Check the status with `list`.

The confirmation is tied to the data folder, the guest, the selected objects, their membership and revisions, the limits and the history of keys issued. If any of these change, run the preview again. Each guest can have only one active key at a time (both `preview` and `issue` refuse if an active key already exists). Reusing the same confirmation while the key is not revoked returns `already_issued` without creating another record or recovering a lost secret. If the key has already been revoked, reusing it returns `confirmation_already_used`. If you lose the file, revoke the key and issue a new one with a fresh confirmation.

## 3. Use API v1

The guest passes the secret in the `Authorization: Bearer <secret>` header. Only the following `GET` requests within the selected objects are available.

| Permissions | Routes |
| --- | --- |
| `collections.read` | `/v1/collections`, `/v1/collections/{id}`, `/v1/collections/{id}/members` |
| `read.results` | `/v1/results`, `/v1/results/random`, `/v1/results/top` |
| `pools.read` | `/v1/pools`, `/v1/pools/{id}`, `/v1/pools/{id}/status`, `/v1/pools/{id}/members` |

Selecting a collection grants the first two permissions. Selecting a pool grants only the third. Guests cannot change data, lease addresses, export data, start checks, query arbitrary IDs, perform administrative operations or access personal data.

For each request, the server checks permissions and membership of the selected objects in a single database snapshot. It blocks reads if membership, revisions or settings change, if a collection becomes private or archived, or if personal access is added. For published results, the server also checks each row against the current collection membership. To allow access to the updated membership, revoke the old key and confirm the selection again.

For collection or pool IDs in the URL path outside the guest’s scope, the server returns HTTP 404. On `/v1/results` routes, rows from other collections are excluded rather than returning 404. The server returns 403 for a forbidden operation or a change in membership, 429 if the guest exceeds a request or concurrency limit, and 401 if the key has expired, been revoked or been disabled.

## 4. Check and revoke a key

```sh
python -m proxy_workbench team-access list --data /path/to/data
python -m proxy_workbench team-access list --data /path/to/data --guest Alice --state active --limit 50
python -m proxy_workbench team-access revoke --data /path/to/data --key-id KEY_ID
```

The list shows only guest keys and omits secrets and verifiers. The available states are `all`, `active`, `expired`, `revoked` and `disabled`. To revoke a key, replace `KEY_ID` with its `id` from the list. It is safe to revoke the same key again. This command cannot revoke owner, subscription or integration keys. The `key.create` and `key.revoke` audit entries identify the local CLI owner (`local-owner`).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
