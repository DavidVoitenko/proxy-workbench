---
layout: guide
lang: de
title: "Es öffnen sich nur erlaubte Websites"
description: "Finden Sie heraus, ob Ihr Netz nur bestimmte Websites durchlässt und was Sie noch versuchen können."
entrance: both
order: 3
---

# Es öffnen sich nur erlaubte Websites

[English](allowed-sites-only.md)

In manchen Netzen öffnen sich nur Websites aus einer genehmigten Liste, zum Beispiel von Banken, Behörden und einigen großen Firmen. Andere Seiten bleiben stumm. Auch gewöhnliche Server sind nicht erreichbar. Das kommt besonders häufig in Mobilfunknetzen vor.

**Niemand kann versprechen, dass Sie aus so einem Netz herauskommen. Auch diese App nicht.** Es hängt vom Anbieter und von der Region ab und kann sich innerhalb eines Tages ändern.

Wenn bis auf wenige Seiten alles gesperrt ist, kommt niemand heraus.

**Diesen Knopf brauchen Sie: Prüfen, ob hier nur erlaubte Webseiten laden**

## Auf einem Android-Handy

Unsere App [Workbench VPN](phone-android.de.md) prüft das Netz direkt auf dem Handy. Sie brauchen keinen Computer.

1. Schalten Sie das WLAN und jedes andere VPN aus. Das Handy nutzt jetzt das mobile Internet.
2. Öffnen Sie die App und tippen Sie auf **Mehr**, dann auf **Gesperrte Netze**.
3. Tippen Sie auf **Jetzt prüfen**.
4. Lesen Sie die Antwort. Sie bleibt auch auf der Startseite sichtbar.
   - **„Gewöhnliches Netz.“** Tippen Sie auf **Start** und **Verbinden**. Das genügt.
   - **„Hier öffnen sich nur erlaubte Seiten.“** Weiter mit Schritt 5.
   - **Keine eindeutige Antwort.** Prüfen Sie es selbst: Wenn Ihre Bankseite öffnet, `wikipedia.org` und `github.com` aber nicht, fahren Sie mit Schritt 5 fort.
5. Verbinden Sie sich mit einem anderen Netz, zum Beispiel mit dem WLAN zu Hause, und tippen Sie auf **Verbinden**.
6. Sie haben kein anderes Netz? Tippen Sie hier auf **Verbinden**. Die App versucht es mit den Servern, die sie vorher gespeichert hat.

**Im Voraus vorbereiten.** Auf derselben Seite sehen Sie, wie viele Server in der Reserve sind und wann sie erneuert wurde. Mit **Vorbereiten** sammeln Sie sie sofort. Tun Sie das in einem gewöhnlichen Netz. Die App erneuert die Reserve auch selbst: Erlauben Sie kostenlose Server einmal mit **Verstanden, verbinden** und öffnen Sie die App ab und zu im WLAN. Einmal am Tag erneuert sie ihren Vorrat mit bis zu 100 erreichbaren Servern, sofern es Listen für so ein Netz gibt.

## Am Computer

1. Schalten Sie am Handy das WLAN und jedes VPN aus. Schalten Sie dann den Hotspot ein (beim iPhone heißt er **Persönlicher Hotspot**). Verbinden Sie den Computer damit. Er nutzt jetzt das mobile Internet.
2. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Klicken Sie auf **Alle Wege und Einstellungen** und dann auf **Herausfinden, warum sich eine Seite nicht öffnet**.
4. Klicken Sie auf **Prüfen, ob hier nur erlaubte Webseiten laden** und lesen Sie die Antwort.
   - **„Dieses Netz hat keine Liste erlaubter Seiten.“** Eine [Verbindung mit einem Knopf](connect.de.md) genügt.
   - **„In diesem Netz öffnen sich derzeit nur Websites aus einer genehmigten Liste.“** Weiter mit Schritt 5.
   - **Keine eindeutige Antwort.** Bisher kennt die App die zugelassenen Websites aus drei Ländern. In anderen Ländern prüfen Sie es selbst: Wenn Ihre Bankseite öffnet, `wikipedia.org` und `github.com` aber nicht, fahren Sie mit Schritt 5 fort.
5. Verbinden Sie sich mit einem anderen Netz, zum Beispiel mit dem WLAN zu Hause, und klicken Sie auf **Verbinden**. Beim Internet zu Hause gibt es so eine Liste oft nicht.
6. Sie haben kein anderes Netz? Klicken Sie hier auf **Verbinden**. Die App versucht es mit den Servern, die sie vorher gespeichert hat.

<img src="../assets/screenshots/open/allowed-check.webp" alt="Die Antwort auf die Prüfung, ob es eine Liste erlaubter Websites gibt" width="440">

Sie haben ein iPhone und keinen Computer zur Hand? Wenn sich Ihre Bank am Handy öffnet, `wikipedia.org` und `github.com` aber nicht, sieht das nach so einer Liste aus.

## Bereiten Sie sich vor, solange das Internet noch offen ist

In so einem Netz kann nichts mehr heruntergeladen werden. Deshalb speichert die App auf dem Computer Server im Voraus.

1. Klicken Sie einmal auf **Verbinden** und erlauben Sie kostenlose Server mit **Verstanden, verbinden**.
2. Starten Sie die App von Zeit zu Zeit. Einmal am Tag füllt sie den Vorrat mit bis zu 200 erreichbaren Servern auf und speichert sie auf Ihrem Computer.
3. Geben Sie den Vorrat auch jemandem aus Ihrem Umfeld: [Geben Sie die App ohne Internet weiter](without-internet.de.md).

Solange das Netz noch offen ist, weiß niemand, welche dieser Server später durchkommen. Manche funktionieren, manchmal keiner.

## Der letzte Weg: ein eigener Eingangsserver

Sie mieten zwei Server: einen im Ausland und einen im eigenen Land. Das kostet Geld. Auch jede Adresse, die nicht durchkommt, kostet Geld. Der Hosting-Anbieter im eigenen Land weiß, wer den Server mietet, und muss es möglicherweise den Behörden mitteilen. Die Regeln sind von Land zu Land verschieden. Informieren Sie sich zuerst über die Regeln bei Ihnen. [So funktioniert es](own-entry-server.de.md)

## Wenn es nicht geklappt hat

- **Die Prüfung ist nicht eindeutig.** Das ist in den meisten Ländern bisher normal. Prüfen Sie es wie oben selbst. Andernfalls warten Sie ein paar Minuten und versuchen Sie es noch einmal. Die Beschränkungen kommen und gehen.
- **Gestern ging es noch.** Die Liste ändert sich. Versuchen Sie es noch einmal über das andere Netz.
- **Sie möchten nur telefonieren oder schreiben.** Für normale Anrufe und SMS brauchen Sie kein Internet.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
