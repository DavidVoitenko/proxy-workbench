# Connect a TV, a console, several iPhones or a router

[Русский](other-devices.ru.md) · [User manual](../program/manual.en.md)

Open **Internet → All ways and settings → Connect a phone, a TV, a console or a router** on the computer and choose what you want to connect.

| Device | What to do | Does the computer have to stay on? |
| --- | --- | --- |
| Android phone | Scan the code and install the app | No |
| iPhone | Three ways. Without an app, over this Wi‑Fi | Without an app: yes |
| PlayStation, Nintendo Switch, a TV with a proxy setting | [Enter the address and the port](#console) | Yes |
| Android TV, Google TV, Fire TV | [Install our app](#android-tv) | No |
| Apple TV, Samsung, LG, Xbox | [A hotspot, a cable, mirroring or a router](#no-proxy) | Yes, or a router |
| Everything at home | [Give the router a file](#router) | No |

<a id="console"></a>

## A console or a TV with a proxy setting

1. Connect the computer with the large button.
2. Choose **TV and console**, then **Console, or a TV with a proxy setting**, and press **Show the address and the port**.
3. In the network settings of the console choose your home network, turn on the proxy server and enter this address and port. Leave the name and the password empty.
4. Start the internet check on the console. The computer asks: “The device 192.168.1.23 wants to connect. Is it your console or TV?” Press **Yes, allow** and repeat the check.

Nobody gets in without this press. The page lists every allowed device, and **Remove** takes the access away at once. **Turn off for all** closes the port and forgets the devices. Pressed **No** by mistake? The device stays in the list below: press **Allow** there. If you close the panel, the tile **Other devices** says when a device asks.

After **Remove** or **Turn off for all**, turn the proxy off on the console or the TV too. Until then it has no internet.

It stays on until you turn it off. After a restart of the computer it comes back with the same address and port as soon as the app is connected. If your router gives the computer another address, the page shows the new one: enter it on the console and let it in once more.

What to know:

- The store, video and downloads go through the computer. A proxy carries only TCP. Online play mostly uses UDP and goes past it. For that you need a router.
- When the computer is off, the console has no internet. Turn the proxy off in its settings then.
- The question does not appear? The console must be in the same home network. Allow incoming connections if the computer asks about them. A guest network often keeps devices apart.
- The devices reach only the internet through this port, never the computer itself or the rest of your home network.
- In a Wi‑Fi without a password, at a hotel or at work, the app asks first: strangers are in that network too.

<a id="iphones"></a>

## Several iPhones without an app

Choose **iPhone → Without apps, over this Wi‑Fi**. The first phone that opens the code owns it. Press **One more phone** for the next one: it gets a code of its own, and the earlier phones stay connected. Up to eight devices can use the computer at once. An unused code ends after 15 minutes. It then goes from the screen, and the same button shows a new one.

If the camera does not open the page, type the address below the code into Safari. The computer then asks whether the phone is yours.

While the computer is off or has lost its connection, an iPhone goes online directly without a warning, and sites see your address. When you no longer need the computer, turn the setting off on the phone: **Settings → Wi‑Fi → “i” → Configure Proxy → Off**.

<a id="android-tv"></a>

## Android TV and Google TV

The TV needs Android 10 or newer. Download the app on the computer, put it on a USB stick and open the file on the TV. Take the file with the word `android-arm64`. If the TV refuses it, take `android-armv7`.

<a id="no-proxy"></a>

## Another TV, Apple TV or an Xbox

- Connect the computer to the TV with an HDMI cable and open the video on the computer.
- The cast or AirPlay button inside a video does not help. The TV loads the video itself, past the VPN. Mirror the whole screen instead. Some paid services forbid that.
- Consumer Apple TV (tvOS), Samsung (Tizen) and LG (webOS) have no manual proxy menu. Use a router, whole-screen mirroring or an HDMI cable.
- An Xbox has no proxy setting. Use a Windows hotspot, an Ethernet cable with internet connection sharing, or a router. See [Xbox](../start/xbox.md).

## Router

The router connects everything at home, and the computer can stay off. It needs a server of your own. Free servers often stop, and then the whole home would be without internet, so the app does not offer them here.

**The router has WireGuard.** You need a WireGuard server.

1. Choose **Router → My router has WireGuard** and save the file.
2. Open the settings page of the router, the VPN or WireGuard section, and load the file.
3. Turn the connection on and make it the main way to the internet for all devices.

In OpenWrt this is **Network → Interfaces → Add new interface → WireGuard VPN → Load configuration…**. Then tick **Route Allowed IPs** at the peer and add the interface to the `wan` firewall zone. An ordinary router does not know AmneziaWG. The app says so instead of saving a file that would not work.

**The router has OpenClash.** Any server or proxy of your own fits: VLESS, Trojan, Shadowsocks, WireGuard, SOCKS5 and others.

1. Choose **Router → My router has OpenClash** and save the file. It holds all your working servers, and the router changes to the next one by itself.
2. On the router open **OpenClash → Config Manage** and upload the file as **Config File**.
3. Press **SwiTch** beside it, then **Apply Settings**.

The file also fits other programs on Mihomo, the core that this app uses. There you turn on the way for the home network yourself.

The file opens your server. Do not give it to strangers. It works until you change the key on the server. More formats: [router profiles](../gateway/router-profile.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
