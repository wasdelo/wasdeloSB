---
tipo: sistema
piattaforma: "LEARN IED (Moodle)"
url: "https://learn.ied.it/my/"
ultimo_sync: 2026-12-07
ultimo_promemoria: 2026-12-07
tags:
  - sistema/sync
  - area/comunicazione
---

# Sync Moodle IED (`learn.ied.it`)

Registro di sincronizzazione semi-automatica tra i corsi selezionati su **LEARN IED** (`https://learn.ied.it/my/`) e il Second Brain, usato per evitare duplicati (controllo per nome file e prefisso SHA-256) nei controlli futuri.

## Corsi Monitorati

| Corso su Moodle | ID | URL Moodle | Nota Corso | Cartella Allegati |
| --- | --- | --- | --- | --- |
| Fondamenti di Marketing Culturale UD 1 (Tartaglia) | 6882 | https://learn.ied.it/course/view.php?id=6882 | [[Corso - Fondamenti di Marketing Culturale]] | `99 - Sistema/Allegati/Fondamenti di Marketing Culturale/` |
| Diritto dell'Informazione e della Comunicazione Digitale (Salvini) | 6831 | https://learn.ied.it/course/view.php?id=6831 | [[Corso - Diritto dell'Informazione e della Comunicazione Digitale]] | `99 - Sistema/Allegati/Diritto dell'Informazione e della Comunicazione Digitale/` |
| Metodologia Progettuale della Comunicazione Visiva UD 3 (Di Loreto) | 6879 | https://learn.ied.it/course/view.php?id=6879 | [[Corso - Metodologia Progettuale della Comunicazione Visiva]] | `99 - Sistema/Allegati/Metodologia Progettuale della Comunicazione Visiva/` |
| Elementi di Storia della Comunicazione Sociale UD 2 (Bastianetto) | 6887 | https://learn.ied.it/course/view.php?id=6887 | [[Corso - Elementi di Storia della Comunicazione Sociale]] | `99 - Sistema/Allegati/Elementi di Storia della Comunicazione Sociale/` |

## Registro File Sincronizzati (Moodle → Second Brain)

| Corso | File | Tipo | SHA-256 (12) | Sync | Stato |
| --- | --- | --- | --- | --- | --- |
| Marketing Culturale (6882) | [[FOND. DI MARKETING CULTURALE_Tartaglia, DAgati.pdf]] | PDF | `0e9b99e17b01` | 2026-12-07 | Già presente prima del sync (saltato) |
| Diritto dell'Informazione (6831) | [[02_DIRITTO DELL_INFORMAZIONE E DELLA COM. DIGITALE_Salvini.pdf]] | PDF | `f37e0ef85fa5` | 2026-12-07 | Importato |
| Diritto dell'Informazione (6831) | [[Diritto dell’Informazione e della Comunicazione — Lezione 1.pptx]] | PPTX | `6dc3cb57ec58` | 2026-12-07 | Importato |
| Metodologia Progettuale (6879) | [[1. MASTERIntoduzione alla Brand Strategy 1.pdf]] | PDF | `b0d1dfa9b19a` | 2026-12-07 | Importato |
| Metodologia Progettuale (6879) | [[introduzione alla brand communication_link.pptx]] | PPTX | `c576524eeed3` | 2026-12-07 | Importato |
| Storia Com. Sociale (6887) | [[ELEMENTI DI STORIA DELLA COM. SOCIALE_Natella, Bastianetto.docx.pdf]] | PDF | `bfe64e30eba8` | 2026-12-07 | Importato |
| Storia Com. Sociale (6887) | [[Lezione_1_2_Notizia_e_Comunicato.pdf]] | PDF | `9fb3208c6eca` | 2026-12-07 | Importato |

## Note per il Prossimo Sync
- Al 2026-12-07 nessun corso aveva nuovi avvisi nel forum *Avvisi* né consegne/questionari aperti.
- Per verificare eventuali novità in seguito, usa direttamente il comando `/sync-moodle` (oppure `/sync-moodle solo controllo` per un controllo senza download): leggerà questo registro, aprirà `https://learn.ied.it/my/` tramite browser integrato, confronterà i file pubblicati con questa tabella e scaricherà solo gli elementi assenti o con hash diverso.
