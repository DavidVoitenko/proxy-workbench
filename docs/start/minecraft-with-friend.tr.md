---
layout: guide
lang: tr
title: "Arkadaşınızla Minecraft oynayın"
description: "Arkadaşınızla Minecraft oynayın: Java, Bedrock, LAN. Bilgisayarı açık tutun. CGNAT için aracı gerekebilir."
entrance: open
order: 34.5
---

# Arkadaşınızla Minecraft oynayın

[English](minecraft-with-friend.md)

LAN dünyası için 51234 yerine oyun sohbetinde gösterilen bağlantı noktasını yazın. Bağlanmadan önce dünyayı başlatın. Herkese açık sunucular için [Minecraft](minecraft.tr.md) sayfasına bakın.

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## Uygulama penceresinden

Kısa yol **İnternet → Tüm yöntemler ve ayarlar → Oyunlar → Minecraft için arkadaşını davet et** bölümündedir:

1. **Minecraft Java** veya **Minecraft Bedrock** seçin. İsteğe bağlı olarak özel bir LAN bağlantı noktası (örneğin `51234`) ve erişilebilen bir WireGuard adresi (`host:port`) girin.
2. Onay verin ve **Davet oluştur** düğmesine basın. Pencere oyun içi adresi (`10.66.0.1:port`), `wireguard://` bağlantısı ve istemci yapılandırması için kopyalama düğmelerini ve arkadaşınız için bir WireGuard QR kodunu gösterir (bağlantı özel bir anahtar içerdiğinden ekranda gösterilmez). Arkadaşınız bu bilgisayarın adresini görecektir.
3. Ana bilgisayar yapılandırmasını bu bilgisayarda tutun. Önce güvenlik duvarında `10.66.0.0/24` adresleri için yalnızca oyun bağlantı noktasına izin verin, ardından yapılandırmayı WireGuard’da uygulayın. WireGuard bağlantı noktalarını kendisi sınırlamaz. Bu kural olmazsa arkadaşınız bu bilgisayarın ağa açtığı her şeyi görür. Arkadaşınıza yalnızca bağlantıyı, QR kodunu veya istemci yapılandırmasını özel olarak gönderin.
4. Arkadaşınızın bağlantısını WireGuard uygulamasında görürsünüz. Davetler listesindeki **Arkadaş bağlandı** durumu yalnızca uygulamanın yerel geçidinden yapılan bağlantılarda görünür.
5. Oyun bittikten sonra WireGuard’da tüneli kapatın ve **Erişimi kapat** düğmesine basın. Uygulama tüm Minecraft davetlerini iptal eder, ancak çalışmakta olan bir tüneli durdurmaz. Etkin koruma modları (bağlantı koparsa internete çıkma, Adresimi her zaman gizle, ek koruma veya Tor) her zaman önceliklidir ve davetleri engeller.

**WireGuard tüneli uygulamadan bağımsız çalışır.** Süre dolduğunda veya pencerede erişimi kapattığınızda tüneli WireGuard’da da kapatın ya da oraya yeni profili ekleyin: eski profil siz kaldırana kadar çalışmaya devam eder. Diğer bağlantı noktaları bu bilgisayarın güvenlik duvarıyla kapatılır; bu yüzden bağlanmadan önce onu ayarlayın.

## 1. WireGuard · UDP 51820

Evdeki bilgisayarı uyanık tutun. HOST yerine dışarıdan erişilebilen bir WireGuard adresi yazın. CGNAT arkasındaysanız hazır bir aktarıcı gerekebilir (`--endpoint` yerine `--relay HOST:PORT`). Önizleme, bağlantı noktası açmadan veya erişilebilirliği denemeden girdilerinizi kontrol eder. Adres vermezseniz varsayılan olarak bu bilgisayara yerel bir adres kullanılır.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

Aynı ev bilgisayarında ve aynı veri klasörüyle iki dakika içinde CODE yerine önizlemeden aldığınız onay kodunu yazın. İki komutu sırasıyla çalıştırın. İkinci komut girdi beklerken tek kullanımlık bileti yapıştırın. Varsayılan olarak 15 dakika sonra süresi dolar.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Diğer cihaza yalnızca oluşan istemci profilini özel olarak gönderin ve WireGuard’a içe aktarın. Sonraki komuttan alınan ana bilgisayar profilini evdeki bilgisayarda tutun. Profili orada uygulayın ve bağlanmadan önce güvenlik duvarınızla erişimi sınırlayın. Komutlar yalnızca dosya hazırlar. WireGuard, yönlendirme ve bağlantı noktası kısıtlamaları ayrıca ayarlanmalıdır. Bu doğrudan bağlantı mevcut VPN’in dışında çalışır. Korumanızla çakışıyorsa kapalı tutun.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Tüneli kapatın, kimliği bulun ve PEER_ID yerine yazın. Erişim iptal edildikten veya süresi dolduktan sonra güncellenmiş ana bilgisayar profilini uygulayın ya da eş cihazı WireGuard’dan kaldırın. Daha önce içe aktarılan kopya güncellenene kadar etkin kalır.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Minecraft sunucusu VPN veya proxy'yi reddediyor](minecraft.tr.md) · [Seyahatte ev internetini kullanın](home-exit.tr.md)

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
