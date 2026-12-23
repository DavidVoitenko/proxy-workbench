---
layout: guide
lang: tr
title: "Yalnızca izinli sitelerin açıldığı ağ için kendi giriş sunucunuz"
description: "Daha fazla ödemeden önce adresi deneyin, sonra iki sunucuyu tek bir çıkış yolunda birleştirin."
entrance: open
order: 10
---

# Yalnızca izinli sitelerin açıldığı ağ için kendi giriş sunucunuz

[English](own-entry-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3'ten yeni bir sürüm gerekiyor.** Sürüm numarası, uygulama sayfasının en altında yazar. [Sürümler listesinde](https://github.com/DavidVoitenko/proxy-workbench/releases) daha yenisi yoksa bu düğmeler uygulamaya henüz gelmemiş demektir.
<!-- {% endcomment %} -->

Önce [Yalnızca izin verilen birkaç site açılıyor](allowed-sites-only.tr.md) sayfasını okuyun: bunun ne kadar tuttuğunu, kim olduğunuzu kimin bileceğini ve sonucu neden kimsenin garanti edemeyeceğini orada bulursunuz.

Size iki şey gerekir: [yurt dışındaki bir sunucunun anahtarı](own-server.tr.md) ve ülke içindeki ikinci sunucu için para. Siz devam etmeden önce uygulama, ağın bu sunucunun adresini geçirip geçirmediğini kontrol eder.

**Size gereken düğme: Bu bilgisayardan denetle**

## Ne yapmalısınız

**Açık internet** bölümünü, ardından **Bu site neden açılmıyor?** ve **Burada yalnızca bazı siteler açılıyor** başlıklarını seçin. Uygulama sizi yedi adımda yönlendirir.

1. **Ağı denetle.** Varsa VPN'i kapatın ve bilgisayarı [telefonunuzun internet paylaşımına](allowed-sites-only.tr.md#önce-neye-bakmalı) bağlayın. **Bu bilgisayardan denetle** düğmesine tıklayın.
2. **Yurt dışında bir sunucu.** Yurt dışındaki sunucunuzun anahtarını seçin ve **Devam et** düğmesine tıklayın.
3. **Sunucu kimin adına.** Uyarıyı okuyun. Yalnızca bunu kabul ediyorsanız devam edin: **Sağlayıcının kim olduğumu bildiğini anlıyorum** kutusunu işaretleyin ve **Devam et** düğmesine tıklayın.
4. **Ülke içinde sunucu kirala.** En ucuzunu, saatlik ödemeyle sipariş edin. Uygulama `ssh-ed25519` ile başlayan bir satır gösterir: siparişte SSH anahtarı istenen yere onu yapıştırın. Yeni sunucunun adresini ve ne kadar ödediğinizi yazın, sonra **Devam et** düğmesine tıklayın.
5. **Adresini denetle.** Yine telefonun internet paylaşımına bağlıyken **Bu bilgisayardan denetle** düğmesine tıklayın. Sonucu bu denetim belirler.
   - **Adres açılıyor.** 6. adıma geçin.
   - **Açılmıyor.** Önce yeni bir adres sipariş edin, eski sunucuyu ondan sonra silin. Yoksa size yine aynı adres verilebilir. Sonra yeni adresi yazın ve **Başka adres al** düğmesine tıklayın.
6. **Sunucuyu ayarla.** Bilgisayarı her zamanki internetine bağlayın ve **Ayarlamaya başla** düğmesine tıklayın. Parmak izini, sunucuyu kiraladığınız sitedekiyle karşılaştırın. Aynı mı? **Aynılar** düğmesine tıklayın, değişiklik listesini okuyun ve **Sunucuyu ayarla** düğmesine tıklayın.
7. **İki sunucuyu birlikte denetle.** Telefonun internet paylaşımına dönün ve **Bu bilgisayardan denetle** düğmesine tıklayın. **Her şey çalışıyor** yazısını görünce **Bağlan** düğmesine tıklayın.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: Uygulama, ağın giriş sunucusunun adresini geçirip geçirmediğini gösteriyor -->

Uygulama ödediklerinizi toplar, böylece ne kadar harcadığınızı görürsünüz.

## İşe yaramadıysa

- **Art arda üç adres geçmedi.** **Başka sağlayıcı** düğmesine tıklayın veya burada durun. Aynı yerde yeni denemeler nadiren işe yarar.
- **Bu bilgisayardan denetleyemiyorsunuz.** **Oradaki birinden iste** düğmesi bir bağlantı oluşturur. O kişi bağlantıyı kendi uygulamasında açar ve yanıtı size gönderir.
- **Çalışıyordu, sonra durdu.** Aynı bölümü açıp yeniden denetleyin. Uygulama, iki sunucudan hangisinin yanıt vermediğini söyler.
- **Vazgeçiyorsunuz.** İki sunucuyu da kiraladığınız sitelerden silin, yoksa para ödemeye devam edersiniz.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
