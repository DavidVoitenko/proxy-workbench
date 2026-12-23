---
layout: guide
lang: de
title: "Ein iPhone verbinden"
description: "Bringen Sie einen Schlüssel vom Computer auf das iPhone. Dafür scannen Sie nur einen Code."
entrance: open
order: 6
---

# Ein iPhone verbinden

[English](phone-iphone.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Sie brauchen eine neuere Version als 3.3.3.** Die Nummer steht ganz unten auf der Seite der App. Gibt es in der [Liste der Versionen](https://github.com/DavidVoitenko/proxy-workbench/releases) nichts Neueres, sind diese Knöpfe noch nicht in der App.
<!-- {% endcomment %} -->

**Ohne [einen Schlüssel](i-have-a-key.de.md) lässt sich ein iPhone nicht verbinden.** Proxy Workbench hat keine eigene App für das iPhone. Ihr Computer zeigt einen Code, und eine App aus dem App Store liest ihn ein. Danach funktioniert das Handy ohne den Computer.

**Diesen Knopf brauchen Sie: QR-Code zeigen**

## So geht es

1. Installieren Sie auf dem iPhone eine App aus [der Liste unten](#welche-app-sie-installieren). Vergleichen Sie den Namen des Entwicklers: Es gibt Apps, die fast genauso heißen oder aussehen.
2. Öffnen Sie auf dem Computer Proxy Workbench. Wählen Sie **Offenes Internet**, dann **Handy und andere Menschen** und **Handy verbinden**.
3. Wählen Sie bei **App auf dem Handy** dieselbe App aus der iPhone-Liste. Wählen Sie bei **Schlüssel** Ihren Schlüssel.
4. Klicken Sie auf **QR-Code zeigen**. Ein schwarz-weißes Quadrat erscheint.
5. Öffnen Sie die App auf dem Handy, tippen Sie auf das Pluszeichen und wählen Sie das Scannen eines Codes. Halten Sie die Kamera auf das Quadrat.
6. Schalten Sie in dieser App die Verbindung ein. Das iPhone fragt, ob die App eine VPN-Konfiguration hinzufügen darf. Erlauben Sie es.
7. Öffnen Sie die Website, die sich vorher nicht öffnen ließ.

<!-- screenshot: ../assets/screenshots/open/phone-qr.png | alt: Der Computer zeigt einen QR-Code mit einem Schlüssel für das Handy -->

## Welche App Sie installieren

- **Hiddify Proxy & VPN**, Entwickler Holistic Resilience. Kostenlos, scannt den Code.
- **Happ - Proxy Utility**, Entwickler Flyfrog LLC. Kostenlos, scannt den Code.
- **Streisand**, Entwickler ARCADIA ODYSSEY INC. Kostenlos, scannt den Code.
- **Shadowrocket**, Entwickler Shadow Launch Technology Limited. $2.99, scannt den Code. Auch im russischen App Store.
- **Karing**, Entwickler Supernova Nebula LLC. Kostenlos, hier fügen Sie den Schlüssel ein. Auch im russischen App Store.

So stand es am 22. Dezember 2026 im amerikanischen und im russischen App Store. Der Preis ist der amerikanische.

> Der Code ist Ihr Schlüssel. Zeigen Sie ihn keinen Fremden und veröffentlichen Sie kein Bild davon. Diese Apps stammen von anderen Entwicklern, und dieses Projekt hat keinen Einfluss darauf.

## Wenn es nicht geklappt hat

- **Es gibt keinen Code.** Für Karing zeigt der Computer keinen an. Schicken Sie den Schlüssel an sich selbst, zum Beispiel per E-Mail, und kopieren Sie ihn auf dem iPhone. Öffnen Sie in Karing die Einstellungen, legen Sie eine neue Konfiguration an, fügen Sie den Schlüssel ein, gehen Sie zurück und verbinden Sie sich.
- **Sie haben keinen Computer.** Kopieren Sie den Schlüssel auf dem iPhone und fügen Sie ihn auf dieselbe Weise in eine dieser Apps ein.
- **Der App Store hat diese App nicht.** Nehmen Sie eine andere aus der Liste.
- **Eine kostenlose App will sofort Geld.** Wahrscheinlich ist es die falsche. Vergleichen Sie den Entwickler.
- **„Von dieser App nicht unterstützte Schlüssel“.** Wählen Sie eine andere App oder einen anderen Schlüssel.
- **Das Handy verbindet sich, aber Webseiten öffnen sich nicht.** Versuchen Sie einen anderen Schlüssel. Wenn sich nur Banken und Behörden öffnen, lesen Sie [Nur wenige erlaubte Webseiten lassen sich öffnen](allowed-sites-only.de.md).

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
