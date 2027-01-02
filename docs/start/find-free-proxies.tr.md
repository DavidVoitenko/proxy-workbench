---
layout: guide
lang: tr
title: "Çalışan ücretsiz proxy'ler bulun"
description: "Açık listelerden ücretsiz proxy'leri toplayın ve ihtiyacınız olan siteyi açanları ayırın."
entrance: proxies
order: 20
---

# Çalışan ücretsiz proxy'ler bulun

[English](find-free-proxies.md)

Proxy, isteklerinizi ileten başka birinin bilgisayarıdır. Site sizin adresiniz yerine o bilgisayarın adresini görür. Açık listelerde binlerce ücretsiz proxy bulunur ama çoğu çalışmaz. Uygulama yeterli sayıda çalışan proxy bulana kadar dener.

Uygulama birkaç saat önce denetlenmiş bir listeyle başlar; bu liste yoksa diğer açık listelere geçer. Her durumda her proxy'yi kendi cihazınızda bir kez daha denetler.

> **Engelli siteler açılsın mı istiyorsunuz?** Bunun yerine [tek düğmeye basın](connect.tr.md); daha kolay ve hızlıdır.

Bu işlem bilgisayarda ve [Android telefonda](#android-telefonda) yapılabilir.

**İhtiyacınız olan düğme: Bulun**

## Ne yapmalısınız

1. Proxy Workbench'i açıp soldan **Test** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Proxy'lerin açması gereken sitenin adresini yazın veya alanı boş bırakın. Yalnızca kontrol etme izniniz olan siteleri kontrol edin.
3. **Bulun** düğmesine basın. Alttaki satır sayar: **Bulundu 7 / 20**. Arama üç dakikaya kadar sürer.
4. **Kopyala** düğmesine basın. Çalışan adresler artık panonuzdadır; her satırda bir adres bulunur.
5. Adreslerden birini veya programınız listeleri kabul ediyorsa listenin tamamını programınızın proxy ayarlarına yapıştırın. Ya da uygulamanın adresler arasında geçiş yapmasını sağlayın: [Programım için tek adres](one-address.tr.md).

![Uygulama çalışan proxy'ler buldu](../assets/screenshots/open/quick-start-found.tr.webp)

## Ülke tablosundan

- **Uygulamada.** **İnternet → Ülkeler** bölümünü açın ve bir ülkenin yanındaki proxy simgesine ya da ülke sayfasındaki **Bu ülkenin proxy’leri** düğmesine basın. **Proxy** bölümü o ülke seçili olarak açılır. Arama kendiliğinden başlamaz: liste boşsa uygulama **Aramayı başlat** düğmesini sunar.
- **Web sitesinde.** [Ülkeye göre proxy’ler](https://proxyworkbench.com/proxies-country.tr.html) sayfasında bir karttaki **Bu ülkenin proxy’leri** düğmesi, o ülkenin hazır adreslerini tek tıkla her satırda bir adres olacak şekilde kopyalar. Ülkenin tam listesini ve protokol filtresini açmak için ülke adına tıklayın.

## Android telefonda

1. [Workbench VPN](phone-android.tr.md) uygulamasında **Daha fazla**, ardından **Ücretsiz proxy’ler** seçeneğine dokunun.
2. **Proxy bul** düğmesine dokunun. İlk proxy'ler genellikle on saniye içinde gelir. Arama 30 proxy bulunduğunda, dört dakika sonra veya sayfadan ayrıldığınızda biter.
3. Belirli bir ülke ya da yalnızca **HTTP** veya **SOCKS5** mi gerekiyor? Listenin üstünden seçin.
4. Adresini kopyalamak veya onun üzerinden bağlanmak için proxy'ye dokunun. **Tümünü kopyala** listenin tamamını alır.

**Bilmeniz gereken bir şey var.** Ücretsiz proxy'leri yabancılar işletir. Bu proxy'ler üzerinden parola girmeyin ve bankanızı açmayın.

## İşe yaramadıysa

- **Az proxy bulundu veya hiç bulunmadı.** **Diğer ayarlar** bölümünü açın, **Ülkeler** alanını boşaltın, **Etkin tüm kaynaklar** kutusunu işaretleyip yeniden **Bulun** düğmesine basın.
- **Telegram veya YouTube açılmıyor.** **Diğer ayarlar** bölümünü açıp **Proxy ne için gerekli?** alanında ilgili hizmeti seçin ve yeniden arayın.
- **Yavaşlar veya siteler sizi robot sanıyor.** **Bulun** altında **Yalnızca hızlı** veya **Yalnızca temiz** seçeneğini işaretleyip yeniden arayın. Arama daha uzun sürer.
- **“Hizmet kullanılamıyor.”** Sitenin kendisi yanıt vermiyor ya da beklemenizi istiyor olabilir. Adresini kontrol edip daha sonra deneyin.
- **Bir saat önce çalışıyorlardı, şimdi çalışmıyorlar.** Ücretsiz proxy'lerde bu normaldir. Kullanmadan hemen önce yeniden kontrol edin.
- **Bir proxy'nin neden çalışmadığını öğrenmek istiyorsunuz.** Soldan **Proxy** bölümünü seçin, **Diğer ayarlar** bölümünü açıp **Başarısız** seçeneğini belirleyin.
- **Arama sırasında ev interneti yavaşlıyor.** Aynı anda çok sayıda bağlantı küçük bir yönlendiriciyi zorlayabilir. Yönlendirici bağlantıları reddederse uygulama aramayı yavaşlatır. Aramanın bitmesini bekleyin.
- **Soldaki adlar farklı.** **Gelişmiş mod** açıktır. Bu sayfada anlatılan basit görünüme dönmek için üstteki düğmeye basın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
