---
layout: guide
lang: tr
title: "Gazeteciler için bir not"
description: "VPN neyi korur, neyi gizlemez ve ne zaman Tor Browser kullanmalısınız?"
entrance: open
order: 4.3
---

# Gazeteciler için bir not

[English](for-journalists.md)

Hassas kaynaklarla veya engelli sitelerle çalışıyorsunuz ve VPN’in neyi koruduğunu, neyi açıkta bıraktığını ve ne zaman Tor gerektiğini bilmeniz gerekiyor.

1. Herhangi bir VPN’in sınırlarını bilin. VPN, güveni internet sağlayıcınızdan sunucu sahibine aktarır. Kaynaklar, taslaklar, hesaplar veya parolalar için asla yabancıların ücretsiz sunucularını kullanmayın ([Ne kadar güvenli?](is-it-safe.tr.md)). Sağlayıcınız yine de VPN kullandığınızı anlayabilir ve oturum açtığınız her site hesabınızı bilir.
2. Günlük işler için kendi sunucunuzu veya iki adımlı yolu kullanın. Öncelikle [kendi sunucunuzu](own-server.tr.md) tercih edin. Tek bir sunucunun hem adresinizi hem de sitelerinizi görmemesi gerekiyorsa **Çift** veya **Mühürlü** korumayı seçin (bilgisayarda **İnternet → Tüm yöntemler ve ayarlar → Koruma: normal, mühürlü veya çift**; Android’de **Daha fazla → Koruma**; [Çift koruma](../vpn/double-protection.md) sayfasına bakın) ve kesinti korumasıyla birlikte **Tüm bilgisayar** seçeneğini açın ([VPN üzerinden nelerin geçeceğini seçin](whole-computer.tr.md)).
3. Bir kimliği veya kaynağı korumak için Tor Browser kullanın. Normal bir tarayıcı VPN üzerinden veya uygulamanın **Tor üzerinden** yolunda bile çerezleri ve parmak izlerini açıkta bırakır. Resmi [Tor Browser](https://www.torproject.org/download/) uygulamasını indirin ve [Tor Browser Kılavuzu](https://tb-manual.torproject.org/) sayfasını okuyun. Daha hızlı yollar işe yaramadığında Proxy Workbench köprülerle **Tor üzerinden** yolunu da kullanabilir ([Tor ve WARP](../vpn/tor-and-warp.md)), ancak ağ yine de Tor kullandığınızı fark edebilir.
4. VPN simgesi risk oluşturuyorsa telefonun görünürlüğünü azaltın. Android’de nötr bir simge ve ad (Hesap Makinesi, Notlar, Hava Durumu veya Saat), uygulama kilidi veya **Her şeyi sil** için **Daha fazla → Dikkat çekmeyen bir uygulama** bölümünü açın. Android yine de sistem ayarlarında gerçek adı ve bağlıyken durum çubuğunda VPN simgesini gösterir.
5. İndirmeler engelli olduğunda uygulamayı çevrimdışı paylaşın. Yerel Wi-Fi veya USB bellekte şifreli bir `.pwopen` dosyası için adımları izleyin ([İnternetsiz paylaşma](without-internet.tr.md)).

## Bir şeyler ters gittiyse

Hassas veri göndermeyi bırakın. Gönderiler ve yıldızlar hesap adınızın yanında herkese açık göründüğü için hassas ayrıntıları GitHub’da açıkça paylaşmayın. Yabancı bir sunucuda giriş bilgileri girdiyseniz veya bir [sertifika uyarısı](certificate-error.tr.md) gördüyseniz [Ne kadar güvenli?](is-it-safe.tr.md) sayfasındaki kurtarma adımlarını izleyin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
