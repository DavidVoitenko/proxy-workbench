---
layout: guide
lang: pl
title: "Wbudowany VPN na iPhonie: co potrafi, a czego nie"
description: "Dlaczego ustawienia iPhone’a obsługują własny serwer IKEv2, ale nie VLESS, WireGuard ani otwarte listy serwerów."
entrance: open
order: 14.9
---

# Wbudowany VPN na iPhonie: co potrafi, a czego nie

[English](iphone-built-in-vpn.md)

Jeśli możesz zainstalować aplikację, wypróbuj najpierw [profil automatyczny](iphone-auto-switch.pl.md). Sam przełącza serwery, gdy jeden przestaje działać. Możesz też użyć [własnego serwera IKEv2](iphone-own-server.pl.md). Opisany niżej sposób z VPN Gate nie wymaga ani aplikacji, ani konta deweloperskiego.

## Przenieś własny profil IKEv2 za pomocą kodu QR

1. Podłącz iPhone’a i komputer do tej samej sieci domowej. W Proxy Workbench otwórz **Telefon i inne urządzenia → iPhone i Apple TV → Wbudowany VPN**.
2. Jeśli w aplikacji jest już skonfigurowany serwer IKEv2, wybierz swoje urządzenie. W przeciwnym razie wybierz gotowy plik `.mobileconfig` w formacie XML o rozmiarze do 256 KB. Profile mogą zawierać hasła i certyfikaty. Używaj wyłącznie pliku z własnego serwera.
3. Naciśnij **Pokaż kod QR** i nikomu go nie pokazuj. W ciągu 5 minut otwórz link z kodu aparatem w **Safari**. Jeśli przeglądarka ostrzeże o certyfikacie, porównaj adres i odcisk SHA-256 z ekranem komputera. Anuluj, jeśli się różnią lub nie możesz ich sprawdzić. Link zamyka się po pierwszym pobraniu.
4. Zezwól na pobranie, otwórz **Ustawienia → Pobrano profil** i sprawdź adres serwera, certyfikaty oraz reguły łączenia na żądanie. Zainstaluj profil w ciągu 8 minut i włącz VPN. Komputer można teraz wyłączyć.

Aby wycofać link, naciśnij **Anuluj pobieranie**. Aby usunąć zainstalowany profil, otwórz **Ustawienia → Ogólne → VPN i zarządzanie urządzeniami**, wybierz profil i stuknij **Usuń profil**.

## Przed połączeniem z VPN Gate

