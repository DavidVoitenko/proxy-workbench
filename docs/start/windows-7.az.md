---
layout: guide
lang: az
title: "Windows 7: daha yeni kompüterdən VPN paylaşın"
description: "Windows 7 kompüterinin brauzer trafikini evdəki daha yeni kompüterdə işləyən Proxy Workbench-dən keçirin."
entrance: open
order: 40
---

# Windows 7: daha yeni kompüterdən VPN paylaşın

[English](windows-7.md)

Proxy Workbench Windows 7-də işləmir, ona görə köhnə Windows 7 kompüteri eyni ev şəbəkəsindəki daha yeni kompüterin VPN-indən istifadə edə bilər.

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Eyni ev şəbəkəsindəki daha yeni Windows, macOS və ya Linux kompüterində Proxy Workbench-i açın, **Internet** (İnternet) bölməsinə keçin və **Connect** (Qoşulun) düyməsinə basın.
2. **All ways and settings** (Bütün üsullar və ayarlar) → **Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol və ya yönləndirici qoşun) → **TV and console** (Televizor və konsol) → **Console, or a TV with a proxy setting** (Proksi ayarı olan konsol və ya televizor) bölməsini açın, sonra **Show the address and the port** (Ünvanı və portu göstərin) düyməsinə basın. **Address** (Ünvan) və **Port** (Port) dəyərlərini qeyd edin (adətən `8888`, `8080` və ya `3128`).
3. Windows 7 kompüterini eyni ev yönləndiricisinə qoşun (Wi-Fi və ya kabellə, qonaq şəbəkəsinə yox).
4. Windows 7-də **Control Panel → Network and Internet → Internet Options → Connections → LAN settings** bölməsini açın.
5. **Use a proxy server for your LAN** seçimini işarələyin, yeni kompüterdəki **Address** (Ünvan) və **Port** (Port) dəyərlərini yazın, **Bypass proxy server for local addresses** seçimini işarələyin və iki dəfə **OK** basın.
6. Windows 7-də bir veb səhifə açın (ilk dəfə açılmaya bilər), yeni kompüterdə **Yes, allow** (Bəli, icazə verin) düyməsinə basın və səhifəni yeniləyin.

[Microsoft Windows 7 üçün təhlükəsizlik yeniləmələrini](https://learn.microsoft.com/en-us/lifecycle/products/windows-7) 2020-ci ilin yanvarında dayandırıb. Windows 7-dən onlayn bankçılıq, e-poçt parolları və ya həssas hesablar üçün istifadə etməyin və parolları tanımadığınız şəxslərin pulsuz serverləri üzərindən göndərməyin ([Bu nə dərəcədə təhlükəsizdir?](is-it-safe.az.md)).

Bəzi proqramlar Windows LAN proksi ayarlarını nəzərə almır. Firefox-da **Use system proxy settings** seçin və ya eyni ünvan və portu daxil edin. Yeni kompüter söndürüləndə və ya paylaşım dayananda yenidən internetə çıxa bilmək üçün Windows 7-də **Use a proxy server for your LAN** işarəsini götürün.

## Alınmadısa

- **Yeni kompüter icazə soruşmur.** Hər iki kompüterin eyni qonaq olmayan şəbəkəyə qoşulduğuna əmin olun. Yeni kompüterin təhlükəsizlik divarı daxil olan bağlantılar barədə soruşarsa, icazə verin.
- **İşləyirdi, amma yenidən başladıqdan sonra dayandı.** Yönləndiriciniz yeni kompüterə başqa ünvan vermiş ola bilər. Səhifəni yoxlayın və Windows 7-də ünvanı yeniləyin.
- **Dayandırdıqdan sonra internet yoxdur.** Windows 7 **LAN settings** bölməsində **Use a proxy server for your LAN** işarəsini götürün.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
