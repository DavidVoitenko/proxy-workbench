---
layout: guide
lang: it
title: "Il tuo iPhone: il metodo giusto per te"
description: "Rispondi al massimo a tre brevi domande e ottieni un metodo chiaro per aprire i siti bloccati su iPhone o iPad, con tutti i passaggi."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# Il tuo iPhone: il metodo giusto per te

[English](iphone.md)

Non abbiamo un’app nostra sull’App Store. Aggiungi il nostro profilo all’app gratuita sing-box o usa la VPN integrata. Non siamo responsabili dei server di terzi.

[sing-box · Profilo con opzioni](iphone-auto-switch.it.md) · [Senza app né App Store](iphone-built-in-vpn.it.md) · [Aggiungi Proxy Workbench alla schermata Home](iphone-home-screen.it.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>Sui server gratuiti:</strong> li gestiscono sconosciuti che vedono quali siti apri. Non aprire la banca e non inserire password tramite server gratuiti.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="Domanda {done} di {total}" data-done-label="Il tuo metodo è pronto" data-next-tpl="Prova {way}" data-announce-tpl="Metodo consigliato: {way}" data-reset-announce="Risposte azzerate. Riparti dalla prima domanda." markdown="1">
<section class="iphone-picker plate" aria-label="Scegli un metodo per il tuo iPhone" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">Domanda 1 di 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Ricomincia</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Hai un computer vicino a te?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Sì</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">No</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Hai una tua chiave o un tuo server?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Sì</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">No</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">Non so cosa sia</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Cosa vuoi aprire?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Siti nel browser</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Tutte le app</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Tocca una risposta qui sopra per vedere il passaggio successivo.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Hiddify con il nostro elenco" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>La scelta migliore per te</span></p>

## Hiddify con il nostro elenco in un tocco

Funziona per tutte le app su iPhone o iPad, senza bisogno di un computer. Installi un’app gratuita dall’App Store e aggiungi il nostro elenco pubblico di server (controllato ogni 3 ore).

1. Installa **Hiddify Proxy & VPN** dall’[App Store](https://apps.apple.com/app/id6596777532), sviluppatore Holistic Resilience. È gratuita e richiede iOS o iPadOS 15.5 o successivo.
2. Apri Hiddify. Al primo avvio scegli il paese in cui ti trovi sotto **Region** (oppure **Other** se non è in elenco) e tocca **Start**.
3. Sull’iPhone tocca il pulsante qui sotto per aggiungere l’elenco completo dei server in un tocco (oppure apri la [pagina dei server](https://proxyworkbench.com/servers.it.html) e tocca **Hiddify** nella riga di un paese qualsiasi tranne il tuo). Consenti l’apertura di Hiddify.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Aggiungi il nostro elenco a Hiddify</a></p>

4. Hiddify chiede **Add profile?** Tocca **OK** e attendi che l’elenco venga aggiunto.
5. Tocca il grande pulsante rotondo **Tap to connect**. Hiddify sceglie da solo il server più veloce.
6. L’iPhone chiede il permesso per aggiungere una configurazione VPN: tocca **Consenti**, poi inserisci il codice dell’iPhone. Si fa una sola volta.
7. Attendi **Connected** e apri il sito o l’app che ti serve.

Se un sito continua a non aprirsi, Hiddify potrebbe aver scelto un server nel tuo paese: tocca la scheda del server sotto il grande pulsante e scegli un server di un altro paese.

Se il link diretto non fa nulla, apri la [pagina dei server](https://proxyworkbench.com/servers.it.html), tocca **Copia link** (oppure tieni premuto e copia il link **specchio** accanto), poi in Hiddify tocca **+** in alto a destra e **Clipboard**. Per aggiornare l’elenco in seguito, tocca il pulsante con le due frecce sulla scheda del profilo. Hiddify è sviluppato da altre persone e questo progetto non lo controlla.

<div class="caution" role="note"><p>Questi server gratuiti li gestiscono sconosciuti che vedono quali siti apri. Non inserire password e non aprire la banca tramite questi server.</p></div>

Altri dettagli: [VPN gratuita su iPhone senza computer](iphone-without-computer.it.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Non funziona?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Prova il metodo successivo</button>
    <button type="button" class="station iphone-prev" hidden>Metodo precedente</button>
    <a class="iphone-alt-link" href="it-does-not-work.it.html" hidden>Apri la guida di aiuto</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>La scelta migliore per te</span></p>

## Karing (la seconda app se Hiddify non funziona)

Usa **Karing** se Hiddify non è nel tuo App Store, non si connette o se vuoi usare l’automazione con Comandi Rapidi su iPhone descritta sotto. Karing è gratuita (sviluppatore Supernova Nebula LLC, iOS o iPadOS 15.0 o successivo).

1. Installa [Karing](https://apps.apple.com/app/id6472431552) dall’App Store.
2. Apri la [pagina dei server](https://proxyworkbench.com/servers.it.html) sull’iPhone e tocca **Copia link** nella riga del paese che preferisci (evita il tuo paese). Se GitHub non si apre, tieni premuto il dito sul link **specchio** accanto e copia quello.
3. Apri Karing e tocca **Accept & Continue**. Scegli la lingua e tocca **Next** in alto a destra. Sotto **Country Or Region** scegli il paese in cui ti trovi. Tocca **Next**, poi **Done** nell’ultima schermata senza cambiare altro. Il menu per aggiungere un elenco si apre da solo.
4. Tocca **Import From Clipboard** e consenti di incollare se l’iPhone lo chiede.
5. Nella schermata **Add Profile Link** l’indirizzo è già compilato. Se **Remark** è vuoto, scrivi un nome qualsiasi. Tocca il segno di spunta in alto a destra, attendi **Added successfully** e tocca **Ok**.
6. Tocca la freccia in alto a sinistra per tornare alla schermata principale, poi tocca il pulsante rotondo con lo scudo rosso in basso. Quando l’iPhone chiede della configurazione VPN, tocca **Consenti** e inserisci il codice.
7. Quando lo scudo diventa verde, apri il sito o l’app che ti serve.

Per spegnere la VPN, tocca lo stesso scudo. Karing aggiorna l’elenco da solo ogni 12 ore. Per aggiornarlo a mano, apri **My Profiles** e tocca la nuvola con la freccia. Controlla il nome dello sviluppatore nell’App Store (Supernova Nebula LLC) per non installare un’app simile a pagamento.

<div class="caution" role="note"><p>Questi server gratuiti li gestiscono sconosciuti che vedono quali siti apri. Non inserire password e non aprire la banca tramite questi server.</p></div>

Altri dettagli: [VPN gratuita su iPhone senza computer](iphone-without-computer.it.md#se-hiddify-non-è-nel-tuo-app-store).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Non funziona?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Prova il metodo successivo</button>
    <button type="button" class="station iphone-prev" hidden>Metodo precedente</button>
    <a class="iphone-alt-link" href="it-does-not-work.it.html" hidden>Apri la guida di aiuto</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="la tua chiave" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>La scelta migliore per te</span></p>

## La tua chiave o il tuo server

Se hai già un link di un server (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) o un abbonamento `https://`, aggiungilo direttamente sull’iPhone. Funziona senza computer e continua a funzionare quando esci di casa.

1. Copia l’intera riga, dalla prima all’ultima lettera.
2. Installa **Hiddify Proxy & VPN** dall’[App Store](https://apps.apple.com/app/id6596777532) (sviluppatore Holistic Resilience). Se non c’è nel tuo App Store, installa [Karing](https://apps.apple.com/app/id6472431552) (sviluppatore Supernova Nebula LLC).
3. In Hiddify tocca **+** in alto a destra e **Clipboard** (consenti di incollare se richiesto). In Karing apri **My Profiles** (o il menu di aggiunta), tocca **Import From Clipboard**, scrivi un nome in **Remark** se è vuoto e tocca il segno di spunta in alto a destra.
4. Tocca il grande pulsante di connessione (in Karing, lo scudo rotondo). Quando l’iPhone chiede della configurazione VPN, tocca **Consenti** e inserisci il codice.
5. Apri il sito o l’app che ti serve.

**Hai un proxy a pagamento con login e password, o vuoi che il computer prepari il codice QR?** Apri Proxy Workbench sul computer, scegli **Internet**, premi **Ho un proxy personale**, incolla la riga e premi **Verifica e connetti**. Poi premi **Tutti i metodi e le impostazioni**, **Connetti un telefono, una TV, una console o un router**, **iPhone e Apple TV** e **Con il mio server**. Inquadra il codice con la fotocamera dell’iPhone e segui la pagina.

Tieni privato il link: chiunque ce l’abbia può usare il tuo server. Il fornitore dell’hosting o del proxy vede dove va il traffico. Guide: [Collega il tuo server](i-have-a-key.it.md) · [Collega il mio proxy](own-proxy.it.md) · [Crea il tuo server](own-server.it.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Non funziona?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Prova il metodo successivo</button>
    <button type="button" class="station iphone-prev" hidden>Metodo precedente</button>
    <a class="iphone-alt-link" href="it-does-not-work.it.html" hidden>Apri la guida di aiuto</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="computer sullo stesso Wi-Fi" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>La scelta migliore per te</span></p>

## Tramite il computer sullo stesso Wi-Fi (un codice QR)

Non serve nessuna app sull’iPhone. Il computer resta acceso e condivide la sua connessione VPN con Safari e la maggior parte delle app sul Wi-Fi di casa. Non hai ancora Proxy Workbench? [Scaricalo per il computer](https://proxyworkbench.com/download.it.html).

1. Sul computer apri Proxy Workbench, scegli **Internet**, premi **Connetti** e attendi **Sei connesso**.
2. Premi **Tutti i metodi e le impostazioni**, poi **Connetti un telefono, una TV, una console o un router**, **iPhone e Apple TV** e **Senza app, con questo Wi-Fi**. Compare un codice QR.
3. Inquadra il codice con la fotocamera dell’iPhone e apri la pagina. Su quella pagina tocca **Copia l’indirizzo**.
4. Sull’iPhone apri **Impostazioni → Wi-Fi** e tocca la “i” accanto alla tua rete.
5. In fondo apri **Configura proxy**, scegli **Automatico**, incolla l’indirizzo in **URL** e tocca **Salva**.
6. Torna alla pagina sul telefono e tocca **Controlla**.

**Buono a sapersi:** chiamate, giochi, posta e alcune app di messaggistica saltano il computer (Telegram ha il suo pulsante sulla stessa pagina). Possono collegarsi fino a 8 dispositivi insieme. Se il computer si spegne o perde la connessione per circa un minuto e mezzo, l’iPhone torna silenziosamente alla connessione diretta. **Quando hai finito, rimetti Configura proxy su No** così i siti non si bloccano mentre il computer è spento.

<div class="caution" role="note"><p>Se il computer usa server gratuiti, li gestiscono sconosciuti che vedono quali siti apri. Non inserire password e non aprire la banca tramite questi server.</p></div>

Altri dettagli: [Connetti un iPhone: tre modi](phone-iphone.it.md#2-senza-app-con-questa-rete-wi-fi).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Non funziona?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Prova il metodo successivo</button>
    <button type="button" class="station iphone-prev" hidden>Metodo precedente</button>
    <a class="iphone-alt-link" href="it-does-not-work.it.html" hidden>Apri la guida di aiuto</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="il gateway di casa" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>La scelta migliore per te</span></p>

## Il gateway di casa (tutte le app, nessuna app su iPhone)

Questo metodo è per un computer Linux che resta acceso in casa ed è collegato al router con un cavo Ethernet (un NAS, un Raspberry Pi o un mini computer con Docker; vedi i [requisiti](home-gateway.it.md#fa-al-caso-mio)). Il Wi-Fi sul computer Linux non funziona e Docker su Windows e Mac non può dare a un container un indirizzo proprio nella rete di casa. Non si installa nulla sull’iPhone e tutto il traffico IPv4 delle app passa dal gateway mentre sei sul Wi-Fi di casa (disattiva IPv6 nel router così il traffico non lo aggira).

1. Scarica [compose.gateway.yml](../../compose.gateway.yml) in una cartella sul computer Linux.
2. Crea accanto un file `.env` con i valori di `ip route` (scrivi i valori tra apici singoli):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Hai una tua chiave o un tuo abbonamento? Inseriscilo in `PW_VPN_KEY='...'` ed elimina `PW_VPN_STRANGERS`.
3. Avvia il container: `docker compose -f compose.gateway.yml up -d`.
4. Attendi finché `docker compose -f compose.gateway.yml ps` mostra `healthy`.
5. Stampa i numeri esatti per il tuo iPhone:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Se il router assegna IPv6, disattiva prima IPv6 nelle impostazioni del router, altrimenti parte del traffico salta la VPN.

6. Sull’iPhone apri **Impostazioni → Wi-Fi** e tocca la “i” accanto alla rete di casa. Apri **Configura IP**, scegli **Manuale**, inserisci **Indirizzo IP**, **Maschera di sottorete** e **Router** dall’output sopra e tocca **Salva**. Poi apri **Configura DNS**, scegli **Manuale**, rimuovi i vecchi DNS, aggiungi l’indirizzo **DNS** dell’output e tocca **Salva**.

Quando esci di casa o vuoi tornare a internet normale, rimetti **Configura IP** e **Configura DNS** su **Automatico**. Se nessun server VPN risponde, il traffico IPv4 si ferma invece di uscire direttamente (con IPv6 disattivato nel router non esce nulla direttamente).

<div class="caution" role="note"><p>Con <code>PW_VPN_STRANGERS='yes'</code>, sconosciuti gestiscono i server e vedono quali siti apri (banche, servizi di pagamento, account venditore e servizi pubblici del nostro elenco passano direttamente, a meno che non attivi il mascheramento dell’indirizzo). Non inserire password e non aprire la banca tramite server gratuiti.</p></div>

Altri dettagli: [VPN per tutta la casa: console, TV, iPhone](home-gateway.it.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Non funziona?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Prova il metodo successivo</button>
    <button type="button" class="station iphone-prev" hidden>Metodo precedente</button>
    <a class="iphone-alt-link" href="it-does-not-work.it.html" hidden>Apri la guida di aiuto</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## Attivazione automatica

Puoi fare in modo che l’iPhone avvii la VPN quando apri una determinata app usando l’app **Comandi Rapidi** di Apple e **Karing**. Prima connettiti almeno una volta a mano dentro Karing così iOS salva la configurazione VPN.

1. Apri l’app **Comandi Rapidi** sull’iPhone e vai alla scheda **Automazione** in basso.
2. Tocca **+** per creare una nuova automazione, poi scegli **App**.
3. Scegli l’app che vuoi, lascia selezionato **Viene aperta**, scegli **Esegui immediatamente** e tocca **Avanti**.
4. Tocca **Nuova automazione vuota**, cerca **Karing**, aggiungi la sua azione per l’interruttore VPN e imposta **ON** su attivo.
5. Tocca **Fine**. Ora aprire quell’app chiede a Karing di connettersi. Per spegnere la VPN quando chiudi l’app, crea una seconda automazione con **Viene chiusa** e lo stesso interruttore spento.

**Tienila sempre connessa (Connetti su richiesta):** Karing supporta anche **Connetti su richiesta** di iOS. Apri **Impostazioni → VPN**, tocca la “i” accanto a **Karing** e attiva **Connetti su richiesta** (oppure **Always keep connected** dentro Karing).

**Su Hiddify:** Hiddify non offre un’azione di Comandi Rapidi per avviare la VPN quando si apre un’app, perché il suo tunnel iOS parte dall’interno dell’app (nelle impostazioni ha solo **Always-on VPN** per riconnettersi dopo una caduta). Se vuoi che la VPN si avvii all’apertura di una singola app, usa **Karing**. Nota che su alcune versioni di iOS l’interruttore di Karing in Comandi Rapidi può non aggiornare lo stato: se succede, attiva lo scudo dentro Karing.

</section>

Altre guide per iPhone: [tutte e cinque le app gratuite](iphone-apps.it.md) · [iPhone meno recente (iOS 12–14)](iphone-old.it.md) · [avvio automatico su Wi-Fi o per app](iphone-auto-vpn.it.md) · [escludere un’app dalla VPN](iphone-exclude-app.it.md) · [non funziona dopo un aggiornamento iOS](iphone-after-update.it.md) · [DNS cifrato e proxy Wi-Fi](iphone-dns-proxy.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
