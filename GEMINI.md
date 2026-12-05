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

## End-of-Session Checklist (Required)
Before finishing any work session:
1. **Update `## Last Session Summary` below:** Replace its contents with a concise summary of what was accomplished in the current session. **Do not** keep a running timeline or append to previous summaries—always replace it.
2. **Update [CHANGELOG.md](CHANGELOG.md)** if any notable features, fixes, or structural changes were made.
3. **Git Add, Commit & Push:** Stage all files (`git add -A`), commit with a clear message, and push to the remote repository before finishing.

---

## Last Session Summary
* **Date:** 2026-12-04
* **Work Done:**
  * Built full **RPM-Shoppin'** features: unified **⚙️ Configure** catalogue (103 seeded common ingredients + household/kitchen utilities), Favourites with default qty/unit (`Bread → 1 loaf`, `Wheat wraps → 1 pack`), alias management & item merging, and live List autocomplete.
  * Added metric / Freedoms (`Normal (metric)` / `Shit units (freedoms)`) unit conversion matrix (`backend/units.py`, `clove`, `grams_per_cup`, Freedoms preferred units), cross-unit merging with removable source pills, recipe favouriting/search/filter, and selective Add-to-List modal with serving scaling.
  * Implemented **Offline Dead-Zone Mode** (`frontend/src/offline.ts` IndexedDB snapshots + offline mutation queue + `sw.js` shell fallback).
  * Renamed the app to **RPM-Shoppin'**, generated PWA/browser icons (`192×192`, `512×512`, `180×180`, `32×32`) from `image/Image.jpg`, and deployed the ARM64 Docker stack (`deploy/Dockerfile`, `deploy/compose.yaml`) on Asahi Linux behind Cloudflare Tunnel + Access at `https://shop.rorymiley.com`.
  * Fixed Android Chrome PWA installation behind Cloudflare Access (`crossorigin="use-credentials"` on the manifest link, explicit `id`/`scope` and split `any`/`maskable` icons in `manifest.json`, and redirect-safe `sw.js` `v4` caching).
* **Next Up:** Pull and rebuild on the Asahi Linux server (`git pull && docker compose -f deploy/compose.yaml up -d --build`) and verify Android Chrome full PWA installation on `https://shop.rorymiley.com`.
