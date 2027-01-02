---
layout: guide
lang: de
title: "Browser-Erweiterung mit einer Taste"
description: "Laden Sie die Erweiterung in Chrome, Edge, Brave, Opera oder Firefox, um nur diesen Browser über geprüfte kostenlose Proxys, Ihren eigenen Proxy oder das lokale Gateway zu leiten."
entrance: open
order: 12
---

# Browser-Erweiterung mit einer Taste

[English](extension.md)

Die Erweiterung eignet sich für einen Computer, auf dem nichts installiert werden kann. Sie ändert die Adresse nur für diesen Browser und benötigt keine Administratorrechte.

**Diesen Knopf brauchen Sie: Verbinden**

## Archiv herunterladen

- Für Chrome, Edge, Brave und Opera: [proxy-workbench-extension-chrome.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-chrome.zip)
- Für Firefox 109 oder neuer, einschließlich Firefox 115 ESR: [proxy-workbench-extension-firefox.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-firefox.zip)

In den Browser-Stores gibt es die Erweiterung noch nicht, deshalb laden Sie sie von Hand. Sie brauchen kein Python und kein anderes Programm. Wenn der Download nicht startet, holen Sie dieselben Dateien [von GitHub](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension).

## In Chrome, Edge, Brave und Opera installieren

1. Entpacken Sie das Archiv in einen Ordner, der an seinem Platz bleibt, zum Beispiel in Ihren Dokumenten. Der Browser liest die Erweiterung von dort. Löschen oder verschieben Sie den Ordner deshalb nicht.
2. Öffnen Sie die Erweiterungsseite: `chrome://extensions`, `edge://extensions`, `brave://extensions` oder `opera://extensions`.
3. Aktivieren Sie den **Entwicklermodus**.
4. Klicken Sie auf **Entpackte Erweiterung laden** und wählen Sie den Ordner mit `manifest.json` aus.
5. Heften Sie Proxy Workbench an die Symbolleiste an.

Eine neue Version kommt nicht von selbst. Laden Sie das Archiv erneut herunter, ersetzen Sie die Dateien im selben Ordner und klicken Sie auf den runden Pfeil auf der Karte der Erweiterung.

### Andere Desktop-Browser

| Browser | Was Sie brauchen |
| --- | --- |
| Edge | Chrome-Archiv, Entwicklermodus unter `edge://extensions`. |
| Opera | Chrome-Archiv, `opera://extensions`. Prüfen Sie den Zugriff auf die benötigten Websites. Eingebaute VPN- oder Proxy-Tools können die Proxy-Steuerung blockieren. |
| Brave | Chrome-Archiv, `brave://extensions`. Prüfen Sie, welche Erweiterung den Proxy steuert. |
| Yandex Browser | Probieren Sie das Chrome-Archiv unter `browser://extensions`, falls das Laden eines Ordners verfügbar ist. |
| Vivaldi | Chrome-Archiv, `vivaldi://extensions`. |
| Safari | Keines der beiden Archive passt. Safari braucht einen eigenen Build mit einer anderen Netzwerksteuerung und Apple-Signatur. |

Chrome-Varianten brauchen Manifest V3 und die Berechtigung zur Proxy-Steuerung. Die Anmeldung mit Passwort braucht Chrome 108 oder einen kompatiblen Browser mit `webRequestAuthProvider`. Lassen Sie Browser- und Administrator-Schutzmaßnahmen eingeschaltet, falls sie das verhindern.

## In Firefox installieren

Dasselbe Archiv unterstützt Firefox 115 ESR unter Windows 7, 8 und 8.1 sowie auf älteren Macs. Firefox gewährt bei der Installation Zugriff auf alle Websites, damit die Erweiterung Anfragen weiterleiten kann. Sie müssen den Zugriff nicht für jede Website einzeln freigeben. Der Proxy bleibt ausgeschaltet, bis Sie auf **Verbinden** klicken.

