---
layout: guide
lang: de
title: "VPN für das ganze Zuhause: Konsole, Fernseher, iPhone"
description: "Verbinden Sie PlayStation, Xbox, Switch, Apple TV, Fernseher oder Handy über einen Linux-Docker-Container, indem Sie nur Gateway und DNS ändern."
entrance: open
order: 34
---

# VPN für das ganze Zuhause: Konsole, Fernseher, iPhone

[English](home-gateway.md)

## Passt das für mich?

**Das brauchen Sie:**

- Einen Linux-Computer, der dauerhaft läuft und per **Ethernet-Kabel** mit dem Router verbunden ist (ein Raspberry Pi mit 64-Bit-System, ein Mini-PC oder ein NAS mit Docker und `macvlan`).
- Linux-Kernel **4.11 oder neuer**, `/dev/net/tun` und `nf_tables` (nötig für den standardmäßig geschlossenen Modus). Viele ältere NAS-Modelle, darunter viele Synology-Geräte, haben nach einem Neustart kein `/dev/net/tun` oder laufen mit Kernel 4.4 und erfüllen diese Anforderungen nicht. Prüfen Sie das zuerst auf dem Linux-Computer:

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  Die Kernel-Version muss `4.11` oder höher sein und beide Pfade müssen existieren.
- WLAN auf dem Linux-Computer funktioniert für diesen Modus nicht (`macvlan` braucht eine kabelgebundene Netzwerkkarte), und Docker unter Windows und Mac kann einem Container keine eigene Adresse im Heimnetz geben.

**Wann ein anderer Weg besser ist:**

