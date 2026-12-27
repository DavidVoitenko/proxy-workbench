---
layout: guide
lang: pl
title: "Notatka dla dziennikarzy"
description: "Co chroni VPN, czego nie ukrywa i kiedy zamiast niego użyć przeglądarki Tor Browser."
entrance: open
order: 4.3
---

# Notatka dla dziennikarzy

[English](for-journalists.md)

Pracujesz z wrażliwymi źródłami lub zablokowanymi stronami i chcesz wiedzieć, przed czym chroni VPN, co nadal widać i kiedy potrzebujesz Tora.

1. Poznaj ograniczenia każdego VPN. VPN przenosi zaufanie z dostawcy internetu na właściciela serwera. Nigdy nie używaj darmowych serwerów obcych osób do pracy ze źródłami, szkicami, kontami czy hasłami ([Czy to bezpieczne?](is-it-safe.pl.md)). Dostawca nadal może wykryć VPN, a strona, do której się logujesz, wciąż zna Twoje konto.
2. Do codziennej pracy używaj własnego serwera lub dwóch przeskoków. Wybieraj [własny serwer](own-server.pl.md). Gdy żaden pojedynczy serwer nie powinien widzieć jednocześnie Twojego adresu i odwiedzanych stron, wybierz ochronę **Podwójna** lub **Szczelna** (**Internet → Wszystkie sposoby i ustawienia → Ochrona: zwykła, szczelna lub podwójna** na komputerze; **Więcej → Ochrona** na Androidzie; zobacz [Podwójna ochrona](../vpn/double-protection.md)) i włącz **Cały komputer** z wyłącznikiem awaryjnym ([Wybierz, co idzie przez VPN](whole-computer.pl.md)).
3. Do ochrony tożsamości lub źródła używaj Tor Browser. Zwykła przeglądarka ujawnia pliki cookie i cyfrowy odcisk nawet przez VPN lub trasę **Przez Tor**. Pobierz oficjalny [Tor Browser](https://www.torproject.org/download/) i przeczytaj [podręcznik Tor Browser](https://tb-manual.torproject.org/). Proxy Workbench może także używać trasy **Przez Tor** z mostami, gdy szybsze sposoby zawiodą ([Tor i WARP](../vpn/tor-and-warp.md)), choć sieć nadal może zauważyć Tora.
4. Zmniejsz widoczność na telefonie, jeśli ikona VPN stwarza zagrożenie. Na Androidzie otwórz **Więcej → Aplikacja, która się nie wyróżnia**, aby ustawić neutralną ikonę i nazwę (Kalkulator, Notatki, Pogoda lub Zegar), blokadę aplikacji albo **Usuń wszystko**. W ustawieniach systemowych Android nadal pokazuje prawdziwą nazwę, a podczas połączenia na pasku stanu widać ikonę VPN.
5. Przekazuj aplikację offline, gdy pobieranie jest zablokowane. Skorzystaj z instrukcji dla lokalnego Wi-Fi lub zaszyfrowanego pliku `.pwopen` na pendrivie ([Przekaż aplikację dalej bez internetu](without-internet.pl.md)).

## Jeśli coś poszło nie tak

Przestań wysyłać wrażliwe dane. Nie publikuj poufnych szczegółów na GitHubie, bo wpisy i gwiazdki są widoczne przy nazwie Twojego konta. Jeśli wpisałeś dane logowania na serwerze obcej osoby lub zobaczyłeś [ostrzeżenie o certyfikacie](certificate-error.pl.md), wykonaj kroki naprawcze z instrukcji [Czy to bezpieczne?](is-it-safe.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
