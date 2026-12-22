# Selezione manuale delle uscite personali

*Italiano · [Originale in inglese](vpn-personal.md). In caso di differenze fa fede la versione inglese.*

`vpn_personal.PersonalPool` collega un [desk personale](personal.md) aperto al [modello di uscite private](vpn-foundation.md). Funziona solo con le verifiche personali salvate. Non importa risultati pubblici, non interroga endpoint, non avvia processi e non modifica impostazioni di sistema.

## Dall'importazione a una configurazione privata

1. Apri **Sorgenti → Aggiungi i miei proxy**. Incolla righe a quattro campi `ip:port:user:pass`, URL di proxy, un messaggio del provider con etichette o un documento JSON supportato. Consulta l'[importatore personale](personal-import.md) per le intestazioni delle tabelle e i formati Proxy-Cheap e Proxy-Seller. Una riga a quattro campi usa HTTP come impostazione predefinita. In un URL, codifica un carattere `@` letterale nella password come `%40`. In un campo JSON o in un messaggio con etichette, `%40` resta una sequenza di tre caratteri.
2. Controlla i conteggi e le righe rifiutate. Scegli l'archivio e conferma l'importazione. Due login sullo stesso host e sulla stessa porta sono account separati. Sceglili in base all'ID di accesso e alla revisione. L'elenco **I miei proxy** mostra gli indirizzi. Il selettore VPN e il report sui formati omettono host, nomi utente e password.
3. In **I miei proxy**, verifica gli account selezionati su una destinazione che hai il permesso di usare. Questo passaggio effettua richieste di rete. La sola importazione non dà accesso al pool VPN.
4. Nell'[anteprima VPN](vpn-preview.ru.md), seleziona gli account idonei e conferma che ti appartengono. Verifica la configurazione con il core a versione fissata oppure consulta la [compatibilità dell'esportazione per i dispositivi](vpn-devices.md). La configurazione e il provider privato includono le credenziali. Le esportazioni per i dispositivi omettono le credenziali per impostazione predefinita e richiedono una conferma separata per includerle. Proteggi i file che contengono password. L'esportazione di un profilo lascia disattivato il tunnel dell'host.

Per il JSON semplice, fornisci un array di record oppure inserisci l'array sotto l'unica chiave di primo livello `proxies`. Ogni record richiede `protocol`, `host` e `port`. Per l'autenticazione indica sia `username` sia `password`, altrimenti ometti entrambi. I protocolli supportati sono `http`, `https`, `socks5` e `socks5h`. Campi aggiuntivi, credenziali parziali e password in conflitto per lo stesso accesso fanno rifiutare l'intero documento. Questi esempi fittizi illustrano la struttura dell'input.

```json
{
  "proxies": [
    {"protocol":"http","host":"edge.invalid","port":8080,"username":"demo-one","password":"example-1"},
    {"protocol":"socks5h","host":"relay.invalid","port":1080,"username":"demo-two","password":"example-2"}
  ]
}
```

## Controllare le uscite originali di una sottoscrizione

**Versione 3.2.0.** Apri **Sorgenti → Configura VPN** e scegli **Aggiorna**. Sotto ogni sottoscrizione attiva, guarda la scadenza della verifica idonea meno recente o il numero di uscite non disponibili. Il dispositivo può richiedere un elenco più piccolo, ma ogni voce originale deve comunque risultare idonea quando il server controlla l'autorizzazione. Il [timer di aggiornamento del client Android](vpn-subscription.md#refresh-a-remote-profile-in-sing-box-for-android) non esegue verifiche in Desktop. Prolungare la durata della sottoscrizione non prolunga la validità di una misurazione.

1. Scegli **Controlla le uscite originali** accanto all'ID del dispositivo. Workbench rilegge l'autorizzazione corrente, controlla ID, archivio e revisioni in **I miei proxy** e preseleziona solo quelle voci. Non effettua alcuna richiesta a un proxy o a un servizio esterno.
2. Controlla la destinazione e seleziona **Verifica la selezione**. La normale verifica manuale usa la destinazione e il limite di traffico che hai scelto. Avviala solo per un servizio sotto il tuo controllo. Una revisione modificata annulla la richiesta.
3. Dopo la verifica aggiorna **Configura VPN** e leggi la nuova scadenza. Se una voce è stata rimossa, bloccata o sostituita, oppure è in uso, risolvi il problema prima di ripetere il controllo. L'app non la sostituisce con un'altra voce. Un'autorizzazione revocata deve essere emessa di nuovo.

La risposta autenticata `status` di `POST /api/personal/vpn-preview` include `exit_checks` per le autorizzazioni servite. `unavailable` conta le revisioni di accesso originali che mancano dall'elenco di quelle idonee. Quando vale zero, `earliest_expiry` è la scadenza di verifica più vicina, in secondi Unix. Altrimenti la scadenza è null. L'attuale limite di età è di 15 minuti. Si tratta di un'istantanea. I controlli su scadenza, quota, credenziali, policy e connessione si applicano comunque a ogni consegna. Ripetere la verifica di una voce non rinnova mai un'autorizzazione e non dimostra che un dispositivo abbia importato il file aggiornato.

## Monitorare le scadenze delle verifiche

