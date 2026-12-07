# Changelog

All notable changes to **RPM-Shoppin'** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.2] - 2026-12-07

### Added
- Added **AI Recipe Import (`✨ Import`)** powered by Gemini (`google-genai`, defaulting to `gemini-3.5-flash` for compatibility with Google AI Studio `AQ.` keys):
  - Created [backend/recipe_importer.py](backend/recipe_importer.py) and endpoints `POST /api/recipes/import` and NDJSON-streaming `POST /api/recipes/import/stream` supporting Instagram Reels / video URLs (full `yt-dlp` + `ffmpeg` video/audio + caption multimodal analysis or optional caption-only mode), standard recipe URLs (SSRF-safe fetch with Schema.org `JSON-LD` and cleaned HTML extraction plus paywall/NYT Cooking fallback detection), pasted text, and multi-file uploads (Print-to-PDF, screenshots, cookbook photos, saved videos).
  - Extracts the true original recipe and original `Serves` count using existing household catalogue names, then deterministically normalises units/aliases and scales to `Serves 2` in Python via `scale_recipe_ingredients()` before pre-filling the Recipe Editor with a one-tap `Use original (Serves X)` revert option.
  - Created [ImportRecipeModal.tsx](frontend/src/components/ImportRecipeModal.tsx) and `importRecipeStream` in [api.ts](frontend/src/api.ts) featuring a real streamed grey→green completion progress bar (`0% → 100%`) with live `yt-dlp` download percentage parsing and paywall/block fallback buttons that preserve `source_url`.
- Added **Pantry staples ("Uncheck by default")** via a non-destructive `catalog_items.is_pantry` column and one-time `pantry_defaults_seeded` migration (`Salt`, `Black pepper`, `Water`) in [backend/db.py](backend/db.py), a `🧂 Pantry` toggle/badge in [ConfigureView.tsx](frontend/src/components/ConfigureView.tsx), and automatic unchecked-by-default selection in the `+ To List` modal in [RecipesView.tsx](frontend/src/components/RecipesView.tsx).
- Added a **self-updating standalone `yt-dlp` binary manager** ([backend/ytdlp_manager.py](backend/ytdlp_manager.py)) storing updates outside git next to the SQLite database (`/data/bin/yt-dlp`), endpoints `/api/system/importer-status`, `/api/system/ytdlp/check`, and `/api/system/ytdlp/update` (SHA-256 verified against `SHA2-256SUMS`, smoke-tested, and atomically swapped with zero restarts), and a collapsible **System & Recipe Importer** panel in [ConfigureView.tsx](frontend/src/components/ConfigureView.tsx).

### Changed
- Updated [deploy/Dockerfile](deploy/Dockerfile) to install `ffmpeg` and `ca-certificates`, updated [deploy/compose.yaml](deploy/compose.yaml) to pass `.env` into `rpm-shoppin`, updated [backend/requirements.txt](backend/requirements.txt), [.env.example](.env.example), and [.gitignore](.gitignore) (ignoring `backend/bin/` and `backend/temp/`), updated [README.md](README.md) and [shopping_list_app_architecture.md](shopping_list_app_architecture.md), and bumped the app version to `v1.2` ([version.ts](frontend/src/version.ts), [package.json](frontend/package.json), [sw.js](frontend/public/sw.js) `rpm-shoppin-v7`).

## [1.1.1] - 2026-12-07

### Added
- Added an executable server-side SQLite snapshot helper script ([deploy/snapshot_db.sh](deploy/snapshot_db.sh)) supporting WAL-safe live snapshots with `PRAGMA integrity_check`, optional `--backup` timestamped copies in `/data/backups/`, and ready-to-copy `scp` / local `uvicorn` commands.

### Changed
- Bumped app version to `v1.1.1` ([version.ts](frontend/src/version.ts), [package.json](frontend/package.json), [sw.js](frontend/public/sw.js) `rpm-shoppin-v6`) and updated [GEMINI.md](GEMINI.md) snapshot instructions.

## [1.1] - 2026-12-06

### Added
- Added Phase 1.5 `Serves` per-person recipe scaling infrastructure: defaulted new and seeded recipes to `Serves 2`, added a live `Serves` scaling dropdown when reading recipes (carried into `+ To List`), added explicit `Scale ingredients` / `Label only` / `Normalise to Serves 2` controls in the recipe editor ([RecipesView.tsx](frontend/src/components/RecipesView.tsx)), and added deterministic backend scaling helpers (`DEFAULT_RECIPE_SERVINGS = 2`, `scale_ingredient_quantity`, `scale_recipe_ingredients`) in [backend/units.py](backend/units.py) for upcoming Phase 2 AI imports.
- Added a subtle grey `v1.1` version pill next to `RPM-Shoppin'` in the app header ([version.ts](frontend/src/version.ts), [App.tsx](frontend/src/App.tsx)), bumped `frontend/package.json` to `1.1.0`, bumped `sw.js` cache to `rpm-shoppin-v5`, and tagged the live `V1.0` milestone in git.
- Added full recipe editing (`PATCH /api/recipes/{id}` UI) and metadata fields (`prep_time`, `cook_time`, `tags`, and clickable `source_url` links) in [RecipesView.tsx](frontend/src/components/RecipesView.tsx), [api.ts](frontend/src/api.ts), and [types.ts](frontend/src/types.ts).
- Updated [README.md](README.md) with the restructured feature roadmap (including `v1.2` AI Recipe Import and planned DB backup/migration tooling), added versioning/release-prompt and production DB-safety/migration warning rules to [GEMINI.md](GEMINI.md), and tagged the `V1.1` release.

