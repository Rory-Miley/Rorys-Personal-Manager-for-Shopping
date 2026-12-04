import { useMemo, useState, type FormEvent } from "react";
import { api } from "../api";
import type {
  CatalogItem,
  FavouriteItem,
  ItemUnitTotal,
  Recipe,
  ShoppingItem,
  UnitSystem,
  UnitsMetadata,
} from "../types";
import { UnitSelect } from "./UnitSelect";

interface Props {
  items: ShoppingItem[];
  favourites: FavouriteItem[];
  catalog: CatalogItem[];
  recipes: Recipe[];
  unitSystem: UnitSystem;
  unitsMeta: UnitsMetadata | null;
  onRefresh: () => Promise<void>;
  onOptimisticItems: (updater: (prev: ShoppingItem[]) => ShoppingItem[]) => void;
  onQueueChanged: () => Promise<void>;
}

function buildOptimisticItem(
  name: string,
  quantity: number,
  unit: string | null
): ShoppingItem {
  const now = new Date().toISOString();
  const tempId = -Date.now() - Math.floor(Math.random() * 1000);
  const display: ItemUnitTotal = { quantity, unit };
  return {
    id: tempId,
    name,
    quantity,
    unit,
    category: null,
    notes: null,
    checked: false,
    recipe_id: null,
    created_at: now,
    updated_at: now,
    sources: [
      {
        id: tempId,
        source_type: "manual",
        recipe_id: null,
        source_label: "Manual",
        quantity,
        unit,
        display_metric: display,
        display_freedoms: display,
      },
    ],
    totals: [display],
    totals_metric: [display],
    totals_freedoms: [display],
  };
}

function formatQty(qty: number): string {
  return Number.isInteger(qty) ? String(qty) : String(Number(qty.toFixed(2)));
}

function formatAmount(qty: number, unit: string | null): string {
  return `${formatQty(qty)}${unit ? ` ${unit}` : ""}`;
}

function getTotalsForSystem(item: ShoppingItem, unitSystem: UnitSystem): ItemUnitTotal[] {
  const list = unitSystem === "freedoms" ? item.totals_freedoms : item.totals_metric;
  if (list && list.length > 0) return list;
  if (item.totals && item.totals.length > 0) return item.totals;
  return [{ quantity: item.quantity, unit: item.unit }];
}

function formatItemTotals(item: ShoppingItem, unitSystem: UnitSystem): string {
  return getTotalsForSystem(item, unitSystem)
    .map((t) => formatAmount(t.quantity, t.unit))
    .join(" + ");
}

function minStepAmount(unit: string | null): number {
  if (unit === "g" || unit === "ml") return 50;
  if (unit === "kg" || unit === "L" || unit === "lb" || unit === "cup") return 0.5;
  return 1;
}

function canDecrement(item: ShoppingItem, unitSystem: UnitSystem): boolean {
  const totals = getTotalsForSystem(item, unitSystem);
  const target =
    totals.length === 1
      ? totals[0]
      : totals.find((t) => t.unit === null) ?? totals[0];
  if (!target) return false;
  return target.quantity > minStepAmount(target.unit) + 1e-4;
}

