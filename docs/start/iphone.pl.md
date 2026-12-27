---
layout: guide
lang: pl
title: "Twój iPhone: jeden dopasowany sposób"
description: "Odpowiedz najwyżej na trzy krótkie pytania i otrzymaj jeden jasny sposób otwierania zablokowanych stron na iPhonie lub iPadzie, ze wszystkimi krokami."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# Twój iPhone: jeden dopasowany sposób

[English](iphone.md)

Nie mamy własnej aplikacji w App Store. Dodaj nasz profil do bezpłatnej aplikacji sing-box lub użyj wbudowanej funkcji VPN. Nie odpowiadamy za cudze serwery.

[sing-box · Profil z dodatkowymi opcjami](iphone-auto-switch.pl.md) · [Bez aplikacji i App Store](iphone-built-in-vpn.pl.md) · [Dodaj Proxy Workbench do ekranu początkowego](iphone-home-screen.pl.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>O darmowych serwerach:</strong> prowadzą je nieznajomi i widzą, jakie strony otwierasz. Nie otwieraj banku ani nie wpisuj haseł przez darmowe serwery.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="Pytanie {done} z {total}" data-done-label="Twój sposób jest gotowy" data-next-tpl="Wypróbuj: {way}" data-announce-tpl="Polecany sposób: {way}" data-reset-announce="Odpowiedzi wyczyszczone. Zacznij od pierwszego pytania." markdown="1">
<section class="iphone-picker plate" aria-label="Wybierz sposób dla swojego iPhone’a" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">Pytanie 1 z 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Zacznij od nowa</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Czy masz obok siebie komputer?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Tak</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Nie</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Czy masz własny klucz lub serwer?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Tak</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Nie</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">Nie wiem, co to jest</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Co chcesz otwierać?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Strony w przeglądarce</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Wszystkie aplikacje</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Naciśnij odpowiedź powyżej, aby zobaczyć kolejny krok.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Hiddify z naszą listą" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Najlepsze dopasowanie dla Ciebie</span></p>

## Hiddify z naszą listą jednym dotknięciem

To działa dla wszystkich aplikacji na iPhonie i iPadzie bez potrzeby używania komputera. Instalujesz jedną darmową aplikację z App Store i dodajesz naszą otwartą listę serwerów (sprawdzaną co 3 godziny).

1. Zainstaluj **Hiddify Proxy & VPN** z [App Store](https://apps.apple.com/app/id6596777532), deweloper Holistic Resilience. Aplikacja jest darmowa i wymaga systemu iOS lub iPadOS 15.5 albo nowszego.
2. Otwórz Hiddify. Przy pierwszym uruchomieniu wybierz w sekcji **Region** kraj, w którym teraz jesteś, albo **Other**, jeśli go tam nie ma, i naciśnij **Start**.
3. Na iPhonie naciśnij przycisk poniżej, aby jednym dotknięciem dodać całą naszą listę serwerów (albo otwórz [stronę serwerów](https://proxyworkbench.com/servers.pl.html) i naciśnij **Hiddify** w wierszu dowolnego kraju oprócz własnego). Zezwól na otwarcie Hiddify.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Dodaj naszą listę do Hiddify</a></p>

4. Hiddify zapyta **Add profile?** Naciśnij **OK** i poczekaj, aż lista się doda.
5. Naciśnij duży okrągły przycisk **Tap to connect**. Hiddify sam wybierze najszybszy serwer.
6. iPhone zapyta o konfigurację VPN: naciśnij **Zezwól**, a potem wpisz kod iPhone’a. Robisz to tylko raz.
7. Poczekaj na status **Connected** i otwórz potrzebną stronę lub aplikację.

Jeśli strona nadal się nie otwiera, Hiddify mógł wybrać serwer w Twoim własnym kraju: naciśnij kartę serwera pod dużym przyciskiem i wybierz serwer w innym kraju.

Jeśli link jednym dotknięciem nic nie robi, otwórz [stronę serwerów](https://proxyworkbench.com/servers.pl.html), naciśnij **Kopiuj link** (albo przytrzymaj i skopiuj link **lustro** obok niego), potem w Hiddify naciśnij **+** w prawym górnym rogu i **Clipboard**. Aby później pobrać świeżą listę, naciśnij przycisk z dwiema strzałkami na karcie profilu. Hiddify tworzą inne osoby i ten projekt nie ma nad nim kontroli.

<div class="caution" role="note"><p>Te darmowe serwery prowadzą nieznajomi i widzą, jakie strony otwierasz. Nie wpisuj przez nie haseł ani nie otwieraj banku.</p></div>

Więcej szczegółów: [Darmowy VPN na iPhone’a bez komputera](iphone-without-computer.pl.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Nie działa?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Wypróbuj następny sposób</button>
    <button type="button" class="station iphone-prev" hidden>Poprzedni sposób</button>
    <a class="iphone-alt-link" href="it-does-not-work.pl.html" hidden>Otwórz poradnik pomocy</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Najlepsze dopasowanie dla Ciebie</span></p>

## Karing (druga aplikacja, gdy Hiddify nie działa)

Użyj **Karing**, jeśli Hiddify nie ma w Twoim App Store, nie chce się połączyć albo chcesz skorzystać z automatyzacji Skróty opisanej poniżej. Karing jest darmowy (deweloper Supernova Nebula LLC, iOS lub iPadOS 15.0 albo nowszy).

1. Zainstaluj [Karing](https://apps.apple.com/app/id6472431552) z App Store.
2. Otwórz [stronę serwerów](https://proxyworkbench.com/servers.pl.html) na iPhonie i naciśnij **Kopiuj link** w wierszu wybranego kraju (unikaj własnego kraju). Jeśli GitHub się nie otwiera, przytrzymaj palec na linku **lustro** obok i skopiuj go.
3. Otwórz Karing i naciśnij **Zaakceptuj i kontynuuj** (Accept & Continue). Wybierz swój język i naciśnij **Dalej** (Next) w prawym górnym rogu. W sekcji **Kraj lub region** (Country Or Region) wybierz, gdzie teraz jesteś. Naciśnij **Dalej**, a na ostatnim ekranie **Gotowe** (Done), nie zmieniając nic więcej. Menu dodawania listy otworzy się samo.
4. Naciśnij **Importuj ze schowka** (Import From Clipboard) i zezwól na wklejanie, jeśli iPhone zapyta.
5. Na ekranie **Dodaj link do profilu** (Add Profile Link) adres jest już wpisany. Jeśli pole **Uwaga** (Remark) jest puste, wpisz tam dowolną nazwę. Naciśnij przycisk z ptaszkiem w prawym górnym rogu, poczekaj na komunikat **Dodano pomyślnie** (Added successfully) i naciśnij **Ok**.
6. Naciśnij strzałkę w lewym górnym rogu, aby wrócić do ekranu głównego, a potem okrągły przycisk z czerwoną tarczą na dole. Gdy iPhone zapyta o konfigurację VPN, naciśnij **Zezwól** i wpisz kod iPhone’a.
7. Gdy tarcza zmieni kolor na zielony, otwórz potrzebną stronę lub aplikację.

Aby wyłączyć VPN, naciśnij tę samą tarczę. Karing sam aktualizuje listę co 12 godzin. Aby odświeżyć ręcznie, otwórz **Moje profile** (My Profiles) i naciśnij chmurkę ze strzałką. Sprawdź nazwę dewelopera w App Store (Supernova Nebula LLC), aby nie zainstalować płatnej podróbki.

<div class="caution" role="note"><p>Te darmowe serwery prowadzą nieznajomi i widzą, jakie strony otwierasz. Nie wpisuj przez nie haseł ani nie otwieraj banku.</p></div>

Więcej szczegółów: [Darmowy VPN na iPhone’a bez komputera](iphone-without-computer.pl.md#jeśli-hiddify-nie-ma-w-twoim-app-store).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Nie działa?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Wypróbuj następny sposób</button>
    <button type="button" class="station iphone-prev" hidden>Poprzedni sposób</button>
    <a class="iphone-alt-link" href="it-does-not-work.pl.html" hidden>Otwórz poradnik pomocy</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="Twój własny klucz" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Najlepsze dopasowanie dla Ciebie</span></p>

## Twój własny klucz lub serwer

Jeśli masz już link do serwera (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) albo subskrypcję `https://`, dodaj je bezpośrednio na iPhonie. Działa to bez komputera i działa dalej po wyjściu z domu.

1. Skopiuj cały wiersz od pierwszej do ostatniej litery.
2. Zainstaluj **Hiddify Proxy & VPN** z [App Store](https://apps.apple.com/app/id6596777532) (deweloper Holistic Resilience). Jeśli nie ma go w Twoim App Store, zainstaluj [Karing](https://apps.apple.com/app/id6472431552) (deweloper Supernova Nebula LLC).
3. W Hiddify naciśnij **+** w prawym górnym rogu i **Clipboard** (zezwól na wklejanie, jeśli telefon zapyta). W Karing otwórz **Moje profile** (My Profiles) lub menu dodawania, naciśnij **Importuj ze schowka** (Import From Clipboard), wpisz nazwę w polu **Uwaga** (Remark), jeśli jest puste, i naciśnij ptaszek w prawym górnym rogu.
4. Naciśnij duży przycisk połączenia (w Karing okrągłą tarczę). Gdy iPhone zapyta o konfigurację VPN, naciśnij **Zezwól** i wpisz kod iPhone’a.
5. Otwórz potrzebną stronę lub aplikację.

**Masz płatne proxy z loginem i hasłem albo chcesz, aby komputer przygotował kod QR?** Otwórz Proxy Workbench na komputerze, wybierz **Internet**, naciśnij **Mam własne proxy**, wklej wiersz i naciśnij **Sprawdź i połącz**. Następnie naciśnij **Wszystkie sposoby i ustawienia**, **Połącz telefon, telewizor, konsolę lub router**, **iPhone i Apple TV** i **Przez mój serwer**. Zeskanuj kod aparatem iPhone’a i postępuj zgodnie ze stroną.

Zachowaj swój link dla siebie: każdy, kto go ma, może korzystać z Twojego serwera. Firma hostingowa lub sprzedawca proxy widzi, dokąd idzie ruch. Poradniki: [Połącz własny serwer](i-have-a-key.pl.md) · [Połącz przez własne proxy](own-proxy.pl.md) · [Skonfiguruj własny serwer](own-server.pl.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Nie działa?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Wypróbuj następny sposób</button>
    <button type="button" class="station iphone-prev" hidden>Poprzedni sposób</button>
    <a class="iphone-alt-link" href="it-does-not-work.pl.html" hidden>Otwórz poradnik pomocy</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="komputer w tej samej sieci Wi-Fi" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Najlepsze dopasowanie dla Ciebie</span></p>

## Przez komputer w tej samej sieci Wi-Fi (jeden kod QR)

Nie potrzebujesz żadnej aplikacji na iPhonie. Twój komputer pozostaje włączony i udostępnia połączenie VPN dla Safari oraz większości aplikacji przez domową sieć Wi-Fi. Nie masz jeszcze Proxy Workbench? [Pobierz go na komputer](https://proxyworkbench.com/download.pl.html).

1. Na komputerze otwórz Proxy Workbench, wybierz **Internet**, naciśnij **Połącz** i poczekaj na **Połączono**.
2. Naciśnij **Wszystkie sposoby i ustawienia**, potem **Połącz telefon, telewizor, konsolę lub router**, **iPhone i Apple TV** i **Bez aplikacji, przez to Wi-Fi**. Zobaczysz kod QR.
3. Skieruj aparat iPhone’a na kod i otwórz stronę. Na tej stronie naciśnij **Skopiuj adres**.
4. Na iPhonie otwórz **Ustawienia → Wi-Fi** i naciśnij „i” obok swojej sieci.
5. Na samym dole otwórz **Konfiguruj proxy**, wybierz **Automatycznie**, wklej adres w polu **URL** i naciśnij **Zapisz**.
6. Wróć na stronę w telefonie i naciśnij **Sprawdź**.

**Warto wiedzieć:** połączenia, gry, poczta i niektóre komunikatory omijają komputer (Telegram ma własny przycisk na tej samej stronie). Jednocześnie może połączyć się do 8 urządzeń. Jeśli komputer się wyłączy albo straci połączenie na około półtorej minuty, iPhone po cichu wróci do zwykłego internetu. **Gdy skończysz, ustaw Konfiguruj proxy z powrotem na Wyłączona**, aby strony nie zatrzymywały się, gdy komputer jest wyłączony.

<div class="caution" role="note"><p>Jeśli komputer korzysta z darmowych serwerów, prowadzą je nieznajomi i widzą, jakie strony otwierasz. Nie wpisuj przez nie haseł ani nie otwieraj banku.</p></div>

Więcej szczegółów: [Połącz iPhone’a: trzy sposoby](phone-iphone.pl.md#2-bez-aplikacji-przez-tę-sieć-wi-fi).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Nie działa?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Wypróbuj następny sposób</button>
    <button type="button" class="station iphone-prev" hidden>Poprzedni sposób</button>
    <a class="iphone-alt-link" href="it-does-not-work.pl.html" hidden>Otwórz poradnik pomocy</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="brama domowa" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Najlepsze dopasowanie dla Ciebie</span></p>

## Brama domowa (wszystkie aplikacje, bez aplikacji na iPhonie)

To sposób dla komputera z Linuksem, który działa cały czas w domu i jest podłączony do routera kablem Ethernet (NAS, Raspberry Pi albo mini-komputer z Dockerem; zobacz [wymagania](home-gateway.pl.md#czy-to-rozwiązanie-jest-dla-mnie)). Wi-Fi na komputerze z Linuksem nie działa, a Docker na Windows i Macu nie może nadać kontenerowi własnego adresu w sieci domowej. Na iPhonie nic się nie instaluje, a cały ruch IPv4 każdej aplikacji przechodzi przez bramę, gdy jesteś w domowym Wi-Fi (wyłącz IPv6 w routerze, aby ruch nie omijał bramy).

1. Pobierz [compose.gateway.yml](../../compose.gateway.yml) do folderu na swoim komputerze z Linuksem.
2. Utwórz obok plik `.env` z wartościami z `ip route` (wartości wpisz w pojedynczych cudzysłowach):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Masz własny klucz lub subskrypcję? Wpisz ją w `PW_VPN_KEY='...'` i usuń `PW_VPN_STRANGERS`.
3. Uruchom kontener: `docker compose -f compose.gateway.yml up -d`.
4. Poczekaj, aż `docker compose -f compose.gateway.yml ps` pokaże `healthy`.
5. Wyświetl dokładne liczby dla swojego iPhone’a:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Jeśli Twój router przydziela IPv6, najpierw wyłącz IPv6 w ustawieniach routera, inaczej część ruchu ominie VPN.

6. Na iPhonie otwórz **Ustawienia → Wi-Fi** i naciśnij „i” obok swojej sieci domowej. Otwórz **Konfiguruj IP**, wybierz **Ręcznie**, wpisz **Adres IP**, **Maska podsieci** i **Router** z powyższego wyniku, a potem naciśnij **Zapisz**. Następnie otwórz **Konfiguruj DNS**, wybierz **Ręcznie**, usuń stare wpisy DNS, dodaj adres **DNS** z wyniku i naciśnij **Zapisz**.

Gdy wychodzisz z domu albo chcesz wrócić do zwykłego internetu, przełącz **Konfiguruj IP** i **Konfiguruj DNS** z powrotem na **Automatycznie**. Jeśli żaden serwer VPN nie odpowiada, ruch IPv4 zatrzymuje się zamiast wychodzić bezpośrednio (przy wyłączonym IPv6 w routerze nic nie wychodzi bezpośrednio).

<div class="caution" role="note"><p>Z opcją <code>PW_VPN_STRANGERS='yes'</code> serwery prowadzą nieznajomi i widzą, jakie strony otwierasz (banki, usługi płatnicze, konta sprzedawców i serwisy państwowe z naszej listy łączą się bezpośrednio, jeśli nie włączysz ukrywania adresu). Nie wpisuj haseł ani nie otwieraj banku przez darmowe serwery.</p></div>

Więcej szczegółów: [VPN dla całego domu: konsola, telewizor, iPhone](home-gateway.pl.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Nie działa?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Wypróbuj następny sposób</button>
    <button type="button" class="station iphone-prev" hidden>Poprzedni sposób</button>
    <a class="iphone-alt-link" href="it-does-not-work.pl.html" hidden>Otwórz poradnik pomocy</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## Włączaj automatycznie

Możesz sprawić, by iPhone sam uruchamiał VPN przy otwieraniu wybranej aplikacji dzięki aplikacji Apple **Skróty** i **Karing**. Najpierw połącz się raz ręcznie w Karing, aby iOS zapisał konfigurację VPN.

1. Otwórz aplikację **Skróty** na iPhonie i przejdź do karty **Automatyzacja** na dole.
2. Naciśnij **+**, aby utworzyć nową automatyzację, a potem wybierz **Aplikacja**.
3. Wybierz potrzebną aplikację, zostaw zaznaczone **Po otwarciu**, wybierz **Uruchamiaj natychmiast** i naciśnij **Dalej**.
4. Naciśnij **Nowa pusta automatyzacja**, wyszukaj **Karing**, dodaj akcję przełącznika VPN i ustaw przełącznik **ON** na włączony.
5. Naciśnij **Gotowe**. Teraz otwarcie tej aplikacji poprosi Karing o połączenie. Aby wyłączać VPN przy zamykaniu aplikacji, utwórz drugą automatyzację z opcją **Po zamknięciu** i tym samym przełącznikiem ustawionym na wyłączony.

**Utrzymuj stałe połączenie (Łącz na żądanie):** Karing obsługuje również funkcję iOS **Łącz na żądanie** (Connect On Demand). Otwórz **Ustawienia → VPN**, naciśnij „i” obok **Karing** i włącz **Łącz na żądanie** (albo **Always keep connected** wewnątrz Karing).

**O Hiddify:** Hiddify nie udostępnia akcji dla Skrótów iOS do uruchamiania VPN przy otwieraniu aplikacji, ponieważ jego tunel w iOS uruchamia się z wnętrza aplikacji (ustawienia mają tylko **Always-on VPN** do ponownego łączenia po zerwaniu). Jeśli chcesz, aby VPN uruchamiał się przy otwieraniu konkretnej aplikacji, użyj **Karing**. Pamiętaj, że w niektórych wersjach iOS przełącznik Karing w Skrótach może nie aktualizować stanu: jeśli tak się stanie, włącz tarczę w samym Karing.

</section>

Więcej poradników dla iPhone’a: [wszystkie pięć darmowych aplikacji](iphone-apps.pl.md) · [starszy iPhone (iOS 12–14)](iphone-old.pl.md) · [automatyczny start przy Wi-Fi lub dla aplikacji](iphone-auto-vpn.pl.md) · [omiń VPN dla jednej aplikacji](iphone-exclude-app.pl.md) · [nie działa po aktualizacji iOS](iphone-after-update.pl.md) · [szyfrowany DNS i proxy Wi-Fi](iphone-dns-proxy.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
