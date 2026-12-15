---
name: sync-whatsapp
description: Collega il Second Brain a WAHA Docker per leggere, filtrare e archiviare in sola lettura i messaggi e gli allegati di gruppi WhatsApp selezionati. Usa questa skill quando wasdelo invoca /sync-whatsapp o chiede di leggere/catalogare messaggi WhatsApp nel vault.
---

# Sync WhatsApp (WAHA Docker)

Workflow sicuro e in **sola lettura** per acquisire avvisi, link, scadenze e materiali dai gruppi WhatsApp monitorati tramite il container locale `waha` (`http://127.0.0.1:3000`).

## Regole di Sicurezza & Privacy (Obbligatorie)
1. **Mai su GitHub pubblico:** `03 - Risorse/WhatsApp/`, `99 - Sistema/Sync WhatsApp.md`, `99 - Sistema/Allegati/` e `.agents/brain-os/.runtime/` devono restare in `.gitignore`.
2. **Zero segreti o numeri in chiaro:** la `WHATSAPP_API_KEY` vive esclusivamente in `.agents/brain-os/.runtime/whatsapp.json` (`chmod 0600`) e non va mai stampata in log, chat o note tracciate.
3. **Sola lettura verso WhatsApp:** il Second Brain legge i messaggi e scarica gli allegati, senza mai inviare messaggi o reazioni alle chat.

## Procedura Operativa

1. **Inizializzazione sessione e login QR:**
   - Avvia o aggiorna la sessione `default` con webhook verso `wasdelo brain OS`:
     ```bash
     python3 ".agents/skills/sync-whatsapp/scripts/sync_whatsapp.py" --init-session
     ```
   - **wasdelo** scansiona il QR code nella sezione **WhatsApp** di `wasdelo brain OS` (oppure dalla dashboard WAHA su `http://localhost:3000/dashboard`).

2. **Selezione del gruppo da monitorare:**
   - A login completato (`WORKING`), carica i gruppi con `--list-groups` (o dalla UI in **WhatsApp → Carica gruppi WhatsApp**) e salva quelli da seguire.

3. **Sincronizzazione & Catalogazione:**
   - I nuovi messaggi arrivano in tempo reale via webhook su `/api/whatsapp/webhook` e possono essere recuperati anche in backlog tramite `--sync`.
   - I messaggi banali (*"ok"*, *"grazie"*, sole emoji senza link/media) vengono filtrati automaticamente.
   - Le note giornaliere vengono salvate in `03 - Risorse/WhatsApp/YYYY-MM-DD - Nome Gruppo.md` e gli allegati in `99 - Sistema/Allegati/WhatsApp/` con deduplicazione **SHA-256**.
   - Quando **wasdelo** chiede di analizzare o catalogare i contenuti del gruppo (o preme **Cataloga con AI**), estrai scadenze, link utili e appunti collegandoli ai corsi in `03 - Risorse/Fonti/` o ai progetti in `01 - Progetti/` senza includere dati personali nei file tracciati su GitHub.
