# Wenn Ihr System vor einem Download warnt

*Deutsch · [Englisches Original](download-warnings.md#if-your-system-warns-about-a-download). Bei Abweichungen ist die englische Fassung maßgeblich.*

**Halten Sie an und öffnen Sie die Datei nicht.** Lassen Sie die Schutzfunktionen eingeschaltet. Hat das System die Datei unter Quarantäne gestellt oder entfernt, belassen Sie es dabei. Notieren Sie den Namen der Meldung, den Dateinamen, die Version und den Link zum Release. Eine Warnung allein belegt noch keinen Fehlalarm.

Die Installationsdateien der Versionen 3.3.3, 3.3.2, 3.3.1, 3.3.0, 3.2.0 und 3.1.0 tragen keine Herausgebersignatur. Verwenden Sie für 3.2.0 die [separate Liste für alle 12 Dateien](checksums-v3.2.0.txt), einschließlich `SHA256SUMS`. Der [Prüfbefehl](signing.md#release-320) funktioniert offline. Für eine manuelle Prüfung beziehen Sie den SHA-256-Wert für dieselbe Version und Architektur aus einer vertrauenswürdigen Quelle. Bei Releases mit Prüfsummen suchen Sie nach dem passenden Windows-Dateinamen mit angehängtem `.sha256` oder nach dem exakten Namen des Disk-Images in `SHA256SUMS-macos-arm64` oder `SHA256SUMS-macos-x86_64`. Gibt es keinen passenden Eintrag, öffnen Sie die Datei nicht.

Ersetzen Sie im Download-Ordner `FILE` durch den exakten Dateinamen und führen Sie den Befehl für Ihr System aus. Vergleichen Sie alle 64 Zeichen; Groß- und Kleinschreibung spielt dabei keine Rolle.

- Windows PowerShell · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`
- macOS-Terminal · `shasum -a 256 'FILE'`

Prüfen Sie die [Release-Seite des Projekts](https://github.com/DavidVoitenko/proxy-workbench/releases), Version, Plattform und Architektur. Bei signierten Dateien prüfen Sie den Herausgeber in den Details der digitalen Signatur. Enthält das Release einen Build-Herkunftsnachweis (Attestation), [überprüfen Sie die Herkunft des Builds](signing.md#verify-the-build-origin) anhand des erwarteten Repositorys und Commits.

Weicht der Hashwert ab, ist die Herkunft unklar oder bleibt die Warnung bestehen, brechen Sie die Installation ab. Geben Sie den Text der Warnung und die Angaben zum Release an Ihr Sicherheitsteam weiter. Die Datei, persönliche Daten und Schlüssel geben Sie nicht weiter.

## Ein Release über GitHub prüfen

Für die Releases 3.1.0 und 3.2.0 fehlt ein vollständiger Satz Attestations. Bei Releases mit Attestations und einer gemeinsamen `SHA256SUMS` laden Sie diese Datei zusammen mit der gewünschten Datei herunter. Verwenden Sie eine unabhängig davon als vertrauenswürdig eingestufte Installation von Proxy Workbench mit `verify-release` und eine angemeldete GitHub CLI (`gh`). Ersetzen Sie `vVERSION` durch den exakten Tag und `FILE` durch den Pfad Ihres Downloads. Für eine vollständige Prüfung verwenden Sie ein eigenes Verzeichnis `DIR` mit sämtlichen Anhängen, einschließlich Manifesten und Prüfsummenlisten. Die beiden automatischen GitHub-Links „Source code“ lassen Sie weg.

```sh
proxy-workbench verify-release vVERSION FILE
proxy-workbench verify-release vVERSION --all DIR
```

Der Befehl ruft über `gh` die Metadaten von Tag und Dateien sowie die Attestations anhand des Hashwerts ab. Die Dateiinhalte bleiben auf Ihrem Rechner. Mit `--commit`, gefolgt von allen 40 Zeichen eines unabhängig geprüften Commits, legen Sie diesen verbindlich fest. Ein Erfolg bestätigt, dass die geprüften Bytes aus dem Release-Workflow des Projekts stammen. [Prüfen Sie die Herausgebersignatur gesondert](signing.md). Brechen Sie bei jedem Fehlschlag ab, auch dann, wenn eine Datei möglicherweise von Hand neu hochgeladen wurde. Für Release 3.1.0 gibt es keinen solchen Nachweis.

## SHA-256 offline prüfen

Verwenden Sie für 3.1.0 die [vollständige Liste](checksums-v3.1.0.txt) und folgen Sie der [Anleitung für eine einzelne Datei oder den gesamten Ordner](signing.md#release-310). Die Liste wurde nach dem Release erstellt. Sie ersetzt weder eine Herausgebersignatur noch eine Build-Attestation.

Für einen automatischen Vergleich verwenden Sie einen unabhängig davon als vertrauenswürdig eingestuften Checkout des Projekts und Python 3.11 oder neuer. Führen Sie die Befehle im Stammverzeichnis des Projekts aus und ersetzen Sie die Beispieldateinamen mit `VERSION` durch die tatsächlichen Namen.

Bei einem einzelnen Download legen Sie die zugehörige `.sha256`-Datei daneben ab. Alternativ geben Sie die gemeinsame `SHA256SUMS` oder die Prüfsummenliste der passenden macOS-Architektur als zweites Argument an.

```sh
python packaging/check_download.py proxy-workbench-VERSION-windows-x64-setup.exe
python packaging/check_download.py proxy-workbench-VERSION-macos-arm64.dmg SHA256SUMS-macos-arm64 --json
```

Das Prüfskript liest lokale Dateien, ohne den Download auszuführen oder Daten zu senden. Es verlangt genau einen exakt übereinstimmenden Dateinamen, einschließlich Groß- und Kleinschreibung. Exit-Code 0 bedeutet, dass die Prüfsumme übereinstimmt, 1 steht für eine Abweichung oder eine unvollständige Prüfung und 2 für eine ungültige Befehlssyntax.

**Ein übereinstimmender SHA-256-Wert beweist weder Sicherheit noch Urheberschaft.** Wer sowohl die Datei als auch die Prüfsumme austauscht, kann eine Übereinstimmung herbeiführen. Das Ergebnis ist niemals eine Freigabe, die Datei auszuführen.

Nur auf Englisch: [JSON- und Prüfsummenformat](download-warnings.md#json-and-checksum-format) · [Meldungen vor einem Release, für Maintainer](download-warnings.md#review-existing-reports-before-a-release)
