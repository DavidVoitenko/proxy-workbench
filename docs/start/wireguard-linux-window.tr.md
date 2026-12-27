---
layout: guide
lang: tr
title: "Linux'ta pencereli WireGuard"
description: "WireGuard veya AmneziaWG .conf dosyanızı Linux'ta Proxy Workbench penceresinden bağlayın."
entrance: expert
order: 37
---

# Linux'ta pencereli WireGuard

[English](wireguard-linux-window.md)

Linux'ta bir WireGuard `.conf` dosyanız var ve `wg-quick` komutunu elle çalıştırmak yerine Proxy Workbench penceresinden bağlanmak istiyorsunuz.

Proxy Workbench, Linux'ta bir `.conf` dosyasını kullanmak için şimdiden iki yöntem destekler: **İnternet** penceresine yapıştırmak (hem WireGuard hem AmneziaWG desteklenir) veya NetworkManager içinde geçici bir profil kaydetmek.

1. Linux'ta Proxy Workbench'i açın ve soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. `.conf` dosyanızı bir metin düzenleyicide açın ve tamamını (`[Interface]` ve `[Peer]` bölümlerinin ikisini de) kopyalayın. Dosyayı terminalden bir kez okumayı tercih ederseniz `proxy-workbench unblock add --file tunnel.conf` komutunu çalıştırıp 3. adımı atlayın.
3. **Kendi proxy’m var** düğmesine basın, içeriği alana yapıştırın ve **Denetleyin ve bağlanın** düğmesine basın.
4. **Bağlandınız** yazısını bekleyin. Tarayıcı dışındaki uygulamaları da WireGuard üzerinden göndermek için **Tüm yöntemler ve ayarlar** bölümünü açıp **Tüm bilgisayar** seçeneğini açın (bkz. [VPN'den nelerin geçeceğini seçin](whole-computer.tr.md)).
5. Normal internetinize dönmek istediğinizde **Bağlantıyı kes** düğmesine basın.

## Yerel NetworkManager modu (anahtar yapıştırmadan)

Anahtarları bir metin kutusuna yapıştırmadan tüneli Linux NetworkManager'ın yönetmesini istiyorsanız Desktop'ı `PROXY_WORKBENCH_HOST_VPN=1` ile başlatın (NetworkManager, `nmcli`, JSON destekli `busctl` ve PyGObject gerekir). Ağ geçidine LAN erişimini kapatın, **Geçit → Geçici WireGuard** bölümünü açın, `.conf` dosyanızın tam yolunu girin (izinler `0400` veya `0600`), ardından **Kaydı gözden geçir → Profili kaydet** ve **Bağlantıyı gözden geçir → VPN'e bağlan** seçeneklerine basın. Tüm gereksinimler: [WireGuard profile guide](../vpn/wireguard-profile.md) (Rusça).

## İşe yaramadıysa

- **Metin tanınmıyor.** Hem `[Interface]` (`PrivateKey`, `Address`) hem de `[Peer]` (`PublicKey`, `Endpoint`) bölümlerini eksiksiz kopyaladığınızdan emin olun.
- **Linux'ta Tüm bilgisayar gizli.** `polkit` (`pkexec`) kurun ve Proxy Workbench'i yeniden başlatın.
- **Geçici WireGuard dosyayı reddediyor.** `chmod 600 file.conf` çalıştırın, ağ geçidi LAN erişimini kapatın ve `PreUp`/`PostUp` komutlarını veya AmneziaWG alanlarını kaldırın. AmneziaWG için yukarıdaki **İnternet** sekmesi adımlarını kullanın.
- **Anahtarları gizli tutmanız gerekiyor.** Bir `.conf` dosyasını veya anahtarlarını asla sohbette ya da herkese açık raporlarda paylaşmayın.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
