---
layout: guide
lang: tr
title: "Arkadaşınızla Minecraft oynayın"
description: "Bilgisayarı açık tutun. HOST yerine dışarıdan erişilebilen bir adres yazın. Önizleme bağlantı noktası açmaz. CGNAT için aracı gerekebilir."
entrance: open
order: 34.5
---

# Arkadaşınızla Minecraft oynayın

[English](minecraft-with-friend.md)

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 1. WireGuard · UDP 51820

Bilgisayarı açık tutun. HOST yerine dışarıdan erişilebilen bir adres yazın. Önizleme bağlantı noktası açmaz. CGNAT için aracı gerekebilir.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

Aynı bilgisayarda iki dakika içinde CODE yerine onay kodunu girin. İkinci komut girdi beklerken tek kullanımlık daveti yapıştırın.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Diğer cihaza yalnızca istemci profilini özel olarak gönderin. Sonraki profili evde uygulayın. Her iki tarafta WireGuard ve güvenlik duvarını ayarlayın. Doğrudan bağlantı VPN dışında kalır.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Tüneli kapatın. PEER_ID yerine cihaz kimliğini yazın. Erişim iptal edildiğinde veya süresi dolduğunda yeni profili evde uygulayın.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Minecraft sunucusu VPN veya proxy'yi reddediyor](minecraft.tr.md) · [Seyahatte ev internetini kullanın](home-exit.tr.md)

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
