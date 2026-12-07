# RPM-Shoppin' — Web Architecture

## Project Summary & Goals
A lightweight, self-hosted, mobile-first Progressive Web App (PWA) built for two household users (Android and iOS) to manage recipes and a shared grocery/shopping list.

* **Cross-Platform PWA:** Runs in mobile browsers and installs to the home screen on both Android (Chrome) and iPhone (Safari) without app store deployment.
* **Self-Hosted & Local Data:** Runs on the home server (Asahi Linux on Apple Silicon) alongside Home Assistant, keeping all recipes and shopping data in a local SQLite database.
* **Zero Open Router Ports:** Exposed exclusively through an outbound **Cloudflare Tunnel (`cloudflared`)**, keeping the home router firewall completely closed and the home IP hidden.
* **Edge Authentication:** Protected by **Cloudflare Access** (Zero Trust) allowlisted to two household email addresses, blocking unauthorized traffic before it reaches the home server.
* **Real-Time Sync:** Adding, checking off, or editing items on one phone pushes live updates to the other phone over WebSockets (or Server-Sent Events).
* **Store-Ready Offline Support:** Service Worker caches the app shell, and an offline queue (IndexedDB) stores actions made in grocery store dead zones and syncs them automatically once signal returns.

---

## System Architecture

```text
+-----------------------+          +-----------------------+
|   Android (Chrome)    |          |    iPhone (Safari)    |
|     Installed PWA     |          |     Installed PWA     |
+-----------+-----------+          +-----------+-----------+
            |                                  |
            +----------------+-----------------+
                             |  1. HTTPS + WebSockets
                             v
            +----------------------------------+
            |         Cloudflare Edge          |
            |  - Automatic HTTPS / TLS certs   |
            |  - Cloudflare Access (2 emails)  |
            +----------------+-----------------+
                             |
                             |  2. Encrypted Outbound Tunnel
                             |     (No open router ports)
                             v
+----------------------------------------------------------+
|         Home Server (Asahi Linux / Apple Silicon)        |
|                                                          |
|  +--------------------+      +------------------------+  |
|  |    cloudflared     | ---> |   RPM-Shop App Server  |  |
|  |  (Tunnel Daemon)   |      |  - Static PWA Frontend |  |
|  +--------------------+      |  - REST API + WS Sync  |  |
|                              +-----------+------------+  |
|                                          |               |
|                                          v               |
|                              +------------------------+  |
|                              |   SQLite Database      |  |
|                              |  (lists, items,        |  |
|                              |   recipes, ingredients) |  |
|                              +------------------------+  |
+----------------------------------------------------------+
```

---

## Tech Stack Breakdown

| Layer | Technology | Role |
| :--- | :--- | :--- |
| **Frontend UI** | React + TypeScript + Tailwind CSS (Vite) | Mobile-first single-page interface with bottom tab bar, auto dark mode, and large tap targets. |
| **PWA Wrapper** | `manifest.json` + `sw.js` + IndexedDB | Enables "Add to Home Screen", offline asset caching, and offline action queuing. |
| **Backend & Sync** | Python (FastAPI + Uvicorn) | Serves `frontend/dist`, exposes REST endpoints, and broadcasts live updates via WebSockets. |
| **Database** | SQLite | Zero-config, single-file local database for shopping items, recipes, and ingredients. |
| **Edge Proxy & Auth** | Cloudflare Tunnel + Cloudflare Access | Provides valid HTTPS, hides home IP, and enforces 2-user email authentication at the edge. |
| **Host Environment** | Asahi Linux (`aarch64` / Apple Silicon) | Runs RPM-Shop (via Docker or `systemd`) and `cloudflared` alongside Home Assistant. |

---

## Planned File Structure

