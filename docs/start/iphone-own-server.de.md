---
layout: guide
lang: de
title: "Eigener IKEv2-Server für Apple-Geräte"
description: "Richten Sie strongSwan IKEv2 auf Ihrem Linux-Server ein und installieren Sie ein fertiges .mobileconfig-VPN-Profil ohne zusätzliche Apps."
entrance: open
order: 14.95
---

# Eigener IKEv2-Server für Apple-Geräte

[English](iphone-own-server.md)

Sie möchten auf Ihrem iPhone, iPad, Mac oder Apple TV ein VPN nur über Apples integrierte **Einstellungen → VPN** nutzen, ohne eine App aus dem App Store zu installieren. Ein einziger Befehl richtet strongSwan IKEv2 aus den Systempaketen auf Ihrem eigenen Debian- oder Ubuntu-Server ein und erstellt eine `.mobileconfig`-Profildatei.

- **Was Sie brauchen:** einen günstigen Linux-Server (Debian oder Ubuntu mit systemd), Zugang per SSH-Schlüssel sowie geöffnete UDP-Ports 500 und 4500 im Kundenbereich Ihres Hosters. Wenn Sie ein Let's-Encrypt-Zertifikat möchten, zeigen Sie zusätzlich mit einer Domain auf den Server und öffnen Sie TCP-Port 80.
- **Zwei Zertifikatsoptionen:** `--cert ca` erstellt eine eigene Zertifizierungsstelle auf Ihrem Computer (ihr privater Schlüssel verlässt Ihren Computer nie) und funktioniert mit einer einfachen IP-Adresse oder Domain. `--cert letsencrypt --domain vpn.example.org` holt ein öffentliches Let's-Encrypt-Zertifikat und richtet die automatische Erneuerung ein.
- **Ehrliche Grenze:** IKEv2 tarnt den Datenverkehr nicht. In Netzen, die VPN-Protokolle (UDP 500/4500) blockieren, bleibt es vielleicht bei „Verbinden“ stehen oder bricht ab. Nutzen Sie dann stattdessen einen getarnten Server: siehe [Ihr iPhone: ein Weg, der passt](iphone.de.md) und [Integriertes iPhone-VPN](iphone-built-in-vpn.de.md).

## 1. Vorschau und Installation des Servers

Prüfen Sie zuerst den Host-Schlüssel des Servers und vergleichen Sie den Fingerabdruck mit dem im Kundenbereich Ihres Hosters:

```sh
proxy-workbench unblock server host-key SERVER_IP
```

Lassen Sie sich alle geplanten Änderungen anzeigen, ohne den Server zu verändern:

```sh
proxy-workbench unblock ikev2 preview --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..."
```

Installieren Sie strongSwan und speichern Sie Ihr erstes `.mobileconfig`-Profil (der Befehl fragt vor jeder Änderung nach):

```sh
proxy-workbench unblock ikev2 install --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..." --output iphone.mobileconfig
```

Für Let's Encrypt ergänzen Sie `--cert letsencrypt --domain vpn.example.org`.

Jedes Profil leitet den gesamten Datenverkehr durch Ihr VPN (`IncludeAllNetworks`, wobei lokale Geräte zu Hause erreichbar bleiben) und schaltet sich bei Bedarf automatisch ein. Ergänzen Sie `--except-wifi "Home"`, um Ihr Heim-WLAN auszunehmen, oder `--no-always` für rein manuelle Verbindungen.

## 2. Profil auf Apple-Geräten installieren

Um das Profil im lokalen WLAN als QR-Code zu übertragen, führen Sie Folgendes aus:

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

- **iPhone und iPad:** öffnen Sie den Link in **Safari** (andere Browser speichern die Datei nur), tippen auf **Erlauben** und öffnen innerhalb von 8 Minuten **Einstellungen → Profil geladen → Installieren** ([Apple](https://support.apple.com/102400)). Schalten Sie das VPN unter **Einstellungen → VPN** ein.
- **Mac:** öffnen Sie die `.mobileconfig`-Datei, gehen Sie zu **Systemeinstellungen → Allgemein → Geräteverwaltung** und installieren Sie sie. Schalten Sie das VPN unter **Systemeinstellungen → Netzwerk → VPN** ein.
- **Apple TV:** tvOS hat keinen Browser zum direkten Herunterladen von Profilen. Installieren Sie die `.mobileconfig`-Datei mit Apple Configurator oder über eine MDM-Profiladresse und schalten Sie das VPN dann unter **Einstellungen → Allgemein → Netzwerk → VPN** ein.

## 3. Gerät hinzufügen oder sperren

Jedes Gerät bekommt einen eigenen Benutzernamen und ein eigenes Passwort, sodass der Verlust eines Telefons die anderen nicht betrifft:

```sh
proxy-workbench unblock ikev2 add iPad --platform ipad --output ipad.mobileconfig
proxy-workbench unblock ikev2 devices
proxy-workbench unblock ikev2 revoke iPad
```

Durch das Sperren wird der Server aktualisiert und nur die aktive Sitzung dieses einen Geräts sofort getrennt. (Für ein anderes Gerät ersetzen Sie den Namen, zum Beispiel `iPhone`.)

## 4. Prüfen oder vollständig entfernen

Prüfen Sie, ob strongSwan läuft und auf UDP 500 und 4500 lauscht:

```sh
proxy-workbench unblock ikev2 status
```

Entfernen Sie die Konfiguration, Firewall- und NAT-Regeln, stellen Sie die Weiterleitung wieder her und deinstallieren Sie nur die Pakete, die durch diesen Befehl hinzugefügt wurden:

```sh
proxy-workbench unblock ikev2 remove
```

Öffnen Sie auf jedem Apple-Gerät **Einstellungen → Allgemein → VPN und Geräteverwaltung** und tippen Sie auf **Profil entfernen**.

## Wenn es nicht geklappt hat

- **Das VPN bleibt bei „Verbinden“ stehen.** Prüfen Sie, ob die UDP-Ports 500 und 4500 im Kundenbereich Ihres Hosters offen sind. Filtert das Netz IKEv2, wechseln Sie zu einem getarnten Protokoll in [Ihr iPhone: ein Weg, der passt](iphone.de.md).
- **Let's Encrypt schlägt fehl.** Prüfen Sie, ob Ihre Domain auf die IP-Adresse des Servers zeigt und TCP-Port 80 frei und offen ist. Nutzen Sie andernfalls `--cert ca`.
- **Das geladene Profil ist verschwunden.** Laden Sie es in **Safari** und öffnen Sie innerhalb von 8 Minuten **Einstellungen → Profil geladen**.

[Integriertes iPhone-VPN: was es kann und was nicht](iphone-built-in-vpn.de.md) · [VPN auf dem iPhone mit automatischem Serverwechsel](iphone-auto-switch.de.md)

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
