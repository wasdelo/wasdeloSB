---
name: sync-moodle
description: >-
  Sincronizza i corsi monitorati su LEARN IED (https://learn.ied.it/my/) con il Second Brain:
  controlla nuovi materiali, avvisi e consegne, deduplica i file via SHA-256, scarica e sintetizza
  slide e documenti in 03 - Risorse/Fonti/, aggiorna le MOC in 02 - Aree/ e il registro in
  99 - Sistema/Sync Moodle IED.md. Usa questa skill quando wasdelo invoca /sync-moodle o chiede
  di controllare, aggiornare o sincronizzare Moodle IED.
---

# Sync Moodle IED (`/sync-moodle`)

Workflow ripetibile e sicuro per tenere allineato il Second Brain con i materiali pubblicati sui corsi monitorati di **LEARN IED** (`https://learn.ied.it/my/`), evitando duplicati e mantenendo leggero il contesto.

Script di supporto incluso: [vault_sync_tools.pl](./scripts/vault_sync_tools.pl) (eseguibile con `perl` standard macOS, senza dipendenze esterne).

---

## Modalità d'uso

- **`/sync-moodle`** *(default)*: controllo completo di tutti i corsi monitorati + download e importazione automatica dei soli file nuovi (deduplicati via SHA-256) + creazione/aggiornamento note, MOC e registro.
- **`/sync-moodle solo controllo`** *(o `check`)*: inventaria nuovi file, avvisi, questionari e consegne su Moodle confrontandoli con il registro, **senza scaricare né modificare file nel vault**.
- **`/sync-moodle <corso o URL>`**: controlla solo il corso indicato; se non è ancora presente nella tabella `Corsi Monitorati` di `99 - Sistema/Sync Moodle IED.md`, chiedi conferma o aggiungilo al registro insieme alla sua Nota Corso e cartella allegati.

---

## Sicurezza e Accesso Browser

1. **Zero credenziali in chat o nel vault:** non chiedere, leggere né salvare mai username o password di **wasdelo**.
2. **Browser subagent dedicato (`flash`):** usa sempre il subagent `browser` con `Model: "flash"`.
   - Se nella conversazione attiva esiste già un browser subagent aperto su `learn.ied.it`, riutilizzalo tramite `send_message` con il suo `conversationId` (non usare mai `kill` su un browser subagent idle).
   - Altrimenti avvia un nuovo `browser` subagent (`Role: "Moodle IED Sync Browser"`, `Model: "flash"`).
3. **Login manuale di wasdelo:** se la sessione Moodle è scaduta o mostra la pagina di login, fai mettere in pausa il subagent, chiedi a **wasdelo** di autenticarsi manualmente nel pannello browser e, appena conferma, riprendi la stessa sessione con `send_message`.
4. **Verifica host:** controlla sempre gli origin visitati e le evidenze riportate rispetto a `BROWSER_HOST_FACTS` prima di dichiarare esiti o contenuti.

---

## Procedura Operativa

### Fase 1 — Leggi il registro del vault
Leggi `99 - Sistema/Sync Moodle IED.md` per ottenere:
- l'elenco dei **Corsi Monitorati** (ID Moodle, URL, `[[Nota Corso]]`, cartella in `99 - Sistema/Allegati/`),
- l'elenco dei **File Sincronizzati** con i rispettivi prefissi SHA-256 a 12 caratteri.

Se vuoi verificare lo stato attuale degli allegati locali prima di iniziare, esegui:
```sh
perl ".agents/skills/sync-moodle/scripts/vault_sync_tools.pl" hashes
```

### Fase 2 — Ispezione dei corsi su Moodle
Delega al subagent `browser` (`Model: "flash"`) l'apertura di `https://learn.ied.it/my/` e la visita di ogni corso monitorato (o solo del corso richiesto):
- Controlla in ogni corso:
  - *Generale → Avvisi* (nuovi annunci),
  - *Documentazione e risorse* (*Materiale didattico*, *Materiale condiviso*, eventuali forum materiali),
  - *Questionari* e *Consegne* (nuove attività o scadenze).
- Ignora eventuali duplicati o corsi archiviati (es. categorie `SCARTI_*`).
- Chiedi al subagent di restituire la lista esatta dei file e degli avvisi/consegne trovati per ogni ID corso.

### Fase 3 — Confronto, Download e Deduplicazione
1. Confronta quanto trovato su Moodle con `99 - Sistema/Sync Moodle IED.md`.
2. **Se l'utente ha richiesto `solo controllo` / `check`:** mostra un riepilogo chiaro delle novità trovate (nuovi file, avvisi, consegne) e fermati senza scaricare né modificare file.
3. **Se non ci sono novità:** aggiorna solo `ultimo_sync` nel frontmatter YAML di `99 - Sistema/Sync Moodle IED.md` e comunica a **wasdelo** che tutti i corsi sono già allineati.
4. **Se ci sono file candidati nuovi:**
   - Fai scaricare i soli file mancanti dal subagent `browser` nella cartella downloads del `browser_sandbox`.
   - Verifica ogni file scaricato tramite hash SHA-256 contro `99 - Sistema/Allegati/`:
     ```sh
     perl ".agents/skills/sync-moodle/scripts/vault_sync_tools.pl" check-file "<percorso_file_scaricato>"
     ```
   - Se l'output è `DUPLICATE`: **non importarlo** negli allegati; se mancava nel registro (es. importato prima manualmente), annotalo nella tabella di `99 - Sistema/Sync Moodle IED.md` come già presente.
   - Se l'output è `NEW`: copialo in `99 - Sistema/Allegati/<Corso>/` ripristinando il **nome file originale pubblicato su Moodle** (il browser sandbox può sostituire spazi e punteggiatura con `_`).

### Fase 4 — Lettura e Sintesi (Contesto Leggero)
Segui sempre `AGENTS.md` (Regola 4) e la skill `pdf-smart` per non saturare la finestra di contesto:
- **PDF ≤ 10 pagine:** leggi direttamente con `read_file`.
- **PDF > 10 pagine:** delega lettura e sintesi a subagent `research` (`Model: "flash"`, in parallelo se ci sono più file indipendenti), chiedendo riassunto strutturato, concetti chiave, casi pratici e 3–5 domande di Active Recall.
- **File `.pptx`:** estrai testo slide per slide e link esterni (es. YouTube) con:
  ```sh
  perl ".agents/skills/sync-moodle/scripts/vault_sync_tools.pl" pptx-text "<percorso_file.pptx>"
  ```
  Se il deck è lungo (oltre ~15 slide), salva/passa il testo estratto a un subagent `research` (`Model: "flash"`) per la sintesi.
- **Materiali complementari:** se due file appartengono alla stessa lezione (es. un `.pdf` di slide e un `.pptx` con i soli link video collegati), uniscili in **un'unica nota lezione** evitando duplicati.

### Fase 5 — Aggiornamento Note, MOC e Registro
1. Crea in `03 - Risorse/Fonti/` le nuove note seguendo `99 - Sistema/Template/Template - Nota Corso o Lezione.md`:
   - `Corso - <Nome Corso>.md` (`tipo: corso`, includendo `moodle_url`) se è un corso nuovo,
   - `Lezione <N> - <Titolo>.md` (`tipo: lezione`) per ogni nuova lezione o dispensa, con collegamenti `[[wikilink]]` (senza `.md`), embed/link al file originale in allegati e sezione **Domande di Ripasso (Active Recall)**.
2. **Non sovrascrivere note esistenti** di **wasdelo**: aggiungi in modo chirurgico solo i collegamenti alle nuove lezioni nella rispettiva Nota Corso e nelle MOC pertinenti in `02 - Aree/` (es. `[[MOC - Comunicazione e Marketing]]`, `[[MOC - Informatica e AI]]`).
3. Aggiorna `99 - Sistema/Sync Moodle IED.md`:
   - imposta `ultimo_sync` alla data odierna (`YYYY-MM-DD`) — questo azzera automaticamente il conteggio dei 7 giorni per il promemoria settimanale all'avvio sessione configurato in `.agents/hooks.json`,
   - aggiungi una riga nella tabella `Registro File Sincronizzati` per ogni file controllato/importato (con prefisso SHA-256 a 12 caratteri),
   - aggiorna `## Note per il Prossimo Sync` con eventuali avvisi, scadenze o consegne rilevate.

### Fase 6 — Verifica Finale e Chiusura
Esegui il controllo integrità su tutte le note create o modificate:
```sh
perl ".agents/skills/sync-moodle/scripts/vault_sync_tools.pl" verify "<nota_1.md>" "<nota_2.md>" ...
```
Assicurati che il risultato riporti:
- `Duplicate hashes: 0`
- `YAML errors: 0`
- `Broken wikilinks: 0`

Nella risposta finale a **wasdelo**:
- Elenca in modo sintetico cosa è stato trovato, importato o saltato per corso.
- Inserisci link `file://` cliccabili per tutte le note create o aggiornate (con spazi e caratteri speciali percent-encoded nell'URL).
- Se sono stati importati nuovi materiali o create più note, ricorda esplicitamente a **wasdelo** di eseguire `/compact` per mantenere leggero il contesto.
