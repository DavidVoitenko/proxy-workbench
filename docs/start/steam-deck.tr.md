---
layout: guide
lang: tr
title: "Steam Deck: ilk güncelleme ve Gaming Mode'da VPN"
description: "Yeni bir Steam Deck'i VPN ağı üzerinden güncelleyin ve SteamOS'u değiştirmeden Gaming Mode'da WireGuard VPN'i etkin tutun."
entrance: open
order: 19.5
---

# Steam Deck: ilk güncelleme ve Gaming Mode'da VPN

[English](steam-deck.md)

Yeni bir Steam Deck kısıtlı bir ağda ilk güncellemesini indiremiyor ya da Gaming Mode'a döndüğünüzde VPN bağlantınız kopuyor.

## İlk açılış ve güncelleme

İlk kurulum ekranında proxy alanı yoktur ve sıradan bir Android erişim noktası VPN'i atlar. Steam Deck'i zaten VPN taşıyan bir ağa bağlayın:

- [Kendi sunucunuzun bağlı olduğu bir yönlendirici](home-router.tr.md) veya [Linux üzerinde bir ev ağ geçidi](home-gateway.tr.md).
- Proxy Workbench çalışan, **Tüm bilgisayar** açık ve erişim noktası için internet paylaşımı ayarlanmış bir Windows bilgisayar (bkz. [Xbox](xbox.tr.md)).

[Valve rehberine](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28) göre LCD modeller pil saklama modunda gelir: Deck'i açmadan önce kısa süre güç adaptörünü takın.

## Gaming Mode'da VPN

Desktop Mode'da bir WireGuard profili eklemek, salt okunur SteamOS sistem dosyalarını değiştirmeden onu NetworkManager içinde saklar ([Steam Deck Desktop FAQ](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. STEAM → Power → Switch to Desktop yolunu izleyin (sağ dokunmatik yüzey fareyi hareket ettirir; STEAM + X klavyeyi açar).
2. [Kendi sunucunuz](i-have-a-key.tr.md) için bir WireGuard `.conf` dosyası kaydedip Steam Deck'e kopyalayın.
3. System Settings → Connections (veya Network) → + → Import VPN connection bölümünü açın, `.conf` dosyasını seçin ve kaydedin.
4. Yeni VPN bağlantısında Connect düğmesine tıklayın ve tarayıcıda bir sitenin açıldığını kontrol edin.
5. Masaüstündeki Return to Gaming Mode simgesine çift tıklayın. Mod değiştirdikten sonra VPN'in hâlâ etkin olduğunu kontrol edin. Uyku modundan veya yeniden başlatmadan sonra açık kalacağını varsaymayın. Kapatmak için Desktop Mode'a dönün ve bağlantıyı kesin.

Kendi sunucunuz yoksa Desktop Mode ağ ayarlarında [Android VPN’i paylaş](share-from-phone.tr.md) veya bir bilgisayardan aldığınız **Adres** ve **Bağlantı noktası** bilgileriyle elle bir HTTP/HTTPS proxy ayarlayabilirsiniz. Yalnızca proxy'yi kullanan uygulamalar TCP trafiğini oradan gönderir. UDP üzerinden çalışan çevrim içi oyunlar adresinizi gösterebilir.

## İşe yaramadıysa

- Uyku modundan veya güncellemeden sonra VPN kayboldu. Desktop Mode'a geçin ve kayıtlı WireGuard profilini yeniden bağlayın. VPN araçlarını `pacman` ile kurmayın; çünkü SteamOS güncellemeleri sistem düzeyindeki değişiklikleri siler.
- Paylaşımı durdurduktan sonra internet yok. Desktop Mode ağ ayarlarında elle ayarlanan proxy'yi kapatın.
- İlk güncelleme takılıyor. VPN'li bir yönlendiriciye kablolu Ethernet adaptörüyle bağlanmayı ya da daha yakın bir sunucuyu deneyin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