```text
Rorys-Personal-Manager-for-Shopping/
├── README.md                 # Project overview & planned features
├── shopping_list_app_architecture.md
├── backend/
│   ├── main.py               # FastAPI app, REST API, WebSocket broadcast, static file serving
│   ├── db.py                 # SQLite connection & schema initialization
│   ├── units.py              # Acceptable units & metric/US conversion matrix
│   ├── recipe_importer.py    # Gemini AI multimodal recipe importer & SSRF-safe extractors
│   ├── ytdlp_manager.py      # Managed standalone yt-dlp binary check/update helper
│   └── requirements.txt      # Python dependencies (fastapi, uvicorn, google-genai, yt-dlp, etc.)
├── frontend/
│   ├── package.json          # React, TypeScript, Tailwind CSS, Vite dependencies
│   ├── vite.config.ts        # Vite config with /api and /ws dev proxy to :8000
│   ├── index.html            # Vite entry HTML
│   ├── public/
│   │   ├── manifest.json     # PWA metadata (app name, icons, standalone display)
│   │   └── sw.js             # Service worker for caching static app shell assets
│   └── src/
│       ├── App.tsx           # Bottom tab bar shell (List / Recipes / Configure), unit toggle & WS sync
│       ├── api.ts            # Typed REST, NDJSON stream & WebSocket client
│       ├── types.ts          # Shared TypeScript interfaces
│       └── components/       # ShoppingListView, RecipesView, ImportRecipeModal, ConfigureView, UnitSelect
└── deploy/
    ├── Dockerfile            # ARM64-compatible container definition (with ffmpeg)
    ├── compose.yaml          # Optional Docker Compose for app + cloudflared
    └── snapshot_db.sh        # WAL-safe live SQLite snapshot & backup helper script
```

---

## SQLite Data Model

### Table: `items` (Active Shopping List)
| Field | Type | Description |
| :--- | :--- | :--- |
| `id` | `INTEGER PRIMARY KEY` | Unique item ID. |
| `name` | `TEXT NOT NULL` | Item label (e.g., `"Oat milk"`, `"Sourdough bread"`). |
| `quantity` | `REAL` *(optional)* | Numeric amount (e.g., `2`, `500`). |
| `unit` | `TEXT` *(optional)* | Unit of measure (e.g., `"cans"`, `"g"`, `"lbs"`). |
| `category` | `TEXT` *(optional)* | Aisle or group tag (e.g., `"Produce"`, `"Dairy"`). |
| `notes` | `TEXT` *(optional)* | Short shopping note (e.g., `"unsalted"`). |
| `checked` | `INTEGER NOT NULL` | `0` = needed; `1` = in cart / purchased. |
| `recipe_id` | `INTEGER` *(nullable)* | Links back to `recipes.id` if added from a recipe. |
| `created_at` | `TEXT NOT NULL` | ISO-8601 creation timestamp. |
| `updated_at` | `TEXT NOT NULL` | ISO-8601 last modification timestamp. |

### Table: `recipes`
| Field | Type | Description |
| :--- | :--- | :--- |
| `id` | `INTEGER PRIMARY KEY` | Unique recipe ID. |
| `title` | `TEXT NOT NULL` | Recipe name (e.g., `"Weeknight Stir Fry"`). |
| `servings` | `INTEGER` | Base serving count for scaling ingredients. |
| `prep_time` | `TEXT` *(optional)* | Prep duration (e.g., `"15 min"`). |
| `cook_time` | `TEXT` *(optional)* | Cook duration (e.g., `"25 min"`). |
| `instructions` | `TEXT` | Step-by-step cooking instructions (Markdown/plain text). |
| `source_url` | `TEXT` *(optional)* | Original recipe link if imported/referenced. |
| `tags` | `TEXT` *(optional)* | Comma-separated tags (e.g., `"Quick,Vegetarian"`). |
| `is_favourite` | `INTEGER NOT NULL` | `1` = favourited recipe (highlighted & filterable in Recipes view). |
| `created_at` | `TEXT NOT NULL` | ISO-8601 creation timestamp. |
| `updated_at` | `TEXT NOT NULL` | ISO-8601 last modification timestamp. |

### Table: `recipe_ingredients`
| Field | Type | Description |
| :--- | :--- | :--- |
| `id` | `INTEGER PRIMARY KEY` | Unique ingredient row ID. |
| `recipe_id` | `INTEGER NOT NULL` | Foreign key to `recipes.id` (`ON DELETE CASCADE`). |
| `name` | `TEXT NOT NULL` | Ingredient name. |
| `quantity` | `REAL` *(optional)* | Numeric amount for base servings. |
| `unit` | `TEXT` *(optional)* | Unit of measure. |
| `category` | `TEXT` *(optional)* | Default grocery aisle/category. |