1. Entpacken Sie das Archiv in einen Ordner.
2. Öffnen Sie `about:debugging#/runtime/this-firefox`.
3. Klicken Sie auf **Temporäres Add-on laden** und wählen Sie `manifest.json` aus diesem Ordner.

Firefox behält ein auf diese Weise geladenes Add-on nur, bis Sie den Browser schließen. Nach jedem Start laden Sie `manifest.json` erneut. Das bleibt so, bis die Erweiterung im Store ist.

Zum Aktualisieren trennen Sie die Verbindung, ersetzen die Dateien im selben Ordner und klicken auf der Karte der Erweiterung unter `about:debugging#/runtime/this-firefox` auf **Neu laden**. Behalten Sie dasselbe Browserprofil und lassen Sie das Add-on installiert, damit Ihre Einstellungen und Website-Listen erhalten bleiben.

## So verwenden Sie die Erweiterung

1. Klicken Sie auf das Erweiterungssymbol und wählen Sie eine Quelle:
   - **Kostenlose geprüfte Proxys**: HTTP- und SOCKS5-Proxys, die GitHub Actions für dieses Projekt alle drei Stunden prüft, mit Ersatz über Spiegelserver.
   - **Mein Proxy**: Serveradresse, Port und optional Benutzername und Passwort. Bei einem Proxy mit Anmeldung klicken Sie auf **Proxy-Anmeldung erlauben**.
   - **Lokales Gateway**: Proxy Workbench auf diesem Computer (standardmäßig `127.0.0.1:8899`).
2. Wählen Sie bei kostenlosen Proxys **Land** (anfangs ist **Am schnellsten** ausgewählt) und klicken Sie auf **Verbinden**.
3. Vor dem ersten kostenlosen Proxy zeigt die Erweiterung eine Warnung an. Lesen Sie sie und klicken Sie auf **Verstanden, verbinden**.
4. Die Erweiterung prüft die Kandidaten der Reihe nach, bis zu 12 Adressen mit einem Zeitlimit von jeweils 6 Sekunden, und zeigt den Fortschritt an: **Proxy 3 von 12 wird geprüft**.
5. Wenn das Symbol **ON** anzeigt, öffnen Sie Ihre Website. Wenn Sie fertig sind, klicken Sie auf **Trennen**.

## Welche Websites über den Proxy laufen

Standardmäßig ist **Alle Websites** gewählt. `localhost`, private Adressen und Einträge unter **Proxy umgehen** laufen direkt. Domain-Regeln schließen Subdomains ein.

**Wenn Sie eine Website, eine Liste oder einen Tab wählen, läuft der übrige Verkehr direkt ohne den Schutz dieses Proxys.** Bilder und Videos nutzen möglicherweise andere Domains. Die Verbindungsprüfung nutzt weiterhin den Proxy. In Chrome betrifft das alle HTTPS-Anfragen an `www.gstatic.com`, weil der Browser den Seitenpfad verbirgt.

1. Öffnen Sie eine normale Webseite und klicken Sie auf das Erweiterungssymbol. Wählen Sie **Nur diese Website**, um die angezeigte Domain in allen Tabs über den Proxy zu leiten. In Chrome erlaubt `activeTab` der Erweiterung, beim Öffnen des Fensters die aktuelle Seitenadresse zu lesen.
2. In Firefox folgt **Nur dieser Tab** der Navigation in diesem Tab. Andere Tabs und Anfragen ohne Tab-ID laufen direkt.
3. Prüfen Sie Ihre Auswahl, klicken Sie auf **Verbinden** und laden Sie die Seite neu. Klicken Sie vor dem Verbinden erneut auf eine Auswahl, um sie abzubrechen. **Trennen** stellt die vorigen Browsereinstellungen wieder her. Das Schließen eines gewählten Tabs trennt den Proxy ebenfalls.
4. Für eine gespeicherte Liste öffnen Sie **Einstellungen → Nur aufgelistete Websites**. Wählen Sie **Video**, **KI**, **Soziale Medien** oder einzelne Dienste. Fügen Sie eigene Domains zeilenweise hinzu und klicken Sie auf **Speichern**. Änderungen greifen bei der nächsten Verbindung. Für den Normalzustand wählen Sie **Alle Websites** und prüfen Sie die Ausnahmen.

