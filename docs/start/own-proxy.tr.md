---
layout: guide
lang: tr
title: "Kendi proxy'm üzerinden bağlanın"
description: "Satıcının gönderdiği bilgileri yapıştırın. Uygulama proxy'yi sitelerinizde denetler ve bağlanır."
entrance: open
order: 4
---

# Kendi proxy'm üzerinden bağlanın

[English](own-proxy.md)

Bir proxy satın aldınız veya iş yerinizden aldınız. Satıcının mesajını düzenlemenize gerek yok. Uygulama tek satırı, tabloyu, “Login: … Password: …” yazan e-postayı ve Telegram bağlantısını anlayabilir.

**Size gereken düğme: Ekle ve bağlan**

## Bilgisayarda

1. Satıcının gönderdiği her şeyi kopyalayın.
2. Proxy Workbench'i açın ve soldan **Açık internet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download).
3. **Kendi sunucum veya proxy'm** düğmesine basıp bilgileri yapıştırın.
4. **Ekle ve bağlan** düğmesine basın. Uygulama proxy türünü bulur, sitelerin açıldığını denetler ve bağlanır.
5. **Bağlandınız** yazısını görünce ülkeye bakın. Satıcının söylediği ülke değilse uygulama size bildirir.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Denetimden sonra yapıştırılmış proxy; ülke ve yanıt süresi görünüyor" width="440">

## Telefonda

- **Android:** [Workbench VPN](phone-android.tr.md) uygulamasında **Daha fazla**, ardından **Kendi sunucum** ve **Proxy'niz var mı?** seçeneklerine dokunun.
- **iPhone:** Proxy'yi bilgisayara ekleyin, ardından [bir kodla telefona aktarın](phone-iphone.tr.md#1-kendi-sunucumla).

## Tek adres veya birden fazla adres

- **Birden fazla proxy.** Hepsini, her satıra bir tane gelecek şekilde yapıştırın. Uygulama en hızlısını kullanır, çalışmazsa diğerine geçer.
- **Her zaman aynı adres.** **Tüm yollar ve ayarlar → Anahtarlarımı seç veya denetle** bölümünden bir proxy seçin. Uygulama onu kullanmaya devam eder.
- **Her bağlantıda yeni adres.** Bu, tarayıcılar için değil programlar içindir: [Programım için tek adres](one-address.tr.md).
- **Uzun bir listeyi kendi sitenizde denetleyin.** [Kendi listemi denetle](check-my-list.tr.md) sayfasına bakın.

**Bilmeniz gereken bir şey var.** Satıcı hangi siteleri açtığınızı görebilir. Normal bir proxy bunu ağınızdan da gizlemez.

## İşe yaramadıysa

- **“Kullanıcı adı veya parola yanlış”.** Bilgileri yeniden kopyalayın. Bazı satıcılar yalnızca hesabınızda belirttiğiniz adresten bağlantıya izin verir.
- **Proxy yanıt vermiyor.** Hesabınızda ücretinin ödendiğini ve açık olduğunu denetleyin.
- **Uygulama proxy türünü soruyor.** Satıcının mesajında HTTP, HTTPS veya SOCKS5 olup olmadığına bakıp doğru türü seçin.
- **SOCKS4.** Bu eski tür VPN ile kullanılamaz. Satıcıdan SOCKS5 isteyin.
- **Site adresi kabul etmiyor.** Aynı proxy'yi çok kişi kullanıyor olabilir. Satıcıdan başka bir adres isteyin.
