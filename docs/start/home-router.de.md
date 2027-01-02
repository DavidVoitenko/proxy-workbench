---
layout: guide
lang: de
title: "Router-Datei für Ihren eigenen VPN-Server vorbereiten"
description: "Erstellen Sie ein WireGuard-Profil für sechs Router-Familien oder ein VLESS-Profil für OpenClash. Prüfen Sie die Datei offline und halten Sie sich einen Weg zurück offen."
entrance: open
order: 34.1
---

# Router-Datei für Ihren eigenen VPN-Server vorbereiten

[English](home-router.md)

Sie brauchen [Ihren eigenen Server](own-server.de.md) und ein separates Client-Profil für den Router. Nutzen Sie dasselbe WireGuard-Profil nicht gleichzeitig auf einem Handy. Halten Sie kostenlose öffentliche Listen vom Router fern. Der Befehl liest eine lokale Datei und kann nicht prüfen, wem der Server gehört.

## Datei vorbereiten

1. **Speichern Sie zuerst ein Backup auf Ihrem Computer.** Notieren Sie die aktuellen DNS-Einstellungen, Routen, Geräteregeln und VPN-Einstellungen. Bleiben Sie beim Testen per Kabel mit dem Router verbunden. Nutzen Sie einen neuen Profilnamen.
2. Speichern Sie unter Linux oder macOS mit installiertem Proxy Workbench Ihr persönliches Profil als `input.conf` in einem privaten lokalen Ordner. Die Grenze liegt bei 16 KiB. Nutzen Sie eine normale Datei und geben Sie den Schlüssel nicht in der Befehlszeile an.
3. Wählen Sie einen Namen aus der ersten Spalte unten. Für Keenetic führen Sie zum Beispiel aus:

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. Öffnen Sie vor dem Import `router-kit/steps.txt`. Das Programm prüft das Profil offline, schreibt die Importdatei mit den Rechten `0600` und lässt den Router unverändert. Wählen Sie jedes Mal einen neuen Ordner. Geben Sie den Ordner und das Backup nicht weiter.

WireGuard braucht eine Standard-Client-Datei mit einem Interface, einem Peer, einer IPv4-Adresse und `AllowedIPs = 0.0.0.0/0`. Wenn Sie eine IPv6-Adresse angeben, tragen Sie dazu auch `::/0` ein. Ein reines IPv4-Profil darf ebenfalls `::/0` enthalten, damit IPv6-Datenverkehr nicht am Tunnel vorbeiläuft. Skripte, Suchdomänen, AmneziaWG und überlappende Routen werden abgelehnt. Das Programm schreibt eine saubere `home.conf` und liest sie erneut ein. Prüfen Sie vor dem Import, ob Ihr Modell IPv6, DNS und Zusatzfelder unterstützt.

VLESS ist für `openwrt` mit [OpenClash](https://github.com/vernesong/OpenClash) und einem kompatiblen Mihomo-Kern gedacht. Speichern Sie einen einzelnen VLESS-Link mit TLS-Zertifikatsprüfung oder Reality in der Eingabedatei. Der Befehl erzeugt `home.yaml`. Nutzen Sie in OpenClash **Config Manage → Upload**. Prüfen Sie Routing und DNS vor dem Einschalten. Das ist ein eigenes Paket für OpenWrt. Kein anderes Ziel in der Tabelle akzeptiert VLESS in diesem Befehl.

## Wo Sie WireGuard importieren

Nutzen Sie die Anleitung des Herstellers für Ihr Modell. Wenn der genannte Client oder die Importoption fehlt, hören Sie hier auf.

| Name | Import und Routing |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) mit [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). Legen Sie unter Netzwerk → Schnittstellen eine WireGuard-VPN-Schnittstelle namens `pwhome` an. Nutzen Sie Load configuration. Prüfen Sie Firewall-Zone, Weiterleitung und Route Allowed IPs. Eine Standardroute kann das gesamte Heimnetz betreffen. |
| `keenetic` | [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html) mit WireGuard. Wählen Sie unter Weitere Verbindungen → WireGuard die Option Aus Datei importieren. Prüfen Sie [Internetzugang über den Tunnel](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) und Verbindungsprioritäten. |
| `mikrotik` | [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/) mit `wg-import config-file`. Laden Sie `home.conf` unter Files hoch und nutzen Sie dann den Importbefehl in `steps.txt`. Löschen Sie die hochgeladene Datei nach dem Import. Prüfen Sie Schnittstellenadresse, Routen, Firewall und Source NAT. Der Import allein leitet den Fernseher noch nicht um. |
| `asus-merlin` | [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog) mit WireGuard-Client. Wählen Sie unter VPN → VPN-Client den Typ WireGuard, importieren Sie die Datei und legen Sie die Geräteregel im VPN Director fest. |
| `gl-inet` | [GL.iNet Firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). Fügen Sie unter VPN → WireGuard Client manuell ein Profil hinzu und laden Sie die Datei hoch. Wählen Sie Profil und Geräte im VPN Dashboard. |
| `fritzbox` | [FRITZ!OS mit WireGuard-Anbieter-Import](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). Fügen Sie unter Internet → Freigaben → VPN (WireGuard) eine Netzwerkverbindung hinzu. Wählen Sie eine vorhandene Konfiguration für die Gegenseite und importieren Sie die Datei. Prüfen Sie, welche Geräte sie nutzen. |

## Prüfen und rückgängig machen

Prüfen Sie vor dem Einschalten DNS, IPv6 und die Option zum Sperren des Datenverkehrs bei Tunnelabbruch. Sonst sendet der Router den Datenverkehr womöglich direkt. Beginnen Sie, wenn möglich, mit einem Gerät. [Prüfen Sie seine Adresse](check-connection.de.md) und vergewissern Sie sich, dass eine neu aufgerufene Seite nicht mehr lädt, wenn Sie den VPN-Server trennen.

Zum Rückgängigmachen entfernen Sie Ihre neue Geräteregel, schalten das neue Profil aus, löschen es und stellen dann die ursprünglichen Routen sowie die Firewall- und DNS-Einstellungen wieder her. Bei OpenWrt stoppt `ifdown pwhome` nur die Schnittstelle mit diesem Namen. Stoppen Sie OpenClash und stellen Sie die vorherige Datei und Betriebsart wieder her. Prüfen Sie auf MikroTik den Namen der Schnittstelle, bevor Sie sie deaktivieren. Das Einspielen des kompletten Backups macht auch spätere Änderungen rückgängig und startet den Router neu. Lesen Sie zuerst die einzelnen Schritte in `steps.txt`.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
