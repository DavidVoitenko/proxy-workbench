# Se il sistema segnala un download

*Italiano · [Originale in inglese](download-warnings.md#if-your-system-warns-about-a-download). In caso di differenze fa fede la versione inglese.*

**Fermati e non aprire il file.** Lascia attive le protezioni di sicurezza. Se il sistema ha messo in quarantena o rimosso il file, non annullare quella decisione. Annota il nome dell'avviso, il nome del file, la versione e il link alla release. Un avviso, da solo, non dimostra che si tratti di un falso positivo.

Gli installer delle versioni 3.3.3, 3.3.2, 3.3.1, 3.3.0, 3.2.0 e 3.1.0 non hanno la firma dell'editore. Per la 3.2.0 usa l'[elenco separato che copre tutti i 12 file](checksums-v3.2.0.txt), compreso `SHA256SUMS`. Il [comando di verifica](signing.md#release-320) funziona offline. Per un controllo manuale, procurati lo SHA-256 da una fonte attendibile per la stessa versione e architettura. Per le release che includono i checksum, cerca il nome del file Windows corrispondente con l'aggiunta di `.sha256`, oppure il nome esatto dell'immagine disco in `SHA256SUMS-macos-arm64` o `SHA256SUMS-macos-x86_64`. Se non c'è una voce corrispondente, non aprire il file.

Nella cartella dei download, sostituisci `FILE` con il nome esatto del file ed esegui il comando per il tuo sistema. Confronta tutti i 64 caratteri, senza distinguere tra maiuscole e minuscole.

- PowerShell su Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`
- Terminale su macOS · `shasum -a 256 'FILE'`

Controlla la [pagina delle release del progetto](https://github.com/DavidVoitenko/proxy-workbench/releases), la versione, la piattaforma e l'architettura. Per i file firmati, controlla l'editore nei dettagli della firma digitale. Se la release fornisce un'attestazione di build, [verifica l'origine della build](signing.md#verify-the-build-origin) rispetto al repository e al commit attesi.

Se il digest è diverso, l'origine è incerta o l'avviso persiste, interrompi l'installazione. Comunica il testo dell'avviso e i dettagli della release al tuo team di sicurezza. Non divulgare il file, i dati personali e le chiavi.

## Verificare una release tramite GitHub

Le release 3.1.0 e 3.2.0 non hanno un set completo di attestazioni. Per le release con attestazioni e un `SHA256SUMS` comune, scarica quel file insieme all'asset. Usa un'installazione di Proxy Workbench di cui ti fidi per altra via, dotata di `verify-release`, e una GitHub CLI (`gh`) autenticata. Sostituisci `vVERSION` con il tag esatto e `FILE` con il percorso del file scaricato. Per una verifica completa, usa una directory dedicata `DIR` con tutti gli allegati, compresi i manifest e gli elenchi di checksum. Escludi i due link automatici “Source code” di GitHub.

```sh
proxy-workbench verify-release vVERSION FILE
proxy-workbench verify-release vVERSION --all DIR
```

Il comando usa `gh` per cercare i metadati del tag e degli asset, e le attestazioni in base al digest. Il contenuto dei file resta in locale. Aggiungi `--commit` seguito da tutti i 40 caratteri di un commit esaminato in modo indipendente per vincolare la verifica a quel commit. L'esito positivo conferma che i byte verificati provengono dal workflow di release del progetto. [Controlla separatamente la firma dell'editore](signing.md). Fermati a qualsiasi errore, compreso un possibile ricaricamento manuale. Per la release 3.1.0 questa prova non esiste.

## Verifica SHA-256 offline

Per la 3.1.0 usa l'[elenco completo](checksums-v3.1.0.txt) e segui le [istruzioni per un singolo file o per l'intera cartella](signing.md#release-310). L'elenco è stato compilato dopo la release. Non costituisce né una firma dell'editore né un'attestazione di build.

Per un confronto automatico, usa un checkout del progetto di cui ti fidi per altra via e Python 3.11 o successivo. Esegui i comandi dalla radice del progetto e sostituisci i nomi di file di esempio che contengono `VERSION` con quelli reali.

Per un singolo download, metti accanto al file il corrispondente file `.sha256`. In alternativa, indica come secondo argomento il file `SHA256SUMS` comune o l'elenco di checksum per l'architettura macOS corrispondente.

```sh
python packaging/check_download.py proxy-workbench-VERSION-windows-x64-setup.exe
python packaging/check_download.py proxy-workbench-VERSION-macos-arm64.dmg SHA256SUMS-macos-arm64 --json
```

Il checker legge i file locali senza eseguire il download e senza inviare dati. Richiede una sola corrispondenza esatta del nome del file, con distinzione tra maiuscole e minuscole. Il codice di uscita 0 indica che il checksum corrisponde, 1 una mancata corrispondenza o una verifica incompleta e 2 una sintassi del comando non valida.

**Uno SHA-256 corrispondente non dimostra né la sicurezza né la paternità del file.** Un aggressore che abbia sostituito sia il file sia il checksum potrebbe ottenere una corrispondenza. Il risultato non è mai un via libera all'esecuzione del file.

Solo in inglese: [formato JSON e dei checksum](download-warnings.md#json-and-checksum-format) · [segnalazioni prima di una release, per i maintainer](download-warnings.md#review-existing-reports-before-a-release)
