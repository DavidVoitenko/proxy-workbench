---
layout: guide
lang: az
title: "İşləmir: indi nə etməli"
description: "Tətbiqin göstərdiyi mesajı tapın və hansı düyməyə basacağınızı öyrənin."
entrance: both
order: 30
---

# İşləmir: indi nə etməli

[English](it-does-not-work.md)

Kompüterdə solda **Internet** (İnternet) bölməsini seçin və iri yazıya baxın: orada nə baş verdiyi göstərilir. Android telefonda [Hər şey qaydasındadır](#hər-şey-qaydasındadır) bölməsindən başlayın. Solda **Internet** (İnternet) yoxdur? [Yükləmə səhifəsindən](https://davidvoitenko.github.io/proxy-workbench/download.az.html) 4.0.0 və ya daha yeni versiyanı endirin.

Kompüter proqramında hələ Azərbaycan dili yoxdur və o, ingilis dilini göstərir. Bu təlimatdakı adlar orada belə görünür:

- Böyük sətir: **Not connected** (Qoşulmayıb), **Looking for a server** (Server axtarılır), **You are connected** (Qoşulmusunuz), **On, without a server** (Aktivdir, serversiz), **Weak connection** (Zəif bağlantı), **Not yet** (Hələ yox), **No internet** (İnternet yoxdur)
- Düymələr və digər sözlər: **Internet** (İnternet), **Try again** (Yenidən yoxla), **All ways and settings** (Bütün üsullar və ayarlar), **Find out why a site does not open** (Saytın niyə açılmadığını öyrənin), **For experienced people** (Təcrübəli istifadəçilər üçün), **My servers** (Serverlərim), **Check all** (Hamısını yoxlayın), **Does not work** (İşləmir), **Connect** (Qoşulun), **Disconnect** (Bağlantını kəsin), **Details** (Ətraflı), **Restore the settings** (Ayarları bərpa edin), **Advanced mode** (Təkmil rejim), **How it works** (Necə işləyir), **Report a problem** (Problem barədə məlumat verin), **Copy report** (Hesabatı kopyalayın)

**Lazım olan düymə: Yenidən yoxla**

## Yazıda nə göstərilir

| Nə görürsünüz | Nə etməli |
| --- | --- |
| **Qoşulmayıb** | Böyük dairəvi düyməyə basın. |
| Üç dəqiqədən çoxdur **Server axtarılır** yazılıb | Dayandırmaq üçün düyməyə, sonra yenidən başlatmaq üçün bir də basın. |
| **Qoşulmusunuz** və ya **Aktivdir, serversiz**, amma sayt açılmır | Səhifəni yeniləyin. Yenə açılmır? **Bütün üsullar və ayarlar**, sonra **Saytın niyə açılmadığını öyrənin** düyməsinə basın və [ünvanını daxil edin](site-does-not-open.md). |
| **Zəif bağlantı** | Bir dəqiqə gözləyin. Tətbiq başqa server seçir. |
| **Hələ yox** | **Yenidən yoxla** düyməsinə basın, sonra başqa Wi-Fi şəbəkəsini və ya telefonun giriş nöqtəsini sınayın. |
| **İnternet yoxdur** | Wi-Fi-ni və ya kabeli yoxlayın. İnternet olmadıqda tətbiq kömək edə bilməz. |

## Öz proksiniz cavab vermir

1. **Bütün üsullar və ayarlar**, sonra **Təcrübəli istifadəçilər üçün** və **Serverlərim** düymələrinə basın.
2. **Hamısını yoxlayın** düyməsinə basın. İşləyən proksinin və ya serverin yanında, məsələn, **84 ms** görünür.
3. Hamısında **İşləmir** yazılıb? Satıcıdan başqa proksi istəyin. Yaxud onları silin, **İnternet** bölməsinə qayıdın və **Qoşulun** düyməsinə basın: tətbiq pulsuz serverlər axtarır.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Yoxlamadan sonra serverlərin siyahısı, cavab vaxtları və İşləmir qeydi -->

## İnternet tamamilə kəsilib

Bu hissənin şəklini indi çəkin: internet olmayanda bu səhifəni aça bilməyəcəksiniz.

1. Proxy Workbench-i başladın və **İnternet** bölməsini seçin. Kompüterin şəbəkə ayarlarının bərpa olunmadığını yazır? **Ətraflı**, sonra **Ayarları bərpa edin** düyməsinə basın. Böyük düymədə **Bağlantını kəsin** yazılıbsa, ona basın.
2. Tətbiq başlamır? Proksini əl ilə söndürün.
   - **Windows:** **Ayarlar → Şəbəkə və internet → Proksi** bölməsini açın. **Əl ilə proksi quraşdırması** altında **Proksi serverdən istifadə et** seçimini söndürün. Windows 11-də əvvəl yanındakı düyməyə basın, sonda **Saxla** düyməsinə basın.
   - **macOS:** **Sistem ayarları → Şəbəkə** bölməsini açın, bağlantınızı seçin, sonra **Ətraflı → Proksilər** bölməsinə keçin. **Veb proksi (HTTP)** və **Təhlükəsiz veb proksi (HTTPS)** seçimlərini söndürüb **OK** düyməsinə basın.

## Hər şey qaydasındadır?

Android tətbiqində **Daha çox**, sonra **Kömək** bölməsini açın və ilk sətir olan **Hər şey qaydasındadır?** seçiminə toxunun. Uğursuz bağlantıdan sonra həmin sətir **Başqa yollar** bölməsində də görünür.

1. **Yoxlayın** düyməsinə toxunun.
2. Tətbiq ardıcıllıqla interneti, saatı, şəbəkə növünü, başqa VPN-i, VPN icazəsini, server siyahılarını, ehtiyatı, mühərrikin işə düşməsini, cari bağlantını, batareya qaydalarını, bildirişləri, boş yeri, daha yeni versiyanı və son nasazlığı yoxlayır.
3. Hər sətirdə vəziyyət və tətbiqin kömək edə biləcəyi hallarda bir düymə göstərilir. Ən altda əvvəl nə etməli olduğunuzu bildirən qısa sətir var.
4. Layihəyə yazmaq istəyirsinizsə, **Hesabatı kopyalayın** düyməsinə toxunun. Mətndə ünvanlar, şəbəkə, sayt və ya tətbiq adları yoxdur.

Ünvanınızı gizlətdikdə və ya ikiqat qorunmadan istifadə etdikdə, razılıq verməsəniz, birbaşa şəbəkə yoxlaması aparılmır.

## Başqalarından soruşun

1. Kompüterdə **Təkmil rejim**'i yandırın, **Necə işləyir** bölməsini açın və **Problem barədə məlumat verin** düyməsinə basın. Android telefonda yuxarıda göstərildiyi kimi hesabatı kopyalayın və 3-cü addıma keçin.
2. Nə etdiyinizi yazın və **Hesabatı kopyalayın** düyməsinə basın.
3. Layihə [müzakirələrində](https://github.com/DavidVoitenko/proxy-workbench/discussions) paylaşın. İstənilən dildə yaza bilərsiniz. Pulsuz GitHub hesabı lazımdır və sayt ingilis dilindədir.

Hər kəs bunu oxuya bilər, ona görə keçidlərinizi, parollarınızı və ya server ünvanlarınızı heç vaxt paylaşmayın.

## İşə yaramadısa

- **Sistem tətbiqi açmağa icazə vermir.** [Tətbiqi təhlükəsiz açmaq qaydasına](../program/download-warnings.md#if-your-system-warns-about-a-download) baxın.
- **Proksi azdır.** [İşlək pulsuz proksilər tapın](find-free-proxies.md) bölməsinə baxın.
- **Telefondakı tətbiq işləmir.** [Android](phone-android.az.md) və ya [iPhone](phone-iphone.md#if-it-did-not-work) bölməsinə baxın.

Nəsə işləmir? Süni intellektdən soruşun və ya [layihəyə yazın](https://github.com/DavidVoitenko/proxy-workbench/discussions).
