---
layout: guide
lang: de
title: "Die App ohne Internet weitergeben"
description: "Geben Sie die App und Server per USB-Stick, über Bluetooth oder im selben WLAN weiter. Prüfen Sie eine signierte Datei für vier Systeme."
entrance: open
order: 15
---

# Die App ohne Internet weitergeben

[English](without-internet.md)

Die andere Person kann die Download-Seite nicht öffnen. Geben Sie ihr die App und funktionierende Server selbst.

> **Jemand gibt Ihnen die App weiter?** Nehmen Sie sie nur von einer Person, die Sie kennen. Eine App von Fremden kann alles auf Ihrem Gerät tun.

**Diesen Knopf brauchen Sie: App teilen**

Wenn Sie mit einem Klick ein Reisepaket mit gewähltem Land, Installationsdateien, iPhone-Profilen und einem Merkblatt zusammenstellen möchten, siehe [Vor der Reise vorbereiten](before-a-trip.de.md).

## Eine Datei für vier Systeme

Eine `.pwpack`-Datei enthält Installationsdateien für Windows, Mac, Linux und Android sowie eine vom Projekt geprüfte Liste öffentlicher Server. Jeder kann sie per USB, über Bluetooth oder im lokalen Netz kopieren. Sie können sie ohne Internet prüfen. Ein VPN braucht für die Verbindung weiterhin einen funktionierenden Internetzugang.

Ab dem nächsten Update nach 4.8.0 veröffentlicht das Projekt den signierten Anfang (`one/head`) und die Serverliste (`one/fresh.txt`) im Branch `spare`. Wer GitHub öffnen kann, setzt die vollständige `.pwpack`-Datei mit `python -m proxy_workbench.delivery.offline_pack make --output proxy-workbench.pwpack --allow-network` zusammen (oder erstellt ein [Reisepaket](before-a-trip.de.md)). Standardversionen ab 4.8.0 enthalten den Update-Prüfschlüssel des Projekts bereits; `--public-key-file publisher.pub` ist nur für einen eigenen Schlüssel nötig. Verwenden Sie niemals einen Schlüssel oder ein Prüfprogramm, das mit einer unbekannten Datei mitgeliefert wurde.

1. Kopieren Sie die Datei auf den Computer. In diesen Befehlen heißt sie `one.pwpack`. Prüfen Sie Signaturen, Ablaufdatum und SHA-256-Prüfsummen, bevor Sie sie weitergeben.

   ```sh
   python -m proxy_workbench.delivery.offline_pack verify one.pwpack --public-key-file publisher.pub
   ```

