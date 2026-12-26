---
layout: guide
lang: de
title: "Kostenloses VPN für Linux ohne Registrierung"
description: "Nutzen Sie Proxy Workbench unter Linux als AppImage, per Einzeilen-Installation oder CLI, mit App-Regeln und Unterstützung für Server ohne Bildschirm."
entrance: open
order: 64
---

# Kostenloses VPN für Linux ohne Registrierung

[English](free-vpn-linux.md)

Proxy Workbench ist ein kostenloses Open-Source-VPN (AGPL-3.0-only) für Linux-Desktops und Server, ohne Konto und ohne Werbung. Nutzen Sie das AppImage, die Installation mit einem Befehl oder die Terminal-CLI, um Ihren Browser, ein einzelnes Programm oder das ganze System umzuleiten.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.de.html">Proxy Workbench herunterladen</a></p>

## So installieren und verbinden Sie sich unter Linux

1. Laden Sie das Linux-AppImage von der [Download-Seite](https://proxyworkbench.com/download.de.html) herunter und prüfen Sie es mit `sha256sum 'FILE'`. Oder installieren Sie es mit einem Befehl: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([Details](connect.de.md#one-command)).
2. Wenn Sie das AppImage direkt nutzen, führen Sie `chmod u+x 'FILE'` aus und starten es. Die App öffnet sich in Ihrem Browser.
3. Wählen Sie links **Internet** und drücken Sie auf **Verbinden**.
4. Lesen Sie den ersten Hinweis zu kostenlosen Servern und wählen Sie **Verstanden, verbinden** oder **Nur ohne fremde Server**.
5. Für Terminal-Werkzeuge und Programme, die den Systemproxy ignorieren, schalten Sie [**Ganzer Computer**](whole-computer.de.md) ein und bestätigen die `polkit`/`pkexec`-Abfrage.

Kostenlose Server werden von Fremden betrieben: Vermeiden Sie darüber Passwörter, Bankgeschäfte und Arbeitsschlüssel ([Wie sicher ist das?](is-it-safe.de.md)). Wenn Sie ein WireGuard-Desktopfenster bevorzugen, lesen Sie [WireGuard unter Linux mit Fenster](wireguard-linux-window.de.md).

## Funktioniert es auch auf einem Linux-Server ohne Bildschirm?

Ja. Ab Kernel 5.12 leitet `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` den ganzen Server über Ihre Adresse und hält den SSH-Port erreichbar. Alle Schritte und die `systemd`-Einrichtung: [Ganzes Linux über eine Adresse leiten](linux-whole-system.de.md).

## Kann ich nur ein einzelnes Linux-Programm über das VPN schicken?

Ja. Wählen Sie in der Desktop-App unter **Wählen, welche Seiten über die Verbindung gehen → Programme** die Option **Nur diese Programme über das VPN** und schalten Sie **Ganzer Computer** ein. Im Terminal übergeben Sie `--device --only-app /path/to/program` ([Details](whole-computer.de.md#nur-bestimmte-programme)).

## Wie deinstalliere ich Proxy Workbench sauber?

Führen Sie `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` aus. So wird die App entfernt, Ihre Daten bleiben erhalten und die Systemproxy-Einstellungen werden vorher wiederhergestellt. Falls etwas manuell bereinigt werden muss, sehen Sie unter [App entfernen](remove-the-app.de.md) nach.

## Wenn es nicht geklappt hat

- **Der Schalter Ganzer Computer fehlt.** Installieren Sie `polkit` (`pkexec` bei manchen Distributionen) und starten Sie die App neu.
- **Ein anderes VPN (WireGuard, Tailscale) ist aktiv.** `--device` überschreibt es nicht; trennen Sie es zuerst oder nutzen Sie den Browser-Modus.
- **Das AppImage startet nicht.** Prüfen Sie `chmod u+x 'FILE'` und ob Ihr System FUSE unterstützt, oder nutzen Sie die Terminal-CLI.
- **Kostenlose Server brechen oft ab.** Für tägliche Server oder Arbeitsrechner ist [Ihr eigener Server](own-server.de.md) stabiler.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
