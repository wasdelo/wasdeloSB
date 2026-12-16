---
tipo: fonte
autore: "Tiago Forte, Andy Matuschak, Andrej Karpathy, Obsidian, LangChain, Microsoft"
anno: 2026
stato: in-corso
area: "[[MOC - Informatica e AI]]"
creato: 2026-12-11
tags:
  - fonte/ricerca
  - area/informatica
  - sistema/ai
---

# Ricerca — Second Brain, AI Second Brain e LLM Wiki (2026)

> **Tesi centrale:** Nel 2026 il Second Brain evolve da archivio statico di note manuali a **esoscheletro cognitivo agentico** (*AI Second Brain* / *LLM Wiki*), dove agenti locali compilano e mantengono un grafo Markdown persistente mentre l'utente concentra il proprio sforzo su sintesi critica, decisioni e ripasso attivo.

## 1. Fondamenti classici
- **Building a Second Brain (Tiago Forte):** metodologia centrata sull'azione basata sul ciclo **CODE** (*Capture, Organize, Distill, Express*) e sulla struttura **PARA** (*Projects, Areas, Resources, Archives*), secondo cui *"il cervello serve ad avere idee, non a immagazzinarle"*.
- **Evergreen Notes & Zettelkasten (Andy Matuschak):** note atomiche, orientate al concetto e densamente collegate per far evolvere il pensiero nel tempo (*"better thinking"*, non solo *"better note-taking"*).
- **Anti-pattern documentati:** *Collector's Fallacy* (accumulare senza assimilare), **paradosso della manutenzione** (i costi di gestione crescono più del valore delle note) e **cognitive offloading passivo** (delegare all'AI anche la comprensione).

## 2. Svolta 2026: *The AI Second Brain* e *LLM Wiki*
- **Tiago Forte — *The AI Second Brain* (marzo–settembre 2026):** ripensamento del metodo intorno agli **agent harness** locali (agenti che leggono file e agiscono sul computer) e al **Master Prompt** (profilo cognitivo che allinea l'AI a obiettivi e stile dell'utente — implementato qui in [[Profilo wasdelo]]).
- **Andrej Karpathy — *LLM Wiki* (aprile 2026):** invece di ricalcolare ogni volta via RAG sui documenti grezzi, l'agente compila un wiki Markdown persistente su 3 strati (**Fonti grezze immutabili**, **Wiki compilato dall'AI**, **Schema `AGENTS.md`**) con due file cardine (`index.md`, `log.md`) e tre operazioni: **Ingest**, **Query** (risalvare nel wiki le risposte migliori) e **Lint** (audit periodico di orfani, contraddizioni e link mancanti).
- **LangChain OpenWiki Brains (luglio 2026) & Microsoft `llmwiki` v1.1.0 (novembre 2026):** framework e MCP/skill dedicati (`/wiki-ingest`, `/wiki-ask`, `/wiki-lint`, `/wiki-fix`, `/wiki-save`).
- **Obsidian 2026 (v1.15.0 / Connectors, ottobre–novembre 2026):** lancio di **Obsidian Connectors / Skills** (anche per Antigravity), **Bases** (`.base` database nativi su YAML/proprietà), **Obsidian CLI / Headless** e rendering Mermaid 12.1.0 con Pele.
- **Frontend & Tooling suggeriti nel corso IED (`11/12/2026`):** per dialogare con il proprio Second Brain sono stati segnalati **Onyx** (`github.com/onyx-dot-app/onyx`) e **Open WebUI** (`github.com/open-webui/open-webui`), insieme a un ventaglio di repository AI/memoria/agenti tra cui `Graphicle` (già integrato nel vault), `Graphify`, `ai-memory`, `Hy-Memory`, `durable-harness`, `TokenEconomizer` e `HyperFrames`.

## 🔗 Collegamenti al Second Brain
- **Area:** [[MOC - Informatica e AI]]
- **Sistema & Implementazione locale:** [[AGENTS]], [[Log Conoscenza]], [[Profilo wasdelo]], [[wasdelo brain OS]]
- **Concetti correlati:** [[Note Atomiche e Connessioni Bidirezionali]], [[Principio dell'Elaborazione Attiva]], [[Politica degli Strumenti e Effetti Biopolitici]]

## 🌐 Fonti primarie consultate
- Tiago Forte (Forte Labs): *Building a Second Brain Overview*, *Introducing The AI Second Brain* (13/03/2026), *The AI Second Brain Is Back* (12/08/2026).
- Andy Matuschak: *Evergreen notes*.
- Obsidian Docs: *Roadmap*, *Connectors / Skills*, *Changelog 1.15.0* (22/10/2026), *Bases syntax*.
- LangChain (*Introducing OpenWiki Brains*, 10/07/2026), Microsoft (*llmwiki v1.1.0*, 11/11/2026), Sébastien Dubois (*PKM Anti-Patterns*, 09/06/2026).