2. Achten Sie auf `"ok": true`. Das Feld `bytes` zeigt die Gesamtgröße. Prüfen Sie die Dateinamen unter `files` für den passenden Prozessor. Um die Installationsdateien in einem neuen Ordner namens `apps` zu speichern, führen Sie aus:

   ```sh
   python -m proxy_workbench.delivery.offline_pack unpack one.pwpack --public-key-file publisher.pub --output apps
   ```

   Nichts startet automatisch. [Öffnen Sie die passende Datei sicher](../program/download-warnings.md#step-3-open-the-file). Für Android kopieren Sie die passende APK auf das Handy.

3. Sobald wieder Internet da ist, können Sie die Server auf dem empfangenden Computer testen. Dafür wird die Netzwerkkomponente von Proxy Workbench benötigt.

   **Die Prüfungen laufen außerhalb des Workbench-VPN.** Öffentliche Server können Ihre Adresse sehen. Führen Sie den Befehl nur aus, wenn Sie damit einverstanden sind:

   ```sh
   python -m proxy_workbench.delivery.offline_pack check-servers one.pwpack --public-key-file publisher.pub --allow-network
   ```

   Nur Server, die hier antworten, kommen in die öffentliche Reserve. Der Befehl bricht ab, wenn die App das Profil gerade nutzt oder Schutzregeln die Prüfungen verhindern. Lassen Sie Ihren Schutz eingeschaltet.

Die Datei läuft drei Tage nach der Signatur der Serverliste ab. Wenn die Prüfung fehlschlägt, prüfen Sie die Uhrzeit auf Ihrem Gerät und bitten Sie um eine neue Datei. Nutzen Sie jedes Mal dasselbe Workbench-Profil, damit es sich neuere Versionen und Listen merkt.

### Wenn Sie die Datei vorbereiten oder GitHub nicht erreichbar ist

Der Herausgeber legt die Installationsdateien einer Version, deren `SHA256SUMS` und die signierte `fresh.txt` in einen Ordner. Im Quellcode-Verzeichnis zeigt `python packaging/offline_pack.py --help` die Optionen an. Geben Sie die Versionsnummer und eine separat geprüfte SHA-256-Prüfsumme von `SHA256SUMS` an. Lassen Sie `--output` weg, um vor dem Signieren die genaue Größe zu sehen. Nur der Herausgeber muss signieren. Alle anderen können dieselbe Datei weitergeben.

Die optionalen Befehle `fetch-list` und `fetch-update` brauchen `--allow-network` für Downloads außerhalb des Workbench-VPN. Um zum Beispiel eine neue signierte Liste im aktuellen Ordner herunterzuladen, führen Sie aus:

```sh
python -m proxy_workbench.delivery.offline_pack fetch-list --output fresh.txt --allow-network --allow-backup
```

Mit `--allow-backup` probiert der Befehl zuerst GitHub und danach die vom Projekt eingerichteten Ersatzadressen. Ein erfolgreicher Wechsel bleibt eine Stunde lang bestehen. Sie können mit `--mirror https://…` auch eine eigene Adresse angeben (das schließt `--allow-backup` mit ein). Lassen Sie die Option weg, wenn nur GitHub genutzt werden soll. Ist keine Ersatzadresse eingerichtet, steht nur GitHub zur Verfügung. Eine ungültige Signatur stoppt den Download. Für Windows und Mac zeigt `python -m proxy_workbench.delivery.offline_pack fetch-update --help` die Optionen zum Speichern eines signierten Updates. Sie brauchen die Versionsnummer und eine separat geprüfte SHA-256-Prüfsumme von `updates.json`.

### Alternative Downloadquellen auf dem Computer und unter Android

Ohne besondere Einstellung lädt die App Serverlisten von GitHub und, wenn GitHub nicht antwortet, von Kopien auf jsDelivr und anderen Websites. Updates kommen standardmäßig nur von GitHub. Alternative Downloadquellen ergänzen `raw.githubusercontent.com`, `cdn.jsdelivr.net` und Ihre eigene HTTPS-Adresse für Updates sowie `proxyworkbench.com` und Ihre eigene Adresse für Serverlisten.

Ab dem nächsten Update nach 4.8.0 sucht die App bei nicht erreichbarem GitHub auch an diesen alternativen Orten nach einer neuen Version. Dort liegt eine kurze Notiz, die mit dem eigenen Update-Schlüssel des Projekts (getrennt vom Schlüssel der Serverlisten) signiert ist. Sie nennt die neueste Version, die Prüfsumme jeder Datei und jedes Teilstücks sowie zurückgezogene Versionen. Die App vertraut nur dieser Notiz und bietet niemals eine ältere oder zurückgezogene Version an. Falls auch diese Orte gesperrt sind, bitten Sie jemanden mit GitHub-Zugang um die Datei oder geben Sie sie [über WLAN](#sie-sind-im-selben-raum-über-wlan) oder [per USB-Stick](#sie-nehmen-alles-auf-einem-usb-stick-mit) weiter.

- **Am Computer:** Öffnen Sie **Anleitung → Updates → Alternative Downloadquellen**, schalten Sie die Option ein und geben Sie bei Bedarf Ihre eigene HTTPS-Adresse ein. Unsere Listen von einer anderen Adresse werden nur mit unserer Signatur akzeptiert. Ein Update wird nur mit der Signatur des Projekts und der passenden SHA-256-Prüfsumme akzeptiert. Große Dateien kommen in geprüften Teilen; eine unterbrochene Übertragung wird beim nächsten Teil fortgesetzt. Unter **Diagnose** sehen Sie, woher die letzte Liste und das letzte Update stammen (Ihre eigene Adresse wird nie in ein Diagnosepaket geschrieben).
- **Auf Android:** Öffnen Sie **Mehr → Für Fortgeschrittene → Aktualisierung → Mehr erfahren → Alternative Downloadquellen**. Die App wendet sich nur an die Adressen des Projekts, wenn GitHub nicht antwortet oder zwar eine neue Version nennt, aber die Datei nicht liefert. Ihre eigene Adresse fragt sie bei jeder Prüfung ab. Jede abgefragte Adresse sieht Ihre IP-Adresse. Eine Datei wird nur mit der Signatur unserer App akzeptiert. Die Quelle der letzten Serverlisten und Updates steht unter **Ist alles in Ordnung?** und im zugehörigen Textbericht (ohne Ihre eigene Adresse).

## Sie sind im selben Raum: über WLAN

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Klicken Sie auf **Alle Wege und Einstellungen**, dann auf **App teilen**. Öffnen Sie **GitHub nicht erreichbar?** und klicken Sie auf **Ohne Internet weitergeben**.
3. Wählen Sie unter **App hinzufügen für** das System des anderen Geräts aus.
4. Klicken Sie auf **Über WLAN teilen**. Sie sehen einen QR-Code und eine Zahl.
5. Die andere Person verbindet sich mit demselben WLAN, richtet die Kamera auf den QR-Code und öffnet die Seite. Der Browser warnt möglicherweise vor dem Zertifikat: Das ist normal, denn die Seite befindet sich auf Ihrem Computer. Danach gibt sie die Zahl ein.
6. Dort lädt sie die App herunter und öffnet sie.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Code und Zahl für das andere Gerät" width="440">

Mit einem Android-Handy geht es kürzer: Tippen Sie auf **Mehr**, dann auf **App teilen**, **GitHub nicht erreichbar?** und **Über WLAN teilen**. Das WLAN braucht keinen Internetzugang. Der Hotspot eines Handys genügt.

## Sie nehmen alles auf einem USB-Stick mit

1. Laden Sie die App für den anderen Computer von der [Download-Seite](https://proxyworkbench.com/download.de.html) herunter. [Prüfen Sie die Prüfsumme](../program/download-warnings.md#step-2-compare-the-checksum) und kopieren Sie die Datei auf den Stick.
2. Öffnen Sie Proxy Workbench, wählen Sie **Internet**, dann **Alle Wege und Einstellungen** und **App teilen**. Öffnen Sie **GitHub nicht erreichbar?**, klicken Sie auf **Ohne Internet weitergeben** und wählen Sie die Server unter **Welche Server mitgeben** aus.
3. Klicken Sie auf **Datei erstellen**. Es erscheint eine Datei mit der Endung `.pwopen` und ein Passwort.
4. Kopieren Sie die Datei auf den Stick. Schreiben Sie das Passwort auf Papier und bewahren Sie es getrennt davon auf.
5. Kopieren Sie am anderen Computer beide Dateien vom Stick und [öffnen Sie die App sicher](../program/download-warnings.md#step-3-open-the-file).
6. Öffnen Sie dort in der App wieder denselben Bereich: **App teilen → GitHub nicht erreichbar? → Ohne Internet weitergeben**. Klicken Sie auf **Ich habe eine Datei bekommen**, wählen Sie die Datei aus, deren Name mit `.pwopen` endet, und geben Sie das Passwort ein.
7. Klicken Sie auf **Datei prüfen**, dann auf **Server hinzufügen und Dateien speichern**. Klicken Sie anschließend auf **Verbinden**.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Die Datei ist gespeichert und die App zeigt das dazugehörige Passwort -->

**Gut zu wissen.** Wer Ihre Server bekommt, kann sie genauso nutzen wie Sie. Geben Sie sie nur an Menschen weiter, denen Sie vertrauen.

## Wenn es nicht geklappt hat

- **Sie finden die gespeicherte Datei nicht.** Klicken Sie neben dem Pfad auf **Kopieren**. Öffnen Sie auf einem Mac den Finder, drücken Sie Cmd+Shift+G und fügen Sie den Pfad ein. Unter Windows fügen Sie ihn in die Adresszeile eines Ordners ein, löschen den Dateinamen am Ende und drücken Enter.
- **Auf dem anderen Computer fehlt ein Teil der App.** Wahrscheinlich hat ein Virenschutzprogramm ihn entfernt: [das können Sie tun](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Oder klicken Sie auf **Aus einer Datei nehmen** und wählen Sie die `.pwopen`-Datei, wenn Sie die App für dieses System dort abgelegt haben.
- **Das Passwort stimmt nicht.** Vergleichen Sie es Gruppe für Gruppe mit dem Zettel. Die Buchstaben I, L, O und U kommen darin nie vor.
- **Der Browser warnt vor dem Zertifikat der Seite.** Das ist normal: Die Seite liegt auf Ihrem Computer. Vergleichen Sie die Zahl.
- **Die andere Person hat ein iPhone.** Siehe [Ein iPhone verbinden](phone-iphone.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
