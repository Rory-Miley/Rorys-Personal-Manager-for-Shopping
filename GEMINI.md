# RPM-Shoppin' — Agent & Project Instructions

## Project Overview
**RPM-Shoppin'** (*Rory's Personal Manager for Shopping*) is a self-hosted, mobile-first PWA for storing recipes and managing a shared household shopping list.

* **Backend:** Python (FastAPI + Uvicorn) + SQLite + WebSockets (`/ws`) in `backend/`
* **Frontend:** React + TypeScript + Tailwind CSS + Vite in `frontend/` (mobile bottom tab bar, auto dark mode, offline PWA)
* **Hosting:** Self-hosted on Asahi Linux (Apple Silicon / `arm64`) behind Cloudflare Tunnel (`cloudflared`) and Cloudflare Access
* **Docs:**
  * Architecture & data model: [shopping_list_app_architecture.md](shopping_list_app_architecture.md)
  * Planned features: [README.md](README.md)
  * Change history: [CHANGELOG.md](CHANGELOG.md)

## Process & Guidelines
1. **Keep Docs in Sync:** Update [shopping_list_app_architecture.md](shopping_list_app_architecture.md) for architecture/schema changes, [README.md](README.md) for feature scope changes, and [CHANGELOG.md](CHANGELOG.md) for notable code/project changes.
2. **Language / Spelling:** Use British English (`en-GB`) spelling across UI copy, code identifiers/docs where applicable (e.g., *Favourites*, *colour*).
3. **Frontend Conventions:** Use React + TypeScript + Tailwind CSS + Vite. Design mobile-first with a bottom navigation bar (`List` / `Recipes` / `Configure`) and system-aware auto dark mode.
4. **Backend Conventions:** Keep FastAPI routes, Pydantic models, and SQLite queries clean and modular; broadcast WebSocket updates (`items_updated`, `recipes_updated`, `catalog_updated`, `favourites_updated`, `aliases_updated`) on state mutations.
5. **Verify Before Finishing:** Run syntax/build/test checks on any modified code before wrapping up.
6. **Versioning & Release Tagging:**
   * The app version is stored in `frontend/src/version.ts` (`APP_VERSION`), mirrored in `frontend/package.json` (`version`), and shown as a subtle grey `vX.Y` pill next to `RPM-Shoppin'` in the app header.
   * Release milestones are tagged in git as `V<major>.<minor>` (e.g., `V1.0`, `V1.1`).
   * **Prompt before pushing feature deployments:** Whenever preparing to commit or push functional code or feature deployments, always ask the user whether this constitutes a version increase (and whether to tag the release in git).
   * **Docs-only exception:** Documentation-only updates (`README.md`, `GEMINI.md`, `CHANGELOG.md`, `*.md`) are **not** version increases and must not trigger a version bump.
7. **Production Database Safety & Migration Warnings:**
   * The live Asahi Linux server stores SQLite outside git at `../data/rpm_shop.db` (mounted to `/data/rpm_shop.db` in Docker) and `*.db` is gitignored, so `git pull` / `git push` never syncs or overwrites live data (and `.db` files must **never** be committed to GitHub).
   * **Prompt for Live DB Snapshot Before Schema/Format Changes:** Whenever starting work that modifies SQLite schema, `UNIQUE`/foreign-key constraints, or catalogue/recipe data formats, prompt the user to grab a fresh read-only snapshot from the server first and give them the exact commands to run (so migrations are tested locally against real production data via `RPM_SHOP_DB_PATH`):
     1. Server snapshot (flushes `WAL` safely while live): `docker exec rpm-shoppin python3 -c "import sqlite3; s=sqlite3.connect('/data/rpm_shop.db'); d=sqlite3.connect('/data/rpm_shop_snapshot.db'); s.backup(d); d.close(); s.close()"`
     2. Copy to Mac (`/tmp`, outside git): `scp <user>@<server-ip>:<path-to-data>/rpm_shop_snapshot.db /tmp/rpm_shop_prod_copy.db`
     3. Run local backend against it: `RPM_SHOP_DB_PATH=/tmp/rpm_shop_prod_copy.db .venv/bin/uvicorn backend.main:app --reload --port 8000`
   * Any future schema, constraint, catalogue-seed, or data-format changes in `backend/db.py` or `backend/main.py` must include non-destructive, idempotent migration logic (`PRAGMA table_info` / `app_meta` version checks) so custom items, aliases, and recipes added on the deployed server are preserved.
   * **Explicit Deployment Warning:** Before committing or pushing any release that touches the database schema, unique constraints, or catalogue seeding/options, explicitly inform the user whether pulling to the deployed server will break existing DB rows or requires a backup/migration step first.

## End-of-Session Checklist (Required)
Before finishing any work session:
1. **Update `## Last Session Summary` below:** Replace its contents with a concise summary of what was accomplished in the current session. **Do not** keep a running timeline or append to previous summaries—always replace it.
2. **Update [CHANGELOG.md](CHANGELOG.md)** if any notable features, fixes, or structural changes were made.
3. **DB Impact Check:** Explicitly inform the user whether the release/changes have any SQLite schema, constraint, or live-data impact on the deployed server.
4. **Version Check (Feature Deployments Only):** If functional changes are ready to commit/push, prompt the user to confirm whether the app version should be bumped and/or tagged in git (`V<major>.<minor>`). Skip this for docs-only updates.
5. **Git Add, Commit & Push:** Stage all files (`git add -A`), commit with a clear message, and push to the remote repository before finishing (unless the user asked to hold off for local testing first).

---

## Last Session Summary
* **Date:** 2026-12-06
* **Work Done:**
  * Tagged and pushed the live baseline commit (`6ef2769`) as `V1.0` in git, added versioning/release-prompt rules and production DB-safety/migration warning rules to `GEMINI.md`, and restructured the `README.md` feature roadmap.
  * Released **v1.1** (tagged `V1.1` and pushed to `origin`): added the subtle grey `v1.1` version pill in the header (`frontend/src/version.ts`, `frontend/package.json`, `frontend/public/sw.js` `v5`), full in-place recipe editing (`PATCH /api/recipes/{id}` UI) with `prep_time`, `cook_time`, comma-separated `tags`, clickable `source_url` links, automatic `item_sources.source_label` syncing on rename, `Serves 2` recipe defaults, a live `Serves` reading dropdown (carrying into `+ To List`), explicit `Scale ingredients` / `Label only` / `Normalise to Serves 2` edit actions, and deterministic Python scaling helpers (`scale_ingredient_quantity`, `scale_recipe_ingredients`).
* **Next Up:** Pull and rebuild `v1.1` on the Asahi Linux server (`git pull && docker compose -f deploy/compose.yaml up -d --build`), then start **v1.2 — Phase 2 (Gemini AI Recipe Import)** for Instagram Reels, standard recipe URLs, and user-assisted NYT Cooking imports using a local `GEMINI_API_KEY` in `.env`.
