# Meter one personal loopback listener

A local owner can assign the **whole listener** to a single device grant.
Use a dedicated listener. Any application able to reach its loopback port
contributes to the same counters. This records the owner's assignment and
cannot identify the physical client. Connections made directly with exported
credentials, other listeners, and traffic outside the gateway are invisible.

## Connect

1. Check the personal access and issue a [device grant](vpn-grants.md) for
   that access alone from the live personal pool. Use its public grant ID.
   Keep the subscription token out of this request.
2. In the same data directory set a measured policy for that grant. For example,
   with the real ID in `GRANT` and the data directory in `DATA`, run
   `proxy-workbench device-usage --data "$DATA" set-limit --device "$GRANT" --limit-bytes 1000000000 --period month --limit-source measured --confirm`.
3. Send an authenticated local `POST /api/personal/connect` with the selected
   access and its grant. Replace both example identifiers.

```json
{
  "ids": ["acc_000000000000000000000000"],
  "confirm": true,
  "device_id": "grt_000000000000000000000000"
}
```

Omit `device_id` to connect without device accounting. The normal
access and provider controls still apply. Passing a null or empty value fails.
Metered mode rejects `hard_limit: false`, bare `dev_` aliases, guest-lab
policies, multi-access grants and grants without an exact live vault binding.
Reopening an encrypted vault requires a fresh grant. This operation neither
authorizes a subscription download nor increments the grant's use count.

## Limits and shutdown

At connect time the desk checks the grant against the live personal access.
The device store reads the policy and available bytes in the same transaction
that claims the session. An exhausted budget, expired or revoked grant, or
already open device session prevents the port from opening.

The remaining bytes at admission are a **hard ceiling for this listener**.
All clients and both directions share that allowance. The relay stops at
the first applicable device, access or provider limit. This counts the bytes
forwarded by the gateway, including forwarded HTTP headers. Transport
overhead, local control responses and local cache hits are outside that count.

For a finite allowance, the listener returned by `connect` and
`listener-status` includes `device_budget`. Its `limit_bytes` is the starting
balance, with live `used_bytes`, `remaining_bytes` and `exhausted` counters.
The separate `budget` and `provider_budget` still describe the access and
provider. An unlimited device policy adds no `device_budget` field.

The device ceiling stays fixed even across a UTC day or month boundary.
Disconnect and reconnect to pick up a new allowance. A policy edit, expiry
or grant revocation does not interrupt an existing connection or change the
ceiling it started with. Disconnect the listener to stop it immediately.

Send `POST /api/personal/disconnect` with `{}` or close the desk normally.
After the listener thread stops, the desk records the gateway's final upload,
download, failed-byte, request and error counters once as `local_gateway`.
Failed bytes are included in the byte totals. Status polls do not settle
traffic. Inspect the result with
`proxy-workbench device-usage --data "$DATA" sessions --device "$GRANT"`.
The same traffic appears in the personal and provider reports. Do not sum
those reports with the device total or treat it as the provider's invoice.

If disconnect reports `busy` or `device_usage_unavailable`, retry disconnect
while the desk is open. A failed usage write keeps the pending counters in
memory and blocks a new connection there. A crash can leave an open session
without final counters. Inspect it before recovery. The desk refuses another
metered start for that grant while the session remains open.
