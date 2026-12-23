---
layout: guide
lang: tr
title: "Yalnızca izin verilen birkaç site açılıyor"
description: "Ağınızda izinli site listesi olup olmadığını ve bu durumda ne yapabileceğinizi öğrenin."
entrance: open
order: 9
---

# Yalnızca izin verilen birkaç site açılıyor

[English](allowed-sites-only.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3'ten yeni bir sürüm gerekiyor.** Sürüm numarası, uygulama sayfasının en altında yazar. [Sürümler listesinde](https://github.com/DavidVoitenko/proxy-workbench/releases) daha yenisi yoksa bu düğmeler uygulamaya henüz gelmemiş demektir.
<!-- {% endcomment %} -->

Bazı mobil ağlarda yalnızca onaylı bir listedeki siteler açılır: devlet hizmetleri, bankalar, birkaç büyük şirket. Geri kalan hiçbir şey yanıt vermez, sıradan anahtarlar da çalışmaz.

**Böyle bir ağdan çıkış yolunu kimse garanti edemez, bu uygulama da edemez.** Sonucu tek bir şey belirler: ağın, **giriş sunucusunun**, yani bağlantınızın ulaştığı ilk sunucunun adresine izin verip vermediği. Bu, operatöre ve bölgeye göre değişir, bir gün içinde de değişebilir.

**Size gereken düğme: Burada yalnızca izinli sitelerin açılıp açılmadığını denetle**

## Önce neye bakmalı

1. Telefonda Wi-Fi'yi ve varsa VPN'i kapatın, sonra ayarlardan internet paylaşımını açın (iPhone'da **Kişisel Erişim Noktası**). Bilgisayarda, Wi-Fi ağları listesinden telefonunuzu seçin. Bilgisayar artık mobil interneti kullanıyor.
2. Proxy Workbench'te **Açık internet** bölümünü seçin ve **Bu site neden açılmıyor?** düğmesine tıklayın.
3. **Burada yalnızca izinli sitelerin açılıp açılmadığını denetle** düğmesine tıklayın ve yanıtı okuyun.

<!-- screenshot: ../assets/screenshots/open/allowed-check.png | alt: İzinli site listesi denetiminin yanıtı -->

- **“Bu ağda izinli site listesi yok.”** [Sıradan bir anahtar](i-have-a-key.tr.md) yeterli.
- **“Yalnızca izin verilen siteler açılıyor.”** Önce başka bir ağ deneyin. Ev internetinde çoğu zaman böyle bir liste yoktur. Başka ağ yok mu? Anahtarı size veren kişiden, izinli site listesi olan ağlar için hazırlanmış bir anahtar isteyin.

Bilgisayarınız yok mu? Telefonda bankanız açılıyor ama `wikipedia.org` ve `github.com` açılmıyorsa, bu izinli site listesine benziyor.

## Kendi giriş sunucunuza para ödemeden önce

- **Ne kadar tutar.** İki sunucu için ödersiniz: biri yurt dışında, biri ülke içinde. Ağın geçirmediği her adres de para demektir. Saatlik kiralayın ve kendinize bir üst sınır koyun.
- **Kim olduğunuzu kim bilecek.** Ülke içindeki sunucuyu kiraya veren şirket, onu kimin tuttuğunu bilir ve bunu yetkililere bildirebilir. Uygulama bunu gizleyemez. Rusya'da bu şirketler Aralık 2023'ten beri [müşterilerinin kimliğini belirlemek zorunda](https://legalacts.ru/doc/postanovlenie-pravitelstva-rf-ot-29112023-n-2011-ob-utverzhdenii/).
- **Şansınız eskisinden az olabilir.** Ocak 2026'da [basında çıkan haberlere göre](https://kod.ru/vpn-fail-bely-spisok) böyle sunucuların birçoğu çalışmaz oldu. Nedeni resmî olarak doğrulanmadı.

Yine de denemek istiyor musunuz? [Kendi giriş sunucunuz](own-entry-server.tr.md) sayfasına geçin.

## İşe yaramadıysa

- **Denetim net bir yanıt vermiyor.** Birkaç dakika bekleyip yeniden deneyin. Kısıtlamalar bazen konur, bazen kalkar.
- **Dün çalışıyordu.** Liste değişir. Denetimi yeniden yapın ve öbür ağı bir kez daha deneyin.
- **Yalnızca aramanız veya mesaj yazmanız gerekiyor.** Normal telefon görüşmeleri ve SMS için internet gerekmez.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
