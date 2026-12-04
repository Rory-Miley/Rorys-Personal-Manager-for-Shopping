# Rorys-Personal-Manager-for-Shopping
**RPM-Shop** (*Rory's Personal Manager for Shopping*) — A self-hosted, mobile-first web app for storing recipes, building shared household shopping lists, and syncing in real time.

See [shopping_list_app_architecture.md](shopping_list_app_architecture.md) for the web architecture, hosting setup, and data model.

---

## Planned Features

### 1. Core Shopping List (v1)
* **Real-Time Shared Sync:** Adding, checking off, editing, or deleting items on one phone immediately updates the other phone.
* **Offline-First Store Mode:** Check off or add items in grocery store dead zones; actions queue locally and sync automatically once signal returns.
* **Aisle / Category Grouping:** Group and sort items by store section (Produce, Dairy, Pantry, Frozen, etc.) for faster shopping trips.
* **Quantities, Units & Notes:** Attach optional amounts (e.g., `2 cans`, `500 g`) and short notes (e.g., `"unsalted"`).
* **One-Tap Clear Cart:** Quickly remove all checked-off items after a shopping trip.

### 2. Recipe Book & List Integration (v1 / v2)
* **Recipe Storage:** Save recipes with title, servings, prep/cook times, ingredients, instructions, tags, and an optional source URL.
* **One-Tap "Add Recipe to List":** Push a recipe's ingredients directly onto the active shopping list.
* **Pantry Staple Pre-Check:** Review and uncheck ingredients you already have at home (like salt, oil, or spices) before adding a recipe to the list.
* **Serving Scaling:** Scale ingredient quantities up or down before adding them to the shopping list.
* **Search & Tag Filtering:** Filter recipes by tag (e.g., `Quick`, `Vegetarian`, `Favorites`) or search by ingredient.

### 3. Quality of Life & Future Ideas
* **Multiple Lists / Store Tabs:** Separate lists for different stores (e.g., Grocery, Costco, Hardware).
* **Frequent Staples / Autocomplete:** Quick-add list of recurring household items (milk, eggs, coffee) and autocomplete from past items.
* **Smart Ingredient Merging:** Combine duplicate ingredients automatically when adding multiple recipes (e.g., merging two separate entries for onions or milk).
* **Weekly Meal Planner:** Assign recipes to days of the week and generate the week's shopping list in one click.
* **Dark Mode & Screen Wake Lock:** Battery-friendly dark theme and an optional "Keep screen awake" toggle while shopping or cooking.
