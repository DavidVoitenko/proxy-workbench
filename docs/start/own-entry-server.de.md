---
layout: guide
lang: de
title: "Ein eigener Eingangsserver für ein Netz mit erlaubten Webseiten"
description: "Testen Sie eine Adresse, bevor Sie mehr Geld ausgeben, und verbinden Sie dann zwei Server zu einem Weg nach draußen."
entrance: open
order: 10
---

# Ein eigener Eingangsserver für ein Netz mit erlaubten Webseiten

[English](own-entry-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Sie brauchen eine neuere Version als 3.3.3.** Die Nummer steht ganz unten auf der Seite der App. Gibt es in der [Liste der Versionen](https://github.com/DavidVoitenko/proxy-workbench/releases) nichts Neueres, sind diese Knöpfe noch nicht in der App.
<!-- {% endcomment %} -->

Lesen Sie zuerst [Nur wenige erlaubte Webseiten lassen sich öffnen](allowed-sites-only.de.md). Dort steht, was das kostet, wer dann weiß, wer Sie sind, und warum niemand das Ergebnis garantieren kann.

Sie brauchen [einen Schlüssel für einen Server im Ausland](own-server.de.md) und Geld für einen zweiten Server im eigenen Land. Bevor Sie weitermachen, prüft die App, ob das Netz dessen Adresse durchlässt.

**Diesen Knopf brauchen Sie: Von diesem Computer prüfen**

## So geht es

Wählen Sie **Offenes Internet**, dann **Warum öffnet sich diese Website nicht?** und **Hier öffnen sich nur wenige Webseiten**. Die App führt Sie durch sieben Schritte.

1. **Netz prüfen.** Schalten Sie jedes VPN aus und verbinden Sie den Computer mit dem [Hotspot Ihres Handys](allowed-sites-only.de.md#was-sie-zuerst-prüfen). Klicken Sie auf **Von diesem Computer prüfen**.
2. **Server im Ausland.** Wählen Sie den Schlüssel für Ihren Server im Ausland und klicken Sie auf **Weiter**.
3. **Auf wessen Namen der Server läuft.** Lesen Sie die Warnung. Machen Sie nur weiter, wenn Sie damit einverstanden sind: Setzen Sie das Häkchen bei **Ich verstehe, dass der Anbieter weiß, wer ich bin** und klicken Sie auf **Weiter**.
4. **Server im Land mieten.** Bestellen Sie den billigsten und bezahlen Sie stundenweise. Die App zeigt eine Zeile, die mit `ssh-ed25519` beginnt: Fügen Sie sie dort ein, wo bei der Bestellung nach einem SSH-Schlüssel gefragt wird. Geben Sie in der App die Adresse des neuen Servers und den bezahlten Betrag ein und klicken Sie dann auf **Weiter**.
5. **Seine Adresse prüfen.** Gehen Sie wieder über den Hotspot des Handys ins Internet und klicken Sie auf **Von diesem Computer prüfen**. Diese Prüfung entscheidet.
   - **Die Adresse öffnet sich.** Gehen Sie zu Schritt 6.
   - **Sie öffnet sich nicht.** Bestellen Sie zuerst eine neue Adresse und löschen Sie erst danach den alten Server. Sonst bekommen Sie vielleicht dieselbe noch einmal. Geben Sie dann die neue Adresse ein und klicken Sie auf **Andere Adresse nehmen**.
6. **Server einrichten.** Verbinden Sie den Computer mit seinem gewohnten Internet und klicken Sie auf **Einrichtung beginnen**. Vergleichen Sie den Fingerabdruck mit dem auf der Website des Hosters, also der Firma, die den Server vermietet. Stimmen beide überein? Klicken Sie auf **Sie sind gleich**, lesen Sie die Liste der Änderungen und klicken Sie auf **Server einrichten**.
7. **Beide Server zusammen prüfen.** Gehen Sie zurück zum Hotspot und klicken Sie auf **Von diesem Computer prüfen**. Wenn Sie **Alles funktioniert** sehen, klicken Sie auf **Verbinden**.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: Die App zeigt, ob das Netz die Adresse des Eingangsservers durchlässt -->

Die App zählt zusammen, was Sie bezahlt haben. So sehen Sie, wie viel Sie schon ausgegeben haben.

## Wenn es nicht geklappt hat

- **Drei Adressen hintereinander sind nicht durchgekommen.** Wählen Sie **Anderer Anbieter** oder hören Sie hier auf. Weitere Versuche beim selben Anbieter helfen selten.
- **Sie können nicht von diesem Computer prüfen.** Der Knopf **Jemanden vor Ort bitten** erstellt einen Link. Die andere Person öffnet ihn in ihrer eigenen App und schickt Ihnen die Antwort.
- **Es hat funktioniert und dann aufgehört.** Öffnen Sie denselben Bereich und prüfen Sie noch einmal. Die App sagt, welcher der beiden Server nicht antwortet.
- **Sie geben auf.** Löschen Sie beide Server auf den Webseiten der Hoster, sonst zahlen Sie weiter.

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
