---
layout: guide
lang: de
title: "Unterwegs über den Heimanschluss surfen"
description: "Unterwegs über den eigenen Heimanschluss surfen – direkt im App-Fenster, über WireGuard oder per Tailscale."
entrance: open
order: 34.3
---

# Unterwegs über den Heimanschluss surfen

[English](home-exit.md)

Wenn Sie unterwegs sind, möchten Sie vielleicht, dass Websites Ihren Heimanschluss sehen statt des Hotel-WLANs. Die [Anleitung zum Heim-Gateway](home-gateway.de.md) gilt für Geräte innerhalb Ihres Heimnetzes. Auf dieser Seite geht es darum, Laptop oder Handy unterwegs über Ihren Heimcomputer ins Internet zu leiten.

Alles hier ist zunächst ausgeschaltet. Sie schalten es erst ein, nachdem Sie die Vorschau geprüft und bestätigt haben.

## Im Fenster der App

Hier sind weder Befehle noch Administratorrechte oder WireGuard nötig. Die App öffnet einen Port am Router, gibt jedem Ihrer Geräte einen eigenen Code und zeigt an, wer verbunden ist.

Sie brauchen einen Heimcomputer, der eingeschaltet bleibt und nicht in den Ruhezustand wechselt, sowie das Handy oder den Laptop, den Sie mitnehmen. Starten Sie zu Hause, bevor Sie abreisen.

1. Öffnen Sie **Internet → Alle Wege und Einstellungen → Für Fortgeschrittene → Unterwegs über das eigene Zuhause ins Internet**.
2. Klicken Sie auf **Mein Heimnetz prüfen**. Die App fragt Ihren Router und den Server `stun.cloudflare.com` nach der Adresse Ihres Zuhauses. Die Prüfung öffnet nichts. Wenn ein VPN für den ganzen Computer eingeschaltet ist, schalten Sie es zuerst aus.
3. Ist Ihr Zuhause von außen erreichbar, geben Sie dem Gerät einen Namen und klicken Sie auf **Anzeigen, was sich ändert**. Die App zeigt die Ports. Klicken Sie danach auf **Einschalten**.
4. Es erscheint ein QR-Code. Scannen Sie ihn auf dem Handy in Workbench VPN oder einer anderen VPN-App, die VLESS unterstützt. Für einen Laptop klicken Sie auf **Einladung kopieren** und fügen sie in Proxy Workbench als eigenen Schlüssel hinzu.
5. Testen Sie die Verbindung vor der Abreise: Schalten Sie am Handy das WLAN aus und verbinden Sie sich über mobiles Internet. Im Fenster erscheint dann „Von außen geprüft“.

Klicken Sie für jedes weitere Gerät auf **Gerät hinzufügen**. Für Ihre eigenen Geräte gibt es weder Daten- noch Zeitlimit. Ein Code funktioniert gleichzeitig von höchstens zwei Adressen aus.

Die Liste zeigt, welche Geräte online sind, wann sie zuletzt verbunden waren und wie viele Daten übertragen wurden. Die App zeigt und speichert nicht, welche Websites Sie öffnen. Wenn Sie ein Handy verlieren, klicken Sie daneben auf **Entfernen**, und sein Code funktioniert sofort nicht mehr. **Ausschalten** trennt alle Geräte und schließt den Port am Router. Die Codes bleiben für das nächste Mal erhalten.

Setzen Sie das Häkchen bei **Beim Start der App von selbst einschalten**, wenn Sie sich gegen einen Stromausfall absichern möchten. Nach einem Neustart wartet die App auf Netz und Router und öffnet den Zugang erneut. Die App selbst muss zusammen mit dem Computer starten; das aktivieren Sie in ihren Einstellungen.

### Was andere sehen

- Websites sehen Ihre Adresse von zu Hause. Alles, was Ihre Geräte tun, sieht so aus, als geschähe es von zu Hause aus.
- Ihre Geräte gelangen nicht in Ihr Heimnetz, auf den Router oder auf diesen Computer. Der E-Mail-Port 25 ist geschlossen.
- Der Datenverkehr läuft zweimal über Ihren Internetanbieter zu Hause: erst nach Hause, dann zur Website. Die Upload-Geschwindigkeit Ihres Heimanschlusses ist die Obergrenze.

### Wenn Ihr Zuhause nicht erreichbar ist

| Antwort der Prüfung | Was das bedeutet | Was Sie tun können |
| --- | --- | --- |
| Der Router öffnet Ports nicht von selbst | UPnP und NAT-PMP sind im Router ausgeschaltet | Schalten Sie eine der beiden Optionen ein und prüfen Sie erneut. Oder öffnen Sie den Port von Hand wie unten beschrieben |
| Viele Haushalte hinter einer Adresse (CGNAT) | Ihr Anbieter hat Ihnen keine eigene IPv4-Adresse gegeben | Bitten Sie Ihren Anbieter um eine eigene öffentliche IPv4-Adresse |
| Doppeltes NAT | Ihr Router steht hinter einem zweiten Router oder dem Modem des Anbieters | Schalten Sie das äußere Gerät in den Bridge-Modus oder öffnen Sie den Port auf beiden Geräten |
| Nur Netze mit IPv6 | Ihr Zuhause ist nicht über IPv4, sondern nur über IPv6 erreichbar | Schalten Sie es ein. Netze ohne IPv6, etwa viele Hotels, können keine Verbindung herstellen |