Wenn Sie keinen dauerhaft laufenden, per Kabel verbundenen Linux-Computer haben, passt das Docker-Gateway nicht zu Ihnen. Sie können dennoch das [Web-Gateway unter Mac oder Windows](#ohne-linux-unter-mac-oder-windows) für ausgewählte Geräte starten (HTTP und HTTPS mit sichtbarem Seitennamen) oder den [reinen DNS-Modus für einen Fernseher](#wenn-sie-nur-dns-ändern-können) nutzen, wenn sich am Fernseher nur DNS ändern lässt. Außerdem bleiben weitere Wege:

- [Xbox](xbox.de.md): ein mobiler Hotspot unter Windows, ein Ethernet-Kabel von einem Windows-Computer oder ein Router.
- [PlayStation](playstation.de.md) und [Nintendo Switch](nintendo-switch.de.md): ein Proxy von einem Android-Handy oder einem Computer.
- [Android TV und Google TV](android-tv.de.md): installieren Sie Workbench VPN direkt auf dem Fernseher.
- Samsung, LG und Apple TV: ein HDMI-Kabel, Bildschirmspiegelung oder ein Router ([Fernseher, Konsole oder Router](tv-console-router.de.md)).

Sie starten einen Container auf diesem Linux-Computer und ändern auf dem Gerät nur **IP**, **Gateway** und **DNS**. Auf Konsole oder Fernseher wird nichts installiert, und der Router bleibt unverändert.

> **Ehrliche Grenzen:** Kostenlose Server gehören Fremden, und deren Betreiber sehen, welche Seiten Ihr Zuhause öffnet (Banken, Zahlungsdienste, Verkäuferkonten und staatliche Dienste [aus unserer Liste](../vpn/finance-domain-sources.md) laufen direkt, sofern Sie das Verbergen der Adresse nicht einschalten). Kostenlose Server taugen für den Store, Videos und Downloads, aber **nicht** für Online-Spiele mit Freunden: Sie sind dafür zu langsam und leiten oft kein UDP weiter. Für Online-Spiele oder den täglichen Heimgebrauch ist [Ihr eigener Server](i-have-a-key.de.md) besser.

### Wenn Sie nur DNS ändern können

Auf einem Mac- oder Windows-Computer können Sie einen kleinen reinen DNS-Modus für einen Fernseher starten, bei dem sich nur DNS ändern lässt:

```sh
python -m proxy_workbench.vpn.home.desktop tv --host 192.168.1.10 --device 192.168.1.60 --port 19101 --site example.com --router-dns 192.168.1.1 --allow-direct
```

So funktioniert es:

- Nur die mit `--device` genannten Geräte erhalten Antworten. Dies ist kein offener Resolver, und jede Anfrage unterliegt strengen Größen- und Ratenlimits.
- Für jede mit `--site` angegebene Website (und ihre Unterdomains) antwortet DNS mit der Adresse dieses Computers und lehnt IPv6- sowie HTTPS/SVCB-Einträge ab.
- HTTPS-Verbindungen mit sichtbarem Seitennamen (SNI) werden unverändert über Ihren festen persönlichen Serverport (`--port`) geleitet. Dieser Port muss auf Ihren eigenen TLS-, Reality- oder WireGuard-Server zeigen, wobei das Verbergen der Adresse aus und der einfache Schutz eingeschaltet ist.
- Andere Websites und deren DNS laufen direkt über `--router-dns`. Sie müssen `--allow-direct` übergeben, um das ausdrücklich zu bestätigen.

Ehrliche Grenzen:

- Unterstützt wird nur HTTPS mit sichtbarem Seitennamen. Encrypted ClientHello (ECH) und Apps mit eigenem DNS werden nicht erfasst.
- Ist ein stärkerer Schutz aktiv (Notausschalter, Verbergen der Adresse, doppelter Schutz oder Tor), verweigert das Programm den Start.
- Zum Zurückstellen beenden Sie den Befehl mit `Ctrl+C` und stellen das DNS am Fernseher wieder auf **Automatisch**.

Im Linux-Docker-Container gibt es weiterhin keinen reinen DNS-Modus. Sie können auch [einen Router mit eigenem Server nutzen](home-router.de.md). Für Apps mit Feldern für Proxy, Benutzername und Passwort siehe [Home Assistant](home-assistant-vpn.de.md).

### Wenn Sie Starlink nutzen

Sie brauchen einen Ethernet-Anschluss am Router oder einen kompatiblen Adapter. Verbinden Sie den Computer per Kabel. Der Fernseher muss ihn im selben Heimnetz erreichen können. Ein isoliertes Gastnetz kann verhindern, dass der Fernseher die Prüfseite öffnet. Nutzen Sie Ihre eigenen Netzadressen wie unten gezeigt. Lassen Sie den Router im normalen Modus. Sie müssen weder Bypass einschalten noch Ports zum Internet öffnen.

## Einrichtung

1. Laden Sie [compose.gateway.yml](../../compose.gateway.yml) in einen Ordner auf Ihrem per Kabel verbundenen Linux-Computer (Raspberry Pi, Mini-PC oder kompatibles NAS) herunter.
2. Erstellen Sie daneben eine Datei `.env` mit Ihrer kabelgebundenen Netzwerkkarte, Ihrem Heim-Subnetz, der Router-Adresse und einer freien Adresse für den Container (Werte in einfachen Anführungszeichen):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Der Befehl `ip route` auf diesem Computer zeigt diese Werte. In der Zeile `default via 192.168.1.1 dev eth0` steht der Router hinter `via` und die Karte hinter `dev`. `PW_NET_CARD` muss die kabelgebundene Ethernet-Schnittstelle sein, nicht WLAN. Nehmen Sie für den Container eine Adresse, die niemand nutzt, am besten nahe dem Ende des Subnetzes.

   Sie haben einen Schlüssel oder ein Abonnement? Tragen Sie es bei `PW_VPN_KEY='...'` ein und entfernen Sie `PW_VPN_STRANGERS`.
3. Starten Sie den Container: `docker compose -f compose.gateway.yml up -d`.
4. Warten Sie, bis `docker compose -f compose.gateway.yml ps` den Status `healthy` zeigt.
5. Lassen Sie die genauen Zahlen und Schritte für jedes Gerät sowie Land und Verzögerung des genutzten Servers ausgeben:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. Öffnen Sie auf PlayStation, Xbox, Switch, Apple TV, Fernseher (Android TV, Google TV, Samsung oder LG), iPhone, Android oder Windows die Netzwerkeinstellungen, wählen Sie **Manuell** (oder **Statisch**) für IP und DNS und tragen Sie alle vier Werte aus der Ausgabe oben ein: IP-Adresse des Geräts, Subnetzmaske (oder Präfixlänge), Gateway (Router) und DNS. Tippen Sie auf einem iPhone zuerst in **IP konfigurieren** auf **Sichern**, öffnen Sie dann **DNS konfigurieren**, entfernen Sie alte Einträge, fügen Sie die DNS-Adresse hinzu und tippen Sie auf **Sichern**.

## Schritte für einen Fernseher

Menünamen weichen je nach Modell und Jahr leicht ab. Geben Sie die vier Zahlen aus dem Befehl `steps` ein (Geräte-IP, Subnetzmaske oder Präfixlänge, Gateway und DNS). Sowohl **Gateway** als auch **DNS** erhalten die Adresse des Containers.

- **Android TV / Google TV:** Wenn der Fernseher APK-Dateien erlaubt, ist es einfacher, [Workbench VPN direkt auf dem Fernseher](android-tv.de.md) zu installieren, ganz ohne Linux-Computer. Für das Heim-Gateway öffnen Sie **Einstellungen → Netzwerk & Internet → Ihr WLAN- oder Ethernet-Netz → IP-Einstellungen → Statisch**. Tragen Sie Geräte-IP, Gateway, Präfixlänge (zum Beispiel `24`) und DNS 1 ein.
- **Samsung (Tizen):** Öffnen Sie **Einstellungen → Allgemein (oder Verbindung) → Netzwerk → Netzwerkstatus → IP-Einstellungen**. Stellen Sie **IP-Einstellung** auf **Manuell eingeben** (und **DNS-Einstellung** auf **Manuell eingeben**, falls getrennt angezeigt) und füllen Sie IP-Adresse, Subnetzmaske, Gateway und DNS-Server aus.
- **LG (webOS):** Öffnen Sie **Einstellungen (Zahnradsymbol) → Alle Einstellungen → Allgemein → Netzwerk** (bei älterem webOS: **Alle Einstellungen → Netzwerk**). Wählen Sie **Kabelverbindung (Ethernet)** oder **WLAN-Verbindung → Andere WLAN-Einstellungen → Erweiterte WLAN-Einstellungen → Bearbeiten**. Schalten Sie **Automatisch festlegen** aus, füllen Sie IP-Adresse, Subnetzmaske, Gateway und DNS-Server aus und wählen Sie **Verbinden**.
- **Roku:** Das Gateway lässt sich hier nicht nutzen. Die [Netzwerkeinrichtung von Roku](https://support.roku.com/en-us/article/connect-to-wifi) fragt nur nach Kabel oder WLAN, dem Netzwerk und dem Passwort, ohne Felder für Gateway oder DNS. Nutzen Sie einen Router mit eigenem Server oder einen [Windows-Hotspot](tv-samsung-lg.de.md#through-a-windows-computer).

## Läuft meine Konsole wirklich über das VPN?

**Auf einem Gerät mit Browser** (Fernseher, Handy, Computer) öffnen Sie `http://` und die Adresse des Containers, etwa `http://192.168.1.250`. Nach einigen Sekunden zeigt die Seite eine dieser Meldungen:

- *Dieses Gerät läuft über das VPN*, mit Land und Verzögerung.
- *Dieses Gerät läuft nicht über das VPN*, und was einzutragen ist.
- *Derzeit funktioniert kein Server*, und ob das Gerät gesperrt ist oder direkt geht.

Die Seite zeigt nur Informationen. Es gibt nichts anzuklicken, und sie öffnet sich nur für Geräte, die den Container nutzen dürfen.

Der grüne Haken „VPN funktioniert“ erscheint, wenn der Browser die interne Seite des Gateways sowohl per Adresse als auch per Namen erreicht hat und das Gateway mit dem VPN verbunden ist. Das prüft die Browser-Einrichtung. Es prüft nicht jede App oder IPv6. Um das Ergebnis zu teilen, schneiden Sie einen Screenshot auf das Feld mit dem Haken und den drei Schritten zu. Die Geräteadresse bleibt außen vor.

**Bei einer Konsole ohne Browser** fragen Sie den Container, welchen Weg jedes Gerät in den letzten zehn Minuten nahm:

```sh
docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
```

```text
Now: the VPN works, delay 48 ms.

Devices of the last 10 minutes:

  Device         Through the VPN   Directly    Refused
  192.168.1.50   5 s ago           -           -
  192.168.1.70   -                 1 min ago   -   (always directly)
  192.168.1.99   -                 -           2 min ago
```

Die Adresse der Konsole steht in ihren Netzwerkeinstellungen. Öffnen Sie darauf den Store und sehen Sie noch einmal nach: Die Zeit unter **Through the VPN** muss aktuell sein. **Refused** kann auch eine unverschlüsselte Verbindung bedeuten: Bei kostenlosen Servern stoppt der Container sie, weil der Serverbetreiber sie mitlesen könnte. Die Liste bleibt zehn Minuten lang im Speicher des Containers und enthält keine Websites.

## Unterschiedliche Regeln für verschiedene Geräte

Alle Einstellungen kommen in die Datei `.env`. Ein Gerät wird über seine Adresse benannt, mehrere werden durch Kommas getrennt. Geben Sie einem solchen Gerät daher eine **feste Adresse**: Tragen Sie sie von Hand am Gerät ein oder reservieren Sie sie im Router. Führen Sie nach einer Änderung `docker compose -f compose.gateway.yml up -d` aus.

### Der Fernseher läuft weiter, wenn das VPN ausfällt

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

Solange ein Server funktioniert, läuft der Fernseher wie alle anderen über das VPN. Wenn keiner funktioniert, geht er direkt ins Internet, und alle anderen Geräte bleiben gesperrt. Der Wechsel dauert bis zu etwa einer Minute; sobald ein Server zurück ist, läuft der Fernseher wieder darüber. Während er direkt geht, sehen Websites Ihre echte Adresse, und bei Ihnen gesperrte Inhalte öffnen sich nicht.

Ein Gerät, das auch in `PW_VPN_DEVICES` steht, bleibt gesperrt: Diese Liste bedeutet „nur über das VPN“. Wenn der Container selbst ausgeschaltet ist, hat keines seiner Geräte Internet.

### Kindermodus

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

Für diese Geräte lehnt der Container Websites für Erwachsene ab: rund 48.000 Namen aus der öffentlichen [Liste von Steven Black](https://github.com/StevenBlack/hosts) samt allen Unterdomains. Er lädt die Liste über das VPN und erneuert sie einmal pro Woche. Klappt eine Erneuerung nicht, bleibt die alte Liste aktiv. Gibt es noch gar keine Liste, wie beim ersten Start, bleiben diese Geräte **ohne Internet**, bis sie da ist.

**Das ist eine Hilfe und keine Garantie.** Er kennt nur Namen auf der Liste; eine neue Seite kommt durch, ebenso Bilder in Suchmaschinen, Messengern und sozialen Netzwerken. Ein Kind umgeht das über Mobilfunk, ein anderes VPN oder einen Proxy auf dem Gerät, eine andere Adresse oder ein anderes Gateway in den Netzwerkeinstellungen, über IPv6 im Router oder einen Browser, der Seitennamen verbirgt. Der Container kann auch keinen Familienfilter eines DNS-Dienstes nur für ein Gerät einschalten, weil er einen DNS-Server für alle nutzt. Richten Sie zusätzlich die Kindersicherung auf Handy, Konsole oder Fernseher ein.

### Weniger Werbung

```sh
PW_VPN_BLOCK_ADS='yes'
```

Für alle Geräte lehnt der Container die Namen von Werbung und Trackern ab, mit derselben Liste wie der Schalter **Werbung und Tracker blockieren** in der Computer-App. Das hilft auf Fernsehern, auf denen sich kein Werbeblocker installieren lässt. Werbung, die von derselben Adresse wie das Video kommt, etwa bei YouTube, bleibt. Wenn eine App nicht mehr läuft, entfernen Sie die Zeile.

### Spiele

```sh
PW_VPN_UDP='yes'
```

Spiele und Sprachchats brauchen UDP, und viele kostenlose Server leiten es nicht weiter. Mit dieser Einstellung probiert der Container nach dem Verbinden bis zu acht funktionierende Server aus und behält den mit UDP und der geringsten Verzögerung. Das dauert etwa eine halbe Minute, Downloads können dabei abbrechen. Während jemand spielt, wechselt er den Server nicht. `devices` und `steps` zeigen die Verzögerung.

## IPv6 prüfen

Der Container verarbeitet nur IPv4. Wenn Ihr Router IPv6 vergibt, behalten Geräte die IPv6-Adresse und die IPv6-DNS-Adresse des Routers; ein Teil ihres Verkehrs geht dann direkt am VPN vorbei, selbst wenn kein VPN-Server läuft.

- **Woran man es merkt:** Die Netzwerkdetails des Geräts zeigen eine IPv6-Adresse oder eine IPv6-DNS-Adresse (lange Adressen mit Doppelpunkten `:`), eine IP-Prüfseite zeigt Ihre normale Adresse oder Ihr normales Land statt des VPN-Landes, oder Seiten öffnen sich weiterhin, obwohl kein VPN-Server antwortet.
- **So beheben Sie es:** Schalten Sie IPv6 zuerst in den Router-Einstellungen aus (die meisten Fernseher, Konsolen und Handys haben keinen eigenen IPv6-Schalter). Unter Windows können Sie zusätzlich in den Eigenschaften des Netzwerkadapters **Internetprotokoll, Version 6 (TCP/IPv6)** deaktivieren.

## Ohne Linux: unter Mac oder Windows

Wenn Sie keinen dauerhaft laufenden Linux-Computer haben, können Sie ein IPv4-Web-Gateway im Vordergrund auf einem normalen Mac- oder Windows-Computer für ausgewählte Geräte starten:

```sh
python -m proxy_workbench.vpn.home.desktop gateway --host 192.168.1.10 --device 192.168.1.60 --port 19101 --ipv4-only
```

- `--host` ist die Adresse dieses Computers in einem privaten Heimnetz (kein öffentliches WLAN und kein virtueller Adapter).
- `--device` ist die Adresse jedes Geräts, das das Gateway nutzen darf (wiederholen Sie `--device` für weitere Geräte, bis zu 16).
- `--port` ist ein fester persönlicher Serverport, der in Proxy Workbench geöffnet wurde (Ihr eigener TLS-, Reality- oder WireGuard-Server, niemals ein fremder Server).
- `--ipv4-only` bestätigt, dass IPv6 auf dem Gerät ausgeschaltet ist.

Was sicher bleibt:

- Das Programm ändert weder Routen noch Firewall-Regeln, Systemproxy oder ARP auf diesem Computer und aktiviert keine Paketweiterleitung. Die Internetfreigabe muss ausgeschaltet sein.
- Wenn Sie es mit `Ctrl+C` beenden oder das Programm abstürzt, bleibt das Netz dieses Computers genau so, wie es vorher war.
- Wenn der VPN-Serverport stoppt, sich ändert oder unerreichbar wird, stoppt das Gateway und leitet den Webverkehr des Geräts nicht direkt weiter.

Was Sie brauchen und ehrliche Grenzen:

- Die Ports 53, 80 und 443 müssen auf `--host` frei sein (unter macOS brauchen Ports unter 1024 Administratorrechte, zum Beispiel `sudo`).
- Dieser Modus verarbeitet nur IPv4-HTTP und -HTTPS mit sichtbarem Seitennamen (SNI). UDP, Online-Spiele und verborgenes SNI (ECH) werden nicht unterstützt.
- Wählen Sie auf jedem Gerät **Manuell** (oder **Statisch**) für IPv4. Behalten Sie die eigene IP-Adresse und Subnetzmaske des Geräts bei. Tragen Sie nur bei **Gateway** und **DNS** die Adresse dieses Computers (`--host`) ein. Um ein Gerät auf normales Internet zurückzustellen, schalten Sie IP und DNS wieder auf **Automatisch**.

## Nachtverkehr von Heimgeräten

Sie können sehen, welches Heimgerät zwischen Mitternacht und 06:00 Uhr wie viele Daten wohin herunterlädt – gezählt wird nur im Arbeitsspeicher dieses Computers. Diese Funktion ist standardmäßig aus, wird höchstens 24 Stunden lang (oder bis zum nächsten Kalendertag) behalten, auf 512 Zeilen begrenzt, niemals in eine Datei geschrieben und niemals nach außen gesendet. Sie funktioniert nur im Modus „VPN für das ganze Zuhause“, nicht im reinen TV-DNS-Modus.

- Fügen Sie unter Mac oder Windows dem Befehl `gateway` oben `--night` hinzu. Die Summen werden ausgegeben, wenn Sie `Ctrl+C` drücken.
- Starten Sie beim Linux-Docker-Gateway den Container-Befehl mit `python -m proxy_workbench.vpn.home.night --gateway` und lesen Sie die aktuellen Summen mit `python -m proxy_workbench.vpn.home.night show` aus.

## Wenn ein Server ausfällt und wie Sie zurückstellen

Der Container muss durchlaufen, solange Geräte ihn nutzen. Im standardmäßig geschlossenen Modus greift die Sperre ab dem ersten Moment nach dem Start (abgesehen von ein bis zwei Sekunden beim Hochfahren): Antwortet kein VPN-Server, stoppt der **IPv4**-Verkehr dieser Geräte, statt direkt abzufließen. Ist IPv6 am Router oder Gerät aus, geht nichts direkt hinaus.

Um ein Gerät auf normales Internet zurückzustellen, stellen Sie IP und DNS wieder auf **Automatisch** (bei LG: **Automatisch festlegen** wieder einschalten).

Soll nur der Fernseher weiterlaufen oder alle? Siehe [Der Fernseher läuft weiter, wenn das VPN ausfällt](#der-fernseher-läuft-weiter-wenn-das-vpn-ausfällt). `PW_VPN_WHEN_DOWN='direct'` lässt alle Geräte direkt gehen.

Alle Einstellungen und die Arbeitsweise im Inneren: [Docker-Bereitstellung](../automation/docker.md#home-gateway).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
