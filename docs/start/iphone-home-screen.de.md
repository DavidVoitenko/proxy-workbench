---
layout: guide
lang: de
title: "Proxy Workbench auf dem Home-Bildschirm des iPhones"
description: "Symbol in Safari hinzufügen, Länderprofil importieren und per Kurzbefehl verbinden. Prüfen Sie, welches Land Websites sehen, und speichern Sie das Ergebnis offline."
entrance: open
order: 14.06
---

# Proxy Workbench auf dem Home-Bildschirm des iPhones

[English](iphone-home-screen.md)

Öffnen Sie auf dem iPhone oder iPad [Proxy Workbench](https://proxyworkbench.com/my.de.html) in Safari. Tippen Sie auf **Teilen → Zum Home-Bildschirm**. Falls **Als Web-App öffnen** erscheint, lassen Sie die Option aktiviert. Tippen Sie auf **Hinzufügen**. Öffnen Sie die Seite über das neue Symbol, solange Sie online sind.

Wir suchen, prüfen und aktualisieren die Server. Die [App sing-box von SagerNet und weiteren Mitwirkenden](https://github.com/SagerNet/sing-box-for-apple) schaltet das VPN ein. Sie steht unter der [GPL in Version 3 oder höher](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE). Fremde betreiben die kostenlosen Server und können sehen, welche Websites Sie besuchen. Vermeiden Sie Passworteingaben und Onlinebanking.

## Erste Verbindung

1. Tippen Sie auf **Einrichten** und dann auf [**sing-box aus dem App Store installieren**](https://apps.apple.com/app/id6785326793). Überspringen Sie die Installation, wenn Sie die App schon haben.
2. Lassen Sie **Alle Länder** ausgewählt oder tippen Sie auf **Land auswählen**. Tippen Sie auf **Zu sing-box hinzufügen**, dann auf **Öffnen** und bestätigen Sie den Import. Tippen Sie in sing-box auf **Import**, dann auf **Create**.
3. Tippen Sie beim ersten Mal in sing-box auf **Install Network Extension**, dann auf **Erlauben**, und geben Sie Ihren iPhone-Code ein. Wählen Sie das neue Profil und tippen Sie auf ▶︎. Tippen Sie auf der Einrichtungsseite auf **VPN prüfen**.

Möchten Sie für einzelne Websites ein Land wählen oder Werbung blockieren? Lassen Sie in Schritt 2 **Alle Länder** ausgewählt und setzen Sie das Häkchen bei **Profil mit zusätzlichen Optionen**. Standardmäßig ist das Kästchen nicht angekreuzt. Die Seite prüft die Liste auf GitHub. Fehlt das Profil, bleibt das Standardprofil ausgewählt. Entfernen Sie das Häkchen, um zum Standardprofil zurückzukehren. Um die zusätzlichen Optionen in sing-box zu nutzen, öffnen Sie [Groups](iphone-auto-switch.de.md). Haben Sie bereits beide Profile hinzugefügt, wechseln Sie in sing-box zurück zum Standardprofil.

## Mit der großen Taste verbinden

1. Tippen Sie in der App **Kurzbefehle** auf **+** und suchen Sie nach **sing-box**. Fügen Sie **Start sing-box** hinzu und wählen Sie das eben verwendete Profil von Proxy Workbench.
2. Nennen Sie den Kurzbefehl **Proxy Workbench**. Führen Sie ihn in **Kurzbefehle** aus und prüfen Sie die Verbindung in sing-box.
3. Öffnen Sie in unserer Web-App **Mit einem Tippen verbinden** und aktivieren Sie **Meinen Kurzbefehl für Proxy Workbench verwenden**. Die Taste **Verbinden** [führt jetzt diesen Kurzbefehl aus](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios). iOS bittet möglicherweise um Bestätigung. Schalten Sie die Option aus, um **Einrichten** wieder anzuzeigen. Trennen Sie die Verbindung in sing-box.

[Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift) ist für iOS 16 und neuer vorgesehen. Welche Aktionen Sie sehen, hängt von der App- und der iOS-Version ab. Fehlt die Aktion, probieren Sie ab iOS 16.4 Apples Aktion [VPN festlegen](https://support.apple.com/en-us/101583). Wählen Sie **Verbinden** und die VPN-Konfiguration **sing-box**. Steht sie nicht in der Liste, verbinden Sie sich in sing-box. Der Importlink fügt nur ein Profil hinzu.

Für einen Länderwechsel fügen Sie das neue Profil hinzu und wählen es in sing-box aus. Ist im Kurzbefehl ein Profil angegeben, wählen Sie auch dort das neue aus.

## Was das Ergebnis bedeutet

Mit **VPN prüfen** fragen Sie Cloudflare, welches Land es anhand Ihrer IP-Adresse erkennt. Vergleichen Sie es mit Ihrem eigenen Land. Bei einer weiteren Prüfung auf derselben geöffneten Seite werden auch die beiden IP-Adressen verglichen. Das Ergebnis ist ein Hinweis. Ein VPN kann einen Server in Ihrem Land nutzen, und auch ein Proxy kann die Adresse ändern. Nur iOS und sing-box können bestätigen, ob das VPN eingeschaltet ist. Für weitere Details [prüfen Sie die Verbindung](https://proxyworkbench.com/vpn-check.de.html).

Öffnen Sie die Seite über das Symbol und aktivieren Sie im Abschnitt **Zum Home-Bildschirm** die Option **Offline-Kopie behalten**. Warten Sie auf **Offline verfügbar**. Das Gerät speichert die Seite, Ihre Profilwahl, das zuletzt erkannte Land, den Prüfzeitpunkt und die öffentlichen Angaben zur Serveranzahl. Ihre IP-Adresse wird nicht gespeichert. Schalten Sie die Option aus, um die Kopie zu löschen. Safari und die Web-App können getrennte Einstellungen haben. Offline sehen Sie nur das Ergebnis der letzten Prüfung.

## Klappt es nicht?

- **Dasselbe Land?** Der Server steht vielleicht in Ihrem Land. Prüfen Sie Profil und VPN-Schalter in sing-box. Wählen Sie ein anderes Land und tippen Sie erneut auf **VPN prüfen**.
- **Offline?** Verbinden Sie sich mit dem WLAN oder aktivieren Sie mobile Daten und tippen Sie auf **VPN prüfen**.
- **Liste älter als ein Tag?** Tippen Sie auf **Liste aktualisieren** und aktualisieren Sie das Profil in sing-box.

1. Falls der Import fehlschlägt, öffnen Sie den Abschnitt **Klappt es nicht?** und kopieren Sie die Adresse in ein neues Remote-Profil in sing-box. Nennen Sie es **Proxy Workbench**.
2. Falls der Kurzbefehl nicht funktioniert, prüfen Sie seinen Namen und sein Profil. Versuchen Sie, das VPN in sing-box einzuschalten.
3. Aktualisieren Sie die Länderliste und probieren Sie ein anderes Profil. Siehe [VPN auf dem iPhone ohne Computer](iphone-without-computer.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