Apri **Sorgenti → Configura VPN → Monitora le scadenze delle verifiche** accanto a un dispositivo attivo. Desktop rilegge lo stato locale finché quella sezione è aperta e visibile. Se la chiudi, cambi scheda o chiudi Desktop, questa vista termina. Aprirla o chiuderla non avvia verifiche dei proxy e non modifica timer, approvazioni o durata del dispositivo. Dopo una modifica, riaprila per avere una vista aggiornata.

L'elenco segue l'ordine originale dell'autorizzazione. Ogni riga identifica un'uscita tramite il suffisso dell'ID e la revisione, mostra la scadenza della verifica attuale e poi elenca i timer personali corrispondenti con ID, intervallo e prossimo tentativo. Un timer già approvato può coprire solo una parte di questo dispositivo o includere altre voci. Ogni uscita viene conteggiata una sola volta quando almeno un timer può tentarne la verifica **prima** che scada quella attuale e prima che termini l'autorizzazione del dispositivo. Non contano un timer in pausa o occupato, una rete non approvata, un profilo modificato, un membro saltato in un nuovo tentativo parziale e un tentativo già in corso. Si applicano i ritardi del servizio, il tempo di attesa del profilo e l'attesa corrente dello scheduler. Una verifica mancante o non idonea non ha alcuna finestra residua.

**I timer ordinari partono da 15 minuti. Una verifica riuscita deve avere meno di 15 minuti.** Un nuovo timer ordinario non può evitare la prima interruzione. Per esempio, una verifica delle 10:00 scade alle 10:15. Un timer creato alle 10:01 scatta per la prima volta alle 10:16 o più tardi. Una verifica manuale riuscita alle 10:06 può spostare la scadenza di quell'uscita alle 10:21. L'orario previsto indica soltanto quando dovrebbe avvenire l'avvio. Altre attività, il risparmio energetico, i limiti di traffico o una verifica non riuscita possono comunque interrompere gli aggiornamenti. Controlla tutte le uscite originali prima di un download programmato.

### Configurare o ripristinare una pianificazione corrispondente

1. Finché tutte le verifiche originali sono idonee, seleziona **Controlla le pianificazioni in I miei proxy**. L'app apre **Pianificazioni** per quel dispositivo. Se ci sono verifiche non disponibili, usa prima **Controlla le uscite originali**. Le voci nell'archivio di sistema richiedono sempre verifiche manuali.
2. Controlla i timer esistenti. Per aggiungerne uno, usa un profilo salvato nello stesso archivio oppure scegli **Salva il profilo di verifica** per inserire una destinazione sotto il tuo controllo e salvarne le regole. Imposta un intervallo pari almeno al tempo di attesa del profilo, poi scegli **Crea la pianificazione**. Controlla destinazione, dispositivo, intervallo e revisioni originali prima di confermare. Questa azione usa sempre l'intero gruppo originale presente in quell'archivio. Cambiare le caselle di selezione nella tabella non lo modifica. Se ci sono sia voci di sessione sia voci su file, controlla ogni archivio separatamente.
3. Dopo aver riavviato Desktop, sblocca lo stesso file cifrato, verifica le voci ed emetti un nuovo link per il dispositivo. Il vecchio link non può essere recuperato. Dalla schermata di controllo del nuovo dispositivo, scegli **Riprendi** su un piano salvato corrispondente. Qui si può riprendere solo un piano verificato che contiene esattamente i membri del file. Controlla l'attesa, le voci in sospeso e l'eventuale nuova approvazione di rete necessaria. Se annulli, il timer resta disattivato. I timer di sessione scompaiono all'uscita dall'app.
4. Usa **Rimuovi** per interrompere un timer che corrisponde esattamente. Gestisci i piani più ampi e le selezioni obsolete nella normale sezione **I miei proxy → Pianificazioni**. Si tratta di [pianificazioni personali](personal-schedule.md) indipendenti. La revoca o la scadenza del link di un dispositivo lascia in funzione i timer ordinari. Interrompere un timer non prolunga mai l'accesso del dispositivo e non elimina un'attesa del servizio.

Puoi tenere aperta la sezione **Monitora le scadenze delle verifiche** mentre modifichi le pianificazioni. Desktop attende brevemente un'eventuale lettura locale simultanea prima di controllare la tua richiesta. Invia una modifica confermata una sola volta. Se Desktop resta occupato, riapri **Pianificazioni** per vedere quali modifiche sono state applicate prima di confermare un'altra azione. Se una voce originale è cambiata, controlla di nuovo le voci.

L'endpoint del proprietario in Desktop usa `exit-schedules` per l'osservazione locale, `exit-schedule-review` per i piani corrispondenti e `exit-schedule-start` per una singola creazione o ripresa confermata. Prima di accettare un timer ricontrolla l'autorizzazione attiva, la revisione di consegna, le identità di accesso originali, l'archivio e le regole del profilo. Non usa mai l'URL di un dispositivo per autorizzare una verifica.

Solo in inglese: [ripetere la verifica durante la validità di un link](vpn-personal.md#recheck-only-during-this-links-lifetime) · [integrazione Python](vpn-personal.md#integration) · [idoneità e invalidazione](vpn-personal.md#eligibility-and-invalidation) · [che cosa dimostrano le verifiche](vpn-personal.md#what-the-checks-establish)
