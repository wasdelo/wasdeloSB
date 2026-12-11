---
tipo: guida
stato: attivo
creato: 2026-12-07
tags:
  - sistema/guida
---

# 📖 Guida al Second Brain

Questo sistema è progettato per **ridurre l'attrito nella cattura** e **massimizzare la comprensione nello studio**, combinando **PARA** (per progetti e responsabilità) e **Note Atomiche** (per conoscenza duratura).

---

## 1. Struttura delle Cartelle

| Cartella | Scopo | Cosa ci metti |
| :--- | :--- | :--- |
| `00 - Inbox/` | Punto d'ingresso unico | Appunti veloci, citazioni, link, bozze da smistare |
| `01 - Progetti/` | Obiettivi con una fine | Esami, corsi in corso, ricerche, progetti specifici |
| `02 - Aree/` | Ambiti continui | Materie e aree di interesse con le rispettive **MOC** |
| `03 - Risorse/Fonti/` | Note bibliografiche | Schede di libri, paper, articoli, podcast, lezioni |
| `03 - Risorse/Note Atomiche/` | Conoscenza permanente | 1 concetto = 1 nota, scritta con parole tue e collegata |
| `04 - Archivio/` | Memoria fredda | Progetti conclusi o fonti non più attive |
| `05 - Daily/` | Diario di studio | Note giornaliere (`YYYY-MM-DD`) |
| `99 - Sistema/` | Infrastruttura | Template (`Template/`) e allegati (`Allegati/`) |

---

## 2. Come usare i due livelli dello studio

### Livello A — Nota Fonte (`03 - Risorse/Fonti/`)
Quando leggi un libro, un articolo o un paper, **non copiare tutto a caso**. Crea una scheda usando `Template - Nota Fonte (Libro-Articolo-Paper)` e annota:
- Perché lo stai leggendo (domanda guida)
- I 3–5 punti chiave con parole tue
- Eventuali citazioni testuali rilevanti (con numero di pagina/sezione)

### Livello B — Nota Atomica (`03 - Risorse/Note Atomiche/`)
Quando un concetto merita di essere ricordato e riutilizzato in più contesti:
1. Crea una nota separata con un **titolo chiaro e affermativo** (es. `Principio della elaborazione attiva` oppure `Effetto della ripetizione dilazionata`).
2. Spiega il concetto in **5–15 righe** con parole tue.
3. Aggiungi **almeno 2 collegamenti** (`[[...]]`) verso altre note o verso la MOC di riferimento (es. `[[MOC - Informatica e AI]]`).
4. Cita la nota fonte nel campo `fonte:` del frontmatter.

---

## 3. Convenzioni di Frontmatter e Tag

Ogni nota inizia con un blocco YAML standard:

```yaml
---
tipo: atomica | fonte | corso | progetto | moc | daily
stato: bozza | in-corso | consolidata | archiviata
area: "[[MOC - Informatica e AI]]"
creato: YYYY-MM-DD
tags:
  - area/informatica
  - stato/bozza
---
```

### Tag consigliati (sempre minuscoli)
- **Area:** `#area/informatica`, `#area/letture`, `#area/comunicazione`
- **Tipo contenuto:** `#fonte/libro`, `#fonte/paper`, `#fonte/articolo`, `#fonte/corso`
- **Stato elaborazione:** `#stato/da-distillare`, `#stato/bozza`, `#stato/consolidata`

---

## 4. Routine consigliata (leggera e sostenibile)

- **Ogni giorno (2 min):** annota nella Daily Note cosa stai studiando o leggendo e butta i pensieri veloci in `00 - Inbox/`.
- **Una volta a settimana (15 min):** svuota `00 - Inbox/`, trasforma gli spunti migliori in Note Atomiche e aggiornane i link nelle MOC.
- **Prima di un esame o progetto:** chiedi ad Antigravity di generare una sintesi o un quiz di ripasso basato sulle tue note.
