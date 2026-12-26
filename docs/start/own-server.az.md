---
layout: guide
lang: az
title: "Öz serverinizi quraşdırın"
description: "Kiçik bir server icarəyə götürün, tətbiq onu başqa heç kimin istifadə etmədiyi VPN-ə çevirəcək."
entrance: expert
order: 31
---

# Öz serverinizi quraşdırın

[English](own-server.md)

Təcrübəli istifadəçilər üçün. Başqa ölkədə kiçik bir server icarəyə götürürsünüz, tətbiq isə onu quraşdırır. Ondan başqa heç kim istifadə etmir və bütün sürət sizə məxsusdur.

> **Bu, digər təlimatlardan daha çətindir.** İki əmr yazacaq və hostinq şirkətinə, yəni server icarəyə verən şirkətə ödəniş edəcəksiniz. Heç vaxt terminal açmamısınız? Açmış birindən yanınızda oturmasını xahiş edin.

**Lazım olan düymə: Set up the server (Serveri quraşdır)**

## Əvvəlcə serveri icarəyə götürün

1. Mac-də Terminal, Windows-da PowerShell açın. `ssh-keygen -t ed25519` yazın və suallar bitənədək Enter düyməsini basın. Bu, şifrə əvəzinə serverinizi açan fayl yaradır. Üzərinə yazmaq barədə soruşsa, `n` yazın: sizdə artıq biri var.
2. `cat ~/.ssh/id_ed25519.pub` yazın. `ssh-ed25519` ilə başlayan bir sətir görünür. Onu kopyalayın.
3. Xaricdə **Debian** və ya **Ubuntu** olan ən kiçik serveri sifariş edin. Əvvəlcə aylıq qiymətə baxın və illik deyil, aylıq ödəyin. Sətri sifarişdə SSH açarı istənilən yerə yapışdırın.

## Sonra qoyun tətbiq onu quraşdırsın

1. Proxy Workbench-i açın və soldan **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Bütün üsullar və ayarlar), sonra **For experienced people** (Təcrübəli istifadəçilər üçün) və **Set up my own server** (Öz serverimi quraşdır) düymələrinə basın.
3. Yeni serverin ünvanını **Server address** (Server ünvanı) sahəsinə yapışdırın. **SSH key file on this computer** (Bu kompüterdəki SSH açar faylı) sahəsinə `~/.ssh/id_ed25519` yazın.
4. **Cover site** (Örtük sayt) sahəsinə olduğunuz yerdə açılan böyük xarici saytı yazın. Kənar şəxslər serveriniz əvəzinə onu görəcək.
5. **See what will change** (Nəyin dəyişəcəyinə bax) düyməsinə basın. Barmaq izini hostinq saytındakı ilə müqayisə edin. Fərqlidir? Burada dayanın.
6. **Set up the server** (Serveri quraşdır) düyməsinə basın və **Done** (Hazırdır) yazısını gözləyin.
7. **Connect** (Qoşulun) düyməsinə basın.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Serverdəki dəyişikliklər siyahısı və onun barmaq izi -->

**Bilməli olduğunuz bir məqam.** Kimin ödədiyini hostinq şirkəti bilir və ünvan sonradan bloklana bilər. `id_ed25519` faylı serverinizi açır: onu heç kimə göndərməyin.

## İşləmədisə

- **“Could not work with the server” (Serverlə işləmək mümkün olmadı).** Ünvanı yoxlayın. Bəzi şirkətlər `root` əvəzinə başqa ad istifadə edir, məsələn `ubuntu`: onu **User** (İstifadəçi) sahəsinə yazın.
- **Sizə yalnız şifrə veriblər.** Hostinq saytında serverin konsolunu açıb daxil olun. `LINE` əvəzinə öz sətrinizi qoyaraq bu əmri işlədin: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Hostinq saytı barmaq izini göstərmir.** Eyni konsolda `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` əmrini işlədin.
- **“This cover site is not suitable” (Bu örtük sayt uyğun deyil).** Başqa böyük sayt yazın.
- **İşləyirdi və sonra dayandı.** **Check the server** (Serveri yoxla) düyməsinə basın. İşləyirsə, ünvanı bloklanmış ola bilər: hostinq şirkətindən başqa ünvan istəyin.
- **Artıq lazım deyil.** **Remove from the server** (Serverdən sil) düyməsinə basın. Sonra hostinq saytında serveri silin, yoxsa ödəniş etməyə davam edəcəksiniz.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
