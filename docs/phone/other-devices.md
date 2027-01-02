# Connect a TV, a console, several iPhones or a router

[Русский](other-devices.ru.md) · [User manual](../program/manual.en.md)

Open **Internet → All ways and settings → Connect a phone, a TV, a console or a router** on the computer and choose what you want to connect.

| Device | What to do | Does the computer have to stay on? |
| --- | --- | --- |
| Android phone | Scan the code and install the app | No |
| iPhone, iPad, Apple TV (tvOS 17+) | Under **iPhone and Apple TV**: top choices (**sing-box**, **Built-in VPN**, **Home Wi-Fi**) and under **Other ways using this computer** (**Without apps, over this Wi‑Fi**, [details](#iphones)) | Only for **Home Wi-Fi** and **Without apps, over this Wi‑Fi** |
| PlayStation, Nintendo Switch, a TV with a proxy setting | [Enter the address and the port](#console) | Yes |
| Android TV, Google TV, Fire TV | [Install our app](#android-tv) | No |
| Older Apple TV, Samsung, LG, Xbox | [A hotspot, a cable, mirroring or a router](#no-proxy) | Yes, or a router |
| Everything at home | [Give the router a file](#router) | No |

<a id="console"></a>

## A console or a TV with a proxy setting

1. Connect the computer with the large **Connect** button on the **Internet** tab.
2. Choose **TV and console**, then **Console, or a TV with a proxy setting**, and press **Show the address and the port**.
3. In the network settings of the console choose your home network, turn on the proxy server and enter this address and port. Leave the name and the password empty.
4. Start the internet check on the console. The computer asks: “The device 192.168.1.23 wants to connect. Is it your console or TV?” Press **Yes, allow** and repeat the check.

Nobody gets in without this press. The page lists every allowed device, and **Remove** takes the access away at once. **Turn off for all** closes the port and forgets the devices. Pressed **No** by mistake? The device stays in the list below: press **Allow** there. If you close the panel, the tile **Phone and other devices** shows **A device asks for access** when a device asks.

After **Remove** or **Turn off for all**, turn the proxy off on the console or the TV too. Until then it has no internet.

It stays on until you turn it off. After a restart of the computer it comes back with the same address and port as soon as the app is connected. If your router gives the computer another address, the page reports that the address changed: press **Show the address and the port** again, enter the new address and port on the console, and allow it once more.

What to know:

- The store, video and downloads go through the computer. A proxy carries only TCP. Online play mostly uses UDP and goes past it. For that you need a router.
- When the computer is off, the console has no internet. Turn the proxy off in its settings then.
- The question does not appear? The console must be in the same home network. Allow incoming connections if the computer asks about them. A guest network often keeps devices apart.
- The devices reach only the internet through this port, never the computer itself or the rest of your home network.
- In a Wi‑Fi without a password, at a hotel or at work, the app asks first: strangers are in that network too.

<a id="iphones"></a>

## Several iPhones without an app

Connect the computer with the large **Connect** button first, then choose **iPhone and Apple TV** and under **Other ways using this computer** press **Without apps, over this Wi‑Fi**. The first phone that opens the code owns it. Press **One more phone** for the next one: it gets a code of its own, and the earlier phones stay connected. Up to eight devices can use the computer at once (shared across iPhones, consoles and TVs). An unused code ends after 15 minutes. It then goes from the screen, and the same button shows a new one.

Note that **Home Wi-Fi** at the top of **iPhone and Apple TV** is a separate Wi-Fi profile option (`.mobileconfig`), whereas **Without apps, over this Wi‑Fi** sets up the proxy manually without installing a profile.

If the camera does not open the page, type the address below the code into Safari. The computer then asks whether the phone is yours.

To stop sharing from the computer, press **Turn off for all** under the device list. While the computer is off or has lost its connection, an iPhone goes online directly without a warning, and sites see your address. When you no longer need the computer, turn the setting off on the phone: **Settings → Wi‑Fi → “i” → Configure Proxy → Off**.

<a id="android-tv"></a>

## Android TV, Google TV and Fire TV

Choose **TV and console → Android TV, Google TV or Fire TV**. Two ways are available:

- **Install over your home network.** Connect both devices to the same trusted home network, turn on debugging on the TV, press **Find a TV**, check the address (or enter the TV IPv4 address for network debugging on port `5555`), and press **Install on the TV**. Approve the debugging prompt on the TV (or, for wireless debugging with a pairing code, enter the pairing port and 6-digit code; this requires Android Platform Tools (`adb`) on the computer). Turn debugging off when finished. Network installation is blocked while strict protection (**Always hide my address** / kill switch or Tor) is on and does not overwrite an existing copy of Workbench VPN — use a USB stick in those cases.
- **Install with a USB stick.** The TV needs Android 8 or newer (Fire TV needs Fire OS 7 or newer). Download the app on the computer, put it on a USB stick, open the file on the TV, then open **Workbench VPN** and press **Connect**. Take the file with the word `android-arm64`. If the TV refuses it, take `android-armv7`.

More details: [Android TV](../start/android-tv.md) and [Fire TV](../start/fire-tv.md).

<a id="no-proxy"></a>

## Another TV, Apple TV or an Xbox

- Connect the computer to the TV with an HDMI cable and open the video on the computer.
- The cast or AirPlay button inside a video does not help. The TV loads the video itself, past the VPN. Mirror the whole screen instead. Some video services forbid that.
- Apple TV with **tvOS 17 or later** can install **sing-box** using the code under **iPhone and Apple TV** (see [Apple TV](../start/apple-tv.md)). Consumer Apple TV (tvOS), Samsung (Tizen) and LG (webOS) have no manual proxy menu. For an older Apple TV, Samsung or LG, use a router, whole-screen mirroring or an HDMI cable.
- An Xbox has no proxy setting. Use **Share VPN over Wi-Fi** under **TV and console** on Windows 11 24H2 or later, a Windows hotspot, an Ethernet cable with internet connection sharing, or a router. See [Xbox](../start/xbox.md).

<a id="router"></a>

## Router

The router connects everything at home, and the computer can stay off. It needs a server of your own. Free servers often stop, and then the whole home would be without internet, so the app does not offer them here.

**The router has WireGuard.** You need a WireGuard server.

1. Choose **Router → My router has WireGuard**. If you have several WireGuard servers, pick one in **Server**, then press **Save the file for the router**.
2. Open the settings page of the router, the VPN or WireGuard section, and load the file.
3. Turn the connection on and make it the main way to the internet for all devices.

In OpenWrt this is **Network → Interfaces → Add new interface → WireGuard VPN → Load configuration…**. Then tick **Route Allowed IPs** at the peer and add the interface to the `wan` firewall zone. An ordinary router does not know AmneziaWG or masked WireGuard options (`reserved` bytes). The app says so instead of saving a file that would not work.

**The router has OpenClash.** Most of your own servers and proxies fit: VLESS, Trojan, Shadowsocks, WireGuard, SOCKS5 and others. Unsupported protocols (such as `naive`) and local-only helpers are skipped.

1. Choose **Router → My router has OpenClash** and press **Save the file for the router**. It holds all your working own servers (or all enabled own servers if none have passed a check yet), and the router changes to the next one by itself.
2. On the router open **OpenClash → Config Manage** and upload the file as **Config File**.
3. Press **SwiTch** beside it, then **Apply Settings**.

The file also fits other programs on Mihomo, the core that this app uses. There you turn on the way for the home network yourself.

The file opens your server. Do not give it to strangers. It works until you change the key on the server. More formats: [router profiles](../gateway/router-profile.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
