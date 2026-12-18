---
name: obsidian-bases
description: Crea, aggiorna e valida viste database Obsidian Bases (`.base`) in `99 - Sistema/Basi/`. Usa questa skill quando wasdelo chiede una nuova tabella/vista dinamica su note, corsi, esami, scadenze, Note Atomiche o case study in Obsidian.
---

# Skill: Obsidian Bases (`.base`)

Gestisce i file `.base` in `99 - Sistema/Basi/` seguendo la sintassi YAML nativa di Obsidian Bases e lo schema delle proprietà del Second Brain di **wasdelo**.

## Struttura YAML di un file `.base`

```yaml
filters:
  and:
    - file.inFolder("03 - Risorse/Fonti")
    - file.ext == "md"

formulas:
  # Opzionale: campi calcolati (es. ritardo o punteggio)
  # esempio: giorni: '(today() - date(creato)).days'

properties:
  tipo:
    displayName: Tipo
  stato:
    displayName: Stato

views:
  - type: table
    name: Nome Vista
    filters:
      and:
        - tipo == "corso"
    order:
      - file.name
      - tipo
      - stato
    sort:
      - property: creato
        direction: DESC
```

## Chiavi e Costrutti Supportati

1. **`filters`** *(globale e per singola vista)*:
   - Combinatori booleani: `and`, `or`, `not` con liste di espressioni.
   - Funzioni file native:
     - `file.inFolder("Cartella")`
     - `file.ext == "md"`
     - `file.hasTag("area/comunicazione")`
     - `file.name`, `file.folder`, `file.mtime`, `file.ctime`
   - Confronti su proprietà YAML: `tipo == "atomica"`, `padronanza >= 3`, `stato != "archiviato"`.
2. **`properties`**:
   - Mappa ogni chiave frontmatter (o formula `formula.<nome>`) a `{ displayName: "Etichetta Leggibile" }`.
3. **`views`**:
   - `type`: `table` | `cards` | `list`.
   - `name`: titolo del tab in Obsidian.
   - `filters` *(opzionale)*: filtro specifico della vista.
   - `order`: elenco ordinato delle colonne da mostrare.
   - `sort` *(opzionale)*: lista di `{ property: "...", direction: "ASC" | "DESC" }`.
   - `groupBy` *(opzionale)*: `{ property: "...", direction: "ASC" | "DESC" }`.
   - `limit` *(opzionale)*: numero massimo di righe.

## Proprietà Standard del Second Brain di wasdelo

Usa sempre i nomi esatti presenti nei template in `99 - Sistema/Template/`:
- **Comuni:** `tipo`, `stato`, `area`, `creato`, `tags`
- **Corsi & Lezioni:** `docente_o_piattaforma`, `modulo`, `moodle_url`
- **Note Atomiche (SRS):** `fonte`, `ultima_revisione`, `prossimo_ripasso`, `intervallo_giorni`, `padronanza`
- **Progetti:** `scadenza`, `progetto`, `priorita`
- **Case Study & Esami:** `brand_o_ente`, `anno`, `canale`, `corso`, `docente`, `data_esame`, `modalita`

## Validazione prima della consegna

1. Salva le nuove viste in `99 - Sistema/Basi/<Nome>.base`.
2. Controlla che il YAML sia valido (nessuna tabulazione, indentazione a 2 spazi coerente, stringhe con `:` o caratteri speciali racchiuse tra virgolette).
3. Registra eventuali nuove basi rilevanti in `99 - Sistema/Log Conoscenza.md`.
