---
name: cattura-nota
description: >-
  Cattura appunti rapidi, link, estratti di libri, paper, articoli o appunti di lezione
  nel Second Brain scegliendo la cartella e il template corretto tra Inbox, Fonti, Corso o Daily.
  Usa questa skill quando wasdelo chiede di salvare, annotare o archiviare un nuovo contenuto nel vault.
---

# Cattura Nota nel Second Brain

Segui questi passaggi per salvare un nuovo contenuto senza attrito e nel formato corretto:

## Passaggi

1. **Classifica il tipo di contenuto:**
   - Pensiero veloce, bozza o link grezzo da valutare -> `00 - Inbox/`
   - Libro, articolo, paper, video o podcast -> `03 - Risorse/Fonti/` (segui `99 - Sistema/Template/Template - Nota Fonte (Libro-Articolo-Paper).md`)
   - Appunto di lezione, modulo o corso -> `03 - Risorse/Fonti/` (segui `99 - Sistema/Template/Template - Nota Corso o Lezione.md`)
   - Nota del giorno -> `05 - Daily/YYYY-MM-DD.md` (segui `99 - Sistema/Template/Template - Daily Note.md`)
   - Nuovo progetto con obiettivo e scadenza -> `01 - Progetti/` (segui `99 - Sistema/Template/Template - Progetto.md` e aggiungi il link in `01 - Progetti/Indice Progetti.md`)

2. **Evita duplicati:**
   - Prima di creare il file, cerca con `rg` parole chiave o titolo nel vault per verificare che la fonte non esista già.

3. **Compila il frontmatter YAML:**
   - Imposta la data corrente (`YYYY-MM-DD`), l'area di riferimento (`[[MOC - ...]]`) se chiara, e tag coerenti (`#fonte/...`, `#area/...`, `#stato/da-distillare`).
   - Se mancano metadati (es. anno o autore), lascia `""` senza inventare dati.

4. **Verifica finale:**
   - Controlla che il file creato abbia frontmatter YAML valido, titolo leggibile e link cliccabile nella risposta finale.
