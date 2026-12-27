# Gateway access from a phone
[Русский](gateway-lan.ru.md)

When the app starts normally, the gateway, the management API and the web interface listen only on this computer. The LAN switch changes the address of the one rotating gateway. The API and web interface addresses stay local.

## Connect a device

1. Open **Rotating Gateway → Connection path**. If the gateway is stopped, start it.
2. Click **Allow LAN access**. If there are several addresses, choose the adapter and subnet you need. Check the address and port in the confirmation window. Cancelling keeps local mode.
3. Allow access only on a trusted network. Current connections close when you switch. The gateway takes the chosen IPv4 address. Clients on this computer also need the new address and password.
4. For a phone, use the QR code or connection details shown. Each time you turn it on in the interface, the app creates a separate password. The QR code and the copyable link contain it. Do not publish them.

Every device that has a route to the chosen address and access through the firewall can see the network port. That can include devices on other subnets. Binding to an address does not by itself limit the list of clients. The app does not open firewall ports or configure the router.

A password is required for HTTP, SOCKS5, gateway status information and metrics. TCP connections are supported. HTTP Basic and SOCKS5 authentication send the password over the local network without encryption, including when connecting to an HTTPS site through the gateway. On public Wi-Fi, leave access off.

## Close access

While the gateway is open, **LAN** is shown next to the gateway section and in the app menu. Click **Turn off LAN access**. Current connections close and the gateway returns to the local address. If the port is taken, the app offers to retry the start or choose a free local port.

Confirmation works once, within one minute, and only for the chosen address, the current gateway, the port and the set of network interfaces. A new confirmation window replaces the previous one. After a restart, an OS wake message or a detected network change, access must be allowed again. If the local start ended with an error, recovery also opens only the local port.

## If the address changed

When the gateway restarts after a network change, the open adapter list closes, even if the local port stayed the same. If the network changed during confirmation, the app rejects the old choice. Click **Allow LAN access** and check the list again.

If access was already on, wait for the local address to appear and click **Allow again**. Check the adapter, subnet and new address. After confirming, update the settings on the phone using the new QR code.

## Detection limits

Testing used a [client](../../tests/gateway/test_guest_lan153.py) in a separate Linux network namespace. An IP change, a wake event and an observer delay of more than eight seconds closed access. After each event, a new confirmation and a new password were needed. This tests two network namespaces on one virtual link. When switching Wi-Fi networks, access can stay open if the OS does not report the move and the observer notices no changes.

The app offers active private IPv4 addresses from the RFC 1918 ranges. It excludes ambiguous addresses assigned to different adapters at the same time. The list is built from OS data without scanning the network. If there are no suitable addresses, switching is unavailable.

The observer compares addresses and subnets about every two seconds. It also uses the available local signs of a network change, including the Windows network identifier, macOS route information and the Linux connection state change counter. An observer pause of eight seconds or more closes access even without an OS notification. If two networks look the same to the OS and no notification arrives, the move can go unnoticed. Before changing networks, it is safer to turn access off manually.

These rules apply to the app. To start the interface explicitly with `--lan` when there are several addresses, give the chosen address with `--gateway-interface`. Standalone command-line servers are configured separately.

Did it not work? [Ask an AI](../program/manual.en.md#ask-an-ai-about-the-project) or write to the project on [Telegram](https://t.me/proxy_workbench) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/issues).
