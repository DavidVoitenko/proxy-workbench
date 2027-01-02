---
layout: guide
lang: de
title: "VPN auf dem iPhone mit automatischem Serverwechsel"
description: "Fügen Sie einmal ein Profil zu einer kostenlosen App hinzu. Danach aktualisiert sie die Serverliste und wechselt bei Ausfällen selbstständig den Server."
entrance: open
order: 14.05
---

# VPN auf dem iPhone mit automatischem Serverwechsel

[English](iphone-auto-switch.md)

Ein kostenloser Server kann jederzeit ausfallen. Mit unserem Profil stehen der App bis zu 48 geprüfte Server zur Auswahl. Sie prüft deren Erreichbarkeit und wechselt zu einem verfügbaren Server. Das Profil aktualisiert sich selbst.

## Vom Computer

Öffnen Sie **Handy und andere Geräte → iPhone und Apple TV → VPN mit automatischem Serverwechsel**. Installieren Sie die kostenlose App sing-box auf dem iPhone oder iPad. Öffnen Sie die App und tippen Sie beim ersten Mal auf **Install Network Extension**. Wählen Sie dann **New Profile → Scan QR Code**. [Scannen Sie den Code auf dem iPhone oder iPad](phone-iphone.de.md), speichern Sie das Profil und [übertragen Sie es bei Bedarf auf Apple TV](apple-tv.de.md). Klicken Sie auf einem Mac auf **Link kopieren** und fügen Sie ihn in ein Remote-Profil ein. Nach der Einrichtung kann der Computer ausgeschaltet bleiben.

## So geht’s

