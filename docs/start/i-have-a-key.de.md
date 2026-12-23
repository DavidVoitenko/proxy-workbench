---
layout: guide
lang: de
title: "Für Erfahrene: eigenen Server verbinden"
description: "Fügen Sie den Link Ihres eigenen Servers ein, etwa VLESS, Shadowsocks oder Trojan, und verbinden Sie sich."
entrance: expert
order: 30
---

# Für Erfahrene: eigenen Server verbinden

[English](i-have-a-key.md)

Zum Start brauchen Sie das nicht: [Ein Knopfdruck](connect.de.md) findet selbst kostenlose Server. Haben Sie ein VPN gekauft? Dann nutzen Sie die App dieses VPNs. Diese Seite ist für Menschen, die einen Server betreiben.

Ein Server gibt Ihnen einen Link, der mit `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://` oder `wireguard://` beginnt. Ein Link mit `https://` kann mehrere Server auf einmal enthalten. Haben Sie noch keinen Server? [Die App richtet einen für Sie ein](own-server.de.md).

**Die Taste, die Sie brauchen: Prüfen und verbinden**

## So geht es

1. Kopieren Sie die ganze Zeile, vom ersten bis zum letzten Zeichen.
2. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Drücken Sie **Ich habe einen eigenen Proxy**. Das Eingabefeld nimmt auch Serverlinks an.
4. Fügen Sie die Zeile ein. Die App teilt Ihnen mit, was sie erkannt hat.
5. Drücken Sie **Prüfen und verbinden**. Beim ersten Mal lädt die App außerdem einen fehlenden eigenen Bestandteil herunter. Er ist etwa 20 MB groß.
6. Sobald **Sie sind verbunden** angezeigt wird, öffnen Sie die Webseite, die vorher nicht erreichbar war.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Das Eingabefeld mit einem eingefügten Link und der Taste Prüfen und verbinden" width="440">

**Gut zu wissen.** Der Hosting-Anbieter Ihres Servers sieht, wohin der Datenverkehr geht. Der Link öffnet Ihren Server. Geben Sie ihn nicht weiter.

## Mehrere Server

- Sie können beliebig viele einfügen. Die App nimmt den schnellsten und wechselt, wenn einer ausfällt.
- Ihre eigenen Server werden immer vor kostenlosen verwendet.
- Bei einem `https://`-Link wird auch angezeigt, wie viel Datenvolumen übrig ist und wann es endet, sofern der Server diese Angaben übermittelt.
- Möchten Sie die Server auf ein Handy übertragen? Siehe [Android](phone-android.de.md) und [iPhone](phone-iphone.de.md).

## Wenn es nicht funktioniert

- **Die App erkennt die Zeile nicht.** Ein Teil fehlt. Kopieren Sie sie noch einmal.
- **Sie haben eine Datei oder ein Bild mit einem quadratischen Code erhalten.** Tippen Sie auf einem Android-Handy auf **Mehr**, dann auf **Mein eigener Proxy** und **QR-Code scannen**. Am Computer fügen Sie den Link als Text ein. Eine Datei mit der Endung `.pwopen` öffnet sich an derselben Stelle: Klicken Sie auf **Was passt noch?** und dann auf **Datei öffnen**.
- **Kein Server hat geantwortet.** Der Server ist ausgeschaltet oder wird hier blockiert. Prüfen Sie ihn im Bedienfeld des Hosting-Anbieters oder [richten Sie ihn erneut ein](own-server.de.md).
- **Der Server lehnt Sie ab.** Der Link ist veraltet. Holen Sie sich einen neuen vom Server.
- **Sie haben einen Proxy mit Benutzername und Passwort.** Siehe [Mein eigener Proxy](own-proxy.de.md).

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
