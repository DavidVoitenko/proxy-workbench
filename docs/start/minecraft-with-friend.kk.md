---
layout: guide
lang: kk
title: "Досыңызбен Minecraft ойнау"
description: "Компьютерді өшірмеңіз. HOST орнына сырттан қолжетімді мекенжайды жазыңыз. Алдын ала қарау портты ашпайды. CGNAT кезінде аралық сервер қажет болуы мүмкін."
entrance: open
order: 34.5
---

# Досыңызбен Minecraft ойнау

[English](minecraft-with-friend.md)

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 1. WireGuard · UDP 51820

Компьютерді өшірмеңіз. HOST орнына сырттан қолжетімді мекенжайды жазыңыз. Алдын ала қарау портты ашпайды. CGNAT кезінде аралық сервер қажет болуы мүмкін.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

Сол компьютерде екі минут ішінде CODE орнына растау кодын жазыңыз. Екінші пәрмен енгізуді күткенде бір реттік шақыруды енгізіңіз.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Басқа құрылғыға тек клиент профилін жеке жіберіңіз. Келесі профильді үйде қолданыңыз. Екі жақта да WireGuard пен желіаралық экранды баптаңыз. Тікелей байланыс VPN арқылы өтпейді.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Туннельді тоқтатыңыз. PEER_ID орнына құрылғының ID нөмірін қойыңыз. Рұқсатты қайтарған соң немесе мерзімі біткенде үйде жаңа профильді қолданыңыз.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Minecraft сервері VPN не проксиді қабылдамайды](minecraft.kk.md) · [Сапарда үй интернетін пайдалану](home-exit.kk.md)

Бірдеңе істемей тұр ма? Жасанды интеллектіден сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
