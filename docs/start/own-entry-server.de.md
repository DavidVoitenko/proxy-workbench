---
layout: guide
lang: de
title: "Ein eigener Eingangsserver für Netze mit erlaubten Webseiten"
description: "Prüfen Sie eine Adresse, bevor Sie mehr bezahlen. Verbinden Sie dann zwei Server zu einem Zugang."
entrance: expert
order: 32
---

# Ein eigener Eingangsserver für Netze mit erlaubten Webseiten

[English](own-entry-server.md)

Lesen Sie zuerst [Es öffnen sich nur erlaubte Webseiten](allowed-sites-only.de.md). Dort erfahren Sie, was das kostet, wer Sie erkennen kann und warum niemand den Erfolg versprechen kann.

Bisher kennt die App nur die erlaubten Webseiten eines Landes und braucht sie für diesen Weg. Anderswo liefert die erste Prüfung kein klares Ergebnis.

Sie brauchen [einen eigenen Server im Ausland](own-server.de.md) und Geld für einen zweiten Server im eigenen Land: den Eingangsserver. Bevor Sie weitermachen, prüft die App, ob das Netz seine Adresse durchlässt.

**Diesen Knopf brauchen Sie: Von diesem Computer prüfen**

## So geht es

Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). Klicken Sie auf **Alle Wege und Einstellungen → Herausfinden, warum sich eine Seite nicht öffnet**, dann auf **Hier öffnen sich nur wenige Webseiten**. Die App führt Sie durch sieben Schritte.

1. **Netz prüfen.** Schalten Sie jedes VPN aus und verbinden Sie den Computer mit dem [Hotspot Ihres Handys](allowed-sites-only.de.md#am-computer). Klicken Sie auf **Von diesem Computer prüfen**.
2. **Server im Ausland.** Wählen Sie Ihren Server im Ausland aus und klicken Sie auf **Weiter**.
3. **Auf wessen Namen der Server läuft.** Lesen Sie den Hinweis. Machen Sie nur weiter, wenn Sie einverstanden sind: Aktivieren Sie **Ich verstehe, dass der Anbieter weiß, wer ich bin** und klicken Sie auf **Weiter**.
4. **Server im Land mieten.** Bestellen Sie den günstigsten Server mit stundenweiser Abrechnung. Die App zeigt eine Zeile, die mit `ssh-ed25519` beginnt. Fügen Sie sie dort ein, wo bei der Bestellung nach einem SSH-Schlüssel gefragt wird. Geben Sie die Adresse des neuen Servers ein und klicken Sie auf **Weiter**.
5. **Seine Adresse prüfen.** Verbinden Sie sich wieder über den Hotspot und klicken Sie auf **Von diesem Computer prüfen**. Diese Prüfung entscheidet.
   - **Die Adresse ist erreichbar.** Weiter mit Schritt 6.
   - **Sie ist nicht erreichbar.** Bestellen Sie zuerst eine neue Adresse und löschen Sie erst danach den alten Server. Sonst bekommen Sie vielleicht dieselbe Adresse noch einmal. Geben Sie die neue Adresse ein und klicken Sie auf **Andere Adresse nehmen**.
6. **Server einrichten.** Verbinden Sie den Computer mit seinem üblichen Internet und klicken Sie auf **Einrichtung beginnen**. Vergleichen Sie den Fingerabdruck mit dem auf der Hosting-Seite. Sind sie gleich? Klicken Sie auf **Sie sind gleich**, lesen Sie die Liste der Änderungen und klicken Sie auf **Server einrichten**.
7. **Beide Server zusammen prüfen.** Wechseln Sie zurück zum Hotspot und klicken Sie auf **Von diesem Computer prüfen**. Sobald **Alles funktioniert** angezeigt wird, klicken Sie auf **Verbinden**.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: Die App zeigt, ob das Netz die Adresse des Eingangsservers durchlässt -->

**Gut zu wissen.** Legen Sie vorher fest, wie viel Geld Sie höchstens verlieren möchten. Die App zählt Ihre Ausgaben zusammen, damit Sie sehen, wie viel Sie bereits bezahlt haben.

## Wenn es nicht geklappt hat

- **Drei Adressen hintereinander kamen nicht durch.** Klicken Sie auf **Anderer Anbieter** oder hören Sie hier auf. Weitere Versuche am selben Ort helfen selten.
- **Sie können nicht von diesem Computer aus prüfen.** Mit **Jemanden vor Ort bitten** erstellt die App einen Link. Die Person öffnet ihn in ihrer App und schickt Ihnen die Antwort.
- **Es ging erst und dann nicht mehr.** Öffnen Sie denselben Bereich und prüfen Sie erneut. Die App sagt, welcher der beiden Server nicht antwortet.
- **Sie möchten aufhören.** Löschen Sie beide Server auf den Hosting-Seiten, sonst bezahlen Sie weiter.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
