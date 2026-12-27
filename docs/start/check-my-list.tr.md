---
layout: guide
lang: tr
title: "Kendi proxy listenizi kontrol edin"
description: "Listenizi yapıştırın ve ihtiyacınız olan siteyi hangi proxy'lerin açtığını görün."
entrance: proxies
order: 21
---

# Kendi proxy listenizi kontrol edin

[English](check-my-list.md)

Bir proxy listeniz var ve listedekilerden hangilerinin ihtiyacınız olan siteyi açtığını öğrenmek istiyorsunuz.

**İhtiyacınız olan düğme: Bulun**

## Ne yapmalısınız

1. Proxy Workbench'i açıp soldan **Kaynaklar** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Tüm genel listeler** seçeneğini kapatın. Böylece uygulama açık listelerden hiçbir şey eklemez.
3. **Diğer ayarlar** bölümünü açın. Proxy'lerinizi **Kendi listenizi ekleyin** alanına satır satır yapıştırın. Şöyle görünürler: `203.0.113.5:8080` veya `socks5://203.0.113.5:1080`. **↑ TXT dosyası seç** düğmesine de basabilirsiniz.
4. Soldan **Test** bölümünü seçin.
5. Kontrol etme izniniz olan sitenin adresini yazın.
6. **Bulun** düğmesine basın. Alttaki satır çalışan proxy'leri sayar.
7. Proxy'leri almak için **Kopyala** düğmesine basın veya her birinin hızını görmek için soldan **Proxy** bölümünü seçin.

![Kaynaklar sayfası: gruplar hâlindeki genel listeler, her birinin yanında bir anahtar](../assets/screenshots/open/sources.webp)

## Siteleri taklit eden proxy'ler

Bazı ücretsiz proxy'ler, yazdıklarınızı okumak için gerçek sitenin yerine sahte bir kopyasını gösterir. Uygulama bunları kendi kendine arar: sitenizi açan her proxy'den bilinen iki sitenin sertifikasını ister. Sahte sertifika gösteren bir proxy, “Web sitelerini taklit ediyor: sahte sertifika gösteriyor” nedeniyle **Başarısız** bölümüne gider. Parola gerektirmeyen sitelerde bile kullanmayın.

## İşe yaramadıysa

- **Proxy'leriniz kullanıcı adı ve parola istiyor.** Bu liste bunları kabul etmez. Bağlanmak için [Kendi proxy'm](own-proxy.tr.md) sayfasını, çok sayıda proxy kontrol etmek için [Proxy'lerim](../proxies/personal.md) sayfasını kullanın.
- **Uygulama 20'de durdu.** **Test** sayfasında **Diğer ayarlar** bölümünü açın ve **Bulunca durdur** alanına listenizdeki proxy sayısını yazın.
- **Hiçbir şey bulunmadı.** Nedenleri görmek için soldan **Proxy** bölümünü seçin, **Diğer ayarlar** bölümünü açıp **Başarısız** seçeneğini belirleyin. Satırlarda protokol yoksa **Kaynaklar** bölümünde **Diğer ayarlar**'ı açıp **Protokolü olmayan adresler için HTTP, SOCKS4 ve SOCKS5 dene** seçeneğini işaretleyin.
- **Size ait olmayan adresler görünüyor.** Uygulama daha önce topladığı adresleri hatırlıyor.
- **Zamanında hepsi kontrol edilmedi.** Bu hızlı denetim üç dakika sonra durur. Uzun bir liste için **Test** sayfasında **Diğer ayarlar** bölümündeki tam formu kullanın. [Kılavuzda](../program/manual.en.md#check) ayrıntıları bulabilirsiniz.
- **Soldaki adlar farklı.** **Gelişmiş mod** açıktır. Bu sayfada anlatılan basit görünüme dönmek için üstteki düğmeye basın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
