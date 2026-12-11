---
name: sync-mail-ied
description: Sincronizza le email e gli allegati della casella IED collegata (via plugin Gmail in sola lettura) con il Second Brain, deduplicando per Message ID e SHA-256 e filtrando spam e credenziali. Usa questa skill quando wasdelo invoca /sync-mail-ied o chiede di controllare/aggiornare le email IED nel vault.
---

# Sync Mail IED

Workflow ripetibile e sicuro per acquisire le comunicazioni IED (corsi, workshop, Career Service, biblioteca, segreteria) dentro `03 - Risorse/Mail IED/` mantenendo aggiornato `99 - Sistema/Sync Mail IED.md`.

## Regole di Sicurezza & Privacy (Obbligatorie)
1. **Mai su GitHub pubblico:** `03 - Risorse/Mail IED/`, `99 - Sistema/Sync Mail IED.md` e `99 - Sistema/Allegati/` devono restare in `.gitignore`. Non committare mai contenuti di email private.
2. **Zero credenziali o allarmi sicurezza:** lo script filtra automaticamente email con password o avvisi di sicurezza account (`skipped-security`) e promozioni esterne (`skipped-noise`). Non trascrivere mai password o indirizzi email privati nei file tracciati o in chat.
3. **Sola lettura Gmail:** usa solo comandi `gmail readonly` (non eliminare, spostare nel cestino o inviare email senza conferma esplicita di **wasdelo**).

## Procedura in 3 passi

1. **Sincronizzazione incrementale (`sync_mail_ied.py`):**
   - Esegui:
     ```bash
     python3 ".agents/skills/sync-mail-ied/scripts/sync_mail_ied.py" --json
     ```
   - Lo script legge `99 - Sistema/Sync Mail IED.md` per saltare i Message ID già elaborati, scarica i nuovi allegati reali in `99 - Sistema/Allegati/Mail IED/` con deduplicazione **SHA-256**, e crea una scheda Markdown per ogni nuova email rilevante in `03 - Risorse/Mail IED/`.

2. **Analisi e collegamenti nel Second Brain (solo se `new_imported` non è vuoto):**
   - Verifica se ci sono comunicazioni con **scadenze urgenti**, call per workshop, indicazioni sui corsi del Master IED o sul tirocinio/project work.
   - Se opportuno, aggiungi collegamenti `[[wikilink]]` verso la nota del corso corrispondente in `03 - Risorse/Fonti/` o verso un progetto attivo in `01 - Progetti/`.
   - Registra un riepilogo sintetico **solo numerico/tematico** (senza nomi reali o indirizzi privati) in `99 - Sistema/Log Conoscenza.md` nel formato:
     `## [YYYY-MM-DD] sync-mail | Aggiornamento Mail IED (+N email, +K allegati)`

3. **Risposta sintetica a wasdelo:**
   - Rispondi in italiano rivolgendoti sempre a **wasdelo**, riepilogando le novità trovate, eventuali scadenze imminenti e i link `file://` alle nuove note importate. Se non ci sono novità, conferma brevemente che la casella è già aggiornata.
