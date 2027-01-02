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

Viele Mehrspielerserver sperren bekannte VPN- und Proxy-Adressen, um Bots und die Umgehung von Sperren zu verhindern. Die [Minecraft-Hilfe](https://help.minecraft.net/hc/en-us) empfiehlt bei Mehrspielerproblemen ebenfalls, VPNs, Proxys, Firewalls, NAT und Ports zu prüfen. Machen Sie nur dann eine Ausnahme, wenn Sie damit einverstanden sind, dass der Spielserver Ihre IP-Adresse sieht. Andere Programme, die dieselbe Java-Datei nutzen, laufen dann möglicherweise ebenfalls am VPN vorbei.

## Am Computer

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Noch keine App? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Klicken Sie auf **Alle Wege und Einstellungen**, dann auf **Wählen, welche Seiten über die Verbindung gehen**.
3. Klicken Sie unter Windows oder Linux bei **Programme ohne VPN** auf **Programm auswählen** und fügen Sie sowohl den Minecraft Launcher als auch die gestartete Spiel- oder Java-Datei hinzu (siehe [Ein Programm über das VPN leiten](one-program.de.md)).
4. Hat Ihr Mac keine Programmauswahl, wählen Sie **Alle außer** und geben Sie den Domainnamen des Servers ein. Das deckt auch seine Subdomains ab.
5. Klicken Sie auf **Speichern**, starten Sie Minecraft neu und betreten Sie den Server erneut.

## Auf einem Android-Handy

1. Öffnen Sie [Workbench VPN](phone-android.de.md) und tippen Sie auf **Mehr**, dann auf **Apps über VPN**.
2. Wählen Sie **Alle Apps außer den ausgewählten** und schalten Sie Minecraft aus. Der Spielserver sieht dann Ihre Adresse. Wenn Android Verbindungen ohne VPN blockiert, hat das Spiel keinen Internetzugang.
3. Gehen Sie zurück, tippen Sie auf **Jetzt neu verbinden**, falls die App danach fragt, und starten Sie Minecraft neu.

Am Computer pausiert die Ausnahmeliste, solange **Meine Adresse immer verbergen** eingeschaltet ist. Halten Sie sich immer an die Regeln des jeweiligen Servers zu VPNs und Proxys.

## Wenn es nicht geklappt hat

- Der Server lehnt Sie weiterhin ab. Prüfen Sie, ob Sie die vom Launcher genutzte Java-Datei hinzugefügt haben.
- Minecraft selbst ist in Ihrem Netz gesperrt. Lassen Sie das VPN an, schalten Sie **Ganzer Computer** ein und probieren Sie **Anderer Server** oder [Ihren eigenen Proxy](own-proxy.de.md) aus, statt das Spiel auszuschließen.
- Andere Mehrspielerfehler. Prüfen Sie, ob Ihre Spielversion zum Server passt, und schauen Sie in der [Minecraft-Hilfe](https://help.minecraft.net/hc/en-us) nach Tipps zu Konto oder Firewall.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
