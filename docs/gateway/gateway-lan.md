# Gateway access from a phone

[Русский](gateway-lan.ru.md)

By default, the gateway, management API and web interface accept connections only from this computer. The LAN switch changes only the address of the rotating gateway. The API and web interface stay local.

## Connect a device

1. Open **Rotating Gateway → Connection path**. If the gateway is stopped, start it.
2. Click **Allow LAN access**. If several addresses are available, choose the adapter and subnet you want. Check the address and port in the confirmation window. If you cancel, the gateway stays local.
3. Allow access only on a trusted network. Switching closes all current connections. The gateway starts listening on the selected IPv4 address. Clients on this computer also need the new address and password.
4. Use the QR code or connection details shown to set up your phone. Each time you enable LAN access in the app, it generates a new password. Both the QR code and the link you can copy contain the password. Do not publish them.

Any device that can reach the selected address through the firewall may see the port. This can include devices on other subnets. Binding the gateway to an address does not by itself restrict which clients can connect. The app does not open firewall ports or configure the router.

A password is required for HTTP, SOCKS5, gateway status information and metrics. TCP connections are supported. HTTP Basic and SOCKS5 authentication send the password over the local network without encryption, including when connecting to an HTTPS site through the gateway. On public Wi-Fi, leave access off.

## Turn off LAN access

While LAN access is on, **LAN** appears next to the gateway section and in the app menu. Click **Turn off LAN access**. Current connections close and the gateway returns to its local address. If the port is in use, the app lets you try again or choose a free local port.

Each confirmation is valid once, for one minute, and only for the selected address, current gateway, port and set of network interfaces. A new confirmation window replaces the previous one. You must allow access again after a restart, when the operating system reports that the computer has woken up or when the app detects a network change. If the gateway fails to start locally, recovery opens only a local port.

## If the address changes

When the gateway restarts after a network change, it closes the adapter list if it is open, even if the local port stays the same. If the network changes while you are confirming access, the app rejects the old selection. Click **Allow LAN access** and check the list again.

If access was already on, wait for the local address to appear and click **Allow again**. Check the adapter, subnet and new address. After confirming, update the settings on the phone using the new QR code.

## Detection limits

We tested this with a [client in a separate Linux network namespace](../../tests/gateway/test_guest_lan153.py). An IP address change, a wake event and a delay of more than eight seconds in the network monitor each turned off LAN access. Each event required a new confirmation and a new password. The test used two network namespaces on a single virtual link. When you switch Wi-Fi networks, access may stay open if the operating system does not report the switch and the monitor detects no change.

The app lists active private IPv4 addresses in the RFC 1918 ranges. It excludes addresses assigned to more than one adapter at the same time. It gets the list from the operating system without scanning the network. If no address qualifies, you cannot turn on LAN access.

The monitor compares addresses and subnets about every two seconds. It also checks local signs of network changes when available, including the Windows network ID, routing information on macOS and the link state change counter on Linux. If the monitor pauses for eight seconds or more, LAN access closes even without an OS notification. A switch between networks that look identical to the OS may go undetected if the OS sends no notification. It is safer to turn off access manually before switching networks.

These rules apply to the app. If you start the interface with `--lan` and several addresses are available, specify the address with `--gateway-interface`. Configure standalone command-line servers separately.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