## Ein Land für eine Website oder einen Tab wählen

Klicken Sie unter **Kostenlose geprüfte Proxys** auf **Liste aktualisieren**. Das Menü **Land** zeigt neben den Namen zweistellige Ländercodes. Das Land entspricht der letzten Listenprüfung. Der Ausgang kann sich seitdem geändert haben.

1. Öffnen Sie **Einstellungen → Land pro Website**. Geben Sie eine Domain, ein Leerzeichen und einen Ländercode ein. Nutzen Sie eine Zeile pro Domain, höchstens 20 Domains.
2. Klicken Sie auf **Speichern**. Die Regeln gelten ab der nächsten Verbindung. Sie schließen Subdomains ein. Eine genauere Subdomain hat Vorrang. **Proxy umgehen** hat Vorrang vor beiden.
3. In **Nur aufgelistete Websites** nutzen Domains mit einem Land ebenfalls den Proxy. **Nur diese Website** und **Nur dieser Tab** nutzen die Hauptauswahl für das Land. Um eine Regel zu entfernen, löschen Sie die Zeile und speichern Sie.
4. Chrome und Edge wenden eine Domain-Regel auf alle Tabs an. Verbinden Sie sich in Firefox im Modus **Alle Websites**, öffnen Sie einen Tab und klicken Sie auf das Erweiterungssymbol. Wählen Sie **Land für diesen Tab** und laden Sie die Seite neu. Sie können in zwei Tabs verschiedene Länder für dieselbe Website verwenden.

In Firefox zeigt das Symbol den gewählten Ländercode des Tabs. Anfragen mit dieser Tab-ID nutzen dessen Land vor jeder Website-Regel. Ausnahmen gelten weiterhin. Anfragen ohne Tab-ID folgen den allgemeinen Regeln. Wählen Sie **Einstellungen für Website und Browser verwenden**, um die Änderung rückgängig zu machen. Das Schließen des Tabs oder das Trennen hebt die Auswahl ebenfalls auf. Sie können bis zu 20 Tabs gleichzeitig festlegen.

Der Browser erhält für eine Website oder einen Tab bis zu vier Adressen aus demselben Land. Fallen diese aus, lädt die Seite möglicherweise nicht mehr. Die Erweiterung bietet für diese Regel keinen direkten Weg und kein anderes Land an. Gibt es für eine neue Tab-Auswahl keine Adressen, meldet die Erweiterung das Problem und behält die bisherige Auswahl.

## Das Desktop-Gateway verwenden

Läuft das HTTP-Gateway bereits in Proxy Workbench, wählen Sie **Lokales Gateway**, vergleichen Sie Serveradresse und Port mit der Desktop-App und klicken Sie in der Erweiterung auf **Verbinden**. Die Erweiterung sucht weder nach der App noch startet sie diese. Den Ausgang ändern Sie in den Gateway-Einstellungen. Klicken Sie auf **Trennen**, um Ihre Browsereinstellungen wiederherzustellen.

## Regeln aus SwitchyOmega oder ZeroOmega übernehmen

1. Wählen Sie in der alten Erweiterung „Import/Export -> Make backup“. Bewahren Sie diese Datei privat auf.
2. Wählen Sie in Proxy Workbench **Einstellungen → Regeln importieren** und wählen Sie eine `.bak`-Datei (Schema-2-JSON) oder eine AutoProxy-Liste in UTF-8 oder Base64. Die Grenzen sind 1 MiB, 256 Profile und 4096 Regeln einschließlich der vorhandenen Liste.
3. Prüfen Sie den vorgeschlagenen Modus, die Proxy-Domains und die Ausnahmen. Übersprungene Einträge zeigen Zeilennummern oder Profil- und Regelnummern wie `#2/3`. Unterstützt werden einfache Domains wie `*.example.org`, `||example.org^` und Ausnahmen wie `@@||example.org^`. Domains aus verschiedenen Profilen nutzen alle denselben gewählten Proxy. Pfade, komplexe Muster, Server, Passwörter, Abos und Skripte werden nicht importiert.
4. Klicken Sie auf **Zur Liste hinzufügen**, prüfen Sie die Felder und klicken Sie auf **Speichern**. Wenn Sie Proxy-Domains hinzufügen, wird automatisch **Nur aufgelistete Websites** ausgewählt. Vorhandene Einträge bleiben erhalten. **Abbrechen** in der Vorschau lässt alles unverändert. Nach dem Speichern entfernen Sie die hinzugefügten Zeilen wieder und stellen den alten Modus wieder her, um die Änderung rückgängig zu machen.

