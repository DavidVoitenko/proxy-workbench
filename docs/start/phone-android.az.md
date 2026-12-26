---
layout: guide
lang: az
title: "Android telefonda bloklanmış saytları açın"
description: "Bir tətbiq quraşdırın və bir düyməyə toxunun. Kompüter və hesab lazım deyil."
entrance: open
order: 2
---

# Android telefonda bloklanmış saytları açın

[English](phone-android.md)

Telefonlar üçün Workbench VPN adlı pulsuz tətbiq var. Kompüter və hesab lazım deyil. Android 10 və sonrakı versiyalı telefonlar və [planşetlər](tablet.az.md) üçündür.

**Lazım olan düymə: Qoşulun**

## Nə etməli

1. Telefonda [yükləmə səhifəsini](https://proxyworkbench.com/download.az.html#android) açın və Android faylına, `.apk` faylına toxunun. Yalnız həmin səhifədən götürün, çatdan gələn faylı heç vaxt istifadə etməyin. Əsas fayl (`ARM64`) demək olar ki, bütün telefonlara uyğundur. Quraşdırılmır? [Nə etməli olduğuna baxın](#does-not-install).
2. Faylı açın. Android brauzerinizin tətbiq quraşdırmasına icazə verib-vermədiyini soruşur. İcazə verin və **Quraşdır** düyməsinə toxunun.
3. **Workbench VPN** tətbiqini açın, **Başla**, sonra **Qoşulun** düyməsinə toxunun. Tətbiq tanımadığınız şəxslərin serverləri barədə məlumat verir: **Aydındır, qoşul** düyməsinə toxunun. Saytlarınızın onlardan keçməsini istəmirsinizsə, **Başqalarının serverləri olmadan** düyməsinə toxunun.
4. Android tətbiqin trafikinizə nəzarət edə biləcəyi barədə xəbərdarlıq edir. Hər VPN tətbiqi üçün bu xəbərdarlıq göstərilir, çünki bütün trafik tətbiqdən keçir. Pulsuz serverin sahibi hansı saytları açdığınızı görə bilər. Bu sizin üçün uyğundursa, razılaşın.
5. **Qoşulub** yazısını görəndə əvvəllər açılmayan saytı açın.

<img src="../assets/screenshots/open/android-on.webp" alt="Telefonda Workbench VPN: Qoşulub yazısı, ölkə və sürət" width="260">

**Bilməli olduğunuz bir şey.** Pulsuz serverlər başqalarına məxsusdur və sahibi hansı saytları açdığınızı görə bilər. Saytlara baxmaq və video izləmək olar, parollar və bank əməliyyatları üçün onlardan istifadə etməmək daha yaxşıdır. Tətbiq serversiz üsuldan istifadə edəndə internet provayderiniz də hansı saytları açdığınızı görür.

## Tətbiq başqa nə edə bilər

<p><img src="../assets/screenshots/open/android-countries.webp" alt="Ölkələr səhifəsi: Ən sürətli seçimi və siyahı, xətlər hər ölkənin nə qədər tez cavab verdiyini göstərir" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="Öz serverim və ya proxy səhifəsi, Yoxla və qoşul düyməsi" width="260"></p>

- **Başqa ölkə.** Aşağıdakı **Ölkələr** düyməsinə toxunun və seçim edin. Başlanğıcda **Ən sürətli** seçilir. [Bu barədə ətraflı](choose-country.az.md)
- **Nə üçün.** Əsas səhifədə ölkənin altındakı **Nə üçün: hər şey** bölməsinə toxunun və **Hər şey**, **Video** (əvvəlcə daha sürətli serverlər), **Zənglər** (sabit səs), **Oyunlar** (ən tez cavab) və ya **Süni intellekt** (**Süni intellekt xidmətləri üçün** bölməsindəki xidmətlər) seçin. Tətbiq bir neçə serveri müqayisə edir. Mobil internetdə video üçün sürət yoxlaması hər serverə ən çox 1 MB sərf edir və toxunmağınızı gözləyir. Seçiminiz tətbiq serveri dəyişəndə də qalır. Heç biri uyğun gəlməsə, tətbiq adi qaydada qoşulur və bunu bildirir.
- **Bu server yaxşıdır?** **Daha çox → Sürət və ünvan** bölməsinə, sonra **Yoxlayın** düyməsinə toxunun. [Bu sözlərin mənası](check-connection.az.md)
- **Bu serverlə nə açılır.** **Daha çox** bölməsinə, sonra **Açılan saytlar** düyməsinə toxunun. Tətbiq YouTube, Telegram, Instagram, süni intellekt xidmətlərini və başqalarını yoxlayır. Açılmayan birinə toxunun, tətbiq onu açan server axtaracaq.
- **Qoruma.** **Daha çox**, sonra **Qoruma** bölməsinə toxunun. **Standart** (bir server), **Qapalı** (arxasında Cloudflare WARP olan server, beləliklə server sahibi saytlarınızı, Cloudflare isə ünvanınızı görmür) və ya **İkiqat** (iki ölkədə iki server) seçin. [Bu barədə ətraflı](../vpn/double-protection.md)
- **Yalnız icazə verilən saytların açıldığı şəbəkələr.** **Daha çox**, sonra **Məhdud şəbəkələr** bölməsinə toxunun. Belə şəbəkədə olub-olmadığınızı və server ehtiyatının hazır olub-olmadığını görəcəksiniz. [Bu barədə ətraflı](allowed-sites-only.az.md)
- **Televizor və ya konsola VPN verin.** Server vasitəsilə qoşulu olanda əsas səhifədə **VPN-i televizorla paylaş** düyməsinə (və ya **Daha çox**, sonra **VPN-i paylaş** bölməsinə) toxunaraq telefonun VPN bağlantısını Wi-Fi və ya giriş nöqtənizlə proxy menyusu olan PlayStation, Switch, noutbuk, planşet və ya televizora verin. [Adi giriş nöqtəsi niyə VPN-dən yan keçir](android-hotspot-vpn.az.md) · [Bu barədə ətraflı](tv-console-router.az.md)
- **Bankı VPN-dən kənarda saxlayın.** **Daha çox**, sonra **VPN-dən istifadə edən tətbiqlər** bölməsinə toxunun və siyahıda bank tətbiqini söndürün. Telefonun bütün tətbiqləri oradadır, axtarış onları ada görə tapır.
- **Android Auto, mesajlar, Wi-Fi zəngləri və ödənişlər.** VPN aktiv olduqda onlar tez-tez pozulur. Qoşulduqdan sonra əsas səhifə bir dəfə onların VPN-dən kənara buraxılmasını soruşur: **VPN-dən kənara burax** düyməsinə toxunun. **Yalnız bloklananlar** rejimində onlar özləri kənardan keçir. [Dəqiq nə və nə vaxt](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **Oyunlar və zənglər.** **Daha çox**, sonra **Oyunlar və zənglər** bölməsinə toxunun. Zənglər və oyunlar üçün serverin cavab müddətini və itirilmiş paketləri görə, gecikməsi və itkiləri daha az olan server axtara və yalnız seçdiyiniz oyunun VPN-dən istifadə etməsinə icazə verə bilərsiniz. VPN gecikməni nadir hallarda azaldır, oyun və ya onun serverləri bloklananda kömək edir.
- **Öz proxy-niz.** **Daha çox**, sonra **Öz serveriniz və ya proxy** bölməsinə toxunun. Satıcının göndərdiyi sətri yapışdırın və **Yoxlayın və qoşulun** düyməsinə toxunun. [Bu barədə ətraflı](own-proxy.az.md)
- **ChatGPT və başqa süni intellekt xidmətləri.** **Daha çox**, sonra **Süni intellekt xidmətləri üçün** bölməsinə toxunun. Lazım olanları seçin, tətbiq onların qəbul etdiyi server axtaracaq. [Bu barədə ətraflı](ai-services.az.md)
- **Özü yandır.** **Daha çox**, sonra **Avtomatik yandır** bölməsinə toxunun. Səhifədə Android ayarlarında etməli olduğunuz üç addım göstərilir.
- **Tanımadığınız Wi-Fi-də yandır.** **Daha çox → Avtomatik yandır → Tanımadığınız Wi-Fi-də yandır** bölməsində (ilkin olaraq söndürülüb) VPN **Bura evdir** kimi qeyd edilməyən hər Wi-Fi şəbəkəsində son seçdiyiniz ölkə, qorunma və saytlarla avtomatik qoşulur. Mobil şəbəkələrin ayrıca açarı var. Şəbəkələr yer icazəsi və ya Wi-Fi adları olmadan tanınır, ona görə yönləndiricinizi dəyişsəniz, **Bura evdir** seçimini yenidən edin. Əllə söndürülən VPN şəbəkə dəyişənədək sönülü qalır, giriş səhifəsi olan Wi-Fi isə daxil olanadək gözləyir. Tətbiq bağlı olanda Android-in həmişə aktiv VPN ayarı daha etibarlıdır; batareya məhdudiyyəti olmadıqda arxa planda da başlaya bilər. Android buna mane olsa, **Qoşulun** düyməsi olan bildiriş çıxır.
- **Fasilə və avtomatik söndürmə.** Qoşulu olanda **Fasilə ver** düyməsinə toxunaraq VPN-i 5 dəqiqə, 15 dəqiqə və ya 1 saat söndürüb avtomatik yenidən yandıra, yaxud **Bir saata söndür** seçə bilərsiniz.
- **Bildiriş düymələri.** Qoşulu olanda bildirişdə **Bağlantını kəsin**, **Başqa server** və **Fasilə ver** (15 dəqiqə) düymələri olur. Kilidli telefonda **Bağlantını kəsin** və **Fasilə ver** düymələri üçün PIN və ya barmaq izi lazımdır (Android 12 və sonrakı versiyalar).
- **Əsas ekran düyməsi.** Vəziyyəti görmək, VPN-i yandırıb-söndürmək üçün **Daha çox → Avtomatik yandır → Əsas ekrana düymə qoyun** bölməsindən 2x1 düyməni əlavə edin.
- **Son ölkələr.** Əsas səhifədə son üç ölkənin bayraqlarından birinə toxunaraq həmin ölkəyə qoşulun. Bayrağı silmək üçün üzərinə basıb saxlayın.
- **Tətbiqi yaxınınızdakı biri ilə paylaşın.** **Daha çox**, sonra **Tətbiqi paylaş** bölməsinə toxunun. Kodun digər telefonda işləməsi üçün internet lazımdır. İnternet yoxdursa, eyni səhifədə **GitHub açılmır?** düyməsinə toxunun, sonra **Wi-Fi ilə paylaşın** və ya **Fayl kimi göndərin** düyməsinə toxunun.
- **Başqa telefona köçürün.** **Daha çox**, sonra **Başqa telefona köçür** bölməsinə toxunun (yaxud yeni quraşdırmanın ilk səhifəsində **Bu tətbiq məndə var** seçin). Aşağıya baxın.
- **Ünvanınızı həmişə gizlədin.** **Daha çox → Təcrübəlilər üçün → VPN-dən hansı saytlar istifadə edir** bölməsinə toxunun və **Ünvanımı həmişə gizlət** seçimini yandırın. Saytlar bundan sonra yalnız server vasitəsilə açılır. Android tətbiqi özü bağlasa, saytlar ünvanınızı yenidən görər. Android-in VPN ayarlarında **VPN-siz bağlantıları blokla** seçimi bunun qarşısını alır.
- **Hər şey qaydasındadır?** Telefonu, şəbəkəni və tətbiqi bir toxunuşla yoxlamaq və şəxsi məlumatlar olmadan hesabatı kopyalamaq üçün **Daha çox → Kömək → Hər şey qaydasındadır?** bölməsinə toxunun. [Bu barədə ətraflı](it-does-not-work.az.md#hər-şey-qaydasındadır)
- **Yeni versiyaları əldə edin.** Tətbiq özünü yeniləyir. Bəzən Android təsdiq etməyinizi istəyir. Yeniləmə barədə hər şey **Daha çox → Təcrübəlilər üçün → Yeniləmə** bölməsindədir (yeniləmə hazır olanda **Daha çox → Yeniləmə** bölməsində də görünür).
- **Başqa tətbiq üçün pulsuz proxy-lər.** **Daha çox**, sonra **Pulsuz proxy-lər** bölməsinə toxunun. [Bu barədə ətraflı](find-free-proxies.az.md#on-an-android-phone)
- **Gözə dəyməyən tətbiq.** **Daha çox → Gözə dəyməyən tətbiq** bölməsində əsas ekranda neytral nişan və ad (Kalkulyator, Qeydlər, Hava və ya Saat) seçə, telefonun PIN-i, naxışı, barmaq izi və ya üzü ilə kilidi yandıra, yaxud saxlanmış məlumatları silib tətbiqi bağlamaq üçün **Hər şeyi sil** düyməsinə toxuna bilərsiniz. Android əsl adı Android ayarlarında, qoşulu olanda VPN nişanını vəziyyət sətrində və sistemin tələb etdiyi bildirişi yenə saxlayır.
- **Diliniz.** Tətbiq 24 dildə danışır və telefonun dilindən istifadə edir. **Daha çox → Dil və mövzu** yalnız tətbiqin dilini dəyişir.

**Quraşdırmadan sonra.** 2-ci addımda verdiyiniz icazəni geri götürün: telefon ayarlarında “naməlum tətbiqlər” axtarın, brauzerinizi seçin və icazəni söndürün.

**Tətbiqin edə biləcəkləri.** Kamera: yalnız kodu oxumaq üçün, Android əvvəlcə icazə istəyir. Telefon kilidi: yalnız tətbiq kilidini yandıranda. Tətbiqləri quraşdırmaq: yalnız öz yeniləmələrini. Kontaktlara, məkana, fayllara və mesajlara giriş istəmir.

## Başqa telefona köçürün

Bir addımla öz serverlərinizi və adlarını, seçdiyiniz ölkə və qorunma səviyyəsini, ulduzlanmış və gizlədilmiş serverləri, tətbiq və sayt qaydalarını, ünvan dəyişmə ayarını, dili və mövzunu köçürmək olar. Ümumi siyahılar, yoxlama nəticələri, qeydlər və cihaz qeydiyyatları (Cloudflare daxil olmaqla) köhnə telefonda qalır.

1. Köhnə telefonda **Daha çox → Başqa telefona köçür** bölməsini (həmçinin **Daha çox → Kömək** bölməsini) açın, **Bu telefondan göndər** düyməsinə toxunun və **Ekrandakı kod**, **Fayl** və ya **Wi-Fi ilə, internet olmadan** seçin. Tətbiq birdəfəlik ifadə yaradır və onu bir dəfə göstərir.
2. Yeni telefonda ilk səhifədə **Bu tətbiq məndə var** düyməsinə toxunun (yaxud **Daha çox → Başqa telefona köçür → Bu telefona gətir** bölməsini açın), sonra kodu skan edin və ya faylı açıb ifadəni daxil edin.
3. Nələrin köçəcəyini oxuyun, sonra **Bu telefondakı hər şeyi əvəz et** və ya **Buradakılara əlavə et** seçin. Köçürmədən sonra heç nə öz-özünə qoşulmur.

Faylı heç vaxt onun ifadəsi ilə birlikdə göndərməyin. Tətbiqin köhnə versiyası yeni köçürmə kodlarını nəzakətlə rədd edir. Eyni `.pwopen` faylını kompüter proqramında da açmaq olar: proqram öz serverlərinizi əlavə edir, telefon ayarlarını isə xəta vermədən kənarda saxlayır.

<a id="does-not-install"></a>

## Fayl quraşdırılmır

Telefonun nə yazdığına baxın.

- **“Paketin təhlilində problem var idi”.** Çox vaxt telefon köhnə olur. **Ayarlar**, sonra **Telefon haqqında** bölməsini açın: Android 10 və ya daha yenisi lazımdır. Daha köhnə telefonda tətbiq işləməyəcək, amma telefonu [kompüterdən keçirmək olar](tv-console-router.az.md). Android versiyası uyğundursa, fayl tam yüklənməyib: onu silin və yenidən yükləyin.
- **“Bu tətbiq telefonunuza uyğun gəlmədiyi üçün quraşdırılmadı”.** Bu, yanlış fayldır. [Yükləmə səhifəsində](https://proxyworkbench.com/download.az.html#android) böyük düyməyə toxunun: həmin fayl demək olar ki, bütün telefonlara uyğundur. O da quraşdırılmırsa və telefon köhnədirsə ya da TV pristavkasıdırsa, düymənin altındakı digər faylları açın və `ARMv7` götürün. Chromebook və ya emulyator üçün `x86-64` lazımdır.
- **“Bu paketin mövcud paket ilə ziddiyətinə görə tətbiq quraşdırılmadı”.** Telefonda başqa yerdən quraşdırılmış Workbench VPN artıq var. Onu silin və bizim səhifədəki faylı quraşdırın.
- **Samsung telefonu quraşdırmağa və ya yeniləməyə icazə vermir.** Buna Auto Blocker qoruması mane olur. **Ayarlar**, sonra **Təhlükəsizlik və məxfilik**, sonra **Auto Blocker** bölməsini açın. Onu söndürün, tətbiqi quraşdırın və yenidən yandırın.
- **Telefon bu mənbəyə tətbiq quraşdırmağın qadağan olduğunu yazır.** Həmin mesajda **Ayarlar** düyməsinə toxunun və brauzerə icazə verin. Sonra icazəni geri götürün.
- **Telefon sizi gözləməyə məcbur edir və ya mağazadan kənar tətbiqi bloklayır.** Kompüterdəki Proxy Workbench-dən USB vasitəsilə [telefona kabellə quraşdıra bilərsiniz](#by-cable).
- **Yer çatışmır.** Ən azı 200 MB yer boşaldın.

Heç nə kömək etmədi? [Bizə yazın](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose): telefonun modeli, Android versiyası və ekrandakı sözlər.

<a id="by-cable"></a>

## Telefona kabellə quraşdırın

Google [Android Developer Verification](https://developer.android.com/developer-verification) sistemini təqdim etdi (2026-cı ildə seçilmiş bölgələrdə ilkin tətbiq, 2027-ci ildə qlobal genişlənmə). Android Google Play-dən kənar `.apk` faylını təsdiqləməyi istəyəndə iki seçiminiz var:

1. Android təsdiqlənməmiş tətbiqlər üçün genişləndirilmiş quraşdırma axını təklif edirsə, Developer options bölməsində birdəfəlik quraşdırmanı (gözləmə müddəti daxil olmaqla) tamamlayın və yükləmə səhifəmizdən `.apk` faylını quraşdırın. Orada həmişə SHA-256 dəyərini yoxlayın və zərərli proqram xəbərdarlıqlarını heç vaxt söndürməyin.
2. Bu gözləmə müddəti olmadan kompüterdən USB kabel vasitəsilə quraşdırmaq üçün aşağıdakı addımları izləyin. Google `adb` USB quraşdırmasını əvvəlki kimi əlçatan saxlayır.

Kompüterdəki Proxy Workbench-də **All ways and settings → Phone and other devices → Android phone** (Bütün yollar və ayarlar → Telefon və digər cihazlar → Android telefon) bölməsini açın, sonra **Install on the phone by cable** (Telefona kabellə quraşdır) düyməsinə basın. Kart telefonu izləyir və hansı addımda olduğunuzu göstərir.

1. **Telefonu kabellə qoşun.** Yalnız enerji deyil, məlumat da ötürən USB kabeldən istifadə edin.
2. **USB sazlamanı yandırın.**
   - **Android:** **Ayarlar → Telefon haqqında** → **Yığım nömrəsi** üzərinə 7 dəfə toxunun → **Ayarlar → Sistem → Tərtibatçı seçimləri** bölməsinə qayıdın → **USB sazlama** seçimini yandırın.
   - **Samsung:** **Ayarlar → Telefon haqqında → Proqram təminatı haqqında məlumat** → **Yığım nömrəsi** üzərinə 7 dəfə toxunun, sonra **Tərtibatçı seçimləri → USB sazlama** (Samsung quraşdırmanı bloklayarsa, **Təhlükəsizlik və məxfilik** bölməsində **Auto Blocker** seçimini söndürün).
   - **Xiaomi:** **Ayarlar → Telefon haqqında** → **OS versiyası** üzərinə 7 dəfə toxunun, sonra **Əlavə ayarlar → Tərtibatçı seçimləri** → **USB sazlama** və **USB ilə quraşdır** seçimlərini yandırın.
3. **Telefonda bu kompüterə icazə verin.** Ekranın kilidini açın və telefon USB sazlama barədə soruşanda **İcazə ver** düyməsinə toxunun.
4. **Install (Quraşdır) düyməsinə basın.** Proqram telefondan prosessor növünü soruşur, uyğun buraxılış APK faylını yalnız düyməyə basdıqdan sonra yükləyir və həm SHA-256, həm də layihənin imza sertifikatını yoxlayır.

Kompüterdə Android Platform Tools (`adb`) yoxdursa, kart rəsmi Google keçidini göstərir ([developer.android.com/tools/releases/platform-tools](https://developer.android.com/tools/releases/platform-tools)). ZIP faylını yükləyin, içində `platform-tools` qovluğu olacaq şəkildə **Yükləmələr** qovluğunda açın və **Check again** (Yenidən yoxla) düyməsinə basın (və ya `platform-tools` qovluğunu standart Android SDK qovluğuna qoyun: Windows-da `%USERPROFILE%\AppData\Local\Android\Sdk\`, macOS-da `~/Library/Android/sdk/`, Linux-da `~/Android/Sdk/`). Proqram `adb`-ni heç vaxt gizli yükləmir.

Telefonda Android 10 və ya daha yenisi olmalıdır. Eyni və ya daha yeni versiya artıq quraşdırılıbsa, kart bunu göstərir. Başqa biri tərəfindən imzalanmış nüsxə heç vaxt avtomatik silinmir. Tətbiq quraşdırılıb telefonda açıldıqdan sonra **Tərtibatçı seçimləri** bölməsində **USB sazlama** seçimini yenidən söndürün.

## İşləmədi

- **Telefon faylla bağlı xəbərdarlıq edir.** Mağazadan kənar tətbiq üçün “Naməlum tərtibatçı” xəbərdarlığı adi haldır. Telefon virus adı çəkirsə və ya tətbiqi zərərli sayırsa, dayanın və qorumanı söndürməyin.
- **“Hələ qoşulmaq olmadı”.** **Yenidən yoxlayın** düyməsinə toxunun. **Başqa şəbəkə seçin** düyməsi varsa, onu sınayın.
- **Bir sayt açılmır.** **Daha çox**, sonra **Sayt açılmır?** bölməsinə toxunun. Ünvanını yazın.
- **Başqa VPN aktivdir.** Android eyni vaxtda yalnız bir VPN-ə icazə verir. Digərini söndürün.
- **Android Auto işə düşmür, yaxud RCS söhbətləri və Wi-Fi zəngləri gəlmir.** **Daha çox**, sonra **VPN-dən istifadə edən tətbiqlər** bölməsinə toxunun və siyahının üstündəki **Android Auto** və ya **SMS, RCS söhbətləri və Wi-Fi zəngləri** seçimini söndürün. [Bu barədə ətraflı](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **PayPal, eBay və ya bank əlavə təsdiq istəyir və ya hesabı bloklayır.** Oraya pulsuz serverlə daxil olmayın. [**Banklar, ödənişlər və satıcı hesabları**](../phone/phone-extras.md#banks-payments-and-seller-accounts) seçimini yandırın ki, bu saytlar VPN-dən kənardan keçsin.
- **Siyahıda tətbiq yoxdur.** Üstündəki **Sistem tətbiqlərini göstər** seçimini yandırın və ya adını yazın. [Bu barədə ətraflı](../phone/phone-extras.md#an-app-is-not-in-the-list)
- **Banklar kimi yalnız bir neçə sayt açılır.** [Yalnız icazə verilən saytlar açılır](allowed-sites-only.az.md) səhifəsini oxuyun.

## Təcrübəlilər üçün

- **Ünvanı avtomatik dəyişin.** **Daha çox → Təcrübəlilər üçün → Ünvanı avtomatik dəyiş** bölməsində hər 10, 30 və ya 60 dəqiqədən bir seçin. Tətbiq bağlantının yanında başqa server axtarır və yalnız işləyirsə ona keçir.
- **Öz serveriniz.** **Daha çox → Öz serveriniz və ya proxy** bölməsindəki sahəyə `vless://…` kimi keçidləri də yapışdırmaq olar. [Öz serveriniz](i-have-a-key.az.md)
- **Serverlərinizi kompüterdən gətirin.** Kompüterdə **All ways and settings** (Bütün yollar və ayarlar) düyməsinə, sonra **Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol və ya yönləndirici qoş) düyməsinə basın, **Android** seçin və kameranı koda tutun: tətbiq telefona köçürülür. **The app is installed** (Tətbiq quraşdırılıb) düyməsinə basın. Serverlərinizin olduğu növbəti kodu tətbiqin özündə skan edin: **Daha çox → Öz serveriniz və ya proxy → QR kodu skan et**.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
