---
name: json-canvas
description: Crea e aggiorna mappe visive Obsidian in formato JSON Canvas 1.0 (`.canvas`) per corsi del Master, Note Atomiche, collegamenti concettuali e Project Work. Usa questa skill quando wasdelo chiede una mappa concettuale visiva, un canvas, una lavagna o uno schema a nodi in Obsidian.
---

# Skill: JSON Canvas 1.0 (`.canvas`)

Genera file `.canvas` validi secondo la specifica aperta **JSON Canvas 1.0**, pronti per essere aperti direttamente in Obsidian senza errori di rendering o sovrapposizioni.

## Struttura Top-Level

Ogni file `.canvas` è un oggetto JSON con due array:

```json
{
  "nodes": [],
  "edges": []
}
```

## Regole per i Nodi (`nodes`)

Ogni nodo deve avere:
- `id`: stringa esadecimale univoca di 16 caratteri (es. `"a1b2c3d4e5f60001"`).
- `type`: `"text"` | `"file"` | `"link"` | `"group"`.
- `x`, `y`: coordinate intere del vertice in alto a sinistra (può essere negativo).
- `width`, `height`: dimensioni intere positive in pixel.
- `color` *(opzionale)*: preset `"1"` (rosso), `"2"` (arancione), `"3"` (giallo), `"4"` (verde), `"5"` (ciano), `"6"` (viola) oppure esadecimale `"#RRGGBB"`.

### Tipi di nodo
1. **`text`**:
   - `text`: testo Markdown valido (su una o più righe con `\n`).
2. **`file`**:
   - `file`: percorso relativo esatto dalla root del vault (es. `"03 - Risorse/Fonti/Corso - Fondamenti di Marketing Culturale.md"`).
   - `subpath` *(opzionale)*: ancora interna (es. `"#🧠 Concetti Principali"`).
3. **`link`**:
   - `url`: URL completo `https://...`.
4. **`group`**:
   - `label` *(opzionale)*: titolo del contenitore visivo (es. nome del corso o modulo).
   - `background` *(opzionale)*: percorso relativo di un'immagine nel vault.
   - `backgroundStyle` *(opzionale)*: `"cover"` | `"ratio"` | `"repeat"`.

## Regole per i Collegamenti (`edges`)

Ogni arco in `edges` deve avere:
- `id`: stringa esadecimale univoca di 16 caratteri.
- `fromNode`, `toNode`: `id` esatti di nodi esistenti in `nodes`.
- `fromSide`, `toSide` *(opzionali)*: `"top"` | `"right"` | `"bottom"` | `"left"`.
- `fromEnd`, `toEnd` *(opzionali)*: `"none"` | `"arrow"` (default: `fromEnd: "none"`, `toEnd: "arrow"`).
- `color` *(opzionale)*: `"1"`–`"6"` o `"#RRGGBB"`.
- `label` *(opzionale)*: etichetta sintetica della relazione (es. `"applica"`, `"contrasta"`, `"integra"`).

## Regole di Layout Pulito (Obbligatorie)

1. **Nessuna sovrapposizione:** mantieni almeno `40px`–`60px` di margine tra nodi adiacenti e almeno `40px` di padding interno dentro ogni `group`.
2. **Dimensioni leggibili:**
   - Card `text` brevi: `width: 280–360`, `height: 120–200`.
   - Nodi `file` (Note Atomiche / Lezioni / Corsi): `width: 320–400`, `height: 180–260`.
   - `group` contenitore: calcola `x, y, width, height` in base al bounding box dei nodi figli + padding.
3. **Ordine di rendering:** inserisci i `group` all'inizio di `nodes` (così restano sullo sfondo rispetto ai nodi interni).
4. **Riferimenti reali:** verifica sempre che ogni percorso in `node.file` esista realmente nel vault (`ls` / `Path.is_file()`).

## Dove salvare & Validazione

- Mappe di un corso o argomento: `02 - Aree/<Area>/Mappa - <Titolo>.canvas` oppure `01 - Progetti/<Progetto>.canvas` se legate a un progetto attivo.
- Prima di concludere:
  1. Valida la sintassi JSON (`python3 -m json.tool <file.canvas> >/dev/null`).
  2. Verifica che tutti gli `id` siano unici, che `fromNode`/`toNode` esistano e che nessun nodo `file` punti a un percorso inesistente.
  3. Registra la creazione in `99 - Sistema/Log Conoscenza.md`.
