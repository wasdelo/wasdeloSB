---
tipo: sistema
stato: attivo
creato: 2026-12-11
tags:
  - sistema/log
  - sistema/automazione
---

# 📜 Log Conoscenza — Second Brain

Registro cronologico append-only delle principali operazioni di ingest, distillazione, ricerca e lint del vault (ispirato al pattern *LLM Wiki*).

## [2026-12-07] setup | Struttura PARA, Moodle Sync & Primo Nucleo Atomico
- Inizializzata architettura PARA + Note Atomiche in [[Home]] e [[Guida al Second Brain]].
- Sincronizzati i 4 corsi del Master IED su LEARN IED (`Salvini 6831`, `Tartaglia 6882`, `Di Loreto 6879`, `Bastianetto 6887`) in [[Sync Moodle IED]].
- Create le prime Note Atomiche su *Fondamenti di Marketing Culturale* (Tartaglia) e bibliografia teorica.

## [2026-12-09] ingest+distill | 28 Foto Appunti a Mano, Schema Bastianetto & 12 Note Atomiche
- Attivato ponte [[Integrazione Telegram]] e skill `/trascrivi-appunti-mano`: trascritte 28 pagine manoscritte su tutti e 4 i corsi senza duplicati SHA-256.
- Generato lo Schema Riassuntivo PDF A4 di [[Corso - Elementi di Storia della Comunicazione Sociale]].
- Distillate 12 nuove Note Atomiche fondamentali (totale: 20 Note Atomiche) collegate alle 3 MOC e alle 14 fonti.

## [2026-12-11] system+upgrade | Progetti, `wasdelo brain OS` & 7 Evoluzioni 2026
- Collegati [[Ricerca Trans Europe Halles (TEH)]] e [[Project Work Marketing Culturale (07-05)]] in [[Indice Progetti]].
- Lanciato [[wasdelo brain OS]] legato al workspace (avvio via hook, auto-spegnimento 15 min, logo `W + cervello`).
- Implementate le 7 evoluzioni 2026: `/lint-vault`, [[Profilo wasdelo]], campi SRS sulle Note Atomiche, *Query-to-Wiki* con [[Ricerca - Second Brain e LLM Wiki (2026)]], 3 *Obsidian Bases* in `99 - Sistema/Basi/`, Cattura URL + Ripasso + Grafo in `wasdelo brain OS` e gli Schemi PDF di tutti e 4 i corsi.

## [2026-12-11] backup | Repository GitHub Pubblico (`wasdeloSB`)
- Inizializzato repository Git locale (`main`) con esclusione degli allegati pesanti (`99 - Sistema/Allegati/`), file di runtime e cache Obsidian in `.gitignore`.
- Caricato il Second Brain sul repository pubblico GitHub `wasdeloSB` (`https://github.com/wasdelo/wasdeloSB`, 99 file iniziali, ~3.2 MB) con autenticazione salvata nel Portachiavi macOS (`osxkeychain`).

## [2026-12-11] backup | Sync GitHub (Backup Second Brain — 2026-12-11 13:02)
- Caricata versione corrente su branch `main` da `wasdelo brain OS`.

## [2026-12-11] sync-mail | Collegamento & Acquisizione Mail IED (+19 email, +13 allegati)
- Collegato account Gmail IED in sola lettura e attivata skill `/sync-mail-ied` + sezione `Mail IED` e bottone `Sync Mail IED` in [[wasdelo brain OS]].
- Importate **19** comunicazioni IED in `03 - Risorse/Mail IED/` con **13** allegati deduplicati via SHA-256 in `99 - Sistema/Allegati/Mail IED/`, filtrate **9** email (credenziali/sicurezza/promo), esclusi dati privati da GitHub pubblico via `.gitignore`.
- Attivato controllo automatico periodico ogni 2 ore per i nuovi arrivi.

## [2026-12-11] backup | Sync GitHub (Backup Second Brain — 2026-12-11 14:34)
- Caricata versione corrente su branch `main` da `wasdelo brain OS`.