Serwery [VPN Gate](https://www.vpngate.net/en/) prowadzą nieznani wolontariusze. Mogą widzieć adresy stron i nieszyfrowany ruch. VPN Gate [przechowuje dzienniki połączeń przez co najmniej trzy miesiące](https://www.vpngate.net/en/about_abuse.aspx). L2TP/IPsec używa starszego szyfrowania i publicznego, wspólnego klucza. Nie wysyłaj przez to połączenie haseł ani danych bankowych.

Po włączeniu tego VPN-a profil każe telefonowi wysyłać cały ruch przez wybrany serwer. Jeśli połączenie się zerwie, ruch może ominąć VPN. Telefon sam nie zmienia serwerów i nie odświeża tej listy.

## Instalacja i wybór serwera

1. W **Safari** otwórz [Bez aplikacji i App Store](https://proxyworkbench.com/iphone.pl.html#builtin). Rozwiń sekcję i stuknij **Pokaż ostatni test**. Sprawdź datę i kraje. Jeśli profil jest niedostępny, zobacz ręczną konfigurację poniżej.
2. Stuknij „Pobierz profil VPN”. Jeśli Safari zapisze plik `iphone-builtin.mobileconfig`, otwórz go w Pobranych. Stuknij **Zezwól**. W ciągu [8 minut](https://support.apple.com/102400) otwórz **Ustawienia → Pobrano profil**.
3. Profil nie ma podpisu. Sprawdź, czy „Proxy Workbench · VPN Gate” zawiera tylko połączenia VPN, bez certyfikatów i zarządzania urządzeniem. Stuknij **Zainstaluj** i potwierdź kodem iPhone’a.
4. Otwórz **Ustawienia → Ogólne → VPN i zarządzanie urządzeniami → VPN**. Wybierz `VPN Gate 01` i włącz VPN. Aby zmienić serwer ręcznie, wyłącz VPN, wybierz inny wpis i połącz się ponownie. Litery pokazują kraj wyjścia podczas testu.

Aby się rozłączyć, wyłącz VPN. Aby usunąć wszystkie wpisy z tego profilu, przejdź do **Ustawienia → Ogólne → VPN i zarządzanie urządzeniami**, wybierz „Proxy Workbench · VPN Gate” i stuknij **Usuń profil**.

## Jeśli się nie udało

- **Brak profilu lub stara data.** Narzędzie sprawdzające korzysta z [listy VPN Gate](https://www.vpngate.net/api/iphone/) i pomija serwery oznaczone jako wyłącznie do celów naukowych. Dwukrotnie, w odstępie minuty, sprawdza adres wyjścia, kraj, odpowiedź strony i szybkość. Jeśli przejdzie mniej niż trzy serwery, dostępny pozostaje poprzedni profil. Serwer może później przestać działać. Aby zaktualizować listę w telefonie, pobierz i zainstaluj nowy profil.
- **Ręczna konfiguracja jednego połączenia.** Na stronie [VPN Gate](https://www.vpngate.net/en/) znajdź publiczny serwer oznaczony jako L2TP/IPsec i przeczytaj warunki operatora. Na liście VPN stuknij **Dodaj konfigurację VPN**, wybierz **L2TP** i wpisz adres serwera. [Publiczne konto, hasło i wspólny klucz](https://www.vpngate.net/en/howto_l2tp.aspx) to `vpn`. Zdecyduj, czy wysyłać cały ruch, i zapisz.
- **Brak połączenia.** Niektóre sieci blokują L2TP/IPsec lub IKEv2. Wypróbuj inny serwer, [proxy Wi-Fi](iphone-dns-proxy.pl.md) albo [aplikację na iPhone’a](iphone.pl.md). Protokoły `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` i `WireGuard` wymagają aplikacji. Sam szyfrowany DNS nie jest VPN-em.

## Co obsługuje iOS

[Apple wymienia](https://support.apple.com/guide/platform-support/sup7e57396ba/web) protokoły L2TP, IPsec i IKEv2. Dla wersji od iOS 17 do 27 [schemat profili Apple](https://github.com/apple/device-management/blob/release/mdm/profiles/com.apple.vpn.managed.yaml) pozwala umieścić wiele wpisów VPN (`com.apple.vpn.managed`) w jednym ręcznie instalowanym profilu. Test na Linuksie nie gwarantuje, że iPhone się połączy.

W przypadku L2TP przez IPsec [dokumentacja Apple](https://support.apple.com/guide/deployment/depae3d361d0/web) podaje hasło MS-CHAPv2 i wspólny klucz. Telefon negocjuje szyfrowanie z serwerem. Profil L2TP nie pozwala wybrać szyfru. Narzędzie sprawdzające używa AES-128 lub AES-256 z SHA-1. Apple nie potwierdza wprost działania funkcji **Łącz na żądanie** dla tej konfiguracji L2TP. Łącz się ręcznie.

Aby łączyć się automatycznie, użyj zgodnego profilu IKEv2 z zaufanego serwera. Przy ręcznej konfiguracji wybierz **IKEv2** w sekcji **Dodaj konfigurację VPN** i wpisz adres serwera, Remote ID oraz dane konta. Na nowszych systemach używaj AES i SHA-2. Od iOS 26 Apple usunęło DES, 3DES i SHA-1 z ustawień profilu IKEv2.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
