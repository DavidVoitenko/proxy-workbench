---
layout: guide
lang: tr
title: "VPN'den nelerin geçeceğini seçin"
description: "Tüm bilgisayar mı yalnızca tarayıcı mı; tüm siteler mi yalnızca bazıları mı?"
entrance: open
order: 9
---

# VPN'den nelerin geçeceğini seçin

[English](whole-computer.md)

Başlangıçta VPN, tarayıcıyı ve programların çoğunu kullanır. Bazı programlar VPN'i kullanmaz ve eskisi gibi internete çıkar. Tek bir düğmeyle tüm programları VPN'e alabilirsiniz.

**Gereken düğme: Tüm bilgisayar**

## Tüm bilgisayar

1. Proxy Workbench'i açın ve soldan **Açık internet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download).
2. **Bağlan** düğmesine basın ve **Bağlandınız** yazısını bekleyin.
3. **Tüm bilgisayar** seçeneğini açın.
4. Sistem izin ister. Mac veya Linux'ta parolanızı girin, Windows'ta **Evet** düğmesine basın. Bu pencere sisteme aittir; uygulama parolanızı görmez.
5. Düğmenin altında **Tüm tarayıcılar ve uygulamalar** yazmasını bekleyin.

<!-- screenshot: ../assets/screenshots/open/whole-computer.png | alt: Tüm bilgisayar düğmesi açık; altında Tüm tarayıcılar ve uygulamalar yazıyor -->

Düğmeyi kapatırsanız VPN yeniden yalnızca tarayıcıyı ve programların çoğunu kullanır. Sisteme hiçbir şey yüklenmez. Bu yüzden uygulamayı yeniden başlattığınızda tekrar izin vermeniz gerekir.

## Yalnızca bazı siteler

1. **Tüm yollar ve ayarlar**, ardından **Bağlantıdan hangi sitelerin geçeceğini seçin** düğmesine basın.
2. Üç seçenekten birini belirleyin:
   - **Hepsi.**
   - **Yalnızca listemdeki siteler.** Diğer siteler VPN olmadan, doğrudan açılır.
   - **Şunlar dışında hepsi.** Bankanız veya VPN'i kabul etmeyen başka siteler için uygundur.
3. Siteleri her satıra bir tane gelecek şekilde yazın.
4. **Kaydet** düğmesine basın.

Doğrudan açılan siteler kendi adresinizi görür.

## VPN kesilirse interneti durdurun

Aynı yerde **Bağlantı kesilirse internete çıkma** seçeneğini işaretleyin. VPN kesilirse siteler bağlantı geri gelene kadar bekler. VPN olmadan internete çıkmak için **Bağlantıyı kes** düğmesine basın.

## İşe yaramadıysa

- **Sistem penceresini kapattınız.** Düğmeyi yeniden açıp izin verin.
- **İş veya okul bilgisayarı kullanıyorsunuz.** Sistem izin vermeyebilir. Düğmeyi kapalı bırakın; tarayıcı onsuz da çalışır.
- **Başka bir VPN açık.** Önce onu kapatın.
- **Linux parola penceresini göstermiyor.** Masaüstü ortamında `pkexec` gerekir. `polkit` paketini yükleyip yeniden deneyin.
- **Bir site açılmıyor.** Siteyi **Şunlar dışında hepsi** listesine ekleyin.
