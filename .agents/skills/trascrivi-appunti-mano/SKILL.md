---
name: trascrivi-appunti-mano
description: >-
  Trascrive foto di appunti presi a mano su carta (singole pagine o album multi-pagina anche di materie miste),
  riconosce automaticamente la materia/corso/area di ogni singola pagina confrontandola con la tassonomia attiva
  del Second Brain e cataloga gli appunti nelle note e MOC appropriate (o in Inbox se ambigui).
  Usa questa skill quando wasdelo invia foto di appunti manoscritti da Telegram o in chat, o invoca /trascrivi-appunti-mano.
---

# Trascrivi e Cataloga Appunti Presi a Mano

Segui questa procedura ogni volta che **wasdelo** invia una o più foto di appunti manoscritti (da Telegram o direttamente in chat) senza specificare la materia.

---

## 1. Carica la tassonomia viva del Second Brain

Prima di classificare qualsiasi pagina, ispeziona dinamicamente la struttura attiva del vault per rilevare eventuali nuovi corsi, aree o progetti aggiunti dopo la creazione di questa skill:
- `03 - Risorse/Fonti/Corso - *.md` (corsi attivi e programmi)
- `02 - Aree/**/MOC - *.md` (Mappe di Contenuto per area)
- `01 - Progetti/Indice Progetti.md` (progetti attivi)

### Mappa di orientamento rapido (stato attuale del vault)

| Materia / Corso / Area | Docenti / Codice | Parole chiave e argomenti tipici |
| --- | --- | --- |
| `[[Corso - Fondamenti di Marketing Culturale]]` | Alessandro Tartaglia, Sara D'Agati — ABLE69 | strategia/design/tecnologia (modello Z-X-Y), tektologia, ingressione, Bogdanov, Bourdieu, capitale simbolico, Burroughs, Deleuze, Calvino, Caronia, Chesbrough, Open Innovation, speculative design, design fiction, Trans Europe Halles, city branding, marketing territoriale, rigenerazione urbana, festival diffusi |
| `[[Corso - Diritto dell'Informazione e della Comunicazione Digitale]]` | Avv. Enrico Salvini — ABLE70 | Artt. 15 e 21 Cost., diffamazione, diritto di cronaca/critica/satira, riservatezza, privacy, diritto all'oblio, diritto d'immagine, responsabilità ISP, DSA (Digital Services Act), diritto d'autore, IA generativa, AI Act, marchi, brevetti, nomi a dominio, pubblicità ingannevole/comparativa, AGCOM, Codice di Autodisciplina Pubblicitaria (IAP), influencer marketing |
| `[[Corso - Metodologia Progettuale della Comunicazione Visiva]]` | Chiara Di Loreto — UD 3 | brand strategy, brand communication, brand equity, sistema semiotico, artefatto culturale polisemico, appropriazione culturale, brand activism, casi Nike, Apple, Pepsi, Dove, Tesla, Coca-Cola, Technogym, Patek Philippe, rhode, e.l.f. |
| `[[Corso - Elementi di Storia della Comunicazione Sociale]]` | Andrea Natella, Laura Bastianetto — ABPC68 | pubbliche relazioni (PR), ufficio stampa, notizia, news values, notiziabilità, comunicato stampa, cartella stampa, rassegna stampa, crisis communication, comunicazione non convenzionale, guerrilla marketing, ambient communication, culture jamming, la città come medium, spazio urbano, arte pubblica, Lynch, Gehl, Peverini, Cova |
| Aree generali & Progetti | Vari | `[[MOC - Comunicazione e Marketing]]`, `[[MOC - Informatica e AI]]`, `[[MOC - Letture, Filosofia e Lingue]]`, e progetti elencati in `01 - Progetti/Indice Progetti.md` (es. *Trans Europe Halles*) |

---

## 2. Lettura visiva e trascrizione fedele (pagina per pagina)

1. Apri **ogni immagine** con `read_file` in ordine progressivo (`Pagina 1`, `Pagina 2`, ...).
2. Rileva subito gli indizi contestuali presenti sul foglio: data annotata, titolo, intestazione, nome del docente/corso, autori o casi citati, numero di pagina.
3. Trascrivi il testo in Markdown pulito rispettando fedelmente gerarchie visive, elenchi puntati/numerati, termini sottolineati o riquadrati (rendendoli in **grassetto**), citazioni e definizioni.
4. Converti eventuali schemi, mappe concettuali, diagrammi a blocchi con frecce o tabelle disegnate a mano in blocchi `mermaid` (`flowchart TD` o `flowchart LR`) oppure in tabelle Markdown.
5. **Zero allucinazioni:** non inventare né completare parole dubbie. Segna le parole illeggibili come `[parola illeggibile]` e i termini incerti come `termine? [da verificare]`. Se presenti, elencali anche in una sezione dedicata nella nota finale.

---

## 3. Classificazione automatica pagina per pagina (multi-materia)

Classifica **ogni singola pagina indipendentemente**, confrontando concetti, nomi propri, lessico e riferimenti con la tassonomia viva del Second Brain.

- Usa la continuità con la pagina precedente **solo** se la pagina successiva prosegue chiaramente la stessa frase, lo stesso elenco o lo stesso schema senza cambio di argomento.
- **Album multi-materia:** se un batch di foto contiene pagine di materie diverse, **raggruppa solo le pagine appartenenti alla stessa materia/argomento** e **separa automaticamente** quelle di materie diverse in note distinte.
- **Foglio misto (2 materie su una stessa pagina):** se una singola pagina fisica contiene due sezioni chiaramente distinte per materia, crea o aggiorna entrambe le note incorporando la stessa immagine `![[...]]` e specificando quale porzione del foglio (es. metà superiore / metà inferiore) appartiene a ciascuna materia.

