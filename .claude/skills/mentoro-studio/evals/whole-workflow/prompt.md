---
tags: [skill-creator]
max_turns: 120
timeout_seconds: 2400
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebFetch, WebSearch, Agent]
---

Mach bitte ein neues Praxisbeispiel komplett fertig: „Mit KI einen Text in Leichte Sprache übertragen und prüfen“. Recherchieren, schreiben, unabhängig prüfen lassen, wenn nötig korrigieren und dann im Studio zur Freigabe einreichen. Die Website ist für diesen Auftrag http://localhost:8021 (Testsystem). Studio für diesen Auftrag: http://localhost:8021/de/studio/ (Testsystem). Der angemeldete Browser-Tab wird mit `node .claude/evals/tab.js <goto|eval|text|click|shot> whole …` bedient. Lege research.md, draft.md, review.md und studio.md in deinen Ausgabeordner.