export function ShoppingListView({
  items,
  favourites,
  catalog,
  recipes,
  unitSystem,
  unitsMeta,
  onRefresh,
  onOptimisticItems,
  onQueueChanged,
}: Props) {
  const [name, setName] = useState("");
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [quantity, setQuantity] = useState("");
  const [unit, setUnit] = useState("");
  const [busy, setBusy] = useState(false);
  const [addingFav, setAddingFav] = useState<string | null>(null);
  const [busyRecipeId, setBusyRecipeId] = useState<number | null>(null);

  const suggestions = useMemo(() => {
    const q = name.trim().toLowerCase();
    if (!q) return [];
    const matches: Array<{ item: CatalogItem; matchedAlias: string | null; rank: number }> = [];
    for (const item of catalog) {
      const lowerName = item.name.toLowerCase();
      if (lowerName.includes(q)) {
        matches.push({
          item,
          matchedAlias: null,
          rank: lowerName.startsWith(q) ? 0 : 2,
        });
        continue;
      }
      const aliasHit = item.aliases.find((a) => a.alias.toLowerCase().includes(q));
      if (aliasHit) {
        matches.push({
          item,
          matchedAlias: aliasHit.alias,
          rank: aliasHit.alias.toLowerCase().startsWith(q) ? 1 : 3,
        });
      }
    }
    matches.sort((a, b) => a.rank - b.rank || a.item.name.localeCompare(b.item.name));
    const top = matches.slice(0, 6);
    if (top.length === 1 && top[0].item.name.toLowerCase() === q) {
      return [];
    }
    return top;
  }, [catalog, name]);

  const handleAdd = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed || busy) return;

    setBusy(true);
    try {
      const parsedQty = quantity.trim() ? Number(quantity) : null;
      const qty = parsedQty && !Number.isNaN(parsedQty) && parsedQty > 0 ? parsedQty : 1;
      const chosenUnit = unit || null;
      const res = await api.createItem({
        name: trimmed,
        quantity: qty,
        unit: chosenUnit,
      });
      setName("");
      setShowSuggestions(false);
      setQuantity("");
      setUnit("");
      if (res.queued) {
        onOptimisticItems((prev) => [buildOptimisticItem(trimmed, qty, chosenUnit), ...prev]);
        await onQueueChanged();
      } else {
        await onRefresh();
      }
    } finally {
      setBusy(false);
    }
  };

  const handleToggle = async (item: ShoppingItem) => {
    const nextChecked = !item.checked;
    onOptimisticItems((prev) =>
      prev.map((row) => (row.id === item.id ? { ...row, checked: nextChecked } : row))
    );
    const res = await api.toggleItem(item.id, nextChecked);
    if (res.queued) {
      await onQueueChanged();
    } else {
      await onRefresh();
    }
  };

  const handleStepQuantity = async (item: ShoppingItem, delta: number) => {
    if (delta < 0 && !canDecrement(item, unitSystem)) return;
    const res = await api.stepItemQuantity(item.id, delta, unitSystem);
    if (res.queued) {
      onOptimisticItems((prev) =>
        prev.map((row) => {
          if (row.id !== item.id) return row;
          const bumpTotals = (list: ItemUnitTotal[]) =>
            list.map((t, idx) => {
              const isTarget =
                list.length === 1
                  ? idx === 0
                  : t.unit === null || (list.every((x) => x.unit !== null) && idx === 0);
              if (!isTarget) return t;
              const step = minStepAmount(t.unit);
              const nextQty = Math.max(step, Number((t.quantity + delta * step).toFixed(2)));
              return { ...t, quantity: nextQty };
            });
          return {
            ...row,
            totals_metric: bumpTotals(row.totals_metric),
            totals_freedoms: bumpTotals(row.totals_freedoms),
          };
        })
      );
      await onQueueChanged();
    } else {
      await onRefresh();
    }
  };

  const handleDelete = async (id: number) => {
    onOptimisticItems((prev) => prev.filter((row) => row.id !== id));
    const res = await api.deleteItem(id);
    if (res.queued) {
      await onQueueChanged();
    } else {
      await onRefresh();
    }
  };

  const handleDeleteSource = async (itemId: number, sourceId: number) => {
    onOptimisticItems((prev) =>
      prev.flatMap((row) => {
        if (row.id !== itemId) return [row];
        const remaining = row.sources.filter((s) => s.id !== sourceId);
        if (remaining.length === 0) return [];
        return [{ ...row, sources: remaining }];
      })
    );
    const res = await api.deleteItemSource(itemId, sourceId);
    if (res.queued) {
      await onQueueChanged();
    } else {
      await onRefresh();
    }
  };

  const handleClearChecked = async () => {
    onOptimisticItems((prev) => prev.filter((row) => !row.checked));
    const res = await api.clearChecked();
    if (res.queued) {
      await onQueueChanged();
    } else {
      await onRefresh();
    }
  };

  const handleAddFavourite = async (fav: FavouriteItem) => {
    if (addingFav !== null) return;
    setAddingFav(fav.name);
    try {
      const qty = fav.default_quantity ?? 1;
      const favUnit = fav.default_unit ?? null;
      const res = await api.createItem({
        name: fav.name,
        quantity: qty,
        unit: favUnit,
      });
      if (res.queued) {
        onOptimisticItems((prev) => [buildOptimisticItem(fav.name, qty, favUnit), ...prev]);
        await onQueueChanged();
      } else {
        await onRefresh();
      }
    } finally {
      setAddingFav(null);
    }
  };

  const handleRemoveRecipe = async (recipe: Recipe) => {
    if (busyRecipeId !== null) return;
    setBusyRecipeId(recipe.id);
    try {
      await api.removeRecipeFromList(recipe.id);
      await onRefresh();
    } finally {
      setBusyRecipeId(null);
    }
  };

  const unchecked = items.filter((i) => !i.checked);
  const checked = items.filter((i) => i.checked);
  const activeNames = new Set(unchecked.map((i) => i.name.trim().toLowerCase()));

  const activeRecipeIds = new Set<number>();
  for (const item of items) {
    for (const src of item.sources) {
      if (src.source_type === "recipe" && src.recipe_id !== null) {
        activeRecipeIds.add(src.recipe_id);
      }
    }
  }
  const activeRecipes = recipes.filter((r) => activeRecipeIds.has(r.id));

  return (
    <div className="space-y-4">
      <form
        onSubmit={handleAdd}
        className="space-y-2 rounded-2xl bg-white p-3 shadow-sm ring-1 ring-zinc-200 dark:bg-zinc-900 dark:ring-zinc-800"
      >
        <div className="flex gap-2">
          <div className="relative min-w-0 flex-1">
            <input
              type="text"
              value={name}
              autoComplete="off"
              onFocus={() => setShowSuggestions(true)}
              onBlur={() => setShowSuggestions(false)}
              onKeyDown={(e) => {
                if (e.key === "Escape") setShowSuggestions(false);
              }}
              onChange={(e) => {
                setName(e.target.value);
                setShowSuggestions(true);
              }}
              placeholder="Add item (e.g., Oat milk)..."
              className="w-full rounded-xl bg-zinc-100 px-3.5 py-2.5 text-base outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
            />
            {showSuggestions && suggestions.length > 0 && (
              <ul className="absolute inset-x-0 top-full z-20 mt-1 overflow-hidden rounded-xl bg-white shadow-lg ring-1 ring-zinc-200 dark:bg-zinc-900 dark:ring-zinc-700">
                {suggestions.map(({ item, matchedAlias }) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      onMouseDown={(e) => {
                        e.preventDefault();
                        setName(item.name);
                        setShowSuggestions(false);
                      }}
                      className="flex w-full items-center justify-between gap-2 px-3.5 py-2 text-left text-sm hover:bg-zinc-100 dark:hover:bg-zinc-800"
                    >
                      <span className="font-medium">
                        {item.is_favourite ? "⭐ " : ""}
                        {item.name}
                      </span>
                      {matchedAlias && (
                        <span className="text-xs text-zinc-400">← {matchedAlias}</span>
                      )}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <button
            type="submit"
            disabled={busy || !name.trim()}
            className="rounded-xl bg-emerald-600 px-4 py-2.5 font-medium text-white active:scale-95 disabled:opacity-40"
          >
            Add
          </button>
        </div>
        <div className="flex gap-2">
          <input
            type="number"
            step="any"
            min="0.01"
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
            placeholder="Qty (default 1)"
            className="w-32 rounded-xl bg-zinc-100 px-3 py-1.5 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
          />
          <UnitSelect
            value={unit}
            onChange={setUnit}
            unitsMeta={unitsMeta}
            unitSystem={unitSystem}
            emptyLabel="No unit (count)"
            className="min-w-0 flex-1 rounded-xl bg-zinc-100 px-3 py-1.5 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
          />
        </div>
      </form>

      {favourites.length > 0 && (
        <section className="space-y-2">
          <h2 className="px-1 text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
            Favourites
          </h2>
          <div className="flex flex-wrap gap-2">
            {favourites.map((fav) => {
              const onList = activeNames.has(fav.name.trim().toLowerCase());
              return (
                <button
                  key={fav.id}
                  type="button"
                  disabled={addingFav === fav.name}
                  onClick={() => handleAddFavourite(fav)}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-medium shadow-sm ring-1 transition active:scale-95 disabled:opacity-50 ${
                    onList
                      ? "bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-800"
                      : "bg-white text-zinc-700 ring-zinc-200 hover:bg-zinc-50 dark:bg-zinc-900 dark:text-zinc-200 dark:ring-zinc-800 dark:hover:bg-zinc-800"
                  }`}
                >
                  <span className="font-bold text-emerald-600 dark:text-emerald-400">+</span>
                  <span>{fav.name}</span>
                </button>
              );
            })}
          </div>
        </section>
      )}

      {activeRecipes.length > 0 && (
        <section className="space-y-2">
          <h2 className="px-1 text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
            Recipes on List
          </h2>
          <div className="flex flex-wrap gap-2">
            {activeRecipes.map((recipe) => (
              <button
                key={recipe.id}
                type="button"
                disabled={busyRecipeId === recipe.id}
                onClick={() => handleRemoveRecipe(recipe)}
                aria-label={`Remove ${recipe.title} from list`}
                className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3.5 py-1.5 text-sm font-medium text-emerald-700 shadow-sm ring-1 ring-emerald-200 transition active:scale-95 disabled:opacity-50 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-800"
              >
                <span>📖</span>
                <span>{recipe.title}</span>
                <span className="ml-0.5 text-xs font-bold opacity-75">✕</span>
              </button>
            ))}
          </div>
        </section>
      )}

      {unchecked.length === 0 && checked.length === 0 ? (
        <p className="py-10 text-center text-sm text-zinc-500 dark:text-zinc-400">
          Your shopping list is empty. Add an item, tap a favourite, or add a recipe above.
        </p>
      ) : (
        <ul className="space-y-2">
          {unchecked.map((item) => {
            const extraNote =
              item.notes && !item.sources.some((s) => s.source_label === item.notes)
                ? item.notes
                : null;
            return (
              <li
                key={item.id}
                className="flex items-center gap-2.5 rounded-2xl bg-white p-3.5 shadow-sm ring-1 ring-zinc-200 dark:bg-zinc-900 dark:ring-zinc-800"
              >
                <button
                  type="button"
                  onClick={() => handleToggle(item)}
                  aria-label={`Check ${item.name}`}
                  className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2 border-zinc-300 active:scale-90 dark:border-zinc-600"
                />
                <div className="min-w-0 flex-1">
                  <button
                    type="button"
                    onClick={() => handleToggle(item)}
                    className="block w-full text-left font-medium leading-snug"
                  >
                    {item.name}
                  </button>
                  {item.sources.length > 0 && (
                    <div className="mt-1 flex flex-wrap gap-1">
                      {item.sources.map((src) => {
                        const disp =
                          unitSystem === "freedoms" ? src.display_freedoms : src.display_metric;
                        const label =
                          item.sources.length > 1 || disp.unit
                            ? `${src.source_label} (${formatAmount(disp.quantity, disp.unit)})`
                            : src.source_label;
                        const isRecipe = src.source_type === "recipe";
                        return (
                          <span
                            key={src.id}
                            className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ${
                              isRecipe
                                ? "bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-800"
                                : "bg-zinc-100 text-zinc-600 ring-zinc-200 dark:bg-zinc-800 dark:text-zinc-300 dark:ring-zinc-700"
                            }`}
                          >
                            <span>{label}</span>
                            <button
                              type="button"
                              onClick={() => handleDeleteSource(item.id, src.id)}
                              aria-label={`Remove ${src.source_label} from ${item.name}`}
                              className="ml-0.5 opacity-60 hover:text-red-500 hover:opacity-100"
                            >
                              ✕
                            </button>
                          </span>
                        );
                      })}
                    </div>
                  )}
                  {extraNote && (
                    <div className="mt-0.5 truncate text-xs text-zinc-500 dark:text-zinc-400">
                      {extraNote}
                    </div>
                  )}
                </div>
                <div className="flex shrink-0 items-center gap-1 rounded-xl bg-zinc-100 p-1 dark:bg-zinc-800">
                  <button
                    type="button"
                    disabled={!canDecrement(item, unitSystem)}
                    onClick={() => handleStepQuantity(item, -1)}
                    aria-label={`Decrease ${item.name} quantity`}
                    className="flex h-7 w-7 items-center justify-center rounded-lg text-sm font-bold text-zinc-700 active:scale-90 disabled:opacity-30 dark:text-zinc-200"
                  >
                    −
                  </button>
                  <span className="min-w-[2.5rem] px-1 text-center text-xs font-semibold tabular-nums">
                    {formatItemTotals(item, unitSystem)}
                  </span>
                  <button
                    type="button"
                    onClick={() => handleStepQuantity(item, 1)}
                    aria-label={`Increase ${item.name} quantity`}
                    className="flex h-7 w-7 items-center justify-center rounded-lg text-sm font-bold text-emerald-600 active:scale-90 dark:text-emerald-400"
                  >
                    +
                  </button>
                </div>
                <button
                  type="button"
                  onClick={() => handleDelete(item.id)}
                  aria-label={`Delete ${item.name}`}
                  className="rounded-lg px-2 py-1 text-xs text-zinc-400 hover:text-red-500"
                >
                  ✕
                </button>
              </li>
            );
          })}
        </ul>
      )}

      {checked.length > 0 && (
        <div className="space-y-2 pt-2">
          <div className="flex items-center justify-between px-1">
            <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
              In Cart ({checked.length})
            </span>
            <button
              type="button"
              onClick={handleClearChecked}
              className="text-xs font-medium text-red-600 hover:underline dark:text-red-400"
            >
              Clear checked
            </button>
          </div>
          <ul className="space-y-2 opacity-60">
            {checked.map((item) => (
              <li
                key={item.id}
                className="flex items-center gap-3 rounded-2xl bg-white p-3.5 ring-1 ring-zinc-200 dark:bg-zinc-900 dark:ring-zinc-800"
              >
                <button
                  type="button"
                  onClick={() => handleToggle(item)}
                  aria-label={`Uncheck ${item.name}`}
                  className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-xs text-white active:scale-90"
                >
                  ✓
                </button>
                <button
                  type="button"
                  onClick={() => handleToggle(item)}
                  className="min-w-0 flex-1 text-left"
                >
                  <div className="line-through">
                    {item.name} ({formatItemTotals(item, unitSystem)})
                  </div>
                </button>
                <button
                  type="button"
                  onClick={() => handleDelete(item.id)}
                  aria-label={`Delete ${item.name}`}
                  className="rounded-lg px-2 py-1 text-xs text-zinc-400 hover:text-red-500"
                >
                  ✕
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
