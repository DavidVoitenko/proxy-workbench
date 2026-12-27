---
layout: guide
lang: de
title: "Ihr iPhone: ein Weg, der passt"
description: "Beantworten Sie höchstens drei kurze Fragen und erhalten Sie einen klaren Weg, um gesperrte Websites auf iPhone oder iPad mit allen Schritten zu öffnen."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# Ihr iPhone: ein Weg, der passt

[English](iphone.md)

Wir haben keine eigene App im App Store. Fügen Sie unser Profil in der kostenlosen App sing-box hinzu oder nutzen Sie das integrierte VPN. Für fremde Server übernehmen wir keine Verantwortung.

[sing-box · Profil mit zusätzlichen Optionen](iphone-auto-switch.de.md) · [Ohne Apps und App Store](iphone-built-in-vpn.de.md) · [Proxy Workbench zum Home-Bildschirm hinzufügen](iphone-home-screen.de.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>Zu kostenlosen Servern:</strong> Fremde betreiben sie und sehen, welche Seiten Sie öffnen. Öffnen Sie darüber keine Bank und geben Sie keine Passwörter ein.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="Frage {done} von {total}" data-done-label="Ihr Weg ist bereit" data-next-tpl="{way} ausprobieren" data-announce-tpl="Empfohlener Weg: {way}" data-reset-announce="Antworten gelöscht. Beginnen Sie bei der ersten Frage." markdown="1">
<section class="iphone-picker plate" aria-label="Einen Weg für Ihr iPhone wählen" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">Frage 1 von 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Neu starten</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Haben Sie einen Computer neben sich?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Ja</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Nein</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Haben Sie einen eigenen Schlüssel oder Server?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Ja</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Nein</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">Ich weiß nicht, was das ist</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Was möchten Sie öffnen?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Seiten im Browser</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Alle Apps</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Tippen Sie oben auf eine Antwort, um den nächsten Schritt zu sehen.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Hiddify mit unserer Liste" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Passt am besten zu Ihnen</span></p>

## Hiddify mit unserer Liste mit einem Tipp

Das funktioniert für alle Apps auf iPhone oder iPad, ganz ohne Computer. Sie installieren eine kostenlose App aus dem App Store und fügen unsere offene Serverliste hinzu (alle 3 Stunden geprüft).

1. Installieren Sie **Hiddify Proxy & VPN** aus dem [App Store](https://apps.apple.com/app/id6596777532), Entwickler Holistic Resilience. Sie ist kostenlos und braucht iOS oder iPadOS 15.5 oder neuer.
2. Öffnen Sie Hiddify. Wählen Sie beim ersten Start unter **Region** das Land, in dem Sie gerade sind, oder **Sonstige** (Other), falls es fehlt, und tippen Sie auf **Start**.
3. Tippen Sie auf dem iPhone auf die Schaltfläche unten, um unsere komplette Serverliste hinzuzufügen (oder öffnen Sie die [Serverseite](https://proxyworkbench.com/servers.de.html) und tippen Sie in der Zeile eines beliebigen Landes außer Ihrem eigenen auf **Hiddify**). Erlauben Sie, dass Hiddify geöffnet wird.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Unsere Liste zu Hiddify hinzufügen</a></p>

4. Hiddify fragt **Profil hinzufügen?** (Add profile?) Tippen Sie auf **OK** und warten Sie, bis die Liste hinzugefügt wurde.
5. Tippen Sie auf den großen runden Knopf **Zum Verbinden tippen** (Tap to connect). Hiddify wählt selbst den schnellsten Server.
6. Das iPhone fragt nach einer VPN-Konfiguration: Tippen Sie auf **Erlauben** und geben Sie Ihren iPhone-Code ein. Das tun Sie nur einmal.
7. Warten Sie auf **Verbunden** (Connected) und öffnen Sie die gewünschte Seite oder App.

Wenn sich eine Seite weiter nicht öffnet, hat Hiddify vielleicht einen Server in Ihrem eigenen Land gewählt: Tippen Sie auf die Serverkarte unter dem großen Knopf und wählen Sie ein anderes Land.

Tut der Link nichts, öffnen Sie die [Serverseite](https://proxyworkbench.com/servers.de.html), tippen Sie auf **Link kopieren** (oder halten Sie den Link **Spiegelserver** daneben gedrückt und kopieren ihn) und tippen Sie in Hiddify oben rechts auf **+** und **Zwischenablage** (Clipboard). Für eine frische Liste tippen Sie später auf den Knopf mit den zwei Pfeilen auf der Profilkarte. Hiddify stammt von anderen Anbietern; dieses Projekt hat keinen Einfluss darauf.

<div class="caution" role="note"><p>Fremde betreiben diese kostenlosen Server und sehen, welche Seiten Sie öffnen. Geben Sie darüber keine Passwörter ein und öffnen Sie keine Bank.</p></div>

Mehr dazu: [Kostenloses VPN auf dem iPhone ohne Computer](iphone-without-computer.de.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Klappt es nicht?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Nächsten Weg ausprobieren</button>
    <button type="button" class="station iphone-prev" hidden>Vorheriger Weg</button>
    <a class="iphone-alt-link" href="it-does-not-work.de.html" hidden>Hilfe öffnen</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Passt am besten zu Ihnen</span></p>

## Karing (die zweite App, falls Hiddify nicht klappt)

Nutzen Sie **Karing**, wenn Hiddify in Ihrem App Store fehlt, sich nicht verbindet oder wenn Sie die Kurzbefehle-Automation unten nutzen möchten. Karing ist kostenlos (Entwickler Supernova Nebula LLC, iOS oder iPadOS 15.0 oder neuer).

1. Installieren Sie [Karing](https://apps.apple.com/app/id6472431552) aus dem App Store.
2. Öffnen Sie auf dem iPhone die [Serverseite](https://proxyworkbench.com/servers.de.html) und tippen Sie in der Zeile des gewünschten Landes auf **Link kopieren** (meiden Sie Ihr eigenes Land). Öffnet sich GitHub nicht, halten Sie den Link **Spiegelserver** daneben gedrückt und kopieren ihn stattdessen.
3. Öffnen Sie Karing und tippen Sie auf **Akzeptieren & Weiter** (Accept & Continue). Wählen Sie Ihre Sprache und tippen Sie oben rechts auf **Weiter** (Next). Wählen Sie unter **Land oder Region** (Country Or Region), wo Sie sich gerade befinden. Tippen Sie auf **Weiter** und auf dem letzten Bildschirm auf **Fertig** (Done), ohne sonst etwas zu ändern. Das Menü zum Hinzufügen öffnet sich selbst.
4. Tippen Sie auf **Aus Zwischenablage importieren** (Import From Clipboard) und erlauben Sie das Einfügen, falls das iPhone fragt.
5. Auf dem Bildschirm **Profil-Link hinzufügen** (Add Profile Link) ist die Adresse schon eingetragen. Ist **Anmerkung** (Remark) leer, tippen Sie dort einen beliebigen Namen ein. Tippen Sie oben rechts auf das Häkchen, warten Sie auf **Erfolgreich hinzugefügt** (Added successfully) und tippen Sie auf **Ok**.
6. Tippen Sie oben links auf den Pfeil zum Hauptbildschirm und dann unten auf den runden Knopf mit dem roten Schild. Fragt das iPhone nach einer VPN-Konfiguration, tippen Sie auf **Erlauben** und geben Ihren Code ein.
7. Sobald der Schild grün wird, öffnen Sie die gewünschte Seite oder App.

Zum Ausschalten tippen Sie auf denselben Schild. Karing aktualisiert die Liste alle 12 Stunden selbst. Manuell geht es unter **Meine Profile** (My Profiles) über die Wolke mit Pfeil. Prüfen Sie im App Store den Entwicklernamen (Supernova Nebula LLC), damit Sie keine kostenpflichtige Nachahmung laden.

<div class="caution" role="note"><p>Fremde betreiben diese kostenlosen Server und sehen, welche Seiten Sie öffnen. Geben Sie darüber keine Passwörter ein und öffnen Sie keine Bank.</p></div>

Mehr dazu: [Kostenloses VPN auf dem iPhone ohne Computer](iphone-without-computer.de.md#wenn-hiddify-nicht-in-ihrem-app-store-ist).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Klappt es nicht?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Nächsten Weg ausprobieren</button>
    <button type="button" class="station iphone-prev" hidden>Vorheriger Weg</button>
    <a class="iphone-alt-link" href="it-does-not-work.de.html" hidden>Hilfe öffnen</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="Ihr eigener Schlüssel" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Passt am besten zu Ihnen</span></p>

## Ihr eigener Schlüssel oder Server

Wenn Sie schon einen Server-Link (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) oder ein `https://`-Abonnement haben, fügen Sie es direkt auf dem iPhone hinzu. Das geht ohne Computer und klappt auch unterwegs.

1. Kopieren Sie die ganze Zeile, vom ersten bis zum letzten Zeichen.
2. Installieren Sie **Hiddify Proxy & VPN** aus dem [App Store](https://apps.apple.com/app/id6596777532) (Entwickler Holistic Resilience). Fehlt es in Ihrem App Store, installieren Sie [Karing](https://apps.apple.com/app/id6472431552) (Entwickler Supernova Nebula LLC).
3. Tippen Sie in Hiddify oben rechts auf **+** und **Zwischenablage** (Clipboard) und erlauben Sie bei Bedarf das Einfügen. Öffnen Sie in Karing **Meine Profile** (My Profiles) oder das Hinzufügen-Menü, tippen Sie auf **Aus Zwischenablage importieren** (Import From Clipboard), geben Sie bei leerer **Anmerkung** (Remark) einen Namen ein und tippen Sie oben rechts auf das Häkchen.
4. Tippen Sie auf den großen Verbinden-Knopf (in Karing der runde Schild). Fragt das iPhone nach einer VPN-Konfiguration, tippen Sie auf **Erlauben** und geben Ihren Code ein.
5. Öffnen Sie die gewünschte Seite oder App.

**Haben Sie einen bezahlten Proxy mit Login und Passwort, oder soll der Computer den QR-Code erstellen?** Öffnen Sie Proxy Workbench am Computer, wählen Sie **Internet**, drücken Sie **Ich habe einen eigenen Proxy**, fügen Sie die Zeile ein und drücken Sie **Prüfen und verbinden**. Drücken Sie dann **Alle Wege und Einstellungen**, **Telefon, Fernseher, Konsole oder Router verbinden**, **iPhone und Apple TV** und **Über meinen Server**. Scannen Sie den Code mit der iPhone-Kamera und folgen Sie der Seite.

Halten Sie Ihren Link privat: Jeder mit diesem Link kann Ihren Server nutzen. Der Hosting-Anbieter oder Proxy-Verkäufer sieht, wohin der Verkehr geht. Anleitungen: [Eigenen Server verbinden](i-have-a-key.de.md) · [Über meinen eigenen Proxy verbinden](own-proxy.de.md) · [Einen eigenen Server einrichten](own-server.de.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Klappt es nicht?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Nächsten Weg ausprobieren</button>
    <button type="button" class="station iphone-prev" hidden>Vorheriger Weg</button>
    <a class="iphone-alt-link" href="it-does-not-work.de.html" hidden>Hilfe öffnen</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="Computer im selben WLAN" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Passt am besten zu Ihnen</span></p>

## Über den Computer im selben WLAN (ein QR-Code)

Sie brauchen keine App auf dem iPhone. Ihr Computer bleibt an und teilt seine VPN-Verbindung über Ihr Heim-WLAN mit Safari und den meisten Apps. Noch kein Proxy Workbench? [Für Ihren Computer herunterladen](https://proxyworkbench.com/download.de.html).

1. Öffnen Sie Proxy Workbench am Computer, wählen Sie **Internet**, drücken Sie **Verbinden** und warten Sie auf **Sie sind verbunden**.
2. Drücken Sie **Alle Wege und Einstellungen**, dann **Telefon, Fernseher, Konsole oder Router verbinden**, **iPhone und Apple TV** und **Ohne App, über dieses WLAN**. Ein QR-Code erscheint.
3. Richten Sie die iPhone-Kamera auf den Code und öffnen Sie die Seite. Tippen Sie dort auf **Adresse kopieren**.
4. Öffnen Sie auf dem iPhone **Einstellungen → WLAN** und tippen Sie auf das „i“ neben Ihrem Netzwerk.
5. Öffnen Sie ganz unten **Proxy konfigurieren**, wählen Sie **Automatisch**, fügen Sie die Adresse bei **URL** ein und tippen Sie auf **Sichern**.
6. Kehren Sie zur Seite auf dem Handy zurück und tippen Sie auf **Prüfen**.

**Gut zu wissen:** Anrufe, Spiele, E-Mails und manche Messenger gehen am Computer vorbei (Telegram hat einen eigenen Knopf auf derselben Seite). Bis zu 8 Geräte können sich gleichzeitig verbinden. Geht der Computer aus oder verliert er für rund anderthalb Minuten die Verbindung, wechselt das iPhone still zurück auf direktes Internet. **Stellen Sie Proxy konfigurieren danach wieder auf Aus**, damit Seiten bei ausgeschaltetem Computer nicht hängen.

<div class="caution" role="note"><p>Nutzt der Computer kostenlose Server, betreiben Fremde sie und sehen, welche Seiten Sie öffnen. Geben Sie darüber keine Passwörter ein und öffnen Sie keine Bank.</p></div>

Mehr dazu: [Ein iPhone verbinden: drei Möglichkeiten](phone-iphone.de.md#2-ohne-apps-über-dieses-wlan).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Klappt es nicht?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Nächsten Weg ausprobieren</button>
    <button type="button" class="station iphone-prev" hidden>Vorheriger Weg</button>
    <a class="iphone-alt-link" href="it-does-not-work.de.html" hidden>Hilfe öffnen</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="das Heim-Gateway" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Passt am besten zu Ihnen</span></p>

## Das Heim-Gateway (alle Apps, keine App auf dem iPhone)

Dies ist für einen Linux-Computer, der daheim dauerhaft läuft und per Ethernet-Kabel am Router hängt (ein NAS, ein Raspberry Pi oder ein Mini-PC mit Docker; siehe [Anforderungen](home-gateway.de.md#passt-das-für-mich)). WLAN am Linux-Computer funktioniert nicht, und Docker unter Windows und Mac kann einem Container keine eigene Adresse im Heimnetz geben. Auf dem iPhone wird nichts installiert, und der gesamte IPv4-Verkehr aller Apps läuft im Heim-WLAN über das Gateway (schalten Sie IPv6 im Router aus, damit kein Verkehr daran vorbeiläuft).

1. Laden Sie [compose.gateway.yml](../../compose.gateway.yml) in einen Ordner auf Ihrem Linux-Rechner herunter.
2. Erstellen Sie daneben eine `.env`-Datei mit den Werten aus `ip route` (Werte in einfachen Anführungszeichen):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Haben Sie einen eigenen Schlüssel oder ein Abonnement? Tragen Sie es bei `PW_VPN_KEY='...'` ein und entfernen Sie `PW_VPN_STRANGERS`.
3. Starten Sie den Container: `docker compose -f compose.gateway.yml up -d`.
4. Warten Sie, bis `docker compose -f compose.gateway.yml ps` den Status `healthy` zeigt.
5. Lassen Sie die genauen Zahlen für Ihr iPhone ausgeben:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Wenn Ihr Router IPv6 vergibt, schalten Sie IPv6 zuerst in den Router-Einstellungen aus; sonst geht ein Teil des Verkehrs am VPN vorbei.

6. Öffnen Sie auf dem iPhone **Einstellungen → WLAN** und tippen Sie auf das „i“ neben Ihrem Heimnetz. Öffnen Sie **IP konfigurieren**, wählen Sie **Manuell**, tragen Sie **IP-Adresse**, **Teilnetzmaske** und **Router** aus der Ausgabe oben ein und tippen Sie auf **Sichern**. Öffnen Sie dann **DNS konfigurieren**, wählen Sie **Manuell**, entfernen Sie die alten DNS-Einträge, fügen Sie die **DNS**-Adresse aus der Ausgabe hinzu und tippen Sie auf **Sichern**.

Wenn Sie das Haus verlassen oder normales Internet zurückwollen, stellen Sie **IP konfigurieren** und **DNS konfigurieren** wieder auf **Automatisch**. Antwortet kein VPN-Server, stoppt der IPv4-Verkehr, statt direkt abzufließen (mit ausgeschaltetem IPv6 im Router geht nichts direkt hinaus).

<div class="caution" role="note"><p>Mit <code>PW_VPN_STRANGERS='yes'</code> betreiben Fremde die Server und sehen, welche Seiten Sie öffnen (Banken, Zahlungsdienste, Verkäuferkonten und staatliche Dienste aus unserer Liste gehen direkt, sofern das Verbergen der Adresse aus ist). Geben Sie über kostenlose Server keine Passwörter ein und öffnen Sie keine Bank.</p></div>

Mehr dazu: [VPN für das ganze Zuhause: Konsole, Fernseher, iPhone](home-gateway.de.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Klappt es nicht?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Nächsten Weg ausprobieren</button>
    <button type="button" class="station iphone-prev" hidden>Vorheriger Weg</button>
    <a class="iphone-alt-link" href="it-does-not-work.de.html" hidden>Hilfe öffnen</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## Automatisch einschalten

Sie können Ihr iPhone das VPN beim Öffnen einer gewählten App über Apples App **Kurzbefehle** und **Karing** starten lassen. Verbinden Sie sich vorher mindestens einmal manuell in Karing, damit iOS die VPN-Konfiguration speichert.

1. Öffnen Sie die App **Kurzbefehle** auf dem iPhone und wechseln Sie unten zum Tab **Automation**.
2. Tippen Sie auf **+**, um eine neue Automation anzulegen, und wählen Sie **App**.
3. Wählen Sie die gewünschte App, lassen Sie **Wird geöffnet** aktiviert, wählen Sie **Sofort ausführen** und tippen Sie auf **Weiter**.
4. Tippen Sie auf **Neue leere Automation**, suchen Sie nach **Karing**, fügen Sie dessen VPN-Schaltaktion hinzu und stellen Sie den **ON**-Schalter auf ein.
5. Tippen Sie auf **Fertig**. Beim Öffnen dieser App bittet das iPhone Karing nun, sich zu verbinden. Zum Ausschalten beim Verlassen erstellen Sie eine zweite Automation mit **Wird geschlossen** und demselben Schalter auf aus.

**Dauerhaft verbunden bleiben (Bei Bedarf verbinden):** Karing unterstützt auch **Bei Bedarf verbinden** (Connect On Demand) in iOS. Öffnen Sie **Einstellungen → VPN**, tippen Sie auf das „i“ neben **Karing** und schalten Sie **Bei Bedarf verbinden** ein (oder **Always keep connected** in Karing).

**Zu Hiddify:** Hiddify bietet keine iOS-Kurzbefehle-Aktion, um das VPN beim Öffnen einer App zu starten, weil sein iOS-Tunnel aus der App heraus gestartet wird (die Einstellungen enthalten nur **Always-on VPN** zum Wiederverbinden nach einem Abbruch). Wenn das VPN beim Öffnen einer bestimmten App starten soll, nutzen Sie **Karing**. Auf manchen iOS-Versionen aktualisiert der Kurzbefehle-Schalter von Karing den Status möglicherweise nicht: Schalten Sie in diesem Fall den Schild in Karing ein.

</section>

Weitere iPhone-Anleitungen: [alle fünf kostenlosen Apps](iphone-apps.de.md) · [älteres iPhone (iOS 12–14)](iphone-old.de.md) · [Autostart im WLAN oder pro App](iphone-auto-vpn.de.md) · [VPN für eine App umgehen](iphone-exclude-app.de.md) · [kaputt nach einem iOS-Update](iphone-after-update.de.md) · [verschlüsseltes DNS und WLAN-Proxy](iphone-dns-proxy.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
