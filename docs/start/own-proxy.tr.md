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

Bir proxy satın aldınız: satıcı size adres, bağlantı noktası, kullanıcı adı ve parola gönderdi. Satıcının mesajını düzenlemenize gerek yok. Uygulama tek satırı, tabloyu, “Login: … Password: …” yazan e-postayı ve Telegram bağlantısını anlayabilir.

**Size gereken düğme: Denetle ve bağlan**

## Bilgisayarda

1. Satıcının gönderdiği her şeyi kopyalayın.
2. Proxy Workbench'i açın ve soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. **Kendi proxy’m var** düğmesine basıp bilgileri yapıştırın.
4. **Denetle ve bağlan** düğmesine basın. Uygulama proxy türünü bulur, sitelerin açıldığını denetler ve bağlanır.
5. **Bağlandınız** yazısını görünce ülkeye bakın. Satıcının söylediği ülke değilse uygulama size bildirir.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Satıcının mesajı alanda, altında Denetle ve bağlan düğmesi" width="440">

## Telefonda

- **Android:** [Workbench VPN](phone-android.tr.md) uygulamasında **Daha fazla**, ardından **Kendi sunucum veya proxy** seçeneğine dokunun. Satıcının gönderdiği satırı yapıştırıp **Denetleyin ve bağlanın** düğmesine dokunun.
- **iPhone:** Proxy'yi bilgisayara ekleyin, ardından [bir kodla telefona aktarın](phone-iphone.tr.md#3-kendi-proxym).

## Tek adres veya birden fazla adres

- **Birden fazla proxy.** Hepsini, her satıra bir tane gelecek şekilde yapıştırın. Uygulama en hızlısını kullanır, çalışmazsa diğerine geçer. Ücretsiz sunuculara izin verdiyseniz, sizinkilerden hiçbiri yanıt vermediğinde bunlardan birini kullanır.
- **Her zaman aynı adres.** **Tüm yöntemler ve ayarlar → Deneyimli kullanıcılar için → Sunucularım** bölümünü açıp proxy'nin yanındaki **Kullan** düğmesine basın. Uygulama onu kullanmaya devam eder.
- **Her bağlantıda yeni adres.** Bu, tarayıcılar için değil programlar içindir: [Programım için tek adres](one-address.tr.md).
- **Uzun bir listeyi kendi sitenizde denetleyin.** [Kendi listemi denetle](check-my-list.tr.md) sayfasına bakın.

**Bilmeniz gereken bir şey var.** Satıcı hangi siteleri açtığınızı görebilir. Normal bir proxy bunu ağınızdan da gizlemez.

## İşe yaramadıysa

- **“Yanlış kullanıcı adı veya parola”.** Bilgileri yeniden kopyalayın. Bazı satıcılar yalnızca hesabınızda belirttiğiniz adresten bağlantıya izin verir.
- **Proxy yanıt vermiyor.** Hesabınızda ücretinin ödendiğini ve açık olduğunu denetleyin.
- **Uygulama proxy türünü soruyor.** Satıcının mesajında HTTP, HTTPS veya SOCKS5 olup olmadığına bakıp doğru türü seçin.
- **SOCKS4.** Bu eski tür VPN ile kullanılamaz. Satıcıdan SOCKS5 isteyin.
- **Site adresi kabul etmiyor.** Aynı proxy'yi çok kişi kullanıyor olabilir. Satıcıdan başka bir adres isteyin.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
