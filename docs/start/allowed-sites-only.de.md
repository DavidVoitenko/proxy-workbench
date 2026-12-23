---
layout: guide
lang: de
title: "Nur wenige erlaubte Webseiten lassen sich öffnen"
description: "Finden Sie heraus, ob Ihr Netz eine Liste erlaubter Webseiten hat und was Sie dann tun können."
entrance: open
order: 9
---

# Nur wenige erlaubte Webseiten lassen sich öffnen

[English](allowed-sites-only.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Sie brauchen eine neuere Version als 3.3.3.** Die Nummer steht ganz unten auf der Seite der App. Gibt es in der [Liste der Versionen](https://github.com/DavidVoitenko/proxy-workbench/releases) nichts Neueres, sind diese Knöpfe noch nicht in der App.
<!-- {% endcomment %} -->

In manchen Mobilfunknetzen öffnen sich nur Webseiten, die auf einer Liste erlaubter Seiten stehen: Behörden, Banken, ein paar große Firmen. Alles andere antwortet nicht, auch gewöhnliche Schlüssel nicht.

**Niemand kann garantieren, dass Sie aus so einem Netz herauskommen, auch diese App nicht.** Es kommt auf eines an: ob das Netz die Adresse des **Eingangsservers** durchlässt. Das ist der erste Server, zu dem Ihre Verbindung geht. Die Antwort hängt vom Netzbetreiber und von der Region ab und kann sich innerhalb eines Tages ändern.

**Diesen Knopf brauchen Sie: Prüfen, ob hier nur erlaubte Webseiten laden**

## Was Sie zuerst prüfen

1. Schalten Sie am Handy das WLAN und jedes VPN aus. Schalten Sie dann in den Einstellungen den Hotspot ein (beim iPhone heißt er **Persönlicher Hotspot**). Wählen Sie am Computer Ihr Handy in der Liste der WLAN-Netze aus. Der Computer nutzt jetzt das mobile Internet.
2. Wählen Sie in Proxy Workbench **Offenes Internet** und klicken Sie auf **Warum öffnet sich diese Website nicht?**
3. Klicken Sie auf **Prüfen, ob hier nur erlaubte Webseiten laden** und lesen Sie die Antwort.

<!-- screenshot: ../assets/screenshots/open/allowed-check.png | alt: Die Antwort auf die Frage, ob es eine Liste erlaubter Webseiten gibt -->

- **„Dieses Netz hat keine Liste erlaubter Seiten.“** Ein [gewöhnlicher Schlüssel](i-have-a-key.de.md) genügt.
- **„In diesem Netz laden gerade nur erlaubte Webseiten.“** Versuchen Sie es zuerst in einem anderen Netz. Im Internet zu Hause gibt es so eine Liste oft nicht. Sie haben kein anderes Netz? Bitten Sie die Person, von der Sie den Schlüssel haben, um einen, der für solche Listen gemacht ist.

Sie haben keinen Computer? Wenn sich am Handy Ihre Bank öffnet, `wikipedia.org` und `github.com` aber nicht, sieht das nach einer solchen Liste aus.

## Bevor Sie für einen eigenen Eingangsserver bezahlen

- **Was es kostet.** Sie bezahlen zwei Server, einen im Ausland und einen im eigenen Land. Auch jede Adresse, die nicht durchkommt, kostet Geld. Mieten Sie stundenweise und setzen Sie sich eine Grenze.
- **Wer dann weiß, wer Sie sind.** Die Firma im Land, die den Server vermietet, weiß, wer ihn mietet, und kann es den Behörden sagen. Die App kann das nicht verbergen. In Russland sind diese Firmen seit Dezember 2023 [verpflichtet, ihre Kunden zu identifizieren](https://legalacts.ru/doc/postanovlenie-pravitelstva-rf-ot-29112023-n-2011-ob-utverzhdenii/).
- **Die Chancen sind vielleicht kleiner als früher.** Im Januar 2026 [berichtete die Presse](https://kod.ru/vpn-fail-bely-spisok), dass viele solcher Server nicht mehr funktionieren. Der Grund wurde nicht offiziell bestätigt.

Sie möchten es trotzdem versuchen? Dann lesen Sie weiter unter [Ein eigener Eingangsserver](own-entry-server.de.md).

## Wenn es nicht geklappt hat

- **Die Prüfung gibt keine klare Antwort.** Warten Sie ein paar Minuten und versuchen Sie es noch einmal. Die Beschränkungen kommen und gehen.
- **Gestern ging es noch.** Die Liste ändert sich. Prüfen Sie noch einmal und probieren Sie auch das andere Netz wieder aus.
- **Sie möchten nur anrufen oder schreiben.** Normale Anrufe und SMS brauchen kein Internet.

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
