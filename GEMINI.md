# RPM-Shop — Agent & Project Instructions

## Project Overview
**RPM-Shop** (*Rory's Personal Manager for Shopping*) is a self-hosted, mobile-first PWA for storing recipes and managing a shared household shopping list.

* **Backend:** Python (FastAPI + Uvicorn) + SQLite + WebSockets (`/ws`) in `backend/`
* **Frontend (planned):** React + TypeScript + Tailwind CSS + Vite in `frontend/` (mobile bottom tab bar, auto dark mode, offline PWA)
* **Hosting:** Self-hosted on Asahi Linux (Apple Silicon / `arm64`) behind Cloudflare Tunnel (`cloudflared`) and Cloudflare Access
* **Docs:**
  * Architecture & data model: [shopping_list_app_architecture.md](shopping_list_app_architecture.md)
  * Planned features: [README.md](README.md)
  * Change history: [CHANGELOG.md](CHANGELOG.md)

## Process & Guidelines
1. **Keep Docs in Sync:** Update [shopping_list_app_architecture.md](shopping_list_app_architecture.md) for architecture/schema changes, [README.md](README.md) for feature scope changes, and [CHANGELOG.md](CHANGELOG.md) for notable code/project changes.
2. **Frontend Conventions:** Use React + TypeScript + Tailwind CSS + Vite. Design mobile-first with a bottom navigation bar (`List` / `Recipes`) and system-aware auto dark mode.
3. **Backend Conventions:** Keep FastAPI routes, Pydantic models, and SQLite queries clean and modular; broadcast WebSocket updates (`items_updated`, `recipes_updated`) on state mutations.
4. **Verify Before Finishing:** Run syntax/build/test checks on any modified code before wrapping up.

## End-of-Session Checklist (Required)
Before finishing any work session:
1. **Update `## Last Session Summary` below:** Replace its contents with a concise summary of what was accomplished in the current session. **Do not** keep a running timeline or append to previous summaries—always replace it.
2. **Update [CHANGELOG.md](CHANGELOG.md)** if any notable features, fixes, or structural changes were made.
3. **Git Add, Commit & Push:** Stage all files (`git add -A`), commit with a clear message, and push to the remote repository before finishing.

---

## Last Session Summary
* **Date:** 2026-12-04
* **Work Done:**
  * Finalized the Python (FastAPI + SQLite) backend and Docker deployment plan for Asahi Linux (`arm64`).
  * Added `.gitignore` and `.env.example`.
  * Updated `shopping_list_app_architecture.md` and `backend/main.py` to serve the Vite production build (`frontend/dist`).
  * Scaffolded the **React + TypeScript + Tailwind CSS + Vite** PWA frontend (`frontend/`) with a mobile bottom tab bar (`List` / `Recipes`), auto dark mode, WebSocket live sync, and service worker shell.
  * Verified `tsc -b && vite build` and `python3 -m py_compile` both pass.
* **Next Up:** Test running FastAPI + Vite locally on Mac, then add `deploy/Dockerfile` and `deploy/compose.yaml` for Asahi Linux + `cloudflared`.
