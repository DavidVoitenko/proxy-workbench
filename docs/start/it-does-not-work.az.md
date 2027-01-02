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

Kompüterdə solda **İnternet** bölməsini seçin və iri yazıya baxın: orada nə baş verdiyi göstərilir. Android telefonda [Hər şey qaydasındadır](#hər-şey-qaydasındadır) bölməsindən başlayın. Solda **İnternet** yoxdur? [Yükləmə səhifəsindən](https://proxyworkbench.com/download.az.html) 4.0.0 və ya daha yeni versiyanı endirin.

**Lazım olan düymə: Yenidən yoxla**

<!-- help-tree: written by packaging/help_tree.py -->
<a id="tree"></a>

## Üç sual, bir addım

**Hansı cihaz?**

<a id="computer"></a>

<details markdown="1">
<summary>Kompüter</summary>

**Nə görürsünüz?**

<a id="off"></a>

<details markdown="1">
<summary>Qoşulmayıb</summary>

Böyük dairəvi düyməyə basın.<br>[Bloklanmış saytları bir düymə ilə açın](connect.az.md)

</details>

<a id="search"></a>

<details markdown="1">
<summary>Üç dəqiqədən çoxdur Server axtarılır yazılıb</summary>

Dayandırmaq üçün düyməyə, sonra yenidən başlatmaq üçün bir də basın.<br>[Bloklanmış saytları bir düymə ilə açın](connect.az.md)

</details>

<a id="not-yet"></a>

<details markdown="1">
<summary>Hələ yox</summary>

**Hansı şəbəkə?**

- **Evdə və ya mobil internetdə**<br>Telefonunuzda internet paylaşımını yandırın, kompüterdəki Wi‑Fi siyahısından onu seçin və yenidən cəhd edin.<br>[Bloklanmış saytları bir düymə ilə açın](connect.az.md)
- **Oteldə, kafedə və ya hava limanında**<br>Bu şəbəkə əvvəlcə giriş və ya ödəniş istəyir. “Giriş səhifəsini aç” basın: bundan sonra axtarış özü davam edəcək.<br>[Otel, kafe və ya hava limanı Wi-Fi-si](hotel-wifi.az.md)
- **İşdə və ya məktəbdə**<br>İş və ya məktəb kompüterində administratordan soruşun. Öz cihazınızda mobil internetə keçin.<br>[Məktəb və ya universitet şəbəkəsində sayt bloklanıb](school-or-university-block.az.md)
- **Burada yalnız bəzi saytlar açılır**<br>Bu şəbəkədə indi yalnız icazə verilən saytlar açılır. Ev Wi-Fi-si kimi başqa şəbəkəni və ya belə məhdudiyyətlər üçün hazırlanmış açarı sınayın.<br>[Yalnız icazə verilən saytlar açılır](allowed-sites-only.az.md)

</details>

<a id="offline"></a>

<details markdown="1">
<summary>İnternet yoxdur</summary>

**Hansı şəbəkə?**

- **Evdə və ya mobil internetdə**<br>İnternet yoxdur. Wi-Fi və ya kabeli yoxlayıb yenidən cəhd edin.<br>[Qoşulub, amma heç nə açılmır](connected-but-nothing-opens.az.md)
- **Oteldə, kafedə və ya hava limanında**<br>Bu şəbəkə əvvəlcə giriş və ya ödəniş istəyir, ünvanınızı gizlətmək üçün isə internet bağlıdır. “Giriş səhifəsini aç” basın: yalnız o səhifə açılacaq, sonra tətbiq özü davam edəcək.<br>[Otel, kafe və ya hava limanı Wi-Fi-si](hotel-wifi.az.md)
- **İşdə və ya məktəbdə**<br>İş və ya məktəb kompüterində administratordan soruşun. Öz cihazınızda mobil internetə keçin.<br>[Məktəb və ya universitet şəbəkəsində sayt bloklanıb](school-or-university-block.az.md)

</details>

<a id="weak"></a>

<details markdown="1">
<summary>Zəif bağlantı</summary>

Heç nə etmək lazım deyil: tətbiq başqa server seçir<br>[Sürəti və ünvanı yoxlayın](check-connection.az.md)

</details>

<a id="bare"></a>

<details markdown="1">
<summary>Aktivdir, serversiz</summary>

Server vasitəsilə qoşul<br>[Qoşulub, amma heç nə açılmır](connected-but-nothing-opens.az.md)

</details>

<a id="site"></a>

<details markdown="1">
<summary>Sayt açılmır?</summary>

Bağlantı artıq aktivdir. Saytın səhifəsini yeniləyin.<br>[Sayt və ya messencer açılmır](site-does-not-open.az.md)

</details>

<a id="nothing"></a>

<details markdown="1">
<summary>Qoşulub, amma heç nə açılmır</summary>

Başqa server seçin. Yenə heç nə açılmasa, “Bağlantını kəsin” düyməsini basıb internetin özünü, tarix-vaxtı və başqa VPN-in açıq olub-olmadığını yoxlayın.<br>[Qoşulub, amma heç nə açılmır](connected-but-nothing-opens.az.md)

</details>

<a id="proxy"></a>

<details markdown="1">
<summary>Serveriniz cavab vermir.</summary>

Bu proxy cavab vermir. Ünvanı və portu yoxlayın və ya satıcıdan soruşun.<br>[Öz proxy serverimlə qoşulmaq](own-proxy.az.md)

</details>

<a id="after-vpn"></a>

<details markdown="1">
<summary>VPN-dən sonra interneti düzəldin</summary>

VPN-i söndürdünüz və saytlar açılmır? Bu kompüterin ayarlarını heç nəyi dəyişmədən və sayt açmadan yoxlayın. Tətbiq adları ipucudur, səbəb başqa ola bilər.<br>[VPN-dən sonra interneti düzəldin](fix-internet.az.md)<br>[İnternet tamamilə kəsilib](#gone)

</details>

<a id="start"></a>

<details markdown="1">
<summary>Sistem tətbiqi açmağa icazə vermir.</summary>

[Tətbiqi təhlükəsiz açmaq qaydasına](../program/download-warnings.md#if-your-system-warns-about-a-download) baxın.

</details>

[Tətbiqin bütün mesajları](messages.az.md#computer)

</details>

<a id="android"></a>

<details markdown="1">
<summary>Android telefon</summary>

**Nə görürsünüz?**

[Hər şey qaydasındadır?](#health)

<a id="android-blocked"></a>

<details markdown="1">
<summary>İnternet işləyir, amma bu şəbəkə yoxladığımız hər şeyi bloklayır. Ən çox başqa şəbəkə kömək edir.</summary>

**Hansı şəbəkə?**

- **Evdə və ya mobil internetdə**<br>Başqa şəbəkə seç<br>[Android telefonda bloklanmış saytları açın](phone-android.az.md)
- **Oteldə, kafedə və ya hava limanında**<br>Bu şəbəkə əvvəlcə öz səhifəsində daxil olmağınızı istəyir. Sonra axtarış özü başlayacaq.<br>[Otel, kafe və ya hava limanı Wi-Fi-si](hotel-wifi.az.md)
- **İşdə və ya məktəbdə**<br>İş və ya məktəb kompüterində administratordan soruşun. Öz cihazınızda mobil internetə keçin.<br>[Məktəb və ya universitet şəbəkəsində sayt bloklanıb](school-or-university-block.az.md)
- **Burada yalnız bəzi saytlar açılır**<br>Bu şəbəkədə indi yalnız icazə verilən saytlar açılır. Mobil internetdə uçuş rejimini bir dəfə yandırıb-söndürmək kömək edə bilər.<br>[Yalnız icazə verilən saytlar açılır](allowed-sites-only.az.md)

</details>

<a id="android-offline"></a>

<details markdown="1">
<summary>Şəbəkə var, amma internet cavab vermir. Yönləndiricini və ya balansı yoxlayın, ya da başqa şəbəkə seçin.</summary>

İnternet yoxdur. Wi-Fi-ni, mobil interneti və ya balansınızı yoxlayıb yenidən cəhd edin.<br>[Qoşulub, amma heç nə açılmır](connected-but-nothing-opens.az.md)

</details>

<a id="android-country"></a>

<details markdown="1">
<summary>Bu ölkədəki heç bir server hazırda cavab vermir. Sonra cəhd edin və ya “Başqa yollar” bölməsində “Ən sürətli ölkəni seç” düyməsinə toxunun.</summary>

Ən sürətli ölkəni seç<br>[Ölkə seçin](choose-country.az.md)

</details>

<a id="android-vpn"></a>

<details markdown="1">
<summary>Başqa VPN aktivdir və bu tətbiqin işləməsinə mane olur.</summary>

VPN ayarlarını aç<br>[İstənilən VPN-i necə söndürmək və ya silmək olar](turn-off-vpn.az.md)

</details>

<a id="android-permission"></a>

<details markdown="1">
<summary>Qoşulmaq üçün Android icazənizi gözləyir.</summary>

Android VPN üçün icazənizi almadı. Düyməyə yenidən toxunun və Android pəncərəsində razılıq verin.<br>[Workbench VPN Android-də hansı icazələri istəyir?](android-permissions.az.md)

</details>

<a id="android-site"></a>

<details markdown="1">
<summary>Sayt açılmır?</summary>

Bağlantı artıq aktivdir. Saytın səhifəsini yeniləyin.<br>[Sayt və ya messencer açılmır](site-does-not-open.az.md)

</details>

[Tətbiqin bütün mesajları](messages.az.md#android)

</details>

<a id="iphone"></a>

<details markdown="1">
<summary>iPhone və Apple TV</summary>

**iPhone / iPad**. sing-box-da seçilmiş profili və VPN düyməsini yoxlayın. Qısayol işləmirsə, VPN-i oradan yandırın. Server siyahısını yeniləyin, başqa ölkə seçin və yenidən yoxlayın. [Parametrləri necə dəyişmək olar?](iphone-auto-switch.az.md) · [Tətbiqsiz və App Store olmadan](iphone-built-in-vpn.az.md)

</details>

<a id="tv"></a>

<details markdown="1">
<summary>Televizor və konsol</summary>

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
3. Hamısında **İşləmir** yazılıb? Satıcıdan başqa proxy istəyin. Yaxud onları silin, **İnternet** bölməsinə qayıdın və **Qoşul** düyməsinə basın: tətbiq pulsuz serverlər axtaracaq.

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

1. **Yoxla** düyməsinə toxunun.
2. Bir neçə saniyə gözləyin. Tətbiq interneti, telefon ayarlarını, server siyahılarını və VPN-i yoxlayır, əvvəlcə nəyin düzəldilməli olduğunu bildirir.
3. Hər sətirdə vəziyyət və tətbiqin kömək edə biləcəyi hallarda bir düymə göstərilir. Ən altda əvvəl nə etməli olduğunuzu bildirən qısa sətir var.
4. Layihəyə yazmaq istəyirsinizsə, **Hesabatı kopyala** düyməsinə toxunun. Mətndə ünvanlar, şəbəkə, sayt və ya tətbiq adları yoxdur.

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
