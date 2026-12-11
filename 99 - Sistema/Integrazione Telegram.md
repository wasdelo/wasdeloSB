---
tipo: sistema
stato: attivo
creato: 2026-12-09
tags:
  - sistema/integrazione
  - sistema/telegram
---

# Integrazione Telegram ↔ Second Brain

Collegamento bidirezionale locale tra **Telegram** e il tuo Second Brain tramite **Sidecar Antigravity** (`Telegram Second Brain`), senza server esterni né porte aperte.

## Attivazione iniziale (una tantum)

1. Su Telegram apri `@BotFather`, invia `/newbot` e copia il token generato.
2. Nel Terminale del Mac esegui lo script di setup:
   ```bash
   bash ~/.gemini/config/sidecars/telegram-second-brain/setup.sh
   ```
   Lo script verifica il bot, rileva il tuo `chat_id` e salva le credenziali solo fuori dal vault (`~/.gemini/antigravity/sidecar_data/telegram-second-brain/data/telegram.env`, permessi `600`).
3. In **Antigravity** apri la sezione **Automazioni / Sidecar**, attiva **Telegram Second Brain** e associa il progetto **Second Brain**.

## Come usarlo ogni giorno

- **Foto di appunti presi a mano (singole o album multi-pagina, anche senza didascalia):** salvate in `99 - Sistema/Allegati/Telegram/` (con conversione automatica `.heic`/`.tiff` → `.jpg` e deduplicazione SHA-256), lette visivamente da Antigravity tramite la skill `/trascrivi-appunti-mano` (`.agents/skills/trascrivi-appunti-mano/SKILL.md`), trascritte e classificate automaticamente **pagina per pagina** nella materia, corso o area corretta (o in `00 - Inbox/` con richiesta di conferma se ambigue).
- **Salvataggio rapido senza AI (altri file o `/inbox`):** inviare PDF, documenti o vocali senza didascalia oppure aggiungere `/inbox` nella didascalia di una foto per archiviarla subito in `00 - Inbox/` senza passare dalla trascrizione AI.
- **Messaggio di testo o file non-immagine con didascalia:** l'eventuale file viene archiviato in `00 - Inbox/`, poi il messaggio viene inviato all'agente Antigravity sul workspace *Second Brain* e la risposta torna nella stessa chat Telegram.
- **Comandi disponibili su Telegram:**
  - `/start` o `/aiuto` — riepilogo comandi
  - `/inbox <testo>` — salva una nota rapida in `00 - Inbox/` senza passare dall'AI (usabile anche come didascalia di una foto)
  - `/nuova` — azzera la sessione attiva per iniziare una nuova conversazione Antigravity
  - `/stato` — mostra il conteggio delle note in `00 - Inbox/`, il percorso del vault e la sessione attiva

## Note operative e sicurezza

- **Solo tu puoi usarlo:** tutti i messaggi provenienti da `chat_id` non presenti in `TELEGRAM_ALLOWED_CHAT_ID` vengono ignorati.
- **Nessun segreto nel vault:** token e `chat_id` non vengono mai scritti dentro la cartella del Second Brain.
- **Funzionamento:** il bot gira localmente mentre il Mac e Antigravity sono accesi; se invii messaggi mentre il Mac è spento, Telegram li mantiene in coda fino a 24 ore e li consegna al riavvio.

---
← Torna a [[Home]] · [[Guida al Second Brain]]
