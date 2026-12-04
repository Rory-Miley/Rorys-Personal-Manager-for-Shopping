import { useMemo, useState, type FormEvent } from "react";
import { api } from "../api";
import type { CatalogItem, UnitSystem, UnitsMetadata } from "../types";
import { UnitSelect } from "./UnitSelect";

interface Props {
  catalog: CatalogItem[];
  unitsMeta: UnitsMetadata | null;
  unitSystem: UnitSystem;
  onRefresh: () => Promise<void>;
}

function parseAliasList(input: string): string[] {
  return input
    .split(",")
    .map((part) => part.trim().toLowerCase())
    .filter(Boolean);
}

export function ConfigureView({ catalog, unitsMeta, unitSystem, onRefresh }: Props) {
  const [search, setSearch] = useState("");
  const [favouritesOnly, setFavouritesOnly] = useState(false);
  const [newName, setNewName] = useState("");
  const [addingItem, setAddingItem] = useState(false);
  const [addError, setAddError] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const [gramsDrafts, setGramsDrafts] = useState<Record<number, string>>({});
  const [defaultQtyDrafts, setDefaultQtyDrafts] = useState<Record<number, string>>({});
  const [aliasDrafts, setAliasDrafts] = useState<Record<number, string>>({});
  const [mergeTargets, setMergeTargets] = useState<Record<number, string>>({});
  const [mergingId, setMergingId] = useState<number | null>(null);
  const [cardErrors, setCardErrors] = useState<Record<number, string>>({});

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return catalog.filter((item) => {
      if (favouritesOnly && !item.is_favourite) return false;
      if (!q) return true;
      return (
        item.name.toLowerCase().includes(q) ||
        item.aliases.some((a) => a.alias.toLowerCase().includes(q))
      );
    });
  }, [catalog, favouritesOnly, search]);

  const handleAddItem = async (e: FormEvent) => {
    e.preventDefault();
    const clean = newName.trim();
    if (!clean || addingItem) return;

    setAddingItem(true);
    setAddError(null);
    try {
      const created = await api.createCatalogItem({ name: clean });
      setNewName("");
      setExpandedId(created.id);
      await onRefresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "";
      setAddError(
        msg.includes("409")
          ? "That item is already in your catalogue."
          : "Could not add item."
      );
    } finally {
      setAddingItem(false);
    }
  };

  const handleToggleFavourite = async (item: CatalogItem) => {
    await api.updateCatalogItem(item.id, { is_favourite: !item.is_favourite });
    await onRefresh();
  };

  const handleFreedomUnitChange = async (item: CatalogItem, unit: string) => {
    await api.updateCatalogItem(item.id, {
      freedom_unit: unit || null,
    });
    await onRefresh();
  };

  const handleDefaultUnitChange = async (item: CatalogItem, unit: string) => {
    await api.updateCatalogItem(item.id, {
      default_unit: unit || null,
    });
    await onRefresh();
  };

  const handleSaveDefaultQuantity = async (item: CatalogItem) => {
    const raw = (
      defaultQtyDrafts[item.id] ??
      (item.default_quantity !== null ? String(item.default_quantity) : "")
    ).trim();

    if (!raw) {
      if (item.default_quantity !== null) {
        await api.updateCatalogItem(item.id, { default_quantity: null });
        await onRefresh();
      }
      return;
    }

    const parsed = Number(raw);
    if (Number.isNaN(parsed) || parsed <= 0) {
      setCardErrors((prev) => ({
        ...prev,
        [item.id]: "Default quantity must be a positive number.",
      }));
      return;
    }

    if (item.default_quantity === parsed) return;
    setCardErrors((prev) => ({ ...prev, [item.id]: "" }));
    await api.updateCatalogItem(item.id, { default_quantity: parsed });
    await onRefresh();
  };

  const handleSaveGramsPerCup = async (item: CatalogItem) => {
    const raw = (
      gramsDrafts[item.id] ?? (item.grams_per_cup !== null ? String(item.grams_per_cup) : "")
    ).trim();

    if (!raw) {
      await api.updateCatalogItem(item.id, { grams_per_cup: null });
      await onRefresh();
      return;
    }

    const parsed = Number(raw);
    if (Number.isNaN(parsed) || parsed <= 0) {
      setCardErrors((prev) => ({
        ...prev,
        [item.id]: "Grams per cup must be a positive number.",
      }));
      return;
    }

    setCardErrors((prev) => ({ ...prev, [item.id]: "" }));
    await api.updateCatalogItem(item.id, { grams_per_cup: parsed });
    await onRefresh();
  };

  const handleAddAliases = async (e: FormEvent, item: CatalogItem) => {
    e.preventDefault();
    const raw = aliasDrafts[item.id] ?? "";
    const parsed = parseAliasList(raw);
    if (parsed.length === 0) return;

    setCardErrors((prev) => ({ ...prev, [item.id]: "" }));
    try {
      await api.createAliasesBulk(item.name, parsed);
      setAliasDrafts((prev) => ({ ...prev, [item.id]: "" }));
      await onRefresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "";
      setCardErrors((prev) => ({
        ...prev,
        [item.id]: msg.includes("409")
          ? "Alias already exists."
          : "Could not add alias.",
      }));
    }
  };

  return (
    <div className="space-y-4">
      <div className="space-y-2 rounded-2xl bg-white p-3 shadow-sm ring-1 ring-zinc-200 dark:bg-zinc-900 dark:ring-zinc-800">
        <div className="flex gap-2">
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search items or aliases..."
            className="min-w-0 flex-1 rounded-xl bg-zinc-100 px-3.5 py-2 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
          />
          <button
            type="button"
            onClick={() => setFavouritesOnly((v) => !v)}
            aria-pressed={favouritesOnly}
            className={`shrink-0 rounded-xl px-3 py-2 text-xs font-semibold ring-1 transition active:scale-95 ${
              favouritesOnly
                ? "bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-800"
                : "bg-zinc-100 text-zinc-700 ring-zinc-200 dark:bg-zinc-800 dark:text-zinc-200 dark:ring-zinc-700"
            }`}
          >
            ⭐ Favourites
          </button>
        </div>
        <form onSubmit={handleAddItem} className="flex gap-2">
          <input
            type="text"
            value={newName}
            onChange={(e) => {
              setNewName(e.target.value);
              if (addError) setAddError(null);
            }}
            placeholder="Add new item to database..."
            className="min-w-0 flex-1 rounded-xl bg-zinc-100 px-3.5 py-2 text-sm outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800"
          />
          <button
            type="submit"
            disabled={addingItem || !newName.trim()}
            className="rounded-xl bg-emerald-600 px-3.5 py-2 text-sm font-medium text-white active:scale-95 disabled:opacity-40"
          >
            + Add
          </button>
        </form>
        {addError && (
          <p className="px-1 text-xs font-medium text-red-600 dark:text-red-400">
            {addError}
          </p>
        )}
      </div>

      <div className="flex items-center justify-between px-1">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
          Items Database ({filtered.length})
        </h2>
        <span className="text-[11px] text-zinc-500 dark:text-zinc-400">
          Green = Favourite · Tap to configure
        </span>
      </div>

      {filtered.length === 0 ? (
        <p className="py-10 text-center text-sm text-zinc-500 dark:text-zinc-400">
          {favouritesOnly ? "No favourited items match." : "No matching items found."}
        </p>
      ) : (
        <ul className="space-y-2">
          {filtered.map((item) => {
            const expanded = expandedId === item.id;
            const gramsValue =
              gramsDrafts[item.id] ??
              (item.grams_per_cup !== null ? String(item.grams_per_cup) : "");
            const aliasValue = aliasDrafts[item.id] ?? "";
            const cardErr = cardErrors[item.id];

            return (
              <li
                key={item.id}
                className={`rounded-2xl shadow-sm ring-1 transition ${
                  item.is_favourite
                    ? "bg-emerald-50 text-emerald-900 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-100 dark:ring-emerald-800"
                    : "bg-white text-zinc-900 ring-zinc-200 dark:bg-zinc-900 dark:text-zinc-100 dark:ring-zinc-800"
                }`}
              >
                <button
                  type="button"
                  onClick={() => setExpandedId(expanded ? null : item.id)}
                  className="flex w-full items-center justify-between px-4 py-3 text-left"
                >
                  <span className="font-medium">{item.name}</span>
                  <span className="text-xs opacity-60">{expanded ? "▾" : "▸"}</span>
                </button>

                {expanded && (
                  <div className="space-y-3 border-t border-black/10 px-4 py-3 text-sm dark:border-white/10">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium opacity-80">
                        Show in Favourites bar
                      </span>
                      <button
                        type="button"
                        onClick={() => void handleToggleFavourite(item)}
                        className={`rounded-full px-3 py-1 text-xs font-semibold ring-1 transition active:scale-95 ${
                          item.is_favourite
                            ? "bg-emerald-600 text-white ring-emerald-600"
                            : "bg-zinc-100 text-zinc-700 ring-zinc-300 dark:bg-zinc-800 dark:text-zinc-200 dark:ring-zinc-700"
                        }`}
                      >
                        {item.is_favourite ? "⭐ Favourite" : "Set Favourite"}
                      </button>
                    </div>

                    {item.is_favourite && (
                      <div className="space-y-1">
                        <label className="block text-xs font-medium opacity-80">
                          Favourite default (qty &amp; unit)
                        </label>
                        <div className="flex gap-2">
                          <input
                            type="number"
                            step="any"
                            min="0.01"
                            value={
                              defaultQtyDrafts[item.id] ??
                              (item.default_quantity !== null ? String(item.default_quantity) : "")
                            }
                            onChange={(e) =>
                              setDefaultQtyDrafts((prev) => ({
                                ...prev,
                                [item.id]: e.target.value,
                              }))
                            }
                            onBlur={() => void handleSaveDefaultQuantity(item)}
                            placeholder="1"
                            aria-label={`Favourite default quantity for ${item.name}`}
                            className="w-20 rounded-xl bg-white/80 px-3 py-2 text-sm ring-1 ring-black/10 outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800 dark:ring-white/10"
                          />
                          <UnitSelect
                            value={item.default_unit ?? ""}
                            onChange={(val) => void handleDefaultUnitChange(item, val)}
                            unitsMeta={unitsMeta}
                            unitSystem={unitSystem}
                            allowPackaging={true}
                            emptyLabel="No unit (count)"
                            ariaLabel={`Favourite default unit for ${item.name}`}
                            className="min-w-0 flex-1 rounded-xl bg-white/80 px-3 py-2 text-sm ring-1 ring-black/10 outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800 dark:ring-white/10"
                          />
                          <button
                            type="button"
                            onClick={() => void handleSaveDefaultQuantity(item)}
                            className="rounded-xl bg-emerald-600 px-3 py-2 text-xs font-medium text-white active:scale-95"
                          >
                            Save
                          </button>
                        </div>
                      </div>
                    )}

                    <div className="space-y-1">
                      <label className="block text-xs font-medium opacity-80">
                        Freedoms preferred unit
                      </label>
                      <UnitSelect
                        value={item.freedom_unit ?? ""}
                        onChange={(val) => void handleFreedomUnitChange(item, val)}
                        unitsMeta={unitsMeta}
                        unitSystem="freedoms"
                        allowPackaging={false}
                        emptyLabel="Auto (scale automatically)"
                        ariaLabel={`Freedoms preferred unit for ${item.name}`}
                        className="w-full rounded-xl bg-white/80 px-3 py-2 text-sm ring-1 ring-black/10 outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800 dark:ring-white/10"
                      />
                    </div>

                    <div className="space-y-1">
                      <label className="block text-xs font-medium opacity-80">
                        Grams per cup (optional — enables weight ↔ cup conversion)
                      </label>
                      <div className="flex gap-2">
                        <input
                          type="number"
                          step="any"
                          min="0.1"
                          value={gramsValue}
                          onChange={(e) =>
                            setGramsDrafts((prev) => ({
                              ...prev,
                              [item.id]: e.target.value,
                            }))
                          }
                          placeholder="e.g., 120 for flour, 100 for oats"
                          className="min-w-0 flex-1 rounded-xl bg-white/80 px-3 py-1.5 text-sm ring-1 ring-black/10 outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800 dark:ring-white/10"
                        />
                        <button
                          type="button"
                          onClick={() => void handleSaveGramsPerCup(item)}
                          className="rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white active:scale-95"
                        >
                          Save
                        </button>
                      </div>
                    </div>

                    <div className="space-y-2">
                      <span className="block text-xs font-medium opacity-80">
                        Aliases (merged into {item.name})
                      </span>
                      {item.aliases.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          {item.aliases.map((rule) => (
                            <span
                              key={rule.id}
                              className="inline-flex items-center gap-1.5 rounded-full bg-white/80 px-2.5 py-0.5 text-xs font-medium ring-1 ring-black/10 dark:bg-zinc-800 dark:ring-white/10"
                            >
                              <span>{rule.alias}</span>
                              <button
                                type="button"
                                onClick={async () => {
                                  await api.deleteAlias(rule.id);
                                  await onRefresh();
                                }}
                                aria-label={`Remove alias ${rule.alias}`}
                                className="opacity-60 hover:text-red-500 hover:opacity-100"
                              >
                                ✕
                              </button>
                            </span>
                          ))}
                        </div>
                      )}
                      <form
                        onSubmit={(e) => void handleAddAliases(e, item)}
                        className="flex gap-2"
                      >
                        <input
                          type="text"
                          value={aliasValue}
                          onChange={(e) =>
                            setAliasDrafts((prev) => ({
                              ...prev,
                              [item.id]: e.target.value,
                            }))
                          }
                          placeholder="e.g., onions, brown onion"
                          className="min-w-0 flex-1 rounded-xl bg-white/80 px-3 py-1.5 text-xs ring-1 ring-black/10 outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800 dark:ring-white/10"
                        />
                        <button
                          type="submit"
                          disabled={parseAliasList(aliasValue).length === 0}
                          className="rounded-xl bg-zinc-900 px-3 py-1.5 text-xs font-semibold text-white active:scale-95 disabled:opacity-40 dark:bg-zinc-700"
                        >
                          +
                        </button>
                      </form>
                    </div>

                    {cardErr && (
                      <p className="text-xs font-medium text-red-600 dark:text-red-400">
                        {cardErr}
                      </p>
                    )}

                    {catalog.length > 1 && (
                      <div className="space-y-1.5 border-t border-black/10 pt-2.5 dark:border-white/10">
                        <label className="block text-xs font-medium opacity-80">
                          Merge into another item
                        </label>
                        <div className="flex gap-2">
                          <select
                            value={mergeTargets[item.id] ?? ""}
                            onChange={(e) =>
                              setMergeTargets((prev) => ({
                                ...prev,
                                [item.id]: e.target.value,
                              }))
                            }
                            aria-label={`Merge ${item.name} into`}
                            className="min-w-0 flex-1 rounded-xl bg-white/80 px-3 py-1.5 text-xs ring-1 ring-black/10 outline-none focus:ring-2 focus:ring-emerald-500 dark:bg-zinc-800 dark:ring-white/10"
                          >
                            <option value="">Select target item...</option>
                            {catalog
                              .filter((other) => other.id !== item.id)
                              .map((other) => (
                                <option key={other.id} value={other.id}>
                                  {other.name}
                                </option>
                              ))}
                          </select>
                          <button
                            type="button"
                            disabled={!mergeTargets[item.id] || mergingId === item.id}
                            onClick={async () => {
                              const targetId = Number(mergeTargets[item.id]);
                              if (!targetId) return;
                              setMergingId(item.id);
                              try {
                                await api.mergeCatalogItem(item.id, targetId);
                                setMergeTargets((prev) => ({ ...prev, [item.id]: "" }));
                                setExpandedId(targetId);
                                await onRefresh();
                              } finally {
                                setMergingId(null);
                              }
                            }}
                            className="rounded-xl bg-zinc-900 px-3 py-1.5 text-xs font-semibold text-white active:scale-95 disabled:opacity-40 dark:bg-zinc-700"
                          >
                            Merge
                          </button>
                        </div>
                        <p className="text-[11px] opacity-65">
                          Turns &ldquo;{item.name}&rdquo; into an alias of the chosen item and merges
                          any matching list entries.
                        </p>
                      </div>
                    )}

                    <div className="pt-1">
                      <button
                        type="button"
                        onClick={async () => {
                          await api.deleteCatalogItem(item.id);
                          await onRefresh();
                        }}
                        className="text-xs font-medium text-red-600 hover:underline dark:text-red-400"
                      >
                        Delete item from database
                      </button>
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