### Livelli di confidenza

- **`alta`**: tema, autori o lessico combaciano in modo univoco con un corso, un'area o un progetto del vault → cataloga direttamente in `03 - Risorse/Fonti/` e collega a corso/lezione/MOC.
- **`media`**: c'è una materia più probabile ma esistono sovrapposizioni plausibili → cataloga nella nota della materia più probabile, aggiungi il tag `stato/da-verificare`, inserisci un cross-link alla materia alternativa sotto `## 🔗 Collegamenti` e segnala esplicitamente il dubbio a **wasdelo**.
- **`bassa`**: pagina troppo generica, frammentaria o trasversale senza chiari agganci → salva in `00 - Inbox/Appunti a mano - Da classificare - YYYY-MM-DD - <Titolo>.md` con tag `stato/da-confermare`, indicando le **2 materie candidate** più probabili e chiedendo conferma a **wasdelo**.

---

## 4. Catalogazione non distruttiva e integrazione nel vault

1. **Controlla duplicati prima di scrivere:**
   - Verifica con `rg` se l'immagine allegata (`<nome_file>`) è già incorporata in una nota esistente oppure se nel prompt è indicato `allegato_gia_presente: sì`.
   - Se l'allegato risulta già trascritto/presente in una nota esistente, **avvisa wasdelo** indicando la nota trovata invece di creare un duplicato (salvo sua richiesta esplicita di ritrascrivere).
   - Cerca anche per titolo/argomento per evitare note duplicate. **Non eliminare né sovrascrivere note esistenti** dell'utente.
2. **Percorso e nome file della nuova nota:**
   - Confidenza `alta` o `media`: `03 - Risorse/Fonti/Appunti a mano - <Nome Breve Materia> - <Argomento o Data>.md`
   - Confidenza `bassa`: `00 - Inbox/Appunti a mano - Da classificare - <YYYY-MM-DD> - <Titolo>.md`
   - Mantieni nomi leggibili in italiano, evitando caratteri vietati da Obsidian/macOS (`:`, `/`, `\`, `?`, `*`, `<`, `>`, `|`, `"`).
3. **Struttura e frontmatter YAML obbligatori:**

```markdown
---
tipo: appunti-mano
materia: "<Nome Materia o Area>"
corso: "[[Corso - ...]]"
area: "[[MOC - ...]]"
data_appunti: ""
creato: YYYY-MM-DD
confidenza_classificazione: alta
fonte: telegram-foto
allegati:
  - "99 - Sistema/Allegati/Telegram/<file>.jpg"
tags:
  - fonte/appunti-mano
  - area/<slug-area>
  - materia/<slug-materia>
  - stato/da-distillare
---

# Appunti a mano — <Materia>: <Titolo>

- **Corso / Contesto:** [[Corso - ...]]
- **Area:** [[MOC - ...]]
- **Data sugli appunti:** YYYY-MM-DD *(oppure non indicata)*
- **Classificazione:** `alta` — <breve motivazione basata sui concetti letti>

## 🧭 Sintesi Rapida
- ...

## 📝 Trascrizione Strutturata

### Pagina 1
![[<file_1>.jpg]]

<Trascrizione fedele in Markdown + eventuali diagrammi Mermaid o tabelle>

## ❓ Parole o Passaggi da Verificare
*(Includi questa sezione solo se ci sono parole `[da verificare]` o `[parola illeggibile]`)*
- ...

## 💡 Spunti per Note Atomiche
- ...

## 🔗 Collegamenti
- Corso: [[Corso - ...]]
- Area: [[MOC - ...]]
```

*(Se confidenza `media`, aggiungi `stato/da-verificare` ai tag; se `bassa`, imposta `corso: ""`, `area: ""`, usa tag `inbox/appunti-mano` e `stato/da-confermare`.)*

4. **Collegamenti append-only (solo se confidenza `alta` o `media`):**
   - Nella nota `03 - Risorse/Fonti/Corso - *.md` corrispondente, aggiungi `- [[Appunti a mano - ...]]` nella sezione `## ✍️ Appunti presi a mano` (se la sezione non esiste ancora, creala subito prima di `## 🔗 Collegamenti`).
   - Se nel corso esiste già una `Lezione ...md` con stesso argomento o data, aggiungi `- Appunti a mano: [[Appunti a mano - ...]]` nella sua sezione `## 🔗 Collegamenti`.
   - Nella MOC di riferimento (`02 - Aree/.../MOC - *.md`), aggiungi il wikilink `[[Appunti a mano - ...]]` sotto il corso corrispondente o sotto `## 📚 Fonti Principali`.

---

## 5. Formato della risposta finale

- **Se la richiesta arriva da Telegram:** rispondi in italiano in modo conciso e ben leggibile su schermo mobile, **senza link `file://`**. Per ogni pagina o gruppo di pagine indica:
  1. Materia riconosciuta, livello di confidenza e motivazione in una riga.
  2. Nome/percorso della nota creata e collegamenti aggiornati (`Corso`, `Lezione`, `MOC`).
  3. 3–5 punti chiave estratti dalla trascrizione.
  4. Eventuali parole `[da verificare]` (se presenti).
  5. Promemoria finale che **wasdelo** può rispondere direttamente in chat se vuole spostare una pagina in un'altra materia o correggere un termine.
- **Se la richiesta arriva direttamente in chat Antigravity:** usa la stessa sintesi includendo link cliccabili `file://` alle note create e aggiornate.
