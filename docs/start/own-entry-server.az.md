---
layout: guide
lang: az
title: "İcazə verilən saytlar olan şəbəkə üçün öz giriş serveriniz"
description: "Daha çox ödəməzdən əvvəl ünvanı yoxlayın, sonra iki serveri bir çıxışda birləşdirin."
entrance: expert
order: 32
---

# İcazə verilən saytlar olan şəbəkə üçün öz giriş serveriniz

[English](own-entry-server.md)

Əvvəlcə [Yalnız icazə verilən saytlar açılır](allowed-sites-only.az.md) səhifəsini oxuyun: orada bunun qiyməti, sizi kimin tanıyacağı və nəticəyə niyə heç kimin zəmanət verə bilməyəcəyi yazılıb.

Hələlik tətbiq yalnız bir ölkənin icazə verilən saytlarını tanıyır və bu üsul onlara ehtiyac duyur. Başqa yerlərdə ilk yoxlama aydın cavab vermir.

Sizə [xaricdə öz serveriniz](own-server.az.md) və ölkə daxilində ikinci server, yəni giriş serveri üçün pul lazımdır. Tətbiq davam etməzdən əvvəl şəbəkənin onun ünvanını buraxıb-buraxmadığını yoxlayır.

**Lazım olan düymə: Check from this computer (Bu kompüterdən yoxla)**

## Nə etməli

Proxy Workbench-i açın və soldan **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **All ways and settings** (Bütün üsullar və ayarlar) → **Find out why a site does not open** (Saytın niyə açılmadığını öyrənin), sonra **Only a few sites open here** (Burada yalnız bir neçə sayt açılır) düyməsinə basın. Tətbiq sizi yeddi addımdan keçirir.

1. **Şəbəkəni yoxlayın.** İstənilən VPN-i söndürün və kompüteri [telefonun giriş nöqtəsinə](allowed-sites-only.az.md#kompüterdə) qoşun. **Check from this computer** (Bu kompüterdən yoxla) düyməsinə basın.
2. **Xaricdəki server.** Xaricdəki serverinizi seçin və **Continue** (Davam et) düyməsinə basın.
3. **Server kimin adınadır.** Xəbərdarlığı oxuyun. Yalnız qəbul edirsinizsə davam edin: **I understand that the provider knows who I am** (Provayderin kim olduğumu bildiyini anlayıram) qutusunu işarələyin və **Continue** (Davam et) düyməsinə basın.
4. **Ölkə daxilində server icarəyə götürün.** Saatlıq ödənişlə ən ucuzunu sifariş edin. Tətbiq `ssh-ed25519` ilə başlayan bir sətir göstərir: onu sifarişdə SSH açarı istənilən yerə yapışdırın. Yeni serverin ünvanını yazın və **Continue** (Davam et) düyməsinə basın.
5. **Ünvanını yoxlayın.** Yenə telefonun giriş nöqtəsində **Check from this computer** (Bu kompüterdən yoxla) düyməsinə basın. Hər şeyi bu yoxlama həll edir.
   - **Ünvan açılır.** 6-cı addıma keçin.
   - **Açılmır.** Əvvəlcə yeni ünvan sifariş edin, köhnə serveri yalnız bundan sonra silin. Əks halda eyni ünvanı geri ala bilərsiniz. Yeni ünvanı yazın və **Take another address** (Başqa ünvan götür) düyməsinə basın.
6. **Serveri quraşdırın.** Kompüteri adi internetə qoşun və **Start setting up** (Quraşdırmanı başlat) düyməsinə basın. Barmaq izini hostinq saytındakı ilə müqayisə edin. Eynidir? **They are the same** (Eynidir) düyməsinə basın, dəyişikliklər siyahısını oxuyun və **Set up the server** (Serveri quraşdır) düyməsinə basın.
7. **Hər iki serveri birlikdə yoxlayın.** Giriş nöqtəsinə qayıdın və **Check from this computer** (Bu kompüterdən yoxla) düyməsinə basın. **Everything works** (Hər şey işləyir) yazısını görəndə **Connect** (Qoşulun) düyməsinə basın.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: Tətbiq şəbəkənin giriş serverinin ünvanını buraxıb-buraxmadığını göstərir -->

**Bilməli olduğunuz bir məqam.** Nə qədər itirməyə hazır olduğunuzu əvvəlcədən müəyyən edin. Tətbiq ödədiklərinizi toplayır, beləliklə nə qədər xərclədiyinizi görürsünüz.

## İşləmədisə

- **Ardıcıl üç ünvan keçmədi.** **Another provider** (Başqa provayder) düyməsinə basın və ya burada dayanın. Eyni yerdə yeni cəhdlər nadir hallarda kömək edir.
- **Bu kompüterdən yoxlaya bilmirsiniz.** **Ask someone who is there** (Orada olan birindən soruş) link yaradır. Həmin şəxs onu öz tətbiqində açıb cavabı sizə göndərir.
- **İşləyirdi və sonra dayandı.** Eyni bölməni açın və yenidən yoxlayın. Tətbiq iki serverdən hansının cavab vermədiyini göstərir.
- **İmtina edirsiniz.** Hostinq saytlarında hər iki serveri silin, yoxsa ödəniş etməyə davam edəcəksiniz.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
