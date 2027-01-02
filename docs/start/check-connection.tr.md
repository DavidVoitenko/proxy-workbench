---
layout: guide
lang: tr
title: "Hızı ve adresi kontrol edin"
description: "Tek bir düğmeyle sunucunun hızını, sitelerin adresini nasıl gördüğünü ve VPN dışına veri çıkıp çıkmadığını öğrenin."
entrance: open
order: 13
---

# Hızı ve adresi kontrol edin

[English](check-connection.md)

Bağlandınız ve sunucunun iyi çalışıp çalışmadığını mı merak ediyorsunuz? Tek düğmeyle üç sorunun yanıtını alın: Hızlı mı, siteler bu adresi kabul ediyor mu, VPN dışına veri çıkıyor mu?

**Aradığınız düğme: Hız ve adres temizliği**

## Bu tarayıcıdaki bağlantıyı kontrol edin

[VPN açık mı?](https://proxyworkbench.com/vpn-check.tr.html) sayfasını açın. **Ayrıntılı denetle** isteğe bağlıdır. Bu kontrol bash.ws üzerinden DNS'i, Cloudflare STUN üzerinden WebRTC'yi ve Cloudflare üzerinden görünen adresinizi denetler. Bu hizmetler kontrol için kullanılan adresi görür. Bitirmek için sayfayı kapatın. Tarayıcı sonucu, başka bir uygulamanın nasıl bağlandığını doğrulayamaz.

Bilgisayarda **Çıkış adresinden**, uygulamanın sitelerin gördüğü adresi kontrol ettiğini gösterir. **Listeden** ve **Ad veya sunucu adresinden** ise ipuçlarıdır. Kontrol zamanına bakın. **Henüz kontrol edilmedi**, henüz ölçüm yapılmadığı anlamına gelir.

## Bilgisayarda

1. Proxy Workbench'i açın ve soldan **İnternet**'i seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenli biçimde açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Bağlan**'a basın.
2. **Hız ve adres temizliği**'ne basın. Üç kart sırayla dolar. Genellikle yarım dakikadan kısa sürer.
3. Bir karttaki sonuç kötü mü? O kartta **Başka sunucu**'ya basın. Uygulama sıradaki sunucuya geçip yeniden kontrol eder.

<img src="../assets/screenshots/open/speed-check.tr.webp" alt="Hız, temiz adres ve sızıntılar için üç kart" width="440">

## Android telefonda

1. [Workbench VPN](phone-android.tr.md) içinde **Bağlandı** yazmasını bekleyin, sonra **Daha fazla** ve **Hız ve adres**'e dokunun. Ana sayfadaki trafik kartı da aynı sayfayı açar.
2. **Denetle**'ye dokunun. Yaklaşık yarım dakika sürer ve en fazla 25 MB veri kullanır. Mobil veri kullanıyorsanız uygulama önce sorar.
3. Sonuç kötü mü? **Başka sunucu**'ya dokunun ve başka bir ülke ya da sunucu seçin.

## Bu ifadeler ne anlama geliyor?

- **Hız.** **Mükemmel** (Android’de **Hızlı**) 4K video için yeterlidir. **İyi**, HD video için; **Yavaş** ise yalnızca siteler ve mesajlar için uygundur.
- **Adres temizliği.** Sunucunun adresi kara listelerde mi, siteler bunu VPN adresi olarak mı tanıyor? Ücretsiz sunucularda bu sık görülür. ChatGPT ve alışveriş siteleri robot olmadığınızı kanıtlamanızı isteyebilir. Adres kara listedeyse başka sunucu seçin.
- **Sızıntılar.** Siteler VPN'i aşarak kendi adresinizi görebiliyor mu? **Sızıntı var** yazıyorsa yeniden bağlanın. Sorun sürerse başka sunucu seçin.
- **Öğrenilemedi, belirsiz, kontrol edilmedi.** Bu, sunucuda sorun olduğu anlamına gelmez. Bir hizmet yanıt vermemiş ya da iki hizmet farklı sonuç vermiş olabilir. Daha sonra yeniden deneyin.

**Bilmeniz gereken bir şey var.** Adresin temiz olması, sunucuyu işleten yabancı kişiyi güvenilir yapmaz. Ücretsiz sunucularda parola girmeyin, bankacılık işlemi yapmayın. Uygulama, sunucunun adresini dış hizmetlere sorar. Hangi hizmetleri kullandığını [Gizlilik](../privacy.md) sayfasında görebilirsiniz.

## Çalışmadıysa

- **Hangi sunucuyu seçerseniz seçin her şey yavaş.** Bağlantıyı kesin ve testi yeniden yapın. Bu kez uygulama normal internetinizin hızını ölçer.
- **Adres temiz görünmesine rağmen bir site sizi kabul etmiyor.** Site, veri merkezlerinin tüm adreslerini reddediyor olabilir. Ev interneti adresi kullanan [kendi proxy'niz](own-proxy.tr.md) daha çok işe yarayabilir.
- **Tarayıcıdaki aramalar.** Telefonda yapılan kontrol, tarayıcının içindeki sızıntıları göremez. Bilgisayardaki kontrol de yalnızca testi açtığınız tarayıcıya bakar.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
