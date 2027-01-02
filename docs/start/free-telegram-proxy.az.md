---
layout: guide
lang: az
title: "Telegram üçün işlək pulsuz proksi"
description: "Yoxlanmış SOCKS5 və ya MTProto proksini Telegram-da açın, kompüterdə yerli körpüdən istifadə edin və ya VPN-ə qoşulun."
entrance: open
order: 7.5
---

# Telegram üçün işlək pulsuz proksi

[English](free-telegram-proxy.md)

## Proksini Telegram-da açmaq

1. “[Telegram üçün pulsuz proksilər](https://proxyworkbench.com/telegram-proxy.az.html)” səhifəsini açın və siyahının nə vaxt yoxlandığına baxın.
2. “**Telegram-da aç**” düyməsinə toxunun və tətbiqdə “**Proksiyə qoşul**” düyməsi ilə təsdiqləyin. Tətbiq açılmasa, “**t.me ilə aç**” düyməsini sınayın.
3. Ehtiyat proksiləri saxlamaq üçün bunun əvəzinə “**Bir-bir əlavə et**” düyməsinə toxunun. Hər dəfə hazırda işləyən ən sürətli üç proksidən biri açılır. Telegram-da təsdiqləyin və növbətisini əlavə etmək üçün səhifəyə qayıdın. Eyni vaxtda yalnız bir proksi aktiv olur.

Proksi sahibi IP ünvanınızı və nə vaxt qoşulduğunuzu görə bilir. Telegram mesajları şifrələdiyi üçün proksi sahibi onları oxuya bilmir. Giriş kodunuzu heç kimə deməyin.

MTProto proksi hansısa kanalı reklam edirsə, həmin kanal söhbətlər siyahısında görünəcək. Yoxlama proqramı hesaba daxil olmadan bunu müəyyən edə bilmir. Proksini dəyişə və ya söndürə bilərsiniz.

## Mesajlar gəlməsə

Telegram-ın proksi ayarlarında saxladığınız ehtiyat proksilərdən birini seçin. Yaxud səhifəyə qayıdın, “**Növbəti**” düyməsinə toxunun, yeni ünvanı açıb yenidən təsdiqləyin. Heç biri cavab verməsə, səhifəni yeniləyib daha yeni siyahının olub-olmadığına baxın və ya aşağıdakı yerli körpünü sınayın.

## Proksini söndürmək və ya silmək

Telefonda **Ayarlar → Məlumat və yaddaş → Proksi ayarları** bölməsini açın. Telegram Desktop-da **Ayarlar → Qabaqcıl → Bağlantı növü** bölməsinə keçin.

“**Proksidən istifadə et**” seçimini söndürün və ya “**Proksini söndür**” seçin. Saxlanmış ünvanı silmək üçün onun menyusunu açıb “**Sil**” seçin. Digər tətbiqlərin ayarları dəyişmir.

## Siyahını necə yoxlayırıq?

GitHub-da işləyən proqram hər SOCKS5 və ya MTProto proksi vasitəsilə Telegram-ın ilk sorğusunu ən azı 10 saniyə fasilə ilə iki dəfə göndərir. Səhifədə 20-dək ünvan göstərilir. Hər ünvan üçün iki yoxlamadan daha uzun çəkənin cavab müddətini göstəririk. Sizin şəbəkədə nəticə fərqli ola bilər. Yoxlama hesaba girişdən əvvəl bitir. Zənglər sınaqdan keçirilmir, serverin həqiqiliyi yoxlanılmır.

Açıq siyahıları [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) və [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE)) layihələrindən alırıq.

## Kompüterdə yerli körpü (kənar server olmadan)

Kompüterdə yazışarkən trafikin tanımadığınız şəxslərin serverlərindən keçməsini istəmirsinizsə, bu üsul daha uyğundur.

1. Proxy Workbench-i açın və **İnternet** bölməsini seçin.
2. **Bütün üsullar və ayarlar → Pulsuz üsullar: serversiz, Telegram → Telegram** bölməsini açın.
3. **Telegram üçün yandır**, sonra **Telegram-da aç** düyməsini basın.
4. Telegram-da “**Proksiyə qoşul**” (`127.0.0.1`) düyməsini basın. Yazışdığınız müddətdə Proxy Workbench-i açıq saxlayın.

Bütün addımlar və sonradan söndürmə qaydası üçün [Telegram-ı yenidən işlətmək](telegram.az.md) təlimatına baxın.

## SOCKS5 proksilərini tapmağın başqa yolları

Bu siyahılar veb-səhifələrə girişlə yoxlanılır. Proksini Telegram-ın özündə də sınamalısınız.

- **Mütəmadi yenilənən siyahı.** [servers.az.html](https://proxyworkbench.com/servers.az.html#links-proxies) səhifəsini açıb `proxies/socks5.txt` faylını kopyalayın. GitHub-dakı yoxlamalar siyahını hər 3 saatdan bir yeniləyir. GitHub açılmırsa, “**güzgü**” keçidindən istifadə edin. Bir ünvanı Telegram-ın proksi ayarlarına yapışdırın.
- **Kompüter tətbiqində** **Yoxlama → Daha çox ayar** seçin. **Sizə nə lazımdır?** bölməsində **Telegram veb səhifəsi** seçib **Tap** düyməsini basın. İşlək ünvanların siyahısını almaq üçün **Kopyala** düyməsini basın. Yaxud **Şlüz** (`127.0.0.1:8899`) xidmətini yandırıb **Telegram Desktop-da aç** düyməsini basın. [Pulsuz proksi tapmaq](find-free-proxies.az.md) və [Proqramım üçün bir ünvan](one-address.az.md) təlimatlarına baxın.
- **Android telefonunda** **Workbench VPN** tətbiqində **Daha çox → Pulsuz proxy-lər → Proxy tapın** bölməsini açın. **SOCKS5** üzrə süzgəcdən keçirin, bir ünvanı kopyalayıb Telegram-ın proksi ayarlarına yapışdırın.

## Telegram üçün pulsuz proksilər barədə nəyi bilmək lazımdır?

- **Səsli və video zənglər.** **Telegram veb səhifəsi** yalnız açıq veb-səhifəni yoxlayır, zəngləri sınamır. Pulsuz SOCKS5 proksilərinin çoxu və yerli şlüz UDP trafikini ötürmür. Zənglər üçün bir düymə ilə qoşulub [**Bütün kompüter**](whole-computer.az.md) rejimini yandırın. Android-də isə **Workbench VPN** tətbiqində UDP trafikini ötürən serverdən istifadə edin.
- **Qısa istifadə müddəti.** Pulsuz proksilər tez sıradan çıxır. İstifadədən dərhal əvvəl yenidən yoxlayın.
- **Təhlükəsizlik.** Pulsuz proksiləri tanımadığınız şəxslər idarə edir. Proxy Workbench heç vaxt Telegram giriş kodunuzu və ya parolunuzu istəmir ([Telegram haqqında tez-tez verilən suallar](https://telegram.org/faq)). Mesajları həmişəki kimi Telegram özü şifrələyir.
- **Öz proksiləriniz.** Öz SOCKS5 və ya MTProto siyahınız varsa, [Şəxsi SOCKS5 və MTProto ayarlarının köçürülməsi](../gateway/telegram-profile.md) təlimatına baxın.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə layihəyə yazın.
