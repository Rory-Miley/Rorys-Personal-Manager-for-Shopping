import { useState, type FormEvent } from "react";
import { api } from "../api";
import type { ShoppingItem } from "../types";

interface Props {
  items: ShoppingItem[];
  onRefresh: () => Promise<void>;
}

export function ShoppingListView({ items, onRefresh }: Props) {
  const [name, setName] = useState("");
  const [quantity, setQuantity] = useState("");
  const [unit, setUnit] = useState("");
  const [busy, setBusy] = useState(false);

  const handleAdd = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed || busy) return;

    setBusy(true);
    try {
      const parsedQty = quantity.trim() ? Number(quantity) : null;
      await api.createItem({
        name: trimmed,
        quantity: parsedQty && !Number.isNaN(parsedQty) ? parsedQty : null,
        unit: unit.trim() || null,
      });
      setName("");
      setQuantity("");
      setUnit("");
      await onRefresh();
    } finally {
      setBusy(false);
    }
  };

  const handleToggle = async (item: ShoppingItem) => {
    await api.toggleItem(item.id, !item.checked);
    await onRefresh();
  };

  const handleDelete = async (id: number) => {
    await api.deleteItem(id);
    await onRefresh();
  };

  const handleClearChecked = async () => {
    await api.clearChecked();
    await onRefresh();
  };

  const unchecked = items.filter((i) => !i.checked);
  const checked = items.filter((i) => i.checked);

  return (
    <div className="space-y-4">
      <form onSubmit={handleAdd} className="space-y-2 rounded-2xl bg-white p-3 shadow-sm ring-1 ring-zinc-200 dark:bg-zinc-900 dark:ring-zinc-800">
        <div className="flex gap-2">
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Add item (e.g., Oat milk)..."
            className="min-w-0 flex-1 rounded-xl bg-zinc-100 px-3.5 py-2.5 text-base outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
          />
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
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
            placeholder="Qty"
            className="w-24 rounded-xl bg-zinc-100 px-3 py-1.5 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
          />
          <input
            type="text"
            value={unit}
            onChange={(e) => setUnit(e.target.value)}
            placeholder="Unit (cans, g, lbs...)"
            className="min-w-0 flex-1 rounded-xl bg-zinc-100 px-3 py-1.5 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
          />
        </div>
      </form>

      {unchecked.length === 0 && checked.length === 0 ? (
        <p className="py-12 text-center text-sm text-zinc-500 dark:text-zinc-400">
          Your shopping list is empty. Add an item above or push ingredients from a recipe.
        </p>
      ) : (
        <ul className="space-y-2">
          {unchecked.map((item) => (
            <li
              key={item.id}
              className="flex items-center gap-3 rounded-2xl bg-white p-3.5 shadow-sm ring-1 ring-zinc-200 dark:bg-zinc-900 dark:ring-zinc-800"
            >
              <button
                type="button"
                onClick={() => handleToggle(item)}
                aria-label={`Check ${item.name}`}
                className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2 border-zinc-300 active:scale-90 dark:border-zinc-600"
              />
              <button
                type="button"
                onClick={() => handleToggle(item)}
                className="min-w-0 flex-1 text-left"
              >
                <div className="font-medium leading-snug">{item.name}</div>
                {(item.quantity !== null || item.unit || item.notes) && (
                  <div className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
                    {[item.quantity, item.unit].filter((v) => v !== null && v !== "").join(" ")}
                    {item.notes ? ` · ${item.notes}` : ""}
                  </div>
                )}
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
                  className="min-w-0 flex-1 text-left line-through"
                >
                  {item.name}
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
