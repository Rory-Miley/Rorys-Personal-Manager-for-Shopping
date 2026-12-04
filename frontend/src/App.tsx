import { useCallback, useEffect, useState } from "react";
import { api, connectSyncSocket } from "./api";
import { RecipesView } from "./components/RecipesView";
import { ShoppingListView } from "./components/ShoppingListView";
import type { Recipe, ShoppingItem } from "./types";

type Tab = "list" | "recipes";

export default function App() {
  const [tab, setTab] = useState<Tab>("list");
  const [items, setItems] = useState<ShoppingItem[]>([]);
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [connected, setConnected] = useState(false);

  const loadItems = useCallback(async () => {
    setItems(await api.listItems());
  }, []);

  const loadRecipes = useCallback(async () => {
    setRecipes(await api.listRecipes());
  }, []);

  useEffect(() => {
    void loadItems();
    void loadRecipes();

    return connectSyncSocket((event) => {
      if (event === "items_updated") void loadItems();
      if (event === "recipes_updated") void loadRecipes();
    }, setConnected);
  }, [loadItems, loadRecipes]);

  const activeCount = items.filter((i) => !i.checked).length;

  return (
    <div className="mx-auto flex min-h-dvh max-w-lg flex-col">
      <header className="sticky top-0 z-10 flex items-center justify-between border-b border-zinc-200 bg-white/85 px-4 py-3 backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/85">
        <h1 className="text-lg font-bold tracking-tight">RPM-Shop</h1>
        <span className="flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400">
          <span
            className={`h-2 w-2 rounded-full ${connected ? "bg-emerald-500" : "bg-amber-500"}`}
          />
          {connected ? "Live" : "Reconnecting"}
        </span>
      </header>

      <main className="flex-1 px-4 py-4 pb-24">
        {tab === "list" ? (
          <ShoppingListView items={items} onRefresh={loadItems} />
        ) : (
          <RecipesView
            recipes={recipes}
            onRefresh={loadRecipes}
            onAddedToList={() => {
              void loadItems();
              setTab("list");
            }}
          />
        )}
      </main>

      <nav className="pb-safe fixed inset-x-0 bottom-0 z-10 mx-auto flex max-w-lg border-t border-zinc-200 bg-white/95 backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/95">
        <button
          type="button"
          onClick={() => setTab("list")}
          className={`flex flex-1 flex-col items-center py-2.5 text-xs font-medium ${
            tab === "list"
              ? "text-emerald-600 dark:text-emerald-400"
              : "text-zinc-500 dark:text-zinc-400"
          }`}
        >
          <span className="text-base">🛒</span>
          <span>List {activeCount > 0 ? `(${activeCount})` : ""}</span>
        </button>
        <button
          type="button"
          onClick={() => setTab("recipes")}
          className={`flex flex-1 flex-col items-center py-2.5 text-xs font-medium ${
            tab === "recipes"
              ? "text-emerald-600 dark:text-emerald-400"
              : "text-zinc-500 dark:text-zinc-400"
          }`}
        >
          <span className="text-base">📖</span>
          <span>Recipes</span>
        </button>
      </nav>
    </div>
  );
}
