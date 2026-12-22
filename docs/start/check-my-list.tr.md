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

**İhtiyacınız olan düğme: Bul ve kontrol et**

## Ne yapmalısınız

1. Proxy Workbench'i açıp soldan **Kaynaklar** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download).
2. **Kaynaklardan proxy yükle** seçeneğinin işaretini kaldırın. Böylece uygulama açık listelerden hiçbir şey eklemez.
3. **Kendi listenizi ekleyin** alanına proxy'lerinizi satır satır yapıştırın. Şöyle görünürler: `203.0.113.5:8080` veya `socks5://203.0.113.5:1080`. **↑ TXT dosyası seçin** düğmesine de basabilirsiniz.
4. Soldan **Tarama** bölümünü seçip henüz açık değilse **Hızlı başlangıç** düğmesine basın.
5. **Ne gerekiyor?** alanında **Web sitem** seçin ve kontrol etme izniniz olan sitenin adresini yazın.
6. **Bul ve kontrol et** düğmesine basın. Alttaki satır çalışan proxy'leri sayar.
7. Proxy'leri almak için **Kopyala** düğmesine basın veya her birinin hızını görmek için **Sonuçlar** bölümünü açın.

![Kaynaklar sayfası: solda açık listeler, sağda kendi listeniz](../assets/screenshots/sources-dark.png)

## İşe yaramadıysa

- **Proxy'leriniz kullanıcı adı ve parola istiyor.** Bu liste bunları kabul etmez. Bağlanmak için [Kendi proxy'm](own-proxy.tr.md) sayfasını, çok sayıda proxy kontrol etmek için [Proxy'lerim](../personal.md) sayfasını kullanın.
- **Uygulama 20'de durdu.** **Bulduktan sonra dur** alanına listenizdeki proxy sayısını yazın.
- **Hiçbir şey bulunmadı.** Nedenleri görmek için **Sonuçlar** bölümünü açıp **Başarısız** seçeneğini seçin. Satırlarda protokol yoksa **Protokolü olmayan adreslerde HTTP, SOCKS4 ve SOCKS5'i dene** seçeneğini **Kaynaklar** bölümünde işaretleyin.
- **Size ait olmayan adresler görünüyor.** Uygulama daha önce topladığı adresleri hatırlıyor.
- **Zamanında hepsi kontrol edilmedi.** Bu hızlı denetim üç dakika sonra durur. Uzun bir liste için **Tarama** sayfasındaki tam formu kullanın. [Kılavuzda](../manual.en.md#check) ayrıntıları bulabilirsiniz.
