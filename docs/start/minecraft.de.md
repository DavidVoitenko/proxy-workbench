---
layout: guide
lang: de
title: "Minecraft-Server lehnt VPN oder Proxy ab"
description: "Lassen Sie Minecraft direkt laufen, während andere Apps auf Computer oder Android im VPN bleiben."
entrance: open
order: 23
---

# Minecraft-Server lehnt VPN oder Proxy ab

[English](minecraft.md)

Ein Minecraft-Mehrspielerserver lehnt Ihre Verbindung ab, während ein VPN oder Proxy eingeschaltet ist.

Viele Mehrspielerserver sperren bekannte VPN- und Proxy-Adressen gegen Bots und Bann-Umgehung. Die [Minecraft-Hilfe](https://help.minecraft.net/hc/en-us) empfiehlt bei Mehrspielerproblemen ebenfalls, VPNs, Proxys, Firewalls, NAT und Ports zu prüfen. Machen Sie nur dann eine Ausnahme, wenn Sie dem Spielserver Ihre IP-Adresse zeigen möchten. Andere Programme mit derselben Java-Datei gehen womöglich ebenfalls am VPN vorbei.

## Am Computer

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Noch keine App? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Drücken Sie **Alle Wege und Einstellungen**, dann **Wählen, welche Seiten über die Verbindung gehen**.
3. Drücken Sie unter Windows oder Linux bei **Programme ohne VPN** auf **Programm auswählen** und fügen Sie sowohl den Minecraft Launcher als auch die gestartete Spiel- oder Java-Datei hinzu (siehe [Ein Programm über das VPN leiten](one-program.de.md)).
4. Hat Ihr Mac keine Programmauswahl, wählen Sie **Alle außer** und geben den Domainnamen des Servers ein. Das deckt auch seine Subdomains ab.
5. Drücken Sie **Speichern**, starten Sie Minecraft neu und betreten Sie den Server erneut.

## Auf einem Android-Handy

1. Öffnen Sie [Workbench VPN](phone-android.de.md) und tippen Sie auf **Mehr**, dann auf **Apps über VPN**.
2. Schalten Sie Minecraft aus, damit es direkt läuft, während andere Apps im VPN bleiben.
3. Schließen Sie Minecraft und öffnen Sie es neu.

Am Computer pausiert die Ausnahmeliste, solange **Meine Adresse immer verbergen** eingeschaltet ist. Halten Sie sich stets an die Regeln jedes Servers zu VPNs und Proxys.

## Wenn es nicht geklappt hat

- Der Server lehnt Sie weiter ab. Prüfen Sie, ob Sie die vom Launcher genutzte Java-Datei hinzugefügt haben.
- Minecraft selbst ist in Ihrem Netz gesperrt. Lassen Sie das VPN an, schalten Sie **Ganzer Computer** ein und testen Sie **Anderer Server** oder [Ihren eigenen Proxy](own-proxy.de.md), statt das Spiel auszuschließen.
- Andere Mehrspielerfehler. Prüfen Sie, ob Ihre Spielversion zum Server passt, und sehen Sie in der [Minecraft-Hilfe](https://help.minecraft.net/hc/en-us) nach Tipps zu Konto oder Firewall.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
