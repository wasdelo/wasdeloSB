---
tipo: sistema
stato: attivo
url: "http://127.0.0.1:4321"
creato: 2026-12-11
tags:
  - sistema/ui
  - sistema/automazione
---

# wasdelo brain OS

Pannello di controllo locale in **Dark Mode** per gestire il Second Brain in modo visivo e immediato affiancando Obsidian.

## 🌐 Accesso & Avvio
- **App Desktop macOS:** `~/Desktop/wasdelo brain OS.app` (app nativa con icona **W-brain** sul Desktop, avvia automaticamente il server locale e resta attiva senza barra browser; ricompilabile con `.agents/brain-os/macos-app/build_app.sh`)
- **URL locale:** `http://127.0.0.1:4321` *(avviato automaticamente in background anche quando apri questo workspace tramite `.agents/hooks.json`)*
- **Spegnimento automatico:** si arresta automaticamente dopo **15 minuti di inattività** (quando cambi workspace o chiudi la scheda senza registrazioni né job AI in corso)
- **Launcher rapido:** `.agents/brain-os/open_app.sh`
- **Arresto manuale immediato:** `python3 ".agents/hooks/brain_os_lifecycle.py" stop`
- **Codice & sorgenti app macOS (legati al workspace):** `.agents/brain-os/`, `.agents/brain-os/macos-app/` e `.agents/hooks/brain_os_lifecycle.py`

## ⚡ Funzionalità Principali
1. **Inserimento Rapido File, Appunti & URL (Drag & Drop + Link):** trascina foto di appunti manoscritti (anche `.heic` iPhone, convertiti automaticamente in `.jpg`), slide PDF o documenti, oppure incolla un URL web (`Cattura URL`) scegliendo tra **Cataloga con AI** e **Salva subito** (con deduplicazione **SHA-256**).
2. **Studio Registrazione Lezione:** registrazione audio dal microfono con forma d'onda live, pausa/ripresa, salvataggio in `.m4a` dentro `99 - Sistema/Allegati/Registrazioni/` e trascrizione AI automatica nella nota lezione del corso.
3. **Sync Moodle, Mail IED & `Lint Vault`:** avvia la sincronizzazione di `learn.ied.it` (`/sync-moodle`), aggiorna la casella Gmail IED (`/sync-mail-ied`) oppure esegui l'audit immediato della salute del grafo (`/lint-vault`) con segnalazione di orfani, link rotti e note da distillare.
4. **Ripasso Spaziato (`Ripasso Oggi`) & `Grafo Concetti 2.0`:** sessioni Active Recall con algoritmo SM-2 sulle Note Atomiche (`ultima_revisione`, `prossimo_ripasso`, `padronanza`) e grafo interattivo con zoom/pan fluidi, filtro conoscenza pura (+ toggle `Mail IED` / `Sistema`), viste **Forze** / **Cluster Corsi** / **Padronanza SRS**, **Ispettore** con focus `1°`/`2° grado`, ricerca di **Percorsi A→B**, collegamento bidirezionale diretto (`[[wikilink]]`) e suggerimenti **Ponti AI**.
5. **Navigazione, `Mail IED`, `WhatsApp` (WAHA Docker), Schemi PDF & Lettore Rapido (`⌘K`):** esplora Corsi (tutti e 4 con pulsante `Schema PDF`), `Mail IED` (avvisi, workshop, bandi e allegati IED), `WhatsApp` (QR login integrato su WAHA Docker locale, scelta gruppi in sola lettura, webhook live, filtro rumore, deduplicazione SHA-256 e catalogazione AI), Note Atomiche, Progetti, Schemi PDF, Registrazioni, Inbox e Daily con anteprima Markdown, PDF inline e **Apri in Obsidian**.
6. **Sezione `GitHub` (`wasdelo/wasdeloSB`):** visualizza tutte le versioni caricate, rinomina il titolo di una versione (sincronizzando locale e GitHub) e carica la versione corrente con 1 clic.
7. **Console AI *Query-to-Wiki*:** quiz Active Recall, distillazione Inbox, chat diretta con Antigravity e pulsante **Salva nel Vault** su ogni risposta utile, registrato in [[Log Conoscenza]].

## 🔗 Collegamenti
- [[Home]]
- [[Sync Moodle IED]]
- [[Sync Mail IED]]
- [[Integrazione Telegram]]
- [[Profilo wasdelo]]
- [[Log Conoscenza]]
