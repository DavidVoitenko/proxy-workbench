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

Pass the `confirm` value from the preview, repeating the same selection. In the example, the limit options match the defaults, so they are not repeated; if you changed them, repeat them exactly.

```sh
python -m proxy_workbench team-access issue \
  --data /path/to/data --guest Alice \
  --collection public-base --pool main-pool \
  --confirm CONFIRM_HEX --secret-out /secure/alice-key.json
```

For `--secret-out`, specify a new file outside the data folder. An existing file is not overwritten. If the key has already been saved and the command is repeated, the program refuses to issue it again with the `already_issued` code.

The secret is in the `secret` field of the private JSON file. It is not printed to the console and is not written to the audit log. The `key_id`, guest, scope, expiry time, and limits are recorded in the audit log; the key itself is stored only as a hash. Transfer the secret to the guest through a separate secure channel.

The confirmation is bound to the data folder, the guest, the selected objects, their composition and revision, the limits, and the available routes. If any of these change between preview and issuance, the program refuses with the `confirmation_mismatch` code. Run the preview again and check the new selection.

Issue the key while the server is stopped, or through the same lock as other changes to the data folder. Do not run `issue` at the same time as a server that is writing to the database.

## 3. Use API v1

The guest passes the secret in the `Authorization: Bearer <secret>` header. Only the following requests are available:

| Rights | Routes |
| --- | --- |
| `collections.read` | `/v1/collections`, `/v1/collections/{id}`, `/v1/collections/{id}/members` |
| `read.results` | `/v1/results`, `/v1/results/random`, `/v1/results/top` |
| `pools.read` | `/v1/pools`, `/v1/pools/{id}`, `/v1/pools/{id}/status`, `/v1/pools/{id}/members` |

Selecting a collection grants the first two rights. Selecting a pool grants only the third. Changing data, archive access, templates, personal collections, exporting secrets, and other routes are forbidden.

On every request, the server checks the rights and the composition of the available objects in a single database snapshot. A change in composition, revision, or the list of routes takes effect immediately, without reissuing the key. The response includes a subset of the member results with their identifiers and revisions, but not the contents of the collection policy or other guests' data.

An object outside the scope is answered as if it did not exist: `404`. A route without the required rights: `403`. Exceeding the rate or concurrency limit: `429` with a `Retry-After` header. After it expires, the key no longer works.

## 4. List and revoke keys

```sh
python -m proxy_workbench team-access list --data /path/to/data
python -m proxy_workbench team-access revoke --data /path/to/data --key-id KEY_ID
```

The list shows the `key_id`, guest, scope, expiry time, limits, and revocation status, but not the secret or its hash. Revoking takes effect immediately: subsequent requests with that key are rejected. To stop access immediately, revoke the key or remove the object from the selection and reissue access for the remaining guests.

Run `python -m proxy_workbench team-access --help` for the full list of options and their defaults.
