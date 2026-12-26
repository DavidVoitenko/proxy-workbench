---
layout: guide
lang: az
title: "Proqramım üçün bir ünvan"
description: "Proqramınıza bir ünvan yazın, tətbiq onun arxasındakı proxy-ləri özü dəyişəcək."
entrance: proxies
order: 22
---

# Proqramım üçün bir ünvan

[English](one-address.md)

Bu, öz proxy ayarları olan proqram üçündür. Brauzerdəki saytlar üçün [bir düyməyə basmaq](connect.az.md) daha asandır. Proxy Workbench sizə bir ünvan verir. Onu bir dəfə daxil edin: hər yeni bağlantı işləyən növbəti proxy-dən keçir, işləməyənlər isə ötürülür.

Əvvəlcə [pulsuz proxy-lər tapın](find-free-proxies.az.md) və ya [öz siyahınızı yoxlayın](check-my-list.az.md): tətbiqə ən azı bir işlək proxy lazımdır.

**Lazım olan düymə: Copy (Kopyala)**

## Nə etməli

1. Proxy Workbench-i açın və soldan **Gateway** (Şlüz) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download). Yuxarıda **On** (Aktiv), altında isə adətən `127.0.0.1:8899` olan ünvan görünür.
2. **Off** (Sönüb) yazılıbsa, yanındakı açarı yandırın.
3. Ünvanın yanındakı **Copy** (Kopyala) düyməsinə basın.
4. Proqramınızın proxy ayarlarını açın və **SOCKS5** və ya **HTTP** növünü seçin. Adətən hər ikisi uyğundur.
5. Proqramınızda hər şey üçün bir sahə var? 3-cü addımda kopyaladığınızı yapışdırın: giriş adı və şifrə artıq içindədir. Bir neçə sahə var? `127.0.0.1` ünvanını və `8899` portunu (və ya tətbiqin göstərdiyini) yazın, giriş adını və şifrəni həmin səhifədən kopyalayın. Onlarsız ünvan işləmir.
6. Həmin proqramda IP ünvanınızı göstərən istənilən səhifəni açın. O, sizin öz ünvanınız olmamalıdır.

![Proqramlarınız üçün ünvan olan səhifə](../assets/screenshots/open/gateway.webp)

Proqramınız işlədiyi müddətdə Proxy Workbench açıq qalmalıdır. Onun brauzerdəki səhifəsini bağlaya bilərsiniz. Ünvan yalnız bu kompüter üçün açıqdır. Yenidən başladıqdan sonra şifrə dəyişmir, ona görə bir dəfə daxil edirsiniz. Onu başqası bilib? Yanındakı **New password** (Yeni şifrə) düyməsinə basın, sonra yenisini proqramınıza yazın.

**Bilməli olduğunuz bir məqam.** Pulsuz proxy-ləri tanımadığınız şəxslər işlədir. Bu ünvanı gündəlik brauzerinizə yazmayın, onunla poçtunuzu və bankınızı heç vaxt açmayın.

## Daha çoxu lazım olanda

- **Xəta olanda, bir neçə dəqiqədən bir və ya istədiyiniz anda başqa ünvan.** Baxın: [Çıxışı avtomatik dəyişin](../gateway/exit-rotation.md).
- **Bir müddət eyni ünvan.** Giriş adına sessiya adı əlavə edin. Baxın: [təlimat](../program/manual.en.md#gateway).
- **Hər ölkə və ya tapşırıq üçün bir port.** Baxın: [Qrup portları](../gateway/group-ports.md).
- **Öz və ödənişli proxy-ləriniz.** Onları [Mənim proxy-lərim](../proxies/personal.md) bölməsində əlavə edin və [həmin ayarlarda](../gateway/exit-rotation.md) yandırın.

## İşləmədisə

- **“Proxies in pool” (Pulda proxy-lər) 0 göstərir.** Bu, **More settings** (Daha çox ayar) bölməsində görünür. Hazırda heç bir proxy işləmir: yenidən axtarın və ya yoxlayın.
- **Proqram ümumiyyətlə qoşulmur.** Ünvanı, portu, giriş adını və şifrəni tətbiqdəkilərlə müqayisə edin, **Gateway** (Şlüz) bölməsinin aktiv olub-olmadığına baxın. Digər növü sınayın: HTTP və ya SOCKS5.
- **Bəzi saytlar açılır, digərləri yox.** Bir saytı açan proxy başqasında bloklana bilər. Proxy-ləri lazım olan saytda yoxlayın.
- **Proqramınız skriptdir.** [Bir neçə dil üçün](../automation/clients-other-languages.md) hazır nümunələrə baxın və ya [API-yə qoşun](api-mcp-n8n.az.md).
- **Soldakı adlar fərqlidir.** **Advanced mode** (Təkmil rejim) aktivdir. Bu səhifənin təsvir etdiyi sadə görünüşə qayıtmaq üçün yuxarıda ona basın.
- **Geri qayıtmaq istəyirsiniz.** Proqramınızın ayarlarında proxy-ni söndürün.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