## Einen Proxy aus Proxy Workbench in Omega nutzen

Erstellen Sie zuerst eine Sicherung von Omega. Prüfen Sie in der Desktop-App Adresse und Port Ihres laufenden HTTP-Gateways. Legen Sie in SwitchyOmega oder ZeroOmega ein „Proxy“-Profil an, tragen Sie HTTP, `127.0.0.1` und diesen Port ein, übernehmen Sie die Änderungen und wählen Sie das Profil. Nur eine Erweiterung sollte den Proxy steuern.

Für ZeroOmega können Sie unter „Gateway -> Entwicklertools -> ZeroOmega“ ein [Gateway-Profil herunterladen](../gateway/omega-profile.md#download-from-desktop). Wählen Sie, dass vorhandene Einstellungen erhalten bleiben, prüfen Sie die Änderungen und laden Sie die neue Datei mit „Import/Export -> Restore from file“. Beim Wiederherstellen werden Einstellungen ersetzt. Um zurückzugehen, stellen Sie die Originalsicherung wieder her und wählen das vorherige Profil.

## Proxy-Passwörter in Chrome

Wählen Sie unter **Mein Proxy** HTTP und geben Sie Serveradresse, Port, Benutzername und Passwort ein. Klicken Sie auf **Proxy-Anmeldung erlauben**. Mit Zugriff auf alle Websites kann der Browser Anmeldeanfragen des Proxys für jedes Ziel an die Erweiterung weitergeben. Die Erweiterung antwortet nur für die gewählte Proxy-Adresse und den gewählten Port, einmal pro Anfrage. Prüfen Sie Ihre Angaben, falls sie abgelehnt werden. Chrome unterstützt diese Anmeldemethode nicht für SOCKS5.

Das Browserprofil speichert diese Angaben. Um das Passwort in der Desktop-App zu behalten, nutzen Sie **Lokales Gateway** mit einem privaten lokalen Port ohne Passwort. Lassen Sie diesen Port für andere Geräte geschlossen.

## Was Websites sehen können

Öffnen Sie **Was Websites sehen** für Zeitzone und Sprachen des Browsers. Die Erweiterung lässt sie unverändert. **IP und WebRTC prüfen** kontaktiert `api64.ipify.org`. Der Dienst sieht die IP der Anfrage aus dem Erweiterungsfenster. Im Website-, Listen- oder Tab-Modus läuft diese Anfrage möglicherweise direkt, daher kann die gewählte Seite eine andere Adresse zeigen.

Die WebRTC-Prüfung sucht ohne externen Server nach lokalen Adressen. Der Browser zeigt vielleicht einen `.local`-Namen oder verbirgt Adressen. Ein leeres Ergebnis garantiert keinen Schutz. **WebRTC bei Verbindung einschränken** steuert die Browsereinstellung für alle Tabs. Entfernen Sie das Häkchen, um die Einschränkung der Erweiterung aufzuheben.

Firefox bietet außerdem **WebRTC während der Verbindung ausschalten. Anrufe können abbrechen.** Das betrifft alle Tabs einschließlich Ausnahmen und ist anfangs nicht angekreuzt. Entfernen Sie das Häkchen oder trennen Sie die Verbindung, um die vorherige Einstellung wiederherzustellen. Chrome und Edge lassen die Erweiterung den WebRTC-Datenverkehr über UDP einschränken.

Bietet Ihr Browser keine WebRTC-Steuerung, ersetzt die Erweiterung dieses Kontrollkästchen durch eine kurze Erklärung.

## Was Sie wissen sollten

- **Nur dieser Browser.** Die Erweiterung ändert nicht die Verbindung des ganzen Computers und ist kein System-VPN. Andere Programme gehen direkt ins Internet.
- **Server von Fremden.** Kostenlose Proxys gehören anderen. Deren Betreiber sehen, welche Websites Sie öffnen. Geben Sie darüber keine Passwörter ein und öffnen Sie keine Bankseiten.
- **Nur HTTPS.** Über einen kostenlosen Proxy laufen nur `https://`- und `wss://`-Adressen. Einfache `http://`-Seiten auf gewählten Websites werden blockiert.
- **WebRTC.** Ist das Häkchen gesetzt, setzt die Erweiterung, sofern der Browser es zulässt, `webRTCIPHandlingPolicy` auf `disable_non_proxied_udp`. Verhindert eine Browserrichtlinie diese Einstellung, kann WebRTC weiterhin Ihre echte Adresse anzeigen.
- **Länderangaben.** Länder stammen aus `proxies/countries.json` oder aus einzelnen Adressangaben. Gesamtzahlen pro Land reichen allein nicht aus, um einen Proxy im gewählten Land zu bestimmen.
- **Lokaler Speicher.** Einstellungen und Regeln bleiben im Browser. Listen und Prüfungen nutzen externe Dienste.

## Wenn es nicht funktioniert

- **Der Entwicklermodus kann nicht aktiviert werden.** Die Person, die diesen Computer verwaltet, hat das verboten, und die Erweiterung kann dort nicht geladen werden.
- **Kein funktionierender Proxy gefunden.** Die Erweiterung hat bis zu 12 Adressen geprüft und den Proxy ausgeschaltet. Wählen Sie ein anderes Land, klicken Sie auf **Liste aktualisieren** oder versuchen Sie es später erneut.
- **Die Proxy-Liste von GitHub oder den Spiegelservern konnte nicht geladen werden.** Dieses Netzwerk blockiert GitHub und seine Spiegelserver. Verwenden Sie **Mein Proxy** oder **Lokales Gateway**.
- **Ein Proxy fällt während der Nutzung aus.** Die Erweiterung sucht nach einem kostenlosen Ersatz-Proxy. Das Symbol zeigt während der Suche `...`, bei Verbindung `ON` und bei einem fehlgeschlagenen ersten Verbindungsversuch `X`. Funktioniert kein Ersatz, bedeutet `STOP`, dass der Datenverkehr für den Hauptproxy pausiert ist. Die Erweiterung versucht es jede Minute erneut. Länderregeln und Ausnahmen gelten weiterhin. Klicken Sie auf **Trennen**, um Ihre Browsereinstellungen wiederherzustellen. Ihr eigener Proxy und das lokale Gateway wechseln nie zu einem fremden Server.
- **Ihre Bank oder eine lokale Website funktioniert nicht.** Fügen Sie ihre Domain unter **Proxy umgehen** hinzu und klicken Sie auf **Speichern**.
- **Ihr eigener Proxy mit Passwort funktioniert nicht.** Prüfen Sie Benutzername und Passwort und klicken Sie auf **Proxy-Anmeldung erlauben**.
- **Sie brauchen ein VPN für den ganzen Computer.** Verwenden Sie die Proxy Workbench Desktop-App: [Gesperrte Websites mit einer Taste öffnen](connect.de.md).

## Selbst erstellen

Die Archive werden aus dem Ordner [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser) erstellt. Wenn Sie sie selbst erstellen möchten, nehmen Sie den Quellcode und führen Sie diesen Befehl mit Python 3.11 oder neuer aus. Wenn dem Archiv die neuen Knöpfe fehlen, erstellen Sie es aus dem aktuellen Quellcode.

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
