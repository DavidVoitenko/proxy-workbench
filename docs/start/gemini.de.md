---
layout: guide
lang: de
title: "Gemini ist trotz VPN nicht verfügbar"
description: "Prüfen Sie Schritt für Schritt die Serveradresse, die Browser-Cookies und das Land Ihres Google-Kontos."
entrance: open
order: 28
---

# Gemini ist trotz VPN nicht verfügbar

[English](gemini.md)

Google Gemini meldet, dass es in Ihrem Land nicht unterstützt wird, oder öffnet sich auch mit verbundenem VPN nicht.

## Was Sie Schritt für Schritt prüfen

1. Öffnen Sie am Computer **Alle Wege und Einstellungen**, dann **Für KI-Dienste: ChatGPT, Claude, Gemini**, wählen Sie Gemini aus und klicken Sie auf **Weg finden und verbinden** ([ChatGPT und andere KI-Dienste](ai-services.de.md)). Öffnen Sie auf Android **Mehr** → **Für KI-Dienste** und wählen Sie Gemini.
2. Prüfen Sie auf der [Seite zur Verbindungsprüfung](https://proxyworkbench.com/vpn-check.de.html), welches Land Websites sehen, und vergleichen Sie es mit Googles Liste der [unterstützten Gemini-Länder](https://support.google.com/gemini/answer/13594961).
3. Öffnen Sie `gemini.google.com` in einem neuen privaten Fenster, um ohne gespeicherte Cookies zu testen.
4. Prüfen Sie das Land, die Altersvorgaben und das Zahlungsprofil Ihres Google-Kontos. Google prüft nicht nur Ihre IP-Adresse, sondern auch die Kontozuordnung sowie Regeln für Arbeit, Schule oder Family Link. Wenn Sie dauerhaft umgezogen sind und das eingetragene Land falsch ist, sehen Sie sich [Googles Formular zur Länderzuordnung](https://policies.google.com/country-association-form) an.
5. Wenn Sie die Gemini-App auf dem Handy nutzen, beachten Sie, dass sich deren Liste unterstützter Länder von der Web-App unterscheiden kann und auch von Ihrem Google-Play-Land abhängt.

Kostenlose öffentliche Server werden von Google oft gesperrt oder zur Überprüfung markiert. Geben Sie Ihr Google-Passwort nicht über Server von Fremden ein ([Wie sicher ist das?](is-it-safe.de.md)). Nutzen Sie für regelmäßiges Anmelden [Ihren eigenen Server](own-server.de.md) oder [Ihren eigenen Proxy](own-proxy.de.md).

## Wenn es nicht geklappt hat

- Der Server wird abgelehnt. Probieren Sie **Anderer Server** oder wählen Sie unter **Für KI-Dienste** ein anderes Land.
- Firmen-, Schul- oder verwaltetes Konto. Eine Administration kann Gemini unabhängig von Ihrem Standort oder VPN deaktivieren.
- Google verlangt den Nachweis, dass Sie ein Mensch sind. Lösen Sie die Prüfung selbst im Browser. Proxy Workbench übernimmt das nie für Sie.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
