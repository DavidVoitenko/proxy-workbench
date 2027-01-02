---
layout: guide
lang: de
title: "Familie und Freunde"
description: "Ein Server-Link für die Familie, eine neue Adresse in einer Nachricht, Gäste-Limits auf dem Smartphone und gemeinsame Funde zwischen Smartphone und Computer im heimischen WLAN."
entrance: open
order: 15.5
---

# Familie und Freunde

[English](family.md)

Der Bereich **Familie und Freunde** fasst alle Werkzeuge zusammen, mit denen Sie Menschen helfen können, denen Sie vertrauen. Öffnen Sie am Computer **Internet**, wählen Sie **Alle Wege und Einstellungen** und dann **Familie und Freunde**. Auf Android öffnen Sie **Mehr** → **Hilfe** → **Familie und Freunde**.

Nichts läuft über einen Server des Projekts. Die Links enthalten die Serverdaten selbst, und Sie sehen immer, was sich ändert, bevor etwas hinzugefügt wird.

## Link von einer vertrauten Person hinzufügen

1. Fügen Sie den Link in das Eingabefeld ein oder klicken Sie auf **Datei mit Link öffnen**, um eine `.txt`-Datei auszuwählen.
2. Klicken Sie auf **Anzeigen, was sich ändert**. Die App prüft den Link, überspringt bereits gespeicherte Server und lässt Ihre Schutzeinstellungen unverändert.
3. Prüfen Sie die Adresse und klicken Sie auf **Zu meiner Liste hinzufügen**. Das VPN verbindet sich nicht von selbst.
4. Haben Sie es sich anders überlegt? Trennen Sie das VPN, falls es läuft, und klicken Sie innerhalb von 10 Minuten auf **Hinzufügen rückgängig machen**. Der hinzugefügte Server wird wieder aus **Meine Server** entfernt.

Auf einem Android-Smartphone oder -Tablet ist die Reihenfolge dieselbe. Scannen Sie den Code oder fügen Sie den Link ein, prüfen Sie, was gefunden wurde, und tippen Sie auf **Hinzufügen und verbinden**. Um das rückgängig zu machen, trennen Sie das VPN, öffnen Sie **Familie und Freunde** und tippen Sie auf **Hinzufügen rückgängig machen**. Das klappt 10 Minuten lang, solange das System die App offen lässt. Server, die Sie später hinzugefügt haben, bleiben erhalten.

Auf einem Android-Smartphone folgen Sie [der Android-Anleitung](phone-android.de.md). Auf einem iPhone folgen Sie [der iPhone-Anleitung](phone-iphone.de.md). Wenn kein Internetzugang zum Herunterladen der App vorhanden ist, lesen Sie [wie Sie die App ohne Internet weitergeben](without-internet.de.md).

## Server teilen oder Ersatz senden

Öffnen Sie in **Familie und Freunde** den Bereich **Server teilen oder Ersatz senden**:

