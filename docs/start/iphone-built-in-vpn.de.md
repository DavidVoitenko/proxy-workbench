---
layout: guide
lang: de
title: "Integriertes iPhone-VPN: was es kann und was nicht"
description: "Installieren Sie ein VPN-Gate-Profil in Safari, wechseln Sie Server von Hand oder entfernen Sie das Profil. Erfahren Sie, wann sich ein eigener IKEv2-Server lohnt."
entrance: open
order: 14.9
---

# Integriertes iPhone-VPN: was es kann und was nicht

[English](iphone-built-in-vpn.md)

Wenn Sie eine App installieren können, probieren Sie zuerst das [automatische Profil](iphone-auto-switch.de.md). Es wechselt selbst den Server, wenn einer nicht mehr antwortet. Sie können auch [Ihren eigenen IKEv2-Server](iphone-own-server.de.md) nutzen. Die Option VPN Gate weiter unten braucht weder eine App noch ein Entwicklerkonto.

## Eigenes IKEv2-Profil per QR-Code übertragen

1. Verbinden Sie iPhone und Computer mit demselben Heimnetzwerk. Öffnen Sie in Proxy Workbench **Handy und andere Geräte → iPhone und Apple TV → Integriertes VPN**.
2. Ist bereits ein IKEv2-Server in der App eingerichtet, wählen Sie Ihr Gerät aus. Andernfalls wählen Sie Ihre vorhandene XML-Datei `.mobileconfig` mit höchstens 256 KB. Profile können Passwörter und Zertifikate enthalten – nutzen Sie nur eine Datei von Ihrem eigenen Server.
3. Drücken Sie **QR-Code zeigen** und zeigen Sie den Code niemandem. Öffnen Sie ihn innerhalb von 5 Minuten mit der Kamera in Safari. Warnt der Browser vor dem Zertifikat, vergleichen Sie Adresse und SHA-256-Fingerabdruck mit dem Computerbildschirm. Brechen Sie ab, wenn sie abweichen oder sich nicht prüfen lassen. Der Link schließt sich nach dem ersten Download.
4. Erlauben Sie den Download, öffnen Sie **Einstellungen → Profil geladen** und prüfen Sie Serveradresse, Zertifikate und On-Demand-Regeln. Installieren Sie das Profil innerhalb von 8 Minuten und schalten Sie das VPN ein. Danach kann der Computer aus bleiben.

Drücken Sie **Download abbrechen**, um den Link zurückzuziehen. Um ein installiertes Profil zu löschen, öffnen Sie **Einstellungen → Allgemein → VPN und Geräteverwaltung**, wählen das Profil und tippen auf **Profil entfernen**.

## Vor der Verbindung mit VPN Gate

