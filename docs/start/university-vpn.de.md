---
layout: guide
lang: de
title: "Universitäts-VPN und Proxy Workbench zusammen"
description: "Lassen Sie Ihr Campus-VPN für Lernseiten an, während Proxy Workbench andere Websites im Browser öffnet."
entrance: open
order: 38
---

# Universitäts-VPN und Proxy Workbench zusammen

[English](university-vpn.md)

Sie brauchen Ihr Universitäts-VPN für Campus-Portale und Bibliothekszeitschriften und möchten gleichzeitig andere Websites über Proxy Workbench öffnen, ohne dass sich die beiden VPNs gegenseitig stören.

1. Prüfen Sie zuerst die Netzwerkregeln Ihrer Universität ([Darf ich Proxy Workbench bei der Arbeit nutzen?](use-at-work.de.md)). Verbinden Sie Ihr Universitäts-VPN wie gewohnt.
2. Öffnen Sie Proxy Workbench und gehen Sie zu **Internet → Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen**.
3. Wählen Sie **Browser und die meisten Programme** und lassen Sie **Ganzer Computer** ausgeschaltet. So nutzt Proxy Workbench den Systemproxy und lässt den Universitätstunnel unberührt.
4. Wählen Sie **Alle außer**, geben Sie Ihre Universitätsdomains eine pro Zeile ein (Portal, E-Mail, Bibliothek) und klicken Sie auf **Speichern**. Diese Websites gehen direkt über Ihr Universitäts-VPN.
5. Gehen Sie zurück zu **Internet** und klicken Sie auf **Verbinden**. Falls Sie **Ganzer Computer** ausprobiert und einen Konflikt gesehen haben, klicken Sie auf **Nur den Browser verbinden**. Wenn ein Banner vor einem anderen VPN warnt, klicken Sie auf **Arbeitswebsites angeben**, um Ihre Liste zu prüfen.

Lassen Sie **Meine Adresse immer verbergen** ausgeschaltet, solange Sie Website-Ausnahmen nutzen. Wenn es eingeschaltet ist, werden Ausnahmen ignoriert.

Leiten Sie niemals Universitätskonten, Prüfungen oder interne Ressourcen über kostenlose Server fremder Anbieter ([Wie sicher ist das?](is-it-safe.de.md)). Unter Windows und Linux können Sie auch eine Desktop-App unter **Programme ohne VPN** ausschließen ([Ein Programm über das VPN leiten](one-program.de.md)). Auf macOS nutzen Sie die Website-Liste oben.

## Wenn es nicht geklappt hat

- **Das Campus-Portal verlangt eine erneute Anmeldung oder lehnt die Adresse ab.** Fügen Sie alle Subdomains der Universität zu **Alle außer** hinzu, speichern Sie und laden Sie die Seite neu.
- **Ihr Universitäts-VPN blockiert lokale Proxy-Änderungen.** Fragen Sie den IT-Support Ihrer Universität. Versuchen Sie nicht, verwaltete Netzwerkrichtlinien zu umgehen.
- **Weiterhin ein Konflikt.** Folgen Sie [Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) oder prüfen Sie [Verbunden, aber nichts öffnet sich](connected-but-nothing-opens.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
