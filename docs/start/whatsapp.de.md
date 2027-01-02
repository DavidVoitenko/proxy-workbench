---
layout: guide
lang: de
title: "WhatsApp: Nachrichten und Anrufe"
description: "Beheben Sie Probleme bei WhatsApp-Anrufen über ein VPN mit UDP oder starten Sie den offiziellen WhatsApp-Chat-Proxy für Nachrichten."
entrance: open
order: 30
---

# WhatsApp: Nachrichten und Anrufe

[English](whatsapp.md)

WhatsApp sendet keine Nachrichten, oder Sprach- und Videoanrufe bleiben beim erneuten Verbinden hängen und brechen ab.

## Anrufe und Nachrichten auf einem Android-Handy

1. Öffnen Sie [Workbench VPN](phone-android.de.md), tippen Sie auf **Wofür: alles** und wählen Sie **Anrufe**, damit die App Server wählt, die UDP mit kurzer, gleichmäßiger Verzögerung durchlassen.
2. Tippen Sie auf **Verbinden** und achten Sie darauf, dass Sie über einen Server verbunden sind und nicht **Ohne Server** angezeigt wird.
3. Wenn Anrufe weiter stocken, öffnen Sie **Mehr** → **Spiele und Anrufe** und tippen Sie auf **Server für Spiele finden**, um die UDP-Antwortzeiten zu vergleichen.

## Anrufe und Nachrichten am Computer

1. Öffnen Sie Proxy Workbench, wählen Sie **Internet**, klicken Sie auf **Verbinden** und schalten Sie **Ganzer Computer** ein ([Festlegen, was durch das VPN läuft](whole-computer.de.md)).
2. WhatsApp-Anrufe brauchen die UDP- und TCP-Ports 3478, 3480 und 3484 ([WhatsApp-Anruf-FAQ](https://faq.whatsapp.com/1318057905455179)). Ein reiner Browser-Proxy überträgt keine Anrufe.

## Proxy für Nachrichten ohne Handy-VPN

1. Ersetzen Sie auf Ihrem Linux-Server mit Docker die Beispieladresse durch dessen private IPv4-Adresse. Nutzen Sie ein vertrauenswürdiges Netz. Jeder, der die TCP-Ports 443 und 587 erreichen kann, kann den Proxy verwenden.

   ```sh
   proxy-workbench chat-proxy whatsapp --host 192.168.40.2 --confirm
   ```

2. Lesen Sie den Plan und geben Sie `yes` ein, um das offizielle Image herunterzuladen und zu starten. Lassen Sie `--confirm` weg, wenn Sie nur eine Vorschau sehen möchten. Speichern Sie den ausgegebenen Befehl mit `--stop`.
3. Scannen Sie den QR-Code auf einem Handy, das den Server erreichen kann. Beim Öffnen des Links kann die Adresse an WhatsApp übergeben werden. Für die manuelle Einrichtung öffnen Sie **Einstellungen → Speicher und Daten → Proxy** ([WhatsApp-Hilfe](https://faq.whatsapp.com/520504143274092)).
4. Um den Proxy zu beenden, schalten Sie ihn auf dem Handy aus und führen Sie den gespeicherten Befehl aus. Für private Einrichtungsdateien und den bisherigen Befehl `whatsapp-proxy` siehe die [Server-Anleitung](../gateway/whatsapp-proxy.md).

Der eingebaute Chat-Proxy von WhatsApp überträgt Text und Medien, aber keine Sprach- oder Videoanrufe. Nachrichten bleiben durch WhatsApp Ende-zu-Ende-verschlüsselt.

## Wenn es nicht geklappt hat

- Anrufe verbinden sich ständig neu. Manche kostenlose Server blockieren oder verwerfen UDP. Klicken Sie auf **Anderer Server** oder wählen Sie ein näher gelegenes Land. Für regelmäßige Anrufe ist [ein eigener Server](own-server.de.md) stabiler.
- WhatsApp Web funktioniert, die Desktop-App nicht. Prüfen Sie, ob **Ganzer Computer** eingeschaltet ist.
- Nach dem Stoppen des Docker-Proxys gehen keine Nachrichten mehr durch. Schalten Sie die Proxy-Einstellung in WhatsApp aus.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
