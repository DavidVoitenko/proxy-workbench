---
layout: guide
lang: tr
title: "Engelli siteleri Android telefonda açın"
description: "Tek bir uygulama yükleyip bir düğmeye basın. Bilgisayar veya hesap gerekmez."
entrance: open
order: 2
---

# Engelli siteleri Android telefonda açın

[English](phone-android.md)

Telefonlar için ücretsiz Workbench VPN uygulaması var. Bilgisayar veya hesap gerekmez. Android 10 ve sonraki sürümler içindir.

> **Uygulama yeni.** Android uygulaması Android 10 ve 14 yüklü bir emülatörde denendi ve gerçek bir telefonda bağlandı. Gerçek engellemelerin olduğu bir ağda henüz denenmedi. Sizin telefonunuzda çalışmayabilir. İstediğiniz zaman silebilirsiniz.

**Size gereken düğme: Bağlan**

## Ne yapmalısınız

1. Telefonunuzdan [indirme sayfasını](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) açıp Android dosyasına dokunun. Dosya adı `.apk` ile biter. Yalnızca bu sayfadan indirin, sohbetten gelen dosyaları kullanmayın.
2. İnen dosyayı açın. Android, tarayıcınızın uygulama yüklemesine izin verip vermeyeceğini sorar. İzin verin ve **Yükle** düğmesine dokunun.
3. **Workbench VPN** uygulamasını açın. Önce **Başla**, sonra **Bağlan** düğmesine dokunun.
4. Uygulama ücretsiz sunucuları kullanıp kullanmayacağınızı sorar. **Anladım, bağlan** veya **Başkalarının sunucuları olmadan** seçeneğine dokunun.
5. Android uygulamanın trafiğinizi izleyebileceği konusunda uyarır. Her VPN için bu uyarı çıkar. Kabul edin.
6. **Bağlandı** yazısını görünce daha önce açılmayan siteyi açın.
7. 2. adımda verdiğiniz izni geri alın: telefon ayarlarında “bilinmeyen uygulamalar” diye arayın, tarayıcınızı seçip izni kapatın.

<img src="../assets/screenshots/open/android-on.webp" alt="Telefonda Workbench VPN: Bağlandı yazısı, ülke ve hız" width="260">

**Bilmeniz gereken bir şey var.** Ücretsiz sunucular başkalarına aittir. Sunucu sahibi hangi siteleri açtığınızı görebilir. Site gezmek ve video izlemek için kullanılabilir; parola ve banka işlemlerinde kullanmayın. Uygulama sunucusuz bir yol kullandığında internet sağlayıcınız da hangi siteleri açtığınızı görür.

## Uygulamada başka neler yapabilirsiniz

<p><img src="../assets/screenshots/open/android-countries.webp" alt="Ülkeler sayfası: En hızlı seçeneği ve liste, çubuklar her ülkenin ne kadar hızlı yanıt verdiğini gösteriyor" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="Kendi proxy’m sayfası ve Denetle ve bağlan düğmesi" width="260"></p>

- **Başka ülke seçin.** Alttaki **Ülkeler** düğmesine dokunup ülke seçin. Başlangıçta **En hızlı** seçilidir.
- **Bankayı VPN dışında bırakın.** **Daha fazla**, ardından **VPN kullanan uygulamalar** seçeneğine dokunup listedeki bankanın anahtarını kapatın.
- **Kendi proxy'niz.** **Daha fazla**, ardından **Kendi proxy’m** seçeneğine dokunun. Satıcının gönderdiği satırı yapıştırıp **Denetle ve bağlan** düğmesine dokunun. [Ayrıntılı bilgi](own-proxy.tr.md).
- **ChatGPT ve diğer yapay zekâ hizmetleri.** **Daha fazla**, ardından **Yapay zekâ hizmetleri** seçeneğine dokunun. İhtiyacınız olanları seçin; uygulama hepsinin kabul ettiği bir sunucu bulur. [Ayrıntılı bilgi](ai-services.tr.md)
- **Otomatik açın.** **Daha fazla**, ardından **Otomatik aç** seçeneğine dokunun. Sayfada Android ayarlarında yapmanız gereken iki adım gösterilir.
- **Uygulamayı yakındaki biriyle paylaşın.** **Daha fazla**, ardından **Uygulamayı paylaşın** seçeneğine dokunun. Diğer telefonun kodu kullanabilmesi için internet gerekir. İnternet yoksa **Wi-Fi ile paylaş** veya **Dosya olarak gönder** seçeneğini kullanın.
- **Adresinizi her zaman gizleyin.** **Daha fazla**, ardından **VPN kullanan siteler** seçeneğine dokunup **Adresimi her zaman gizle** ayarını açın. Siteler yalnızca sunucu üzerinden açılır. Android uygulamayı kendi kendine kapatırsa siteler adresinizi yeniden görür. Android VPN ayarlarındaki **VPN olmadan bağlantıları engelle** seçeneği bunu önler.
- **Yeni sürümleri alın.** Uygulama kendini günceller. Bazen Android onayınızı ister. Tüm güncelleme bilgileri **Daha fazla → Güncelleme** bölümündedir.

Uygulama size proxy listesi değil, bağlantı sağlar. Proxy bulup kopyalamak için [bilgisayar kullanın](find-free-proxies.tr.md).

<a id="işe-yaramadıysa"></a>

## İşe yaramadıysa

- **Telefon dosya konusunda uyarıyor.** Mağaza dışından yüklenen uygulamalarda “Bilinmeyen geliştirici” uyarısı olağandır. Telefon virüs olduğunu söyler veya uygulamayı zararlı olarak işaretlerse durun; korumayı kapatmayın.
- **Dosya yüklenmiyor.** Ayarlarda **Telefon hakkında** bölümünden Android 10 veya daha yenisi olduğunu denetleyin.
- **“Henüz bağlanılamadı”.** **Yeniden dene** düğmesine dokunun. **Başka ağ seç** düğmesi varsa ona da dokunup deneyin.
- **Bir site açılmıyor.** **Daha fazla**, ardından **Yardım** ve **Bir site açılmıyor mu?** seçeneklerine dokunup adresi yazın.
- **Başka bir VPN açık.** Android aynı anda yalnızca bir VPN'e izin verir. Diğer VPN'i kapatın.
- **Yalnızca bankalar gibi birkaç site açılıyor.** [Yalnızca izin verilen siteler açılıyor](allowed-sites-only.tr.md) sayfasını okuyun.
- **Uygulama tuhaf davranıyor.** Lütfen [bize bildirin](it-does-not-work.tr.md#insanlara-danışın). Bu, uygulamanın başkaları için de düzeltilmesine yardımcı olur.

## Deneyimli kullanıcılar için

- **Kendi sunucunuz.** **Daha fazla → Kendi proxy’m** alanına `vless://…` gibi bağlantıları da yapıştırabilirsiniz. [Kendi sunucunuz](i-have-a-key.tr.md).
- **Sunucularınızı bilgisayardan aktarın.** Bilgisayarda **Telefon bağla** düğmesine, ardından **Android** seçeneğine basıp kamerayı koda tutun; bu kod uygulamayı getirir. **Uygulama kuruldu** düğmesine basın. Sunucularınızın olduğu sonraki kodu uygulamanın içinden tarayın: **Daha fazla → Kendi proxy’m → QR kodu tara**.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
