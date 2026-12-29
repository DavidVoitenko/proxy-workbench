---
layout: guide
lang: az
title: "İşləmir: indi nə etməli"
description: "Tətbiqin göstərdiyi mesajı tapın və hansı düyməyə basacağınızı öyrənin."
entrance: both
order: 1
---

# İşləmir: indi nə etməli

[English](it-does-not-work.md)

**iPhone / iPad**. sing-box-da seçilmiş profili və VPN düyməsini yoxlayın. Qısayol işləmirsə, VPN-i oradan yandırın. Server siyahısını yeniləyin, başqa ölkə seçin və yenidən yoxlayın. [Parametrləri necə dəyişmək olar?](iphone-auto-switch.az.md) · [Tətbiqsiz və App Store olmadan](iphone-built-in-vpn.az.md)

Kompüterdə solda **Internet** (İnternet) bölməsini seçin və iri yazıya baxın: orada nə baş verdiyi göstərilir. Android telefonda [Hər şey qaydasındadır](#hər-şey-qaydasındadır) bölməsindən başlayın. Solda **Internet** (İnternet) yoxdur? [Yükləmə səhifəsindən](https://proxyworkbench.com/download.az.html) 4.0.0 və ya daha yeni versiyanı endirin.

Kompüter proqramında hələ Azərbaycan dili yoxdur və o, ingilis dilini göstərir. Bu təlimatdakı adlar orada belə görünür. Böyük sətir: **Not connected** (Qoşulmayıb), **Looking for a server** (Server axtarılır), **You are connected** (Qoşulmusunuz), **On, without a server** (Aktivdir, serversiz), **Weak connection** (Zəif bağlantı), **Not yet** (Hələ yox), **No internet** (İnternet yoxdur). Düymələr və digər sözlər: **Internet** (İnternet), **Try again** (Yenidən yoxla), **All ways and settings** (Bütün üsullar və ayarlar), **Find out why a site does not open** (Saytın niyə açılmadığını öyrənin), **For experienced people** (Təcrübəli istifadəçilər üçün), **My servers** (Serverlərim), **Check all** (Hamısını yoxlayın), **Does not work** (İşləmir), **Connect** (Qoşulun), **Disconnect** (Bağlantını kəsin), **Details** (Ətraflı), **Restore the settings** (Ayarları bərpa edin), **How it works** (Necə işləyir), **It did not work? Write to us** (Alınmadı? Bizə yazın), **Copy and open Telegram** (Kopyala və Telegram aç), **Copy and open GitHub** (Kopyala və GitHub aç), **Only copy** (Yalnız kopyala).

**Lazım olan düymə: Yenidən yoxla**

## Yazıda nə göstərilir

| Nə görürsünüz | Nə etməli |
| --- | --- |
| **Qoşulmayıb** | Böyük dairəvi düyməyə basın. |
| Üç dəqiqədən çoxdur **Server axtarılır** yazılıb | Dayandırmaq üçün düyməyə, sonra yenidən başlatmaq üçün bir də basın. |
| **Qoşulmusunuz** və ya **Aktivdir, serversiz**, amma sayt açılmır | Səhifəni yeniləyin. Yenə açılmır? **Bütün üsullar və ayarlar**, sonra **Saytın niyə açılmadığını öyrənin** düyməsinə basın və [ünvanını daxil edin](site-does-not-open.az.md). |
| **Zəif bağlantı** | Bir dəqiqə gözləyin. Tətbiq başqa server seçir. |
| **Hələ yox** | **Yenidən yoxla** düyməsinə basın, sonra başqa Wi-Fi şəbəkəsini və ya telefonun giriş nöqtəsini sınayın. |
| **İnternet yoxdur** | Wi-Fi-ni və ya kabeli yoxlayın. İnternet olmadıqda tətbiq kömək edə bilməz. |

## Öz proxy-niz cavab vermir

1. **Bütün üsullar və ayarlar**, sonra **Təcrübəli istifadəçilər üçün** və **Serverlərim** düymələrinə basın.
2. **Hamısını yoxlayın** düyməsinə basın. İşləyən proxy-nin və ya serverin yanında, məsələn, **84 ms** görünür.
3. Hamısında **İşləmir** yazılıb? Satıcıdan başqa proxy istəyin. Yaxud onları silin, **İnternet** bölməsinə qayıdın və **Qoşulun** düyməsinə basın: tətbiq pulsuz serverlər axtarır.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Yoxlamadan sonra serverlərin siyahısı, cavab vaxtları və İşləmir qeydi -->

## İnternet tamamilə kəsilib

Bu hissənin şəklini indi çəkin: internet olmayanda bu səhifəni aça bilməyəcəksiniz.

1. Proxy Workbench-i başladın və **İnternet** bölməsini seçin. Kompüterin şəbəkə ayarlarının bərpa olunmadığını yazır? **Ətraflı**, sonra **Ayarları bərpa edin** düyməsinə basın. Böyük düymədə **Bağlantını kəsin** yazılıbsa, ona basın.
2. Tətbiq başlamır? Proxy-ni əl ilə söndürün.
   - **Windows:** **Ayarlar → Şəbəkə və internet → Proxy** bölməsini açın və **Əl ilə proxy quraşdırması** hissəsini tapın. Windows 11-də **Proxy serverdən istifadə et** seçiminin yanındakı düyməyə basın, keçidi söndürün və **Saxla** düyməsinə basın. Windows 10-da **Proxy serverdən istifadə et** seçimini söndürün.
   - **macOS:** **Sistem ayarları → Şəbəkə** bölməsini açın, bağlantınızı seçin, sonra **Ətraflı → Proxy-lər** bölməsinə keçin. **Veb proxy (HTTP)** və **Təhlükəsiz veb proxy (HTTPS)** seçimlərini söndürüb **OK** düyməsinə basın.

## Hər şey qaydasındadır?

Android tətbiqində **Daha çox**, sonra **Kömək** bölməsini açın və ilk sətir olan **Hər şey qaydasındadır?** seçiminə toxunun. Uğursuz bağlantıdan sonra həmin sətir **Başqa yollar** bölməsində də görünür.

1. **Yoxlayın** düyməsinə toxunun.
2. Bir neçə saniyə gözləyin. Tətbiq interneti, telefon ayarlarını, server siyahılarını və VPN-i yoxlayır, əvvəlcə nəyin düzəldilməli olduğunu bildirir.
3. Hər sətirdə vəziyyət və tətbiqin kömək edə biləcəyi hallarda bir düymə göstərilir. Ən altda əvvəl nə etməli olduğunuzu bildirən qısa sətir var.
4. Layihəyə yazmaq istəyirsinizsə, **Hesabatı kopyalayın** düyməsinə toxunun. Mətndə ünvanlar, şəbəkə, sayt və ya tətbiq adları yoxdur.

Ünvanınızı gizlətdikdə və ya ikiqat qorunmadan istifadə etdikdə, razılıq verməsəniz, birbaşa şəbəkə yoxlaması aparılmır.

## Başqalarından soruşun

1. Kompüterdə xəta kartında, bağlantı yoxlamasında və ya **How it works** (Necə işləyir) bölməsində **It did not work? Write to us** (Alınmadı? Bizə yazın) düyməsinə basın. Android telefonda **Hələ qoşulmaq olmadı** kartında və ya **Daha çox** bölməsində **Alınmadı? Bizə yazın** düyməsinə toxunun.
2. Nəyi açmaq istədiyinizi və nə baş verdiyini yazın. Parolları, açarları və şəxsi ünvanları yazmayın. Qeydinizin altındakı hazır mətni oxuyun.
3. **Copy and open Telegram** (Kopyala və Telegram aç; GitHub hesabı lazım deyil) və ya **Copy and open GitHub** (Kopyala və GitHub aç) seçin, sonra mətni söhbətə və ya yeni müzakirəyə yapışdırın. Hazırda hər ikisi bloklanıbsa, **Only copy** (Yalnız kopyala) seçin və sonra göndərin. Tətbiq özü heç nə göndərmir.

## İşə yaramadısa

- **Sistem tətbiqi açmağa icazə vermir.** [Tətbiqi təhlükəsiz açmaq qaydasına](../program/download-warnings.md#if-your-system-warns-about-a-download) baxın.
- **Qoşulub, amma heç nə açılmır.** [Sıra ilə beş səbəb](connected-but-nothing-opens.az.md).
- **Başqa VPN mane olur.** [Söndürün və ya silin](turn-off-vpn.az.md).
- **VPN üçün ödəniş tutulub?** [Abunəliyi necə ləğv etməli](cancel-vpn-subscription.az.md).
- **Proxy azdır.** [İşlək pulsuz proxy-lər tapın](find-free-proxies.az.md) bölməsinə baxın.
- **Telefondakı tətbiq işləmir.** [Android](phone-android.az.md#i̇şləmədi) və ya [iPhone](phone-iphone.az.md#i̇şləmədisə) bölməsinə baxın.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
