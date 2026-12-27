# Guest access to collections and pools
[Русский](team-access.ru.md)

The owner runs `team-access` locally in the Workbench data folder. Each guest is issued a separate read-only API v1 key. In the examples, replace the paths and identifiers with your own.

## 1. Preview the selection

```sh
python -m proxy_workbench team-access preview \
  --data /path/to/data --guest Alice \
  --collection public-base --pool main-pool \
  --ttl-seconds 86400 --rate-limit-requests 60 \
  --rate-limit-window 60 --max-concurrency 2
```

Specify at least one public collection or one pool. The `--collection` and `--pool` options can be repeated. If both are specified, include the base collection of each pool in the selection. An empty selection, templates, private and archive collections, personal access, and addresses with account data block issuance.

The program opens the database read-only. The JSON response contains identifiers, revisions, and member counts in `objects`, rights in `permissions`, the scope in `scope`, a hash of the composition in `scope_revision`, and the `confirm` confirmation. The program does not print collection names or policy contents. During preview and issuance, the program checks the operations allowed to guests against the route table without sending requests to the server. An incompatibility blocks issuance with the `server_scope_violation` code.

| Option | Allowed value | Default |
| --- | --- | --- |
| `--guest` | 1–48 characters: letters, digits, space, dot, hyphen, underscore | Required |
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

For `--secret-out`, specify a new local file outside the data folder and all of its subfolders. The parent folder must already exist. On macOS and Linux, choose your own folder without write permission for the group and other users. The file will receive `0600` permissions. On Windows, a file system with ACL support is required. The program sets and verifies a protected access list for the current user only.

The secret is in the `secret` field of the private JSON file. It is not printed to the console and is not written to the audit log. Until the program has written and synchronized the file, the key is not available to other connections. If a transaction error or an emergency interruption occurs, a file may remain but the key will not be issued. You can check the status with `list`.

The confirmation is bound to the data folder, the guest, the selected objects, their composition and revision, the limits, and the issuance history. If they have changed, run a new preview. A guest can have only one active key at a time. A repeat run returns `already_issued`, does not create a second key, and does not restore a lost secret. If the file is lost, revoke the key and repeat with a new confirmation.

## 3. Use API v1

The guest passes the secret in the `Authorization: Bearer <secret>` header. Only the following `GET` requests within the selected objects are available.

| Rights | Routes |
| --- | --- |
| `collections.read` | `/v1/collections`, `/v1/collections/{id}`, `/v1/collections/{id}/members` |
| `read.results` | `/v1/results`, `/v1/results/random`, `/v1/results/top` |
| `pools.read` | `/v1/pools`, `/v1/pools/{id}`, `/v1/pools/{id}/status`, `/v1/pools/{id}/members` |

Selecting a collection grants the first two rights. Selecting a pool grants only the third. Changing data, renting addresses, launching checks, selecting by arbitrary identifiers, administrative operations, and access to personal data are forbidden.

On every request, the server checks the rights and the composition of the available objects in a single database snapshot. A change in the composition, revision, or settings, moving a collection to private, archiving it, or the appearance of personal access blocks access to the published results with the current collection composition. For access, revoke the old key and issue a new one with the new selection.

Someone else's object returns HTTP 404. When an operation is forbidden or the composition has changed, the server returns 403; when the limit is exceeded, 429; after the key is revoked or expires, 401.

## 4. Check and revoke a key

```sh
python -m proxy_workbench team-access list --data /path/to/data
python -m proxy_workbench team-access list --data /path/to/data --guest Alice --state active --limit 50
python -m proxy_workbench team-access revoke --data /path/to/data --key-id KEY_ID
```

The list contains only guest keys, without secrets or verifiers. The `all`, `active`, `expired`, `revoked`, and `disabled` states are available. To revoke, substitute the `id` field from the list. Revoking again is safe. Owner keys, signatures, and integrations are protected from revocation by this command. In the audit log, `key.create` and `key.revoke` indicate the local owner CLI (`local-owner`).

Didn't work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or on [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
