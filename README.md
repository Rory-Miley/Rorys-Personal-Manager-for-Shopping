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
* **Recipe Storage & Structured Ingredients:** Save recipes with servings, structured `Qty` / `Unit` / `Ingredient` rows, and instructions, with ingredients displayed in each device's chosen unit system.
* **Recipe Favourites, Search & Filtering:** Favourite recipes (`⭐`), search by title, tag, or ingredient, and filter to `⭐ Favourites`.
* **Add-to-List Popup Modal:** Review and uncheck ingredients you already have and scale servings before adding items to your shopping list.

### 4. Configure (Items Database)
* **Unified Searchable Catalogue:** Tracks every item ever used, seeded with 103 common ingredients and household/kitchen utilities (`Sponges`, `Bin bags`, `Dishwasher tabs`).
* **Per-Item Preferences & Merging:** Toggle Favourites (emerald highlight), filter to `⭐ Favourites`, set Freedoms preferred units and `grams_per_cup`, manage lowercase alias rules, or merge duplicate items directly into an existing item.

### 5. Mobile-First PWA Shell & Offline Dead-Zone Mode
* **3-Tab Bottom Navigation:** One-handed `List` / `Recipes` / `Configure` bar with system-aware auto dark mode, PWA manifest, and Home Screen icons (`192×192`, `512×512`, `180×180`, `32×32`).
* **Offline-First Store Mode:** IndexedDB cached snapshots (`items`, `recipes`, `catalog`, `units`), optimistic offline list mutations (add, check/uncheck, step quantity, delete), and automatic queue replay upon reconnecting, paired with service worker (`sw.js`) app-shell caching.
* **ARM64 Docker & Cloudflare Tunnel/Access Deployment:** Containerised FastAPI + Vite stack ([deploy/Dockerfile](deploy/Dockerfile), [deploy/compose.yaml](deploy/compose.yaml)) running on Asahi Linux at `https://shop.rorymiley.com` behind Cloudflare Tunnel and One-time PIN Cloudflare Access, with credential-aware PWA manifest loading.

---

## Planned Features (Remaining)

* **Aisle / Category Grouping:** Assign store sections (Produce, Dairy, Pantry, Frozen, etc.) and group/sort the shopping list by aisle *(backend column ready; UI pending)*.
* **Recipe Editing & Extra Metadata:** Edit existing recipes and expose prep/cook times, tags, and source URLs in the UI *(backend fields ready; UI pending)*.
* **Item Notes UI:** Optional per-item shopping notes input on the List page *(backend column ready; UI pending)*.
* **Multiple Lists / Store Tabs:** Separate lists for different stores (e.g., Grocery, Costco, Hardware).
* **Weekly Meal Planner:** Assign recipes to days of the week and generate the week's shopping list in one go.
* **Screen Wake Lock:** Optional "Keep screen awake" toggle while shopping or cooking *(auto dark mode is complete)*.