## [2026-12-11] system+app | App Desktop macOS (`wasdelo brain OS.app`)
- Compilata app macOS nativa (`WKWebView` + `Cocoa` + `AVFoundation`) in `.agents/brain-os/macos-app/` e installata sul Desktop (`~/Desktop/wasdelo brain OS.app`) con icona personalizzata **W-brain**.
- Avvio automatico in background del server locale, keep-alive mentre la finestra è aperta, selettore file nativo, autorizzazione microfono e apertura link esterni nel browser/Obsidian.


## [2026-12-11] ingest+distill | Lezione G03 (`G03_deck_teorico.pdf`) & +3 Note Atomiche
- Archiviato `G03_deck_teorico.pdf` in `99 - Sistema/Allegati/Fondamenti di Marketing Culturale/` e creata [[Lezione G03 - Costruire mondi possibili]].
- Distillate 3 nuove Note Atomiche (totale: 23 Note Atomiche) su *Worldbuilding situato / worlding*, *Ways of Worldmaking / iperstizione progettuale* e *Vincolo combinatorio / igiene progettuale*, aggiornando [[Corso - Fondamenti di Marketing Culturale]], le due MOC e [[Project Work Marketing Culturale (07-05)]].


## [2026-12-11] sync-mail | Aggiornamento Mail IED (+2 email, +3 allegati)
- Importate **2** nuove comunicazioni nell'area *Career & Tirocinio* (modulistica e cartella condivisa per l'adesione al Career Service Master a.a. 26/27) con **3** allegati deduplicati in `99 - Sistema/Allegati/Mail IED/`.


## [2026-12-11] system+upgrade | Grafo dei Concetti 2.0 in `wasdelo brain OS`
- Potenziato il grafo interattivo di [[wasdelo brain OS]] con filtro predefinito di conoscenza pura (+ toggle opzionali `Mail IED` e `Sistema`), zoom/pan con rotella/trackpad e anti-sovrapposizione etichette.
- Aggiunte modalità **Cluster Corsi** e **Padronanza SRS**, pannello **Ispettore** con focus locale `1°`/`2° grado`, ricerca percorso minimo **A→B**, collegamento bidirezionale diretto (`POST /api/graph/link`) e scoperta **Ponti AI**.


