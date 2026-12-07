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
     1. Server snapshot (flushes `WAL` safely while live): run `./deploy/snapshot_db.sh` in the server repo root (pass `--backup` to also save a timestamped copy under `/data/backups/`). Manual fallback one-liner: `docker exec rpm-shoppin python3 -c "import sqlite3; s=sqlite3.connect('/data/rpm_shop.db'); d=sqlite3.connect('/data/rpm_shop_snapshot.db'); s.backup(d); d.close(); s.close()"`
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
* **Date:** 2026-12-07
* **Work Done:**
  * Released **v1.1.1** (`V1.1.1`) adding [deploy/snapshot_db.sh](deploy/snapshot_db.sh) for one-command WAL-safe production SQLite snapshots.
  * Released **v1.2** (tagged `V1.2` and pushed to `origin`): built Gemini AI Recipe Import ([backend/recipe_importer.py](backend/recipe_importer.py), `POST /api/recipes/import` & NDJSON-streaming `POST /api/recipes/import/stream`, [ImportRecipeModal.tsx](frontend/src/components/ImportRecipeModal.tsx) with a live streamed grey→green progress bar) supporting Instagram Reels (`yt-dlp` + `ffmpeg` video + caption analysis), web URLs (`JSON-LD` / HTML + paywall fallback), pasted text, and multi-file PDF/image/video uploads with `gemini-3.5-flash` (`AQ.` key compatible) and deterministic Python scaling to `Serves 2`.
  * Added `catalog_items.is_pantry` (`Salt`, `Black pepper`, `Water` seeded once via `app_meta`, non-destructive migration verified against a copy of the live prod snapshot), a `🧂 Pantry` toggle in [ConfigureView.tsx](frontend/src/components/ConfigureView.tsx), and unchecked-by-default pantry selection in `+ To List` ([RecipesView.tsx](frontend/src/components/RecipesView.tsx)).
  * Added a managed self-updating `yt-dlp` binary ([backend/ytdlp_manager.py](backend/ytdlp_manager.py)) with SHA-256 verification and a collapsible **System & Recipe Importer** panel in [ConfigureView.tsx](frontend/src/components/ConfigureView.tsx), plus Docker `ffmpeg` and `.env` support.
* **Next Up:** On the Asahi Linux server, optionally run `./deploy/snapshot_db.sh --backup`, add `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-3.5-flash` to `.env`, and run `git pull && docker compose -f deploy/compose.yaml up -d --build` to deploy **v1.2**.
