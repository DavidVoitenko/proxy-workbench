---
layout: guide
lang: tr
title: "Linux için kayıtsız ücretsiz VPN"
description: "Proxy Workbench'i Linux'ta AppImage, tek komutla kurulum veya CLI ile çalıştırın. Uygulama bazlı kurallar ve ekransız sunucu desteği."
entrance: open
order: 64
---

# Linux için kayıtsız ücretsiz VPN

[English](free-vpn-linux.md)

Proxy Workbench, Linux masaüstü ve sunucuları için hesap ve reklam olmayan ücretsiz, açık kaynaklı (AGPL-3.0-only) bir VPN’dir. Tarayıcınızı, tek bir programı veya tüm makineyi yönlendirmek için AppImage, tek komutla yükleyici veya terminal CLI kullanın.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.tr.html">Proxy Workbench’i indir</a></p>

## Linux’ta nasıl yüklenir ve bağlanılır

1. [İndirme sayfasından](https://proxyworkbench.com/download.tr.html) Linux AppImage dosyasını indirin ve `sha256sum 'FILE'` ile doğrulayın. Veya tek komutla yükleyin: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([ayrıntılar](connect.tr.md#one-command)).
2. AppImage’i doğrudan kullanıyorsanız `chmod u+x 'FILE'` komutunu çalıştırın ve başlatın. Uygulama tarayıcınızda açılır.
3. Soldan **İnternet** bölümünü seçin ve **Bağlan** düğmesine basın.
4. Ücretsiz sunucularla ilgili ilk açılış notunu okuyun ve **Anladım, bağlanın** veya bunları atlamak için **Yalnızca başkalarının sunucuları olmadan** seçeneğini seçin.
5. Sistem proxy’sini yok sayan terminal araçları ve uygulamalar için [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın ve `polkit`/`pkexec` istemini onaylayın.

Ücretsiz sunucular yabancılar tarafından işletilir: üzerlerinde parola, bankacılık ve iş anahtarlarından kaçının ([Ne kadar güvenli?](is-it-safe.tr.md)). WireGuard masaüstü penceresini tercih ediyorsanız [Pencereli Linux WireGuard](wireguard-linux-window.tr.md) sayfasına bakın.

## Ekranı olmayan bir Linux sunucusunda çalışır mı?

Evet. Çekirdek 5.12 veya daha yenisinde `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` komutu tüm sunucuyu kendi adresinizden yönlendirir ve SSH bağlantı noktasını erişilebilir tutar. Tam adımlar ve `systemd` kurulumu: [Tüm Linux’u tek adresten yönlendirin](linux-whole-system.tr.md).

## Yalnızca tek bir Linux programını VPN’den geçirebilir miyim?

Evet. Masaüstü uygulamasında **Bağlantıdan geçecek siteleri seçin → Programlar** altında **Yalnızca bu programlar VPN üzerinden** seçeneğini belirleyin ve **Tüm bilgisayar** seçeneğini açın. Terminalde `--device --only-app /path/to/program` parametresini verin ([ayrıntılar](whole-computer.tr.md#yalnızca-bazı-programlar)).

## Proxy Workbench’i temiz şekilde nasıl kaldırırım?

Sistem proxy ayarlarınızı geri yükledikten sonra verilerinizi koruyarak uygulamayı kaldırmak için `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` komutunu çalıştırın. Elle temizlik gerekirse [Uygulamayı kaldırın](remove-the-app.tr.md) sayfasına bakın.

## İşe yaramadıysa

- **Tüm bilgisayar anahtarı gizli.** `polkit` (bazı dağıtımlarda `pkexec`) paketini yükleyin ve uygulamayı yeniden başlatın.
- **Başka bir VPN (WireGuard, Tailscale) etkin.** `--device` bunun üzerine yazmayı reddeder; önce diğerini kapatın veya yalnızca tarayıcı modunu kullanın.
- **AppImage başlamıyor.** `chmod u+x 'FILE'` komutunu ve sisteminizin FUSE desteğini kontrol edin ya da terminal CLI’yi deneyin.
- **Ücretsiz sunucular sık sık kopuyor.** Günlük sunucular veya iş makineleri için [kendi sunucunuz](own-server.tr.md) daha kararlıdır.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
