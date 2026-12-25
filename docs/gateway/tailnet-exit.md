# Use a personal Tailscale exit node

`proxy-workbench tailnet-exit` changes the exit selection of **this Linux computer**. It requires a running, signed-in system Tailscale daemon at `/run/tailscale/tailscaled.sock` and an ordinary login already allowed to select an exit. Workbench refuses elevated execution. It does not install Tailscale, sign in, approve nodes, change other devices or modify access policies.

## Linux Desktop

Start the local Desktop with `PROXY_WORKBENCH_HOST_VPN=1`. The owner interface must listen on loopback and LAN sharing must be off. Open **Gateway → Home exit via Tailscale** and choose **Refresh status and devices**. The panel reads local status on demand. Opening the page never selects an exit.

1. Select your online home device and choose **Review selection**. Match the complete stable ID with the device you control. A name alone cannot establish that it is your home computer.
2. Choose **Use this exit** within two minutes to change Internet routing on this Linux computer. DNS and traffic from other programs can change. Closing Desktop leaves the selection in place.
3. Refresh to see the current selection and who manages it. The displayed time is the last reading. If online use is unconfirmed, check Tailscale before relying on the route.
4. For a selection managed by Workbench, choose **Review removal**, verify the ID and choose **Stop using this exit**. Traffic can immediately return to your normal network. If you changed the selection elsewhere, manage it directly in Tailscale.

Desktop keeps a single short-lived confirmation in memory for either action. Refreshing or attempting an action while LAN sharing is enabled cancels the review. The CLI and Desktop share the same private ownership record for the Linux login. A selection made with one can be cleared with the other while the record remains valid.

## Select your home device from the CLI

1. Run `proxy-workbench tailnet-exit list` and `proxy-workbench tailnet-exit status`. Match the full stable node ID to the home device you control. A host name is only a hint. Workbench cannot determine the physical location of a device.
2. Run `proxy-workbench tailnet-exit preview --node NODE_ID` with that ID. Review the ID and host name. Preview writes a local confirmation record and leaves Tailscale unchanged. If Workbench observes another selection, conflicting settings, a changed daemon or tailnet, or either device becoming unavailable, repeat the preview even if the original state returns.
3. If you want this computer to use that device for Internet traffic, run `proxy-workbench tailnet-exit apply --node NODE_ID --review CODE --confirm`. Substitute the code from the preview within 120 seconds. A new preview replaces the previous one. Routing and DNS may change for other programs on this computer.
4. Read `proxy-workbench tailnet-exit status` again. The selection can persist after Workbench exits.
5. To return to no selected exit, run `proxy-workbench tailnet-exit clear --node NODE_ID --confirm`. Use the same Linux login and the same ID. Traffic may return to your normal network immediately.

All commands accept `--json`. A completed command returns 0, an operation error returns 1 and invalid CLI syntax returns 2. Treat the displayed device names, IDs and review code as private.

## Scope of the change

The list includes approved exit options reported by Tailscale with the same positive user ID as the local device. Both devices must be personal and untagged. Shared devices, other owners and the local device are excluded. Both devices must be online and unexpired to start. An offline home device can still be deselected if Tailscale continues to identify it as the same personal exit option.

Workbench refuses to replace an existing exit or change an automatic, IP-based or temporarily suspended selection. It also refuses conflicting LAN access preferences and local devices already offering an exit. When Tailscale records a paused exit, Workbench shows `conflict`. This can persist after resuming the exit in Tailscale while the service still reports the prior selection. Use Tailscale to clear it and refresh Workbench before starting a new review. The only write to its local service is a masked change of `ExitNodeID`. Workbench never sets manual routes, enables LAN access or contacts a public test endpoint.

Stable IDs must be 3–80 characters. Workbench rejects a status containing a shorter ID, including one- or two-digit IDs issued by some Headscale installations. Do not pad an ID or substitute an address.

## Read the result and recover

- `none` means no selected exit. `external` means the selected ID is outside the list of personal exit options. `conflict` identifies an incompatible setting.
- `online` requires matching live peer selection, the selected ID in preferences and an online exit reported by Tailscale. It does not measure external reachability or verify a public IP. `unconfirmed` means the personal selection is visible but the live online indications are incomplete.
- `managed_by_workbench` requires a matching local record. A `pending` operation error after applying means the selection was read back but online use is unconfirmed. Read status before further changes. If the record is valid, you can clear the selection.
- If the home device goes offline, status can change to `unconfirmed`. Refresh after it reconnects. If the same selection and local record remain valid, no new selection is needed.
- If the local service stops, Workbench cannot determine the current selection. After the service restarts, refresh status. Tailscale can restore the exit, but the new daemon instance invalidates Workbench ownership. Clear the restored selection in Tailscale before starting a new review.
- An unknown outcome, lost login storage, owner change or conflicting selection can leave a selection without a usable Workbench record. Inspect the current exit in the Tailscale client and manage it there. Workbench never claims an existing selection by ID alone.

The private login record shares the Workbench VPN command lock. It stores a digest tied to the login, daemon instance, tailnet, local device, owner and reviewed home node. Workbench discards a recorded claim when it observes a different selection. It retains no raw status or preferences response.

Tailscale exposes the current selection without a unique activation handle or an atomic compare-and-set operation. Avoid changing the exit from another program during these commands. Clearing and reselecting the same node between observations can look identical to an uninterrupted selection. If you changed it elsewhere, use that program to clear it.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
