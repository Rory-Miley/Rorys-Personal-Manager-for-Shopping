# Rorys-Personal-Manager-for-Shopping
**RPM-Shoppin'** (*Rory's Personal Manager for Shopping*) — A self-hosted, mobile-first web app for storing recipes, building shared household shopping lists, and syncing in real time.

See [shopping_list_app_architecture.md](shopping_list_app_architecture.md) for the web architecture, hosting setup, and data model.

---

## Completed Features

### 1. Shopping List & Live Sync
* **Real-Time Shared Sync:** WebSocket (`/ws`) live updates across devices whenever items, recipes, or catalogue settings change.
* **Inline Quantity Steppers & One-Tap Clear Cart:** Adjust item quantities inline (`−` / `+`) and clear all checked-off items in one tap.
* **Favourites Quick-Add & Live Autocomplete:** One-tap Favourites pills plus live catalogue/alias autocomplete when typing into the Add Item box.
* **Per-Source Pills & Active Recipes on List:** Each item shows removable source pills (`Manual` vs. recipe name); active recipes appear as chips on the List page and removing a recipe automatically cleans up its contributed items.

### 2. Smart Merging & Metric / Freedoms Unit Conversion
* **Predefined Unit Dropdowns:** Structured Weight (`g`, `kg`, `oz`, `lb`), Volume (`ml`, `L`, `tsp`, `tbsp`, `fl oz`, `cup`, `pt`, `qt`, `gal`), Packaging (`jar`, `tin`, `pack`, `bottle`, `bag`, `box`, `bunch`, `loaf`, `clove`), and count (`none`).
* **Per-Device Unit Switcher:** Header dropdown (**Normal (metric)** vs. **Shit units (freedoms)**) saved per phone in `localStorage`.
* **Cross-Dimension & Cross-Unit Merging:** Automatically combines matching items (e.g., `500 g` + `1 lb` Beef, or `100 g` Pasta + `1` Pasta), with per-item Freedoms preferred unit overrides (e.g., `Beef → lb`) and weight ↔ cup density conversion (`grams_per_cup`, e.g., `Oats → 100 g/cup`, `Flour → 120 g/cup`).

### 3. Recipe Book
* **Recipe Storage & Structured Ingredients:** Save recipes with `Serves` quantities, structured `Qty` / `Unit` / `Ingredient` rows, and instructions, with ingredients displayed in each device's chosen unit system.
* **Per-Person (`Serves`) Scaling & 2-Serving Default:** Recipes default to `Serves 2`, include a live `Serves` dropdown when reading recipes (carrying through into `+ To List`), and offer explicit ingredient scaling or one-tap `Normalise to Serves 2` in Edit mode.
* **Recipe Editing & Metadata:** Edit existing recipes in place (`✏️ Edit`) with `prep_time`, `cook_time`, comma-separated `tags`, and clickable `source_url` links, while automatically syncing renamed recipes onto active shopping list source pills.
* **Recipe Favourites, Search & Filtering:** Favourite recipes (`⭐`), search by title, tag, or ingredient, and filter to `⭐ Favourites`.
* **Add-to-List Popup Modal & Pantry Defaults:** Review and uncheck ingredients you already have and scale `Serves` before adding items to your shopping list; **Pantry staples** (`Salt`, `Black pepper`, `Water`, or any item toggled in Configure) start unchecked by default.
* **AI Recipe Import (`✨ Import`):** Gemini-powered multimodal import from Instagram Reels (full video + audio + caption analysis via `yt-dlp` + `ffmpeg`, or fast caption-only mode), standard recipe URLs (Schema.org `JSON-LD` / HTML), pasted text, and multi-file uploads (NYT Cooking Print-to-PDF, screenshots, cookbook photos, saved videos), featuring a real streamed grey→green completion progress bar, original serving extraction, and deterministic scaling to `Serves 2` (with one-tap revert to original).

### 4. Configure (Items Database)
* **Unified Searchable Catalogue:** Tracks every item ever used, seeded with 103 common ingredients and household/kitchen utilities (`Sponges`, `Bin bags`, `Dishwasher tabs`).
* **Per-Item Preferences, Pantry Staples & Merging:** Toggle Favourites (emerald highlight), toggle `🧂 Pantry` staples (unchecked by default in `+ To List`), filter to `⭐ Favourites`, set Freedoms preferred units and `grams_per_cup`, manage lowercase alias rules, or merge duplicate items directly into an existing item.
* **System & Recipe Importer Panel:** Collapsible diagnostics card showing Gemini configuration/model status, `ffmpeg` availability, and a one-tap **Check for updates / Update `yt-dlp`** workflow that updates the persistent standalone binary with SHA-256 verification without git pulls or container restarts.

### 5. Mobile-First PWA Shell & Offline Dead-Zone Mode
* **3-Tab Bottom Navigation:** One-handed `List` / `Recipes` / `Configure` bar with system-aware auto dark mode, header version badge (`v1.2`), PWA manifest, and Home Screen icons (`192×192`, `512×512`, `180×180`, `32×32`).
* **Offline-First Store Mode:** IndexedDB cached snapshots (`items`, `recipes`, `catalog`, `units`), optimistic offline list mutations (add, check/uncheck, step quantity, delete), and automatic queue replay upon reconnecting, paired with service worker (`sw.js`) app-shell caching.
* **ARM64 Docker & Cloudflare Tunnel/Access Deployment:** Containerised FastAPI + Vite stack ([deploy/Dockerfile](deploy/Dockerfile), [deploy/compose.yaml](deploy/compose.yaml)) running on Asahi Linux behind Cloudflare Tunnel and One-time PIN Cloudflare Access, with credential-aware PWA manifest loading.

---

## Planned Features (Remaining)

### Quality-of-Life (Quick Wins)
* **Item Notes UI:** Optional per-item shopping notes input on the List page *(backend column ready; UI pending)*.
* **Screen Wake Lock:** Optional "Keep screen awake" toggle while shopping or cooking *(auto dark mode is complete)*.

### Future / Larger Features
* **Multiple Lists / Store Tabs:** Separate lists for different stores (e.g., Grocery, Costco, Hardware).
* **Store-Specific Aisle / Category Grouping:** Customisable, non-standard aisle/section groupings tailored to your local store's actual layout *(backend columns ready; pairs naturally with Store Tabs)*.
* **Weekly Meal Planner:** Assign recipes to days of the week and generate the week's shopping list in one go.
* **Database Backups & Versioned Schema Migrations:** Pre-upgrade SQLite backups and versioned schema migrations (`app_meta`) to safely upgrade the live server database when introducing Store Tabs, Store-Specific Aisles, or new catalogue fields.
