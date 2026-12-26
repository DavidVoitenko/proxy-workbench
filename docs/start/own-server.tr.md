---
layout: guide
lang: tr
title: "Kendi sunucunuzu kurun"
description: "Küçük bir sunucu kiralayın; uygulama onu yalnızca sizin kullandığınız bir VPN'e dönüştürsün."
entrance: expert
order: 31
---

# Kendi sunucunuzu kurun

[English](own-server.md)

Deneyimli kullanıcılar içindir. Başka bir ülkede küçük bir sunucu kiralarsınız, uygulama da onu ayarlar. Başkası kullanmaz; hız yalnızca size aittir.

> **Bu işlem diğer kılavuzlardan daha zordur.** İki komut yazmanız ve sunucu kiralayan bir şirkete ödeme yapmanız gerekir. Daha önce terminal açmadınız mı? Yanınızda oturup yardım edebilecek birinden destek alın.

**İhtiyacınız olan düğme: Sunucuyu ayarla**

## Önce sunucuyu kiralayın

1. Mac'te Terminal'i, Windows'ta PowerShell'i açın. `ssh-keygen -t ed25519` yazın ve sorular bitene kadar Enter'a basın. Bu, parola yerine sunucunuzu açan bir dosya oluşturur. Üzerine yazılsın mı diye sorarsa `n` yazın; zaten bir anahtarınız var.
2. `cat ~/.ssh/id_ed25519.pub` yazın. `ssh-ed25519` ile başlayan tek satırı kopyalayın.
3. Yurt dışında **Debian** veya **Ubuntu** kurulu en küçük sunucuyu kiralayın. Önce aylık ücrete bakın; yıllık değil, aylık ödeme yapın. Kopyaladığınız satırı sipariş sırasında SSH anahtarı sorulan yere yapıştırın.

## Sonra uygulamanın sunucuyu ayarlamasına izin verin

1. Proxy Workbench'i açıp soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Tüm yöntemler ve ayarlar** düğmesine, ardından **Deneyimli kullanıcılar için** ve **Kendi sunucunuzu kurun** seçeneklerine basın.
3. Yeni sunucunun adresini **Sunucu adresi** alanına yapıştırın. **Bu bilgisayardaki SSH anahtar dosyası** alanına `~/.ssh/id_ed25519` yazın.
4. **Örtü sitesi** alanına bulunduğunuz yerde açılan büyük bir yabancı sitenin adresini yazın. Dışarıdan bakanlar sunucunuz yerine o siteyi görür.
5. **Neyin değişeceğini gör** düğmesine basın. Parmak izini barındırma sitesindekiyle karşılaştırın. Farklıysa durun.
6. **Sunucuyu ayarla** düğmesine basıp **Tamamlandı** yazmasını bekleyin.
7. **Bağlan** düğmesine basın.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Sunucuda yapılacak değişikliklerin listesi ve parmak izi -->

**Bilmeniz gereken bir şey var.** Barındırma şirketi ödemeyi kimin yaptığını bilir; adresiniz ileride engellenebilir. `id_ed25519` dosyası sunucunuzu açar. Bu dosyayı kimseye göndermeyin.

<a id="işe-yaramadıysa"></a>

## İşe yaramadıysa

- **“Sunucuyla işlem yapılamadı.”** Adresi denetleyin. Bazı şirketlerde `root` yerine başka bir kullanıcı adı kullanılır; örneğin **Kullanıcı** alanına `ubuntu` yazın.
- **Yalnızca parola aldınız.** Barındırma sitesinde sunucunun konsolunu açıp oturum açın. `LINE` yerine kendi satırınızı koyarak şu komutu çalıştırın: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Barındırma sitesinde parmak izi görünmüyor.** Aynı konsolda `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` komutunu çalıştırın.
- **“Bu örtü sitesi uygun değil.”** Başka, büyük bir site yazın.
- **Çalışıyordu, sonra durdu.** **Sunucuyu denetle** düğmesine basın. Çalışıyorsa adres engellenmiş olabilir; barındırma şirketinden başka adres isteyin.
- **Artık ihtiyacınız yok.** **Sunucudan kaldır** düğmesine basın. Ödemeye devam etmemek için barındırma sitesindeki sunucuyu da silin.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