## [2026-12-12] ingest | +3 Libri consigliati (Corso Tartaglia)
- Copiati da `Libri consigliati Tartaglia` in `99 - Sistema/Allegati/Fondamenti di Marketing Culturale/`: `FlexibleVisualSystem-MartinLorenz.pdf`, `l'alta leggibilità non esiste.pdf` e `timeo introduzione alla realtà promo.pdf` (originale lasciato intatto sulla Scrivania).
- Create le schede [[Lorenz - Flexible Visual Systems]], [[Perondi - L'alta leggibilità (non) esiste]] e [[Camurri - Introduzione alla realtà]], collegate a [[Corso - Fondamenti di Marketing Culturale]] e alle due MOC.

## [2026-12-13] backup | Sync GitHub (Backup Second Brain — 2026-12-13 12:49)
- Caricata versione corrente su branch `main` da `wasdelo brain OS`.


## [2026-12-15] system+whatsapp | Collegamento WAHA Docker & Sezione `WhatsApp` in `wasdelo brain OS`
- Configurato ponte in sola lettura tra il container Docker locale `waha` (`http://127.0.0.1:3000`, engine `NOWEB`), la skill `/sync-whatsapp` e [[wasdelo brain OS]].
- Aggiunta la sezione **WhatsApp** nella barra laterale con QR code integrato per il login, selezione dei gruppi monitorati, webhook live su `/api/whatsapp/webhook`, filtro rumore, deduplicazione Message ID / SHA-256 e pulsante **Cataloga con AI**; esclusi dati privati (`03 - Risorse/WhatsApp/` e `99 - Sistema/Sync WhatsApp.md`) dal repository pubblico tramite `.gitignore`.

## [2026-12-15] sync-moodle+system | Sync Moodle (+4 materiali) & Funzionamento Standalone `wasdelo brain OS`
- Completato `/sync-moodle` sui 4 corsi IED: importate e sintetizzate [[Lezione 2 - Diritto dell'Informazione, Servizi Media e Protezione Dati]] (`Diritto_dell_Informazione_e_della_Comunicazione_Lezione_2_15.12.2026.pptx` + `19681_07_2019.pdf`) e [[Lezione 2 - Fondamenti di Brand Positioning]] (`2. FondamentI di Brand Positioning 1 copia.pdf` + `fondamenti di Brand Positioning link.pptx`); saltato 1 duplicato rinominato (`f37e0ef85fa5`).
- Risolto il bug dei job OS/App (`agent_env.json` gestito dagli hook) e resi nativi **Sync Moodle** (`.agents/skills/sync-moodle/scripts/sync_moodle_ied.py` con credenziali nel Portachiavi macOS via UI), **Sync Mail IED** e **Lint Vault** anche fuori da Antigravity.

## [2026-12-15] backup | Sync GitHub (Backup Second Brain — 2026-12-15 18:02)
- Caricata versione corrente su branch `main` da `wasdelo brain OS`.
- **2026-12-15 — Aggiornamento Schemi PDF:** rigenerati 4 schemi corso (`Schema Riassuntivo - Diritto dell'Informazione (Salvini).pdf`, `Schema Riassuntivo - Storia della Comunicazione Sociale (Bastianetto).pdf`, `Schema Riassuntivo - Fondamenti di Marketing Culturale (Tartaglia).pdf`, `Schema Riassuntivo - Metodologia Progettuale e Brand Communication (Di Loreto).pdf`).

## [2026-12-16] whatsapp+distill | Analisi Messaggi Gruppo Corso (11 e 16 dic)
- Analizzate le catture locali del gruppo WhatsApp del corso (senza esporre numeri o dati personali nei file tracciati): confermato lo stato dei testi di [[Corso - Fondamenti di Marketing Culturale]] ([[Perondi - L'alta leggibilità (non) esiste]] **obbligatorio per tutti entro l'esame** `07/05/2027`, [[Lorenz - Flexible Visual Systems]] opzionale, [[Camurri - Introduzione alla realtà]] lettura libera non d'esame).
- Creata [[Goodman - Vedere e costruire il mondo]] (*Ways of Worldmaking*, PDF già archiviato) come libro individuale assegnato a wasdelo per la *Disputatio* di rientro (`G04 · 15/01/2027`), aggiornando [[Project Work Marketing Culturale (07-05)]], [[MOC - Comunicazione e Marketing]] e [[MOC - Letture, Filosofia e Lingue]].
- Integrati i link a frontend Second Brain (`Onyx`, `Open WebUI`, `fmhy.net/reading`, lista repo AI dallo screenshot) in [[Corso - Fondamenti di Marketing Culturale]] e [[Ricerca - Second Brain e LLM Wiki (2026)]], e collegato in [[Corso - Elementi di Storia della Comunicazione Sociale]] lo spunto su Andrea Natella / *Luther Blissett* (*la Repubblica*, 10/12/2026) per il futuro modulo di comunicazione *guerrilla*.

## [2026-12-16] backup | Sync GitHub (Backup Second Brain — 2026-12-16 14:09)
- Caricata versione corrente su branch `main` da `wasdelo brain OS`.

## [2026-12-17] backup | Sync GitHub (Backup Second Brain — 2026-12-17 12:16)
- Caricata versione corrente su branch `main` da `wasdelo brain OS`.

## [2026-12-18] sistema | Nuove Skill Obsidian e Template Mirati
- Aggiunte skill `.agents/skills/json-canvas/SKILL.md` e `.agents/skills/obsidian-bases/SKILL.md`.
- Aggiunti template `99 - Sistema/Template/Template - Case Study e Campagna.md`, `99 - Sistema/Template/Template - Scheda Esame.md` e vista `99 - Sistema/Basi/Esami e Case Study.base`.