Die Freiwilligen, die [VPN Gate](https://www.vpngate.net/en/)-Server betreiben, sind Fremde. Sie können Webadressen und unverschlüsselten Datenverkehr sehen. VPN Gate [speichert Verbindungsprotokolle mindestens drei Monate lang](https://www.vpngate.net/en/about_abuse.aspx). L2TP/IPsec nutzt eine ältere Verschlüsselung und einen öffentlich bekannten gemeinsamen Schlüssel. Senden Sie darüber keine Passwörter oder Bankdaten.

Wenn Sie dieses VPN einschalten, bittet das Profil das iPhone, den gesamten Datenverkehr über den gewählten Server zu leiten. Bricht die Verbindung ab, können Daten am VPN vorbeigehen. Das iPhone wechselt weder den Server noch aktualisiert es diese Liste automatisch.

## Installieren und Server wählen

1. Öffnen Sie in **Safari** [Ohne Apps und App Store](https://proxyworkbench.com/iphone.de.html#builtin). Klappen Sie den Abschnitt auf und tippen Sie auf **Letzte Prüfung anzeigen**. Prüfen Sie Datum und Länder. Ist kein Profil verfügbar, folgen Sie der manuellen Einrichtung weiter unten.
2. Tippen Sie auf **VPN-Profil laden**. Speichert Safari die Datei `iphone-builtin.mobileconfig`, öffnen Sie sie in den Downloads. Tippen Sie auf **Erlauben**. Öffnen Sie innerhalb von [8 Minuten](https://support.apple.com/102400) **Einstellungen → Profil geladen**.
3. Das Profil ist unsigniert. Prüfen Sie, ob „Proxy Workbench · VPN Gate“ nur VPN-Verbindungen enthält – keine Zertifikate und keine Geräteverwaltung. Tippen Sie auf **Installieren** und bestätigen Sie mit Ihrem iPhone-Code.
4. Öffnen Sie **Einstellungen → Allgemein → VPN und Geräteverwaltung → VPN**. Wählen Sie VPN Gate 01 und schalten Sie VPN ein. Um von Hand zu wechseln, schalten Sie es aus, wählen einen anderen Eintrag und verbinden sich erneut. Die Buchstaben zeigen das Land bei der Prüfung.

Zum Trennen schalten Sie VPN aus. Um alle Einträge dieses Profils zu löschen, öffnen Sie **Einstellungen → Allgemein → VPN und Geräteverwaltung**, wählen **Proxy Workbench · VPN Gate** und tippen auf **Profil entfernen**.

## Wenn es nicht geklappt hat

- **Kein Profil oder altes Datum.** Die Prüfung nutzt die [VPN-Gate-Liste](https://www.vpngate.net/api/iphone/) und überspringt Server, die nur für akademische Zwecke freigegeben sind. Sie prüft Ausgangsadresse, Land, Website-Antwort und Tempo zweimal im Abstand von einer Minute. Bestehen weniger als drei Server, bleibt das vorherige Profil stehen. Ein Server kann später ausfallen. Um die Liste auf dem iPhone zu aktualisieren, laden und installieren Sie das neue Profil.
- **Eine Verbindung von Hand einrichten.** Suchen Sie auf [VPN Gate](https://www.vpngate.net/en/) einen öffentlichen L2TP/IPsec-Server und lesen Sie die Bedingungen des Betreibers. Tippen Sie in der VPN-Liste auf **VPN-Konfiguration hinzufügen**, wählen Sie **L2TP** und geben Sie die Serveradresse ein. Der [öffentliche Benutzername, das Passwort und der gemeinsame Schlüssel](https://www.vpngate.net/en/howto_l2tp.aspx) lauten jeweils `vpn`. Wählen Sie, ob der gesamte Datenverkehr über das VPN laufen soll, und speichern Sie.
- **Keine Verbindung.** Manche Netze blockieren L2TP/IPsec oder IKEv2. Probieren Sie einen anderen Server, den [WLAN-Proxy](iphone-dns-proxy.de.md) oder eine [iPhone-App](iphone.de.md). VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC und WireGuard brauchen eine App. Verschlüsseltes DNS allein ist kein VPN.

## Was iOS unterstützt

[Apple nennt](https://support.apple.com/guide/platform-support/sup7e57396ba/web) L2TP, IPsec und IKEv2. Für iOS 17 bis 27 erlaubt das [Apple-Profilschema](https://github.com/apple/device-management/blob/release/mdm/profiles/com.apple.vpn.managed.yaml) mehrere VPN-Einträge (`com.apple.vpn.managed`) in einem manuell installierten Profil. Eine Prüfung unter Linux kann nicht garantieren, dass Ihr iPhone sich verbindet.

Für L2TP über IPsec [dokumentiert Apple](https://support.apple.com/guide/deployment/depae3d361d0/web) ein MS-CHAPv2-Passwort und einen gemeinsamen Schlüssel. Das iPhone handelt die Verschlüsselung mit dem Server aus. Das L2TP-Profil kann kein Verfahren fest vorgeben. Die Prüfung nutzt AES-128 oder AES-256 mit SHA-1. Apple bestätigt **Bei Bedarf verbinden** für diese L2TP-Einrichtung nicht ausdrücklich – verbinden Sie sich von Hand.

Für automatische Verbindungen nutzen Sie ein kompatibles IKEv2-Profil von einem vertrauenswürdigen Server. Wählen Sie bei manueller Einrichtung unter **VPN-Konfiguration hinzufügen** **IKEv2** und geben Sie Serveradresse, entfernte ID und Zugangsdaten ein. Nutzen Sie auf aktuellen Systemen AES und SHA-2. Ab iOS 26 hat Apple DES, 3DES und SHA-1 aus den IKEv2-Profileinstellungen entfernt.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