Öffnen Sie in Safari die [VPN-Seite fürs iPhone](https://proxyworkbench.com/iphone.de.html).

1. Tippen Sie auf **sing-box aus dem App Store installieren**. Ist die App schon installiert, gehen Sie zum nächsten Schritt.
2. Lassen Sie **Alle Länder** ausgewählt oder tippen Sie auf **Land auswählen**. Tippen Sie auf **Zu sing-box hinzufügen**, dann auf **Öffnen** und bestätigen Sie den Import. Tippen Sie in sing-box auf **Import**, dann auf **Create**.
3. Tippen Sie beim ersten Mal in sing-box auf **Install Network Extension**, dann auf **Erlauben**, und geben Sie Ihren iPhone-Code ein. Wählen Sie das neue Profil und tippen Sie auf ▶︎. Tippen Sie auf der Einrichtungsseite auf **VPN prüfen**.

Möchten Sie für einzelne Websites ein Land wählen oder Werbung blockieren? Lassen Sie in Schritt 2 **Alle Länder** ausgewählt und setzen Sie das Häkchen bei **Profil mit zusätzlichen Optionen**. Standardmäßig ist das Kästchen nicht angekreuzt. Die Seite prüft die Liste auf GitHub. Fehlt das Profil, bleibt das Standardprofil ausgewählt. Entfernen Sie das Häkchen, um zum Standardprofil zurückzukehren.

Sie können auch Karing, Hiddify oder Clash Mi wählen. Auf der Taste erscheint der App-Name. Das Profil mit zusätzlichen Optionen gibt es für sing-box und Clash Mi.

## Einstellungen im selben Profil ändern

Öffnen Sie in sing-box 1.14 **Groups** oder in Clash Mi die Proxy-Gruppen. Das Standardprofil unter der bisherigen Adresse bleibt unverändert. Wenn Sie das Profil mit zusätzlichen Optionen wählen, prüft die App weitere Server und lädt über das VPN eine Liste mit Werbeadressen von GitHub. Ist sie nicht verfügbar, kann der erste Start fehlschlagen.

- **Land**. Voreingestellt ist **Am schnellsten**. Jede Flagge steht für mindestens zwei Server im jeweiligen Land. Die App wählt einen davon aus. Die Ländernamen erscheinen jetzt in der Sprache des Profils. Ist nach einem Update statt des bisherigen Ländercodes **Am schnellsten** ausgewählt, wählen Sie das Land anhand seines Namens aus. Bei Website-Gruppen kann wieder **Wie alle** eingestellt sein.
- **Websites**. Eigene Gruppen gibt es für YouTube, Instagram und Facebook, TikTok, X, Telegram, ChatGPT und andere KI-Dienste, Filme und Videos, Musik und Spiele. Wählen Sie ein Land oder wieder **Wie alle**.
- **Werbung und Tracking**. Voreingestellt ist **Anzeigen**. Mit **Blockieren** unterbinden Sie Verbindungen zu den Adressen auf der Liste. Werbung im Video selbst kann weiterhin erscheinen.
- **Banken und Shops**. Voreingestellt ist **Über VPN**. Wählen Sie hier oder in einer Website-Gruppe **Direkt**, sehen diese Websites Ihre IP-Adresse. Die Listen erfassen nur bekannte Domainnamen. Andere Adressen und Apps, die sich per IP-Adresse verbinden, nutzen weiterhin das VPN.
- **Doppelter Schutz** ist anfangs ausgeschaltet. Öffnen Sie auf der Startseite von sing-box **Mode** oder in Clash Mi die Gruppe **Doppelter Schutz**. Nach dem Einschalten laufen neue Verbindungen über zwei Server in verschiedenen Ländern. Die Länderwahl und die Ausnahmen für direkte Verbindungen gelten dann vorübergehend nicht. In sing-box pausiert auch der Werbeblocker. Websites laden erst, wenn ein Serverpaar verfügbar ist. Wir suchen nach Hinweisen auf gemeinsame Eigentümer, können aber nicht sicher feststellen, wem jeder Server gehört.

Schließen Sie nach einem Moduswechsel bestehende Verbindungen und öffnen Sie die Website erneut. Um die ursprünglichen Einstellungen wiederherzustellen, schalten Sie den doppelten Schutz aus und wählen Sie in jeder Gruppe den ersten Eintrag. Wechseln Sie zum Standardprofil, um die zusätzlichen Prüfungen und das Herunterladen der Liste zu beenden.

## VPN automatisch einschalten

Öffnen Sie in sing-box **Settings** → **On Demand Rules** und wählen Sie **Always On**. Das iPhone schaltet das VPN nach dem Ruhezustand und nach einem Netzwechsel wieder ein. Mehr dazu unter [VPN automatisch starten](iphone-auto-vpn.de.md).

## Gut zu wissen

- Fällt bei eingeschaltetem VPN der Server aus, laden Websites erst wieder, wenn die Verbindung steht. Ausgenommen sind Websites, für die Sie ausdrücklich **Direkt** gewählt haben.
- Drucker und Fernseher in Ihrem WLAN bleiben erreichbar.
- Fremde betreiben die Server und sehen, welche Websites Sie aufrufen. Geben Sie darüber keine Passwörter ein und nutzen Sie kein Online-Banking. Die Apps stammen von anderen Entwicklern.

## Wenn es nicht klappt

- **Dasselbe Land?** Der Server steht vielleicht in Ihrem Land. Prüfen Sie Profil und VPN-Schalter in sing-box. Wählen Sie ein anderes Land und tippen Sie erneut auf **VPN prüfen**.
- **Offline?** Verbinden Sie sich mit dem WLAN oder aktivieren Sie mobile Daten und tippen Sie auf **VPN prüfen**.
- **Liste älter als ein Tag?** Tippen Sie auf **Liste aktualisieren** und aktualisieren Sie das Profil in sing-box.
- **Nach dem Tippen öffnet sich nichts.** Installieren Sie zuerst die App und tippen Sie dann erneut auf die Taste.
- **Die Seite lädt die Liste nicht.** Klappen Sie unten auf der Seite den Abschnitt **Taste ohne Funktion?** auf und kopieren Sie die Profiladresse selbst in die App.
- **Die App behält alte Server.** Öffnen Sie in sing-box das Profil und aktivieren Sie **Auto Update**.

Diese Adressen gelten nur für das Standardprofil mit allen Ländern. Für ein Land oder das Profil mit zusätzlichen Optionen treffen Sie erst Ihre Auswahl und kopieren dann den Link von der Einrichtungsseite.

Die Profiladresse für sing-box, Karing und Hiddify lautet `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`, die für Clash Mi `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`.

Siehe auch [VPN auf dem iPhone ohne Computer](iphone-without-computer.de.md) · [kostenlose iPhone-Apps](iphone-apps.de.md).

Zum Beenden schalten Sie das VPN in sing-box aus. Verbindet es sich erneut, deaktivieren Sie in den VPN-Einstellungen **Bei Bedarf verbinden**.

[Proxy Workbench zum Home-Bildschirm hinzufügen](iphone-home-screen.de.md) · [Ohne Apps und App Store](iphone-built-in-vpn.de.md) · [Telegram](iphone-telegram.de.md)

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
