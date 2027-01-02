---
layout: guide
lang: de
title: "Gesperrte Websites auf einem Android-Handy öffnen"
description: "Installieren Sie eine App und drücken Sie einen Knopf. Sie brauchen weder Computer noch Konto."
entrance: open
order: 2
---

# Gesperrte Websites auf einem Android-Handy öffnen

[English](phone-android.md)

Für das Handy gibt es eine eigene kostenlose App: Workbench VPN. Sie brauchen weder Computer noch Konto. Die App ist für Handys und [Tablets](tablet.de.md) mit Android 8 oder neuer gedacht.

**Der Knopf, den Sie brauchen: Verbinden**

## So geht es

1. Öffnen Sie auf dem Handy die [Downloadseite](https://proxyworkbench.com/download.de.html#android) und tippen Sie auf die Android-Datei `.apk`. Laden Sie sie nur dort herunter, niemals aus einem Chat. Die Hauptdatei (`ARM64`) passt auf fast jedes Handy. Lässt sie sich nicht installieren? Sehen Sie sich an, [was zu tun ist](#does-not-install).
2. Öffnen Sie die Datei. Android fragt, ob Ihr Browser Apps installieren darf. Erlauben Sie es und tippen Sie auf **Installieren**.
3. Öffnen Sie **Workbench VPN** und tippen Sie auf **Los geht’s**, dann auf **Verbinden**. Die App informiert Sie über die Server anderer. Tippen Sie auf **Verstanden, verbinden**. Wenn Ihre Websites nicht über diese Server laufen sollen, tippen Sie stattdessen auf **Ohne Server anderer**.
4. Android warnt, dass die App Ihren Datenverkehr überwachen kann. Diese Warnung erscheint bei jeder VPN-App, weil der gesamte Datenverkehr durch sie läuft. Der Betreiber eines kostenlosen Servers kann sehen, welche Websites Sie öffnen. Wenn das für Sie in Ordnung ist, stimmen Sie zu.
5. Sobald **Verbunden** angezeigt wird, öffnen Sie die Website, die vorher nicht erreichbar war.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN auf einem Handy: Verbunden, Land und Geschwindigkeit" width="260">

**Gut zu wissen.** Kostenlose Server gehören anderen Menschen. Ihre Betreiber können sehen, welche Websites Sie öffnen. Für Websites und Videos sind sie in Ordnung. Passwörter eingeben oder Bankgeschäfte erledigen sollten Sie darüber nicht. Wenn die App einen Weg ohne Server nutzt, sieht Ihr Internetanbieter weiterhin, welche Websites Sie öffnen.

## Was die App noch kann

<p><img src="../assets/screenshots/open/android-countries.webp" alt="Die Seite Länder: Schnellster Server und die Liste; Balken zeigen, wie schnell jedes Land antwortet" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="Die Seite Eigener Server oder Proxy mit dem Knopf Prüfen und verbinden" width="260"></p>

- **Ein anderes Land.** Tippen Sie unten auf **Länder** und wählen Sie eines aus. Anfangs ist **Schnellster Server** ausgewählt. [Mehr dazu](choose-country.de.md)
- **Wofür.** Tippen Sie auf der Startseite unter dem Land auf **Wofür: alles** und wählen Sie **Alles**, **Videos** (zuerst schnellere Server), **Anrufe** (stabile Gespräche), **Spiele** (kürzeste Reaktionszeit) oder **KI** (die Dienste aus **Für KI-Dienste**). Die App vergleicht mehrere Server. Bei mobilen Daten wartet der Geschwindigkeitstest für Videos, der höchstens 1 MB pro Server lädt, bis Sie darauf tippen. Ihre Auswahl bleibt erhalten, wenn die App den Server wechselt. Wenn nichts passt, verbindet sie sich wie gewohnt und teilt Ihnen das mit.
- **Ist dieser Server gut?** Tippen Sie auf **Mehr → Geschwindigkeit und Adresse**, dann auf **Prüfen**. [Was die Begriffe bedeuten](check-connection.de.md)
- **Was sich über diesen Server öffnen lässt.** Tippen Sie auf **Mehr**, dann auf **Was sich öffnen lässt**. Die App prüft YouTube, Telegram, Instagram, KI-Dienste und weitere. Tippen Sie auf einen Dienst, der nicht geöffnet wurde. Die App sucht dann einen Server, über den er sich öffnen lässt.
- **Schutz.** Tippen Sie auf **Mehr**, dann auf **Schutz**. Wählen Sie **Standard** (ein Server), **Abgeschirmt** (ein Server mit Cloudflare WARP dahinter, damit der Serverbetreiber Ihre Websites nicht sieht und Cloudflare Ihre Adresse nicht sieht) oder **Double** (zwei Server in zwei Ländern). [Mehr dazu](../vpn/double-protection.md)
- **Netze, in denen nur erlaubte Seiten geöffnet werden.** Tippen Sie auf **Mehr**, dann auf **Eingeschränkte Netze**. Dort sehen Sie, ob Sie sich in einem solchen Netz befinden und ob die Serverreserve bereit ist. [Mehr dazu](allowed-sites-only.de.md)
- **Das VPN an einen Fernseher oder eine Konsole weitergeben.** Wenn Sie über einen Server verbunden sind, tippen Sie auf der Startseite auf **VPN mit dem Fernseher teilen** (oder auf **Mehr**, dann auf **VPN teilen**), um das VPN des Handys über WLAN oder den Hotspot an eine PlayStation, Switch, einen Laptop, ein Tablet oder einen Fernseher mit Proxy-Menü weiterzugeben. [Warum ein normaler Hotspot das VPN umgeht](android-hotspot-vpn.de.md) · [Mehr dazu](tv-console-router.de.md)
- **Die Bank vom VPN ausnehmen.** Tippen Sie auf **Mehr**, dann auf **Apps über VPN** und schalten Sie die Bank in der Liste aus. Dort stehen alle Apps des Handys, und die Suche findet sie nach Namen.
- **Android Auto, Nachrichten, WLAN-Anrufe und Zahlungen.** Mit eingeschaltetem VPN funktionieren sie oft nicht richtig. Nach dem Verbinden fragt die Startseite einmal, ob sie am VPN vorbeigelassen werden sollen: Tippen Sie auf **Am VPN vorbeilassen**. Bei **Nur gesperrte** gehen sie von selbst daran vorbei. [Was genau und wann](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **Spiele und Anrufe.** Tippen Sie auf **Mehr**, dann auf **Spiele und Anrufe**. Dort sehen Sie die Antwortzeit des Servers und verlorene Pakete für Anrufe und Spiele, können nach einem Server mit kürzerer Verzögerung und weniger Verlusten suchen und nur einem ausgewählten Spiel die VPN-Nutzung erlauben. Ein VPN senkt den Ping selten. Es hilft, wenn ein Spiel oder dessen Server gesperrt sind.
- **Ihr eigener Proxy.** Tippen Sie auf **Mehr**, dann auf **Eigener Server oder Proxy**. Fügen Sie die Zeile des Anbieters ein und tippen Sie auf **Prüfen und verbinden**. [Mehr dazu](own-proxy.de.md)
- **ChatGPT und andere KI-Dienste.** Tippen Sie auf **Mehr**, dann auf **Für KI-Dienste**. Wählen Sie die gewünschten Dienste aus. Die App sucht einen Server, über den Sie sie erreichen können. [Mehr dazu](ai-services.de.md)
- **Automatisch einschalten.** Tippen Sie auf **Mehr**, dann auf **Automatisch einschalten**. Die Seite zeigt drei Schritte in den Android-Einstellungen.
- **In einem fremden Wi-Fi einschalten.** Unter **Mehr → Automatisch einschalten → In fremdem WLAN einschalten** (standardmäßig ausgeschaltet) verbindet sich das VPN in jedem Wi-Fi automatisch, das nicht als **Das ist mein Zuhause** markiert ist. Es verwendet Ihr zuletzt gewähltes Land, Ihren Schutz und Ihre Websites. Für Mobilfunknetze gibt es einen eigenen Schalter. Netze werden ohne Standortberechtigung und Wi-Fi-Namen erkannt. Markieren Sie **Das ist mein Zuhause** daher erneut, wenn Sie den Router wechseln. Ein manuell ausgeschaltetes VPN bleibt aus, bis sich das Netz ändert. Bei einem Wi-Fi mit Anmeldeseite wartet es, bis Sie sich angemeldet haben. Wenn die App geschlossen ist, ist das durchgehend aktive VPN von Android zuverlässiger. Ohne Akkuoptimierung kann die App auch im Hintergrund starten. Blockiert Android das, erscheint eine Benachrichtigung mit einer Schaltfläche **Verbinden**.
- **Pausieren und automatisch ausschalten.** Tippen Sie bei bestehender Verbindung auf **Pause**, um das VPN für 5 Minuten, 15 Minuten oder 1 Stunde auszuschalten und danach automatisch wieder einzuschalten. Oder wählen Sie **In einer Stunde ausschalten**.
- **Schaltflächen in der Benachrichtigung.** Bei bestehender Verbindung enthält die Benachrichtigung **Trennen**, **Anderer Server** und **Pause** (15 Minuten). Auf einem gesperrten Handy sind für **Trennen** und **Pause** Ihre PIN oder Ihr Fingerabdruck erforderlich (Android 12 und neuer).
- **Widget auf dem Startbildschirm.** Fügen Sie die 2×1-Schaltfläche über **Mehr → Automatisch einschalten → Schaltfläche auf dem Startbildschirm ablegen** hinzu. Damit sehen Sie den Status und können das VPN ein- oder ausschalten.
- **Zuletzt verwendete Länder.** Tippen Sie auf der Startseite auf eine der drei zuletzt verwendeten Länderflaggen, um sich damit zu verbinden. Halten Sie sie gedrückt, um sie zu entfernen.
- **Die App an jemanden in Ihrer Nähe weitergeben.** Tippen Sie auf **Mehr**, dann auf **App teilen**. Das andere Handy braucht dafür Internet. Ohne Internet tippen Sie auf derselben Seite auf **GitHub nicht erreichbar?**, dann auf **Über WLAN teilen** oder **Als Datei senden**.
- **Auf ein anderes Handy übertragen.** Tippen Sie auf **Mehr**, dann auf **Auf ein anderes Handy übertragen** (oder auf **Diese App ist schon installiert** auf der ersten Seite einer neuen Installation). Siehe unten.
- **Immer Ihre Adresse verbergen.** Tippen Sie auf **Mehr → Für Fortgeschrittene → Seiten über VPN** und schalten Sie **Meine Adresse immer verbergen** ein. Websites öffnen sich dann nur über einen Server. Schließt Android die App selbst, sehen Websites Ihre Adresse wieder. Dagegen hilft **Verbindungen ohne VPN blockieren** in den VPN-Einstellungen von Android.
- **Ist alles in Ordnung?** Tippen Sie auf **Mehr → Hilfe → Ist alles in Ordnung?**, um Handy, Netz und App mit einem Tippen zu prüfen und einen Bericht ohne persönliche Daten zu kopieren. [Mehr dazu](it-does-not-work.de.md#ist-alles-in-ordnung)
- **Neue Versionen bekommen.** Die App aktualisiert sich selbst. Manchmal bittet Android Sie um Bestätigung. Alles dazu finden Sie unter **Mehr → Für Fortgeschrittene → Aktualisierung** (und **Mehr → Aktualisierung**, wenn eine Aktualisierung bereitsteht).
- **Kostenlose Proxys für eine andere App.** Tippen Sie auf **Mehr**, dann auf **Kostenlose Proxys**. [Mehr dazu](find-free-proxies.de.md#auf-einem-android-handy)
- **Eine unauffällige App.** Unter **Mehr → Eine unauffällige App** können Sie ein neutrales Symbol und einen neutralen Namen für den Startbildschirm wählen (Rechner, Notizen, Wetter oder Uhr), eine Sperre mit PIN, Muster, Fingerabdruck oder Gesichtserkennung Ihres Handys einschalten oder auf **Alles löschen** tippen, um gespeicherte Daten zu löschen und die App zu schließen. In den Android-Einstellungen bleibt der echte Name sichtbar, während einer Verbindung das VPN-Symbol in der Statusleiste und außerdem der Systemhinweis, den Android verlangt.
- **Ihre Sprache.** Die App spricht 24 Sprachen und richtet sich nach der Sprache des Handys. Unter **Mehr → Sprache und Design** ändern Sie Sprache und Design nur für diese App.

**Nach der Installation.** Entziehen Sie die Berechtigung aus Schritt 2 wieder: Suchen Sie in den Einstellungen des Handys nach „Unbekannte Apps“, wählen Sie Ihren Browser aus und schalten Sie sie aus.

**Was die App darf.** Kamera: nur zum Scannen eines Codes, Android fragt vorher. Telefonsperre: nur, wenn Sie die App-Sperre einschalten. Apps installieren: nur eigene Aktualisierungen. Die App fragt nicht nach Kontakten, Standort, Dateien oder Nachrichten.

Öffnen Sie **Mehr → Telefon → Handy-Einstellungen**. Jede Option lässt sich hier ausschalten.

- **Einfache Ansicht** zeigt nur eine große Schaltfläche. Tippen Sie auf **Alle Funktionen**, um zurückzukehren.
- **Server für jedes Netz merken** testet zuerst den zuletzt funktionierenden Server. Beim Ausschalten werden die gespeicherten Zuordnungen gelöscht.
- Prüfen Sie unter **Unterwegs** zuerst die Liste, bevor Sie **Karten und Musik am VPN vorbei** erlauben. Diese Apps sehen Ihre IP-Adresse. Lassen Sie den Schalter aus, um Ihre üblichen Regeln zu behalten. Stärkerer Schutz hat Vorrang.
- **Mobile Daten sparen** verschiebt automatische Updates auf Wi-Fi. Tippen Sie auf **Serverlisten jetzt aktualisieren**, um sofort zu prüfen.
- Für Tasker erlauben Sie zuerst den VPN-Zugriff in Android, schalten dann **Tasker darf das VPN steuern** ein und kopieren den Code, bevor Sie den Bildschirm verlassen. Zum Widerrufen des Zugriffs schalten Sie die Option wieder aus.

## Auf ein anderes Handy übertragen

Mit einem Schritt übertragen Sie Ihre eigenen Server samt Namen, das gewählte Land und die Schutzstufe, favorisierte und ausgeblendete Server, App- und Seitenregeln, den automatischen Serverwechsel, Sprache und Design. Öffentliche Listen, Prüfergebnisse, Protokolle und Geräteregistrierungen (einschließlich Cloudflare) bleiben auf dem alten Handy.

1. Öffnen Sie auf dem alten Handy **Mehr → Auf ein anderes Handy übertragen** (auch unter **Mehr → Hilfe**), tippen Sie auf **Von diesem Handy senden** und wählen Sie **Code auf dem Bildschirm**, **Datei** oder **Über WLAN ohne Internet**. Die App erzeugt eine einmalige Passphrase und zeigt sie nur einmal an.
2. Tippen Sie auf dem neuen Handy auf der ersten Seite auf **Diese App ist schon installiert** (oder öffnen Sie **Mehr → Auf ein anderes Handy übertragen → Auf dieses Handy übertragen**), scannen Sie dann den Code oder öffnen Sie die Datei und geben Sie die Passphrase ein.
3. Lesen Sie, was übertragen wird, und wählen Sie **Alles auf diesem Handy ersetzen** oder **Zu vorhandenen Daten hinzufügen**. Nach der Übertragung wird keine Verbindung automatisch hergestellt.

Senden Sie die Datei niemals zusammen mit ihrer Passphrase. Eine ältere App auf dem Handy lehnt neuere Übertragungscodes mit einem Hinweis ab. Dieselbe `.pwopen`-Datei lässt sich auch im Computerprogramm öffnen. Dabei werden Ihre eigenen Server importiert, die Handy-Einstellungen ausgelassen und kein Fehler angezeigt.

<a id="does-not-install"></a>

## Die Datei lässt sich nicht installieren

Schauen Sie, was auf dem Handy steht.

- **„Beim Parsen des Pakets ist ein Problem aufgetreten“.** Meistens ist das Handy zu alt. Öffnen Sie **Einstellungen**, dann **Über das Telefon**: Sie brauchen Android 8 oder neuer. Auf einer älteren Version läuft die App nicht, aber das Handy kann [über einen Computer laufen](tv-console-router.de.md). Wenn die Android-Version passt, wurde die Datei nicht vollständig heruntergeladen: Löschen Sie sie und laden Sie sie noch einmal herunter.
- **„Die App wurde nicht installiert, da sie nicht mit deinem Smartphone kompatibel ist“.** Das ist die falsche Datei. Tippen Sie auf der [Downloadseite](https://proxyworkbench.com/download.de.html#android) auf die große Schaltfläche: Diese Datei passt auf fast jedes Handy. Lässt sich auch diese nicht installieren und ist das Handy alt oder eine TV-Box, öffnen Sie darunter die anderen Dateien und nehmen Sie `ARMv7`. Ein Chromebook oder Emulator braucht `x86-64`.
- **„Die App wurde nicht installiert, da das Paket in Konflikt mit einem bestehenden Paket steht“.** Auf dem Handy ist bereits ein Workbench VPN aus einer anderen Quelle installiert. Entfernen Sie es und installieren Sie die Datei von unserer Seite.
- **Auf einem Samsung-Handy lässt sich die App nicht installieren oder aktualisieren.** Der Schutz Auto Blocker ist im Weg. Öffnen Sie **Einstellungen**, dann **Sicherheit und Datenschutz**, dann **Auto Blocker**. Schalten Sie ihn aus, installieren Sie die App und schalten Sie ihn wieder ein.
- **Das Handy sagt, diese Quelle darf keine Apps installieren.** Tippen Sie in dieser Meldung auf **Einstellungen** und erlauben Sie dem Browser die Installation. Entziehen Sie die Erlaubnis danach wieder.
- **Das Handy lässt Sie warten oder blockiert eine App von außerhalb des Stores.** Sie können sie über USB von Proxy Workbench auf einem Computer [per Kabel aufs Handy installieren](#by-cable).
- **Zu wenig Speicherplatz.** Geben Sie mindestens 200 MB frei.

Nichts hat geholfen? [Schreiben Sie uns](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose): Handymodell, Android-Version und die Meldung auf dem Bildschirm.

<a id="by-cable"></a>

## Per Kabel aufs Handy installieren

Google hat die [Android Developer Verification](https://developer.android.com/developer-verification) eingeführt (erster Rollout 2026 in ausgewählten Regionen, weltweite Ausweitung 2027). Wenn Android bei einer `.apk`-Datei außerhalb von Google Play eine Prüfung verlangt, haben Sie zwei Möglichkeiten:

1. Wenn Android den erweiterten Installationsweg für nicht verifizierte Apps anbietet, schließen Sie die einmalige Einrichtung in den Entwickleroptionen ab (einschließlich der Wartezeit) und installieren Sie die `.apk` von unserer Downloadseite. Prüfen Sie dort immer SHA-256 und schalten Sie Schadsoftware-Warnungen niemals aus.
2. Wenn Sie ohne diese Wartezeit per USB-Kabel von einem Computer installieren möchten, folgen Sie den Schritten unten. Google lässt die USB-Installation per `adb` weiterhin zu.

Öffnen Sie in Proxy Workbench auf Ihrem Computer **Alle Wege und Einstellungen → Telefon, Fernseher, Konsole oder Router verbinden → Android-Handy** und drücken Sie **Per Kabel aufs Handy installieren**. Dieser Bereich beobachtet das Handy und zeigt, bei welchem Schritt Sie sind.

1. **Handy per Kabel verbinden.** Nutzen Sie ein USB-Kabel für Daten, nicht nur zum Laden.
2. **USB-Debugging einschalten.**
   - **Android:** Einstellungen → Über das Telefon → 7-mal auf „Build-Nummer“ tippen → zurück zu Einstellungen → System → Entwickleroptionen → „USB-Debugging“ einschalten.
   - **Samsung:** Einstellungen → Über das Telefon → Softwareinformationen → 7-mal auf „Build-Nummer“ tippen, dann Entwickleroptionen → „USB-Debugging“ (falls Samsung die Installation sperrt, schalten Sie unter „Sicherheit und Datenschutz“ die „Automatische Blockierung“ / Auto Blocker aus).
   - **Xiaomi:** Einstellungen → Über das Telefon → 7-mal auf „OS-Version“ tippen, dann Weitere Einstellungen → Entwickleroptionen → „USB-Debugging“ und „Über USB installieren“ einschalten.
3. **Diesen Computer am Handy erlauben.** Entsperren Sie das Handy und tippen Sie bei der Frage zu USB-Debugging auf „Zulassen“.
4. **„Installieren“ drücken.** Das Programm fragt das Handy nach seinem Prozessortyp, lädt die passende Release-APK erst nach Ihrem Klick herunter und prüft sowohl SHA-256 als auch das Signaturzertifikat des Projekts.

Wenn auf dem Computer keine Android Platform Tools (`adb`) installiert sind, zeigt dieser Bereich den offiziellen Google-Link ([developer.android.com/tools/releases/platform-tools](https://developer.android.com/tools/releases/platform-tools)). Laden Sie das ZIP herunter, entpacken Sie es in Ihrem Ordner **Downloads**, sodass `platform-tools` darin liegt, und drücken Sie **Neu prüfen** (oder legen Sie `platform-tools` im üblichen Android-SDK-Ordner ab: `%USERPROFILE%\AppData\Local\Android\Sdk\` unter Windows, `~/Library/Android/sdk/` unter macOS, `~/Android/Sdk/` unter Linux). Das Programm lädt `adb` niemals stillschweigend herunter.

Das Handy braucht Android 8 oder neuer. Wenn dieselbe oder eine neuere Version bereits installiert ist, teilt dieser Bereich das mit. Eine von jemand anderem signierte Kopie wird niemals automatisch entfernt. Nachdem die App installiert ist und sich auf dem Handy öffnet, schalten Sie **USB-Debugging** in den **Entwickleroptionen** wieder aus.

## Wenn es nicht funktioniert

- **Das Handy warnt vor der Datei.** „Unbekannter Entwickler“ ist bei Apps außerhalb des App Stores normal. Nennt das Handy einen Virus oder eine schädliche App, brechen Sie ab und schalten Sie den Schutz nicht aus.
- **„Noch keine Verbindung“.** Tippen Sie auf **Erneut versuchen**. Gibt es die Schaltfläche **Anderes Netz wählen**, versuchen Sie es damit.
- **Eine Website lässt sich nicht öffnen.** Tippen Sie auf **Mehr** und dann auf **Eine Seite öffnet sich nicht?** Geben Sie die Adresse ein.
- **Ein anderes VPN ist eingeschaltet.** Android erlaubt nur eines. Schalten Sie das andere aus.
- **Android Auto startet nicht, oder RCS-Chats und WLAN-Anrufe kommen nicht an.** Tippen Sie auf **Mehr**, dann auf **Apps über VPN**, und schalten Sie oben über der Liste **Android Auto** oder **SMS, RCS-Chats und WLAN-Anrufe** aus. [Mehr dazu](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **PayPal, eBay oder eine Bank verlangt zusätzliche Nachweise oder sperrt das Konto.** Melden Sie sich dort nicht über einen kostenlosen Server an. Schalten Sie [**Banken, Zahlungsdienste und Verkäuferkonten**](../phone/phone-extras.md#banks-payments-and-seller-accounts) ein, damit diese Seiten am VPN vorbeilaufen.
- **Eine App fehlt in der Liste.** Schalten Sie darüber **System-Apps anzeigen** ein oder geben Sie den Namen ein. [Mehr dazu](../phone/phone-extras.md#an-app-is-not-in-the-list)
- **Nur wenige Websites funktionieren, zum Beispiel Banken.** Lesen Sie [Nur erlaubte Websites öffnen](allowed-sites-only.de.md).

## Für Fortgeschrittene

- **Adresse automatisch wechseln.** Wählen Sie unter **Mehr → Für Fortgeschrittene → Adresse automatisch wechseln** einen Abstand von 10, 30 oder 60 Minuten. Die App sucht während der Verbindung nach einem anderen Server und wechselt nur, wenn er funktioniert.
- **Ihr eigener Server.** In das Feld unter **Mehr → Eigener Server oder Proxy** können Sie auch Serverlinks wie `vless://…` einfügen. [Ihr eigener Server](i-have-a-key.de.md)
- **Server vom Computer übernehmen.** Drücken Sie am Computer **Alle Wege und Einstellungen** und dann **Telefon, Fernseher, Konsole oder Router verbinden**, wählen Sie **Android-Handy** und richten Sie die Kamera auf den Code. Damit wird die App übertragen. Drücken Sie **Die App ist installiert**. Scannen Sie den nächsten Code mit Ihren Servern in der App unter **Mehr → Eigener Server oder Proxy → QR-Code scannen**.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
