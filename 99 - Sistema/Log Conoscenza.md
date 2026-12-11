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
