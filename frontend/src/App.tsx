import { useCallback, useEffect, useState } from "react";
import { api, connectSyncSocket } from "./api";
import { ConfigureView } from "./components/ConfigureView";
import { RecipesView } from "./components/RecipesView";
import { ShoppingListView } from "./components/ShoppingListView";
import {
  flushMutationQueue,
  getQueueCount,
  loadSnapshot,
  saveSnapshot,
} from "./offline";
import { APP_VERSION } from "./version";
import type {
  CatalogItem,
  FavouriteItem,
  Recipe,
  ShoppingItem,
  UnitSystem,
  UnitsMetadata,
} from "./types";

type Tab = "list" | "recipes" | "configure";

const UNIT_STORAGE_KEY = "rpm_shop_unit_system";

function readStoredUnitSystem(): UnitSystem {
  const saved = window.localStorage.getItem(UNIT_STORAGE_KEY);
  return saved === "freedoms" ? "freedoms" : "metric";
}

export default function App() {
  const [tab, setTab] = useState<Tab>("list");
  const [unitSystem, setUnitSystem] = useState<UnitSystem>(readStoredUnitSystem);
  const [unitsMeta, setUnitsMeta] = useState<UnitsMetadata | null>(null);
  const [items, setItems] = useState<ShoppingItem[]>([]);
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [connected, setConnected] = useState(false);
  const [online, setOnline] = useState(() =>
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [queuedCount, setQueuedCount] = useState(0);

  const loadItems = useCallback(async () => {
    try {
      const fresh = await api.listItems();
      setItems(fresh);
      void saveSnapshot("items", fresh);
    } catch {
      // Keep cached items when offline
    }
  }, []);

  const loadCatalog = useCallback(async () => {
    try {
      const fresh = await api.listCatalog();
      setCatalog(fresh);
      void saveSnapshot("catalog", fresh);
    } catch {
      // Keep cached catalog when offline
    }
  }, []);

  const loadRecipes = useCallback(async () => {
    try {
      const fresh = await api.listRecipes();
      setRecipes(fresh);
      void saveSnapshot("recipes", fresh);
    } catch {
      // Keep cached recipes when offline
    }
  }, []);

  const refreshQueueCount = useCallback(async () => {
    setQueuedCount(await getQueueCount());
  }, []);

  const syncPending = useCallback(async () => {
    const { flushed, remaining } = await flushMutationQueue();
    setQueuedCount(remaining);
    if (flushed > 0) {
      await Promise.all([loadItems(), loadCatalog(), loadRecipes()]);
    }
  }, [loadItems, loadCatalog, loadRecipes]);

  useEffect(() => {
    void loadSnapshot<UnitsMetadata>("units").then((cached) => {
      if (cached) setUnitsMeta((prev) => prev ?? cached);
    });
    void loadSnapshot<ShoppingItem[]>("items").then((cached) => {
      if (cached) setItems((prev) => (prev.length === 0 ? cached : prev));
    });
    void loadSnapshot<CatalogItem[]>("catalog").then((cached) => {
      if (cached) setCatalog((prev) => (prev.length === 0 ? cached : prev));
    });
    void loadSnapshot<Recipe[]>("recipes").then((cached) => {
      if (cached) setRecipes((prev) => (prev.length === 0 ? cached : prev));
    });
    void refreshQueueCount();

    void api
      .getUnits()
      .then((fresh) => {
        setUnitsMeta(fresh);
        void saveSnapshot("units", fresh);
      })
      .catch(() => {});
    void loadItems();
    void loadCatalog();
    void loadRecipes();
    void syncPending();

    const handleOnline = () => {
      setOnline(true);
      void syncPending();
    };
    const handleOffline = () => {
      setOnline(false);
    };
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);

    const closeSocket = connectSyncSocket(
      (event) => {
        if (event === "items_updated") void loadItems();
        if (event === "recipes_updated") void loadRecipes();
        if (
          event === "catalog_updated" ||
          event === "favourites_updated" ||
          event === "aliases_updated"
        ) {
          void loadCatalog();
        }
      },
      (isConnected) => {
        setConnected(isConnected);
        if (isConnected) {
          setOnline(true);
          void syncPending();
        }
      }
    );

    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
      closeSocket();
    };
  }, [loadItems, loadCatalog, loadRecipes, refreshQueueCount, syncPending]);

  const handleUnitSystemChange = (next: UnitSystem) => {
    setUnitSystem(next);
    window.localStorage.setItem(UNIT_STORAGE_KEY, next);
  };

  const handleOptimisticItems = useCallback(
    (updater: (prev: ShoppingItem[]) => ShoppingItem[]) => {
      setItems((prev) => {
        const next = updater(prev);
        void saveSnapshot("items", next);
        return next;
      });
    },
    []
  );

  const favourites: FavouriteItem[] = catalog
    .filter((c) => c.is_favourite)
    .map((c) => ({
      id: c.id,
      name: c.name,
      default_quantity: c.default_quantity,
      default_unit: c.default_unit,
      created_at: c.created_at,
    }));

  const activeCount = items.filter((i) => !i.checked).length;

  const activeRecipeIds = new Set<number>();
  for (const item of items) {
    for (const src of item.sources) {
      if (src.source_type === "recipe" && src.recipe_id !== null) {
        activeRecipeIds.add(src.recipe_id);
      }
    }
  }

  const handleRemoveRecipeFromList = async (id: number) => {
    await api.removeRecipeFromList(id);
    await loadItems();
  };

  let statusDot = "bg-amber-500";
  let statusText = "Reconnecting";
  if (!online) {
    statusDot = "bg-red-500";
    statusText = queuedCount > 0 ? `Offline (${queuedCount} queued)` : "Offline";
  } else if (queuedCount > 0) {
    statusDot = "bg-amber-500";
    statusText = `Syncing (${queuedCount})`;
  } else if (connected) {
    statusDot = "bg-emerald-500";
    statusText = "Live";
  }

  return (
    <div className="mx-auto flex min-h-dvh max-w-lg flex-col">
      <header className="sticky top-0 z-10 flex items-center justify-between gap-1.5 border-b border-zinc-200 bg-white/85 px-3 py-3 backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/85 sm:gap-2 sm:px-4">
        <div className="flex shrink-0 items-center gap-1.5">
          <h1 className="text-base font-bold tracking-tight sm:text-lg">RPM-Shoppin&apos;</h1>
          <span className="rounded-full bg-zinc-200/80 px-1.5 py-0.5 text-[10px] font-medium leading-none text-zinc-500 dark:bg-zinc-800 dark:text-zinc-400">
            v{APP_VERSION}
          </span>
        </div>
        <select
          value={unitSystem}
          onChange={(e) => handleUnitSystemChange(e.target.value as UnitSystem)}
          aria-label="Unit system"
          className="min-w-0 max-w-[140px] truncate rounded-xl bg-zinc-100 px-2 py-1 text-xs font-medium text-zinc-700 ring-1 ring-zinc-200 outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-900 dark:text-zinc-200 dark:ring-zinc-700 sm:max-w-none sm:px-2.5"
        >
          <option value="metric">Normal (metric)</option>
          <option value="freedoms">Shit units (freedoms)</option>
        </select>
        <span className="flex shrink-0 items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400">
          <span className={`h-2 w-2 rounded-full ${statusDot}`} />
          {statusText}
        </span>
      </header>

      <main className="flex-1 px-4 py-4 pb-24">
        {tab === "list" && (
          <ShoppingListView
            items={items}
            favourites={favourites}
            catalog={catalog}
            recipes={recipes}
            unitSystem={unitSystem}
            unitsMeta={unitsMeta}
            onRefresh={async () => {
              await Promise.all([loadItems(), loadCatalog()]);
            }}
            onOptimisticItems={handleOptimisticItems}
            onQueueChanged={refreshQueueCount}
          />
        )}
        {tab === "recipes" && (
          <RecipesView
            recipes={recipes}
            activeRecipeIds={activeRecipeIds}
            unitSystem={unitSystem}
            unitsMeta={unitsMeta}
            onRefresh={async () => {
              await Promise.all([loadRecipes(), loadItems(), loadCatalog()]);
            }}
            onAddedToList={() => {
              void loadItems();
              setTab("list");
            }}
            onRemoveFromList={handleRemoveRecipeFromList}
          />
        )}
        {tab === "configure" && (
          <ConfigureView
            catalog={catalog}
            unitsMeta={unitsMeta}
            unitSystem={unitSystem}
            onRefresh={async () => {
              await Promise.all([loadCatalog(), loadItems(), loadRecipes()]);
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
        <button
          type="button"
          onClick={() => setTab("configure")}
          className={`flex flex-1 flex-col items-center py-2.5 text-xs font-medium ${
            tab === "configure"
              ? "text-emerald-600 dark:text-emerald-400"
              : "text-zinc-500 dark:text-zinc-400"
          }`}
        >
          <span className="text-base">⚙️</span>
          <span>Configure</span>
        </button>
      </nav>
    </div>
  );
}
