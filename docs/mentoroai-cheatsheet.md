# MentoroAI – Befehls-Cheatsheet (aktualisiert)

Kurzreferenz für häufige Projekt-Kommandos (Django 5.2, Python 3.12, Tailwind/DaisyUI).

---

## i18n (Übersetzungen)

- `make makemessages` – Extrahiert Übersetzungsstrings für `de` und `en`.
- `make compilemessages` – Kompiliert `.po` zu `.mo`.

**Raw**

```bash
django-admin makemessages -l de -l en --ignore venv --ignore node_modules --no-wrap
django-admin compilemessages
```

---

## E-Mails

- `python manage.py preview_emails` – Schreibt alle E-Mails an Nutzer nach `email-previews/`, ohne etwas zu senden, siehe `docs/EMAIL_SYSTEM.md`.

---

## Django Checks

- `make check` – Allgemeine Projekt-Checks.
- `make check-deploy` – Produktionsrelevante Checks.
- `make showmigrations` – Übersicht der Migrationsstände.

**Raw**

```bash
python manage.py check
python manage.py check --deploy
python manage.py showmigrations
```

---

## Datenbank & Migrations

- `make makemigrations` – Neue Migrationen erstellen.
- `make migrate` – Migrationen anwenden.
- `make createsuperuser` – Admin-User erzeugen.
- `make shell` – Django-Python-Shell.

**Raw**

```bash
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser
python manage.py shell
```

---

## Redaktion (MentoroAI Studio)

- `/de/studio/` – Redaktionssystem, siehe `docs/STUDIO.md`.
- `python manage.py audit_admin_access` – Zeigt Autoren und Editoren, die noch `is_staff` haben. Ändert nichts.
- `python manage.py audit_admin_access --revoke <id> …` – Entzieht `is_staff` genau den genannten Konten.
- `python manage.py audit_review_bindings` – Zeigt Prüfungen und Freigaben aus der Zeit vor dem Studio, die ihren genauen Inhalt nicht festhalten. Ändert nichts.
- `python manage.py adopt_tinymce_images [--apply]` – Nimmt alte TinyMCE-Bilder in die Bibliothek auf. Fasst keine Datei an.
- `python manage.py prepare_rollback [--apply]` – Pflicht vor der Rückkehr zu einer Version vor dem Studio.
- `e2e/run.sh` – Browser-Tests des Studios mit eigener Datenbank.

---

## Tests & Coverage

- `make test` – Alle Django-Tests mit Coverage (mit `.coveragerc` & Settings).
- `make test-app APP=<app>` – Tests für eine App.
- `make pytest` – Tests mit pytest (falls eingerichtet).
- `make cov-html` – Coverage-HTML-Report erstellen.
- `make cov-xml` – XML-Report nach `coverage.xml`.

**Raw**

```bash
coverage erase
coverage run --rcfile=.coveragerc -m django test --settings=mentoroai.settings -v 2
coverage report -m
coverage html --rcfile=.coveragerc
coverage xml  --rcfile=.coveragerc
```

---

## Lint & Format

- `make lint` – Lint mit Ruff.
- `make format` – Formatierung mit Ruff.

**Raw**

```bash
ruff check .
ruff format .
```

---

## Staticfiles & Frontend

- `make collectstatic` – Statische Dateien einsammeln.
- `make build-frontend` – Frontend-Abhängigkeiten installieren & Build erzeugen.

**Raw**

```bash
python manage.py collectstatic --noinput
npm ci && npm run build
```

---

## Dependency Management (pip-tools)

- `make pip-compile` – Kompiliert `requirements.in` → `requirements.txt`; vorhandene Versionen bleiben.
- `make pip-sync` – Synchronisiert venv exakt zu `requirements.txt`.

**Raw**

```bash
pip-compile --no-strip-extras --output-file=requirements.txt requirements.in
pip-sync requirements.txt
```

---

## Security

- `make security` – Alle Security-Checks, siehe `docs/SECURITY_CHECKS.md` (vorher `npm ci`).
- `make pip-check` – Abhängigkeitskonflikte in der Python-Umgebung.
- `make pip-audit` – Python-Pakete auf bekannte Lücken prüfen; befristete Ausnahmen in `scripts/audit_exceptions.toml`.
- `make npm-audit` – Alle npm-Pakete prüfen, auch Build-Werkzeuge.
- `make vendor-check` – Ausgeliefertes TinyMCE entspricht der geprüften Version (`npm run vendor` kopiert es neu).
- `make bandit` – Statische Sicherheitsanalyse.

---

## Server/Dev

- `make runserver` – Entwicklungsserver starten (0.0.0.0:8000).

**Raw**

```bash
python manage.py runserver 0.0.0.0:8000
```

---

## Pre-Deployment Pipeline (Ein Kommando)

- `make predeploy` – Führt in Reihenfolge aus:
    1. `make pip-compile`
    2. `make pip-sync`
    3. `make lint`
    4. `make makemessages`
    5. `make compilemessages`
    6. `make makemigrations`
    7. `make migrate`
    8. `make test`
    9. `make build-frontend`
    10. `make collectstatic`
    11. `make check-deploy`
    12. `make security`

**Hinweis:** Tools ggf. vorher installieren (`pip-tools`, `ruff`, `coverage`, `pip-audit`, `bandit`, `pytest`).

---

## Variablen & Overrides

Du kannst Tools/Interpreter überschreiben, z. B.:

- `make build-frontend NPM=pnpm`
- `make runserver MANAGE="python manage.py"`
- `make test COVER=coverage`
