# Household Shopping List Web App — Architecture & Plan

## Project Summary & Goals
A lightweight, mobile-first Progressive Web App (PWA) built for two users (Android and iOS) to maintain a shared grocery and shopping list.

* **Cross-Platform Access:** Runs smoothly in mobile browsers and can be installed to the home screen on both Android (Chrome) and iPhone (Safari) without app store deployment.
* **Real-Time Sync:** Adding, checking off, or deleting items on one phone immediately pushes updates to the other phone.
* **Zero Monthly Cost:** Runs entirely within free-tier quotas using Cloudflare Pages and Firebase's Spark plan (no credit card required).
* **Zero Home-Network Exposure:** Hosted on edge/cloud infrastructure so your Home Assistant server and home router remain completely closed to external internet traffic.
* **Store-Ready Reliability:** Supports offline caching so tapping items in grocery store dead zones queues locally and syncs automatically once signal returns.

---

## System Architecture

```text
+-----------------------+          +-----------------------+
|   Android (Chrome)    |          |    iPhone (Safari)    |
|     Installed PWA     |          |     Installed PWA     |
+-----------+-----------+          +-----------+-----------+
            |                                  |
            |  1. Loads HTML / CSS / JS        |
            +----------------+-----------------+
                             |
                             v
            +----------------------------------+
            |     Cloudflare Pages (Host)      |
            |  - Free *.pages.dev HTTPS URL    |
            |  - Unlimited static bandwidth    |
            +----------------------------------+
                             
            +----------------+-----------------+
            |  2. Auth & Real-Time WebSockets  |
            v                                  v
+----------------------------------------------------------+
|                 Google Firebase (Spark Plan)             |
|  - Firebase Auth: Restricts access to 2 household users  |
|  - Cloud Firestore: Stores list & pushes live updates    |
+----------------------------------------------------------+
```

---

## Tech Stack Breakdown

| Layer | Technology | Role |
| :--- | :--- | :--- |
| **Frontend UI** | HTML, CSS, Vanilla JS (or lightweight framework) | Mobile-friendly single-page interface with large tap targets for one-handed store use. |
| **PWA Wrapper** | `manifest.json` + Service Worker | Enables "Add to Home Screen" full-screen app experience on Android and iOS. |
| **Web Hosting** | Cloudflare Pages | Serves static assets globally over HTTPS with automatic Git-based deployments. |
| **Authentication** | Firebase Authentication | Email/Password or Google Sign-In so only you and your spouse can access the list. |
| **Database & Sync** | Cloud Firestore (`onSnapshot`) | Stores shopping items and streams live changes over WebSockets to open devices. |

---

## Planned File Structure

```text
shopping-list-app/
├── index.html          # Main app shell (login view + active shopping list view)
├── styles.css          # Mobile-first responsive styling and touch-friendly checkboxes
├── app.js              # Firebase initialization, Auth handling, and Firestore onSnapshot sync
├── manifest.json       # PWA metadata (app name, icons, theme color, standalone display)
├── sw.js               # Service worker for caching static app shell assets
└── icons/
    ├── icon-192.png    # Home screen icon (Android / PWA standard)
    └── icon-512.png    # Splash screen / high-res icon
```

---

## Firestore Data Model

### Collection: `items`
Each document in the `items` collection represents a single shopping list entry:

| Field | Type | Description |
| :--- | :--- | :--- |
| `name` | `string` | Item label (e.g., `"Oat milk"`, `"Sourdough bread"`). |
| `checked` | `boolean` | `false` = still needed; `true` = in cart / purchased. |
| `category` | `string` *(optional)* | Aisle or group tag (e.g., `"Produce"`, `"Dairy"`) for future sorting. |
| `createdAt` | `timestamp` | Server timestamp used to order newly added items. |
| `updatedAt` | `timestamp` | Last modification timestamp to keep state consistent across devices. |

---

## Security Plan

1. **No Public Database Access:** Firestore will not run in open test mode.
2. **Allowlisted Household Accounts:** Firebase Authentication will handle sign-in, and Firestore Security Rules will explicitly allow reads and writes **only** if `request.auth.token.email` matches your email or your spouse's email.
3. **Offline Persistence:** Enable Firestore persistent local cache in `app.js` so momentary drops in store cellular reception do not interrupt checking off items.

---

## Next Implementation Steps

1. Create a free Firebase project (Spark plan), enable **Authentication**, and create a **Cloud Firestore** database.
2. Configure Firestore Security Rules locked to your two email addresses.
3. Build `index.html`, `styles.css`, `app.js`, and `manifest.json`.
4. Push the repository to GitHub/GitLab and connect it to **Cloudflare Pages** for automatic deployment.
5. Open the `*.pages.dev` URL on both phones, sign in once, and tap **Add to Home Screen**.