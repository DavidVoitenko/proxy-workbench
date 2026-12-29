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

Kompüterdə solda **İnternet** bölməsini seçin və iri yazıya baxın: orada nə baş verdiyi göstərilir. Android telefonda [Hər şey qaydasındadır](#hər-şey-qaydasındadır) bölməsindən başlayın. Solda **İnternet** yoxdur? [Yükləmə səhifəsindən](https://proxyworkbench.com/download.az.html) 4.0.0 və ya daha yeni versiyanı endirin.

**Lazım olan düymə: Yenidən yoxla**

<!-- help-tree: written by packaging/help_tree.py -->
<a id="tree"></a>

## Üç sual, bir addım

**Hansı cihaz?**

<details markdown="1">
<summary>Kompüter</summary>

<a id="computer"></a>

**Nə görürsünüz?**

<details markdown="1">
<summary>Qoşulmayıb</summary>

<a id="off"></a>

Böyük dairəvi düyməyə basın.<br>[Bloklanmış saytları bir düymə ilə açın](connect.az.md)

</details>

<details markdown="1">
<summary>Üç dəqiqədən çoxdur Server axtarılır yazılıb</summary>

<a id="search"></a>

Dayandırmaq üçün düyməyə, sonra yenidən başlatmaq üçün bir də basın.<br>[Bloklanmış saytları bir düymə ilə açın](connect.az.md)

</details>

<details markdown="1">
<summary>Hələ yox</summary>

<a id="not-yet"></a>

**Hansı şəbəkə?**

- **Evdə və ya mobil internetdə**<br>Telefonunuzda internet paylaşımını yandırın, kompüterdəki Wi‑Fi siyahısından onu seçin və yenidən cəhd edin.<br>[Bloklanmış saytları bir düymə ilə açın](connect.az.md)
- **Oteldə, kafedə və ya hava limanında**<br>Bu şəbəkə əvvəlcə daxil olmağı və ya ödəniş istəyir. Brauzerdə istənilən saytı açıb bunu edin: axtarış özü davam edəcək.<br>[Otel, kafe və ya hava limanı Wi-Fi-si](hotel-wifi.az.md)
- **İşdə və ya məktəbdə**<br>İş və ya məktəb kompüterində administratordan soruşun. Öz cihazınızda mobil internetə keçin.<br>[Məktəb və ya universitet şəbəkəsində sayt bloklanıb](school-or-university-block.az.md)
- **Burada yalnız bəzi saytlar açılır**<br>Bu şəbəkədə indi yalnız icazə verilən saytlar açılır. Ev Wi-Fi-si kimi başqa şəbəkəni və ya belə məhdudiyyətlər üçün hazırlanmış açarı sınayın.<br>[Yalnız icazə verilən saytlar açılır](allowed-sites-only.az.md)

</details>

<details markdown="1">
<summary>İnternet yoxdur</summary>

<a id="offline"></a>

**Hansı şəbəkə?**

- **Evdə və ya mobil internetdə**<br>İnternet yoxdur. Wi-Fi və ya kabeli yoxlayıb yenidən cəhd edin.<br>[Qoşulub, amma heç nə açılmır](connected-but-nothing-opens.az.md)
- **Oteldə, kafedə və ya hava limanında**<br>Bu şəbəkə əvvəlcə daxil olmağı və ya ödəniş istəyir, ünvanınızı gizlətmək üçün isə internet bağlıdır. “Bağlantını kəs” basın, daxil olun, sonra yenidən qoşulun.<br>[Otel, kafe və ya hava limanı Wi-Fi-si](hotel-wifi.az.md)
- **İşdə və ya məktəbdə**<br>İş və ya məktəb kompüterində administratordan soruşun. Öz cihazınızda mobil internetə keçin.<br>[Məktəb və ya universitet şəbəkəsində sayt bloklanıb](school-or-university-block.az.md)

</details>

<details markdown="1">
<summary>Zəif bağlantı</summary>

<a id="weak"></a>

Heç nə etmək lazım deyil: tətbiq başqa server seçir<br>[Sürəti və ünvanı yoxlayın](check-connection.az.md)

</details>

<details markdown="1">
<summary>Aktivdir, serversiz</summary>

<a id="bare"></a>

Server vasitəsilə qoşul<br>[Qoşulub, amma heç nə açılmır](connected-but-nothing-opens.az.md)

</details>

<details markdown="1">
<summary>Sayt açılmır?</summary>

<a id="site"></a>

Bağlantı artıq aktivdir. Saytın səhifəsini yeniləyin.<br>[Sayt və ya messencer açılmır](site-does-not-open.az.md)

</details>

<details markdown="1">
<summary>Qoşulub, amma heç nə açılmır</summary>

<a id="nothing"></a>

Server hazırda işləmir. Sonra yoxlayın və ya başqasını götürün.<br>[Qoşulub, amma heç nə açılmır](connected-but-nothing-opens.az.md)

</details>

<details markdown="1">
<summary>Serveriniz cavab vermir.</summary>

<a id="proxy"></a>

Bu proxy cavab vermir. Ünvanı və portu yoxlayın və ya satıcıdan soruşun.<br>[Öz proxy serverimlə qoşulmaq](own-proxy.az.md)

</details>

<details markdown="1">
<summary>VPN-dən sonra interneti düzəldin</summary>

<a id="after-vpn"></a>

VPN-i söndürdünüz və saytlar açılmır? Bu kompüterin ayarlarını heç nəyi dəyişmədən və sayt açmadan yoxlayın. Tətbiq adları ipucudur, səbəb başqa ola bilər.<br>[VPN-dən sonra interneti düzəldin](fix-internet.az.md)<br>[İnternet tamamilə kəsilib](#gone)

</details>

<details markdown="1">
<summary>Sistem tətbiqi açmağa icazə vermir.</summary>

<a id="start"></a>

[Tətbiqi təhlükəsiz açmaq qaydasına](../program/download-warnings.md#if-your-system-warns-about-a-download) baxın.

</details>

[Tətbiqin bütün mesajları](messages.az.md#computer)

</details>

<details markdown="1">
<summary>Android telefon</summary>

<a id="android"></a>

**Nə görürsünüz?**

[Hər şey qaydasındadır?](#health)

<details markdown="1">
<summary>İnternet işləyir, amma bu şəbəkə yoxladığımız hər şeyi bloklayır.</summary>

<a id="android-blocked"></a>

**Hansı şəbəkə?**

- **Evdə və ya mobil internetdə**<br>Başqa şəbəkə seçin<br>[Android telefonda bloklanmış saytları açın](phone-android.az.md)
- **Oteldə, kafedə və ya hava limanında**<br>Bu şəbəkə əvvəlcə öz səhifəsində daxil olmağınızı istəyir. Sonra axtarış özü başlayacaq.<br>[Otel, kafe və ya hava limanı Wi-Fi-si](hotel-wifi.az.md)
- **İşdə və ya məktəbdə**<br>İş və ya məktəb kompüterində administratordan soruşun. Öz cihazınızda mobil internetə keçin.<br>[Məktəb və ya universitet şəbəkəsində sayt bloklanıb](school-or-university-block.az.md)
- **Burada yalnız bəzi saytlar açılır**<br>Bu şəbəkədə indi yalnız icazə verilən saytlar açılır. Mobil internetdə uçuş rejimini bir dəfə yandırıb-söndürmək kömək edə bilər.<br>[Yalnız icazə verilən saytlar açılır](allowed-sites-only.az.md)

</details>

<details markdown="1">
<summary>Şəbəkə var, amma internet cavab vermir.</summary>

<a id="android-offline"></a>

İnternet yoxdur. Wi-Fi-ı, mobil məlumatı və ya balansınızı yoxlayıb yenidən cəhd edin.<br>[Qoşulub, amma heç nə açılmır](connected-but-nothing-opens.az.md)

</details>

<details markdown="1">
<summary>Bu ölkədəki heç bir server hazırda cavab vermir.</summary>

<a id="android-country"></a>

Ən sürətli ölkəni seçin<br>[Ölkə seçin](choose-country.az.md)

</details>

<details markdown="1">
<summary>Başqa VPN aktivdir və bu tətbiqin işləməsinə mane olur.</summary>

<a id="android-vpn"></a>

VPN ayarlarını açın<br>[İstənilən VPN-i necə söndürmək və ya silmək olar](turn-off-vpn.az.md)

</details>

<details markdown="1">
<summary>Qoşulmaq üçün Android-dən icazə verməyinizi gözləyir.</summary>

<a id="android-permission"></a>

Android VPN üçün icazənizi almadı. Düyməyə yenidən toxunun və Android pəncərəsində razılıq verin.<br>[Workbench VPN Android-də hansı icazələri istəyir?](android-permissions.az.md)

</details>

<details markdown="1">
<summary>Sayt açılmır?</summary>

<a id="android-site"></a>

Bağlantı artıq aktivdir. Saytın səhifəsini yeniləyin.<br>[Sayt və ya messencer açılmır](site-does-not-open.az.md)

</details>

[Tətbiqin bütün mesajları](messages.az.md#android)

</details>

<details markdown="1">
<summary>iPhone və Apple TV</summary>

<a id="iphone"></a>

**iPhone / iPad**. sing-box-da seçilmiş profili və VPN düyməsini yoxlayın. Qısayol işləmirsə, VPN-i oradan yandırın. Server siyahısını yeniləyin, başqa ölkə seçin və yenidən yoxlayın. [Parametrləri necə dəyişmək olar?](iphone-auto-switch.az.md) · [Tətbiqsiz və App Store olmadan](iphone-built-in-vpn.az.md)

</details>

<details markdown="1">
<summary>Televizor və konsol</summary>

<a id="tv"></a>

- [Televizor, konsol və ya yönləndirici](tv-console-router.az.md)
- [Android TV, Google TV, TV qutuları, Apple TV, Samsung və LG](android-tv.az.md)
- [Fire TV Stick: VPN tətbiqimizi quraşdırın](fire-tv.az.md)
- [PlayStation: PS5 və PS4 VPN üzərindən](playstation.az.md)
- [VPN ilə Xbox: giriş nöqtəsi, kabel və ya yönləndirici](xbox.az.md)
- [VPN vasitəsilə Nintendo Switch və Switch 2](nintendo-switch.az.md)

</details>
<!-- /help-tree -->

## Öz proxy-niz cavab vermir

1. **Bütün üsullar və ayarlar**, sonra **Təcrübəlilər üçün** və **Serverlərim** düymələrinə basın.
2. **Hamısını yoxla** düyməsinə basın. İşləyən proxy-nin və ya serverin yanında, məsələn, **84 ms** görünür.
3. Hamısında **İşləmir** yazılıb? Satıcıdan başqa proxy istəyin. Yaxud onları silin, **İnternet** bölməsinə qayıdın və **Qoşul** düyməsinə basın: tətbiq pulsuz serverlər axtarır.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Yoxlamadan sonra serverlərin siyahısı, cavab vaxtları və İşləmir qeydi -->

<a id="gone"></a>

## İnternet tamamilə kəsilib

Bu hissənin şəklini indi çəkin: internet olmayanda bu səhifəni aça bilməyəcəksiniz.

1. Proxy Workbench-i başladın və **İnternet** bölməsini seçin. Kompüterin şəbəkə ayarlarının bərpa olunmadığını yazır? **Ətraflı**, sonra **Ayarları bərpa edin** düyməsinə basın. Böyük düymədə **Bağlantını kəsin** yazılıbsa, ona basın.
2. Tətbiq başlamır? Proxy-ni əl ilə söndürün.
   - **Windows:** **Ayarlar → Şəbəkə və internet → Proxy** bölməsini açın və **Əl ilə proxy quraşdırması** hissəsini tapın. Windows 11-də **Proxy serverdən istifadə et** seçiminin yanındakı düyməyə basın, keçidi söndürün və **Saxla** düyməsinə basın. Windows 10-da **Proxy serverdən istifadə et** seçimini söndürün.
   - **macOS:** **Sistem ayarları → Şəbəkə** bölməsini açın, bağlantınızı seçin, sonra **Ətraflı → Proxy-lər** bölməsinə keçin. **Veb proxy (HTTP)** və **Təhlükəsiz veb proxy (HTTPS)** seçimlərini söndürüb **OK** düyməsinə basın.

<a id="health"></a>

## Hər şey qaydasındadır?

Android tətbiqində **Daha çox**, sonra **Kömək** bölməsini açın və ilk sətir olan **Hər şey qaydasındadır?** seçiminə toxunun. Uğursuz bağlantıdan sonra həmin sətir **Başqa yollar** bölməsində də görünür.

1. **Yoxlayın** düyməsinə toxunun.
2. Bir neçə saniyə gözləyin. Tətbiq interneti, telefon ayarlarını, server siyahılarını və VPN-i yoxlayır, əvvəlcə nəyin düzəldilməli olduğunu bildirir.
3. Hər sətirdə vəziyyət və tətbiqin kömək edə biləcəyi hallarda bir düymə göstərilir. Ən altda əvvəl nə etməli olduğunuzu bildirən qısa sətir var.
4. Layihəyə yazmaq istəyirsinizsə, **Hesabatı kopyalayın** düyməsinə toxunun. Mətndə ünvanlar, şəbəkə, sayt və ya tətbiq adları yoxdur.

Ünvanınızı gizlətdikdə və ya ikiqat qorunmadan istifadə etdikdə, razılıq verməsəniz, birbaşa şəbəkə yoxlaması aparılmır.

## Başqalarından soruşun

1. Kompüterdə xəta kartında, bağlantı yoxlamasında və ya **Necə işləyir** bölməsində **Alınmadı? Bizə yazın** düyməsinə basın. Android telefonda **Hələ qoşulmaq olmadı** kartında və ya **Daha çox** bölməsində **Alınmadı? Bizə yazın** düyməsinə toxunun.
2. Nəyi açmaq istədiyinizi və nə baş verdiyini yazın. Parolları, açarları və şəxsi ünvanları yazmayın. Qeydinizin altındakı hazır mətni oxuyun.
3. **Kopyala və Telegram-ı aç** və ya **Kopyala və GitHub-ı aç** seçin, sonra mətni söhbətə və ya yeni müzakirəyə yapışdırın. Hazırda hər ikisi bloklanıbsa, **Yalnız kopyala** seçin və sonra göndərin. Tətbiq özü heç nə göndərmir.

## İşə yaramadısa

- **Sistem tətbiqi açmağa icazə vermir.** [Tətbiqi təhlükəsiz açmaq qaydasına](../program/download-warnings.md#if-your-system-warns-about-a-download) baxın.
- **Qoşulub, amma heç nə açılmır.** [Sıra ilə beş səbəb](connected-but-nothing-opens.az.md).
- **Başqa VPN mane olur.** [Söndürün və ya silin](turn-off-vpn.az.md).
- **VPN üçün ödəniş tutulub?** [Abunəliyi necə ləğv etməli](cancel-vpn-subscription.az.md).
- **Proxy azdır.** [İşlək pulsuz proxy-lər tapın](find-free-proxies.az.md) bölməsinə baxın.
- **Telefondakı tətbiq işləmir.** [Android](phone-android.az.md#i̇şləmədi) və ya [iPhone](phone-iphone.az.md#i̇şləmədisə) bölməsinə baxın.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
