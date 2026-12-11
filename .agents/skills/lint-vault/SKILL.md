---
name: lint-vault
description: Esegue l'audit periodico del Second Brain stile LLM Wiki: verifica YAML, wikilink rotti, note orfane, fonti da distillare, collegamenti tra Note Atomiche e ponti concettuali tra i corsi, registrando l'esito in 99 - Sistema/Log Conoscenza.md. Usa questa skill quando wasdelo invoca /lint-vault o chiede di controllare la salute o la coerenza del vault.
---

# Lint Vault (Audit di Salute & Coerenza del Second Brain)

Mantieni il Second Brain sano nel tempo evitando accumuli non distillati, note isolate o contraddizioni concettuali tra i corsi.

## Procedura in 4 passi

1. **Diagnostica automatica (`lint_vault.py`):**
   - Esegui `python3 ".agents/skills/lint-vault/scripts/lint_vault.py" --json`.
   - Leggi `health_score`, `yaml_errors`, `broken_wikilinks`, `orphan_notes`, `pending_distillation`, `sparse_atomic`, `review_due` e `duplicate_attachments`.

2. **Analisi qualitativa (contraddizioni & ponti trasversali):**
   - Controlla se esistono note o ricerche recenti salvate senza collegamenti alle MOC di `02 - Aree/` o ai corsi in `03 - Risorse/Fonti/`.
   - Individua **ponti trasversali** mancanti tra corsi diversi (es. *Diritto dell'Informazione* ↔ *Brand Activism / Co-creazione* ↔ *Marketing Culturale / Forme Giuridiche*).

3. **Proposta o applicazione sicura dei fix:**
   - **Non eliminare né sovrascrivere** mai note esistenti di **wasdelo** senza conferma esplicita.
   - Correggi eventuali wikilink rotti, aggiungi link mancanti verso MOC o Note Atomiche correlate, oppure segnala esattamente cosa resta in `00 - Inbox/` / `stato/da-distillare`.
   - Verifica sempre le note modificate con `perl ".agents/skills/sync-moodle/scripts/vault_sync_tools.pl" verify <file...>`.

4. **Aggiorna il log cronologico (`99 - Sistema/Log Conoscenza.md`):**
   - Accoda in fondo una voce nel formato `## [YYYY-MM-DD] lint | Audit Second Brain (Health X/100)` con i risultati principali e gli interventi eseguiti.
   - Rispondi a **wasdelo** in italiano con un riepilogo sintetico e i link `file://` ai file aggiornati.
