# Limit simultaneous checks by provider

Use a provider limit when several entries in **My proxies** share one
provider's connection allowance. Give the entries the same provider label.
The setting applies to manual checks and [scheduled checks](personal-schedule.md)
in this app session. It does not control gateway clients, public scans,
provider synchronization or other instances of Workbench.

The desk runs at most eight private checks at once. For example, with
**Alpha** set to 2 and **Beta** to 1, two Alpha checks and one Beta check can
run together. Five slots are still available to other providers. A full
provider waits for its own slot without preventing other providers from
starting. A queued check opens no connection.

When a selected provider has a limit, eligible providers take turns, with
entries kept in selection order within each provider. Unlabelled entries
share the global ceiling. Without an applicable limit, the desk uses the
original selection order. The existing cooldown, quarantine, local rules,
target backoff and request pacing still apply. Stopping a check cancels
active work and drops waiting entries without recording them as failures.
The setting never rotates credentials, changes the selection or retries
a refused request.

## Local API

Use the authenticated local GUI route `POST /api/personal/provider-limits`.
Read it with `{}` to get the current provider labels and queue. Replace the
entire configuration while idle by sending a body such as

```json
{"limits":{"Alpha":2,"Beta":1}}
```

Send `{"limits":{}}` to remove every limit. The current desk session keeps
the settings in memory. Restarting the app clears them. Closing a browser
tab alone does not stop the app.

A response during a check might look like this.

```json
{
  "providers": ["Alpha", "Beta", "Gamma"],
  "limits": {"Alpha": 2, "Beta": 1},
  "global_limit": 8,
  "running": true,
  "active": {"Alpha": 2, "Beta": 1, "Gamma": 5},
  "queued": {"Alpha": 4, "Beta": 5, "Gamma": 4},
  "limited": ["Alpha", "Beta"]
}
```

- `providers` lists available labels across open stores. Unicode compatibility
  forms, capitalization, leading and trailing spaces and repeated whitespace
  do not split a provider into multiple allowances. Use the spelling returned
  by this route. Empty, unsafe and address-like labels are omitted.
- `active` and `queued` give nonzero counts for visible labels. They omit
  unnamed entries. `limited` lists providers with both a full allowance and
  waiting work. Other queued entries may be waiting for the global ceiling.
- A provider stays subject to its session limit if its name disappears and
  later reappears. A replacement updates the entire set, including settings
  for currently hidden names.
- Supply at most 1,000 limits with integer values from 1 through 8.
  Unknown names, duplicate normalized names, extra fields, booleans and
  fractional values are rejected. A rejected replacement changes nothing.
  While checks or provider synchronization are running, writes return HTTP
  409 with `busy`. Reading the queue remains available.
