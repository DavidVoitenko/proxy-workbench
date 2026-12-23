---
layout: guide
lang: tr
title: "Kendi proxy listenizi kontrol edin"
description: "Listenizi yapıştırın ve hangi proxy'lerin size gereken siteyi açtığını görün."
entrance: proxies
order: 13
---

# Kendi proxy listenizi kontrol edin

[English](check-my-list.md)

Elinizde bir proxy listesi var ve hangilerinin size gereken siteyi açtığını öğrenmek istiyorsunuz.

**Size gereken düğme: Bul ve kontrol et**

## Ne yapmalısınız

1. Proxy Workbench'i açın ve solda **Kaynaklar** bölümünü seçin. Uygulama sizde henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download).
2. **Kaynaklardan proxy yükle** kutusunun işaretini kaldırın. Böylece uygulama herkese açık listelerden hiçbir şey eklemez.
3. **Kendi listenizi ekleyin** başlığının altına proxy'lerinizi yapıştırın, her satıra bir tane. Şöyle görünürler: `203.0.113.5:8080` veya `socks5://203.0.113.5:1080`. İsterseniz **↑ TXT dosyası seç** düğmesine de tıklayabilirsiniz.
4. Solda **Tarama** bölümünü seçin ve henüz açık değilse **Hızlı başlangıç** başlığına tıklayın.
5. **Proxy ne için gerekli?** listesinden **Web sitem** seçeneğini seçin ve kontrol etme izniniz olan bir sitenin adresini yazın.
6. **Bulunca durdur** alanına listenizde kaç proxy olduğunu yazın. Yoksa uygulama 20 tane bulunca durur.
7. **Bul ve kontrol et** düğmesine tıklayın. Alttaki satır, çalışan proxy'leri sayar.
8. Onları almak için **Kopyala**, her birinin hızını görmek için **Sonuçlar** düğmesine tıklayın.

![Kaynaklar sayfası: solda herkese açık listeler, sağda kendi listeniz](../assets/screenshots/sources-dark.png)

## İşe yaramadıysa

- **Proxy'lerinizin kullanıcı adı ve parolası var.** Bu liste onları kabul etmez. Bunun yerine [Proxy’lerim](../personal.md) bölümünü kullanın.
- **Hiçbir şey bulunamadı.** Nedenlerini görmek için **Sonuçlar** bölümünü açıp **Başarısız** seçeneğini seçin. Satırlarda protokol yazmıyorsa **Kaynaklar** bölümünde **Protokolü olmayan adresler için HTTP, SOCKS4 ve SOCKS5 dene** kutusunu işaretleyin.
- **Size ait olmayan adresler var.** Uygulama daha önce topladıklarını hatırlar.
- **Listenin tamamını kontrol etmeye süre yetmedi.** Bu hızlı kontrol üç dakika sonra durur. Uzun bir liste için **Tarama** sayfasındaki tam formu kullanın. [Kılavuz](../manual.en.md#check) bunu anlatıyor.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
