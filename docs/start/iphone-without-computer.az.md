---
layout: guide
lang: az
title: "iPhone-da kompütersiz pulsuz VPN"
description: "iPhone və ya iPad-də bloklanmış saytları açmaq üçün açıq server siyahımızı App Store-dakı pulsuz tətbiqə bir toxunuşla əlavə edin."
entrance: open
order: 14
---

# iPhone-da kompütersiz pulsuz VPN

[English](iphone-without-computer.md)

App Store-da öz tətbiqimiz yoxdur. Pulsuz sing-box tətbiqini quraşdırıb profilimizi əlavə edin və ya daxili VPN-dən istifadə edin. Başqalarının serverlərinə görə məsuliyyət daşımırıq.

[sing-box · Tənzimlənən profil](iphone-auto-switch.az.md) · [Tətbiqsiz və App Store olmadan](iphone-built-in-vpn.az.md) · [Proxy Workbench-i əsas ekrana əlavə et](iphone-home-screen.az.md)

## sing-box

Safari-də [iPhone üçün VPN səhifəsini](https://proxyworkbench.com/iphone.az.html) açın.

1. “**sing-box tətbiqini App Store-dan quraşdır**” düyməsinə toxunun. Tətbiq artıq quraşdırılıbsa, növbəti addıma keçin.
2. “**Bütün ölkələr**” seçimini saxlayın və ya “**Ölkə seç**” düyməsinə toxunun. “**sing-box tətbiqinə əlavə et**”, sonra **Open** düyməsinə toxunub profilin əlavə edilməsini təsdiqləyin. sing-box-da **Import**, sonra **Create** düyməsinə toxunun.
3. İlk dəfə sing-box-da **Install Network Extension**, sonra **Allow** düyməsinə toxunun və iPhone-un passcode kodunu daxil edin. Yeni profili seçin və ▶︎ düyməsinə toxunun. Quraşdırma səhifəsində “**VPN-i yoxla**” düyməsinə toxunun.

VPN-i sing-box-da söndürün. Yenidən qoşularsa, VPN ayarlarında tələb üzrə qoşulmanı söndürün.

[iPhone-unuz: sizə uyğun bir yol](iphone.az.md) · [Planşet üçün VPN: Android və iPad](tablet.az.md)

Bu serverləri tanımadığınız şəxslər işlədir və hansı saytları açdığınızı görürlər. Onlar vasitəsilə parol daxil etməyin və bankınızı açmayın.

## Hiddify ilə quraşdırma

1. [App Store](https://apps.apple.com/app/id6596777532)-dan **Hiddify Proxy & VPN** tətbiqini quraşdırın (tərtibatçı: Holistic Resilience). Pulsuzdur, iOS və ya iPadOS 15.5 və sonrakı versiya lazımdır.
2. Hiddify tətbiqini açın. İlk açılışda **Region** bölməsində hazırda olduğunuz ölkəni, orada yoxdursa **Digər** (Other) bəndini seçin və **Başla** (Start) düyməsinə toxunun.
3. iPhone-da [serverlər səhifəsini](https://proxyworkbench.com/servers.az.html) açın və **Ölkələr** cədvəlinə qədər aşağı sürüşdürün. Öz ölkənizdən başqa istənilən ölkənin sətrində **Hiddify** keçidinə toxunun və tətbiqin açılmasına icazə verin.
4. Hiddify **Profil əlavə edilsin?** (Add profile?) deyə soruşur. **OK** düyməsinə toxunun və siyahı əlavə olunanadək gözləyin.
5. Böyük dairəvi **Qoşulmaq üçün toxunun** (Tap to connect) düyməsinə basın. Hiddify ən sürətli serveri özü seçir.
6. iPhone VPN konfiqurasiyası barədə soruşur: **Allow** düyməsinə toxunun, sonra iPhone-un passcode kodunu daxil edin. Bunu yalnız bir dəfə edirsiniz.
7. **Qoşuldu** (Connected) yazısını gözləyin və əvvəllər açılmayan saytı açın.

VPN-i söndürmək üçün həmin böyük düyməyə toxunun. Pulsuz serverlər uzun müddət işləmir. Saytlar açılmamağa başlasa, profil kartındakı iki oxlu düyməyə toxunun, Hiddify yeni siyahını götürəcək.

## Hiddify App Store-unuzda yoxdursa

Tətbiqin mövcudluğu Apple hesabınızın ölkəsindən asılıdır. Hiddify yoxdursa, **Karing** tətbiqindən istifadə edin (tərtibatçı: Supernova Nebula LLC, pulsuz, iOS və ya iPadOS 15.0 və sonrakı versiya).

1. App Store-dan [Karing](https://apps.apple.com/app/id6472431552) tətbiqini quraşdırın. Sonra [serverlər səhifəsini](https://proxyworkbench.com/servers.az.html) açın və istədiyiniz ölkənin sətrində **Kopyalayın** düyməsinə toxunun.
2. Karing tətbiqini açın və **Accept & Continue** düyməsinə toxunun. Dilinizi seçin və yuxarı sağdakı **Next** düyməsinə toxunun. **Country Or Region** bölməsində hazırda olduğunuz yeri seçin. Sonra başqa heç nəyi dəyişmədən **Next**, son ekranda isə **Done** düyməsinə toxunun. Siyahı əlavə etmə menyusu özü açılır.
3. **Import From Clipboard** düyməsinə toxunun və iPhone soruşarsa, yapışdırmağa icazə verin.
4. **Add Profile Link** ekranında ünvan artıq yazılıb. **Remark** sahəsi boşdursa, ora istənilən ad yazın. Yuxarı sağdakı təsdiq işarəsinə toxunun, **Added successfully** yazısını gözləyin və **Ok** düyməsinə toxunun.
5. Əsas ekrana keçmək üçün yuxarı soldakı oxa, sonra aşağıdakı qırmızı qalxanlı dairəvi düyməyə toxunun. iPhone VPN konfiqurasiyası barədə soruşur: **Allow** düyməsinə toxunun və iPhone-un passcode kodunu daxil edin.
6. Qalxan yaşıl olanda əvvəllər açılmayan saytı açın.

VPN-i söndürmək üçün həmin qalxana toxunun. Karing siyahını hər 12 saatdan bir özü yeniləyir.

## İşləmədi

- **Serverlər səhifəsindəki Hiddify keçidi heç nə açmır.** Həmin sətirdə **Kopyalayın** düyməsinə toxunun. Sonra Hiddify-da yuxarı sağdakı **+** işarəsinə və **Mübadilə buferi** (Clipboard) bəndinə toxunun. iPhone yapışdırmağa icazə soruşarsa, icazə verin.
- **Tətbiq profil əlavə etməyin alınmadığını bildirir.** Serverlər səhifəsində **Kopyalayın** düyməsinin yanında eyni siyahını başqa ünvanda saxlayan **güzgü** keçidi var. Barmağınızı onun üzərində saxlayın, keçidi kopyalayın və əsas keçidin əvəzinə tətbiqə onu əlavə edin.
- **Qoşulma bitmir, yaxud əvvəl işləyirdi və dayandı.** Siyahınızdakı pulsuz serverlər artıq bağlanmış ola bilər, ona görə yeni siyahı götürün. Hiddify-da profil kartındakı iki oxlu düyməyə toxunun. Karing-də **My Profiles** bölməsini açın və oxlu bulud işarəsinə toxunun. Dəyişiklik olmadı? Başqa ölkənin keçidini kopyalayın və eyni qaydada əlavə edin. Karing-də bunun üçün **Remark** sahəsinə başqa ad yazın.
- **Qoşulub, amma sayt açılmır.** Başqa serveri özünüz seçin. Hiddify-da böyük düymənin altındakı server kartına toxunun. Karing-də ən aşağıdakı server sətrinə toxunun.
- **App Store-unuzda nə Hiddify, nə də Karing var.** Mövcudluq Apple hesabınızın ölkəsindən asılıdır. Kompüterdən istifadə imkanınız varsa, ümumiyyətlə tətbiqsiz üsul da daxil olmaqla [kompüterlə üç üsulu](phone-iphone.az.md) sınayın.
- **Tətbiq pul istəyir.** Həm Hiddify Proxy & VPN, həm də Karing pulsuzdur. App Store-da tərtibatçının adını yoxlayın (Hiddify üçün Holistic Resilience, Karing üçün Supernova Nebula LLC): oxşar saxta tətbiqlər olur.

Həmçinin baxın: [beş pulsuz tətbiq cədvəli](iphone-apps.az.md) · [köhnə iPhone təlimatı](iphone-old.az.md) · [iOS yeniləməsindən sonra kömək](iphone-after-update.az.md).

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