### Changed
- Normalised blank optional recipe metadata fields to `NULL`, validated non-empty recipe titles, and synced renamed recipe titles to active shopping list `item_sources.source_label` rows in [backend/main.py](backend/main.py).

## [1.0] - 2026-12-04

### Added
- Generated and wired RPM-Shoppin' PWA and browser icons (`192×192`, `512×512`, `180×180` Apple touch icon, `32×32` favicon) into `manifest.json`, `index.html`, and `sw.js`, and simplified `TUNNEL_TOKEN` loading in `.env.example` / `deploy/compose.yaml`.
- Renamed the app to **RPM-Shoppin'**, implemented **Offline Dead-Zone Mode** (`frontend/src/offline.ts` IndexedDB snapshots + mutation queue + optimistic UI + `sw.js` navigation fallback), and added ARM64 Docker deployment files (`.dockerignore`, `deploy/Dockerfile`, `deploy/compose.yaml`) for `shop.rorymiley.com`.
- Added configurable Favourite default quantity & unit (`default_quantity`, `default_unit` on `catalog_items` and in **⚙️ Configure**, seeded with `Bread → 1 loaf` and `Wheat wraps → 1 pack`) used automatically when adding from the List Favourites bar.
- Added `clove` unit, seeded the Top 100 common ingredients + kitchen utilities (`Sponges`, `Bin bags`, `Dishwasher tabs`) with `Baking soda` and per-item Freedoms/density defaults, added **Merge into another item** (`POST /api/catalog/{source_id}/merge`) in **⚙️ Configure**, and added live catalogue/alias autocomplete on the List page's Add Item input.
- Added an Add-to-List popup modal on Recipes allowing users to unselect ingredients they already have and scale servings before adding items to the shopping list.
- Added recipe favouriting (`recipes.is_favourite`), recipe search, and a `⭐ Favourites` filter on the Recipes tab, while scoping **Recipes on List** on the List page strictly to currently selected recipes.
- Added backend unit conversion matrix (`backend/units.py`, `GET /api/units`), predefined unit dropdowns (`UnitSelect`), and a per-device **Normal (metric)** / **Shit units (freedoms)** header selector.
- Unified Favourites, Aliases, per-item Freedoms preferred units (`freedom_unit`), and weight ↔ cup density conversions (`grams_per_cup`) into a single `catalog_items` table and **⚙️ Configure** tab.
- Added removable source pills inside shopping list items (`DELETE /api/items/{item_id}/sources/{source_id}`) so individual recipe or manual contributions can be removed directly from a merged item.
- Added cross-unit item merging (`item_sources.unit` + combined per-unit totals) so items like `Pasta (100 g)` and manual `Pasta (1)` merge cleanly into a single row, plus grouped item cards with inline bulk alias editing on the `🔗 Aliases` tab.
- Added inline quantity steppers (stopping at `1`), `item_sources`-backed smart merging & source attribution (`Manual` vs. recipe title), a **Recipes on List** quick-add/remove section on the List page, structured recipe ingredient inputs, seeded starter recipes (**Pesto Pasta** and **Porridge**), and a new `🔗 Aliases` bottom tab for lowercase/plural merge rules.
- Added SQLite-backed Favourites management (`favourites` table, `/api/favourites` REST endpoints, `favourites_updated` WebSocket sync) with quick-add pills on the shopping list and a new `⭐ Favourites` bottom tab for adding and removing favourites.
- Scaffolded React + TypeScript + Tailwind CSS + Vite PWA frontend (`frontend/`) with bottom tab bar (`List` / `Recipes`), auto dark mode, WebSocket live sync, `manifest.json`, and `sw.js`.
- Added `.gitignore` and `.env.example`.
- Scaffolded Python FastAPI + SQLite backend (`backend/db.py`, `backend/main.py`, `backend/requirements.txt`) with REST APIs for shopping list items, recipes, serving scaling, and `/ws` WebSocket real-time sync.
- Added [AGENT.md](AGENT.md), [GEMINI.md](GEMINI.md), and [CHANGELOG.md](CHANGELOG.md).

### Changed
- Updated [backend/main.py](backend/main.py) and [shopping_list_app_architecture.md](shopping_list_app_architecture.md) to serve the Vite production build (`frontend/dist`).
- Updated [shopping_list_app_architecture.md](shopping_list_app_architecture.md) for self-hosting on Asahi Linux (Apple Silicon) behind Cloudflare Tunnel and Cloudflare Access.
- Refined [README.md](README.md) to separate out planned features across Core Shopping List, Recipe Book & List Integration, and Quality of Life.

### Fixed
- Added `crossorigin="use-credentials"` to the `<link rel="manifest">` tag in [frontend/index.html](frontend/index.html), explicit `id`/`scope` and split `any`/`maskable` icon entries in [manifest.json](frontend/public/manifest.json), and redirect-safe caching in [sw.js](frontend/public/sw.js) (`rpm-shoppin-v4`) so Android Chrome installs the PWA cleanly behind Cloudflare Access.
- Disabled FastAPI native telemetry middleware when supported to prevent an upstream OpenTelemetry get_logger() TypeError.
