---
layout: guide
lang: tr
title: "Anahtarım da sunucum da yok"
description: "Engellenen bir siteyi ücretsiz açın: anahtar, sunucu ve hesap gerekmez."
entrance: open
order: 3
---

# Anahtarım da sunucum da yok

[English](no-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3'ten yeni bir sürüm gerekiyor.** Sürüm numarası, uygulama sayfasının en altında yazar. [Sürümler listesinde](https://github.com/DavidVoitenko/proxy-workbench/releases) daha yenisi yoksa bu düğmeler uygulamaya henüz gelmemiş demektir.
<!-- {% endcomment %} -->

Uygulama siteyi kendi başına açmayı dener: anahtar olmadan ve kimsenin sunucusunu kullanmadan. Bu ücretsizdir. Bazı engellerde işe yarar, bazılarında yaramaz, bu yüzden denemeniz gerekir.

**Size gereken düğme: Yol bul**

## Ne yapmalısınız

1. Proxy Workbench'i açın ve solda **Açık internet** bölümünü seçin. İlk seferinde **Engellenen siteleri açmak** seçeneğine tıklayın. Uygulama sizde henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download).
2. **Anahtarım yok** düğmesine tıklayın. Yolların listesi açılır.
3. **Siteyi sunucusuz aç** başlığına tıklayın ve sitenin adresini yazın.
4. **Yol bul** düğmesine tıklayın. Uygulama birkaç yolu sırayla dener. Biri işe yararsa **Açık.** sözcüğüyle başlayan bir mesaj görürsünüz. İçindeki sayılar size gerekmez.
5. Mesajın altındaki **Tarayıcı ve programların çoğu için kullan** düğmesine tıklayın. İlk seferinde uygulama kendi eksik parçasını indirir, yaklaşık 20 MB.
6. **Bağlandı. Siteleri açabilirsiniz** yazısını bekleyin, sonra siteyi açın.

<!-- screenshot: ../assets/screenshots/open/no-key-found.png | alt: Site için bir yol bulundu, Tarayıcı ve programların çoğu için kullan düğmesi görünüyor -->

Bir site daha mı gerekiyor? Onun için 3–5. adımları tekrarlayın. Diğer bütün siteler eskisi gibi doğrudan açılır. İşiniz bitince **Bağlantıyı kes** düğmesine tıklayın.

**Neyi gizlemez.** Siteler IP adresinizi görmeye devam eder, internet sağlayıcınız da hangi sitelere girdiğinizi görür. IP adresi, bağlantınızın numarasıdır. Sağlayıcınızı ve aşağı yukarı hangi şehirde olduğunuzu gösterir, sokağınızı göstermez.

*Meraklısına:* birçok engel siteyi adından tanır. Uygulama bu adı parçalar hâlinde gönderir, bazı filtreler de onu fark etmez.

## İşe yaramadıysa

**“Bu site için hiçbir yol işe yaramadı”** yazısı, birinin sunucusuna ihtiyacınız olduğu anlamına gelir. Şunları sırayla deneyin.

- **Tor.** Ücretsizdir, gizliliği korur, ama yavaştır. [torproject.org](https://www.torproject.org/) adresinden indireceğiniz Tor Browser gerekir. O site de mi engelli? gettor@torproject.org adresine `windows` veya `osx` sözcüğünü gönderin, Tor'un kendi robotu size bağlantılar yollar. Sonra buraya dönün, aynı listede **Tor** başlığını açın ve **Aç** düğmesine tıklayın. Tor'un açık olduğu yazınca üstteki büyük **Bağlan** düğmesine tıklayın. Sağlayıcınız Tor kullandığınızı fark edebilir, ama hangi siteleri açtığınızı göremez.
- **Ücretsiz Cloudflare WARP anahtarı.** Sayfanın altındaki **Daha fazla** bölümündedir. Koşulları okuyun, kutuyu işaretleyin, **Anahtar al**, ardından **Bağlan** düğmesine tıklayın. VPN'leri engelleyen ağlar çoğu zaman bunu da engeller.
- **Yurt dışındaki bir arkadaş veya akraba.** [İnternetini sizinle paylaşabilir](help-relatives.tr.md).
- **[Kendi sunucunuz](own-server.tr.md).** Ücretlidir, ama onu sizden başka kimse kullanmaz.
- **Herkese açık sunucular.** Son çaredir, çünkü onları tanımadığınız kişiler işletir. Sahibi hangi siteleri açtığınızı görür. Onların üzerinden asla parola girmeyin ve bankanızı açmayın.

Yalnızca bankalar ve devlet hizmetleri açılıyorsa [Yalnızca izin verilen birkaç site açılıyor](allowed-sites-only.tr.md) sayfasını okuyun.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
