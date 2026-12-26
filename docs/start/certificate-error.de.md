---
layout: guide
lang: de
title: "Zertifikatsfehler: Manipulation oder normales Netz?"
description: "Was Sie prüfen sollten, wenn der Browser vor einem Zertifikat warnt, damit Sie Fälschungen von Problemen mit Uhrzeit, WLAN oder Firmennetz unterscheiden."
entrance: both
order: 2.5
---

# Zertifikatsfehler: Manipulation oder normales Netz?

[English](certificate-error.md)

Ihr Browser warnt vor dem Zertifikat einer Website oder meldet, dass die Verbindung nicht privat ist, und Sie möchten wissen, ob Sie sicher fortfahren können.

1. Halten Sie an und klicken Sie nicht weiter. Geben Sie auf einer Seite mit Zertifikatswarnung niemals Passwörter, Kartendaten oder Codes ein.
2. Prüfen Sie Datum und Uhrzeit Ihres Geräts. Eine falsche Uhrzeit oder Zeitzone lässt gültige Zertifikate abgelaufen oder noch nicht gültig aussehen ([Chrome-Hilfe](https://support.google.com/chrome/answer/6098869), [Firefox-Hilfe](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)). Stellen Sie die automatische Uhrzeit ein und laden Sie die Seite neu.
3. Prüfen Sie öffentliches WLAN und fremde Server. Schließen Sie in einem Hotel oder Café zuerst die Anmeldeseite des Netzes ab. Wenn ein kostenloser Server oder Proxy aktiv ist, trennen Sie ihn oder wechseln Sie den Server. Lesen Sie mehr über [Zertifikatsprüfungen](../vpn/certificate-errors.md) und darüber, wie die App mit öffentlichen Servern umgeht ([Schutz vor fremden Servern](../vpn/strangers-servers.md)).
4. Prüfen Sie, ob ein Firmennetz oder ein Virenschutz mit HTTPS-Prüfung aktiv ist. Öffnen Sie die Details der Warnung, um den Aussteller des Zertifikats zu sehen, und fragen Sie Ihre IT-Administration. Um einen eigenen internen HTTPS-Dienst in Proxy Workbench zu testen, bestätigen Sie nur das per SHA-256 geprüfte Stammzertifikat der IT für diese eine Website ([Eigene CA für einen Dienst](../gateway/personal-ca.md), [Unternehmens-CA](../gateway/corporate-ca.md)).
5. Rechnen Sie bei der Offline-Weitergabe per WLAN mit einer lokalen Warnung. Wenn Sie die App über [Die App ohne Internet weitergeben](without-internet.de.md) erhalten, warnt der Browser, weil die Seite vom Gerät der anderen Person kommt. Nutzen Sie nur einen QR-Code von jemandem, dem Sie vertrauen. Prüfen Sie die Adresse auf dem Bildschirm der anderen Person, bevor Sie die Zahl eingeben.
6. Prüfen Sie, ob nur eine einzige Website in verschiedenen Netzen fehlschlägt. Wenn sich andere HTTPS-Websites normal öffnen, hat der Betreiber der Website vielleicht ein abgelaufenes oder falsch eingerichtetes Zertifikat.

## Wenn es nicht geklappt hat oder Sie schon fortgefahren sind

Trennen Sie sich von fremden Servern und wechseln Sie zu Ihrer normalen Verbindung oder zu [Ihrem eigenen Server](own-server.de.md). Wenn Sie nach einer Warnung ein Passwort oder eine Kartennummer eingegeben haben, folgen Sie den Schritten zur Wiederherstellung unter [Wie sicher ist das?](is-it-safe.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
