---
description: Regole di lavoro per il Second Brain di wasdelo (vault PARA + Note Atomiche).
---

# Regole del Second Brain

Quando operi in questo workspace:

1. **Struttura del Vault (PARA + Note Atomiche)**
   - `00 - Inbox/`: catture rapide e appunti grezzi da smistare.
   - `01 - Progetti/`: progetti attivi con scadenza o obiettivo finito; aggiorna `01 - Progetti/Indice Progetti.md` quando ne crei o chiudi uno.
   - `02 - Aree/`: ambiti continui e rispettive Mappe di Contenuto (`MOC - *.md`).
   - `03 - Risorse/Fonti/`: schede di libri, articoli, paper, video e corsi.
   - `03 - Risorse/Note Atomiche/`: concetti permanenti (1 concetto = 1 nota), scritti con parole chiare e collegati tramite `[[wikilink]]`.
   - `04 - Archivio/`: progetti conclusi e materiali non più attivi.
   - `05 - Daily/`: note giornaliere (`YYYY-MM-DD.md`).
   - `99 - Sistema/Template/`: usa sempre la struttura e il frontmatter YAML dei template esistenti come riferimento.

2. **Convenzioni di Scrittura e Collegamento**
   - Usa **wikilink Obsidian** (`[[Nome Nota]]`) senza estensione `.md`.
   - Mantieni i nomi dei file leggibili in italiano, evitando caratteri speciali non validi (`:`, `/`, `\`, `?`, `*`).
   - Usa tag minuscoli e coerenti nel frontmatter YAML (`area/...`, `fonte/...`, `stato/...`).
   - Quando aggiungi una Nota Atomica consolidata, collegala ad almeno una nota correlata e alla MOC appropriata in `02 - Aree/`.

3. **Sicurezza sui Dati**
   - Non eliminare né sovrascrivere note esistenti dell'utente senza conferma esplicita; preferisci aggiungere sezioni o creare nuove note collegate.
   - Prima di creare una nota su un concetto, cerca nel vault (`rg`) per verificare se esiste già una nota simile da arricchire.

4. **Gestione del Contesto**
   - Mantieni leggero il contesto durante il lavoro nel vault (letture mirate su righe/pagine necessarie invece di caricare interi PDF o file lunghi senza necessità).
   - Al termine di blocchi di lavoro corposi (es. importazione di PDF, creazione di più note o distillazione) o quando la conversazione diventa lunga, avvisa esplicitamente **wasdelo** di eseguire `/compact` per alleggerire il contesto (poiché l'agente non può eseguire slash command in autonomia).

5. **Profilo, Log Conoscenza & Lint (AI Second Brain 2026)**
   - Usa `99 - Sistema/Profilo wasdelo.md` come riferimento di stile, contesto Master IED e preferenze operative.
   - Registra le operazioni rilevanti (ingest, distillazioni, ricerche salvate, audit) in `99 - Sistema/Log Conoscenza.md` e verifica periodicamente la salute del grafo con la skill `/lint-vault`.

<!-- graphicle:start (added by graphicle setup; graphicle disconnect removes it) -->
## Graphicle
Use the `graphicle` MCP server for where or how something works, for questions across files or history, and before changing unfamiliar code: `recall_project` or `query_graph` with the question, then `get_node` and `get_neighbors` for one symbol; answers cite file and lines. For an exact identifier you already know, grep is enough.
Without the server, run `graphicle context "<question>"` in a terminal.
<!-- graphicle:end -->