- Für einen eigenen Server, den Sie teilen dürfen, wählen Sie ihn in der Liste aus und klicken Sie auf **Link und QR-Code erstellen**. Sie können auf **Link kopieren** oder **Datei speichern** klicken. Angenommen werden nur verschlüsselte Server über unterstützte Protokolle mit öffentlicher Adresse.
- Für einen gemeinsamen Heimserver mit getrennten Schlüsseln und Limits wählen Sie zuerst **Eigenes Internet teilen** (siehe [Teilen Sie Ihr Internet mit jemandem aus Ihrem Umfeld](help-relatives.de.md)). Kehren Sie zu **Familie und Freunde** zurück, wählen Sie einen Gast in der Liste aus und prüfen oder ändern Sie seine Limits mit **Limits für diesen Gast ändern**. Wenn sich Ihre Heimadresse ändert, schicken Sie allen [eine Nachricht mit der neuen Adresse](#mit-einer-nachricht-alle-auf-eine-neue-adresse-umstellen). Neue Einladungen sind nicht nötig.
- Falsche Limits eingestellt? **Vorherige Limits zurückholen** funktioniert 10 Minuten lang und stellt die vorherige Laufzeit wieder her. Der bisherige Datenverbrauch des Gastes bleibt gezählt.

Link, QR-Code und Datei enthalten den Schlüssel. Geben Sie sie nur privat weiter.

## Mit einer Nachricht alle auf eine neue Adresse umstellen

Eine Heimadresse oder ein Port kann sich ändern; dann funktionieren die bisherigen Einladungen nicht mehr. Sie müssen keine neuen verteilen.

1. Der Besitzer öffnet **Server teilen oder Ersatz senden** und klickt auf **Nachricht mit der neuen Adresse erstellen**. Die Freigabe muss in diesem Moment eingeschaltet sein.
2. Die App zeigt, wie viele Gäste diese Nachricht nutzen können und wie viele eine neue Einladung brauchen. Sie können den Text, den QR-Code oder die Datei in einen gemeinsamen Chat senden.
3. Jeder Gast fügt die gesamte Nachricht in **Familie und Freunde** ein und klickt auf **Anzeigen, was sich ändert**. Auf Android lässt sie sich einfügen oder scannen. Die App zeigt die neue Adresse an.
4. Nach **Adresse ändern** behält der Server seinen Platz in der Liste, seinen Namen, den Zugang und die Limits. Ein laufendes VPN wechselt zur neuen Adresse. **Alte Adresse zurückholen** funktioniert 10 Minuten lang.

Die Nachricht ist mit dem Schlüssel des Servers signiert, sodass niemand eine andere Adresse unterschieben kann. Sie enthält keine Schlüssel. Nur Gäste, die noch Zugang haben, können die Adresse lesen. Wer entfernt wurde, kann eine neue Nachricht nicht öffnen. Eine alte Nachricht holt keine alte Adresse zurück.

Eine neue Einladung ist weiterhin nötig, wenn Sie die Tarnseite geändert oder mit neuen Schlüsseln neu begonnen haben. Schicken Sie Gästen mit anderen Apps, zum Beispiel auf einem iPhone, einen neuen Link: Nur Proxy Workbench und unsere Android-App verstehen diese Nachricht. Wenn Ihr Anschluss statt einer Adresse einen festen Namen hat, muss nichts geändert werden.

## Gäste auf Smartphone oder Tablet ansehen

1. Öffnen Sie am Computer **Server teilen oder Ersatz senden** und klicken Sie auf **Gäste auf Smartphone oder Tablet zeigen**.
2. Verbinden Sie das Smartphone oder Tablet mit demselben Heim-WLAN und scannen Sie den Code mit der Kamera. Jedes Gerät mit Browser funktioniert, auch iPhone und iPad. Der Browser warnt vor dem Zertifikat dieses Computers. Das ist normal.
3. Die Seite zeigt für jeden Gast Namen, heutigen Datenverbrauch, Laufzeit und Limits. Sie können die Limits ändern und die vorherigen wieder zurückholen.

Die Seite öffnet sich für ein Gerät und für 15 Minuten. Sie enthält keine Schlüssel, Links oder besuchten Websites. Zum früheren Schließen tippen Sie am Smartphone auf **Fertig** oder klicken Sie am Computer auf **Ausschalten**.

## Um Hilfe bitten

1. Klicken Sie auf **Um Hilfe bitten**. Die App erstellt einen kurzen Statusbericht nur mit Zählern und einer allgemeinen Fehlerkategorie. Serveradressen, Namen und Schlüssel sind nicht enthalten.
2. Lesen Sie den Text und senden Sie ihn selbst über **Bericht kopieren** oder **Datei speichern**.
3. Wenn Ihre helfende Person einen neuen Link oder eine `.txt`-Datei zurückschickt, fügen Sie ihn oder sie im selben Bereich ein oder öffnen Sie die Datei, prüfen Sie die Änderungen und bestätigen Sie jeden Schritt.

## Gefundene Server im heimischen WLAN teilen

Zwei Ihrer Geräte im selben Heim-WLAN können sich gegenseitig öffentliche Server weitergeben, die heute funktioniert haben. Das klappt zwischen zwei Computern, einem Computer und einem Android-Handy oder zwei Handys. Öffnen Sie **Familie und Freunde** und suchen Sie **Gefundene Server im heimischen WLAN teilen**.

1. Auf beiden Geräten müssen öffentliche Server zugelassen sein. Private Server werden nie übertragen. Die Übertragung läuft direkt über das WLAN am VPN vorbei und ist bei strengen Schutzeinstellungen nicht verfügbar.
2. Auf dem Gerät mit funktionierenden öffentlichen Servern wählen Sie **Einmal teilen**. Der Zugang bleibt 5 Minuten lang für bis zu 8 öffentliche Server offen, die in den letzten 24 Stunden eine Prüfung bestanden haben.
3. Übergeben Sie den Code an das andere Gerät. Ein Handy scannt ihn mit der Kamera. Für einen Computer schicken Sie sich den Code vom Handy aus in einem beliebigen Chat und fügen ihn ein. Klicken Sie dann auf **Einmal abrufen und Liste anzeigen**. Jeder Code funktioniert nur einmal, und die Übertragung ist verschlüsselt.
4. Prüfen Sie die Vorschau und wählen Sie **Zu meiner Liste hinzufügen**, wenn Sie die Server behalten möchten. Um früher aufzuhören, klicken Sie am Computer auf **Ausschalten** oder tippen Sie am Android-Handy auf **Teilen beenden**.

Was verschiedene Serverbetreiber sehen können, erfahren Sie unter [Wie sicher ist das?](is-it-safe.de.md).

## Wenn es nicht geklappt hat

- Der Link wurde abgelehnt. Angenommen wird nur ein vollständiger verschlüsselter Link mit bis zu 2048 Zeichen und öffentlicher Adresse. Listen, unverschlüsselte Proxys und lokale Adressen werden abgelehnt.
- Das Teilen im Heim-WLAN ist nicht verfügbar. Prüfen Sie, ob beide Geräte im selben Heim-WLAN sind, öffentliche Server zulassen und keinen strengen Schutzmodus nutzen.
- Der Kopplungscode funktioniert nicht mehr. Codes laufen nach 5 Minuten oder nach einmaliger Nutzung ab. Schließen Sie die Freigabe oder klicken Sie auf **Ausschalten** und wählen Sie dann erneut **Einmal teilen**.
- Die Nachricht mit der neuen Adresse passt nicht. Fügen Sie die gesamte Nachricht ein. Wenn Ihr Zugang abgelaufen ist oder der Besitzer die Schlüssel geändert hat, bitten Sie um eine neue Einladung.
- Das Hinzufügen lässt sich nicht rückgängig machen. Trennen Sie zuerst das VPN. Das Rückgängigmachen entfällt auch, wenn der Server später deaktiviert, ersetzt oder ausgewählt wurde.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