### Table: `favourites`
| Field | Type | Description |
| :--- | :--- | :--- |
| `id` | `INTEGER PRIMARY KEY` | Unique favourite ID. |
| `name` | `TEXT NOT NULL UNIQUE` | Case-insensitive unique favourite item name (seeded once via `app_meta`). |
| `created_at` | `TEXT NOT NULL` | ISO-8601 creation timestamp. |

### Table: `item_sources`
| Field | Type | Description |
| :--- | :--- | :--- |
| `id` | `INTEGER PRIMARY KEY` | Unique source contribution ID. |
| `item_id` | `INTEGER NOT NULL` | Foreign key to `items.id` (`ON DELETE CASCADE`). |
| `source_type` | `TEXT NOT NULL` | `'manual'` or `'recipe'`. |
| `recipe_id` | `INTEGER` *(nullable)* | Foreign key to `recipes.id` (`ON DELETE CASCADE`). |
| `source_label` | `TEXT NOT NULL` | Display source (`'Manual'` or the recipe title). |
| `quantity` | `REAL NOT NULL` | Quantity contributed by this source. |
| `unit` | `TEXT` *(optional)* | Unit of measure for this source contribution (enables cross-unit merging). |

### Table: `item_aliases`
| Field | Type | Description |
| :--- | :--- | :--- |
| `id` | `INTEGER PRIMARY KEY` | Unique alias rule ID. |
| `alias` | `TEXT NOT NULL UNIQUE` | Lowercase variant name (e.g., `'onions'`). |
| `canonical` | `TEXT NOT NULL` | Target merged name (e.g., `'Onion'`). |
| `created_at` | `TEXT NOT NULL` | ISO-8601 creation timestamp. |

### Table: `catalog_items`
| Field | Type | Description |
| :--- | :--- | :--- |
| `id` | `INTEGER PRIMARY KEY` | Unique catalogue item ID. |
| `name` | `TEXT NOT NULL UNIQUE` | Canonical item name (auto-populated from list, recipes, and aliases). |
| `is_favourite` | `INTEGER NOT NULL` | `1` = shown in List Favourites bar & highlighted green in Configure. |
| `is_pantry` | `INTEGER NOT NULL` | `1` = pantry staple unchecked by default in Recipe `+ To List` modal. |
| `freedom_unit` | `TEXT` *(optional)* | Preferred US/freedoms display unit override (e.g., `'lb'`, `'cup'`). |
| `grams_per_cup` | `REAL` *(optional)* | Density conversion factor enabling weight ↔ cup conversion in Freedoms mode. |
| `default_quantity` | `REAL` *(optional)* | Default quantity added when tapped from the List Favourites bar (defaults to `1`). |
| `default_unit` | `TEXT` *(optional)* | Default unit added when tapped from the List Favourites bar (e.g., `'loaf'`, `'pack'`). |
| `created_at` | `TEXT NOT NULL` | ISO-8601 creation timestamp. |
| `updated_at` | `TEXT NOT NULL` | ISO-8601 last modification timestamp. |

---

## Security Plan

1. **Closed Home Router:** No ports (`80`, `443`, etc.) are forwarded on the home router. `cloudflared` initiates an outbound-only encrypted tunnel to Cloudflare.
2. **Edge Allowlist (Cloudflare Access):** Cloudflare Zero Trust sits in front of the app domain (e.g., `shop.rorymiley.com`) and requires authentication via one-time email PIN or Google Sign-In, restricted strictly to the two household email addresses.
3. **Local-Only Binding in Production:** The RPM-Shoppin' server only needs to listen on the internal Docker bridge network (or `127.0.0.1`) for `cloudflared` to proxy to it.
4. **Offline & Sync Integrity:** In-store dead zones queue check-offs locally in IndexedDB and replay them over HTTPS/WebSockets once connectivity returns.