Um einen Port von Hand zu öffnen, suchen Sie in den Einstellungen Ihres Routers nach „Portweiterleitung“ (Port Forwarding). Tragen Sie die Portnummer und die Computeradresse ein, die die App genannt hat, mit TCP und UDP. Die Nummer ist außen und innen gleich. Setzen Sie anschließend im Fenster das Häkchen bei „Ich habe den Port am Router selbst geöffnet“. Vergleichen Sie auf derselben Router-Seite die Internetadresse (WAN) mit der im Fenster. Unterscheiden sie sich, liegt Ihr Zuhause hinter der Adresse Ihres Anbieters, und ein offener Port hilft nicht.

Wenn Sie das Netz nicht ändern können, funktionieren zwei andere Wege. [Tailscale](#weg-2-tailscale-exit-node) kommt von selbst durch solche Netze. [Ein eigener Server](buy-own-vpn.de.md) hängt nicht von Ihrem Heimanschluss ab, aber Websites sehen die Adresse des Servers und nicht die Ihres Zuhauses.

### Wenn sich die Adresse Ihres Zuhauses ändert

Ihr Anbieter vergibt für Ihr Zuhause eventuell eine andere Adresse. Die alten Codes funktionieren dann nicht mehr, und das Gerät in der Liste verlangt nach einem neuen. Unterwegs ist das schwierig. Richten Sie daher vorher einen Namen ein, der der Adresse folgt (DDNS): Viele Router können das. Tragen Sie diesen Namen unter **Internetname Ihres Zuhauses (DDNS), falls vorhanden** ein, bevor Sie den Ausgang einschalten.

## Weg 1: Befehle für WireGuard

Sie können die Verbindung Ihres Heimcomputers unterwegs auf zwei eingebaute Arten mitnutzen:

Das Reisegerät sendet seinen IPv4-Verkehr über Ihren Heimcomputer. Richten Sie zu Hause zuerst Weiterleitung, NAT und DNS ein. IPv6 läuft möglicherweise weiterhin direkt ins Netz. Schalten Sie den Tunnel aus, um zu Ihrem gewohnten Netz zurückzukehren.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Lassen Sie den Heimcomputer eingeschaltet und wach. Ersetzen Sie HOST durch eine erreichbare WireGuard-Adresse. Hinter CGNAT brauchen Sie möglicherweise ein vorhandenes Relay (`--relay HOST:PORT` statt `--endpoint`). Die Vorschau prüft Ihre Eingaben, ohne Ports zu öffnen oder die Erreichbarkeit zu testen. Ohne Adresse gilt standardmäßig nur dieser lokale Computer.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

## 2. CODE → WireGuard

Ersetzen Sie CODE auf demselben Heimcomputer und mit demselben Datenordner innerhalb von zwei Minuten durch den Bestätigungscode aus der Vorschau. Führen Sie beide Befehle der Reihe nach aus. Fügen Sie die einmalige Einladung ein, wenn der zweite Befehl auf eine Eingabe wartet. Sie läuft standardmäßig nach 15 Minuten ab.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Senden Sie nur das entstandene Clientprofil vertraulich an das andere Gerät und importieren Sie es in WireGuard. Behalten Sie das Hostprofil aus dem nächsten Befehl auf dem Heimcomputer. Wenden Sie es dort an und beschränken Sie den Zugriff vor dem Verbinden mit Ihrer Firewall. Die Befehle bereiten Dateien vor. WireGuard, Routing und Portbeschränkungen müssen getrennt eingerichtet werden. Diese Direktverbindung läuft am aktuellen VPN vorbei. Lassen Sie sie ausgeschaltet, wenn das Ihrem Schutz widerspricht.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Schalten Sie den Tunnel aus, schlagen Sie die ID nach und ersetzen Sie PEER_ID. Nach Widerruf oder Ablauf wenden Sie das aktualisierte Hostprofil an oder entfernen Sie das Gerät in WireGuard. Eine zuvor importierte Kopie bleibt bis zur Aktualisierung aktiv.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

## Weg 2: Tailscale-Exit-Node

Wenn Sie Tailscale auf Ihren Geräten bereits nutzen, übernimmt es die NAT-Durchquerung automatisch ohne Änderungen am Router:

1. Installieren Sie Tailscale auf Ihrem Heimcomputer und melden Sie sich mit Ihrem persönlichen Konto an.
2. Aktivieren Sie in den Tailscale-Einstellungen auf dem Heimcomputer **Advertise exit node** (unter Linux: `tailscale set --advertise-exit-node`).
3. Bestätigen Sie den Heimcomputer in der Tailscale-Verwaltungskonsole als Exit-Node. Lassen Sie ihn persönlich und ohne Tags, wenn Proxy Workbench unter Linux ihn verwalten soll.
4. Auf Ihrem Reisegerät:
   - **Linux mit Proxy Workbench:** Folgen Sie [Einen persönlichen Tailscale-Exit-Node nutzen](../gateway/tailnet-exit.md) oder führen Sie nacheinander `proxy-workbench tailnet-exit list`, `preview` und `apply --confirm` aus. In der Desktop-App können Sie auch **Gateway → Heim-Exit über Tailscale** öffnen.
   - **Windows, macOS, Android, iPhone:** Öffnen Sie die Tailscale-App, wählen Sie **Exit Node** und dann Ihren Heimcomputer.
5. Wenn Sie fertig sind, schalten Sie den Exit-Node in Tailscale wieder aus (oder führen Sie unter Linux `proxy-workbench tailnet-exit clear --node <NODE_ID> --confirm` aus).

[VPN für das ganze Zuhause: Konsole, Fernseher, iPhone](home-gateway.de.md) · [Einen eigenen Server einrichten](own-server.de.md)

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
