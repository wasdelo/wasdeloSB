---
name: distilla-e-collega
description: >-
  Trasforma note grezze in Inbox o appunti di Fonti/Corsi in Note Atomiche permanenti dentro
  03 - Risorse/Note Atomiche/, aggiungendo collegamenti bidirezionali [[wikilink]] e aggiornando
  le Mappe di Contenuto (MOC) in 02 - Aree/. Usa questa skill quando wasdelo chiede di distillare,
  organizzare, collegare o trasformare appunti in note atomiche.
---

# Distilla e Collega (Inbox / Fonti -> Note Atomiche)

Segui questa procedura per trasformare materiale grezzo o bibliografico in conoscenza permanente e connessa:

## Passaggi

1. **Leggi la nota sorgente e mappa il vault:**
   - Leggi per intero la nota in `00 - Inbox/` o `03 - Risorse/Fonti/` indicata da wasdelo.
   - Elenca i file esistenti in `03 - Risorse/Note Atomiche/` e `02 - Aree/` per individuare concetti già presenti e MOC rilevanti.

2. **Identifica i concetti atomici:**
   - Estrai 1–5 concetti distinti, autonomi e riutilizzabili (1 concetto = 1 nota).
   - Evita note troppo generiche: dai a ogni nota un titolo chiaro e specifico.

3. **Crea o aggiorna le Note Atomiche:**
   - Usa la struttura di `99 - Sistema/Template/Template - Nota Atomica.md`.
   - Scrivi ogni spiegazione con linguaggio chiaro, sintetico e fedele alla fonte senza copiare passivamente blocchi lunghi.
   - Imposta `fonte: "[[Nome Nota Fonte]]"` e `area: "[[MOC - ...]]"`.

4. **Crea collegamenti bidirezionali:**
   - Nella sezione `## 🔗 Collegamenti` della nuova Nota Atomica, inserisci almeno 1 link verso la MOC e link verso altre Note Atomiche correlate.
   - Aggiorna la sezione `## 🔗 Note Atomiche Collegate` della nota fonte originale.
   - Aggiorna la sezione `## 💡 Note Atomiche Collegate` nella MOC pertinente in `02 - Aree/`.

5. **Verifica:**
   - Controlla con `rg` che tutti i `[[wikilink]]` creati puntino a nomi di file esistenti nel vault.
