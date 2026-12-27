---
layout: guide
lang: tr
title: "Seyahatte ev internetini kullanın"
description: "Bilgisayarı açık tutun. HOST yerine dışarıdan erişilebilen bir adres yazın. Önizleme bağlantı noktası açmaz. CGNAT için aracı gerekebilir."
entrance: open
order: 34.3
---

# Seyahatte ev internetini kullanın

[English](home-exit.md)

IPv4 evden geçer. IPv6 doğrudan çıkabilir. Evde yönlendirme, NAT ve DNS ayarlarını yapın.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Bilgisayarı açık tutun. HOST yerine dışarıdan erişilebilen bir adres yazın. Önizleme bağlantı noktası açmaz. CGNAT için aracı gerekebilir.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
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

[Tüm ev için VPN: konsol, TV, iPhone](home-gateway.tr.md) · [Kendi sunucunuzu kurun](own-server.tr.md)

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
