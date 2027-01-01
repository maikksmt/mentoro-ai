# MentoroAI

[🇬🇧 English](#-english-version) | [🇩🇪 Deutsch](#-deutsche-version)

---

# 🇬🇧 English Version

![Stars](https://img.shields.io/github/stars/maikksmt/mentoro-ai?style=for-the-badge)
![License](https://img.shields.io/github/license/maikksmt/mentoro-ai?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.12-blue?style=for-the-badge)
![Django](https://img.shields.io/badge/Django-5.2-092E20?style=for-the-badge)

**MentoroAI** is a multilingual **AI learning platform** designed to make Artificial Intelligence accessible for
beginners, creators, and professionals.
It brings together **AI tools**, **guides**, a **Prompt Studio** with a prompt library, and **practical examples** in a clean
and structured way.

- **Tech Stack:** Django 5.2 (Python 3.12), Tailwind CSS, DaisyUI, Heroicons
- **License:** GPL-3.0-or-later
- **Live Site:** <https://www.mentoro-ai.com>

---

## ⭐ Why MentoroAI Exists

Many newcomers struggle with AI: unclear answers, hallucinations, poor prompts, or overwhelming information.
MentoroAI solves this by offering a friendly, structured, and practical entry into the AI world.

If you support this mission, leaving a ⭐ helps others discover the project.

---

## 🚀 Key Features

| Feature                | Description                                |
|------------------------|--------------------------------------------|
| **AI Tool Catalog**    | Find tools quickly with filtering & search |
| **Guides**             | Beginner-friendly explanations             |
| **Prompt Studio**      | Write, check and improve own prompts, entirely in the browser |
| **Prompt Templates**   | Ready-to-use prompts, to copy or adapt     |
| **Practical Examples** | AI at work on specific tasks               |
| **Global Search**      | PostgreSQL full-text search across tools, guides, prompts and practical examples, in English and German |
| **Multilingual**       | English + German content                   |
| **Starter Guide**      | Step-by-step introduction                  |
| **Editorial Workflow** | MentoroAI Studio with Author / Editor / Admin roles |

---

## 🧪 Tech & Architecture

- **Backend:** Django 5.2
- **Frontend:** Tailwind CSS, DaisyUI
- **Database:** PostgreSQL
- **Rich Text:** TinyMCE
- **Translations:** django-parler
- **CI/CD:** GitHub Actions
- **Cache:** Django `DatabaseCache` (table `mentoroai_cache_table`)

---

## 🛠️ Development & Deployment

Common commands (see `docs/mentoroai-cheatsheet.md` for the full list):

```bash
make test           # full Django test suite with coverage
make lint           # ruff check .
make check          # python manage.py check
make check-deploy   # python manage.py check --deploy
python manage.py makemigrations --check --dry-run
```

### Cache table (required in production)

Production uses Django's `DatabaseCache` backend with the table
`mentoroai_cache_table` (see `mentoroai/settings/base.py`). **The table must
exist before the cache is first used.** Django creates it automatically only
in the test setup — never on a normal deploy — so the deployment must run:

```bash
python manage.py createcachetable
```

The command is idempotent and safe to run on every deploy. Without it, any
page relying on the cached public inventory (homepage, global footer) will
fail. This is not a migration; `manage.py migrate` does **not** create it.

> Note: deployment is triggered by `.github/workflows/deploy.yml`, which runs
> `~/deploy_mentoroai.sh` on the target host. That script is not part of this
> repository and therefore cannot be verified here — make sure it contains the
> `createcachetable` step.

---

## 📝 License & Contributions

MentoroAI is licensed under the **GNU GPLv3 (or later)**.

- Contributions are welcome
- Contributed code is GPLv3+
- Commercial use of the code allowed
- Redistribution must follow GPL rules; changes you keep private need not be published

**Not under the GPL:** the logo, the area icons and the preview pictures of MentoroAI. They are separate
works and restrict nothing in the software. Own illustrations are available under CC BY 4.0; fonts, icons
and photos by others keep their licences. A project of your own must not look as if it were MentoroAI:
give it its own name and signs. Saying that it is based on MentoroAI is always fine.

See: `LICENSE.txt`, [`docs/BRAND_ASSETS_LICENSE.md`](docs/BRAND_ASSETS_LICENSE.md) with the terms under
section 7 of the GPL, and [`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md)

---

## 👥 Contributors

- **Lead Developer:** Maik Kusmat
- Contributions welcome → see `CONTRIBUTING.md`

---

## 📬 Contact

- Website: <https://www.mentoro-ai.com>
- GitHub: <https://github.com/maikksmt/mentoro-ai>
- Email: <contact@mentoro-ai.com>

---

# 🇩🇪 Deutsche Version

![Stars](https://img.shields.io/github/stars/maikksmt/mentoro-ai?style=for-the-badge)
![License](https://img.shields.io/github/license/maikksmt/mentoro-ai?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.12-blue?style=for-the-badge)
![Django](https://img.shields.io/badge/Django-5.2-092E20?style=for-the-badge)

**MentoroAI** ist eine moderne, mehrsprachige **Lernplattform für Künstliche Intelligenz**, die Anfänger, Kreative und
Profis unterstützt, KI richtig zu verstehen und praktisch einzusetzen.
Die Plattform bietet **AI-Tools**, **Guides**, ein **Prompt Studio** mit Prompt-Vorlagen und **Praxisbeispiele** in einer klar
strukturierten Oberfläche.

- **Tech Stack:** Django 5.2 (Python 3.12), Tailwind CSS, DaisyUI, Heroicons
- **Lizenz:** GPL-3.0-or-later
- **Live:** <https://www.mentoro-ai.com>

---

## ⭐ Warum gibt es MentoroAI?

Viele Menschen probieren KI-Tools aus und sind enttäuscht: unklare Antworten, Halluzinationen oder einfach
Überforderung.
MentoroAI schafft Klarheit, Orientierung und verständliche Inhalte — ohne Fachjargon.

Wenn dir die Mission gefällt, freue ich mich über ein ⭐ Sternchen.

---

## 🚀 Hauptfunktionen

| Funktion               | Beschreibung                               |
|------------------------|--------------------------------------------|
| **AI Tool Catalog**    | durchsuchbare Übersicht aktueller KI-Tools |
| **Guides**             | Verständliche Erklärungen                  |
| **Prompt Studio**      | Eigene Prompts schreiben, prüfen und verbessern, vollständig im Browser |
| **Prompt-Vorlagen**    | Fertige Prompts zum Kopieren oder Anpassen |
| **Praxisbeispiele**    | KI an konkreten Aufgaben                   |
| **Globale Suche**      | PostgreSQL-Volltextsuche über Tools, Guides, Prompts und Praxisbeispiele, auf Deutsch und Englisch |
| **Mehrsprachig**       | Deutsch + Englisch                         |
| **Starter Guide**      | Leichter Einstieg                          |
| **Editorial Workflow** | MentoroAI Studio mit Rollen-System         |

---

## 🧪 Technik & Architektur

- **Backend:** Django 5.2
- **Frontend:** Tailwind CSS, DaisyUI
- **Datenbank:** PostgreSQL
- **Rich Text:** TinyMCE
- **Übersetzungen:** django-parler
- **CI/CD:** GitHub Actions
- **Cache:** Django `DatabaseCache` (Tabelle `mentoroai_cache_table`)

---

## 🛠️ Entwicklung & Deployment

Häufige Kommandos (vollständige Liste: `docs/mentoroai-cheatsheet.md`):

```bash
make test           # komplette Django-Testsuite mit Coverage
make lint           # ruff check .
make check          # python manage.py check
make check-deploy   # python manage.py check --deploy
python manage.py makemigrations --check --dry-run
```

### Cache-Tabelle (in Produktion erforderlich)

Produktion nutzt Djangos `DatabaseCache` mit der Tabelle
`mentoroai_cache_table` (siehe `mentoroai/settings/base.py`). **Die Tabelle
muss vor der ersten Nutzung existieren.** Django legt sie nur im Test-Setup
automatisch an — nie bei einem normalen Deployment. Das Deployment muss daher
ausführen:

```bash
python manage.py createcachetable
```

Der Befehl ist idempotent und kann bei jedem Deployment laufen. Ohne ihn
schlagen alle Seiten fehl, die das gecachte Public Inventory nutzen
(Startseite, globaler Footer). Es handelt sich nicht um eine Migration;
`manage.py migrate` legt die Tabelle **nicht** an.

> Hinweis: Das Deployment wird über `.github/workflows/deploy.yml` angestoßen
> und führt `~/deploy_mentoroai.sh` auf dem Zielhost aus. Dieses Skript liegt
> nicht im Repository und kann hier deshalb nicht geprüft werden — stelle
> sicher, dass es den `createcachetable`-Schritt enthält.

---

## 📝 Lizenz & Beiträge

MentoroAI steht unter der **GNU GPLv3 (oder später)**.

- Beiträge sind willkommen
- Beigetragener Code wird GPLv3+
- Kommerzielle Nutzung des Codes erlaubt
- Weitergabe muss GPL-konform erfolgen; rein private Änderungen musst du nicht veröffentlichen

**Nicht unter der GPL:** Logo, Bereichs-Icons und Vorschaubilder von MentoroAI. Sie sind eigenständige
Werke und schränken an der Software nichts ein. Eigene Illustrationen stehen unter CC BY 4.0; Schriften,
Icons und Fotos anderer behalten ihre Lizenzen. Ein eigenes Projekt darf nicht so aussehen, als wäre es
MentoroAI: Gib ihm einen eigenen Namen und eigene Zeichen. Dass es auf MentoroAI beruht, darfst du immer sagen.

Siehe: `LICENSE.txt`, [`docs/BRAND_ASSETS_LICENSE.md`](docs/BRAND_ASSETS_LICENSE.md) mit den Bedingungen nach
Abschnitt 7 der GPL und [`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md)

---

## 👥 Mitwirkende

- **Lead Developer:** Maik Kusmat
- Beiträge willkommen → siehe `CONTRIBUTING.md`

---

## 📬 Kontakt

- Webseite: <https://www.mentoro-ai.com>
- GitHub: <https://github.com/maikksmt/mentoro-ai>
- Email: <contact@mentoro-ai.com>
